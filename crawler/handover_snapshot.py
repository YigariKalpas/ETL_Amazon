# -*- coding: utf-8 -*-
"""生成交付状态快照（docs/交付状态快照.md）：把当前所有关键数字冻结成一份文档。

用法：python crawler/handover_snapshot.py
"""
from __future__ import annotations

import glob
import io
import json
import os
import sqlite3
import sys
from datetime import datetime

ROOT = r"E:\\ETL_Amazon"
CRAWL = os.path.join(ROOT, "data", "crawler", "products.sqlite")
TARGET = os.path.join(ROOT, "data", "target", "target.db")
EFF = os.path.join(ROOT, "data", "staging", "efficiency.json")
COV = os.path.join(ROOT, "data", "staging", "coverage", "summary.json")
OUT = os.path.join(ROOT, "docs", "交付状态快照.md")
TOTAL = 253059


def main():
    conn = sqlite3.connect("file:%s?mode=ro" % CRAWL, uri=True)
    by_status = dict(conn.execute("SELECT status, COUNT(*) FROM product_page GROUP BY status"))
    last = conn.execute("SELECT MAX(fetched_at) FROM product_page").fetchone()[0]
    conn.close()
    rows = sum(by_status.values())
    ok = by_status.get("success", 0)

    t = {}
    if os.path.isfile(TARGET):
        tc = sqlite3.connect("file:%s?mode=ro" % TARGET, uri=True)
        for tab in ("movie", "product_edition", "review", "review_mapping", "person",
                    "movie_person", "field_assertion", "field_selection",
                    "merge_decision", "release_date", "quality_issue"):
            try:
                t[tab] = tc.execute("SELECT COUNT(*) FROM %s" % tab).fetchone()[0]
            except sqlite3.Error:
                t[tab] = 0
        tc.close()
    eff = json.load(io.open(EFF, encoding="utf-8")) if os.path.isfile(EFF) else {}
    cov = json.load(io.open(COV, encoding="utf-8")) if os.path.isfile(COV) else {}
    # 【2026-12-11】覆盖率改为直接由目标层实时计算：旧的 summary.json 还停留在 11 月采集中间态
    # （109,107 页 / 64,943 作品），与当前 227,322 页 / 165,695 作品不一致。
    cov_live = {}
    if os.path.isfile(TARGET):
        tc = sqlite3.connect("file:%s?mode=ro" % TARGET, uri=True)
        n_movie = t.get("movie", 0)
        n_rev = t.get("review", 0)
        checks = [
            ("movie.canonical_title", "SELECT COUNT(*), SUM(CASE WHEN canonical_title IS NOT NULL AND canonical_title<>'' THEN 1 ELSE 0 END) FROM movie"),
            ("movie.release_year", "SELECT COUNT(*), SUM(CASE WHEN release_year IS NOT NULL THEN 1 ELSE 0 END) FROM movie"),
            ("product_edition.media_format", "SELECT COUNT(*), SUM(CASE WHEN media_format IS NOT NULL AND media_format<>'' THEN 1 ELSE 0 END) FROM product_edition"),
            ("product_edition.language", "SELECT COUNT(*), SUM(CASE WHEN language IS NOT NULL AND language<>'' THEN 1 ELSE 0 END) FROM product_edition"),
            ("product_edition.studio", "SELECT COUNT(*), SUM(CASE WHEN studio IS NOT NULL AND studio<>'' THEN 1 ELSE 0 END) FROM product_edition"),
            ("product_edition.discs", "SELECT COUNT(*), SUM(CASE WHEN discs IS NOT NULL AND discs<>'' THEN 1 ELSE 0 END) FROM product_edition"),
            ("product_edition.product_release_date", "SELECT COUNT(*), SUM(CASE WHEN product_release_date IS NOT NULL AND product_release_date<>'' THEN 1 ELSE 0 END) FROM product_edition"),
            ("product_edition.classification", "SELECT COUNT(*), SUM(CASE WHEN classification IS NOT NULL THEN 1 ELSE 0 END) FROM product_edition"),
            ("movie_person.director", "SELECT (SELECT COUNT(*) FROM movie), (SELECT COUNT(DISTINCT movie_id) FROM movie_person WHERE role='director')"),
            ("movie_person.actor", "SELECT (SELECT COUNT(*) FROM movie), (SELECT COUNT(DISTINCT movie_id) FROM movie_person WHERE role='actor')"),
            ("release_date.inferred_bound_year", "SELECT COUNT(*), SUM(CASE WHEN inferred_bound_year IS NOT NULL THEN 1 ELSE 0 END) FROM release_date"),
            ("review.score", "SELECT COUNT(*), SUM(CASE WHEN score IS NOT NULL THEN 1 ELSE 0 END) FROM review"),
            ("review.review_time", "SELECT COUNT(*), SUM(CASE WHEN review_time_iso IS NOT NULL THEN 1 ELSE 0 END) FROM review"),
        ]
        cov_live = {"success_pages": ok, "identified_works": n_movie,
                    "identification_rate": round(100.0 * n_movie / TOTAL, 3),
                    "sample_rate": round(100.0 * ok / TOTAL, 3), "fields": []}
        for name, sql in checks:
            try:
                tot, hit = tc.execute(sql).fetchone()
                cov_live["fields"].append((name, hit or 0, tot or 0))
            except sqlite3.Error:
                pass
        tc.close()
    files = glob.glob(os.path.join(ROOT, "data", "raw", "pages", "*", "*.html.gz"))
    size_mb = sum(os.path.getsize(f) for f in files) / 1024.0 / 1024.0 if files else 0

    L = ["# 交付状态快照", "",
         "> 生成：crawler/handover_snapshot.py ｜ %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "> 本文件是提交时的数字基线，报告正文引用这里的数字即可。", "",
         "## 一、采集", "",
         "| 项 | 值 |", "|---|---|"]
    L.append("| 状态行 | %d |" % rows)
    for k, v in sorted(by_status.items(), key=lambda kv: -kv[1]):
        L.append("| %s | %d（%.1f%%） |" % (k, v, 100.0 * v / max(1, rows)))
    L.append("| 快照文件 | %d 个 / %.1f MB |" % (len(files), size_mb))
    L.append("| 最近抓取 | %s |" % last)
    L.append("| 占全部产品 | %.2f%%（%d / %d） |" % (100.0 * ok / TOTAL, ok, TOTAL))

    L += ["", "## 二、效率", "",
          "> 波次口径：只统计合规波次采集（不含代理轮换实验页，实验页见 docs/采集效率优化_5000页实验.md）。",
          "> 注：本节数据来自采集中期的 efficiency.json（11 月波次统计），采集收尾结论见 docs/采集收尾说明.md。", "",
          "| 指标 | 值 |", "|---|---|"]
    if eff:
        L.append("| 轮次 | %d |" % eff.get("runs", 0))
        L.append("| 请求 / 成功 / 验证页 | %d / %d / %d |" % (
            eff.get("requests", 0), eff.get("success", 0), eff.get("validation", 0)))
        L.append("| 转化率 / 验证页占比 | %.1f%% / %.1f%% |" % (
            eff.get("success_rate", 0), eff.get("validation_rate", 0)))
        L.append("| 每成功 1 页所需请求 | %s |" % eff.get("requests_per_success"))
        L.append("| 近 12 小时平均 | %s 成功/小时 |" % eff.get("avg_success_per_hour"))
        L.append("| 剩余未采 | %s |" % eff.get("remaining"))

    L += ["", "## 三、目标层", "", "| 表 | 行数 |", "|---|---|"]
    for k, v in t.items():
        L.append("| %s | %d |" % (k, v))

    L += ["", "## 四、覆盖率", "", "| 指标 | 值 |", "|---|---|"]
    if cov_live:
        L.append("| 成功页面（采集） | %s |" % cov_live["success_pages"])
        L.append("| 已识别作品（movie） | %s |" % cov_live["identified_works"])
        L.append("| 识别率（全部产品） | %s%% |" % cov_live["identification_rate"])
        L.append("| 成功页占比 | %s%% |" % cov_live["sample_rate"])
        L += ["", "| 字段（目标层） | 已填充 | 分母 | 覆盖率 |", "|---|---|---|---|"]
        for name, hit, tot in cov_live["fields"]:
            pct = (100.0 * hit / tot) if tot else 0.0
            L.append("| %s | %d | %d | %.2f%% |" % (name, hit, tot, pct))
    elif cov:
        L.append("| 成功页面 | %s |" % cov.get("success_pages"))
        L.append("| 已识别作品 | %s |" % cov.get("identified_works"))
        L.append("| 识别率（全部产品） | %s%% |" % cov.get("identification_rate"))
        L.append("| 采样率 | %s%% |" % cov.get("sample_rate"))

    L += ["", "## 五、复现入口", "",
          "    .venv\\Scripts\\python.exe crawler\\run_pipeline.py      # 全量管线",
          "    crawler\\export_viz.py                                 # 可视化数据包",
          "    crawler\\build_dashboard.py --refresh 30               # 控制台",
          "    scripts\\pdi.cmd kitchen /file:E:\\ETL_Amazon\\etl\\jobs\\j_etl_pipeline.kjb  # ETL 作业",
          ""]
    with io.open(OUT, "w", encoding="utf-8") as fh:
        fh.write(chr(10).join(L))
    print("rows=%d ok=%d movie=%d review=%d assertion=%d" % (
        rows, ok, t.get("movie", 0), t.get("review", 0), t.get("field_assertion", 0)))
    print("md = %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
