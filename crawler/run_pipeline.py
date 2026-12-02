# -*- coding: utf-8 -*-
"""【KEY-61】一键刷新流水线：解析 → 分类 → 实体 → 人物 → 血缘 → 上映/冲突 → 落盘 → 自检。

顺序（run_id 为每次执行的批次号）：
  1 parse_product_page.py        快照 -> 暂存 JSON
  2 classify_products.py         任务3 分类
  3 movie_entities.py            任务4 实体与合并判定
  4 person_entities.py           任务5 人物
  5 build_field_assertions.py    任务9 血缘断言
  6 release_dates.py             任务6 上映（含 inferred 上界）
  7 field_conflicts.py           任务7 字段选择/冲突
  8 build_target_db.py           落盘 SQLite（先建好 review 表）
  9 dedup_reviews.py             任务8 去重（读 review 表）
 10 build_target_db.py           再落盘一次，带上 review_mapping
 11 load_target_pg.py            同步 PostgreSQL
 12 verify_target_db.py          目标层自检

用法：
  python crawler/run_pipeline.py
  python crawler/run_pipeline.py --skip-pg      # 不同步 PG
  python crawler/run_pipeline.py --from 3       # 从第 3 步开始
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import time
from datetime import datetime

ROOT = r"E:\ETL_Amazon"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
CRAWLER = os.path.join(ROOT, "crawler")
LOGDIR = os.path.join(ROOT, "logs")

# 人工复核结果作为稳定输入：存在则每次全量重跑自动回灌（否则会被 entities 步骤重新生成而丢失）
DECISIONS_CANDIDATES = [
    os.path.join(ROOT, "data", "staging", "entities", "review_queue_decisions.csv"),
    os.path.join(ROOT, "docs", "review_queue_decisions.csv"),  # 随仓库提交的副本，保证换机可复现
]
DECISIONS = next((p for p in DECISIONS_CANDIDATES if os.path.isfile(p)), DECISIONS_CANDIDATES[0])
ENTITIES_CMD = ["movie_entities.py"] + (["--apply-review", DECISIONS] if os.path.isfile(DECISIONS) else [])

STEPS = [
    ("parse", ["parse_product_page.py"]),
    ("classify", ["classify_products.py", "--rules", os.path.join(ROOT, "design", "产品分类规则_v0.4.json")]),
    ("entities", ENTITIES_CMD),
    ("persons", ["person_entities.py"]),
    # 【KEY-120】先物化评论 extract：后续 3 次建库共享同一份缓存，避免每次重扫 3.4 GB 分片
    ("extract", ["build_target_db.py", "--extract-only"]),
    # 先落一次目标层：评论级血缘断言要读 target.db 的 review 表，顺序不能反
    # 【KEY-120】中间态建库跳过 4,500 万行断言装载，只有 final(target2) 需要
    ("target0", ["build_target_db.py", "--skip-assertions"]),
    ("lineage", ["build_field_assertions.py"]),
    ("target1", ["build_target_db.py", "--skip-assertions"]),
    ("release", ["release_dates.py"]),
    ("conflicts", ["field_conflicts.py"]),
    ("dedup", ["dedup_reviews.py"]),
    ("target2", ["build_target_db.py"]),
    ("pg", ["load_target_pg.py"]),
    ("verify", ["verify_target_db.py"]),
]


STATE = os.path.join(ROOT, "data", "staging", ".pipeline_state.json")


def fingerprint():
    """【KEY-95】用采集库的行数/成功数/最新抓取时间做输入指纹，判断是否需要重跑。"""
    import sqlite3
    db = os.path.join(ROOT, "data", "crawler", "products.sqlite")
    if not os.path.isfile(db):
        return None
    conn = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    try:
        rows = conn.execute("SELECT COUNT(*) FROM product_page").fetchone()[0]
        ok = conn.execute("SELECT COUNT(*) FROM product_page WHERE status='success'").fetchone()[0]
        last = conn.execute("SELECT MAX(fetched_at) FROM product_page").fetchone()[0]
    finally:
        conn.close()
    return {"rows": rows, "success": ok, "max_fetched": last}

def main(argv=None) -> int:
    # 【KEY-68】子进程输出含中文/替换字符，Windows 控制台默认 GBK 会 UnicodeEncodeError
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", type=int, default=1, help="从第几步开始（1 起）")
    ap.add_argument("--skip-pg", action="store_true")
    ap.add_argument("--force", action="store_true", help="忽略指纹，强制全跑")
    args = ap.parse_args(argv)
    # 【KEY-150】TEMP 固定到项目内：沙箱临时目录可能在长跑中途消失，
    # 导致 SQLite 建临时索引时报 "unable to open database file"。
    tmpdir = os.path.join(ROOT, ".tmp", "sqltmp")
    os.makedirs(tmpdir, exist_ok=True)
    for _k in ("TEMP", "TMP", "SQLITE_TMPDIR"):
        os.environ[_k] = tmpdir
    # 【KEY-151】全局管线锁：调度器与暂停监听器可能同时触发，两个管线并发写 target.db
    # 会互相拖慢（实测并发跑 9.9 小时）并有写坏风险。
    lock_path = os.path.join(ROOT, "data", "staging", "pipeline.lock")
    if os.path.isfile(lock_path):
        age = time.time() - os.path.getmtime(lock_path)
        if age < 3 * 3600:
            print("another pipeline seems running (lock age %.0fs); exit" % age)
            return 0
    io.open(lock_path, "w", encoding="utf-8").write(str(os.getpid()))
    try:
        return _run_steps(args, lock_path)
    finally:
        try:
            os.remove(lock_path)
        except OSError:
            pass


def _run_steps(args, lock_path):
    # 【KEY-151】全局管线锁：调度器与暂停监听器可能同时触发，两个管线并发写 target.db
    # 会互相拖慢（实测并发跑 9.9 小时）并有写坏风险。
    lock_path = os.path.join(ROOT, "data", "staging", "pipeline.lock")
    if os.path.isfile(lock_path):
        age = time.time() - os.path.getmtime(lock_path)
        if age < 3 * 3600:
            print("another pipeline seems running (lock age %.0fs); exit" % age)
            return 0
    io.open(lock_path, "w", encoding="utf-8").write(str(os.getpid()))
    try:
        return _run_steps(args, lock_path)
    finally:
        try:
            os.remove(lock_path)
        except OSError:
            pass


def _run_steps(args, lock_path):
    os.makedirs(LOGDIR, exist_ok=True)
    log_path = os.path.join(LOGDIR, "pipeline.log")
    t0 = time.time()
    failed = []

    fp = fingerprint()
    if fp and not args.force and args.start == 1:
        try:
            with open(STATE, "r", encoding="utf-8") as fh:
                prev = json.load(fh)
        except (OSError, ValueError):
            prev = {}
        if prev.get("fingerprint") == fp:
            print("no new data since last run（fingerprint=%s），跳过全量管线"
                  % fp)
            print("如需强制重跑：--force")
            return 0

    for idx, (name, cmd) in enumerate(STEPS, start=1):
        if idx < args.start:
            continue
        if args.skip_pg and name == "pg":
            print("[%02d] %-10s SKIP (--skip-pg)" % (idx, name))
            continue
        started = time.time()
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write("[%s] step %02d %s start\n" % (datetime.now().strftime("%H:%M:%S"), idx, name))
        r = subprocess.run([PY] + [os.path.join(CRAWLER, cmd[0])] + cmd[1:],
                           cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode("utf-8", "replace")
        tail = "\n".join(out.strip().splitlines()[-4:])
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(out + "\n")
        print("[%02d] %-10s exit=%d  %.1fs" % (idx, name, r.returncode, time.time() - started))
        if tail:
            for line in tail.splitlines():
                print("      " + line)
        if r.returncode != 0:
            failed.append(name)
            break

    print("\nelapsed = %.1f s" % (time.time() - t0))
    if failed:
        print("FAILED at: %s（日志 %s）" % (", ".join(failed), log_path))
        return 1
    if fp:
        try:
            with open(STATE, "w", encoding="utf-8") as fh:
                json.dump({"fingerprint": fp,
                           "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                          fh, ensure_ascii=False)
        except OSError:
            pass
    print("pipeline ok（日志 %s）" % log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
