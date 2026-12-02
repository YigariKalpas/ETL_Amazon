# -*- coding: utf-8 -*-
"""异步爬虫中间件 v3：粘滞出口 + 事件驱动轮换 + 重试矩阵 + 批内熔断。

研究用途：验证「异步并发 + TLS 指纹 + 代理」在真实网络下的吞吐/成功率。
状态值沿用项目的小写枚举（success/not_found/validation_page/...），保证与现有管线兼容。

v3 相对 v2 的调整（依据 5,000 页实验的实测结论）：
  1) 默认 --rotation-mode sticky：当前节点健康就继续用，不再每 30 请求硬切；
     实测轮换 66 个节点的验证页率 28.5%，而粘滞单出口只有 0.2%；
  2) 重试矩阵：validation_page / 403 / 429 / 503 / timeout 换节点重试（默认 2 次），
     404 不重试（省预算）；
  3) 批内熔断：出现验证页立即置位 abort 事件，本批未发出的请求改到新节点重发；
  4) 探活异步化 + 缓存：走商品页而不是 robots.txt，切换不再阻塞事件循环；
  5) 双层限速：全局并发（Semaphore）+ 每 IP 请求速率（--rate）；
  6) 记录节点级成功/尝试，供证据化选点使用。

用法：
  python crawler/crawl_middleware_async.py --source <csv|txt> --limit 60 --concurrency 10
  python crawler/crawl_middleware_async.py --source ... --rotation-mode batch --retry-max 0   # 复现旧实验
"""
from __future__ import annotations

import argparse
import asyncio
import io
import os
import random
import socket
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import aiosqlite
from curl_cffi.requests import AsyncSession

from proxy_pool import NoProxyAvailable, ProxyPool
from clash_pool import ClashPool

from crawl_middleware import (  # 复用判定与落盘
    ASIN_RE, ROBOT_MARKERS, SOFT404, ST_HTTP, ST_INVALID, ST_NOT_FOUND, ST_PARSE,
    ST_RESTRICTED, ST_SUCCESS, ST_TIMEOUT, ST_TRUNCATED, ST_VALIDATION, classify, ensure_db,
    load_source, snapshot_path_for,
)

ROOT = r"E:\ETL_Amazon"
DEFAULT_SOURCE = os.path.join(ROOT, "data", "crawler", "product_list.csv")
DEFAULT_PAGES = os.path.join(ROOT, "data", "raw", "pages")
DEFAULT_DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
LOG = os.path.join(ROOT, "logs", "crawl_middleware_async.log")
IMPERSONATE = ["chrome124", "chrome123", "chrome120", "edge101"]

# 可重试的状态：换节点/换指纹再来一次；404 与模板不匹配不重试；
# 断流短页（ST_TRUNCATED）也重试——换 IP 往往就能拿到完整页
RETRYABLE = {ST_VALIDATION, ST_RESTRICTED, ST_TIMEOUT, ST_HTTP, ST_TRUNCATED}

UPSERT = """INSERT INTO product_page
 (asin,source_url,final_url,status,http_status,attempts,fetched_at,snapshot_path,
  content_sha256,content_length,note,updated_at,try_count)
 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1)
 ON CONFLICT(asin) DO UPDATE SET
  try_count=COALESCE(product_page.try_count,0)+1,
  source_url=excluded.source_url, final_url=excluded.final_url,
  status=excluded.status,
  http_status=excluded.http_status, attempts=excluded.attempts, fetched_at=excluded.fetched_at,
  snapshot_path=COALESCE(excluded.snapshot_path, product_page.snapshot_path),
  content_sha256=COALESCE(excluded.content_sha256, product_page.content_sha256),
  content_length=COALESCE(excluded.content_length, product_page.content_length),
  note=excluded.note, updated_at=excluded.updated_at"""


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(line):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with io.open(LOG, "a", encoding="utf-8") as fh:
        fh.write("[%s] %s\n" % (utcnow(), line))


