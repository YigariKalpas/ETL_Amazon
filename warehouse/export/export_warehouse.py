# -*- coding: utf-8 -*-
"""从关系型目标层导出三存储所需的 CSV。

产出：
  warehouse/data/movie.csv
  warehouse/data/product_edition.csv
  warehouse/data/person.csv
  warehouse/data/movie_person.csv
  warehouse/data/release_date.csv
  warehouse/data/product_classification.csv
  warehouse/data/review/year=YYYY/review.csv      (按评论年份分区)
"""
from __future__ import annotations

import csv
import os
import sqlite3

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "warehouse", "data")

SIMPLE = {
    "movie": "SELECT movie_id, canonical_title, norm_title, work_type, release_year, status, edition_count FROM movie",
    "product_edition": ("SELECT product_id, movie_id, media_format, language, discs, studio, "
                        "product_release_date, product_release_iso, product_release_year, "
                        "classification, breadcrumb_top FROM product_edition"),
    "person": "SELECT person_id, canonical_name, status FROM person",
    "movie_person": "SELECT movie_id, person_id, role, billing_order, source FROM movie_person",
    "release_date": ("SELECT movie_id, value_date, value_year, precision, status, source, method, "
                     "condition, confidence, inferred_bound_date, inferred_bound_year FROM release_date"),
    "product_classification": ("SELECT product_id, classification, labels, review_required, rule_id, "
                               "strength, collection_status FROM product_classification"),
    # 控制台 Spark 引擎实时查询需要（R5/Q22 等），与 movie_rating 表同口径
    "movie_rating": ("SELECT movie_id, review_count_deduped, avg_score, rule_version FROM movie_rating"),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=60)
    conn.execute("PRAGMA temp_store=FILE")   # 600 万评论排序，用磁盘临时文件避免吃满内存

    for name, sql in SIMPLE.items():
        path = os.path.join(OUT, name + ".csv")
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description]
        n = 0
        with open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for row in cur:
                w.writerow(row)
                n += 1
        print("wrote", path, n, flush=True)

    # 评论按年分区（Hive 分区列 year 由目录体现，文件内不再重复）
    base = os.path.join(OUT, "review")
    os.makedirs(base, exist_ok=True)
    cur = conn.execute("""SELECT substr(review_time_iso,1,4) AS y, review_id, product_id, reviewer_id,
                                 score, review_time_epoch, review_time_iso, helpful_num, helpful_den,
                                 summary_len, text_len, record_index, part_file
                          FROM review ORDER BY y""")
    cols = [d[0] for d in cur.description]
    cur_year = None
    fh = w = None
    counts = {}
    for row in cur:
        y = row[0] or "0000"
        if y != cur_year:
            if fh:
                fh.close()
            d = os.path.join(base, "year=" + y)
            os.makedirs(d, exist_ok=True)
            fh = open(os.path.join(d, "review.csv"), "w", encoding="utf-8", newline="")
            w = csv.writer(fh)
            w.writerow(cols[1:])   # 去掉分区列 y
            cur_year = y
        w.writerow(row[1:])
        counts[y] = counts.get(y, 0) + 1
    if fh:
        fh.close()
    print("review partitions:", len(counts), "rows:", sum(counts.values()), flush=True)
    conn.close()


if __name__ == "__main__":
    main()
