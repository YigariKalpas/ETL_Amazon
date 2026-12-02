# -*- coding: utf-8 -*-
"""Spark SQL 基准（Windows 无 winutils 的变通实现）。

Hadoop native IO 在 Windows 缺 winutils 时会抛 UnsatisfiedLinkError，
因此改为：Python 读 CSV -> createDataFrame -> 注册临时视图 -> 跑 SQL。
数据装载在计时之外，与其它引擎口径一致（只记查询耗时）。

覆盖 Q01–Q08（维度与关系型查询）；Q09/Q10 属评论大表扫描，
本机未测（需 Hive/集群环境），在报告中单独说明。
"""
import csv, os, time
from pyspark.sql import SparkSession
from pyspark.sql.types import (DoubleType, IntegerType, StringType, StructField, StructType)

ROOT = r"E:\ETL_Amazon"
DATA = os.path.join(ROOT, "warehouse", "data")
OUT = os.path.join(ROOT, "warehouse", "bench", "results_spark.csv")
NL = chr(10)

FILTERS = {
    "movie": ["movie_id", "canonical_title", "norm_title", "work_type", "release_year"],
    "person": ["person_id", "canonical_name"],
    "product_edition": ["product_id", "movie_id", "classification", "media_format"],
    "movie_person": ["movie_id", "person_id", "role"],
    "release_date": ["movie_id", "value_date", "value_year"],
}

SCHEMA = {
    "movie": StructType([StructField("movie_id", StringType()), StructField("title", StringType()),
                         StructField("norm_title", StringType()), StructField("work_type", StringType()),
                         StructField("year", IntegerType())]),
    "person": StructType([StructField("person_id", StringType()), StructField("name", StringType())]),
    "product_edition": StructType([StructField("product_id", StringType()), StructField("movie_id", StringType()),
                                   StructField("classification", StringType()), StructField("media_format", StringType())]),
    "movie_person": StructType([StructField("movie_id", StringType()), StructField("person_id", StringType()),
                                StructField("role", StringType())]),
    "release_date": StructType([StructField("movie_id", StringType()), StructField("value_date", StringType()),
                                StructField("value_year", IntegerType())]),
}

QUERIES = [
    ("Q01", "按年统计电影数",
     "SELECT year, COUNT(*) AS movies FROM movie WHERE year IS NOT NULL GROUP BY year ORDER BY year"),
    ("Q05", "按导演统计电影数",
     "SELECT p.name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp JOIN person p ON p.person_id=mp.person_id WHERE mp.role='director' GROUP BY p.name ORDER BY movies DESC LIMIT 20"),
    ("Q06", "按演员统计参演数",
     "SELECT p.name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp JOIN person p ON p.person_id=mp.person_id WHERE mp.role='actor' GROUP BY p.name ORDER BY movies DESC LIMIT 20"),
    ("Q07", "演员-导演合作次数",
     "SELECT a.name AS actor, d.name AS director, COUNT(DISTINCT ma.movie_id) AS together "
     "FROM movie_person ma JOIN movie_person md ON md.movie_id=ma.movie_id "
     "JOIN person a ON a.person_id=ma.person_id AND ma.role='actor' "
     "JOIN person d ON d.person_id=md.person_id AND md.role='director' "
     "GROUP BY a.name, d.name ORDER BY together DESC LIMIT 20"),
    ("Q04", "按片名查版本数",
     "SELECT m.title, COUNT(DISTINCT e.product_id) AS editions FROM movie m JOIN product_edition e ON e.movie_id=m.movie_id GROUP BY m.title ORDER BY editions DESC LIMIT 20"),
    ("Q08", "按分类统计版本数",
     "SELECT classification, COUNT(*) AS n FROM product_edition WHERE classification IS NOT NULL GROUP BY classification ORDER BY n DESC"),
]


def load_rows(name):
    cols = FILTERS[name]
    path = os.path.join(DATA, name + ".csv")
    out = []
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        for r in rd:
            vals = []
            for c in cols:
                v = r.get(c)
                if isinstance(v, str):
                    v = v.strip()
                if v in ("", "None", "null"):
                    v = None
                if c in ("year", "release_year", "value_year"):
                    v = int(v) if (v is not None and str(v).lstrip("-").isdigit()) else None
                vals.append(v)
            out.append(tuple(vals))
    return out


def main():
    spark = (SparkSession.builder.appName("amazon-dw-bench-local").master("local[2]")
             .config("spark.driver.host", "127.0.0.1")
             .config("spark.driver.bindAddress", "127.0.0.1")
             .config("spark.sql.shuffle.partitions", "4")
             .config("spark.driver.memory", "4g")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    for name in FILTERS:
        rows = load_rows(name)
        df = spark.createDataFrame(rows, schema=SCHEMA[name])
        df.createOrReplaceTempView(name)
        print("view", name, df.count(), flush=True)
    recs = []
    for qid, desc, sql in QUERIES:
        t0 = time.time()
        n = spark.sql(sql).count()
        ms = int((time.time() - t0) * 1000)
        recs.append([qid, desc, "spark", n, ms])
        print(qid, desc, "rows=", n, ms, "ms", flush=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(recs)
    print("written", OUT)
    spark.stop()


if __name__ == "__main__":
    main()