class RateLimiter:
    """每 IP 请求速率（平滑发送，替代"整批 10 并发 + 停 0.2s"的脉冲）。"""

    def __init__(self, rate):
        self.interval = (1.0 / rate) if rate and rate > 0 else 0.0
        self.next_at = 0.0
        self.lock = asyncio.Lock()

    async def acquire(self):
        if not self.interval:
            return
        async with self.lock:
            now = time.monotonic()
            wait = self.next_at - now
            self.next_at = max(now, self.next_at) + self.interval
        if wait > 0:
            await asyncio.sleep(wait)


class ChallengeGate:
    """【方案2】验证页触发全局短冷却：连续 N 个验证页后暂停全部 worker，
    避免在"验证页风暴"期继续烧请求预算（实测验证页 35% 时请求成本可到 10/页）。"""

    def __init__(self, base=60.0, threshold=3, max_cd=900.0):
        self.base = base
        self.threshold = threshold
        self.max_cd = max_cd
        self.consec = 0
        self.until = 0.0
        self.hits = 0
        self.cooldown_events = 0
        self.sleep_s = 0.0

    async def wait(self, log=None, deadline=0.0):
        while True:
            if deadline and time.time() > deadline:
                self.until = 0.0
                return
            d = self.until - time.monotonic()
            if d <= 0:
                return
            step = min(d, 5.0)
            await asyncio.sleep(step)
            self.sleep_s += step
            if log is not None and self.sleep_s - getattr(self, "_noted", 0) >= 60:
                self._noted = self.sleep_s
                log("COOLDOWN waiting remaining=%.0fs" % d)

    async def hit(self):
        self.hits += 1
        self.consec += 1
        if self.consec < self.threshold:
            return 0.0
        over = self.consec - self.threshold
        cd = min(self.max_cd, self.base * (1 + over))
        self.until = max(self.until, time.monotonic() + cd)
        self.consec = 0
        self.cooldown_events += 1
        return cd

    def ok(self):
        self.consec = 0

    def stats(self):
        return {"hits": self.hits, "cooldowns": self.cooldown_events,
                "sleep_s": round(self.sleep_s, 1),
                "until_in": round(max(0.0, self.until - time.monotonic()), 1)}


