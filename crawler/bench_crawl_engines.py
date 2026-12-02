# -*- coding: utf-8 -*-
"""小型对比测试：旧采集器 crawl_product_pages vs 新中间件 crawl_middleware。

同一批 ASIN、同一节奏（14s）、各自独立的临时目录与状态库，比较：
  耗时、成功数、失败分布、请求次数、抓取字节、吞吐。
用法：python crawler/bench_crawl_engines.py [--n 4] [--delay 14]
输出：data/staging/bench_crawl.json + 控制台表格
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = r"E:\ETL_Amazon"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
LIST = os.path.join(ROOT, "data", "crawler", "product_list.csv")
OUT_JSON = os.path.join(ROOT, "data", "staging", "bench_crawl.json")


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pick_asins(n):
    out = []
    with io.open(LIST, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            a = (row.get("asin") or "").strip()
            if a:
                out.append(a)
            if len(out) >= n:
                break
    return out


def write_list(path, asins):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["asin", "source_url", "first_line"])
        for i, a in enumerate(asins, 1):
            w.writerow([a, "https://www.amazon.com/dp/" + a, i])


def read_db(db):
    if not os.path.isfile(db):
        return {}
    c = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    rows = c.execute("SELECT asin,status,http_status,attempts,content_length,note FROM product_page").fetchall()
    c.close()
    return {r[0]: {"status": r[1], "http": r[2], "attempts": r[3],
                   "bytes": r[4] or 0, "note": r[5]} for r in rows}


def summarize(name, db, elapsed, asins):
    rows = read_db(db)
    ok = sum(1 for a in asins if rows.get(a, {}).get("status") == "success")
    total_bytes = sum(rows.get(a, {}).get("bytes") or 0 for a in asins)
    attempts = sum(rows.get(a, {}).get("attempts") or 0 for a in asins)
    dist = {}
    for a in asins:
        s = rows.get(a, {}).get("status", "missing")
        dist[s] = dist.get(s, 0) + 1
    return {
        "engine": name,
        "elapsed_s": round(elapsed, 1),
        "processed": len(rows),
        "success": ok,
        "success_rate": round(ok / len(asins), 3) if asins else None,
        "attempts": attempts,
        "attempts_per_success": round(attempts / ok, 2) if ok else None,
        "bytes": total_bytes,
        "kb_per_s": round(total_bytes / 1024.0 / elapsed, 1) if elapsed else None,
        "pages_per_min": round(ok / elapsed * 60, 2) if elapsed else None,
        "status_dist": dist,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--delay", type=float, default=14.0)
    args = ap.parse_args(argv)

    asins = pick_asins(args.n)
    ts = datetime.now().strftime("%Y%m%dT%H%M%S")
    base = os.path.join(ROOT, ".tmp", "bench_" + ts)
    old_dir = os.path.join(base, "old")
    new_dir = os.path.join(base, "new")
    for d in (old_dir, new_dir):
        os.makedirs(d, exist_ok=True)
    lst = os.path.join(base, "list.csv")
    write_list(lst, asins)
    stop = os.path.join(base, "STOP_never")
    print("ASIN set (%d): %s" % (len(asins), ", ".join(asins)))

    # ---- 旧采集器 ----
    old_db = os.path.join(old_dir, "products.sqlite")
    old_pages = os.path.join(old_dir, "pages")
    os.makedirs(old_pages, exist_ok=True)
    cmd_old = [PY, os.path.join(ROOT, "crawler", "crawl_product_pages.py"),
               "--list", lst, "--db", old_db, "--pages-dir", old_pages,
               "--limit", str(len(asins)), "--delay", str(args.delay),
               "--concurrency", "1", "--max-attempts", "2", "--budget", "0",
               "--stop-file", stop, "--pause-file", os.path.join(base, "PAUSE_never"),
               "--min-free-gb", "0"]
    t0 = time.time()
    r_old = subprocess.run(cmd_old, capture_output=True, text=True, encoding="utf-8", errors="replace")
    old_elapsed = time.time() - t0
    print("old exit=%s" % r_old.returncode)

    # ---- 新中间件 ----
    new_db = os.path.join(new_dir, "products.sqlite")
    new_pages = os.path.join(new_dir, "pages")
    os.makedirs(new_pages, exist_ok=True)
    cmd_new = [PY, os.path.join(ROOT, "crawler", "crawl_middleware.py"),
               "--source", lst, "--db", new_db, "--pages-dir", new_pages,
               "--limit", str(len(asins)), "--delay", str(args.delay),
               "--max-attempts", "2", "--min-free-gb", "0"]
    t0 = time.time()
    r_new = subprocess.run(cmd_new, capture_output=True, text=True, encoding="utf-8", errors="replace")
    new_elapsed = time.time() - t0
    print("new exit=%s" % r_new.returncode)

    old_s = summarize("classic", old_db, old_elapsed, asins)
    new_s = summarize("middleware", new_db, new_elapsed, asins)
    result = {
        "generated_at": utcnow(),
        "asins": asins,
        "delay_s": args.delay,
        "old": old_s,
        "new": new_s,
        "old_tail": (r_old.stdout or "").strip().splitlines()[-6:],
        "new_tail": (r_new.stdout or "").strip().splitlines()[-6:],
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with io.open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    print("\n%-12s %8s %8s %8s %8s %10s" % ("engine", "elapsed", "success", "attempts", "bytes", "KB/s"))
    for s in (old_s, new_s):
        print("%-12s %8s %8s %8s %8s %10s" % (
            s["engine"], s["elapsed_s"], "%d/%d" % (s["success"], len(asins)),
            s["attempts"], s["bytes"], s["kb_per_s"]))
    print("\njson -> %s" % OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
