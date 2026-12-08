# -*- coding: utf-8 -*-
"""执行 sql/app_queries.sql 中的 8 类常见查询，输出行数与耗时。

产物：warehouse/bench/results_app.csv
"""
from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import time

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
SQL_FILE = os.path.join(ROOT, "sql", "app_queries.sql")
OUT = os.path.join(ROOT, "warehouse", "bench", "results_app.csv")

HEAD = re.compile(r"^--\s+([A-Z]\d+)\s+(.+)$")


def parse_blocks():
    blocks = []
    cur = None
    with io.open(SQL_FILE, encoding="utf-8") as fh:
        for line in fh:
            m = HEAD.match(line.strip())
            if m:
                cur = {"id": m.group(1), "name": m.group(2).strip(), "sql": []}
                blocks.append(cur)
                continue
            if cur is None:
                continue
            if line.strip().startswith("--"):
                continue
            cur["sql"].append(line)
            if line.strip().endswith(";"):
                cur["sql"] = "".join(cur["sql"]).strip().rstrip(";")
                cur = None
    return [b for b in blocks if b["sql"]]


def main():
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=120)
    conn.execute("PRAGMA temp_store=FILE")

    top_title = conn.execute(
        "SELECT canonical_title FROM movie ORDER BY edition_count DESC, canonical_title LIMIT 1").fetchone()[0]
    top_dir = conn.execute(
        "SELECT p.canonical_name FROM movie_person mp JOIN person p ON p.person_id=mp.person_id "
        "WHERE mp.role='director' GROUP BY p.canonical_name ORDER BY COUNT(DISTINCT mp.movie_id) DESC LIMIT 1").fetchone()[0]
    top_actor = conn.execute(
        "SELECT p.canonical_name FROM movie_person mp JOIN person p ON p.person_id=mp.person_id "
        "WHERE mp.role='actor' GROUP BY p.canonical_name ORDER BY COUNT(DISTINCT mp.movie_id) DESC LIMIT 1").fetchone()[0]
    params = {"title": top_title, "name": None, "genre": None, "year": None}

    rows = []
    for b in parse_blocks():
        sql = b["sql"]
        use = {k: v for k, v in params.items() if (":" + k) in sql}
        t0 = time.time()
        try:
            cur = conn.execute(sql, use)
            n = len(cur.fetchall())
            ms = int((time.time() - t0) * 1000)
            rows.append([b["id"], b["name"], n, ms])
            print(f"{b['id']:4s} {b['name'][:34]:34s} rows={n:6d} {ms:8d}ms", flush=True)
        except Exception as e:
            ms = int((time.time() - t0) * 1000)
            rows.append([b["id"], b["name"], "ERR", ms])
            print(f"{b['id']:4s} {b['name'][:34]:34s} ERROR {type(e).__name__}: {str(e)[:60]}", flush=True)

    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "name", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", OUT)


if __name__ == "__main__":
    main()
