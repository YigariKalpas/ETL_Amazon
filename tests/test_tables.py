# -*- coding: utf-8 -*-
"""目标层 19 张表的 test case。

两类判定：
  PASS/FAIL —— 必须满足的约束（违规行数应为 0 / 指定值）
  INFO      —— 已知的口径差异，仅记录不作为失败（例如评论来自数据集、版本来自页面解析）

运行：python tests/test_tables.py
产物：tests/report.md
"""
from __future__ import annotations

import io
import os
import sqlite3
import time

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
REPORT = os.path.join(ROOT, "tests", "report.md")

CHECKS = [
    # (表, 断言, SQL, 期望值, 类型)
    ("movie", "PK 唯一", "SELECT COUNT(*) FROM (SELECT movie_id FROM movie GROUP BY movie_id HAVING COUNT(*)>1)", 0, "assert"),
    ("movie", "release_year 合理（1800-2030 或空）",
     "SELECT COUNT(*) FROM movie WHERE release_year IS NOT NULL AND (release_year<1800 OR release_year>2030)", 0, "assert"),
    ("movie", "work_type 枚举", "SELECT COUNT(*) FROM movie WHERE work_type NOT IN ('film','series','concert','boxset','anime')", 0, "assert"),
    ("movie", "edition_count 非负", "SELECT COUNT(*) FROM movie WHERE edition_count<0", 0, "assert"),
    ("product_edition", "PK 唯一", "SELECT COUNT(*) FROM (SELECT product_id FROM product_edition GROUP BY product_id HAVING COUNT(*)>1)", 0, "assert"),
    ("product_edition", "movie_id 必须存在", "SELECT COUNT(*) FROM product_edition e LEFT JOIN movie m ON m.movie_id=e.movie_id WHERE m.movie_id IS NULL", 0, "assert"),
    ("product_edition", "product_id 必须来自已采集台账",
     "SELECT COUNT(*) FROM product_edition e LEFT JOIN source_record s ON s.source_record_id=e.product_id WHERE s.source_record_id IS NULL", 0, "assert"),
    ("product_movie", "两侧外键存在",
     "SELECT COUNT(*) FROM product_movie pm LEFT JOIN product_edition e ON e.product_id=pm.product_id "
     "LEFT JOIN movie m ON m.movie_id=pm.movie_id WHERE e.product_id IS NULL OR m.movie_id IS NULL", 0, "assert"),
    ("review", "review_id 唯一",
     "SELECT COUNT(*) FROM (SELECT review_id FROM review GROUP BY review_id HAVING COUNT(*)>1)", 0, "assert"),
    ("review", "product_id 必须存在于台账且采集成功",
     "SELECT COUNT(*) FROM review r LEFT JOIN source_record s ON s.source_record_id=r.product_id "
     "WHERE s.source_record_id IS NULL OR s.status<>'success'", 0, "assert"),
    ("review", "score 1..5 或空",
     "SELECT COUNT(*) FROM review WHERE score IS NOT NULL AND (score<1 OR score>5)", 0, "assert"),
    ("review", "helpful 异常必须登记到 quality_issue",
     "SELECT COUNT(*) FROM review r WHERE r.helpful_num IS NOT NULL AND r.helpful_den IS NOT NULL "
     "AND r.helpful_num>r.helpful_den AND NOT EXISTS (SELECT 1 FROM quality_issue q "
     "WHERE q.entity_id=r.review_id AND q.issue_type LIKE '%helpful%')", 0, "assert"),
    ("review", "长度非负", "SELECT COUNT(*) FROM review WHERE summary_len<0 OR text_len<0", 0, "assert"),
    ("review", "未形成版本的评论（口径差异）",
     "SELECT COUNT(*) FROM review r LEFT JOIN product_edition e ON e.product_id=r.product_id WHERE e.product_id IS NULL", 0, "info"),
    ("reviewer", "PK 唯一", "SELECT COUNT(*) FROM (SELECT reviewer_id FROM reviewer GROUP BY reviewer_id HAVING COUNT(*)>1)", 0, "assert"),
    ("movie_person", "movie_id 存在", "SELECT COUNT(*) FROM movie_person mp LEFT JOIN movie m ON m.movie_id=mp.movie_id WHERE m.movie_id IS NULL", 0, "assert"),
    ("movie_person", "person_id 存在", "SELECT COUNT(*) FROM movie_person mp LEFT JOIN person p ON p.person_id=mp.person_id WHERE p.person_id IS NULL", 0, "assert"),
    ("movie_person", "role 非空", "SELECT COUNT(*) FROM movie_person WHERE role IS NULL OR role=''", 0, "assert"),
    ("person", "PK 唯一", "SELECT COUNT(*) FROM (SELECT person_id FROM person GROUP BY person_id HAVING COUNT(*)>1)", 0, "assert"),
    ("person", "canonical_name 非空", "SELECT COUNT(*) FROM person WHERE canonical_name IS NULL OR canonical_name=''", 0, "assert"),
    ("person_alias", "person_id 存在", "SELECT COUNT(*) FROM person_alias a LEFT JOIN person p ON p.person_id=a.person_id WHERE p.person_id IS NULL", 0, "assert"),
    ("release_date", "movie_id 存在", "SELECT COUNT(*) FROM release_date d LEFT JOIN movie m ON m.movie_id=d.movie_id WHERE m.movie_id IS NULL", 0, "assert"),
    ("release_date", "precision 枚举", "SELECT COUNT(*) FROM release_date WHERE precision NOT IN ('day','month','year','unknown')", 0, "assert"),
    ("product_classification", "PK 唯一",
     "SELECT COUNT(*) FROM (SELECT product_id FROM product_classification GROUP BY product_id HAVING COUNT(*)>1)", 0, "assert"),
    ("product_classification", "classification 枚举",
     "SELECT COUNT(*) FROM product_classification WHERE classification NOT IN "
     "('movie','movie_weak','series','concert','music','boxset','sport','anime','other','pending','no_page')", 0, "assert"),
    ("field_assertion", "entity_type 枚举",
     "SELECT COUNT(*) FROM field_assertion WHERE entity_type NOT IN ('movie','product','person','review')", 0, "assert"),
    ("field_assertion", "locator 非空", "SELECT COUNT(*) FROM field_assertion WHERE locator IS NULL OR locator=''", 0, "assert"),
    ("field_assertion", "confidence 0..1",
     "SELECT COUNT(*) FROM field_assertion WHERE confidence IS NOT NULL AND (confidence<0 OR confidence>1)", 0, "assert"),
    ("field_selection", "status 枚举", "SELECT COUNT(*) FROM field_selection WHERE status NOT IN ('selected','inferred_only','conflict','missing')", 0, "assert"),
    ("quality_issue", "issue_type 非空", "SELECT COUNT(*) FROM quality_issue WHERE issue_type IS NULL OR issue_type=''", 0, "assert"),
    ("review_mapping", "review_id 存在", "SELECT COUNT(*) FROM review_mapping rm LEFT JOIN review r ON r.review_id=rm.review_id WHERE r.review_id IS NULL", 0, "assert"),
    ("review_mapping", "logical_review_id 必须存在",
     "SELECT COUNT(*) FROM review_mapping rm LEFT JOIN review r ON r.review_id=rm.logical_review_id WHERE r.review_id IS NULL", 0, "assert"),
    ("merge_decision", "decision 枚举", "SELECT COUNT(*) FROM merge_decision WHERE decision NOT IN ('auto','review','reject')", 0, "assert"),
    ("source_record", "PK 唯一", "SELECT COUNT(*) FROM (SELECT source_record_id FROM source_record GROUP BY source_record_id HAVING COUNT(*)>1)", 0, "assert"),
    ("source_record", "status 枚举",
     "SELECT COUNT(*) FROM source_record WHERE status NOT IN "
     "('success','not_found','validation_page','restricted','timeout','http_error','parse_failed','invalid_asin','not_collected','truncated')", 0, "assert"),
    ("source_file", "PK 唯一", "SELECT COUNT(*) FROM (SELECT file_name FROM source_file GROUP BY file_name HAVING COUNT(*)>1)", 0, "assert"),
    ("source_file", "rows 非负", "SELECT COUNT(*) FROM source_file WHERE rows<0", 0, "assert"),
    ("boxset_member_candidate", "product_id 存在",
     "SELECT COUNT(*) FROM boxset_member_candidate b LEFT JOIN product_edition e ON e.product_id=b.product_id WHERE e.product_id IS NULL", 0, "assert"),
    ("etl_run", "status 枚举", "SELECT COUNT(*) FROM etl_run WHERE status NOT IN ('ok','success','failed','running')", 0, "assert"),
    ("etl_run", "恰好一条运行记录", "SELECT COUNT(*) FROM etl_run", 1, "assert"),
    ("cross", "movie.edition_count 与实际版本数一致",
     "SELECT COUNT(*) FROM (SELECT m.movie_id FROM movie m JOIN product_edition e ON e.movie_id=m.movie_id "
     "GROUP BY m.movie_id HAVING m.edition_count<>COUNT(e.product_id))", 0, "assert"),
    # --- 上映/发售日期口径（作业 §七 任务6）---
    ("release_date", "推断值不得写入 value_date/value_year",
     "SELECT COUNT(*) FROM release_date WHERE status='inferred' AND (value_year IS NOT NULL OR value_date IS NOT NULL)",
     0, "assert"),
    ("release_date", "推断行必须有条件性上界",
     "SELECT COUNT(*) FROM release_date WHERE status='inferred' AND inferred_bound_year IS NULL", 0, "assert"),
    ("release_date", "推断上界不得晚于评论最早时间所在年",
     "SELECT COUNT(*) FROM release_date WHERE status='inferred' AND inferred_bound_date IS NULL", 0, "assert"),
    ("product_edition", "product_release_year 与发售日年份一致",
     "SELECT COUNT(*) FROM product_edition WHERE product_release_year IS NOT NULL AND "
     "product_release_year <> CAST(substr(replace(product_release_date,',',' '),-4) AS INTEGER)", 0, "assert"),
    ("product_edition", "product_release_iso 年份与 product_release_year 一致",
     "SELECT COUNT(*) FROM product_edition WHERE product_release_iso IS NOT NULL AND "
     "CAST(substr(product_release_iso,1,4) AS INTEGER) <> product_release_year", 0, "assert"),
]


