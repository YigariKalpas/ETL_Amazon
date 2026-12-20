# -*- coding: utf-8 -*-
"""5000 页实验的存储效率统计：原始字节 vs gzip 磁盘占用。"""
from __future__ import annotations
import os, sqlite3

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
TAG = "exp5000"
c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
rows = c.execute("select asin, snapshot_path, content_length from product_page "
                 "where note like ? and status='success'", ("%" + TAG + "%",)).fetchall()
c.close()
raw = sum(r[2] or 0 for r in rows)
gz = 0
missing = 0
for _, p, _ in rows:
    if p and os.path.isfile(p):
        gz += os.path.getsize(p)
    else:
        missing += 1
n = len(rows)
print("success pages:", n)
print("raw bytes: %.1f MB (%.3f MB/page)" % (raw / 1e6, raw / 1e6 / max(1, n)))
print("gz bytes : %.1f MB (%.3f MB/page)" % (gz / 1e6, gz / 1e6 / max(1, n)))
print("compression ratio:", round(gz / raw, 3) if raw else None)
print("missing snapshots:", missing)
