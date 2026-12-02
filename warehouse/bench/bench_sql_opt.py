# -*- coding: utf-8 -*-
"""关系型优化实验：建索引后重跑同一组查询，输出 results_sql_opt.csv（优化后）。"""
from __future__ import annotations

import csv
import os
import sqlite3
import time

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "warehouse", "bench", "results_sql_opt.csv")

QUERIES = [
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
    ("Q09", "评分>=3 的电影数",
     "SELECT COUNT(DISTINCT e.movie_id) FROM review r JOIN product_edition e ON e.product_id=r.product_id WHERE r.score >= 3"),
    ("Q10", "组合：高评分评论数 Top 电影",
     "SELECT m.canonical_title, COUNT(*) AS reviews FROM review r JOIN product_edition e ON e.product_id=r.product_id "
     "JOIN movie m ON m.movie_id=e.movie_id WHERE r.score >= 4 GROUP BY m.canonical_title ORDER BY reviews DESC LIMIT 20"),
]

INDEXES = [
    ("idx_review_product", "CREATE INDEX IF NOT EXISTS idx_review_product ON review(product_id)"),
    ("idx_review_score", "CREATE INDEX IF NOT EXISTS idx_review_score ON review(score)"),
    ("idx_review_product_score", "CREATE INDEX IF NOT EXISTS idx_review_product_score ON review(product_id, score)"),
    ("idx_edition_movie", "CREATE INDEX IF NOT EXISTS idx_edition_movie ON product_edition(movie_id)"),
    ("idx_mp_person", "CREATE INDEX IF NOT EXISTS idx_mp_person ON movie_person(person_id, role)"),
    ("idx_mp_movie", "CREATE INDEX IF NOT EXISTS idx_mp_movie ON movie_person(movie_id)"),
]


def main():
    conn = sqlite3.connect(DB, timeout=120)
    conn.execute("PRAGMA busy_timeout=120000")
    conn.execute("PRAGMA temp_store=FILE")
    for name, ddl in INDEXES:
        t0 = time.time()
        conn.execute(ddl)
        conn.commit()
        print("index", name, int((time.time() - t0) * 1000), "ms", flush=True)
    conn.execute("ANALYZE")
    conn.commit()

    rows = []
    for qid, desc, sql in QUERIES:
        t0 = time.time()
        n = len(conn.execute(sql).fetchall())
        ms = int((time.time() - t0) * 1000)
        rows.append([qid, desc, "sqlite_opt", n, ms])
        print(f"{qid} {desc} rows={n} {ms}ms", flush=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", OUT)
    conn.close()


if __name__ == "__main__":
    main()
