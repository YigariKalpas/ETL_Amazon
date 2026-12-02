# -*- coding: utf-8 -*-
"""生成极简人工复核表 eval/review_min.csv。

只列需要确认的条目（电影 uncertain+different+少量 same 抽查；人物 uncertain+same+少量 different 抽查）。
列：编号, 类型, A, B, 参考, 判断(s/d/u)
判断留空 = 保持现状。
"""
from __future__ import annotations

import csv
import io
import os
import random
from collections import defaultdict

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")
STG = os.path.join(ROOT, "data", "staging")


def load(p):
    if not os.path.isfile(p):
        return []
    with io.open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    movies = {r["movie_id"]: r for r in load(os.path.join(STG, "entities", "movie.csv"))}
    editions = {r["product_id"]: r["movie_id"] for r in load(os.path.join(STG, "entities", "product_edition.csv"))}
    persons = {r["person_id"]: r["canonical_name"] for r in load(os.path.join(STG, "persons", "person.csv"))}
    directors = defaultdict(list)
    for r in load(os.path.join(STG, "persons", "movie_person.csv")):
        if r["role"] == "director":
            directors[r["movie_id"]].append(persons.get(r["person_id"], r["person_id"]))

    mv = load(os.path.join(EVAL, "movie_eval_queue.csv"))
    ps = load(os.path.join(EVAL, "person_eval_queue.csv"))

    def m_of(a):
        return editions.get((a or "").strip(), "")

    def title(mid, fb):
        m = movies.get(mid)
        return m["canonical_title"] if m else fb

    rows = []
    rnd = random.Random(20261108)
    for r in mv:
        lab = r["label"]
        if lab not in ("uncertain", "different"):
            continue
        ma, mb = m_of(r.get("asin_a")), m_of(r.get("asin_b"))
        da = "、".join(directors.get(ma, [])[:1]) or "-"
        db = "、".join(directors.get(mb, [])[:1]) or "-"
        rows.append([r["pair_id"], "电影", title(ma, r["title_a"]), title(mb, r["title_b"]),
                     "导演 %s / %s" % (da, db), ""])
    for r in rnd.sample([x for x in mv if x["label"] == "same"], 8):
        ma, mb = m_of(r.get("asin_a")), m_of(r.get("asin_b"))
        rows.append([r["pair_id"], "电影(抽查)", title(ma, r["title_a"]), title(mb, r["title_b"]),
                     "导演 %s / %s" % ("、".join(directors.get(ma, [])[:1]) or "-",
                                       "、".join(directors.get(mb, [])[:1]) or "-"), ""])

    for r in ps:
        lab = r["label"]
        if lab not in ("uncertain", "same"):
            continue
        rows.append([r["pair_id"], "人物", r.get("raw_a") or r["name_a"], r.get("raw_b") or r["name_b"],
                     "共同作品 %s" % (r.get("shared_movies") or "0"), ""])
    for r in rnd.sample([x for x in ps if x["label"] == "different"], 8):
        rows.append([r["pair_id"], "人物(抽查)", r.get("raw_a") or r["name_a"], r.get("raw_b") or r["name_b"],
                     "共同作品 %s" % (r.get("shared_movies") or "0"), ""])

    out = os.path.join(EVAL, "review_min.csv")
    with io.open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["编号", "类型", "A", "B", "参考", "判断(s/d/u)"])
        w.writerows(rows)
    print("rows:", len(rows), "->", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
