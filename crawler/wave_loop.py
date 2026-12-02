#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""【KEY-27】分波采集守护：波内自适应退避，波间自适应冷却。

为什么需要它：
  实测该出口按"请求预算"限制：一波大约放出 130~200 次请求，之后几乎全是验证页。
  单靠波内暂停无法恢复（限制持续数十分钟到数小时），必须波间冷却。
  本脚本用「本波新增成功数」判断波次质量，动态决定休息多久。

退出条件（任一）：
  1) 存在 data/crawler/STOP
  2) 达到 --target-success（累计成功数）
  3) 超过 --max-hours
  4) 连续 --max-blocked-waves 波几乎没有新增成功

合规：只降速/等待/停止，不绕过验证，不更换出口。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime

ROOT = r"E:\ETL_Amazon"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
CRAWLER = os.path.join(ROOT, "crawler", "crawl_product_pages.py")
PURGE = os.path.join(ROOT, "crawler", "purge_invalid_snapshots.py")
PIPELINE = os.path.join(ROOT, "crawler", "run_pipeline.py")
# 【KEY-98】探测冷却阶梯：恢复窗口时最多晚 20 分钟，之后逐步拉长到 4 小时
# 【KEY-103】实测：窗口关闭后 15-30 分钟多半恢复（wave1->2、wave10->11），
# 原 20min/60min/2h/4h 的探测冷却过于保守，改为 10/20/30/60 分钟。
# 【KEY-126】实测 2026-11-12 13:23 后连续 12 次探测全 closed（>1.5h），
# 且每次探测都是一次真实请求、可能延长惩罚期。改为 90min → 3h → 6h 的稀疏探测。
PROBE_COOLDOWN = [5400, 10800, 21600]


def decide_wave(gain, sample_used, aborted, rate_lt=0.5, abort_healthy=0.6,
                blocked_if_gain_lt=0):
    """【KEY-128】判定本波是否"仍被限流"。

    两个历史 bug 的修复点：
      1) 比例必须用本波真实样本 sample_used，不能用自适应后的 cur_sample（曾把 35/40 判成 blocked）；
      2) 中止不等于被限流：产出健康（≥60%）时只是撞到验证页尾巴，只做短暂冷却。
    返回 (blocked, ratio, threshold)。
    """
    ratio = float(gain) / max(1, sample_used)
    threshold = (blocked_if_gain_lt if blocked_if_gain_lt > 0
                 else max(5, int(sample_used * rate_lt)))
    healthy_abort = aborted and ratio >= abort_healthy
    blocked = (gain < threshold) or (aborted and not healthy_abort)
    return blocked, ratio, threshold
RUNTIME = os.path.join(ROOT, "data", "crawler", "runtime")