class Crawl:
    def __init__(self, *, pages_dir, db, sem, pool, cpool, limiter, timeout=30,
                 impersonate=None, tag=None, retry_max=2, retry_backoff=1.5,
                 abort_on_challenge=True, gate=None):
        self.pages_dir = pages_dir
        self.db = db
        self.sem = sem
        self.pool = pool
        self.cpool = cpool
        self.limiter = limiter
        self.timeout = timeout
        self.impersonate = impersonate
        self.tag = tag
        self.retry_max = max(0, retry_max)
        self.retry_backoff = retry_backoff
        self.abort_on_challenge = abort_on_challenge
        self.gate = gate or ChallengeGate(base=0, threshold=10 ** 9)  # 默认不冷却
        self.session = None
        self.node = None
        self.stats = {"requests": 0, "retries": 0, "aborted": 0, "requeued": 0,
                      "success": 0, "failed": 0, "bytes": 0}
        self.per_node = defaultdict(Counter)
        self.fail_streak = 0
        self.last_rotate = 0.0
        self.deadline = 0.0

    # ---------- 出口 ----------
    async def node_session(self):
        node = await self.cpool.ensure_sticky_node() if self.cpool else None
        if node != self.node:
            await self.close_session()
            self.session = AsyncSession()
            self.node = node
        return self.node

    async def close_session(self):
        if self.session is not None:
            try:
                await self.session.close()
            except Exception:
                pass
            self.session = None

    async def rotate(self, reason):
        if not self.cpool:
            return self.node
        node = await self.cpool.rotate_on_failure(reason=reason)
        if node != self.node:
            await self.close_session()
            self.session = AsyncSession()
            self.node = node
        return node

    # ---------- 单次请求 ----------
    async def request_once(self, asin):
        url = "https://www.amazon.com/dp/" + asin
        imp = self.impersonate or random.choice(IMPERSONATE)
        proxy = None
        if self.pool is not None:
            try:
                proxy = self.pool.pick()  # allow_direct=False：无可用代理时抛错，绝不直连
            except NoProxyAvailable:
                self.stats["requests"] += 1
                return ST_TIMEOUT, None, url, b"", "no_proxy_available", None
        self.stats["requests"] += 1
        try:
            r = await self.session.get(url, timeout=self.timeout, impersonate=imp,
                                       proxy=proxy, allow_redirects=True)
            body, code, final_url = r.content, r.status_code, str(r.url)
            # 断流检测：服务端/出口链会在约 299KB 处提前断开，HTTP 仍是 200。
            try:
                _clen = int(r.headers.get("content-length") or 0)
            except (TypeError, ValueError):
                _clen = 0
            if code == 200 and _clen and len(body) < _clen * 0.95:
                status, note = ST_TIMEOUT, "truncated_body"
            else:
                status, note = classify(code, body.decode("utf-8", "replace"), asin)
            if code in (403, 429, 503):
                status, note = ST_RESTRICTED, "http_%d" % code
            if code == 200:
                text = body.decode("utf-8", "replace")
                if any(m in text for m in ROBOT_MARKERS):
                    status, note = ST_VALIDATION, "robot_marker"
        except Exception as e:  # noqa: BLE001
            body, code, final_url = b"", None, url
            status, note = ST_PARSE, "exception:" + type(e).__name__
        if self.pool is not None and proxy:
            # 只记"传输层"结果；模板不匹配属于内容问题，不能算到出口头上
            self.pool.report(proxy, status in (ST_SUCCESS, ST_NOT_FOUND, ST_PARSE),
                             captcha=(status == ST_VALIDATION))
        if self.cpool:
            # 只有"节点问题"才影响节点分：404 算可用、验证页/403/429 算失败；
            # 模板不匹配（parse_failed）是内容问题，不惩罚节点，避免无谓换出口。
            if status in (ST_SUCCESS, ST_NOT_FOUND):
                self.cpool.record(self.node, True)
            elif status in RETRYABLE and status != ST_VALIDATION:
                # 验证页是"站点预算"问题（换 IP 反而更容易触发），不能算节点失败，
                # 否则好节点几秒内就被冷却，最终只能粘在 URLTest 组上。
                self.cpool.record(self.node, False)
        self.per_node[self.node or "-"][status] += 1
        return status, code, final_url, body, note, imp

    # ---------- 重试 + 熔断 ----------
    async def fetch(self, asin, abort_event=None):
        url = "https://www.amazon.com/dp/" + asin
        row = dict(asin=asin, source_url=url, final_url=url, status=ST_INVALID,
                   http_status=None, attempts=0, fetched_at=utcnow(), snapshot_path=None,
                   content_sha256=None, content_length=None, note="invalid_asin",
                   updated_at=utcnow())
        if not ASIN_RE.match(asin):
            return row
        status, code, final_url, body, note, imp = ST_TIMEOUT, None, url, b"", "", None
        attempt = 0
        for attempt in range(1, self.retry_max + 2):
            if abort_event is not None and abort_event.is_set():
                self.stats["aborted"] += 1
                return None  # 交给批级重发
            await self.gate.wait(log, self.deadline)   # 冷却等待（60s 心跳，受轮次硬时限约束）
            if self.deadline and time.time() > self.deadline:
                return None
            await self.node_session()
            await self.limiter.acquire()
            async with self.sem:
                status, code, final_url, body, note, imp = await self.request_once(asin)
            if status == ST_VALIDATION:
                cd = await self.gate.hit()
                if cd:
                    log("COOLDOWN %.0fs after %d challenges" % (cd, self.gate.hits))
            elif status in (ST_SUCCESS, ST_NOT_FOUND):
                self.gate.ok()
                self.fail_streak = 0
            if status in RETRYABLE and attempt <= self.retry_max:
                self.stats["retries"] += 1
                if status == ST_VALIDATION and self.abort_on_challenge and abort_event is not None:
                    abort_event.set()
                await asyncio.sleep(self.retry_backoff * attempt + random.uniform(0, 0.8))
                # 验证页是"站点预算"问题，不是节点坏了：保持粘滞，仅靠全局冷却等待；
                # 只有超时/403/429 才换节点，避免在首选节点之间反复横跳。
                if status != ST_VALIDATION:
                    self.fail_streak += 1
                    # 单点抖动不换节点：连续 3 次失败且距上次换节点 >180s 才轮换，
                    # 避免一次超时就把已验证的好节点换掉（换 IP 本身会触发验证页）。
                    if self.fail_streak >= 3 and (time.time() - self.last_rotate) > 180:
                        await self.rotate(status)
                        self.fail_streak = 0
                        self.last_rotate = time.time()
                continue
            break
        # 只保存"真页面"：验证页/壳页/异常页不落盘，既省磁盘，也避免覆盖同 ASIN 的旧好页
        if body and status in (ST_SUCCESS, ST_NOT_FOUND):
            path = snapshot_path_for(self.pages_dir, asin)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            import gzip as _gz
            import hashlib as _h
            # 原子写：先写 .tmp 再 rename，避免进程被杀时留下半截 gzip（会让下游 parse 崩）
            tmp_path = path + ".tmp%d" % os.getpid()
            with _gz.open(tmp_path, "wb", compresslevel=6) as fh:
                fh.write(body)
            os.replace(tmp_path, path)
            row.update(snapshot_path=os.path.abspath(path),
                       content_sha256=_h.sha256(body).hexdigest(), content_length=len(body))
        if self.tag:
            note = (note + ";" if note else "") + self.tag
        if self.retry_max and attempt > 1:
            note = (note + ";" if note else "") + "retry=%d" % (attempt - 1)
        row.update(status=status, http_status=code, final_url=final_url, attempts=attempt,
                   note=note, fetched_at=utcnow(), updated_at=utcnow())
        await self.db.execute(UPSERT, (row["asin"], row["source_url"], row["final_url"],
                                       row["status"], row["http_status"], row["attempts"],
                                       row["fetched_at"], row["snapshot_path"],
                                       row["content_sha256"], row["content_length"],
                                       row["note"], row["updated_at"]))
        await self.db.commit()
        if row["status"] == ST_SUCCESS:
            self.stats["success"] += 1
            self.stats["bytes"] += row["content_length"] or 0
        else:
            self.stats["failed"] += 1
        log("%s %s http=%s imp=%s node=%s %s" % (asin, row["status"], code, imp,
                                                 self.node, note))
        print("  %-11s -> %-15s http=%-4s %s %s" % (asin, row["status"], code, imp,
                                                    self.node or ""))
        return row

    async def fetch_batch(self, batch, abort_event):
        return await asyncio.gather(*[self.fetch(a, abort_event) for a in batch])


