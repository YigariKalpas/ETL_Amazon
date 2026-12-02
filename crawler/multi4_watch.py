# -*- coding: utf-8 -*-
"""多出口实验的探针脚本：每 10 分钟采样一次，达标后自动跑管线。

不做自动重启（避免重复进程），只探测 + 记录 + 收尾。
用法：python crawler/multi4_watch.py --tag multi4 --target 50000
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

FIELDS = ["ts", "elapsed_s", "done_targets", "success", "failed", "requests",
          "retries", "requeued", "req_per_s", "success_per_min",
          "requests_per_success", "db_success", "db_rows", "exits_used"]


def log(path, line):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "a", encoding="utf-8") as fh:
        fh.write("[%s] %s\n" % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), line))


def db_counts():
    try:
        c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
        ok = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success'").fetchone()[0]
        rows = c.execute("SELECT COUNT(*) FROM product_page").fetchone()[0]
        c.close()
        return ok, rows
    except Exception:
        return 0, 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="multi4")
    ap.add_argument("--target", type=int, default=50000)
    ap.add_argument("--interval", type=int, default=600)
    ap.add_argument("--max-hours", type=float, default=24.0)
    args = ap.parse_args(argv)

    tag = args.tag
    progress = os.path.join(ROOT, "data", "staging", "exp_progress_%s.json" % tag)
    csv_out = os.path.join(ROOT, "data", "staging", "exp_%s_probes.csv" % tag)
    log_path = os.path.join(ROOT, "logs", "%s_watch.log" % tag)
    done = os.path.join(ROOT, "data", "staging", "%s.done" % tag)
    stop = os.path.join(ROOT, "data", "staging", "%s.stop" % tag)
    log(log_path, "watch start tag=%s target=%d" % (tag, args.target))
    base_ok, _ = db_counts()   # 本实验起点（只统计本实验新增，避免把历史成功算进来）
    log(log_path, "baseline db_success=%d" % base_ok)
    t0 = time.time()
    while True:
        time.sleep(args.interval)
        hours = (time.time() - t0) / 3600.0
        snap = {}
        if os.path.isfile(progress):
            try:
                snap = json.load(io.open(progress, encoding="utf-8"))
            except Exception:
                snap = {}
        ok, rows = db_counts()
        rec = {k: snap.get(k) for k in FIELDS}
        rec.update({"db_success": ok, "db_rows": rows,
                    "exits_used": len(snap.get("per_exit") or {})})
        new = not os.path.isfile(csv_out)
        with io.open(csv_out, "a", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if new:
                w.writeheader()
            w.writerow({k: rec.get(k) for k in FIELDS})
        log(log_path, "probe +%.1fh success=%s req/s=%s ppm=%s exits=%s db=%d" % (
            hours, snap.get("success"), snap.get("req_per_s"),
            snap.get("success_per_min"), rec["exits_used"], ok))
        finished = (ok - base_ok) >= args.target or os.path.isfile(stop) or hours >= args.max_hours
        if finished:
            log(log_path, "finished success=%d hours=%.1f" % (ok, hours))
            if not os.path.isfile(stop):
                log(log_path, "run pipeline")
                r = subprocess.run([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"),
                                    "--force", "--skip-pg"], cwd=ROOT,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                tail = r.stdout.decode("utf-8", "replace").strip().splitlines()[-4:]
                log(log_path, "pipeline exit=%d | %s" % (r.returncode, " / ".join(tail)))
            io.open(done, "w", encoding="utf-8").write(json.dumps({
                "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "db_success": ok, "db_rows": rows, "hours": round(hours, 2)},
                ensure_ascii=False, indent=1))
            return 0


if __name__ == "__main__":
    sys.exit(main())
