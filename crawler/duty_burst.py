# -*- coding: utf-8 -*-
"""多出口轮次调度器 v3（突发窗口策略）。

依据最近两天的实测：
  - 新出口 IP 的"预算窗口"只在前 20~40 分钟有效（60~130 pages/min），随后验证页风暴（1~4 pages/min）；
  - 因此把长轮次改成 20 分钟短轮次 + 每轮换新节点 + 4 出口并行；
  - OFF 缩短到 30/45/60 分钟（按本轮 ppm 自适应），尽快吃到下一个预算窗口。

用法：
  python crawler/duty_burst.py --ports 7901,7902,7903,7904 --on-min 20 --concurrency 6
停止：写 data/staging/duty.stop
"""
from __future__ import annotations

import argparse
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import duty_cycle as dc

ROOT = dc.ROOT
PY = dc.PY
STOP = dc.STOP
STATE = dc.STATE
ACTIVE = dc.ACTIVE
NL = dc.NL
LOG = os.path.join(ROOT, "logs", "duty_burst.log")
API = "http://127.0.0.1:9090"
NODE_HEALTH = os.path.join(ROOT, "data", "staging", "node_health.json")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    io.open(LOG, "a", encoding="utf-8").write("[%s] %s" % (
        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), msg) + NL)
    print(msg, flush=True)


def port_alive(port):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=2)
        s.close()
        return True
    except OSError:
        return False


def switch_group(port, node):
    group = "出口%d" % (port - 7900)
    req = urllib.request.Request(API + "/proxies/" + urllib.parse.quote(group),
                                 data=json.dumps({"name": node}).encode(),
                                 method="PUT", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8):
            return True
    except Exception as exc:
        log("switch %s -> %s failed: %s" % (group, node, type(exc).__name__))
        return False


# 实测可用的轮换池（按近两天成功率/验证页率挑选）；node_health.json 里有死节点（美国aw1/香港aw1/mieru 等），
# 全池轮换会把坏节点摊到每一轮，所以只用人工白名单。
CURATED = [
    "美国aw2", "中转线路1-新加坡6", "中转线路1-韩国4", "中转线路1-法国4",
    "中转线路1-日本2", "中转线路1-香港HKT2", "中转节点0-香港大带宽8",
    "中转线路1-台湾4", "中转节点0-新加坡4",
]


def build_pool(base_prefer):
    pool = []
    for n in (base_prefer or "").split(","):
        n = n.strip()
        if n and n not in pool:
            pool.append(n)
    for n in CURATED:
        if n not in pool:
            pool.append(n)
    return pool


def pick_nodes(pool, n, start, used):
    """从 pool 里挑 n 个不同的、且能成功切换的节点（按 start 轮转）。"""
    out = []
    i = 0
    tries = 0
    while len(out) < n and tries < len(pool) * 2:
        name = pool[(start + i) % len(pool)]
        i += 1
        tries += 1
        if name in used:
            continue
        if name in out:
            continue
        out.append(name)
    return out


def count_pages(tags):
    if isinstance(tags, str):
        tags = [tags]
    cond = " OR ".join(["note LIKE ?"] * len(tags))
    args = ["%" + t + "%" for t in tags]
    try:
        c = dc.ro_db()
        n = c.execute("SELECT COUNT(*) FROM product_page WHERE status='success' AND (" + cond + ")", args).fetchone()[0]
        c.close()
        return n
    except Exception:
        return 0


def off_minutes(ppm):
    # 缩短 OFF：轮次尽量连续，靠轮内 7 分钟换 IP 维持预算
    if ppm >= 40:
        return 10
    if ppm >= 15:
        return 15
    return 20


# ---- 端口健康监听 ----
LIVE = {}          # port -> tag（当前轮次）
LIVE_START = {}    # port -> 本轮开始时间
MON_LOCK = threading.Lock()


def port_health(tag, minutes=8):
    try:
        c = dc.ro_db()
        thr = c.execute("select strftime('%Y-%m-%dT%H:%M:%SZ','now', ?)",
                        ("-%d minutes" % minutes,)).fetchone()[0]
        rows = c.execute("select status from product_page where updated_at > ? and note like ?",
                         (thr, "%" + tag + "%")).fetchall()
        c.close()
    except Exception:
        return 0, 0
    n = len(rows)
    ok = sum(1 for (s,) in rows if s == "success")
    return n, ok


