# -*- coding: utf-8 -*-
"""全量续采调度器 v2：采集与入库并行。

策略（来自前几轮实验）：
  - 单口粘滞 + 首选节点（美国aw2 / 法国4 ...），验证页只冷却不换节点；
  - 采集连续跑（默认每轮 240 分钟），OFF 按本轮产出自适应（>=40 -> 15min ... <5 -> 240min）；
  - **入库改为后台并行**：每 --ingest-every 轮触发一次 run_pipeline（非阻塞），
    采集不中断；用 pipeline.lock 保证同一时刻只有一个管线；
  - 队列耗尽或达到 --target-total 时：等当前管线结束，再跑一次最终入库 + 复盘。

用法：
  python crawler/duty_cycle.py --target-total 118000 --prefer-nodes "美国aw2,中转线路1-法国4"
停止：写 data/staging/duty.stop
"""
from __future__ import annotations

import argparse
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
LOG = os.path.join(ROOT, "logs", "duty_cycle.log")
STOP = os.path.join(ROOT, "data", "staging", "duty.stop")
ROUND_CAP_S = 1800      # 单轮采集上限（秒）；到点换一轮，避免会话老化
STALL_KILL_S = 420      # 采集日志无输出超过该秒数即判定卡死
STATE = os.path.join(ROOT, "data", "staging", "duty_state.json")
ACTIVE = os.path.join(ROOT, "data", "staging", "duty.active")
LOCK = os.path.join(ROOT, "data", "staging", "pipeline.lock")
NL = chr(10)


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    io.open(LOG, "a", encoding="utf-8").write("[%s] %s" % (
        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), msg) + NL)
    print(msg, flush=True)


def _single_instance(name):
    """进程级单实例锁：已有同名实例在跑则返回 None（避免重复采集/重复入库）。"""
    tmp = os.path.join(ROOT, ".tmp")
    try:
        os.makedirs(tmp, exist_ok=True)
    except OSError:
        pass
    path = os.path.join(tmp, name + ".lock")
    f = open(path, "a+b")
    try:
        if f.tell() == 0:
            f.write(b"\0")
            f.flush()
        f.seek(0)
        try:
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except ImportError:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    try:
        with io.open(os.path.join(tmp, name + ".pid"), "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    except OSError:
        pass
    return f


def ro_db():
    c = sqlite3.connect("file:" + os.path.join(ROOT, "data", "crawler", "products.sqlite").replace(os.sep, "/") + "?mode=ro", uri=True, timeout=30)
    c.execute("PRAGMA temp_store=MEMORY")
    return c


def count_pages(tag):
    try:
        c = ro_db()
        n = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success' AND note LIKE ?",
                      ("%" + tag + "%",)).fetchone()[0]
        c.close()
        return n
    except Exception:
        return 0


def pending_count():
    try:
        c = ro_db()
        done = c.execute("SELECT COUNT(*) FROM product_page WHERE status IN ('success','not_found')").fetchone()[0]
        c.close()
        return max(0, 253059 - done)
    except Exception:
        return -1


def pipeline_running():
    if not os.path.isfile(LOCK):
        return False
    return (time.time() - os.path.getmtime(LOCK)) < 3 * 3600



MIHOMO = r"E:\Clash_VPN\verge-mihomo-alpha.exe"
MI_DIR = os.path.join(ROOT, ".tmp", "mihomo")
MI_CONF = os.path.join(MI_DIR, "config_multi.yaml")


def ensure_mihomo():
    """7892 不可用时拉起 mihomo（后台作业会被系统回收，需自动补起）。"""
    import socket
    def alive():
        try:
            s = socket.create_connection(("127.0.0.1", 7892), timeout=2)
            s.close()
            return True
        except OSError:
            return False
    if alive():
        return True
    log("mihomo down; restarting")
    try:
        subprocess.Popen([MIHOMO, "-d", MI_DIR, "-f", MI_CONF], cwd=ROOT,
                         creationflags=0x00000008)
    except Exception as exc:
        log("mihomo start failed: %s" % type(exc).__name__)
        return False
    for _ in range(10):
        time.sleep(2)
        if alive():
            log("mihomo ready")
            return True
    log("mihomo still down")
    return False


def _mihomo_watchdog(stop_evt):
    while not stop_evt.wait(60):
        ensure_mihomo()

def off_minutes(ppm):
    if ppm >= 40:
        return 15
    if ppm >= 20:
        return 45
    if ppm >= 5:
        return 120
    return 240


