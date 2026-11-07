# -*- coding: utf-8 -*-
"""执行 sql/required_queries.sql 中的全部查询，并自动从目标层取样参数。

用途：作业 §九 要求的 4 类血缘查询 + §十 要求的 5 个结果查询，一次性现场验证。
用法：
  python crawler/run_required_queries.py
  python crawler/run_required_queries.py --db data/target/target.db
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys

ROOT = r"E:\ETL_Amazon"
SQL_FILE = os.path.join(ROOT, "sql", "required_queries.sql")
DEFAULT_DB = os.path.join(ROOT, "data", "target", "target.db")


def load_queries(path):
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    # 去掉行注释后按分号切分
    lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("--")]
    body = "\n".join(lines)
    return [q.strip() for q in body.split(";") if q.strip()]


def sample_params(conn):
    p = {"limit": 5}
    row = conn.execute("SELECT movie_id FROM product_edition GROUP BY movie_id "
                       "ORDER BY COUNT(*) DESC LIMIT 1").fetchone()
    p["movie_id"] = row[0] if row else ""
    row = conn.execute("SELECT field_name FROM field_selection WHERE entity_type='movie' LIMIT 1").fetchone()
    p["field_name"] = row[0] if row else "canonical_title"
    row = conn.execute("SELECT product_id FROM product_edition LIMIT 1").fetchone()
    p["asin"] = row[0] if row else ""
    row = conn.execute("SELECT review_id FROM review LIMIT 1").fetchone()
    p["review_id"] = row[0] if row else ""
    row = conn.execute("SELECT source_record_id FROM field_assertion "
                       "WHERE entity_type='product' LIMIT 1").fetchone()
    p["source_record_id"] = row[0] if row else ""
    row = conn.execute("SELECT person_id FROM movie_person WHERE role='director' LIMIT 1").fetchone()
    p["person_id"] = row[0] if row else ""
    row = conn.execute("SELECT canonical_name FROM person WHERE person_id=?",
                       (p["person_id"],)).fetchone() if p["person_id"] else None
    p["person_name"] = row[0] if row else ""
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--sql", default=SQL_FILE)
    args = ap.parse_args(argv)
    if not os.path.isfile(args.db):
        print("目标库不存在：%s" % args.db)
        return 2
    queries = load_queries(args.sql)
    conn = sqlite3.connect("file:%s?mode=ro" % args.db, uri=True)
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.row_factory = sqlite3.Row
    params = sample_params(conn)
    print("取样参数：%s" % {k: (str(v)[:40]) for k, v in params.items()})
    print("=" * 78)
    ok = 0
    for i, q in enumerate(queries, 1):
        head = " ".join(q.split())[:70]
        print("\n[%02d] %s..." % (i, head))
        try:
            cur = conn.execute(q, params)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
            print("     " + " | ".join(cols))
            for r in rows[:6]:
                print("     " + " | ".join("" if v is None else str(v)[:38] for v in tuple(r)))
            print("     (%d rows)" % len(rows))
            ok += 1
        except sqlite3.Error as exc:
            print("     SQL 错误：%s" % exc)
    conn.close()
    print("\n" + "=" * 78)
    print("执行成功 %d / %d 条查询" % (ok, len(queries)))
    return 0 if ok == len(queries) else 1


if __name__ == "__main__":
    sys.exit(main())
