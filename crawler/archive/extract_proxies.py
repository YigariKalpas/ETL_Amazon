# -*- coding: utf-8 -*-
r"""从给定文件/目录中提取代理，输出到 data/crawler/proxies.txt。

用法：
  python crawler/extract_proxies.py --paths docs data\crawler --out data\crawler\proxies.txt
"""
from __future__ import annotations

import argparse
import io
import ipaddress
import os
import re

PAT = re.compile(r"(?:(?:https?|socks5h?)://)?(?:\S+@)?(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})")
SCHEME = re.compile(r"((?:https?|socks5h?)://)(?:\S+@)?\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}")
TEXT_EXT = (".txt", ".md", ".csv", ".json", ".py", ".ini", ".conf", ".example", "")


def is_private(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or str(a) == "0.0.0.0"


def iter_files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
        elif os.path.isdir(p):
            for dp, _, fns in os.walk(p):
                for f in fns:
                    fp = os.path.join(dp, f)
                    if f.lower().endswith(TEXT_EXT) and os.path.getsize(fp) < 2 * 1024 * 1024:
                        yield fp


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", nargs="+", default=["docs"])
    ap.add_argument("--out", default=r"E:\ETL_Amazon\data\crawler\proxies.txt")
    args = ap.parse_args(argv)
    found, private, usable, seen = [], [], [], set()
    for fp in iter_files(args.paths):
        try:
            with io.open(fp, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except OSError:
            continue
        for m in PAT.finditer(text):
            ip, port = m.group(1), m.group(2)
            key = "%s:%s" % (ip, port)
            if key in seen:
                continue
            seen.add(key)
            sc = SCHEME.search(text[max(0, m.start() - 8):m.end()])
            proto = sc.group(1) if sc else "http://"
            entry = "%s%s:%s" % (proto, ip, port)
            found.append(entry)
            (private if is_private(ip) else usable).append(entry)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with io.open(args.out, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write("# extracted by crawler/extract_proxies.py\n")
        for p in usable:
            fh.write(p + "\n")
    print("扫描文件数: %d" % len(list(iter_files(args.paths))))
    print("命中代理串: %d（去重后）" % len(found))
    print("公网可用 : %d" % len(usable))
    print("私网/保留: %d" % len(private))
    if private:
        print("  私网/保留示例:", ", ".join(private[:6]))
    if not usable:
        print("结论: 未提取到公网代理（文件中只有示例/本机地址或为空）。")
    print("输出:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
