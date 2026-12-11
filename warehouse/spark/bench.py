# -*- coding: utf-8 -*-
"""Spark SQL（local，CSV 直读）基准：显式 schema + 视图别名，列与 CSV 一一对应。

运行（Windows 需 winutils）：
  set JAVA_HOME=environment/jdk17/jdk-17.0.2
  set SPARK_HOME=environment/spark-3.5.3-bin-hadoop3
  set HADOOP_HOME=environment/hadoop
  set SPARK_LOCAL_IP=127.0.0.1
  bin\spark-submit.cmd --master local[2] warehouse\spark\bench.py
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
    "raw_movie": ("movie.csv", StructType([
        StructField("movie_id", StringType()), StructField("canonical_title", StringType()),
        StructField("norm_title", StringType()), StructField("work_type", StringType()),
        StructField("release_year", IntegerType()), StructField("status", StringType()),
        StructField("edition_count", IntegerType())])),
    "raw_product_edition": ("product_edition.csv", StructType([
        StructField("product_id", StringType()), StructField("movie_id", StringType()),
        StructField("media_format", StringType()), StructField("language", StringType()),
        StructField("discs", StringType()), StructField("studio", StringType()),
        StructField("product_release_date", StringType()), StructField("product_release_iso", StringType()),
        StructField("product_release_year", IntegerType()), StructField("classification", StringType()),
        StructField("breadcrumb_top", StringType())])),
    "raw_person": ("person.csv", StructType([
        StructField("person_id", StringType()), StructField("canonical_name", StringType()),
        StructField("status", StringType())])),
    "raw_movie_person": ("movie_person.csv", StructType([
        StructField("movie_id", StringType()), StructField("person_id", StringType()),
        StructField("role", StringType()), StructField("billing_order", IntegerType()),
        StructField("source", StringType())])),
    "raw_release_date": ("release_date.csv", StructType([
        StructField("movie_id", StringType()), StructField("value_date", StringType()),
        StructField("value_year", IntegerType()), StructField("precision", StringType()),
        StructField("status", StringType()), StructField("source", StringType()),
        StructField("method", StringType()), StructField("condition", StringType()),
        StructField("confidence", DoubleType()), StructField("inferred_bound_date", StringType()),
        StructField("inferred_bound_year", IntegerType())])),
    "raw_product_classification": ("product_classification.csv", StructType([
        StructField("product_id", StringType()), StructField("classification", StringType()),
        StructField("labels", StringType()), StructField("review_required", StringType()),
        StructField("rule_id", StringType()), StructField("strength", StringType()),
        StructField("collection_status", StringType())])),
    "raw_review": ("review/year=*/review.csv", StructType([
        StructField("review_id", StringType()), StructField("product_id", StringType()),
        StructField("reviewer_id", StringType()), StructField("score", DoubleType()),
        StructField("review_time_epoch", LongType()), StructField("review_time_iso", StringType()),
        StructField("helpful_num", IntegerType()), StructField("helpful_den", IntegerType()),
        StructField("summary_len", IntegerType()), StructField("text_len", IntegerType()),
        StructField("record_index", IntegerType()), StructField("part_file", StringType())])),
}

VIEWS = {
    "movie": "SELECT movie_id, canonical_title AS title, norm_title, work_type, release_year AS year FROM raw_movie",
    "product_edition": "SELECT product_id, movie_id, classification, product_release_iso, product_release_year FROM raw_product_edition",
    "person": "SELECT person_id, canonical_name AS name FROM raw_person",
    "movie_person": "SELECT movie_id, person_id, role FROM raw_movie_person",
    "release_date": "SELECT movie_id, value_date, value_year, status, inferred_bound_year FROM raw_release_date",
    "product_classification": "SELECT product_id, classification FROM raw_product_classification",
    "review": "SELECT review_id, product_id, reviewer_id, score FROM raw_review",
}

QUERIES = [
    ("Q01", "按年统计电影数",
     "SELECT year, COUNT(*) AS movies FROM movie WHERE year IS NOT NULL GROUP BY year ORDER BY year"),
    ("Q02", "按商品发售年月统计版本数",
     "SELECT substr(product_release_iso,1,7) AS ym, COUNT(*) AS editions FROM product_edition WHERE product_release_iso IS NOT NULL GROUP BY substr(product_release_iso,1,7) ORDER BY ym"),
    ("Q03", "按商品发售季度统计版本数",
     "SELECT CAST(substr(product_release_iso,1,4) AS INT) AS y, quarter(to_date(product_release_iso)) AS q, COUNT(*) AS editions FROM product_edition WHERE product_release_iso IS NOT NULL GROUP BY substr(product_release_iso,1,4), quarter(to_date(product_release_iso)) ORDER BY y, q"),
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
    ("Q11", "按商品发售年统计版本数",
     "SELECT product_release_year AS year, COUNT(*) AS editions FROM product_edition WHERE product_release_year IS NOT NULL GROUP BY product_release_year ORDER BY year"),
    ("Q12", "按推断上界年统计作品数",
     "SELECT inferred_bound_year AS bound_year, COUNT(*) AS movies FROM release_date WHERE status='inferred' AND inferred_bound_year IS NOT NULL GROUP BY inferred_bound_year ORDER BY bound_year"),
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
    spark.sparkContext.setLogLevel("ERROR")

    for name, (rel, schema) in SCHEMAS.items():
        df = spark.read.schema(schema).option("header", "true").csv(DATA + "/" + rel)
        df.createOrReplaceTempView(name)
        print("raw", name, df.count(), flush=True)

    for name, sql in VIEWS.items():
        spark.sql(sql).createOrReplaceTempView(name)

    recs = []
    for qid, desc, sql in QUERIES:
        t0 = time.time()
        n = spark.sql(sql).count()
        ms = int((time.time() - t0) * 1000)
        recs.append([qid, desc, "spark", n, ms])
        print(qid, desc, "rows=", n, ms, "ms", flush=True)

    with open(os.path.join(OUT, "results_spark.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(recs)
    print("written results_spark.csv")
    spark.stop()


if __name__ == "__main__":
    main()
