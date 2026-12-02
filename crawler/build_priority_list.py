# -*- coding: utf-8 -*-
"""【KEY-105】生成按评论数降序的采集优先清单 data/crawler/priority_list.csv。

用途：同样的请求预算下，先采评论多的商品，10 天内可覆盖更多评论
（实测：Top 10,000 覆盖 40.8% 评论；Top 47,106 覆盖 80.0%）。

输入：data/crawler/product_list.csv（253,059 个 ASIN）
      data/staging/reviews/product_review_counts.csv（asin,review_count）
输出：data/crawler/priority_list.csv（asin,source_url,first_line,review_count）

用法：
  python crawler/build_priority_list.py
  # 之后用优先级清单跑采集：
  scripts\crawl_forever.cmd  # wave_loop 传 --list 时需自行指定；见 etl/README.md
"""
from __future__ import annotations

import csv
import io
import os

ROOT = r"E:\ETL_Amazon"
LIST = os.path.join(ROOT, "data", "crawler", "product_list.csv")
COUNTS = os.path.join(ROOT, "data", "staging", "reviews", "product_review_counts.csv")
OUT = os.path.join(ROOT, "data", "crawler", "priority_list.csv")


def main() -> int:
    counts = {}
    if os.path.isfile(COUNTS):
        with io.open(COUNTS, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                a = (r.get("asin") or "").strip()
                if a:
                    try:
                        counts[a] = int(r.get("review_count") or 0)
                    except (TypeError, ValueError):
                        counts[a] = 0

    rows = []
    with io.open(LIST, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            a = (r.get("asin") or "").strip()
            if not a:
                continue
            rows.append([a, r.get("source_url") or "", r.get("first_line") or "",
                         counts.get(a, 0)])

    rows.sort(key=lambda x: -x[3])
    with io.open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["asin", "source_url", "first_line", "review_count"])
        w.writerows(rows)

    total = len(rows)
    acc = 0
    marks = {}
    for i, r in enumerate(rows, 1):
        acc += r[3]
        for m in (1000, 10000, 47106, 78432):
            if m not in marks and i >= m:
                marks[m] = acc
    tot_reviews = acc
    print("products      =", total)
    print("total_reviews =", tot_reviews)
    for m in sorted(marks):
        print("  top %-7d 覆盖评论 %5.1f%%" % (m, 100.0 * marks[m] / max(1, tot_reviews)))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
