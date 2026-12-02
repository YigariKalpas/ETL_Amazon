# -*- coding: utf-8 -*-
"""【v2】爬虫中间件：requests 会话复用 + 可选并发（复用 v1 的产物契约）。

与 v1 的差异只在"传输层"：
  1) requests.Session 复用 TCP/TLS 连接（v1 每次新建连接，且 Connection: close）；
  2) --workers N 用线程池重叠网络等待（全局节流仍保证请求间隔）；
  3) 其余（URL、快照、状态库、robots、判定）复用 v1，保证产物完全一致。

仅用于本机实验；默认 workers=1 时行为与 v1 等价。
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from crawl_middleware import (  # noqa: E402
    DEFAULT_DB, DEFAULT_PAGES, DEFAULT_SOURCE, LOG, ROBOT_MARKERS, SOFT404, ST_HTTP,
    ST_INVALID, ST_NOT_FOUND, ST_PARSE, ST_RESTRICTED, ST_SUCCESS, ST_TIMEOUT,
    ST_VALIDATION, UA, build_url as _build_url, classify, ensure_db, load_source,
    log, robots_allowed, save_snapshot, upsert, utcnow,
)

ASIN_RE = __import__("re").compile(r"^[A-Z0-9]{10}$")


def make_session(pool=16):
    s = requests.Session()
    ad = requests.adapters.HTTPAdapter(pool_connections=pool, pool_maxsize=pool, max_retries=0)
    s.mount("https://", ad)
    s.mount("http://", ad)
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
        # 关键：要求明文，保证快照是"原始 HTML 字节"而不是压缩流
        "Accept-Encoding": "identity",
    })
    return s


def fetch_requests(session, url, asin, timeout, base_url=""):
    try:
        r = session.get(url, timeout=(10, timeout), allow_redirects=True, stream=False)
        body = r.content
        code, final_url = r.status_code, r.url
    except requests.exceptions.Timeout:
        return ST_TIMEOUT, None, url, b"", "requests_timeout"
    except requests.exceptions.RequestException as e:
        return ST_PARSE, None, url, b"", "requests_error:" + type(e).__name__
    st, note = classify(code, body.decode("utf-8", "replace"), asin)
    if final_url and ("/dp/" in final_url or "/gp/product/" in final_url):
        tail = final_url.split("/dp/")[-1].split("/gp/product/")[-1][:10]
        if tail and tail.upper() != asin:
            note = (note + ";" if note else "") + "redirect_asin:" + tail.upper()
    return st, code, final_url, body, note


class Limiter:
    def __init__(self, delay, jitter):
        self.delay = delay
        self.jitter = __import__("random").uniform
        self.jitter_hi = jitter
        self.last = 0.0
        self.lock = threading.Lock()

    def wait(self):
        with self.lock:
            sleep = self.last + self.delay + self.jitter(0, self.jitter_hi) - time.monotonic()
            if sleep > 0:
                time.sleep(sleep)
            self.last = time.monotonic()


def one(session, asin, pages_dir, base_url, timeout, max_attempts, limiter, skip_robots):
    asin = (asin or "").strip().upper()
    url = (base_url.rstrip("/") if base_url else "https://www.amazon.com") + "/dp/" + asin
    row = {"asin": asin, "source_url": url, "final_url": url, "status": ST_INVALID,
           "http_status": None, "attempts": 0, "fetched_at": utcnow(),
           "snapshot_path": None, "content_sha256": None, "content_length": None,
           "note": "invalid_asin", "updated_at": utcnow()}
    if not ASIN_RE.match(asin):
        return row
    if not skip_robots and not robots_allowed(url):
        row.update(status=ST_RESTRICTED, note="robots_disallow")
        return row
    status, code, final_url, body, note = ST_TIMEOUT, None, url, b"", ""
    attempts = 0
    while attempts < max_attempts:
        attempts += 1
        limiter.wait()
        status, code, final_url, body, note = fetch_requests(session, url, asin, timeout, base_url)
        if status in (ST_SUCCESS, ST_NOT_FOUND, ST_VALIDATION, ST_INVALID):
            break
        if attempts < max_attempts and status in (ST_RESTRICTED, ST_TIMEOUT, ST_HTTP):
            time.sleep(min(30.0, 10.0 * attempts))
    snap = digest = length = None
    if body:
        snap, digest, length = save_snapshot(pages_dir, asin, body)
    row.update(status=status, http_status=code, final_url=final_url, attempts=attempts,
               snapshot_path=snap, content_sha256=digest, content_length=length,
               note=note, fetched_at=utcnow(), updated_at=utcnow())
    return row


def run(source, *, pages_dir, db_path, limit=None, delay=14.0, jitter=0.8, timeout=30,
        max_attempts=2, workers=1, base_url="", skip_robots=False):
    asins = load_source(source)
    if limit:
        asins = asins[:limit]
    # 先确保表存在，再以 check_same_thread=False 建立跨线程连接（并发写由锁保护）
    ensure_db(db_path).close()
    import sqlite3
    conn = sqlite3.connect(db_path, timeout=15, check_same_thread=False)
    limiter = Limiter(delay, jitter)
    session = make_session(max(8, workers * 2))
    stats = {"total": len(asins), "success": 0, "failed": 0, "bytes": 0, "workers": workers}
    lock = threading.Lock()

    def work(a):
        row = one(session, a, pages_dir, base_url, timeout, max_attempts, limiter, skip_robots)
        with lock:
            upsert(conn, row)
            if row["status"] == ST_SUCCESS:
                stats["success"] += 1
                stats["bytes"] += row["content_length"] or 0
            else:
                stats["failed"] += 1
            log("%s %s http=%s attempts=%s %s" % (a, row["status"], row["http_status"],
                                                  row["attempts"], row["note"]))
            print("  %-11s -> %-15s http=%-4s attempts=%d %s" % (
                a, row["status"], row["http_status"], row["attempts"], row["note"]))
        return row

    if workers <= 1:
        for a in asins:
            work(a)
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(work, a) for a in asins]
            for f in as_completed(futs):
                f.result()
    conn.close()
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="爬虫中间件 v2（requests + 可选并发）")
    ap.add_argument("--source", "--list", dest="source", default=DEFAULT_SOURCE)
    ap.add_argument("--pages-dir", default=DEFAULT_PAGES)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--delay", type=float, default=14.0)
    ap.add_argument("--jitter", type=float, default=0.8)
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--max-attempts", type=int, default=2)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--base-url", default="", help="覆盖域名（本机测试用）")
    ap.add_argument("--skip-robots", action="store_true")
    args = ap.parse_args(argv)
    t0 = time.time()
    st = run(args.source, pages_dir=args.pages_dir, db_path=args.db, limit=args.limit or None,
             delay=args.delay, jitter=args.jitter, timeout=args.timeout,
             max_attempts=args.max_attempts, workers=args.workers,
             base_url=args.base_url, skip_robots=args.skip_robots)
    st["elapsed_s"] = round(time.time() - t0, 1)
    print("SUMMARY " + str(st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
