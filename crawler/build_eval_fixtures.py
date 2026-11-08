# -*- coding: utf-8 -*-
"""生成作业 §十 要求的固定验收样本（7 类难例），供离线端到端复核。

输出到 eval/fixtures/：
  multi_edition.csv   跨版本合并
  person_alias.csv    人物别名
  non_movie.csv       非电影
  boxset.csv          合集
  inferred_date.csv   缺失/推断上映
  source_conflict.csv 来源冲突
  crawl_failure.csv   采集失败
  expected.json       期望值（供 check_fixtures.py 校验）
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
OUT = os.path.join(ROOT, "eval", "fixtures")


def w(path, header, rows):
    with io.open(path, "w", encoding="utf-8-sig", newline="") as fh:
        cw = csv.writer(fh)
        cw.writerow(header)
        cw.writerows(rows)


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    c.execute("PRAGMA temp_store=MEMORY")
    exp = {}

    multi = c.execute("""
        SELECT m.movie_id, m.canonical_title, m.edition_count,
               (SELECT GROUP_CONCAT(product_id, '|') FROM product_edition e WHERE e.movie_id=m.movie_id)
        FROM movie m WHERE m.edition_count>1 ORDER BY m.edition_count DESC LIMIT 12
    """).fetchall()
    w(os.path.join(OUT, "multi_edition.csv"),
      ["movie_id", "canonical_title", "edition_count", "product_ids"], multi)
    exp["multi_edition"] = {"min_rows": 5, "rule": "每个 movie_id 的 edition_count >= 2"}

    alias = c.execute("""
        SELECT p.person_id, p.canonical_name, COUNT(*) n, GROUP_CONCAT(pa.alias_raw, '|')
        FROM person p JOIN person_alias pa ON pa.person_id=p.person_id
        GROUP BY p.person_id HAVING n>1 ORDER BY n DESC LIMIT 12
    """).fetchall()
    w(os.path.join(OUT, "person_alias.csv"),
      ["person_id", "canonical_name", "alias_count", "aliases"], alias)
    exp["person_alias"] = {"min_rows": 5}

    classes = ("music", "sport", "other", "pending")
    non = c.execute("SELECT product_id, classification, labels, collection_status "
                    "FROM product_classification WHERE classification IN (%s) LIMIT 20"
                    % ",".join("?" * len(classes)), classes).fetchall()
    w(os.path.join(OUT, "non_movie.csv"),
      ["product_id", "classification", "labels", "collection_status"], non)
    exp["non_movie"] = {"min_rows": 10, "rule": "这些产品不得出现在 product_edition"}

    box = c.execute("SELECT product_id, member_index, member_title_raw, status "
                    "FROM boxset_member_candidate LIMIT 15").fetchall()
    w(os.path.join(OUT, "boxset.csv"),
      ["product_id", "member_index", "member_title_raw", "status"], box)
    exp["boxset"] = {"min_rows": 5}

    inf = c.execute("SELECT rd.movie_id, m.canonical_title, rd.value_year, rd.precision, rd.status, rd.condition "
                    "FROM release_date rd JOIN movie m ON m.movie_id=rd.movie_id "
                    "WHERE rd.status IN ('inferred','missing') LIMIT 15").fetchall()
    w(os.path.join(OUT, "inferred_date.csv"),
      ["movie_id", "canonical_title", "value_year", "precision", "status", "condition"], inf)
    exp["inferred_date"] = {"min_rows": 5, "rule": "inferred 不得带 value_date，不得补 1 月 1 日"}

    conf = c.execute("SELECT entity_type, entity_id, issue_type, detail FROM quality_issue "
                     "WHERE issue_type LIKE 'source_conflict%' LIMIT 15").fetchall()
    w(os.path.join(OUT, "source_conflict.csv"),
      ["entity_type", "entity_id", "issue_type", "detail"], conf)
    exp["source_conflict"] = {"min_rows": 5}

    fail = c.execute("SELECT source_record_id, status, http_status, note FROM source_record "
                     "WHERE status IN ('not_found','parse_failed','timeout','validation_page') LIMIT 15").fetchall()
    w(os.path.join(OUT, "crawl_failure.csv"),
      ["source_record_id", "status", "http_status", "note"], fail)
    exp["crawl_failure"] = {"min_rows": 5}

    with io.open(os.path.join(OUT, "expected.json"), "w", encoding="utf-8") as fh:
        json.dump(exp, fh, ensure_ascii=False, indent=2)
    c.close()
    print("fixtures -> %s" % OUT)
    for k, v in exp.items():
        print("  %-16s min_rows=%s" % (k, v.get("min_rows")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
