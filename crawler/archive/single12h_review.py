# -*- coding: utf-8 -*-
"""12 小时节点复盘：single2 批次增量 + 效率曲线，输出 docs/增量复盘_single2_12h.md。"""
from __future__ import annotations

import io
import json
import os
import sqlite3
from datetime import datetime

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
TDB = os.path.join(ROOT, "data", "target", "target.db")
BASE = os.path.join(ROOT, "data", "staging", "single2_baseline.json")
OUT = os.path.join(ROOT, "docs", "增量复盘_single2_12h.md")
NL = chr(10)


def ro(path):
    return sqlite3.connect("file:" + path.replace(os.sep, "/") + "?mode=ro", uri=True)


def one(conn, sql):
    return conn.execute(sql).fetchone()[0]


def main():
    base = json.load(io.open(BASE, encoding="utf-8")) if os.path.isfile(BASE) else {}
    c = ro(DB)
    rows = dict(c.execute("SELECT status, COUNT(*) FROM product_page WHERE note LIKE '%single2%' GROUP BY 1").fetchall())
    ok = rows.get("success", 0)
    total = sum(rows.values())
    mins = one(c, "SELECT COUNT(DISTINCT substr(fetched_at,1,16)) FROM product_page WHERE note LIKE '%single2%'")
    crawl_ok = one(c, "SELECT COUNT(*) FROM product_page WHERE status='success'")
    crawl_rows = one(c, "SELECT COUNT(*) FROM product_page")
    hourly = c.execute("SELECT substr(fetched_at,1,13) h, COUNT(*), SUM(status='success') "
                       "FROM product_page WHERE note LIKE '%single2%' GROUP BY 1 ORDER BY 1").fetchall()
    c.close()

    t = ro(TDB)
    cur = {}
    for tb in ("movie", "product_edition", "review", "review_mapping", "person",
               "field_assertion", "source_record", "quality_issue", "merge_decision"):
        cur[tb] = one(t, "SELECT COUNT(*) FROM " + tb)
    t.close()

    ppm = ok / max(1, mins)
    rpp = total / max(1, ok)
    L = ["# 增量复盘：single2 12 小时节点", "",
         "> 生成：crawler/single12h_review.py ｜ " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "> 基线：" + (base.get("ts") or "n/a"), "",
         "## 一、本批采集", "",
         "| 指标 | 值 |", "|---|---|",
         "| 成功页 | **%d** |" % ok,
         "| 状态行 | %d（404 %d / parse %d） |" % (total, rows.get("not_found", 0), rows.get("parse_failed", 0)),
         "| 有效运行分钟 | %d |" % mins,
         "| 吞吐 | **%.1f 页/分钟 ｜ %.3f 请求/页** |" % (ppm, rpp),
         "| 全库成功页 | %d（+%d） |" % (crawl_ok, crawl_ok - base.get("crawl_success", crawl_ok)),
         "| 状态行总数 | %d |" % crawl_rows, "",
         "## 二、目标层增量", "",
         "| 表 | 基线 | 现在 | 增量 |", "|---|---|---|---|"]
    for tb in ("movie", "product_edition", "review", "review_mapping", "person",
               "field_assertion", "source_record", "quality_issue", "merge_decision"):
        b = base.get(tb, 0) or 0
        L.append("| %s | %d | %d | **+%d** |" % (tb, b, cur[tb], cur[tb] - b))
    L += ["", "## 三、按小时产出", "", "| 小时(UTC) | 行数 | 成功 |", "|---|---|---|"]
    for h, n, s in hourly:
        L.append("| %s | %d | %d |" % (h, n, s or 0))
    L += ["", "## 四、结论", "",
          "- 本批每页请求 %.3f（单口历史最好 1.143，四口 1.532）；" % rpp,
          "- 若 >1.4，说明站点仍处收紧期，应继续低扰动运行；",
          "- 数据已写入生产路径（快照 + 状态行），管线已并入目标层。", ""]
    io.open(OUT, "w", encoding="utf-8", newline=NL).write(NL.join(L))
    print("review written:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
