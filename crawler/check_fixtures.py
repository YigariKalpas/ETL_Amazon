# -*- coding: utf-8 -*-
"""校验固定验收样本仍与目标层一致（离线端到端复核的一部分）。

用法：
  python crawler/check_fixtures.py
退出码 0 = 全部通过。
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import sys

ROOT = r"E:\ETL_Amazon"
FIX = os.path.join(ROOT, "eval", "fixtures")
DB = os.path.join(ROOT, "data", "target", "target.db")


def rows(name):
    p = os.path.join(FIX, name)
    if not os.path.isfile(p):
        return None
    with io.open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    if not os.path.isfile(DB):
        print("目标库不存在：%s" % DB)
        return 2
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    c.execute("PRAGMA temp_store=MEMORY")
    checks = []
    ok = True

    m = rows("multi_edition.csv")
    if m is not None:
        bad = 0
        for r in m:
            n = c.execute("SELECT COUNT(*) FROM product_edition WHERE movie_id=?", (r["movie_id"],)).fetchone()[0]
            if n < 2 or n != int(r["edition_count"]):
                bad += 1
        checks.append(("multi_edition", len(m) >= 5 and bad == 0, "rows=%d bad=%d" % (len(m), bad)))
        ok = ok and checks[-1][1]

    a = rows("person_alias.csv")
    if a is not None:
        bad = sum(1 for r in a if c.execute("SELECT COUNT(*) FROM person_alias WHERE person_id=?", (r["person_id"],)).fetchone()[0] < 2)
        checks.append(("person_alias", len(a) >= 5 and bad == 0, "rows=%d bad=%d" % (len(a), bad)))
        ok = ok and checks[-1][1]

    n = rows("non_movie.csv")
    if n is not None:
        leaked = sum(1 for r in n if c.execute("SELECT COUNT(*) FROM product_edition WHERE product_id=?", (r["product_id"],)).fetchone()[0] > 0)
        checks.append(("non_movie", len(n) >= 10 and leaked == 0, "rows=%d leaked_into_edition=%d" % (len(n), leaked)))
        ok = ok and checks[-1][1]

    b = rows("boxset.csv")
    if b is not None:
        checks.append(("boxset", len(b) >= 5, "rows=%d" % len(b)))
        ok = ok and checks[-1][1]

    d = rows("inferred_date.csv")
    if d is not None:
        bad = 0
        for r in d:
            row = c.execute("SELECT status, value_date, precision FROM release_date WHERE movie_id=?", (r["movie_id"],)).fetchone()
            if not row or row[0] not in ("inferred", "missing"):
                bad += 1
            elif row[0] == "inferred" and row[1]:
                bad += 1  # inferred 不应有精确日期
        checks.append(("inferred_date", len(d) >= 5 and bad == 0, "rows=%d bad=%d" % (len(d), bad)))
        ok = ok and checks[-1][1]

    s = rows("source_conflict.csv")
    if s is not None:
        checks.append(("source_conflict", len(s) >= 5, "rows=%d" % len(s)))
        ok = ok and checks[-1][1]

    f = rows("crawl_failure.csv")
    if f is not None:
        checks.append(("crawl_failure", len(f) >= 5, "rows=%d" % len(f)))
        ok = ok and checks[-1][1]

    c.close()
    print("=" * 60)
    for name, passed, detail in checks:
        print("  [%s] %-16s %s" % ("OK " if passed else "FAIL", name, detail))
    print("=" * 60)
    print("结果: " + ("全部通过" if ok else "存在失败项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
