# -*- coding: utf-8 -*-
"""生成"多出口"mihomo 配置：在既有订阅配置上追加 4 个 listener + 4 个 select 组。

每个 listener 绑定一个独立出口组；组内含完整候选节点池（mihomo 只允许切到组内成员），
默认首选一个特定地区节点，使 4 个本地端口对应 4 个不同出口 IP。

用法：python crawler/gen_exit_listeners.py
"""
from __future__ import annotations

import argparse
import io
import os

ROOT = r"E:\ETL_Amazon"
BASE = os.path.join(ROOT, ".tmp", "mihomo", "config.yaml")
OUT = os.path.join(ROOT, ".tmp", "mihomo", "config_multi.yaml")

NODE_POOL = [
    "中转线路1-香港HKT4", "中转线路1-新加坡6", "中转线路1-法国4", "中转线路1-日本2",
    "中转节点0-新加坡4", "中转线路1-韩国4", "中转线路1-台湾4", "香港动态-anytls-2",
    "中转节点0-法国4", "中转线路1-马来西亚4", "香港aw1", "美国aw1", "美国aw2",
    "中转节点0-日本2", "中转线路1-新加坡4", "中转线路1-新加坡2", "中转节点0-台湾2",
    "中转线路1-香港HKT2", "中转节点0-香港大带宽8", "中转线路2-法国4",
]

EXITS = [
    (1, 7901, "中转线路1-香港HKT4"),
    (2, 7902, "中转线路1-新加坡6"),
    (3, 7903, "中转线路1-法国4"),
    (4, 7904, "中转线路1-日本2"),
]


def build_groups():
    out = []
    for n, port, primary in EXITS:
        members = [primary] + [x for x in NODE_POOL if x != primary] + ["自动选择"]
        lines = ["  -", "    name: 出口%d" % n, "    type: select", "    proxies:"]
        lines += ["      - %s" % m for m in members]
        out.append("\n".join(lines) + "\n")
    return "".join(out)


def build_listeners():
    lines = ["listeners:"]
    for n, port, primary in EXITS:
        lines += ["  - name: exit%d" % n, "    type: mixed", "    port: %d" % port,
                  "    listen: 127.0.0.1", "    proxy: 出口%d" % n]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", dest="show", action="store_true")
    args = ap.parse_args(argv)
    if not os.path.isfile(BASE):
        raise SystemExit("缺少基础配置：%s" % BASE)
    text = io.open(BASE, encoding="utf-8").read()
    if "listeners:" in text:
        raise SystemExit("基础配置已包含 listeners 段，请检查")
    groups, listeners = build_groups(), build_listeners()
    if args.show:
        print(groups)
        print(listeners)
        return 0
    marker = "proxy-groups:\n"
    idx = text.find(marker)
    if idx < 0:
        raise SystemExit("找不到 proxy-groups 段")
    pos = idx + len(marker)
    text = text[:pos] + groups + text[pos:]
    text = text.rstrip() + "\n\n" + listeners
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("written:", OUT)
    print("exits:", ", ".join("%d:%d->%s" % (n, p, pri) for n, p, pri in EXITS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
