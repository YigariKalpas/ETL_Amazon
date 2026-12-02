# -*- coding: utf-8 -*-
"""十万级采集的"分段探测 + 守夜"脚本（不实时监听）。

每 10 分钟做一次：
  1) 读 data/staging/exp_progress_scale100k.json，追加一行到 data/staging/exp_scale100k_probes.csv
  2) 若进度文件超过 15 分钟没更新且未达标，自动用同样参数续跑（--pending-only，不重复下载）
  3) 达标（成功 >= 100,000）或超时（30 h）或存在 data/staging/scale100k.stop 时：
     结束采集 + 自动跑一次管线（把新页并入目标层），写完成标记

用法：
  python crawler/scale100k_watch.py --interval 600 --target 100000
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = r"E:\ETL_Amazon"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
PROGRESS = os.path.join(ROOT, "data", "staging", "exp_progress_scale100k.json")
CSV_OUT = os.path.join(ROOT, "data", "staging", "exp_scale100k_probes.csv")
LOG = os.path.join(ROOT, "logs", "scale100k_watch.log")
STOP = os.path.join(ROOT, "data", "staging", "scale100k.stop")
DONE = os.path.join(ROOT, "data", "staging", "scale100k.done")

CRAWL_ARGS = [
    os.path.join(ROOT, "crawler", "crawl_middleware_async.py"),
    "--source", os.path.join(ROOT, "data", "crawler", "product_list.csv"),
    "--pending-only", "--shuffle-seed", "2026", "--concurrency", "10",
    "--clash-api", "http://127.0.0.1:9090",
    "--clash-proxy", "http://127.0.0.1:7892",
    "--clash-nodes", os.path.join(ROOT, "data", "staging", "node_health.json"),
    "--retry-max", "2", "--max-success", "100000", "--max-seconds", "86400",
    "--tag", "scale100k",
]

FIELDS = ["ts", "elapsed_s", "done_targets", "success", "failed", "requests", "retries",
          "aborted", "requeued", "req_per_s", "success_per_min", "requests_per_success",
          "node", "db_success", "db_rows"]


def log(line):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with io.open(LOG, "a", encoding="utf-8") as fh:
        fh.write("[%s] %s\n" % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), line))


def db_counts():
    if not os.path.isfile(DB):
        return 0, 0
    try:
        c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
        ok = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success'").fetchone()[0]
        rows = c.execute("SELECT COUNT(*) FROM product_page").fetchone()[0]
        c.close()
        return ok, rows
    except Exception:
        return 0, 0


def append_row(snap):
    new = not os.path.isfile(CSV_OUT)
    os.makedirs(os.path.dirname(CSV_OUT), exist_ok=True)
    with io.open(CSV_OUT, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: snap.get(k) for k in FIELDS})


def progress_age():
    if not os.path.isfile(PROGRESS):
        return 10 ** 6
    return time.time() - os.path.getmtime(PROGRESS)


def start_crawler():
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    out = io.open(os.path.join(ROOT, "logs", "scale100k_crawl.out"), "a", encoding="utf-8")
    log("restart crawler (progress stale %.0fs)" % progress_age())
    return subprocess.Popen([PY] + CRAWL_ARGS, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT)


def run_pipeline():
    log("pipeline start")
    r = subprocess.run([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"), "--force", "--skip-pg"],
                       cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    tail = r.stdout.decode("utf-8", "replace").strip().splitlines()[-6:]
    log("pipeline exit=%d | %s" % (r.returncode, " / ".join(tail)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=600)
    ap.add_argument("--target", type=int, default=100000)
    ap.add_argument("--max-hours", type=float, default=30.0)
    ap.add_argument("--stale-seconds", type=int, default=900)
    # 【重要】只有"确实死了"才重启：进度停滞 + 库内成功数 30 分钟不涨，避免重复起进程
    ap.add_argument("--restart-after", type=int, default=1800)
    args = ap.parse_args(argv)

    t0 = time.time()
    proc = None
    last_db_success = -1
    last_change_ts = time.time()
    log("watch start interval=%ds target=%d" % (args.interval, args.target))
    while True:
        time.sleep(args.interval)
        hours = (time.time() - t0) / 3600.0
        snap = {}
        if os.path.isfile(PROGRESS):
            try:
                snap = json.load(io.open(PROGRESS, encoding="utf-8"))
            except Exception:
                snap = {}
        ok, rows = db_counts()
        rec = {k: snap.get(k) for k in FIELDS}
        rec.update({"db_success": ok, "db_rows": rows, "ts": snap.get("ts") or ""})
        append_row(rec)
        log("probe +%.1fh success=%s req=%s req/s=%s ppm=%s db_success=%d" % (
            hours, snap.get("success"), snap.get("requests"), snap.get("req_per_s"),
            snap.get("success_per_min"), ok))

        finished = os.path.isfile(DONE) or ok >= args.target or os.path.isfile(STOP) or hours >= args.max_hours
        if finished:
            log("stopping: done=%s stop=%s success=%d hours=%.1f" % (
                os.path.isfile(DONE), os.path.isfile(STOP), ok, hours))
            if proc and proc.poll() is None:
                proc.terminate()
            if not os.path.isfile(STOP) or ok >= args.target:
                run_pipeline()
            io.open(DONE, "w", encoding="utf-8").write(
                json.dumps({"finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "db_success": ok, "db_rows": rows, "hours": round(hours, 2)},
                           ensure_ascii=False, indent=1))
            log("watch end")
            return 0

        if ok != last_db_success:
            last_db_success = ok
            last_change_ts = time.time()

        stalled = progress_age() > args.stale_seconds
        dead = (time.time() - last_change_ts) > args.restart_after
        if stalled:
            log("STALL progress age=%.0fs (db growth age=%.0fs)" % (
                progress_age(), time.time() - last_change_ts))
        if stalled and dead:
            if proc is None or proc.poll() is not None:
                log("crawler looks dead (no db growth %.0fs); restart" % (time.time() - last_change_ts))
                proc = start_crawler()
                last_change_ts = time.time()


if __name__ == "__main__":
    sys.exit(main())
