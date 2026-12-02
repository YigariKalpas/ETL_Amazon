# -*- coding: utf-8 -*-
"""5000 页实验进度与效率统计。"""
from __future__ import annotations
import io, json, re, sqlite3, os
from collections import Counter

ROOT = r"E:\ETL_Amazon"
LOG = os.path.join(ROOT, "logs", "crawl_middleware_async.log")
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
TAG = "exp5000"

rows = []
with io.open(LOG, encoding="utf-8", errors="replace") as fh:
    for ln in fh:
        if ln.startswith("[") and "BATCH" in ln:
            m = re.search(r"BATCH (\d+) size=(\d+) ok=(\d+) rate=([\d.]+) node=(\S+) pause=([\d.]+)", ln)
            if m:
                rows.append({"ts": ln[1:20], "n": int(m.group(1)), "size": int(m.group(2)),
                             "ok": int(m.group(3)), "rate": float(m.group(4)),
                             "node": m.group(5), "pause": float(m.group(6))})

c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
c.execute("PRAGMA temp_store=MEMORY")
dist = c.execute("select status, count(*), sum(coalesce(content_length,0)) from product_page where note like ? group by status", ("%" + TAG + "%",)).fetchall()
total_ok = c.execute("select count(*) from product_page where note like ? and status='success'", ("%" + TAG + "%",)).fetchone()[0]
c.close()

print("== DB（tag=%s）==" % TAG)
for s, n, b in dist:
    print("  %-15s %6d  %8.1f MB" % (s, n, b / 1e6))
print("  success total: %d" % total_ok)

if rows:
    print("\n== 批次数: %d ==" % len(rows))
    print("  最近 5 批:")
    for r in rows[-5:]:
        print("   #%d %s size=%d ok=%d rate=%.2f node=%s pause=%.2f" % (
            r["n"], r["ts"], r["size"], r["ok"], r["rate"], r["node"], r["pause"]))
    ok = sum(r["ok"] for r in rows)
    size = sum(r["size"] for r in rows)
    nodes = Counter(r["node"] for r in rows)
    print("  累计: ok=%d / %d (%.1f%%)" % (ok, size, ok * 100.0 / max(1, size)))
    print("  使用节点数: %d" % len(nodes))
    print("  节点 Top5:", nodes.most_common(5))
    from datetime import datetime
    t0 = datetime.strptime(rows[0]["ts"].rstrip("Z"), "%Y-%m-%dT%H:%M:%S")
    t1 = datetime.strptime(rows[-1]["ts"].rstrip("Z"), "%Y-%m-%dT%H:%M:%S")
    sec = max(1, (t1 - t0).total_seconds())
    print("  跨度 %.1f 分钟, 成功页/分钟 ≈ %.1f" % (sec / 60, ok * 60.0 / sec))