def _monitor(stop_evt, pool):
    """后台监听：某端口 8 分钟成功率 <35%、或完全不出页 -> 立刻换节点；
    连续两次仍差 -> 切到「自动选择」(URLTest) 让 mihomo 自己挑。"""
    last_switch = {}
    bad = {}
    rotated = {}
    while not stop_evt.wait(45):
        with MON_LOCK:
            active = dict(LIVE)
            starts = dict(LIVE_START)
        for port, tag in active.items():
            n, ok = port_health(tag)
            ratio = (ok / n) if n else 0.0
            now = time.time()
            idle = now - starts.get(port, now)
            degraded = (n >= 12 and ratio < 0.35) or (n == 0 and idle > 420) or (n < 5 and idle > 600)
            if not degraded:
                bad[port] = 0
                continue
            if now - last_switch.get(port, 0) < 180:
                continue
            bad[port] = bad.get(port, 0) + 1
            if bad[port] >= 2:
                target = "自动选择"
            else:
                idx = (rotated.get(port, 0) + 1) % max(1, len(pool))
                rotated[port] = idx
                target = pool[idx]
            if switch_group(port, target):
                log("MONITOR port %d degraded (n=%d ok=%d ratio=%.2f idle=%.0fs) -> %s"
                    % (port, n, ok, ratio, idle, target))
                last_switch[port] = now