async def run(source, *, pages_dir, db_path, limit=None, concurrency=10, proxy_file=None,
              proxy_api=None, proxy_cooldown=600, timeout=30, impersonate=None,
              clash_api=None, clash_group="主代理", clash_proxy="http://127.0.0.1:7892",
              rotate_every=0, probe_url="https://www.amazon.com/dp/B00006HAXW",
              batch_pause=0.2, pending_only=False, shuffle_seed=None,
              max_success=0, max_seconds=0, tag=None, clash_nodes=None,
              rotation_mode="sticky", retry_max=2, retry_backoff=1.5,
              abort_on_challenge=True, rate=0.0, probe_ttl=600,
              challenge_cooldown=60.0, challenge_threshold=3, challenge_max=900.0,
              prefer_nodes=None, max_tries=4):
    ensure_db(db_path).close()
    try:  # 长跑期间阻止系统休眠（无需管理员权限）
        from keep_awake import keep_awake
        keep_awake()
    except Exception:
        pass
    asins = load_source(source)
    if pending_only:
        import sqlite3
        c = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
        done = {r[0] for r in c.execute(
            "SELECT asin FROM product_page WHERE status IN ('success','not_found')")}
        # 重试上限管理：累计尝试 >= max_tries 的行不再进入本轮队列（避免无底洞式重试）
        exhausted = {r[0] for r in c.execute(
            "SELECT asin FROM product_page WHERE COALESCE(try_count,0) >= ?", (max_tries,))}
        c.close()
        asins = [a for a in asins if a not in done and a not in exhausted]
        log("pending after filter: %d (excluded done=%d exhausted=%d)"
            % (len(asins), len(done), len(exhausted)))
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(asins)
    if limit:
        asins = asins[:limit]

    # 【KEY-160】端口 7901-7904 对应 mihomo 的 出口1-出口4 策略组，自动映射，
    # 避免通过 shell 传中文组名时被编码破坏。
    if clash_group in ("", "主代理"):
        try:
            _port = int((clash_proxy or "").rstrip("/").split(":")[-1])
        except ValueError:
            _port = 0
        if 7901 <= _port <= 7904:
            clash_group = "出口%d" % (_port - 7900)
    cpool = None
    if clash_api:
        cpool = ClashPool(api=clash_api, group=clash_group, proxy_url=clash_proxy,
                          probe_url=probe_url, timeout=timeout)
        cpool.probe_ttl = probe_ttl
        if prefer_nodes:
            cpool.prefer = [x.strip() for x in prefer_nodes.split(",") if x.strip()]
            log("prefer nodes: %s" % ",".join(cpool.prefer))
        if clash_nodes and os.path.isfile(clash_nodes):
            import json as _json
            _h = _json.load(io.open(clash_nodes, encoding="utf-8"))
            cpool.pool_nodes = [x["node"] for x in _h if x.get("ok")]
            log("loaded %d healthy nodes from %s" % (len(cpool.pool_nodes), clash_nodes))
        pool = ProxyPool([clash_proxy], cooldown_base=0, allow_direct=False)
    else:
        pool = (ProxyPool.from_file(proxy_file, cooldown_base=proxy_cooldown, allow_direct=False)
                if proxy_file else ProxyPool([], cooldown_base=proxy_cooldown, allow_direct=False))
        if proxy_api:
            extra = ProxyPool.from_api(proxy_api, cooldown_base=proxy_cooldown,
                                       allow_direct=False)
            pool = ProxyPool(list(pool.proxies) + list(extra.proxies),
                             cooldown_base=proxy_cooldown, allow_direct=False)

    db = await aiosqlite.connect(db_path, timeout=60)
    await db.execute("PRAGMA busy_timeout=60000")
    try:
        await db.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    sem = asyncio.Semaphore(max(1, concurrency))
    gate = ChallengeGate(base=challenge_cooldown, threshold=challenge_threshold,
                         max_cd=challenge_max)
    crawl = Crawl(pages_dir=pages_dir, db=db, sem=sem, pool=pool, cpool=cpool,
                  limiter=RateLimiter(rate), timeout=timeout, impersonate=impersonate,
                  tag=tag, retry_max=retry_max, retry_backoff=retry_backoff,
                  abort_on_challenge=abort_on_challenge, gate=gate)
    chunk = rotate_every if (rotation_mode == "batch" and rotate_every and rotate_every > 0) else 30
    t0 = time.time()
    # 硬性时限：冷却等待也受它约束，避免"20 分钟一轮"被 900s 冷却拖成 40+ 分钟
    crawl.deadline = (t0 + max_seconds) if max_seconds else 0.0
    batches = []
    # 【规模实验】进度落盘：供"分隔时段探测"，不依赖实时监听
    import json as _json
    progress_path = os.path.join(ROOT, "data", "staging",
                                 "exp_progress_%s.json" % (tag or "run"))
    def write_progress(done_targets, remaining, stopped=None):
        el = max(0.001, time.time() - t0)
        snap = {"tag": tag, "ts": utcnow(), "elapsed_s": round(el, 1),
                "targets": len(asins), "done_targets": done_targets, "remaining": remaining,
                "requests": crawl.stats["requests"], "success": crawl.stats["success"],
                "failed": crawl.stats["failed"], "retries": crawl.stats["retries"],
                "aborted": crawl.stats["aborted"], "requeued": crawl.stats["requeued"],
                "req_per_s": round(crawl.stats["requests"] / el, 2),
                "success_per_min": round(60.0 * crawl.stats["success"] / el, 1),
                "requests_per_success": round(crawl.stats["requests"] / max(1, crawl.stats["success"]), 3),
                "node": cpool.current if cpool else None,
                "stopped": stopped}
        os.makedirs(os.path.dirname(progress_path), exist_ok=True)
        with io.open(progress_path, "w", encoding="utf-8") as fh:
            _json.dump(snap, fh, ensure_ascii=False, indent=1)

    try:
        for i in range(0, len(asins), chunk):
            if max_seconds and (time.time() - t0) >= max_seconds:
                crawl.stats["stopped"] = "time_limit"
                break
            if max_success and crawl.stats["success"] >= max_success:
                crawl.stats["stopped"] = "success_target"
                break
            batch = asins[i:i + chunk]
            if rotation_mode == "batch" and cpool:
                await crawl.rotate("batch_rotation")
            node = await crawl.node_session()
            before = dict(crawl.stats)
            abort_ev = asyncio.Event()
            results = await crawl.fetch_batch(batch, abort_ev)
            aborted = [a for a, r in zip(batch, results) if r is None]
            if aborted and retry_max > 0:
                crawl.stats["requeued"] += len(aborted)
                await crawl.rotate("batch_aborted")
                await crawl.node_session()
                await crawl.fetch_batch(aborted, asyncio.Event())
            ok = sum(1 for r in results if r and r["status"] == ST_SUCCESS)
            size = len([r for r in results if r is not None]) or len(batch)
            batches.append({"node": node, "size": size, "success": ok,
                            "rate": round(ok / max(1, size), 3),
                            "aborted": len(aborted),
                            "latency_ms": cpool.latency.get(node) if cpool else None,
                            "seconds": round(time.time() - t0, 1)})
            log("BATCH %d mode=%s size=%d ok=%d rate=%.3f node=%s aborted=%d" % (
                len(batches), rotation_mode, size, ok, ok / max(1, size), node, len(aborted)))
            if len(batches) % 5 == 0 or len(batches) <= 3:
                write_progress(i + len(batch), max(0, len(asins) - (i + len(batch))))
                log("PROGRESS %d/%d ok=%d req=%d req/s=%.2f pages/min=%.1f node=%s" % (
                    i + len(batch), len(asins), crawl.stats["success"], crawl.stats["requests"],
                    crawl.stats["requests"] / max(0.001, time.time() - t0),
                    60.0 * crawl.stats["success"] / max(0.001, time.time() - t0),
                    cpool.current if cpool else "-"))
            if batch_pause and rotation_mode == "batch":
                await asyncio.sleep(batch_pause)
            del before
    finally:
        await crawl.close_session()
        await db.close()

    write_progress(len(asins), 0, stopped=crawl.stats.get("stopped"))
    stats = dict(crawl.stats)
    stats.update({"total": len(asins), "concurrency": concurrency, "proxies": len(pool),
                  "batches": batches, "rotation_mode": rotation_mode,
                  "retry_max": retry_max, "rate_limit": rate})
    stats["elapsed_s"] = round(time.time() - t0, 2)
    reqs = stats["requests"] or 1
    stats["req_per_s"] = round(reqs / stats["elapsed_s"], 2) if stats["elapsed_s"] else None
    stats["success_per_min"] = round(60.0 * stats["success"] / stats["elapsed_s"], 1) \
        if stats["elapsed_s"] else None
    stats["requests_per_success"] = round(reqs / max(1, stats["success"]), 3)
    stats["per_node"] = {k: dict(v) for k, v in crawl.per_node.items()}
    stats["challenge_gate"] = gate.stats()
    stats["proxy_pool"] = pool.stats()
    if cpool:
        stats["clash_pool"] = cpool.stats()
    return stats


