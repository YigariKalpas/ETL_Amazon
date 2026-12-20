# -*- coding: utf-8 -*-
"""四出口并行采集：N 个出口各自粘滞 + 每出口限速，共享一个 ASIN 队列。

与单出口版本（crawl_middleware_async.py）的区别：
  1) 每个出口一个 AsyncSession / Semaphore / RateLimiter（互不共享连接与令牌）；
  2) 共享 asyncio.Queue，worker 从队列取 ASIN，失败可跨出口重投一次；
  3) 每出口独立 ClashPool（绑定自己的 select 组），一个出口被挑战只影响自己；
  4) 聚合进度 JSON（含每出口 req/成功/验证页），供 10 分钟探针读取。

用法：
  python crawler/crawl_multi_exit.py --exits 7901,7902,7903,7904 --tag multi4 --max-success 50000
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import random
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import aiosqlite

from clash_pool import ClashPool
from crawl_middleware import (ST_NOT_FOUND, ST_RESTRICTED, ST_SUCCESS, ST_TIMEOUT,
                              ST_VALIDATION, ensure_db, load_source)
from crawl_middleware_async import Crawl, RateLimiter, log
from proxy_pool import ProxyPool

ROOT = r"E:\ETL_Amazon"
DEFAULT_SOURCE = os.path.join(ROOT, "data", "crawler", "product_list.csv")
DEFAULT_PAGES = os.path.join(ROOT, "data", "raw", "pages")
DEFAULT_DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
RETRY_STATUSES = {ST_VALIDATION, ST_RESTRICTED, ST_TIMEOUT}


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def run(source, *, exits, groups, pages_dir, db_path, limit=None,
              per_exit_concurrency=3, per_exit_rate=1.2, pending_only=False,
              shuffle_seed=None, max_success=0, max_seconds=0, tag=None,
              clash_api="http://127.0.0.1:9090", clash_nodes="", timeout=30,
              retry_max=2, retry_backoff=1.5, progress_every=60):
    ensure_db(db_path).close()
    try:  # 长跑期间阻止系统休眠（无需管理员权限）
        from keep_awake import keep_awake
        keep_awake()
    except Exception:
        pass
    asins = load_source(source)
    if pending_only:
        c = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
        done = {r[0] for r in c.execute(
            "SELECT asin FROM product_page WHERE status IN ('success','not_found')")}
        c.close()
        asins = [a for a in asins if a not in done]
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(asins)
    if limit:
        asins = asins[:limit]

    db = await aiosqlite.connect(db_path, timeout=30)
    queue = asyncio.Queue()
    for a in asins:
        queue.put_nowait(a)

    crawls = []
    for idx, (port, group) in enumerate(zip(exits, groups), start=1):
        pool = ProxyPool(["http://127.0.0.1:%d" % port], cooldown_base=0, allow_direct=False)
        cpool = ClashPool(api=clash_api, group=group,
                          proxy_url="http://127.0.0.1:%d" % port,
                          probe_url="https://www.amazon.com/dp/B00006HAXW", timeout=timeout)
        cpool.probe_ttl = 600
        if clash_nodes and os.path.isfile(clash_nodes):
            h = json.load(io.open(clash_nodes, encoding="utf-8"))
            cpool.pool_nodes = [x["node"] for x in h if x.get("ok")]
        crawl = Crawl(pages_dir=pages_dir, db=db,
                      sem=asyncio.Semaphore(max(1, per_exit_concurrency)),
                      pool=pool, cpool=cpool, limiter=RateLimiter(per_exit_rate),
                      timeout=timeout, tag=tag, retry_max=retry_max,
                      retry_backoff=retry_backoff, abort_on_challenge=True)
        crawls.append(crawl)

    KEYS = ("requests", "success", "failed", "retries", "aborted", "requeued", "bytes")
    requeued_n = [0]

    def totals():
        # 【KEY】每个 worker 都读同一份 crawl.stats，用"增量"会互相覆盖导致翻倍；
        # 这里直接汇总各出口 Crawl 的累计计数，口径与 DB 一致。
        t = {k: sum(c.stats.get(k, 0) for c in crawls) for k in KEYS}
        t["requeued"] = requeued_n[0]
        return t
    per_exit = defaultdict(Counter)
    attempts = defaultdict(int)
    done_evt = asyncio.Event()
    lock = asyncio.Lock()
    t0 = time.time()
    progress_path = os.path.join(ROOT, "data", "staging",
                                 "exp_progress_%s.json" % (tag or "multi"))

    def snapshot(stopped=None):
        el = max(0.001, time.time() - t0)
        t = totals()
        return {"tag": tag, "ts": utcnow(), "elapsed_s": round(el, 1),
                "mode": "multi-exit", "exits": len(crawls),
                "targets": len(asins), "done_targets": t["requests"],
                "remaining": queue.qsize(),
                "requests": t["requests"], "success": t["success"],
                "failed": t["failed"], "retries": t["retries"],
                "aborted": t["aborted"], "requeued": t["requeued"],
                "req_per_s": round(t["requests"] / el, 2),
                "success_per_min": round(60.0 * t["success"] / el, 1),
                "requests_per_success": round(t["requests"] / max(1, t["success"]), 3),
                "per_exit": {k: dict(v) for k, v in per_exit.items()},
                "stopped": stopped}

    def write_progress(stopped=None):
        os.makedirs(os.path.dirname(progress_path), exist_ok=True)
        with io.open(progress_path, "w", encoding="utf-8") as fh:
            json.dump(snapshot(stopped), fh, ensure_ascii=False, indent=1)

    async def monitor():
        while not done_evt.is_set():
            await asyncio.sleep(progress_every)
            write_progress()
            s = snapshot()
            log("MULTI progress success=%d req=%d req/s=%.2f ppm=%.1f" % (
                s["success"], s["requests"], s["req_per_s"], s["success_per_min"]))

    async def worker(exit_id, crawl):
        while True:
            try:
                asin = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                row = await crawl.fetch(asin)
            except Exception as exc:  # noqa: BLE001
                log("MULTI worker%d error %s %s" % (exit_id, asin, type(exc).__name__))
                queue.put_nowait(asin)
                continue
            status = row["status"] if row else ST_TIMEOUT
            async with lock:
                per_exit[exit_id][status] += 1
                attempts[asin] += 1
                if max_success and totals()["success"] >= max_success:
                    done_evt.set()
            if status in RETRY_STATUSES and attempts[asin] <= 1:
                requeued_n[0] += 1
                queue.put_nowait(asin)

    mon = asyncio.create_task(monitor())
    tasks = []
    for i, crawl in enumerate(crawls, start=1):
        for _ in range(max(1, per_exit_concurrency)):
            tasks.append(asyncio.create_task(worker(i, crawl)))
    try:
        pending = set(tasks)
        while pending:
            if max_seconds and (time.time() - t0) >= max_seconds:
                done_evt.set()
                break
            if done_evt.is_set():
                break
            _, pending = await asyncio.wait(pending, timeout=5,
                                            return_when=asyncio.FIRST_COMPLETED)
    finally:
        done_evt.set()
        for t in tasks:
            t.cancel()
        mon.cancel()
        for crawl in crawls:
            await crawl.close_session()
        write_progress(stopped="max_success" if (max_success and agg["success"] >= max_success) else None)
        await db.close()

    stats = totals()
    stats.update({"targets": len(asins), "exits": len(crawls), "batches": [],
                  "rotation_mode": "sticky-multi", "retry_max": retry_max,
                  "per_exit_concurrency": per_exit_concurrency, "per_exit_rate": per_exit_rate,
                  "per_exit": {k: dict(v) for k, v in per_exit.items()}})
    el = max(0.001, time.time() - t0)
    stats["elapsed_s"] = round(el, 2)
    stats["req_per_s"] = round(stats["requests"] / el, 2)
    stats["success_per_min"] = round(60.0 * stats["success"] / el, 1)
    stats["requests_per_success"] = round(stats["requests"] / max(1, stats["success"]), 3)
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="四出口并行采集")
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--pages-dir", default=DEFAULT_PAGES)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--exits", default="7901,7902,7903,7904")
    ap.add_argument("--groups", default="出口1,出口2,出口3,出口4")
    ap.add_argument("--exit-concurrency", type=int, default=3)
    ap.add_argument("--exit-rate", type=float, default=1.2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pending-only", action="store_true")
    ap.add_argument("--shuffle-seed", type=int, default=None)
    ap.add_argument("--max-success", type=int, default=0)
    ap.add_argument("--max-seconds", type=int, default=0)
    ap.add_argument("--tag", default="multi4")
    ap.add_argument("--clash-api", default="http://127.0.0.1:9090")
    ap.add_argument("--clash-nodes", default=os.path.join(ROOT, "data", "staging", "node_health.json"))
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--retry-max", type=int, default=2)
    ap.add_argument("--progress-every", type=int, default=60)
    args = ap.parse_args(argv)
    exits = [int(x) for x in args.exits.split(",") if x.strip()]
    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    if len(groups) != len(exits):
        raise SystemExit("exits 与 groups 数量必须一致")
    stats = asyncio.run(run(args.source, exits=exits, groups=groups,
                            pages_dir=args.pages_dir, db_path=args.db,
                            limit=args.limit or None,
                            per_exit_concurrency=args.exit_concurrency,
                            per_exit_rate=args.exit_rate,
                            pending_only=args.pending_only,
                            shuffle_seed=args.shuffle_seed,
                            max_success=args.max_success,
                            max_seconds=args.max_seconds,
                            tag=args.tag, clash_api=args.clash_api,
                            clash_nodes=args.clash_nodes, timeout=args.timeout,
                            retry_max=args.retry_max,
                            progress_every=args.progress_every))
    print("SUMMARY " + str(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