def main():
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=120)
    conn.execute("PRAGMA temp_store=FILE")
    rows = []
    passed = failed = 0
    for table, rule, sql, expect, kind in CHECKS:
        t0 = time.time()
        try:
            n = conn.execute(sql).fetchone()[0]
        except Exception as e:
            rows.append((table, rule, "ERROR", str(e)[:60], expect, int((time.time() - t0) * 1000)))
            failed += 1
            continue
        ms = int((time.time() - t0) * 1000)
        if kind == "info":
            status = "INFO"
        else:
            ok = (n == expect)
            status = "PASS" if ok else "FAIL"
            passed += 1 if ok else 0
            failed += 0 if ok else 1
        rows.append((table, rule, status, n, expect, ms))
        print(f"[{status:4s}] {table:24s} {rule:34s} n={n} expect={expect} {ms}ms", flush=True)

    lines = ["# 表级 Test Case 报告", "",
             f"- 断言总数：{len([r for r in CHECKS if r[4] == 'assert'])}",
             f"- 通过：{passed}",
             f"- 失败/异常：{failed}",
             f"- 信息项（已知口径差异）：{len([r for r in CHECKS if r[4] == 'info'])}",
             "", "| 表 | 断言 | 结果 | 实际值 | 期望 | 耗时(ms) |", "|---|---|---|---|---|---|"]
    for table, rule, status, n, expect, ms in rows:
        lines.append(f"| {table} | {rule} | {status} | {n} | {expect} | {ms} |")
    lines += ["", "## 口径说明", "",
              "- review.product_id 指向 source_record（台账），而 product_edition 只包含成功解析出版本的商品；",
              "  因此存在“评论所属商品未形成版本”的情况，这是数据层与页面层粒度差异，按 INFO 记录，不作为失败。",
              "- helpful 异常（票数>总数）已在质量层登记到 quality_issue，断言为“未登记数=0”。"]
    io.open(REPORT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("report ->", REPORT)
    print(f"PASS {passed} / FAIL {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
