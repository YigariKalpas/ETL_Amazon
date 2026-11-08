# -*- coding: utf-8 -*-
"""生成实体匹配评价集骨架（待人工标注）。

作业 §十 要求：电影与人物各 >=100 对人工标注样本，含应合并/不应合并，
覆盖同名、翻拍、合集、缩写、同名人物等难例；规则开发与评价样本分离。

本脚本只做**抽样与建表**，不写标签；标签由人填 label 列：
  same / different / uncertain
predicted 列是当前规则的判定（same/different/abstain），供之后算 P/R/F1。

用法：
  python crawler/build_eval_sample.py
  python crawler/build_eval_sample.py --movie-n 100 --person-n 100 --seed 20261108
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import random
import sqlite3

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "eval")
SAME_NAME = os.path.join(ROOT, "data", "staging", "persons", "same_name_review.csv")


def q(conn, sql, args=()):
    return conn.execute(sql, args).fetchall()


def movie_pairs(conn, n, rnd):
    rows = q(conn, """
        SELECT md.decision, md.rule_id, md.asin_a, md.asin_b, md.title_ratio,
               md.cast_jaccard, md.runtime_delta, md.year_a, md.year_b,
               COALESCE(ea.movie_id,''), COALESCE(eb.movie_id,''),
               COALESCE(ma.canonical_title,''), COALESCE(mb.canonical_title,'')
        FROM merge_decision md
        LEFT JOIN product_edition ea ON ea.product_id=md.asin_a
        LEFT JOIN product_edition eb ON eb.product_id=md.asin_b
        LEFT JOIN movie ma ON ma.movie_id=ea.movie_id
        LEFT JOIN movie mb ON mb.movie_id=eb.movie_id
    """)
    pos = [r for r in rows if r[0] == "auto"]
    neg = [r for r in rows if r[0] == "reject"]
    review = [r for r in rows if r[0] == "review"]
    rnd.shuffle(pos); rnd.shuffle(neg); rnd.shuffle(review)
    n_pos = min(len(pos), max(1, int(n * 0.35)))
    n_neg = min(len(neg), max(1, int(n * 0.35)))
    n_rev = min(len(review), n - n_pos - n_neg)
    picked = pos[:n_pos] + neg[:n_neg] + review[:n_rev]

    # 难例：同名不同作品（同一 norm 标题但 movie_id 不同）
    hard = q(conn, """
        SELECT a.movie_id, b.movie_id, a.canonical_title, b.canonical_title,
               a.release_year, b.release_year
        FROM movie a JOIN movie b ON a.norm_title=b.norm_title AND a.movie_id<b.movie_id
        WHERE a.norm_title IS NOT NULL AND a.norm_title<>''
    """)
    rnd.shuffle(hard)
    hard = hard[:max(0, n - len(picked))]

    out = []
    for i, r in enumerate(picked, 1):
        out.append({
            "pair_id": "MV-%03d" % i,
            "source": r[1] if r[0] != "review" else r[1] + "/review",
            "asin_a": r[2], "asin_b": r[3],
            "title_a": r[11], "title_b": r[12],
            "year_a": r[7] or "", "year_b": r[8] or "",
            "cast_jaccard": "" if r[5] is None else r[5],
            "runtime_delta": "" if r[6] is None else r[6],
            "predicted": "same" if r[0] == "auto" else ("abstain" if r[0] == "review" else "different"),
            "hint": r[1],
            "label": "",
        })
    for j, r in enumerate(hard, len(out) + 1):
        out.append({
            "pair_id": "MV-%03d" % j,
            "source": "same_norm_title",
            "asin_a": "", "asin_b": "",
            "title_a": r[2], "title_b": r[3],
            "year_a": r[4] or "", "year_b": r[5] or "",
            "cast_jaccard": "", "runtime_delta": "",
            "predicted": "different",
            "hint": "same_title_different_movie",
            "label": "",
        })
    return out[:n]


def person_pairs(conn, n, rnd):
    rows = []
    if os.path.isfile(SAME_NAME):
        with io.open(SAME_NAME, encoding="utf-8-sig", newline="") as fh:
            for i, r in enumerate(csv.DictReader(fh), 1):
                rows.append({
                    "pair_id": "PS-%03d" % i,
                    "source": "same_name_candidate",
                    "name_a": r.get("name_a", ""), "name_b": r.get("name_b", ""),
                    "raw_a": r.get("raw_a", ""), "raw_b": r.get("raw_b", ""),
                    "movies_a": r.get("movies_a", ""), "movies_b": r.get("movies_b", ""),
                    "shared_movies": r.get("shared_movies", ""),
                    "predicted": "different",
                    "hint": "surname_or_initial_candidate",
                    "label": "",
                })
    # 补充：同姓候选（规则未合并的保守区）
    if len(rows) < n:
        persons = q(conn, "SELECT person_id, canonical_name FROM person WHERE canonical_name IS NOT NULL")
        by_last = {}
        for pid, name in persons:
            parts = name.lower().replace(".", " ").split()
            if len(parts) < 2:
                continue
            by_last.setdefault(parts[-1], []).append((pid, name))
        cands = []
        for last, items in by_last.items():
            if 2 <= len(items) <= 40:
                for i in range(len(items) - 1):
                    cands.append((items[i], items[i + 1]))
        rnd.shuffle(cands)
        k = len(rows)
        for a, b in cands:
            if len(rows) >= n:
                break
            k += 1
            rows.append({
                "pair_id": "PS-%03d" % k,
                "source": "shared_surname",
                "name_a": a[1], "name_b": b[1],
                "raw_a": a[1], "raw_b": b[1],
                "movies_a": "", "movies_b": "", "shared_movies": "",
                "predicted": "different",
                "hint": "same_surname_no_shared_evidence",
                "label": "",
            })
    return rows[:n]


def write_csv(path, rows):
    if not rows:
        return
    cols = list(rows[0].keys())
    with io.open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--movie-n", type=int, default=100)
    ap.add_argument("--person-n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261108)
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    rnd = random.Random(args.seed)
    conn = sqlite3.connect("file:%s?mode=ro" % args.db, uri=True)
    conn.execute("PRAGMA temp_store=MEMORY")
    mv = movie_pairs(conn, args.movie_n, rnd)
    ps = person_pairs(conn, args.person_n, rnd)
    conn.close()
    mvp = os.path.join(args.out, "movie_eval_queue.csv")
    psp = os.path.join(args.out, "person_eval_queue.csv")
    write_csv(mvp, mv)
    write_csv(psp, ps)
    print("movie_pairs  = %d -> %s" % (len(mv), mvp))
    print("person_pairs = %d -> %s" % (len(ps), psp))
    print("标签列 label 取值：same / different / uncertain")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
