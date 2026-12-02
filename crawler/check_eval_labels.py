# -*- coding: utf-8 -*-
"""校验评价集标注是否合法：只接受 same / different / uncertain（可缩写 s/d/u）。

用法：
  python crawler/check_eval_labels.py
退出码 0 = 合法；1 = 存在未知值或未标注。
"""
from __future__ import annotations

import csv
import io
import os
import sys

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")
ALIAS = {"same": "same", "s": "same", "1": "same",
         "different": "different", "d": "different", "0": "different",
         "uncertain": "uncertain", "u": "uncertain", "2": "uncertain"}


def check(path):
    if not os.path.isfile(path):
        print("缺少文件：%s" % path)
        return False, {}
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    unknown = {}
    missing = 0
    dist = {}
    for r in rows:
        v = (r.get("label") or "").strip().lower()
        if not v:
            missing += 1
            continue
        k = ALIAS.get(v)
        if not k:
            unknown[v] = unknown.get(v, 0) + 1
            continue
        dist[k] = dist.get(k, 0) + 1
    return (not unknown and missing == 0), {"rows": len(rows), "dist": dist,
                                            "missing": missing, "unknown": unknown}


def pick(name):
    labeled = os.path.join(EVAL, name.replace("_eval_queue", "_eval_labeled"))
    base = os.path.join(EVAL, name)
    return labeled if os.path.isfile(labeled) else base


def main() -> int:
    ok_all = True
    for f in ("movie_eval_queue.csv", "person_eval_queue.csv"):
        ok, info = check(pick(f))
        print("== %s  rows=%s" % (f, info.get("rows")))
        print("   合法分布:", info.get("dist"))
        if info.get("missing"):
            print("   未标注:", info["missing"])
        if info.get("unknown"):
            print("   未知取值:", info["unknown"])
        ok_all = ok_all and ok
    print("\n结论: " + ("标注合法" if ok_all else "存在非法/缺失标注，请修正后重跑"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
