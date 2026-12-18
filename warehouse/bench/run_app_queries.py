# -*- coding: utf-8 -*-
"""执行 sql/app_queries.sql 中的查询（时间维度 / 常见统计 / 结果查询 / 血缘查询）。

参数自动取样：对有 :placeholder 的查询，从库里取一条真实样本值代入，保证可执行、可复现。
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
    blocks, cur = [], None
    with io.open(SQL_FILE, encoding="utf-8") as fh:
        for line in fh:
            m = HEAD.match(line.strip())
            if m:
                cur = {"id": m.group(1), "name": m.group(2).strip(), "sql": []}
                blocks.append(cur)
                continue
            if cur is None or line.strip().startswith("--"):
                continue
            cur["sql"].append(line)
            if line.strip().endswith(";"):
                cur["sql"] = "".join(cur["sql"]).strip().rstrip(";")
                cur = None
    return [b for b in blocks if b["sql"]]


def sample_params(conn):
    """为 :placeholder 准备真实样本值；查不到时给 None（查询内一般用 IS NULL 兼容）。"""
    def one(sql, default=None):
        try:
            row = conn.execute(sql).fetchone()
            return row[0] if row and row[0] is not None else default
        except Exception:
            return default

    sel = conn.execute(
        "SELECT entity_id, field_name FROM field_selection WHERE entity_type='movie' "
        "ORDER BY field_name LIMIT 1").fetchone()
    movie_id, field_name = (sel[0], sel[1]) if sel else (None, None)
    return {
        "title": one("SELECT canonical_title FROM movie ORDER BY edition_count DESC LIMIT 1"),
        "name": None,
        "person_name": one(
            "SELECT p.canonical_name FROM person p JOIN movie_person mp ON mp.person_id=p.person_id "
            "WHERE mp.role='director' GROUP BY p.person_id ORDER BY COUNT(*) DESC LIMIT 1"),
        "genre": None,
        "year": None,
        "movie_id": movie_id,
        "field_name": field_name,
        "asin": one("SELECT product_id FROM product_edition LIMIT 1"),
        "source_record_id": one("SELECT source_record_id FROM field_assertion LIMIT 1"),
        "person_id": one("SELECT person_id FROM person_alias LIMIT 1"),
        "review_id": one("SELECT review_id FROM review LIMIT 1"),
        "limit": -1,        # 全量：不再对 :limit 参数抽样（SQLite 中 LIMIT -1 = 不限行）
    }


def main():
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=120)
    conn.execute("PRAGMA temp_store=FILE")
    params = sample_params(conn)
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
            print("%-4s %-40s rows=%6d %8dms" % (b["id"], b["name"][:38], n, ms), flush=True)
        except Exception as e:
            ms = int((time.time() - t0) * 1000)
            rows.append([b["id"], b["name"], "ERR", ms])
            print("%-4s %-40s ERROR %s: %s" % (b["id"], b["name"][:38],
                                               type(e).__name__, str(e)[:70]), flush=True)

    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "name", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", OUT)


if __name__ == "__main__":
    main()
