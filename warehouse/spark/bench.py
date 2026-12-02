# -*- coding: utf-8 -*-
"""Spark SQL（local 模式，无 Hive 依赖）跑统一查询集并计时。

Windows 无 winutils，故不启 Hive metastore；用显式 schema 读 CSV 注册临时视图，
避免 inferSchema 的额外全表扫描（7M 评论约几分钟）。迁移集群时把 view 换成 Hive 表即可。

产物：warehouse/bench/results_spark.csv
"""
from __future__ import annotations

import csv
import os
import time

from pyspark.sql import SparkSession
from pyspark.sql.types import (DoubleType, IntegerType, LongType, StringType, StructField,
                               StructType)

ROOT = r"E:\ETL_Amazon"
DATA = os.path.join(ROOT, "warehouse", "data").replace(os.sep, "/")
OUT = os.path.join(ROOT, "warehouse", "bench")

SCHEMAS = {
    "movie": (StructType([
        StructField("movie_id", StringType()), StructField("title", StringType()),
        StructField("norm_title", StringType()), StructField("year", IntegerType()),
        StructField("work_type", StringType())]), "movie.csv"),
    "product_edition": (StructType([
        StructField("product_id", StringType()), StructField("movie_id", StringType()),
        StructField("media_format", StringType()), StructField("language", StringType()),
        StructField("discs", StringType()), StructField("studio", StringType()),
        StructField("product_release_date", StringType()), StructField("classification", StringType()),
        StructField("breadcrumb_top", StringType())]), "product_edition.csv"),
    "person": (StructType([StructField("person_id", StringType()), StructField("name", StringType()),
                           StructField("status", StringType())]), "person.csv"),
    "movie_person": (StructType([
        StructField("movie_id", StringType()), StructField("person_id", StringType()),
        StructField("role", StringType()), StructField("billing_order", IntegerType()),
        StructField("source", StringType())]), "movie_person.csv"),
    "release_date": (StructType([
        StructField("movie_id", StringType()), StructField("value_date", StringType()),
        StructField("value_year", IntegerType()), StructField("precision", StringType()),
        StructField("status", StringType()), StructField("source", StringType()),
        StructField("method", StringType()), StructField("confidence", DoubleType())]), "release_date.csv"),
    "product_classification": (StructType([
        StructField("product_id", StringType()), StructField("classification", StringType()),
        StructField("labels", StringType()), StructField("review_required", StringType()),
        StructField("rule_id", StringType()), StructField("strength", StringType()),
        StructField("collection_status", StringType())]), "product_classification.csv"),
    "review": (StructType([
        StructField("review_id", StringType()), StructField("product_id", StringType()),
        StructField("reviewer_id", StringType()), StructField("score", DoubleType()),
        StructField("review_time_epoch", LongType()), StructField("review_time_iso", StringType()),
        StructField("helpful_num", IntegerType()), StructField("helpful_den", IntegerType()),
        StructField("summary_len", IntegerType()), StructField("text_len", IntegerType()),
        StructField("record_index", IntegerType()), StructField("part_file", StringType())]),
        "review/year=*/review.csv"),
}

QUERIES = [
    ("Q01", "按年统计电影数",
     "SELECT year, COUNT(*) AS movies FROM movie WHERE year IS NOT NULL GROUP BY year ORDER BY year"),
    ("Q02", "按年月统计电影数",
     "SELECT substr(value_date,1,7) AS ym, COUNT(*) AS movies FROM release_date WHERE value_date IS NOT NULL GROUP BY substr(value_date,1,7) ORDER BY ym"),
    ("Q03", "按季度统计电影数",
     "SELECT value_year AS y, quarter(to_date(value_date)) AS q, COUNT(*) AS movies FROM release_date WHERE value_date IS NOT NULL GROUP BY value_year, quarter(to_date(value_date)) ORDER BY y, q"),
    ("Q04", "按片名查版本数",
     "SELECT m.title, COUNT(DISTINCT e.product_id) AS editions FROM movie m JOIN product_edition e ON e.movie_id=m.movie_id GROUP BY m.title ORDER BY editions DESC LIMIT 20"),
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
    ("Q08", "按分类统计版本数",
     "SELECT classification, COUNT(*) AS n FROM product_edition WHERE classification IS NOT NULL GROUP BY classification ORDER BY n DESC"),
    ("Q09", "评分>=3 的电影数",
     "SELECT COUNT(DISTINCT e.movie_id) AS movies FROM review r JOIN product_edition e ON e.product_id=r.product_id WHERE r.score >= 3"),
    ("Q10", "组合：高评分评论数 Top 电影",
     "SELECT m.title, COUNT(*) AS reviews FROM review r JOIN product_edition e ON e.product_id=r.product_id "
     "JOIN movie m ON m.movie_id=e.movie_id WHERE r.score >= 4 GROUP BY m.title ORDER BY reviews DESC LIMIT 20"),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    spark = (SparkSession.builder.appName("amazon-dw-bench")
             .master("local[2]")
             .config("spark.driver.host", "127.0.0.1")
             .config("spark.driver.bindAddress", "127.0.0.1")
             .config("spark.sql.shuffle.partitions", "4")
             .config("spark.driver.memory", "4g")
             .config("spark.sql.files.maxPartitionBytes", "128m")
             .getOrCreate())
    spark.sparkContext.setLogLevel("WARN")

    for name, (schema, rel) in SCHEMAS.items():
        df = spark.read.schema(schema).option("header", "true").csv(DATA + "/" + rel)
        df.createOrReplaceTempView(name)
        print("view", name, df.count(), flush=True)

    rows = []
    for qid, desc, sql in QUERIES:
        t0 = time.time()
        n = spark.sql(sql).count()
        ms = int((time.time() - t0) * 1000)
        rows.append([qid, desc, "spark", n, ms])
        print(f"{qid} {desc} rows={n} {ms}ms", flush=True)

    path = os.path.join(OUT, "results_spark.csv")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", path)
    spark.stop()


if __name__ == "__main__":
    main()
