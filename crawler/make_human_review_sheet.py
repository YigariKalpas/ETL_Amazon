# -*- coding: utf-8 -*-
"""生成人工复核清单：列出 uncertain / different 的对，供人工确认标签。"""
from __future__ import annotations

import csv
import io
import os
import random
from collections import defaultdict

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")
STG = os.path.join(ROOT, "data", "staging")
B = chr(96)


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

    def t_of(mid, fallback):
        m = movies.get(mid)
        if not m:
            return fallback
        y = m.get("release_year") or ""
        return ("%s（%s）" % (m.get("canonical_title"), y)) if y else m["canonical_title"]

    L = []
    L.append("# 人工复核清单（评价集标签确认）")
    L.append("")
    L.append("> 用途：确认 " + B + "eval/movie_eval_queue.csv" + B + " / " + B + "eval/person_eval_queue.csv" + B + " 的 " + B + "label" + B + "。")
    L.append("> 只需关注本表列出的条目；确认后把对应行的 label 改成 " + B + "same" + B + " / " + B + "different" + B + " / " + B + "uncertain" + B + " 即可。")
    L.append("")

    for title, label in (("一、电影：不确定（uncertain）", "uncertain"),
                         ("二、电影：判为不同（different）", "different")):
        L.append("## " + title)
        L.append("")
        L.append("| # | 标题 A | 标题 B | 导演 A | 导演 B | 规则 | 当前 |")
        L.append("|---|---|---|---|---|---|---|")
        for r in mv:
            if r["label"] != label:
                continue
            ma, mb = m_of(r.get("asin_a")), m_of(r.get("asin_b"))
            L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                r["pair_id"], t_of(ma, r.get("title_a", "")), t_of(mb, r.get("title_b", "")),
                "、".join(directors.get(ma, [])[:2]) or "—",
                "、".join(directors.get(mb, [])[:2]) or "—",
                r.get("hint", ""), r["label"]))
        L.append("")

    L.append("## 三、电影：判为相同（same）抽查 10 条")
    L.append("")
    same = [r for r in mv if r["label"] == "same"]
    rnd = random.Random(20261108)
    for r in rnd.sample(same, min(10, len(same))):
        ma, mb = m_of(r.get("asin_a")), m_of(r.get("asin_b"))
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["pair_id"], t_of(ma, r.get("title_a", "")), t_of(mb, r.get("title_b", "")),
            "、".join(directors.get(ma, [])[:2]) or "—",
            "、".join(directors.get(mb, [])[:2]) or "—",
            r.get("hint", ""), r["label"]))
    L.append("")

    L.append("## 四、人物：全部 100 对")
    L.append("")
    L.append("| # | 姓名 A | 姓名 B | 原始署名 | 共同作品 | 当前 |")
    L.append("|---|---|---|---|---:|---|")
    for r in ps:
        L.append("| %s | %s | %s | %s / %s | %s | %s |" % (
            r["pair_id"], r.get("name_a", ""), r.get("name_b", ""),
            r.get("raw_a", ""), r.get("raw_b", ""),
            r.get("shared_movies", "") or "0", r["label"]))
    L.append("")
    L.append("## 五、确认后")
    L.append("")
    L.append(B * 3)
    L.append(".venv\\Scripts\\python.exe crawler\\check_eval_labels.py")
    L.append(".venv\\Scripts\\python.exe crawler\\evaluate_entity_matching.py")
    L.append(B * 3)

    out = os.path.join(EVAL, "human_review_sheet.md")
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print("review sheet -> %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
