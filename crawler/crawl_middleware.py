# -*- coding: utf-8 -*-
"""【KEY-130】爬虫中间件：ASIN/URL 清单 -> 拼接目标网址 -> 抓取 -> gzip 快照 + 状态库 UPSERT。

设计取舍（对应 Prompt 第五节）：
  1) 请求节奏：全局最小间隔 14s + 0-0.8s 抖动，单线程（站点按请求预算限流，并发无益）；
  2) 超时/重试：timeout=30s，最多 2 次；仅对 timeout/5xx 退避重试，验证页不原地重试；
  3) robots：启动时抓一次 robots.txt，失败即 fail-closed（不做绕过）；
  4) 页面判定：验证页标记、soft-404 标记、正文必须包含目标 ASIN；
  5) 失败分类：success / not_found / validation_page / restricted / timeout / http_error / parse_failed / invalid_asin；
  6) 断点续跑：按 asin 主键 UPSERT，重复运行不新增行；--limit 控制批量；
  7) 磁盘水位：低于 --min-free-gb 停止。

仅标准库。用法见 docs/crawl_middleware_使用说明.md。
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import random
import re
import socket
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone

ROOT = r"E:\ETL_Amazon"
DEFAULT_SOURCE = os.path.join(ROOT, "data", "crawler", "product_list.csv")
DEFAULT_PAGES = os.path.join(ROOT, "data", "raw", "pages")
DEFAULT_DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
LOG = os.path.join(ROOT, "logs", "crawl_middleware.log")
UA = "ETL-AmazonCoursework/1.0 (academic use; contact: student)"
ROBOTS_URL = "https://www.amazon.com/robots.txt"
ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
ROBOT_MARKERS = ("Enter the characters you see below", "validateCaptcha", "api-services-support@amazon.com")
SOFT404 = ("Page Not Found", "dogs of Amazon")

ST_SUCCESS = "success"
ST_NOT_FOUND = "not_found"
ST_VALIDATION = "validation_page"
ST_RESTRICTED = "restricted"
ST_TIMEOUT = "timeout"
ST_HTTP = "http_error"
ST_PARSE = "parse_failed"
ST_INVALID = "invalid_asin"
ST_TRUNCATED = "truncated"   # 约 299KB 的断流短页：换节点立即重试通常能拿到完整页


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_url(asin):
    return "https://www.amazon.com/dp/" + asin


def page_bucket(asin):
    return hashlib.sha1(asin.encode("utf-8")).hexdigest()[:2]


def snapshot_path_for(pages_dir, asin):
    return os.path.join(pages_dir, page_bucket(asin), asin + ".html.gz")


def load_source(path):
    """CSV 取 asin 列；TXT 按行取 /dp/ 后 10 位。返回去重后的 ASIN 列表（保序）。"""
    out, seen = [], set()
    if path.lower().endswith(".csv"):
        import csv
        with io.open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                a = (row.get("asin") or "").strip().upper()
                if a and a not in seen:
                    seen.add(a); out.append(a)
    else:
        with io.open(path, encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                a = line.split("/dp/")[-1].split("/gp/product/")[-1][:10].upper()
                if a and a not in seen:
                    seen.add(a); out.append(a)
    return out


def ensure_db(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    # 4 出口并行写同一张表：WAL + 60s busy_timeout，避免 "database is locked" 被记成失败
    conn = sqlite3.connect(path, timeout=60)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=60000")
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.Error:
        pass
    conn.execute("""CREATE TABLE IF NOT EXISTS product_page (
        asin TEXT PRIMARY KEY, source_url TEXT NOT NULL, final_url TEXT,
        status TEXT NOT NULL, http_status INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
        fetched_at TEXT, snapshot_path TEXT, content_sha256 TEXT, content_length INTEGER,
        note TEXT, updated_at TEXT, try_count INTEGER NOT NULL DEFAULT 0)""")
    # 老库迁移：累计尝试次数（用于"重试上限"管理）
    cols = {r[1] for r in conn.execute("PRAGMA table_info(product_page)")}
    if "try_count" not in cols:
        try:
            conn.execute("ALTER TABLE product_page ADD COLUMN try_count INTEGER NOT NULL DEFAULT 0")
        except sqlite3.Error:
            pass
    conn.commit()
    return conn


def upsert(conn, row):
    conn.execute("""INSERT INTO product_page
        (asin,source_url,final_url,status,http_status,attempts,fetched_at,snapshot_path,
         content_sha256,content_length,note,updated_at)
        VALUES (:asin,:source_url,:final_url,:status,:http_status,:attempts,:fetched_at,
                :snapshot_path,:content_sha256,:content_length,:note,:updated_at)
        ON CONFLICT(asin) DO UPDATE SET
         source_url=excluded.source_url, final_url=excluded.final_url, status=excluded.status,
         http_status=excluded.http_status, attempts=excluded.attempts, fetched_at=excluded.fetched_at,
         snapshot_path=COALESCE(excluded.snapshot_path, product_page.snapshot_path),
         content_sha256=COALESCE(excluded.content_sha256, product_page.content_sha256),
         content_length=COALESCE(excluded.content_length, product_page.content_length),
         note=excluded.note, updated_at=excluded.updated_at""", row)
    conn.commit()


def save_snapshot(pages_dir, asin, body):
    path = snapshot_path_for(pages_dir, asin)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wb", compresslevel=6) as fh:
        fh.write(body)
    return os.path.abspath(path), hashlib.sha256(body).hexdigest(), len(body)


def classify(code, text, asin):
    if code in (404, 410):
        return ST_NOT_FOUND, "http_%d" % code
    if code in (403, 429, 503):
        return ST_RESTRICTED, "http_%d" % code
    if code != 200:
        return ST_HTTP, "http_%d" % code
    for m in ROBOT_MARKERS:
        if m in text:
            return ST_VALIDATION, "robot_marker"
    if any(m in text for m in SOFT404):
        return ST_NOT_FOUND, "soft_404"
    low = text.lower()
    # 商品页必有的内容标记；截断页（实测约 299KB 断流）ASIN 在、但没有 productTitle，
    # 拿来当成功页会污染台账并覆盖旧好页，所以必须要求内容标记。
    has_product = ("producttitle" in low) or ('id="title"' in low) or ("aiv-content-title" in low)
    if asin not in text:
        # 反爬"壳页"：HTTP 200、约 245~300KB、无 <title>、无 productTitle。
        # 不是 404 也不是正常商品页，按验证页处理（触发全局冷却而不是继续空转）。
        head = text[:5000].lower()
        if len(text) < 320000 and "<title" not in head and not has_product:
            return ST_VALIDATION, "soft_block"
        return ST_PARSE, "asin_not_in_page"
    if not has_product:
        # 断流短页按"可重试"处理：换一个出口 IP 立刻重试，比留到下一轮更省预算
        return ST_TRUNCATED, "truncated_no_title"
    return ST_SUCCESS, ""


def fetch(url, asin, timeout):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9", "Connection": "close"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            code, final_url = resp.status, resp.geturl()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        st, note = classify(e.code, body.decode("utf-8", "replace"), asin)
        ra = ""
        try:
            ra = e.headers.get("Retry-After") or ""
        except Exception:
            pass
        return st, e.code, (e.geturl() if hasattr(e, "geturl") else url), body, (note + (";retry_after=" + str(ra)[:20] if ra else ""))
    except (socket.timeout, TimeoutError):
        return ST_TIMEOUT, None, url, b"", "socket_timeout"
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            return ST_TIMEOUT, None, url, b"", "url_timeout"
        return ST_PARSE, None, url, b"", "url_error:" + str(reason)[:100]
    except Exception as e:  # noqa: BLE001
        return ST_PARSE, None, url, b"", "exception:" + type(e).__name__
    st, note = classify(code, body.decode("utf-8", "replace"), asin)
    if final_url and ("/dp/" in final_url or "/gp/product/" in final_url):
        tail = final_url.split("/dp/")[-1].split("/gp/product/")[-1][:10]
        if tail and tail.upper() != asin:
            note = (note + ";" if note else "") + "redirect_asin:" + tail.upper()
    return st, code, final_url, body, note


_ROBOTS = {"parser": None, "fetched": False}


def robots_allowed(url):
    """启动时抓一次 robots.txt；抓取失败按 fail-closed 处理。"""
    if not _ROBOTS["fetched"]:
        _ROBOTS["fetched"] = True
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(ROBOTS_URL, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as resp:
                rp.parse(resp.read().decode("utf-8", "replace").splitlines())
            _ROBOTS["parser"] = rp
        except Exception:
            _ROBOTS["parser"] = None
    rp = _ROBOTS["parser"]
    if rp is None:
        # 【KEY-131】抓不到 robots.txt ≠ 全部禁止：返回 None，调用方必须中止整轮，
        # 否则会把整个清单批量标成 restricted（2026-11-18 就因此误伤 5 万行）。
        return None
    try:
        return rp.can_fetch(UA, url)
    except Exception:
        return None


class Limiter:
    def __init__(self, delay, jitter):
        self.delay, self.jitter, self.last = delay, jitter, 0.0

    def wait(self):
        gap = self.delay + random.uniform(0, self.jitter)
        sleep = self.last + gap - time.monotonic()
        if sleep > 0:
            time.sleep(sleep)
        self.last = time.monotonic()


def log(line):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with io.open(LOG, "a", encoding="utf-8") as fh:
        fh.write("[%s] %s\n" % (utcnow(), line))


def fetch_one(asin, *, pages_dir, db_path, limiter=None, timeout=30, max_attempts=2,
              stop_file=None, min_free_gb=5.0):
    asin = (asin or "").strip().upper()
    url = build_url(asin)
    row = {"asin": asin, "source_url": url, "final_url": url, "status": ST_INVALID,
           "http_status": None, "attempts": 0, "fetched_at": utcnow(),
           "snapshot_path": None, "content_sha256": None, "content_length": None,
           "note": "invalid_asin", "updated_at": utcnow()}
    if not ASIN_RE.match(asin):
        return row
    if stop_file and os.path.isfile(stop_file):
        row["status"] = "stopped"
        row["note"] = "stop_file"
        return row
    allowed = robots_allowed(url)
    if allowed is None:
        row.update(status="robots_unavailable", note="robots_fetch_failed")
        return row
    if not allowed:
        row.update(status=ST_RESTRICTED, note="robots_disallow")
        return row

    limiter = limiter or Limiter(14.0, 0.8)
    status, code, final_url, body, note = ST_TIMEOUT, None, url, b"", ""
    attempts = 0
    while attempts < max_attempts:
        attempts += 1
        limiter.wait()
        status, code, final_url, body, note = fetch(url, asin, timeout)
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


def load_status(db_path):
    """【KEY-131】读取已有终态，用于增量跳过（避免每次全量重抓/重标）。"""
    try:
        c = sqlite3.connect("file:%s?mode=ro" % db_path.replace(os.sep, "/"), uri=True, timeout=30)
        try:
            return dict(c.execute("SELECT asin, status FROM product_page"))
        finally:
            c.close()
    except sqlite3.Error:
        return {}


def run(source, *, pages_dir, db_path, limit=None, delay=14.0, jitter=0.8, timeout=30,
        max_attempts=2, stop_file=None, min_free_gb=5.0):
    asins = load_source(source)
    if limit:
        asins = asins[:limit]
    conn = ensure_db(db_path)
    existing = load_status(db_path)
    terminal = (ST_SUCCESS, ST_NOT_FOUND)
    limiter = Limiter(delay, jitter)
    stats = {"total": len(asins), "success": 0, "failed": 0, "bytes": 0,
             "started_at": utcnow(), "finished_at": None}
    skipped = 0
    for i, asin in enumerate(asins, 1):
        if stop_file and os.path.isfile(stop_file):
            stats["stopped"] = True
            break
        if existing.get(asin) in terminal:
            skipped += 1
            continue
        free_gb = 0
        try:
            import shutil as _sh
            free_gb = _sh.disk_usage(pages_dir if os.path.isdir(pages_dir) else os.path.dirname(pages_dir)).free / (1 << 30)
        except Exception:
            free_gb = 999
        if free_gb < min_free_gb:
            stats["stopped"] = "low_disk"
            break
        row = fetch_one(asin, pages_dir=pages_dir, db_path=db_path, limiter=limiter,
                        timeout=timeout, max_attempts=max_attempts, stop_file=stop_file)
        if row.get("note") == "robots_fetch_failed":
            # 【KEY-131】robots 抓取失败：整轮中止，绝不批量改写状态
            stats["stopped"] = "robots_fetch_failed"
            log("ABORT: robots.txt unavailable, 未写入任何状态")
            break
        upsert(conn, row)
        if row["status"] == ST_SUCCESS:
            stats["success"] += 1
            stats["bytes"] += row["content_length"] or 0
        else:
            stats["failed"] += 1
        log("%s %s http=%s attempts=%s %s" % (asin, row["status"], row["http_status"],
                                              row["attempts"], row["note"]))
        print("  %-11s -> %-15s http=%-4s attempts=%d %s" % (
            asin, row["status"], row["http_status"], row["attempts"], row["note"]))
    stats["skipped_terminal"] = skipped
    stats["finished_at"] = utcnow()
    conn.close()
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="爬虫中间件（ASIN/URL -> 快照 + 状态库）")
    ap.add_argument("--source", "--list", dest="source", default=DEFAULT_SOURCE)
    ap.add_argument("--pages-dir", default=DEFAULT_PAGES)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--delay", type=float, default=14.0)
    ap.add_argument("--jitter", type=float, default=0.8)
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--max-attempts", type=int, default=2)
    ap.add_argument("--stop-file", default="")
    ap.add_argument("--min-free-gb", type=float, default=5.0)
    args = ap.parse_args(argv)
    t0 = time.time()
    stats = run(args.source, pages_dir=args.pages_dir, db_path=args.db,
                limit=args.limit or None, delay=args.delay, jitter=args.jitter,
                timeout=args.timeout, max_attempts=args.max_attempts,
                stop_file=args.stop_file or None, min_free_gb=args.min_free_gb)
    stats["elapsed_s"] = round(time.time() - t0, 1)
    print("SUMMARY " + str(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
