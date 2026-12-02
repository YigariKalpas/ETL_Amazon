# -*- coding: utf-8 -*-
"""把"名义 success、实际不可用"的快照重采：

判定（逐文件读取，不看大小）：
  合格 = 页面里既有该 ASIN，又有商品内容标记（productTitle / id="title" / aiv-content-title）
  否则 = 壳页/截断页/空页 -> 移入隔离目录，并把台账状态改回 not_collected 重新入队

用法：
  python crawler/reset_invalid_snapshots.py            # 预演（只统计）
  python crawler/reset_invalid_snapshots.py --apply    # 真实执行
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import shutil
import sqlite3
import time
from datetime import datetime, timezone

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
QUAR = os.path.join(ROOT, "data", "raw", "pages_quarantine")
MARKERS = ("producttitle", 'id="title"', "aiv-content-title")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_valid(path, asin):
    try:
        with gzip.open(path, "rb") as fh:
            raw = fh.read()
    except Exception:
        return False, 0
    low = raw.decode("utf-8", "replace").lower()
    ok = (asin.lower() in low) and any(m in low for m in MARKERS)
    return ok, len(raw)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args(argv)

    conn = sqlite3.connect(DB, timeout=60)
    conn.execute("PRAGMA busy_timeout=60000")
    conn.execute("PRAGMA journal_mode=WAL")
    rows = conn.execute("""
        SELECT asin, snapshot_path, content_length FROM product_page
        WHERE status='success' AND (content_length IS NULL OR content_length < 500000)
    """).fetchall()
    if args.limit:
        rows = rows[:args.limit]
    print("候选行数 =", len(rows), "apply =", args.apply, flush=True)

    ok_cnt = bad_cnt = miss = 0
    fixed = []
    t0 = time.time()
    for i, (asin, path, clen) in enumerate(rows, 1):
        if not path or not os.path.isfile(path):
            miss += 1
            bad_cnt += 1
            fixed.append((asin, path, 0))
        else:
            good, real_len = is_valid(path, asin)
            if good:
                ok_cnt += 1
                if args.apply and real_len and real_len != clen:
                    conn.execute("UPDATE product_page SET content_length=?, updated_at=? WHERE asin=?",
                                 (real_len, now(), asin))
            else:
                bad_cnt += 1
                fixed.append((asin, path, real_len))
        if i % 2000 == 0:
            conn.commit()
            print("  checked %d/%d ok=%d bad=%d elapsed=%.0fs" % (i, len(rows), ok_cnt, bad_cnt, time.time() - t0), flush=True)

    print("校验完成: ok=%d bad=%d missing=%d" % (ok_cnt, bad_cnt, miss), flush=True)
    if args.apply and fixed:
        moved = 0
        for asin, path, _ln in fixed:
            if path and os.path.isfile(path):
                dst = os.path.join(QUAR, hashlib.sha1(asin.encode()).hexdigest()[:2], asin + ".html.gz")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                try:
                    shutil.move(path, dst)
                    moved += 1
                except OSError:
                    pass
            conn.execute("""UPDATE product_page
                            SET status='not_collected', snapshot_path=NULL, content_sha256=NULL,
                                content_length=NULL, note=?, updated_at=?
                            WHERE asin=?""", ("reset_invalid_snapshot", now(), asin))
        conn.commit()
        print("已隔离 %d 个坏快照，重置 %d 行 -> not_collected" % (moved, len(fixed)), flush=True)
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
