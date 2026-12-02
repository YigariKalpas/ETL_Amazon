# -*- coding: utf-8 -*-
"""对比 v1（urllib）与 v2（requests + 并发）的效率。

A. 本地受控实验：1s 延迟的本地 HTTP 服务，8 个请求，workers=1 vs 4 —— 隔离站点限流，纯看传输层与并发。
B. 真实站点小样本：同一批 4 个 ASIN，14s 节奏，v1 vs v2(workers=1) —— 看实际墙钟与 CPU。

输出：data/staging/bench_mw_v2.json
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import crawl_middleware as v1
import crawl_middleware_v2 as v2

ROOT = r"E:\ETL_Amazon"
OUT = os.path.join(ROOT, "data", "staging", "bench_mw_v2.json")


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Handler(BaseHTTPRequestHandler):
    delay = 1.0

    def do_GET(self):
        time.sleep(self.delay)
        asin = self.path.split("/dp/")[-1][:10]
        body = ("<html><head><title>t</title></head><body>ASIN %s</body></html>" % asin).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def local_test(n=8, workers=(1, 4)):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    asins = ["B%09d" % i for i in range(1, n + 1)]
    tmp = os.path.join(ROOT, ".tmp", "bench_local")
    os.makedirs(tmp, exist_ok=True)
    lst = os.path.join(tmp, "list.csv")
    with io.open(lst, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["asin", "source_url", "first_line"])
        for i, a in enumerate(asins, 1):
            w.writerow([a, base + "/dp/" + a, i])
    out = []
    for wkr in workers:
        db = os.path.join(tmp, "local_w%d.sqlite" % wkr)
        pages = os.path.join(tmp, "pages_w%d" % wkr)
        for p in (db,):
            if os.path.isfile(p):
                os.remove(p)
        t0, c0 = time.time(), time.process_time()
        st = v2.run(lst, pages_dir=pages, db_path=db, limit=n, delay=0.0, jitter=0.0,
                    timeout=10, max_attempts=1, workers=wkr, base_url=base, skip_robots=True)
        out.append({"workers": wkr, "elapsed_s": round(time.time() - t0, 2),
                    "cpu_s": round(time.process_time() - c0, 2),
                    "success": st["success"], "bytes": st["bytes"]})
    srv.shutdown()
    return out


def live_test(n=4, delay=14.0):
    asins = []
    with io.open(os.path.join(ROOT, "data", "crawler", "product_list.csv"),
                 encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("asin"):
                asins.append(row["asin"].strip())
            if len(asins) >= n:
                break
    tmp = os.path.join(ROOT, ".tmp", "bench_live_v2")
    os.makedirs(tmp, exist_ok=True)
    lst = os.path.join(tmp, "list.csv")
    with io.open(lst, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["asin", "source_url", "first_line"])
        for i, a in enumerate(asins, 1):
            w.writerow([a, "https://www.amazon.com/dp/" + a, i])

    res = {}
    for name, mod, kw in (("v1", v1, {}), ("v2", v2, {"workers": 1})):
        db = os.path.join(tmp, name + ".sqlite")
        pages = os.path.join(tmp, "pages_" + name)
        if os.path.isfile(db):
            os.remove(db)
        t0, c0 = time.time(), time.process_time()
        st = mod.run(lst, pages_dir=pages, db_path=db, limit=n, delay=delay,
                     jitter=0.8, timeout=30, max_attempts=2, **kw)
        res[name] = {"elapsed_s": round(time.time() - t0, 1),
                     "cpu_s": round(time.process_time() - c0, 2),
                     "success": st["success"], "failed": st["failed"], "bytes": st["bytes"]}
    res["asins"] = asins
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--delay", type=float, default=14.0)
    ap.add_argument("--skip-live", action="store_true")
    args = ap.parse_args(argv)
    result = {"generated_at": utcnow(), "local": local_test(), "live": None}
    if not args.skip_live:
        result["live"] = live_test(args.n, args.delay)
    with io.open(OUT, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    print("\n== 本地受控（1s 延迟, 8 请求） ==")
    print("%-8s %8s %8s %8s %8s" % ("workers", "elapsed", "cpu", "success", "bytes"))
    for r in result["local"]:
        print("%-8s %8s %8s %8s %8s" % (r["workers"], r["elapsed_s"], r["cpu_s"],
                                        r["success"], r["bytes"]))
    if result["local"]:
        base = result["local"][0]["elapsed_s"]
        for r in result["local"][1:]:
            print("workers=%d 相对 1 线程加速比: %.1fx" % (r["workers"], base / r["elapsed_s"]))
    if result["live"]:
        print("\n== 真实站点（%d ASIN, %.0fs 节奏） ==" % (args.n, args.delay))
        print("%-6s %10s %8s %8s %8s" % ("engine", "elapsed", "cpu", "success", "bytes"))
        for k in ("v1", "v2"):
            r = result["live"][k]
            print("%-6s %10s %8s %8s %8s" % (k, r["elapsed_s"], r["cpu_s"],
                                             r["success"], r["bytes"]))
    print("\njson -> %s" % OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