def write_marker(role: str, extra: dict) -> None:
    """【KEY-74】进程自报身份，供 process_status.py 汇总。"""
    try:
        os.makedirs(RUNTIME, exist_ok=True)
        payload = {"role": role, "pid": os.getpid(),
                   "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        payload.update(extra)
        with open(os.path.join(RUNTIME, role + ".json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError:
        pass


def clear_marker(role: str) -> None:
    try:
        os.remove(os.path.join(RUNTIME, role + ".json"))
    except OSError:
        pass
DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
STOP = os.path.join(ROOT, "data", "crawler", "STOP")
LOGDIR = os.path.join(ROOT, "logs")


def log(msg: str) -> None:
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    os.makedirs(LOGDIR, exist_ok=True)
    with open(os.path.join(LOGDIR, "wave_loop.log"), "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def next_wave_index() -> int:
    """【KEY-30】按已有日志续编号，避免重启后覆盖上一次的波次日志（那是证据）。"""
    os.makedirs(LOGDIR, exist_ok=True)
    mx = 0
    for name in os.listdir(LOGDIR):
        if name.startswith("wave_") and name.endswith(".log"):
            try:
                mx = max(mx, int(name[5:8]))
            except ValueError:
                pass
    return mx + 1


def counts() -> dict:
    conn = sqlite3.connect(DB)
    try:
        rows = conn.execute("SELECT status, COUNT(*) FROM product_page GROUP BY status").fetchall()
    finally:
        conn.close()
    return {r[0]: r[1] for r in rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="分波采集守护")
    ap.add_argument("--delay", type=float, default=10.0,
                    help="最小请求间隔；实测窗口约 115-190 请求，10s 为上限工作点")
    ap.add_argument("--jitter", type=float, default=2.0)
    ap.add_argument("--concurrency", type=int, default=2)
    # 【KEY-111】实测：窗口在 ~115 请求后开始返回验证页（wave108：100 成功 + 17 张验证页），
    # 从 120 起跳；只有成功率 >85% 才放大到 190，避免把预算烧在验证页上。
    # 【KEY-126】从 40 起爬：恢复后第一波不该用大样本（撞墙一次就要等 90 分钟）
    ap.add_argument("--sample-per-wave", type=int, default=40)
    ap.add_argument("--target-success", type=int, default=1000)
    ap.add_argument("--max-hours", type=float, default=8.0)
    ap.add_argument("--cooldown-ok", type=int, default=60, help="波次健康时休息秒数")
    # 【KEY-126】预算自适应：实测"用满 96-120 次/30min 后必被封锁 1.5-2.5 小时"，
    # 说明站点惩罚期远长于 30 分钟窗口。策略改为保守稳态（70 起），只有连续全成功才 +5，
    # 一旦出现验证页/中止立刻 -20。宁可慢一点，也不要进入"撞墙-长冷却"循环。
    ap.add_argument("--budget", type=int, default=0, help="固定预算（0=用自适应初值）")
    ap.add_argument("--budget-init", type=int, default=70, help="自适应预算初值（次/窗口）")
    ap.add_argument("--budget-min", type=int, default=40, help="预算下限")
    ap.add_argument("--budget-max", type=int, default=110, help="预算上限")
    ap.add_argument("--budget-step", type=int, default=5, help="连续健康波次的预算增量")
    ap.add_argument("--budget-cut", type=int, default=20, help="出现验证页/中止时的预算回撤")
    ap.add_argument("--budget-window", type=float, default=1800.0, help="预算窗口秒数")
    # 【KEY-126】惩罚期 90 分钟起：探测在惩罚期内会续命，改成"少探、长等"
    ap.add_argument("--cooldown-blocked", type=int, default=5400, help="被限流时首次冷却秒数（90min）")
    ap.add_argument("--cooldown-cap", type=int, default=21600, help="冷却上限秒数（6h）")
    # 【KEY-127】"是否仍被限流"必须按样本比例判定：样本 40 时固定阈值 40 永远不达标，
    # 会把健康波（gain=33/40）误判为被限流并冷却 90 分钟。
    ap.add_argument("--blocked-if-gain-lt", type=int, default=0,
                    help="新增成功少于该绝对值即视为仍被限流（0=改用比例判定）")
    ap.add_argument("--blocked-if-rate", type=float, default=0.5,
                    help="新增成功的比例低于该值即视为仍被限流")
    ap.add_argument("--max-blocked-waves", type=int, default=5)
    ap.add_argument("--delay-max", type=float, default=20.0,
                    help="被限流时逐波放大间隔，上限秒数（降低单位时间请求量）")
    # 【KEY-112】采集优先：撞到限流立刻收工，不在波内干等 10 分钟再中止
    ap.add_argument("--abort-after-blocks", type=int, default=1,
                    help="本波连续几轮窗口恶化就中止（越小越省预算）")
    ap.add_argument("--refresh-every-waves", type=int, default=0,
                    help="每 N 个波次刷新一次目标层（0=不刷新；采集优先时保持 0）")
    # 【KEY-93】自适应波次大小：上一波成功率低就少采，避免把预算耗在验证页上
    ap.add_argument("--adaptive", type=int, default=1, help="1=按上波成功率调整每波目标数")
    ap.add_argument("--sample-min", type=int, default=30)
    ap.add_argument("--sample-max", type=int, default=110)
    args = ap.parse_args(argv)

    t0 = time.monotonic()   # 【KEY-29】用单调时钟：机器休眠/改系统时间不应让 max-hours 提前结束
    wave = next_wave_index() - 1
    blocked_streak = 0
    cooldown = args.cooldown_blocked
    cur_delay = args.delay
    cur_sample = max(args.sample_min, min(args.sample_max, args.sample_per_wave))
    cur_budget = args.budget or max(args.budget_min, min(args.budget_max, args.budget_init))
    probe_streak = 0

    base = counts()
    log("start: success=%d target=%d delay=%.0fs sample/wave=%d maxHours=%.1f"
        % (base.get("success", 0), args.target_success, args.delay,
           args.sample_per_wave, args.max_hours))

    while True:
        if os.path.isfile(STOP):
            log("STOP found -> exit")
            break
        if (time.monotonic() - t0) / 3600.0 >= args.max_hours:
            log("max hours reached -> exit")
            break
        cur = counts()
        if cur.get("success", 0) >= args.target_success:
            log("target reached: success=%d -> exit" % cur["success"])
            break
        # 【KEY-94】开波前先探测窗口：被限流就跳过整波，不把预算耗在验证页上
        # 【KEY-98】探测冷却用独立阶梯 20min -> 1h -> 2h -> 4h，恢复时最多晚 20 分钟
        probe = subprocess.run([PY, CRAWLER, "--probe"], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if probe.returncode == 2:
            probe_streak += 1
            idx = min(probe_streak - 1, len(PROBE_COOLDOWN) - 1)
            cooldown = min(PROBE_COOLDOWN[idx], args.cooldown_cap)
            log("probe: window closed (streak=%d) -> cooldown %ds"
                % (probe_streak, cooldown))
            end = time.monotonic() + cooldown
            while time.monotonic() < end and not os.path.isfile(STOP):
                time.sleep(min(30, max(1, end - time.monotonic())))
            continue
        probe_streak = 0

        if blocked_streak >= args.max_blocked_waves:
            log("blocked %d waves in a row -> exit" % blocked_streak)
            break

        wave += 1
        before = counts().get("success", 0)
        # 无效件（验证页）回填为待采集，避免它们占着状态位
        subprocess.run([PY, PURGE, "--apply"], capture_output=True)

        wave_log = os.path.join(LOGDIR, "wave_%03d.log" % wave)
        sample_used = cur_sample      # 【KEY-128】本波真实样本，判定只用它，不用自适应后的值
        write_marker("wave", {"wave": wave, "delay": cur_delay, "target": args.target_success})
        log("wave %d start: success=%d pending_purged, delay=%.0fs" % (wave, before, cur_delay))
        with open(wave_log, "w", encoding="utf-8") as fh:
            subprocess.run(
                [PY, "-u", CRAWLER,
                 "--sample", str(cur_sample),
                 "--delay", str(cur_delay),
                 "--jitter", str(args.jitter),
                 "--concurrency", str(args.concurrency),
                 # 【KEY-113】滑动窗口预算：窗口内用满 N 次就等滑出，比固定间隔更贴站点限额
                 "--budget", str(cur_budget), "--budget-window", str(args.budget_window),
                 "--backoff-window", "10", "--backoff-bad", "4",
                 "--backoff-base", "60", "--backoff-factor", "2", "--backoff-cap", "300",
                 "--abort-after-blocks", str(args.abort_after_blocks)],
                stdout=fh, stderr=subprocess.STDOUT)

        after = counts().get("success", 0)
        gain = after - before
        # 【KEY-112】本波是否因限流被中止（决定是"健康冷却"还是"被限流冷却"）
        aborted_by_limit = False
        try:
            with open(wave_log, encoding="utf-8", errors="replace") as fh:
                aborted_by_limit = "backoff_abort" in fh.read()
        except OSError:
            pass
        log("wave %d end: gain=%d success_total=%d (sample=%d)"
            % (wave, gain, after, sample_used))

        blocked_wave, wave_ratio, blocked_threshold = decide_wave(
            gain, sample_used, aborted_by_limit,
            rate_lt=args.blocked_if_rate,
            blocked_if_gain_lt=args.blocked_if_gain_lt)

        if args.adaptive:
            if blocked_wave:
                new_budget = max(args.budget_min, cur_budget - args.budget_cut)
            elif wave_ratio > 0.85:
                new_budget = min(args.budget_max, cur_budget + args.budget_step)
            else:
                new_budget = cur_budget
            if new_budget != cur_budget:
                log("budget %d -> %d (rate %.0f%%%s)"
                    % (cur_budget, new_budget, 100.0 * wave_ratio,
                       ", blocked" if blocked_wave else ""))
            cur_budget = new_budget
            if blocked_wave:
                new_sample = max(args.sample_min, int(cur_sample * 0.7))
            elif wave_ratio > 0.85:
                new_sample = min(args.sample_max, cur_budget, cur_sample + 10)
            else:
                new_sample = min(cur_sample, cur_budget)
            new_sample = max(args.sample_min, new_sample)
            if new_sample != cur_sample:
                log("sample %d -> %d (last wave success rate %.0f%%)"
                    % (cur_sample, new_sample, 100.0 * wave_ratio))
            cur_sample = new_sample

        if args.refresh_every_waves and wave % args.refresh_every_waves == 0:
            log("refresh target layer ...")
            with open(os.path.join(LOGDIR, "refresh.log"), "a", encoding="utf-8") as rf:
                rc = subprocess.run([PY, "-u", PIPELINE], cwd=ROOT, stdout=rf,
                                    stderr=subprocess.STDOUT).returncode
            log("refresh exit=%d" % rc)

        if not blocked_wave:
            blocked_streak = 0
            # 撞到验证页尾巴但产出健康：短暂冷却后继续，不进入 90 分钟惩罚
            cooldown = 300 if aborted_by_limit else args.cooldown_ok
            # 【KEY-103】健康波次快速回落到最优工作点（floor=args.delay）
            new_delay = max(args.delay, cur_delay * 0.85)
        else:
            blocked_streak += 1
            cooldown = min(args.cooldown_blocked * (2 ** (blocked_streak - 1)), args.cooldown_cap)
            # 【KEY-28】仍被限流：放大间隔（少发请求），下一波用更慢的节奏
            # 【KEY-103】被限流只温和放大（×1.25），避免 30s 的过度回退浪费预算
            new_delay = min(cur_delay * 1.25, args.delay_max)
        if abs(new_delay - cur_delay) > 0.5:
            log("delay %.0fs -> %.0fs" % (cur_delay, new_delay))
        cur_delay = new_delay
        log("cooldown %d s (blocked_streak=%d, gain=%d/%d=%.0f%%, threshold=%d%s)"
            % (cooldown, blocked_streak, gain, sample_used, 100.0 * wave_ratio,
               blocked_threshold, ", blocked" if blocked_wave else ""))

        # 【KEY-126】惩罚期内不再探测：每探一次都是真实请求，可能把惩罚期续上。
        # 冷却结束后由循环顶部的"开波前探测"统一判断（PROBE_COOLDOWN 阶梯 90min/3h/6h）。
        end = time.monotonic() + cooldown
        while time.monotonic() < end:
            if os.path.isfile(STOP):
                break
            time.sleep(min(10, max(1, end - time.monotonic())))
        if os.path.isfile(STOP):
            log("STOP found during cooldown -> exit")
            break

    clear_marker("wave")
    log("end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
