# -*- coding: utf-8 -*-
"""暂停监听器：采集一停（进度停滞 + 库内成功数不再增长）就自动
   1) 记录基线；2) 跑管线（解析→实体→血缘→目标层）；3) 生成增量复盘；4) 等待采集恢复。

用法：python crawler/pause_listener.py --interval 60 --stale 300
"""
from __future__ import annotations

import argparse
import glob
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
TDB = os.path.join(ROOT, "data", "target", "target.db")
LOG = os.path.join(ROOT, "logs", "pause_listener.log")
STATE = os.path.join(ROOT, "data", "staging", "pause_listener_state.json")
TABLES = ("movie", "product_edition", "review", "review_mapping", "person",
          "field_assertion", "source_record", "quality_issue", "merge_decision")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    io.open(LOG, "a", encoding="utf-8").write("[%s] %s\n" % (
        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), msg))


def ro(path):
    c = sqlite3.connect("file:" + path.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=20)
    c.execute("PRAGMA temp_store=MEMORY")
    return c


def crawl_ok():
    try:
        c = ro(DB)
        n = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success'").fetchone()[0]
        c.close()
        return n
    except Exception:
        return 0


def target_counts():
    try:
        t = ro(TDB)
        d = {tb: t.execute("SELECT COUNT(*) FROM " + tb).fetchone()[0] for tb in TABLES}
        t.close()
        return d
    except Exception:
        return {}


def latest_tag():
    files = sorted(glob.glob(os.path.join(ROOT, "data", "staging", "exp_progress_*.json")),
                   key=os.path.getmtime, reverse=True)
    if not files:
        return None, None
    return os.path.basename(files[0])[len("exp_progress_"):-len(".json")], files[0]


def run(cmd):
    log("run: " + " ".join(cmd[-3:]))
    r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    tail = r.stdout.decode("utf-8", "replace").strip().splitlines()[-3:]
    log("exit=%d | %s" % (r.returncode, " / ".join(tail)))
    return r.returncode


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--stale", type=int, default=300)
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)
    log("listener start interval=%ds stale=%ds" % (args.interval, args.stale))
    last_ok = crawl_ok()
    last_change = time.time()
    handled_for = None
    while True:
        time.sleep(args.interval)
        tag, prog = latest_tag()
        if not tag:
            continue
        age = time.time() - os.path.getmtime(prog)
        ok = crawl_ok()
        if ok != last_ok:
            last_ok = ok
            last_change = time.time()
            handled_for = None
            continue
        paused = age > args.stale and (time.time() - last_change) > args.stale
        if paused and handled_for != tag:
            log("PAUSE detected tag=%s progress_age=%.0fs db_growth_age=%.0fs" % (
                tag, age, time.time() - last_change))
            base = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "crawl_success": ok}
            base.update(target_counts())
            io.open(os.path.join(ROOT, "data", "staging", "baseline_%s.json" % tag),
                    "w", encoding="utf-8").write(json.dumps(base, ensure_ascii=False, indent=1))
            # 调度器在跑（duty.active 存在）时它自己会在轮次结束跑管线，监听器不重复跑
            duty_marker = os.path.join(ROOT, "data", "staging", "duty.active")
            if os.path.isfile(duty_marker) and (time.time() - os.path.getmtime(duty_marker)) < 600:
                log("duty scheduler active; skip duplicate integration")
                handled_for = tag
                last_change = time.time()
                continue
            # 若最近 30 分钟已经跑过管线（例如占空比调度器刚跑完），不重复跑
            pipe_log = os.path.join(ROOT, "logs", "pipeline.log")
            if os.path.isfile(pipe_log) and (time.time() - os.path.getmtime(pipe_log)) < 1800:
                log("recent pipeline (<30min); skip duplicate integration")
                handled_for = tag
                last_change = time.time()
                continue
            env_tmp = os.path.join(ROOT, ".tmp", "sqltmp")
            os.makedirs(env_tmp, exist_ok=True)
            os.environ["TEMP"] = os.environ["TMP"] = os.environ["SQLITE_TMPDIR"] = env_tmp
            run([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"), "--force", "--skip-pg"])
            run([PY, os.path.join(ROOT, "crawler", "incremental_review.py"),
                 "--tag", tag, "--baseline", os.path.join(ROOT, "data", "staging", "baseline_%s.json" % tag)])
            io.open(STATE, "w", encoding="utf-8").write(json.dumps(
                {"last_tag": tag, "at": base["ts"], "crawl_success": ok}, ensure_ascii=False, indent=1))
            handled_for = tag
            last_change = time.time()


if __name__ == "__main__":
    sys.exit(main())