def _heartbeat(stop_evt):
    while not stop_evt.wait(60):
        try:
            os.makedirs(os.path.dirname(ACTIVE), exist_ok=True)
            io.open(ACTIVE, "w", encoding="utf-8").write(
                datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        except OSError:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports", default="7901,7902,7903,7904")
    ap.add_argument("--on-min", type=float, default=15)
    ap.add_argument("--rotate-min", type=float, default=7, help="轮内每隔 N 分钟换一次出口 IP（0=不换）")
    ap.add_argument("--concurrency", type=int, default=4, help="每个出口的并发")
    ap.add_argument("--rate", type=float, default=1.5, help="每个出口的请求速率上限（req/s，0=不限）")
    ap.add_argument("--max-tries", type=int, default=6, help="单行累计尝试上限（达到后停止重试）")
    ap.add_argument("--cooldown", type=float, default=900)
    ap.add_argument("--threshold", type=int, default=5)
    ap.add_argument("--ingest-every", type=int, default=2)
    ap.add_argument("--tag-prefix", default="b")
    ap.add_argument("--prefer-nodes", default="美国aw2,中转线路1-新加坡6,中转线路1-韩国4,中转线路1-日本2,中转线路1-香港HKT2")
    ap.add_argument("--rounds", type=int, default=0)
    ap.add_argument("--target-total", type=int, default=0)
    args = ap.parse_args(argv)

    guard = dc._single_instance("duty")
    if guard is None:
        log("another duty instance is running; exit")
        return 0

    env_tmp = os.path.join(ROOT, ".tmp", "sqltmp")
    os.makedirs(env_tmp, exist_ok=True)
    for k in ("TEMP", "TMP", "SQLITE_TMPDIR"):
        os.environ[k] = env_tmp
    try:
        from keep_awake import keep_awake
        keep_awake()
    except Exception:
        pass

    stop_evt = threading.Event()
    threading.Thread(target=_heartbeat, args=(stop_evt,), name="hb", daemon=True).start()
    threading.Thread(target=dc._mihomo_watchdog, args=(stop_evt,), name="mihomo", daemon=True).start()

    SESSION_TAG = datetime.now().strftime("%H%M")
    ports = [int(p) for p in args.ports.split(",") if p.strip()]
    pool = build_pool(args.prefer_nodes)
    threading.Thread(target=_monitor, args=(stop_evt, pool), name="mon", daemon=True).start()
    log("burst start ports=%s on=%gmin conc=%d pool=%d monitor=on session=%s"
        % (ports, args.on_min, args.concurrency, len(pool), SESSION_TAG))

    procs = []
    rnd = 0
    total_ok = 0
    while True:
        if os.path.isfile(STOP):
            log("stop file found; exit")
            for p in procs:
                p.wait()
            break
        if args.rounds and rnd >= args.rounds:
            log("rounds done")
            break
        live_ports = [p for p in ports if port_alive(p)]
        if not live_ports:
            dc.ensure_mihomo()
            log("no live ports; retry in 60s")
            time.sleep(60)
            continue
        rnd += 1
        dc.ensure_mihomo()
        tags = []
        handles = []
        t0 = time.time()
        used = set()
        for i, port in enumerate(live_ports):
            node = ""
            for cand in pick_nodes(pool, 3, rnd * len(live_ports) + i, used):
                if switch_group(port, cand):
                    node = cand
                    used.add(cand)
                    break
            # tag 必须带会话唯一前缀：否则重启后轮次号重复，count_pages 会把历史行一起算进来
            tag = "%s%s%dp%d" % (args.tag_prefix, SESSION_TAG, rnd, port)
            tags.append(tag)
            with MON_LOCK:
                LIVE[port] = tag
                LIVE_START[port] = t0
            cmd = [PY, os.path.join(ROOT, "crawler", "crawl_middleware_async.py"),
                   "--pending-only", "--shuffle-seed", str(2026 + rnd),
                   "--concurrency", str(args.concurrency),
                   "--clash-api", API,
                   "--clash-proxy", "http://127.0.0.1:%d" % port,
                   "--clash-group", "出口%d" % (port - 7900),
                   "--clash-nodes", NODE_HEALTH,
                   "--retry-max", "1", "--no-abort-on-challenge",
                   "--challenge-cooldown", str(args.cooldown),
                   "--challenge-threshold", str(args.threshold),
                   "--challenge-max", "1800",
                   "--rate", str(args.rate),
                   "--max-tries", str(args.max_tries),
                   "--max-seconds", str(int(args.on_min * 60)),
                   "--tag", tag]
            if node:
                cmd += ["--prefer-nodes", node + "," + args.prefer_nodes]
            rlog = os.path.join(ROOT, "logs", "round_%s.log" % tag)
            fh = io.open(rlog, "ab")
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                                 creationflags=0x00000800)  # CREATE_NO_WINDOW
            log("round %d port %d node=%s tag=%s pid=%d" % (rnd, port, node, tag, p.pid))
            handles.append((p, fh))
        next_switch = t0 + args.rotate_min * 60 if args.rotate_min else 0.0
        rollout = rnd * len(live_ports)
        while any(p.poll() is None for p, _ in handles):
            time.sleep(5)
            if next_switch and time.time() >= next_switch:
                next_switch = time.time() + args.rotate_min * 60
                rollout += len(live_ports)
                for i, port in enumerate(live_ports):
                    for cand in pick_nodes(pool, 3, rollout + i, used):
                        if switch_group(port, cand):
                            used.add(cand)
                            log("round %d port %d mid-round switch -> %s" % (rnd, port, cand))
                            break
        with MON_LOCK:
            LIVE.clear()
            LIVE_START.clear()
        for p, fh in handles:
            try:
                fh.close()
            except OSError:
                pass
        dur = max(1e-6, time.time() - t0)
        ok = count_pages(tags)
        total_ok += ok
        ppm = ok / (dur / 60.0)
        off = off_minutes(ppm)
        log("round %d ended: %d pages in %.0f min (%.1f pages/min) total=%d off=%d"
            % (rnd, ok, dur / 60.0, ppm, total_ok, off))
        try:
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            io.open(STATE, "w", encoding="utf-8").write(json.dumps(
                {"round": rnd, "tags": tags, "pages": ok, "ppm": round(ppm, 1),
                 "off_min": off, "total": total_ok, "pending": dc.pending_count(),
                 "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
                ensure_ascii=False, indent=1))
        except OSError:
            pass
        if args.ingest_every and rnd % max(1, args.ingest_every) == 0:
            dc.ingest_async(tags[0], procs)
        if args.target_total and total_ok >= args.target_total:
            log("target reached (%d)" % total_ok)
            break
        if dc.pending_count() == 0:
            log("no pending pages; finish ingest then exit")
            break
        end = time.time() + off * 60
        while time.time() < end:
            if os.path.isfile(STOP):
                log("stop during off; exit")
                break
            for p in list(procs):
                if p.poll() is not None:
                    log("ingest finished rc=%s" % p.returncode)
                    procs.remove(p)
            time.sleep(30)

    for p in procs:
        try:
            p.wait(timeout=7200)
        except Exception:
            pass
    log("burst exit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
