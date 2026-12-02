# -*- coding: utf-8 -*-
"""统计 40 个分片中的不同用户数（作业 §四 任务1 要求核对用户数）。"""
import csv
import glob
import gzip
import io
import json
import os

ROOT = r"E:\ETL_Amazon"
PARTS = sorted(glob.glob(os.path.join(ROOT, "data", "staging", "reviews", "part-*.csv.gz")))
users = set()
empty_user = 0
rows = 0
for p in PARTS:
    with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            rows += 1
            u = (r.get("user_id") or "").strip()
            if u:
                users.add(u)
            else:
                empty_user += 1
out = {"rows": rows, "distinct_users": len(users), "empty_user_rows": empty_user,
       "parts": len(PARTS)}
path = os.path.join(ROOT, "data", "staging", "reviews", "user_stats.json")
with io.open(path, "w", encoding="utf-8") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False))
print("->", path)
