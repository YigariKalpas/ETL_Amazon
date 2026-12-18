# -*- coding: utf-8 -*-
"""控制台的 Spark 引擎：按需启动、实时执行 SQL（不再读取 results_spark.csv 预跑结果）。

设计要点：
  - 首次查询时创建 SparkSession（local[2]，driver 4g），并把 warehouse/data 下的 CSV 读成
    与关系层同名的视图（movie / product_edition / person / movie_person / release_date /
    product_classification / review / movie_rating），这样控制台里同一份 SQL 可以直接在
    SQLite 与 Spark 上执行，便于对照；
  - DataFrame 首次读取后 persist(MEMORY_AND_DISK)，后续查询复用；
  - 全局锁串行执行 Spark 查询（同一 SparkSession 多线程提交会互相干扰）；
  - SQLite 方言到 Spark SQL 的少量改写（如 /10 整除）在 translate() 中处理。
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time

ROOT = r"E:\ETL_Amazon"
DATA = os.path.join(ROOT, "warehouse", "data").replace(os.sep, "/")

# 关系层中未导出到分布式层（血缘表）的名称，控制台里给出明确提示
MISSING_TABLES = ("field_assertion", "field_selection", "person_alias", "review_mapping",
                  "merge_decision", "quality_issue", "source_record")

# (文件名, 显式 DDL schema) —— 列名与目标层保持一致
TABLES = {
    "movie": ("movie.csv",
              "movie_id STRING, canonical_title STRING, norm_title STRING, work_type STRING, "
              "release_year INT, status STRING, edition_count INT"),
    "product_edition": ("product_edition.csv",
                        "product_id STRING, movie_id STRING, media_format STRING, language STRING, "
                        "discs STRING, studio STRING, product_release_date STRING, "
                        "product_release_iso STRING, product_release_year INT, classification STRING, "
                        "breadcrumb_top STRING"),
    "person": ("person.csv", "person_id STRING, canonical_name STRING, status STRING"),
    "movie_person": ("movie_person.csv",
                     "movie_id STRING, person_id STRING, role STRING, billing_order INT, source STRING"),
    "release_date": ("release_date.csv",
                     "movie_id STRING, value_date STRING, value_year INT, precision STRING, status STRING, "
                     "source STRING, method STRING, condition STRING, confidence DOUBLE, "
                     "inferred_bound_date STRING, inferred_bound_year INT"),
    "product_classification": ("product_classification.csv",
                               "product_id STRING, classification STRING, labels STRING, "
                               "review_required STRING, rule_id STRING, strength STRING, "
                               "collection_status STRING"),
    "review": ("review/year=*/review.csv",
               "review_id STRING, product_id STRING, reviewer_id STRING, score DOUBLE, "
               "review_time_epoch BIGINT, review_time_iso STRING, helpful_num INT, helpful_den INT, "
               "summary_len INT, text_len INT, record_index INT, part_file STRING"),
    "movie_rating": ("movie_rating.csv",
                     "movie_id STRING, review_count_deduped INT, avg_score DOUBLE, rule_version STRING"),
}


def _setup_env():
    """强制使用仓库内置 JDK17/Spark 3.5.3/winutils 环境。

    注意：必须覆盖而不是 setdefault —— 本机用户环境里 JAVA_HOME 指向 Temurin 24，
    Spark 3.5 在 JDK 24 上会抛 `UnsupportedOperationException: getSubject is not supported`，
    所以这里一律指向 environment/jdk17/jdk-17.0.2。
    """
    jdk = os.path.join(ROOT, "environment", "jdk17", "jdk-17.0.2")
    hadoop = os.path.join(ROOT, "environment", "hadoop")
    os.environ["JAVA_HOME"] = jdk
    os.environ["SPARK_HOME"] = os.path.join(ROOT, "environment", "spark-3.5.3-bin-hadoop3")
    os.environ["HADOOP_HOME"] = hadoop
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    prefix = os.pathsep.join([os.path.join(jdk, "bin"), os.path.join(hadoop, "bin")])
    if prefix.lower() not in os.environ.get("PATH", "").lower():
        os.environ["PATH"] = prefix + os.pathsep + os.environ.get("PATH", "")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable


def translate(sql: str) -> str:
    """SQLite 方言 → Spark SQL 的少量改写。"""
    s = sql.strip().rstrip(";")
    # SQLite 整数除法 (/10)*10 → Spark 里是浮点除法，需 floor + CAST
    s = s.replace("(COALESCE(m.release_year, rd.inferred_bound_year)/10)*10",
                  "CAST(floor(COALESCE(m.release_year, rd.inferred_bound_year)/10)*10 AS INT)")
    s = s.replace("(product_release_year/10)*10",
                  "CAST(floor(product_release_year/10)*10 AS INT)")
    # SQLite 允许 SELECT 未在 GROUP BY 中的列；Spark 要求聚合列全部出现在 GROUP BY
    s = s.replace("GROUP BY p.person_id", "GROUP BY p.person_id, p.canonical_name")
    s = s.replace("GROUP BY a.person_id, d.person_id",
                  "GROUP BY a.person_id, a.canonical_name, d.person_id, d.canonical_name")
    return s


def unsupported_reason(sql: str):
    """判断该 SQL 是否引用了分布式层没有的表。"""
    if not sql:
        return "该查询没有 SQL 版本"
    low = " " + sql.lower() + " "
    for t in MISSING_TABLES:
        if re.search(r"\b" + t + r"\b", low):
            return ("Spark 侧未装载表 %s（血缘/治理表只在关系层），请切换到 SQLite 引擎查看" % t)
    return None


class SparkEngine:
    """按需启动的 Spark SQL 执行器（进程内单例）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._spark = None
        self.startup_ms = None
        self.tables = {}
        self.error = None

    @property
    def session_open(self):
        return self._spark is not None

    def _ensure(self):
        if self._spark is not None:
            return self._spark
        _setup_env()
        from pyspark.sql import SparkSession
        t0 = time.time()
        spark = (SparkSession.builder.appName("amazon-console-spark")
                 .master("local[2]")
                 .config("spark.driver.host", "127.0.0.1")
                 .config("spark.driver.bindAddress", "127.0.0.1")
                 .config("spark.sql.shuffle.partitions", "4")
                 .config("spark.driver.memory", "4g")
                 .config("spark.ui.enabled", "false")
                 .config("spark.sql.files.maxPartitionBytes", "128m")
                 .getOrCreate())
        spark.sparkContext.setLogLevel("ERROR")
        for name, (rel, ddl) in TABLES.items():
            df = spark.read.schema(ddl).option("header", "true").csv(DATA + "/" + rel)
            df = df.cache()
            df.count()          # 触发物化，避免每次查询都重读 CSV
            df.createOrReplaceTempView(name)
            self.tables[name] = df.count()
        self._spark = spark
        self.startup_ms = int((time.time() - t0) * 1000)
        return spark

    @staticmethod
    def _cell(v):
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        if isinstance(v, (bytes, bytearray)):
            return v.decode("utf-8", "replace")
        return str(v)

    def run(self, sql, limit=200):
        reason = unsupported_reason(sql)
        if reason:
            raise ValueError(reason)
        sql2 = translate(sql)
        cold = self._spark is None
        with self._lock:
            spark = self._ensure()
            t0 = time.time()
            df = spark.sql(sql2)
            cols = list(df.columns)
            rows = df.collect() if (not limit or limit <= 0) else df.limit(int(limit)).collect()
            ms = int((time.time() - t0) * 1000)
        data = [[self._cell(v) for v in r] for r in rows]
        note = "Spark 实时执行（local[2]）"
        if cold:
            note += "；首次含会话启动 %d ms" % self.startup_ms
        return cols, data, ms, note

    def info(self):
        return {"mode": "live", "session": self.session_open,
                "startup_ms": self.startup_ms, "tables": self.tables,
                "error": self.error}
