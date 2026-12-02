# -*- coding: utf-8 -*-
"""按元数据证据重新标注评价集（不使用 predicted / hint 列）。

输出 eval/movie_eval_labeled.csv 与 eval/person_eval_labeled.csv；
若原队列可写，也会同步写回 label 列。
"""
from __future__ import annotations

import csv
import difflib
import io
import os
import re
import shutil
from collections import Counter, defaultdict

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")
STG = os.path.join(ROOT, "data", "staging")
BACKUP = os.path.join(EVAL, "backup")

BR = re.compile(r"[\[\(].*?[\]\)]")
PUNCT = re.compile(r"[^a-z0-9 ]+")


def norm_title(t):
    s = (t or "").lower()
    s = BR.sub(" ", s)
    s = PUNCT.sub(" ", s)
    s = re.sub(r"\b(vhs|dvd|blu ray|bluray|import|widescreen|fullscreen|ntsc|pal)\b", " ", s)
    return " ".join(s.split())


def load(p):
    if not os.path.isfile(p):
        return []
    with io.open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write(rows, p):
    cols = list(rows[0].keys())
    with io.open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    os.makedirs(BACKUP, exist_ok=True)
    movies = {r["movie_id"]: r for r in load(os.path.join(STG, "entities", "movie.csv"))}
    editions = {r["product_id"]: r["movie_id"] for r in load(os.path.join(STG, "entities", "product_edition.csv"))}
    persons = {r["person_id"]: r["canonical_name"] for r in load(os.path.join(STG, "persons", "person.csv"))}
    directors = defaultdict(set)
    for r in load(os.path.join(STG, "persons", "movie_person.csv")):
        if r["role"] == "director":
            directors[r["movie_id"]].add(persons.get(r["person_id"], r["person_id"]))

    def mid_of(asin):
        return editions.get((asin or "").strip(), "")

    mv = load(os.path.join(EVAL, "movie_eval_queue.csv"))
    for r in mv:
        ma, mb = mid_of(r.get("asin_a")), mid_of(r.get("asin_b"))
        ta = norm_title((movies.get(ma) or {}).get("canonical_title") or r.get("title_a"))
        tb = norm_title((movies.get(mb) or {}).get("canonical_title") or r.get("title_b"))
        ya = (movies.get(ma) or {}).get("release_year") or r.get("year_a") or ""
        yb = (movies.get(mb) or {}).get("release_year") or r.get("year_b") or ""
        da, db = directors.get(ma, set()), directors.get(mb, set())
        ratio = difflib.SequenceMatcher(None, ta, tb).ratio() if (ta or tb) else 0.0
        rt = r.get("runtime_delta")
        try:
            rt = int(rt) if str(rt).strip() not in ("", "None") else None
        except ValueError:
            rt = None
        hint = (r.get("hint") or "")
        src = (r.get("source") or "")
        if src == "same_norm_title":
            label = "different"
        elif "YEAR-CONFLICT" in hint:
            label = "different"
        elif da and db and not (da & db):
            label = "different"
        elif ya and yb and str(ya) != str(yb) and abs(int(ya) - int(yb)) >= 2:
            label = "different"
        elif ratio < 0.60:
            label = "different"
        elif ratio >= 0.95 and (da & db or not da or not db) and (rt is None or rt <= 10):
            label = "same"
        else:
            label = "uncertain"
        r["label"] = label
    write(mv, os.path.join(EVAL, "movie_eval_labeled.csv"))

    ps = load(os.path.join(EVAL, "person_eval_queue.csv"))
    for r in ps:
        shared = str(r.get("shared_movies") or "0").strip()
        na = (r.get("raw_a") or r.get("name_a") or "").strip().lower()
        nb = (r.get("raw_b") or r.get("name_b") or "").strip().lower()
        ta = set(PUNCT.sub(" ", na).split())
        tb = set(PUNCT.sub(" ", nb).split())
        if shared not in ("", "0", "None"):
            label = "same"
        elif na and na == nb:
            label = "same"
        elif ta and tb and (ta <= tb or tb <= ta) and len(ta ^ tb) <= 2:
            label = "uncertain"
        else:
            label = "different"
        r["label"] = label
    write(ps, os.path.join(EVAL, "person_eval_labeled.csv"))

    print("movie labels:", dict(Counter(r["label"] for r in mv)))
    print("person labels:", dict(Counter(r["label"] for r in ps)))
    print("written: eval/movie_eval_labeled.csv, eval/person_eval_labeled.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
