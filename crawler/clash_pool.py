# -*- coding: utf-8 -*-
"""Clash 节点池：通过 mihomo 控制器切换节点，并在切换后探活。

与 proxy_pool.ProxyPool 的区别：
  - ProxyPool 管的是"代理 URL 列表"（每个 URL 一个出口）；
  - ClashPool 管的是"节点名"（同一个本地端口，不同出口），适合订阅型配置。

流程：pick → switch → probe（真实请求一次）→ 成功则返回，失败换下一个。
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.parse
import urllib.request

import urllib.error

GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance", "Direct", "Reject", "Compatible"}


class ClashPool:
    def __init__(self, api="http://127.0.0.1:9090", group="主代理", secret="",
                 proxy_url="http://127.0.0.1:7892", probe_url="https://www.amazon.com/robots.txt",
                 timeout=15, cooldown=300):
        self.api = api.rstrip("/")
        self.group = group
        self.secret = secret
        self.proxy_url = proxy_url
        self.probe_url = probe_url
        self.timeout = timeout
        self.cooldown = cooldown
        self.score = {}
        self.fails = {}
        self.cooldown_until = {}
        self.current = None
        self.latency = {}
        self.pool_nodes = []
        self.pool_idx = 0
        self.prefer = []   # 首选节点（按顺序优先使用）
        self._switch_lock = None
        # 【v3】粘滞 + 证据化选点：每节点成功/尝试计数 + 探测缓存
        self.ok_count = {}
        self.try_count = {}
        self.probe_ok_at = {}
        self.probe_ttl = 600

    # ---------- API ----------
    def _req(self, path, method="GET", payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if self.secret:
            headers["Authorization"] = "Bearer " + self.secret
        req = urllib.request.Request(self.api + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                body = r.read().decode()
            return json.loads(body) if body.strip() else {}
        except Exception:
            return {}

    def group_info(self):
        return self._req("/proxies/" + urllib.parse.quote(self.group))

    def nodes(self):
        info = self.group_info()
        all_nodes = info.get("all") or []
        out = []
        for n in all_nodes:
            if n in ("DIRECT", "REJECT"):
                continue
            meta = self._req("/proxies/" + urllib.parse.quote(n))
            if meta.get("type") not in GROUP_TYPES:
                out.append(n)
        return out

    def switch(self, name):
        self._req("/proxies/" + urllib.parse.quote(self.group), "PUT", {"name": name})
        self.current = name

    # ---------- 探活 ----------
    def probe(self, timeout=None):
        import curl_cffi.requests as creq
        t0 = time.time()
        try:
            r = creq.get(self.probe_url, proxy=self.proxy_url, timeout=timeout or self.timeout,
                         impersonate="chrome120")
            ms = int((time.time() - t0) * 1000)
            return (200 <= r.status_code < 400), ms
        except Exception:
            return False, int((time.time() - t0) * 1000)

    def ensure_node(self, max_tries=3):
        """选一个健康节点并切换，探活通过才返回节点名。"""
        if self.pool_nodes:
            n = len(self.pool_nodes)
            for k in range(min(max_tries, n)):
                name = self.pool_nodes[(self.pool_idx + k) % n]
                self.switch(name)
                ok, ms = self.probe()
                if ok:
                    self.pool_idx = (self.pool_idx + k + 1) % n
                    self.current = name
                    self.score[name] = min(100, self.score.get(name, 100) + 5)
                    self.latency[name] = ms
                    return name
                self.report(name, False)
            # 兜底：切到 URLTest 组（自动选择），它内部会挑健康节点
            self.switch("自动选择")
            ok, ms = self.probe()
            if ok:
                self.current = "自动选择"
                self.latency["自动选择"] = ms
                return "自动选择"
            return None
        now = time.time()
        candidates = [n for n in self.nodes() if self.cooldown_until.get(n, 0) <= now]
        candidates.sort(key=lambda n: (-self.score.get(n, 100), self.latency.get(n, 9999)))
        for name in candidates[:max_tries]:
            self.switch(name)
            ok, ms = self.probe()
            if ok:
                self.score[name] = min(100, self.score.get(name, 100) + 5)
                self.latency[name] = ms
                self.fails[name] = 0
                self.current = name
                return name
            self.report(name, False)
        return None

    def report(self, name, ok):
        if not name:
            return
        if name == "自动选择":
            # URLTest 组内部会自己换节点，外部只记账，不冷却（P2 的稳定出口）
            if ok:
                self.fails[name] = 0
            return
        if ok:
            self.score[name] = min(100, self.score.get(name, 100) + 5)
            self.fails[name] = 0
        else:
            self.fails[name] = self.fails.get(name, 0) + 1
            self.score[name] = max(0, self.score.get(name, 100) - 30)
            if self.score[name] <= 0 or self.fails[name] >= 2:
                self.cooldown_until[name] = time.time() + self.cooldown
                self.fails[name] = 0

    # ---------- 【v3】异步探测 / 粘滞 / 证据化 ----------
    async def probe_async(self, timeout=None):
        """异步探活：走商品页（而不是 robots.txt），能识别验证页。"""
        import asyncio as _asyncio
        from curl_cffi.requests import AsyncSession
        url = self.probe_url
        t0 = time.time()
        try:
            async with AsyncSession() as s:
                r = await s.get(url, proxy=self.proxy_url,
                                timeout=timeout or self.timeout,
                                impersonate="chrome120", allow_redirects=True)
            ms = int((time.time() - t0) * 1000)
            text = (r.text or "")[:20000]
            robot = any(m in text for m in (
                "Enter the characters you see below", "validateCaptcha"))
            return (200 <= r.status_code < 400 and not robot), ms
        except _asyncio.CancelledError:
            raise
        except Exception:
            return False, int((time.time() - t0) * 1000)

    async def ensure_sticky_node(self, max_tries=3):
        """串行化选点：并发 worker 同时探测会互相覆盖分组，导致冷启动回落到 URLTest。"""
        if self._switch_lock is None:
            self._switch_lock = asyncio.Lock()
        async with self._switch_lock:
            return await self._ensure_sticky_node(max_tries)

    async def _ensure_sticky_node(self, max_tries=3):
        """粘滞：当前节点健康就继续用（不换 = P2 的经验），不健康才择优切换。"""
        now = time.time()
        cur = self.current
        if not cur and self.prefer:
            # 冷启动优先绑定"实测最稳"的节点（美国aw2 / 法国4 等）
            for name in self.prefer:
                if self.cooldown_until.get(name, 0) > now:
                    continue
                self.switch(name)
                ok, ms = await self.probe_async()
                if ok:
                    self.current = name
                    self.probe_ok_at[name] = time.time()
                    self.latency[name] = ms
                    self.score[name] = min(100, self.score.get(name, 100) + 5)
                    self.fails[name] = 0
                    return name
                self.report(name, False)
        if not cur:
            # 冷启动优先用 URLTest 组（P2 实测：自动选择的验证页率最低）
            self.switch("自动选择")
            ok, ms = await self.probe_async()
            if ok:
                self.current = "自动选择"
                self.probe_ok_at["自动选择"] = time.time()
                self.latency["自动选择"] = ms
                return "自动选择"
        if cur and self.cooldown_until.get(cur, 0) <= now:
            ok_at = self.probe_ok_at.get(cur, 0)
            if now - ok_at <= self.probe_ttl:
                return cur
            ok, ms = await self.probe_async()
            if ok:
                self.probe_ok_at[cur] = time.time()
                self.latency[cur] = ms
                return cur
            self.report(cur, False)
        return await self.rotate_on_failure(reason="unhealthy", max_tries=max_tries)

    async def rotate_on_failure(self, reason="", max_tries=3):
        """按证据（成功率后验 + 延迟）挑下一个节点，探活通过才返回；兜底 URLTest 组。"""
        now = time.time()
        cands = [n for n in (self.pool_nodes or self.nodes())
                 if self.cooldown_until.get(n, 0) <= now]
        if not cands:
            cands = list(self.pool_nodes)
        def rate(n):
            t = self.try_count.get(n, 0)
            return (self.ok_count.get(n, 0) + 1.0) / (t + 2.0)  # Beta(1,1) 平滑
        prefer_rank = {n: i for i, n in enumerate(self.prefer)}
        cands.sort(key=lambda n: (prefer_rank.get(n, 999), -rate(n), self.latency.get(n, 9999)))
        for name in cands[:max_tries]:
            self.switch(name)
            ok, ms = await self.probe_async()
            if ok:
                self.current = name
                self.probe_ok_at[name] = time.time()
                self.latency[name] = ms
                self.score[name] = min(100, self.score.get(name, 100) + 5)
                self.fails[name] = 0
                return name
            self.report(name, False)
        self.switch("自动选择")
        ok, ms = await self.probe_async()
        if ok:
            self.current = "自动选择"
            self.probe_ok_at["自动选择"] = time.time()
            self.latency["自动选择"] = ms
            return "自动选择"
        return self.current or "自动选择"

    def record(self, name, ok):
        """记录商品页级结果（证据化选点的数据源）。"""
        if not name:
            return
        self.try_count[name] = self.try_count.get(name, 0) + 1
        if ok:
            self.ok_count[name] = self.ok_count.get(name, 0) + 1
        self.report(name, ok)

    def stats(self):
        now = time.time()
        known = set(self.pool_nodes) | set(self.score) | ({self.current} if self.current else set())
        healthy = [n for n in known if self.cooldown_until.get(n, 0) <= now]
        return {
            "group": self.group,
            "current": self.current,
            "nodes_total": len(known),
            "healthy": len(healthy),
            "cooling": len(known) - len(healthy),
            "latency_ms": self.latency.get(self.current) if self.current else None,
            "per_node": {n: {"ok": self.ok_count.get(n, 0), "try": self.try_count.get(n, 0)}
                         for n in sorted(self.try_count, key=lambda x: -self.try_count[x])[:10]},
        }
