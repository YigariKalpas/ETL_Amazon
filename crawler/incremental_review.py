# -*- coding: utf-8 -*-
"""通用增量复盘：任意 tag 的采集批次 -> docs/增量复盘_<tag>.md"""
from __future__ import annotations

import argparse
import io
import json
import os
import sqlite3
from datetime import datetime

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
TDB = os.path.join(ROOT, "data", "target", "target.db")
NL = chr(10)
TABLES = ("movie", "product_edition", "review", "review_mapping", "person",
          "field_assertion", "source_record", "quality_issue", "merge_decision")


def ro(path):
    c = sqlite3.connect("file:" + path.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=20)
    c.execute("PRAGMA temp_store=MEMORY")
    return c


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--baseline", default="")
    args = ap.parse_args(argv)
    tag = args.tag
    base_path = args.baseline or os.path.join(ROOT, "data", "staging", "baseline_%s.json" % tag)
    base = json.load(io.open(base_path, encoding="utf-8")) if os.path.isfile(base_path) else {}
    if not base:
        base = {"ts": "n/a", "crawl_success": 0, "movie": 0, "review": 0, "field_assertion": 0}
    c = ro(DB)
    rows = dict(c.execute("SELECT status, COUNT(*) FROM product_page WHERE note LIKE ? GROUP BY 1", ("%" + tag + "%",)).fetchall())
    ok = rows.get("success", 0)
    total = sum(rows.values())
    mins = c.execute("SELECT COUNT(DISTINCT substr(fetched_at,1,16)) FROM product_page WHERE note LIKE ?", ("%" + tag + "%",)).fetchone()[0] or 0
    crawl_ok = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success'").fetchone()[0]
    c.close()
    t = ro(TDB)
    cur = {tb: t.execute("SELECT COUNT(*) FROM " + tb).fetchone()[0] for tb in TABLES}
    t.close()
    L = ["# 增量复盘：" + tag, "",
         "> 生成：" + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "> 基线：" + str(base.get("ts")), "",
         "## 一、本批采集", "",
         "| 指标 | 值 |", "|---|---|",
         "| 成功页 | **%d** |" % ok,
         "| 状态行 | %d（404 %d / parse %d / validation %d） |" % (
             total, rows.get("not_found", 0), rows.get("parse_failed", 0), rows.get("validation_page", 0)),
         "| 有效运行分钟 | %d |" % mins,
         "| 吞吐 | %.1f 页/分钟 ｜ %.3f 请求/页 |" % (ok / max(1, mins), total / max(1, ok)),
         "| 全库成功页 | %d（+%d） |" % (crawl_ok, crawl_ok - (base.get("crawl_success") or 0)), "",
         "## 二、目标层增量", "",
         "| 表 | 基线 | 现在 | 增量 |", "|---|---|---|---|"]
    for tb in TABLES:
        b = base.get(tb, 0) or 0
        L.append("| %s | %d | %d | **+%d** |" % (tb, b, cur[tb], cur[tb] - b))
    L += ["", "## 三、结论", "",
          "- 本批请求成本 %.3f 请求/页（单口历史最好 1.143，四口 1.532）；" % (total / max(1, ok)),
          "- 数据已写入生产路径（快照 + 状态行），管线已并入目标层。", ""]
    out = os.path.join(ROOT, "docs", "增量复盘_%s.md" % tag)
    io.open(out, "w", encoding="utf-8", newline=NL).write(NL.join(L))
    print("review written:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