def ingest_async(tag, procs):
    """后台触发一次管线；已有管线在跑则跳过。返回 Popen 或 None。"""
    for p in list(procs):
        if p.poll() is not None:
            procs.remove(p)
    if procs:
        log("ingest skipped: pipeline already running (pid=%d)" % procs[0].pid)
        return None
    if pipeline_running():
        log("ingest skipped: pipeline.lock is fresh")
        return None
    logf = os.path.join(ROOT, "logs", "ingest_%s_%s.log" % (
        tag, datetime.now().strftime("%Y%m%dT%H%M%S")))
    out = io.open(logf, "a", encoding="utf-8")
    proc = subprocess.Popen([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"),
                             "--force", "--skip-pg"],
                            cwd=ROOT, stdout=out, stderr=subprocess.STDOUT)
    log("ingest started (background) pid=%d log=%s" % (proc.pid, os.path.basename(logf)))
    procs.append(proc)
    return proc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--on-min", type=float, default=240)
    ap.add_argument("--target-total", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=0)
    ap.add_argument("--tag-prefix", default="all")
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--cooldown", type=float, default=900)
    ap.add_argument("--threshold", type=int, default=5)
    ap.add_argument("--prefer-nodes", default="")
    ap.add_argument("--clash-proxy", default="http://127.0.0.1:7892", help="本地出口端口")
    ap.add_argument("--clash-group", default="主代理", help="mihomo 策略组名")
    ap.add_argument("--ingest-every", type=int, default=2, help="每 N 轮后台触发一次入库")
    ap.add_argument("--no-ingest-async", dest="ingest_async", action="store_false", default=True)
    args = ap.parse_args(argv)
    _guard = _single_instance("duty")
    if _guard is None:
        log("another duty_cycle is running; exit this instance")
        return 0
    env_tmp = os.path.join(ROOT, ".tmp", "sqltmp")
    os.makedirs(env_tmp, exist_ok=True)
    for k in ("TEMP", "TMP", "SQLITE_TMPDIR"):
        os.environ[k] = env_tmp
    try:  # 调度器常驻期间也阻止系统休眠（否则 OFF 期间机器休眠，轮次之间会出现小时级空档）
        from keep_awake import keep_awake
        keep_awake()
    except Exception:
        pass
    try:  # 调度器常驻期间也阻止系统休眠（否则 OFF 期间机器休眠，轮次之间会出现小时级空档）
        from keep_awake import keep_awake
        keep_awake()
    except Exception:
        pass
    io.open(ACTIVE, "w", encoding="utf-8").write(str(os.getpid()))
    import threading
    _stop_hb = threading.Event()

    def _heartbeat():
        while not _stop_hb.wait(60):
            try:
                os.utime(ACTIVE, None)
            except OSError:
                pass

    threading.Thread(target=_heartbeat, name="duty-heartbeat", daemon=True).start()
    ensure_mihomo()
    threading.Thread(target=_mihomo_watchdog, args=(_stop_hb,), name="mihomo-watchdog", daemon=True).start()
    log("duty v2 start on=%gmin target=%d pending=%d ingest_every=%d async=%s prefer=%s" % (
        args.on_min, args.target_total, pending_count(), args.ingest_every,
        args.ingest_async, args.prefer_nodes or "-"))
    procs = []
    rnd = 0
    total_ok = 0
    while True:
        if os.path.isfile(STOP):
            log("stop file found; finish pending ingest then exit")
            for p in procs:
                p.wait()
            return 0
        if args.rounds and rnd >= args.rounds:
            log("rounds done")
            for p in procs:
                p.wait()
            return 0
        if args.target_total and total_ok >= args.target_total:
            log("target reached (%d)" % total_ok)
            for p in procs:
                p.wait()
            return 0
        rnd += 1
        ensure_mihomo()
        tag = "%s%d" % (args.tag_prefix, rnd)
        log("round %d ON %.0f min tag=%s (pending=%d)" % (rnd, args.on_min, tag, pending_count()))
        # 端口 -> 策略组映射必须在拼 cmd 之前完成（否则本轮仍用默认“主代理”组）
        if args.clash_group in ("", "主代理"):
            try:
                _port = int(args.clash_proxy.rstrip("/").split(":")[-1])
            except ValueError:
                _port = 0
            if 7901 <= _port <= 7904:
                args.clash_group = "出口%d" % (_port - 7900)
        cmd = [PY, os.path.join(ROOT, "crawler", "crawl_middleware_async.py"),
               "--pending-only", "--shuffle-seed", "2026",
               "--concurrency", str(args.concurrency),
               "--clash-api", "http://127.0.0.1:9090",
               "--clash-proxy", args.clash_proxy,
               "--clash-group", args.clash_group,
               "--clash-nodes", os.path.join(ROOT, "data", "staging", "node_health.json"),
               "--retry-max", "1", "--no-abort-on-challenge",
               "--challenge-cooldown", str(args.cooldown),
               "--challenge-threshold", str(args.threshold),
               "--challenge-max", "3600",
               "--max-seconds", str(int(min(args.on_min * 60, ROUND_CAP_S))), "--tag", tag]
        if args.prefer_nodes:
            cmd += ["--prefer-nodes", args.prefer_nodes]
        t0 = time.time()
        # 带停滞看门狗：采集日志超过 STALL_KILL_S 没有新行就判定卡死并重启本轮，
        # 避免 curl_cffi 会话在换节点后挂住、整轮空转。
        round_log = os.path.join(ROOT, "logs", "round_%s.log" % tag)
        rfh = io.open(round_log, "ab")
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=rfh, stderr=subprocess.STDOUT)
        crawl_log = os.path.join(ROOT, "logs", "crawl_middleware_async.log")
        last_sig = time.time()
        last_size = -1
        while proc.poll() is None:
            time.sleep(10)
            try:
                sz = os.path.getmtime(crawl_log)
            except OSError:
                sz = last_size
            if sz != last_size:
                last_size = sz
                last_sig = time.time()
            elif time.time() - last_sig > STALL_KILL_S:
                log("crawler stalled %.0fs without log output; killing pid=%d"
                    % (time.time() - last_sig, proc.pid))
                try:
                    proc.kill()
                except OSError:
                    pass
                break
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        try:
            rfh.close()
        except OSError:
            pass
        try:
            with io.open(round_log, "rb") as fh:
                out = fh.read()[-4000:]
        except OSError:
            out = b""
        dur = max(1e-6, time.time() - t0)
        ok = count_pages(tag)
        total_ok += ok
        ppm = ok / (dur / 60.0)
        tail = out.decode("utf-8", "replace").strip().splitlines()[-2:]
        log("round %d ended: %d pages in %.0f min (%.1f pages/min) total=%d | %s" % (
            rnd, ok, dur / 60.0, ppm, total_ok, " / ".join(tail)))
        if ok == 0 or pending_count() == 0:
            log("no more pages; wait ingest then final pipeline + exit")
            for p in procs:
                p.wait()
            subprocess.run([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"),
                            "--force", "--skip-pg"], cwd=ROOT)
            subprocess.run([PY, os.path.join(ROOT, "crawler", "incremental_review.py"),
                            "--tag", tag], cwd=ROOT)
            return 0
        if args.ingest_async and rnd % max(1, args.ingest_every) == 0:
            ingest_async(tag, procs)
        elif not args.ingest_async:
            subprocess.run([PY, os.path.join(ROOT, "crawler", "run_pipeline.py"),
                            "--force", "--skip-pg"], cwd=ROOT)
            subprocess.run([PY, os.path.join(ROOT, "crawler", "incremental_review.py"),
                            "--tag", tag], cwd=ROOT)
        off = off_minutes(ppm)
        io.open(STATE, "w", encoding="utf-8").write(json.dumps(
            {"round": rnd, "tag": tag, "pages": ok, "ppm": round(ppm, 1),
             "off_min": off, "total": total_ok, "ingest_running": len(procs),
             "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
            ensure_ascii=False, indent=1))
        log("round %d OFF %.0f min (ppm=%.1f, ingest_running=%d)" % (rnd, off, ppm, len(procs)))
        end = time.time() + off * 60
        while time.time() < end:
            if os.path.isfile(STOP):
                log("stop during off; wait ingest then exit")
                for p in procs:
                    p.wait()
                return 0
            for p in list(procs):
                if p.poll() is not None:
                    log("ingest finished pid=%d rc=%s" % (p.pid, p.returncode))
                    procs.remove(p)
            time.sleep(30)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    finally:
        try:
            _stop_hb.set()
        except NameError:
            pass
        try:
            os.remove(ACTIVE)
        except OSError:
            pass
