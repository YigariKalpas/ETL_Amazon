# -*- coding: utf-8 -*-
"""目标层查询优化：补齐高频查询所需的复合索引并刷新统计信息（ANALYZE）。

背景（本轮排查得到的根因）：
  - L2/L4 类血缘查询要按 (entity_type, entity_id, field_name) 与 source_record_id 定位，
    field_assertion 有 2,300 万行却只有主键索引，实测 21 秒；
  - R5 每次现场聚合 712 万条评论（实测 125 秒），改用建库时已算好的 movie_rating 汇总表；
  - 其余维度查询（分类、发售年、上界年、评分分布）缺少辅助索引。

用法：
  python crawler/optimize_target_db.py             # 建索引 + ANALYZE（可重复执行）
  python crawler/optimize_target_db.py --drop      # 删除本脚本创建的索引（用于测“未优化”基线）
  python crawler/optimize_target_db.py --analyze   # 只刷新统计信息
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import time

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")

INDEXES = [
    ("ix_fa_entity", "CREATE INDEX IF NOT EXISTS ix_fa_entity ON field_assertion(entity_type, entity_id, field_name)"),
    ("ix_fa_source", "CREATE INDEX IF NOT EXISTS ix_fa_source ON field_assertion(source_record_id)"),
    ("ix_fs_entity", "CREATE INDEX IF NOT EXISTS ix_fs_entity ON field_selection(entity_type, entity_id)"),
    ("ix_edition_class", "CREATE INDEX IF NOT EXISTS ix_edition_class ON product_edition(classification)"),
    ("ix_rating_count", "CREATE INDEX IF NOT EXISTS ix_rating_count ON movie_rating(review_count_deduped)"),
    ("ix_review_score", "CREATE INDEX IF NOT EXISTS ix_review_score ON review(score)"),
    ("ix_review_product_score", "CREATE INDEX IF NOT EXISTS ix_review_product_score ON review(product_id, score)"),
    ("ix_review_year", "CREATE INDEX IF NOT EXISTS ix_review_year ON review(review_year)"),
    ("ix_rd_status", "CREATE INDEX IF NOT EXISTS ix_rd_status ON release_date(status, inferred_bound_year)"),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB)
    ap.add_argument("--drop", action="store_true", help="删除索引后退出（用于基线测量）")
    ap.add_argument("--analyze", action="store_true", help="只执行 ANALYZE")
    ap.add_argument("--no-analyze", action="store_true")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db, timeout=180)
    conn.execute("PRAGMA busy_timeout=180000")
    conn.execute("PRAGMA temp_store=FILE")

    if args.drop:
        for name, _ in INDEXES:
            t0 = time.time()
            conn.execute("DROP INDEX IF EXISTS %s" % name)
            print("dropped", name, int((time.time() - t0) * 1000), "ms", flush=True)
        conn.commit()
        conn.close()
        return 0

    if not args.analyze:
        for name, ddl in INDEXES:
            t0 = time.time()
            conn.execute(ddl)
            conn.commit()
            print("index", name, int((time.time() - t0) * 1000), "ms", flush=True)

    if not args.no_analyze:
        t0 = time.time()
        conn.execute("ANALYZE")
        conn.commit()
        print("analyze", int((time.time() - t0) * 1000), "ms", flush=True)

    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print("indexes:", names, flush=True)
    for t in ("movie", "product_edition", "person", "movie_person", "release_date", "movie_rating",
              "field_assertion", "field_selection", "review"):
        print("%-18s %s rows" % (t, conn.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]), flush=True)
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
