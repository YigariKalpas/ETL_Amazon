# -*- coding: utf-8 -*-
"""溯源查询：非电影数据规模 + 哈利波特系列（版本/网页/合并）。

口径说明：
  - 作品类型 work_type：film=电影，series=剧集(TV)，concert/anime/boxset 为周边；
  - 商品分类 classification：movie/movie_weak 属电影，series=TV，其余为音乐/演出/套装等；
  - 哈利波特：按"核心片名"归组（去掉版本/语言/介质括号），统计每个核心作品的版本与网页数。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "warehouse", "trace", "trace_report.json")

HP_PATTERNS = [
    ("sorcerer", r"sorcerer'?s stone"),
    ("chamber", r"chamber of secrets"),
    ("prisoner", r"prisoner of azkaban"),
    ("goblet", r"goblet of fire"),
    ("order", r"order of the phoenix"),
    ("halfblood", r"half[- ]blood prince"),
    ("deathly1", r"deathly hallows part 1|deathly hallows,? part 1"),
    ("deathly2", r"deathly hallows part 2|deathly hallows,? part 2"),
]


def core_key(title: str) -> str:
    t = (title or "").lower()
    for key, pat in HP_PATTERNS:
        if re.search(pat, t):
            return key
    return "other"


def main():
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=60)
    conn.execute("PRAGMA temp_store=FILE")
    q = lambda sql, args=(): conn.execute(sql, args).fetchone()[0]

    res = {"definition": {
        "movie_work_type": "film",
        "tv_work_type": "series",
        "movie_classification": ["movie", "movie_weak"],
        "tv_classification": ["series"],
    }}
    # 1) 非电影数据
    res["products_total"] = q("SELECT COUNT(*) FROM product_classification")
    res["products_movie_class"] = q("SELECT COUNT(*) FROM product_classification WHERE classification IN ('movie','movie_weak')")
    res["products_tv_class"] = q("SELECT COUNT(*) FROM product_classification WHERE classification='series'")
    res["products_non_movie_class"] = res["products_total"] - res["products_movie_class"]
    res["works_total"] = q("SELECT COUNT(*) FROM movie")
    res["works_film"] = q("SELECT COUNT(*) FROM movie WHERE work_type='film'")
    res["works_tv"] = q("SELECT COUNT(*) FROM movie WHERE work_type='series'")
    res["works_non_movie"] = res["works_total"] - res["works_film"]

    # 2) 哈利波特
    rows = conn.execute("""SELECT movie_id, canonical_title, release_year, edition_count, work_type
                           FROM movie WHERE lower(canonical_title) LIKE '%harry potter%'""").fetchall()
    groups = {}
    for mid, title, year, ec, wt in rows:
        groups.setdefault(core_key(title), []).append((mid, title, year, ec))
    res["hp_match_rows"] = len(rows)
    res["hp_core_titles"] = sorted(groups.keys())
    detail = []
    total_ed = total_pages = total_rev = 0
    for key, items in sorted(groups.items()):
        ids = [i[0] for i in items]
        ph = ",".join("?" * len(ids))
        ed = q("SELECT COUNT(*) FROM product_edition WHERE movie_id IN (%s)" % ph, ids)
        pages = q("SELECT COUNT(*) FROM product_edition WHERE movie_id IN (%s) AND snapshot_path IS NOT NULL" % ph, ids)
        rev = q("SELECT COUNT(*) FROM review r JOIN product_edition e ON e.product_id=r.product_id "
                "WHERE e.movie_id IN (%s)" % ph, ids)
        merged = sum(i[3] or 0 for i in items)
        detail.append({"core": key, "works": len(items), "editions": ed, "pages": pages,
                       "reviews": rev, "sum_edition_count": merged})
        total_ed += ed
        total_pages += pages
        total_rev += rev
    res["hp_detail"] = detail
    res["hp_totals"] = {"cores": len(detail), "editions": total_ed, "pages": total_pages, "reviews": total_rev}
    first = next((d for d in detail if d["core"] == "sorcerer"), None)
    res["hp_first_film"] = first

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)

    print("== 非电影数据 ==")
    print(f"  商品 {res['products_total']}: 电影类 {res['products_movie_class']}, 非电影 {res['products_non_movie_class']}"
          f"（其中 TV series {res['products_tv_class']}）")
    print(f"  作品 {res['works_total']}: film {res['works_film']}, TV {res['works_tv']}, 非电影 {res['works_non_movie']}")
    print("== 哈利波特 ==")
    print(f"  匹配到作品行 {res['hp_match_rows']}，归并为 {len(detail)} 个核心作品")
    for d in detail:
        print(f"   {d['core']:10s} works={d['works']:2d} editions={d['editions']:4d} pages={d['pages']:4d} reviews={d['reviews']:6d}")
    if first:
        print(f"  第一部（sorcerer）: editions={first['editions']} pages={first['pages']} reviews={first['reviews']}")
    print("written", OUT)


if __name__ == "__main__":
    main()
