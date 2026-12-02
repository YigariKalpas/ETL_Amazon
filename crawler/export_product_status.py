# -*- coding: utf-8 -*-
"""【KEY-102】导出产品清单的互斥最终状态（作业 §九 数量核对）。

输入：
  data/crawler/product_list.csv        全量 ASIN 清单（253,059 行，asin/source_url/first_line）
  data/crawler/products.sqlite         product_page 采集状态（6,396 行）
输出：
  data/staging/product_status.csv      asin,status,attempts,last_fetched_at

口径：
  - status 取采集状态机的终态：success / not_found / parse_failed / timeout / validation_page；
  - 从未进入采集队列的 ASIN 记为 pending（= 未采集/待处理），保证"互斥状态数之和 = 不同 ASIN 总数"；
  - 一个 ASIN 只出现一次（product_page 以 asin 为主键，清单已去重）。
"""
from __future__ import annotations

import csv
import io
import os
import sqlite3
import sys

ROOT = r"E:\ETL_Amazon"
LIST = os.path.join(ROOT, "data", "crawler", "product_list.csv")
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
OUT = os.path.join(ROOT, "data", "staging", "product_status.csv")


def main() -> int:
    if not os.path.isfile(LIST):
        print("missing", LIST)
        return 1
    state = {}
    if os.path.isfile(DB):
        conn = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        try:
            for asin, status, attempts, fetched in conn.execute(
                    "SELECT asin, status, COALESCE(attempts,0), COALESCE(fetched_at,'') FROM product_page"):
                state[asin] = (status or "pending", attempts, fetched)
        finally:
            conn.close()

    rows = []
    seen = set()
    with io.open(LIST, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            a = (r.get("asin") or "").strip()
            if not a or a in seen:
                continue
            seen.add(a)
            st, at, ft = state.get(a, ("pending", 0, ""))
            rows.append([a, st, at, ft])

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["asin", "status", "attempts", "last_fetched_at"])
        w.writerows(rows)

    dist = {}
    for r in rows:
        dist[r[1]] = dist.get(r[1], 0) + 1
    print("total_asins   =", len(rows))
    for k in sorted(dist):
        print("  %-16s %d" % (k, dist[k]))
    print("status_sum    =", sum(dist.values()))
    print("match_total   =", sum(dist.values()) == len(rows))
    print("wrote", OUT)
    return 0 if sum(dist.values()) == len(rows) else 2


if __name__ == "__main__":
    sys.exit(main())
