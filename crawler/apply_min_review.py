# -*- coding: utf-8 -*-
"""把 eval/review_min.csv 的人工判断回写到评价集队列，并重算指标。

判断取值：s / same -> same；d / different -> different；u / uncertain -> uncertain
留空 = 保持不变。
"""
from __future__ import annotations

import csv
import io
import os
import subprocess
import sys

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")
MAP = {"s": "same", "same": "same", "d": "different", "different": "different",
       "u": "uncertain", "uncertain": "uncertain"}


def load(p):
    with io.open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write(rows, p):
    cols = list(rows[0].keys())
    with io.open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    rp = os.path.join(EVAL, "review_min.csv")
    if not os.path.isfile(rp):
        print("缺少 eval/review_min.csv")
        return 2
    review = {}
    for r in load(rp):
        v = (r.get("判断(s/d/u)") or "").strip().lower()
        if v:
            if v not in MAP:
                print("非法判断：%s -> %r（只接受 s/d/u）" % (r.get("编号"), v))
                return 1
            review[r["编号"]] = MAP[v]
    if not review:
        print("尚未填写任何判断（判断列全空）。")
        return 1
    changed = 0
    for name in ("movie_eval_queue.csv", "person_eval_queue.csv"):
        p = os.path.join(EVAL, name)
        rows = load(p)
        for r in rows:
            if r["pair_id"] in review and r["label"] != review[r["pair_id"]]:
                r["label"] = review[r["pair_id"]]
                changed += 1
        write(rows, p)
    print("回写 %d 条，其中变更 %d 条" % (len(review), changed))
    subprocess.run([sys.executable, os.path.join(ROOT, "crawler", "check_eval_labels.py")])
    subprocess.run([sys.executable, os.path.join(ROOT, "crawler", "evaluate_entity_matching.py")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
