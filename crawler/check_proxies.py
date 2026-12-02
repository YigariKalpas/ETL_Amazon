# -*- coding: utf-8 -*-
"""代理连通性自检：逐个测试是否可用、时延多少。

用法：
  python crawler/check_proxies.py --proxy-file data/crawler/proxies.txt
  python crawler/check_proxies.py --proxy-api http://your-api/list
  python crawler/check_proxies.py --proxy-file ... --test-url https://httpbin.org/ip
"""
from __future__ import annotations

import argparse
import asyncio
import os
import time

from curl_cffi.requests import AsyncSession

from proxy_pool import ProxyPool


async def check_one(session, proxy, url, timeout):
    t0 = time.time()
    try:
        r = await session.get(url, proxy=proxy, timeout=timeout, impersonate="chrome120")
        ms = int((time.time() - t0) * 1000)
        ok = 200 <= r.status_code < 400
        body = r.text[:80].replace("\n", " ")
        return ok, r.status_code, ms, body
    except Exception as e:  # noqa: BLE001
        ms = int((time.time() - t0) * 1000)
        return False, None, ms, type(e).__name__


async def main_async(args):
    pool = ProxyPool.from_file(args.proxy_file) if args.proxy_file else ProxyPool([])
    if args.proxy_api:
        extra = ProxyPool.from_api(args.proxy_api)
        pool = ProxyPool(list(pool.proxies) + list(extra.proxies))
    if not len(pool):
        print("未加载到任何代理。请用 --proxy-file 或 --proxy-api 指定来源。")
        return 2
    print("共 %d 个代理，测试地址 %s" % (len(pool), args.test_url))
    print("%-42s %-6s %-6s %-7s %s" % ("proxy", "ok", "http", "ms", "note"))
    ok_n = 0
    async with AsyncSession() as session:
        for p in pool.proxies:
            ok, code, ms, note = await check_one(session, p, args.test_url, args.timeout)
            ok_n += 1 if ok else 0
            print("%-42s %-6s %-6s %-7s %s" % (p[:42], "YES" if ok else "no", code or "-", ms, note))
    print("\n可用 %d / %d" % (ok_n, len(pool)))
    return 0 if ok_n else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy-file", default="")
    ap.add_argument("--proxy-api", default="")
    ap.add_argument("--test-url", default="https://httpbin.org/ip")
    ap.add_argument("--timeout", type=int, default=15)
    args = ap.parse_args(argv)
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