def _single_instance(name, root):
    """进程级单实例锁：已有实例在跑则返回 None（防止同一端口重复采集）。"""
    tmp = os.path.join(root, ".tmp")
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
        with open(os.path.join(tmp, name + ".pid"), "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    except OSError:
        pass
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description="异步中间件 v3（粘滞 + 重试矩阵 + 批内熔断）")
    ap.add_argument("--source", "--list", dest="source", default=DEFAULT_SOURCE)
    ap.add_argument("--pages-dir", default=DEFAULT_PAGES)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-tries", type=int, default=6, help="累计尝试上限：达到后不再进入待采队列")
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--proxy-file", default="")
    ap.add_argument("--proxy-api", default="", help="代理 API（返回 JSON 列表）")
    ap.add_argument("--proxy-cooldown", type=int, default=600, help="代理冷却基数（秒）")
    ap.add_argument("--clash-api", default="", help="mihomo 控制器地址，如 http://127.0.0.1:9090")
    ap.add_argument("--clash-group", default="主代理")
    ap.add_argument("--clash-proxy", default="http://127.0.0.1:7892")
    ap.add_argument("--rotate-every", type=int, default=0, help="batch 模式下每 N 个 ASIN 切换一次")
    ap.add_argument("--rotation-mode", choices=["sticky", "batch"], default="sticky",
                    help="sticky=当前节点健康就继续用（默认）；batch=按批硬切（复现旧实验）")
    ap.add_argument("--retry-max", type=int, default=2, help="验证页/403/429/503/超时的换节点重试次数")
    ap.add_argument("--retry-backoff", type=float, default=1.5)
    ap.add_argument("--abort-on-challenge", dest="abort_on_challenge", action="store_true",
                    default=True, help="出现验证页即停止本批剩余请求（默认开启）")
    ap.add_argument("--no-abort-on-challenge", dest="abort_on_challenge", action="store_false")
    ap.add_argument("--rate", type=float, default=0.0, help="每 IP 请求速率上限（req/s，0=不限）")
    ap.add_argument("--probe-ttl", type=int, default=600, help="探活结果缓存秒数")
    ap.add_argument("--challenge-cooldown", type=float, default=60.0, help="连续验证页触发的冷却基数（秒，0=关闭）")
    ap.add_argument("--challenge-threshold", type=int, default=3, help="连续多少个验证页触发冷却")
    ap.add_argument("--challenge-max", type=float, default=900.0, help="冷却上限（秒）")
    ap.add_argument("--prefer-nodes", default="", help="首选节点，逗号分隔（按顺序优先）")
    ap.add_argument("--probe-url", default="https://www.amazon.com/dp/B00006HAXW")
    ap.add_argument("--batch-pause", type=float, default=0.2)
    ap.add_argument("--pending-only", action="store_true", help="跳过库中已 success/not_found 的 ASIN")
    ap.add_argument("--shuffle-seed", type=int, default=None)
    ap.add_argument("--max-success", type=int, default=0, help="达到 N 个成功即停止")
    ap.add_argument("--max-seconds", type=int, default=0, help="运行 N 秒后停止")
    ap.add_argument("--tag", default="", help="写入 note 的批次标记")
    ap.add_argument("--clash-nodes", default="", help="预扫描的健康节点 JSON（node_health.json）")
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--impersonate", default="")
    args = ap.parse_args(argv)
    # 单实例锁按 tag 区分：多出口并行时每个端口各自一个进程
    _guard = _single_instance("crawler_" + (args.tag or "default"), ROOT)
    if _guard is None:
        print("another crawler is already running; exit", flush=True)
        return 0
    stats = asyncio.run(run(args.source, pages_dir=args.pages_dir, db_path=args.db,
                            limit=args.limit or None, concurrency=args.concurrency,
                            proxy_file=args.proxy_file or None,
                            proxy_api=args.proxy_api or None,
                            proxy_cooldown=args.proxy_cooldown,
                            clash_api=args.clash_api or None,
                            clash_group=args.clash_group,
                            clash_proxy=args.clash_proxy,
                            rotate_every=args.rotate_every,
                            rotation_mode=args.rotation_mode,
                            retry_max=args.retry_max,
                            retry_backoff=args.retry_backoff,
                            abort_on_challenge=args.abort_on_challenge,
                            rate=args.rate,
                            probe_ttl=args.probe_ttl,
                            challenge_cooldown=args.challenge_cooldown,
                            challenge_threshold=args.challenge_threshold,
                            challenge_max=args.challenge_max,
                            prefer_nodes=args.prefer_nodes or None,
                            max_tries=args.max_tries,
                            probe_url=args.probe_url,
                            batch_pause=args.batch_pause,
                            pending_only=args.pending_only,
                            shuffle_seed=args.shuffle_seed,
                            max_success=args.max_success,
                            max_seconds=args.max_seconds,
                            tag=args.tag or None,
                            clash_nodes=args.clash_nodes or None,
                            timeout=args.timeout,
                            impersonate=args.impersonate or None))
    print("SUMMARY " + str(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
