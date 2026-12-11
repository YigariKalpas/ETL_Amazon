# -*- coding: utf-8 -*-
"""关系型（SQLite 目标层）跑同一组查询并计时。"""
from __future__ import annotations

import csv
import os
import sqlite3
import time

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "warehouse", "bench", "results_sql.csv")

QUERIES = [
    ("Q01", "按年统计电影数",
     "SELECT release_year AS year, COUNT(*) AS movies FROM movie WHERE release_year IS NOT NULL GROUP BY release_year ORDER BY year"),
    ("Q02", "按商品发售年月统计版本数",
     "SELECT substr(product_release_iso,1,7) AS ym, COUNT(*) AS editions FROM product_edition "
     "WHERE product_release_iso IS NOT NULL GROUP BY ym ORDER BY ym"),
    ("Q03", "按商品发售季度统计版本数",
     "SELECT CAST(substr(product_release_iso,1,4) AS INTEGER) AS y, "
     "(CAST(substr(product_release_iso,6,2) AS INTEGER)+2)/3 AS q, COUNT(*) AS editions "
     "FROM product_edition WHERE product_release_iso IS NOT NULL GROUP BY y, q ORDER BY y, q"),
    ("Q04", "按片名查版本数",
     "SELECT m.canonical_title, COUNT(DISTINCT e.product_id) AS editions FROM movie m JOIN product_edition e ON e.movie_id=m.movie_id GROUP BY m.canonical_title ORDER BY editions DESC LIMIT 20"),
    ("Q05", "按导演统计电影数",
     "SELECT p.canonical_name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp JOIN person p ON p.person_id=mp.person_id WHERE mp.role='director' GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20"),
    ("Q06", "按演员统计参演数",
     "SELECT p.canonical_name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp JOIN person p ON p.person_id=mp.person_id WHERE mp.role='actor' GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20"),
    ("Q07", "演员-导演合作次数",
     "SELECT a.canonical_name AS actor, d.canonical_name AS director, COUNT(DISTINCT ma.movie_id) AS together "
     "FROM movie_person ma JOIN movie_person md ON md.movie_id=ma.movie_id "
     "JOIN person a ON a.person_id=ma.person_id AND ma.role='actor' "
     "JOIN person d ON d.person_id=md.person_id AND md.role='director' "
     "GROUP BY a.canonical_name, d.canonical_name ORDER BY together DESC LIMIT 20"),
    ("Q08", "按分类统计版本数",
     "SELECT classification, COUNT(*) AS n FROM product_edition WHERE classification IS NOT NULL GROUP BY classification ORDER BY n DESC"),
    ("Q09", "评分>=3 的电影数",
     "SELECT COUNT(DISTINCT e.movie_id) FROM review r JOIN product_edition e ON e.product_id=r.product_id WHERE r.score >= 3"),
    ("Q10", "组合：高评分评论数 Top 电影",
     "SELECT m.canonical_title, COUNT(*) AS reviews FROM review r JOIN product_edition e ON e.product_id=r.product_id "
     "JOIN movie m ON m.movie_id=e.movie_id WHERE r.score >= 4 GROUP BY m.canonical_title ORDER BY reviews DESC LIMIT 20"),
    ("Q11", "按商品发售年统计版本数",
     "SELECT product_release_year AS year, COUNT(*) AS editions FROM product_edition "
     "WHERE product_release_year IS NOT NULL GROUP BY product_release_year ORDER BY year"),
    ("Q12", "按推断上界年统计作品数",
     "SELECT inferred_bound_year AS bound_year, COUNT(*) AS movies FROM release_date "
     "WHERE status='inferred' AND inferred_bound_year IS NOT NULL GROUP BY inferred_bound_year ORDER BY bound_year"),
]


def main():
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=60)
    conn.execute("PRAGMA temp_store=FILE")
    rows = []
    for qid, desc, sql in QUERIES:
        t0 = time.time()
        n = len(conn.execute(sql).fetchall())
        ms = int((time.time() - t0) * 1000)
        rows.append([qid, desc, "sqlite", n, ms])
        print(f"{qid} {desc} rows={n} {ms}ms", flush=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", OUT)


if __name__ == "__main__":
    main()
