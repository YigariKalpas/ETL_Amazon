# -*- coding: utf-8 -*-
"""生成人工标注辅助表（Markdown）。不输出 predicted 列，避免标注被规则带偏。"""
from __future__ import annotations

import csv
import io
import os
from collections import defaultdict

ROOT = r"E:\ETL_Amazon"
STG = os.path.join(ROOT, "data", "staging")
EVAL = os.path.join(ROOT, "eval")
B = chr(96)


def load(path):
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    movies = {r["movie_id"]: r for r in load(os.path.join(STG, "entities", "movie.csv"))}
    editions = {r["product_id"]: r["movie_id"] for r in load(os.path.join(STG, "entities", "product_edition.csv"))}
    persons = {r["person_id"]: r["canonical_name"] for r in load(os.path.join(STG, "persons", "person.csv"))}
    directors = defaultdict(list)
    actors = defaultdict(list)
    for r in load(os.path.join(STG, "persons", "movie_person.csv")):
        name = persons.get(r["person_id"], r["person_id"])
        if r["role"] == "director":
            directors[r["movie_id"]].append(name)
        else:
            actors[r["movie_id"]].append((int(r.get("billing_order") or 999), name))
    for k in actors:
        actors[k] = [n for _, n in sorted(actors[k])][:3]

    def m_of(asin):
        return editions.get((asin or "").strip(), "")

    def title_of(mid):
        m = movies.get(mid)
        if not m:
            return ""
        y = m.get("release_year") or ""
        t = m.get("canonical_title") or ""
        return ("%s（%s）" % (t, y)) if y else t

    def by_title(t):
        for mid, m in movies.items():
            if (m.get("canonical_title") or "").strip() == (t or "").strip():
                return mid
        return ""

    mv = load(os.path.join(EVAL, "movie_eval_queue.csv"))
    ps = load(os.path.join(EVAL, "person_eval_queue.csv"))
    L = []
    L.append("# 实体匹配标注辅助表")
    L.append("")
    L.append("> 本表只用于辅助判断；**标注请填在 " + B + "eval/movie_eval_queue.csv" + B + " / " + B + "eval/person_eval_queue.csv" + B + " 的 " + B + "label" + B + " 列**。")
    L.append("> 取值：" + B + "same" + B + " / " + B + "different" + B + " / " + B + "uncertain" + B + "。看标题、年份、导演、演员、片长，不要参考规则判定。")
    L.append("")
    L.append("## 一、电影匹配（100 对）")
    L.append("")
    L.append("| # | 标题 A | 标题 B | 导演 A | 导演 B | 演员交并比 | 片长差 | 规则来源 |")
    L.append("|---|---|---|---|---|---:|---:|---|")
    for r in mv:
        ma = m_of(r.get("asin_a")) or by_title(r.get("title_a"))
        mb = m_of(r.get("asin_b")) or by_title(r.get("title_b"))
        ta = title_of(ma) or r.get("title_a", "")
        tb = title_of(mb) or r.get("title_b", "")
        da = "、".join(directors.get(ma, [])[:2]) or "—"
        db = "、".join(directors.get(mb, [])[:2]) or "—"
        cj = r.get("cast_jaccard") or "—"
        rd = r.get("runtime_delta") or "—"
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (r["pair_id"], ta, tb, da, db, cj, rd, r.get("hint", "")))
    L.append("")
    L.append("## 二、人物匹配（100 对）")
    L.append("")
    L.append("| # | 姓名 A | 姓名 B | 原始署名 A | 原始署名 B | 作品数 A/B | 共同作品 | 提示 |")
    L.append("|---|---|---|---|---|---:|---:|---|")
    for r in ps:
        L.append("| %s | %s | %s | %s | %s | %s/%s | %s | %s |" % (
            r["pair_id"], r.get("name_a", ""), r.get("name_b", ""),
            r.get("raw_a", ""), r.get("raw_b", ""),
            r.get("movies_a", "") or "—", r.get("movies_b", "") or "—",
            r.get("shared_movies", "") or "0", r.get("hint", "")))
    L.append("")
    L.append("## 三、标完后")
    L.append("")
    L.append(B * 3)
    L.append(".venv\\Scripts\\python.exe crawler\\evaluate_entity_matching.py")
    L.append(B * 3)
    out = os.path.join(EVAL, "labeling_sheet.md")
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print("sheet -> %s (%d movie, %d person)" % (out, len(mv), len(ps)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
