# -*- coding: utf-8 -*-
"""实体匹配评价：读取人工标注队列，计算 Precision / Recall / F1。

输入：eval/movie_eval_queue.csv、eval/person_eval_queue.csv
  label 列取值 same / different / uncertain（空 = 未标注，跳过）
  predicted 列取值 same / different / abstain（abstain 视为"未合并"）

口径（作业 §十）：
  Precision = 预测为 same 且标注 same 的对数 / 预测为 same 的对数
  Recall    = 预测为 same 且标注 same 的对数 / 标注为 same 的对数
  F1        = 2PR/(P+R)
  分母为 0 时输出 n/a，不编造。
  评价集只覆盖候选对（不是全 pair 空间），因此 Recall 是"候选集内召回"。

用法：
  python crawler/evaluate_entity_matching.py
"""
from __future__ import annotations

import csv
import io
import json
import os

ROOT = r"E:\ETL_Amazon"
EVAL = os.path.join(ROOT, "eval")


def load(path):
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def score(rows, kind):
    labeled = [r for r in rows if (r.get("label") or "").strip().lower() in ("same", "different")]
    uncertain = sum(1 for r in rows if (r.get("label") or "").strip().lower() == "uncertain")
    unlabeled = len(rows) - len(labeled) - uncertain
    tp = fp = fn = tn = 0
    for r in labeled:
        label = r["label"].strip().lower()
        pred = (r.get("predicted") or "").strip().lower()
        if pred == "same":
            if label == "same":
                tp += 1
            else:
                fp += 1
        else:  # different 或 abstain 都视为未合并
            if label == "same":
                fn += 1
            else:
                tn += 1
    p = tp / (tp + fp) if (tp + fp) else None
    rec = tp / (tp + fn) if (tp + fn) else None
    f1 = (2 * p * rec / (p + rec)) if (p is not None and rec is not None and (p + rec)) else None
    return {
        "kind": kind,
        "total": len(rows),
        "labeled": len(labeled),
        "uncertain": uncertain,
        "unlabeled": unlabeled,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": None if p is None else round(p, 4),
        "recall": None if rec is None else round(rec, 4),
        "f1": None if f1 is None else round(f1, 4),
        "note": "候选集内评价；abstain 视为未合并",
    }


def fmt(v):
    return "n/a" if v is None else ("%.4f" % v)


def pick(name):
    """优先读 *_labeled.csv（证据辅助标注副本），否则读原始队列。"""
    labeled = os.path.join(EVAL, name.replace("_eval_queue", "_eval_labeled"))
    base = os.path.join(EVAL, name)
    return labeled if os.path.isfile(labeled) else base


def main(argv=None) -> int:
    movie = load(pick("movie_eval_queue.csv"))
    person = load(pick("person_eval_queue.csv"))
    report = {"movie": score(movie, "movie"), "person": score(person, "person")}
    for kind in ("movie", "person"):
        r = report[kind]
        print("[%s] labeled=%d/%d  uncertain=%d  TP=%d FP=%d FN=%d TN=%d"
              % (kind, r["labeled"], r["total"], r["uncertain"], r["tp"], r["fp"], r["fn"], r["tn"]))
        print("      P=%s  R=%s  F1=%s" % (fmt(r["precision"]), fmt(r["recall"]), fmt(r["f1"])))
    if report["movie"]["labeled"] == 0 and report["person"]["labeled"] == 0:
        print("\n尚未标注：先填 eval/*_eval_queue.csv 的 label 列（same/different/uncertain），再运行本脚本。")
        return 0
    out_json = os.path.join(EVAL, "eval_report.json")
    with io.open(out_json, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("\nreport -> %s" % out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
