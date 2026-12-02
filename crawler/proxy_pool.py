# -*- coding: utf-8 -*-
"""代理池：加载、轮换、健康度打分与熔断。

支持的来源：
  1) 文件（每行一个，支持 http/https/socks5、账密、# 注释）
  2) 代理 API（返回 JSON：列表、或 {"data":[...]}、或 [{"ip":..,"port":..}]）

打分模型：
  初始 100；成功 +5（封顶 100）；普通失败 -25；验证码 -40；
  分数 <=0 或连续失败达到阈值 → 冷却（默认 10 分钟）；冷却结束自动恢复。
"""
from __future__ import annotations

import io
import json
import os
import random
import threading
import time
import urllib.request


def _norm(p: str) -> str:
    p = (p or "").strip()
    if not p or p.startswith("#"):
        return ""
    if "://" not in p:
        p = "http://" + p
    return p


def _parse_api_payload(obj):
    items = []
    if isinstance(obj, list):
        items = obj
    elif isinstance(obj, dict):
        for k in ("data", "proxies", "list", "result"):
            if isinstance(obj.get(k), list):
                items = obj[k]
                break
    out = []
    for it in items:
        if isinstance(it, str):
            v = _norm(it)
            if v:
                out.append(v)
        elif isinstance(it, dict):
            ip = it.get("ip") or it.get("host")
            port = it.get("port")
            if ip and port:
                out.append(_norm("%s:%s" % (ip, port)))
    return out


class NoProxyAvailable(RuntimeError):
    """所有代理都在冷却，且禁止直连兜底时抛出。"""


class ProxyPool:
    def __init__(self, proxies=None, *, cooldown_base=600, max_fails=3, seed=None,
                 allow_direct=True):
        self.proxies = list(dict.fromkeys([_norm(p) for p in (proxies or []) if _norm(p)]))
        self.score = {p: 100 for p in self.proxies}
        self.fails = {p: 0 for p in self.proxies}
        self.cooldown_until = {p: 0.0 for p in self.proxies}
        self.cooldown_base = cooldown_base
        # 【v3】cooldown_base=0 表示"只记账不熔断"：本地 mihomo 端口不是真实出口 IP，
        # 它的健康由 ClashPool（节点层）负责，这里熔断只会把整条链路打死。
        self.cooldown_enabled = cooldown_base > 0
        self.max_fails = max_fails
        self.idx = 0
        self.lock = threading.Lock()
        self.rnd = random.Random(seed)
        self._used = 0
        self._ok = 0
        self._fail = 0
        # 【v3】禁止"全部冷却后直连本机 IP"：合规红线，宁可暂停也不要裸奔
        self.allow_direct = allow_direct

    @classmethod
    def from_file(cls, path, **kw):
        if not path or not os.path.isfile(path):
            return cls([], **kw)
        with io.open(path, encoding="utf-8") as fh:
            lines = [ln for ln in fh]
        return cls(lines, **kw)

    @classmethod
    def from_api(cls, url, timeout=10, **kw):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "proxy-pool-loader/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                obj = json.loads(resp.read().decode("utf-8", "replace"))
            return cls(_parse_api_payload(obj), **kw)
        except Exception:
            return cls([], **kw)

    def __len__(self):
        return len(self.proxies)

    def healthy(self):
        now = time.time()
        return [p for p in self.proxies if self.cooldown_until[p] <= now]

    def pick(self):
        """返回一个可用代理；若全部冷却则返回 None（调用方可回退直连）。"""
        if not self.proxies:
            return None
        now = time.time()
        with self.lock:
            healthy = [p for p in self.proxies if self.cooldown_until[p] <= now]
            if not healthy:
                if not self.allow_direct:
                    raise NoProxyAvailable("all proxies cooling down; refusing direct connection")
                return None
            self._used += 1
            # 轮询 + 轻微随机，避免所有 worker 同时压同一个 IP
            p = healthy[self.idx % len(healthy)]
            self.idx += 1
            return p

    def report(self, proxy, ok, captcha=False):
        if not proxy or proxy not in self.score:
            return
        with self.lock:
            if ok:
                self._ok += 1
                self.score[proxy] = min(100, self.score[proxy] + 5)
                self.fails[proxy] = 0
                return
            self._fail += 1
            self.fails[proxy] += 1
            self.score[proxy] = max(0, self.score[proxy] - (40 if captcha else 25))
            if self.cooldown_enabled and (self.score[proxy] <= 0
                                          or self.fails[proxy] >= self.max_fails):
                # 冷却时间随失败次数增长，封顶 4 倍 base
                mult = min(4, self.fails[proxy] + 1)
                self.cooldown_until[proxy] = time.time() + self.cooldown_base * mult
                self.score[proxy] = 0
                self.fails[proxy] = 0

    def stats(self):
        return {
            "total": len(self.proxies),
            "healthy": len(self.healthy()),
            "used": self._used,
            "ok": self._ok,
            "fail": self._fail,
            "avg_score": round(sum(self.score.values()) / len(self.score), 1) if self.score else None,
        }
