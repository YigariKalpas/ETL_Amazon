# -*- coding: utf-8 -*-
"""生成源文件登记：大小、mtime、SHA-256、解析脚本版本。"""
import hashlib, io, json, os, subprocess, datetime
ROOT = r"E:\ETL_Amazon"
SRC = os.path.join(ROOT, "movies.txt", "movies.txt")
EXTRACT = os.path.join(ROOT, "crawler", "extract_reviews.py")

def sha(p, chunk=1 << 22):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()

st = os.stat(SRC)
rec = {
    "source_name": "movies.txt",
    "source_path": SRC,
    "size_bytes": st.st_size,
    "size_gib": round(st.st_size / (1 << 30), 3),
    "file_mtime_utc": datetime.datetime.utcfromtimestamp(st.st_mtime).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "sha256": sha(SRC),
    "archive_page": "https://snap.stanford.edu/data/web-Movies.html",
    "expected_archive": "movies.txt.gz（官方归档）；本地为解压后的 movies.txt",
    "official_stats": {"reviews": 7911684, "products": 253059, "users": 889176,
                       "range": "1997-08 至 2012-10"},
    "parser": {
        "script": "crawler/extract_reviews.py",
        "rule_version": "extract_reviews/v1",
        "script_sha256": sha(EXTRACT),
    },
    "verified_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
}
out = os.path.join(ROOT, "data", "staging", "reviews", "source_registry.json")
with io.open(out, "w", encoding="utf-8") as fh:
    json.dump(rec, fh, ensure_ascii=False, indent=2)
print(json.dumps(rec, ensure_ascii=False, indent=2))
