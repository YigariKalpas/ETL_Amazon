# -*- coding: utf-8 -*-
"""合并 SQL / Spark / 图 三份基准结果 -> results_all.csv + 对比表.md"""
from __future__ import annotations

import csv
import os

ROOT = r"E:\ETL_Amazon"
B = os.path.join(ROOT, "warehouse", "bench")
FILES = {"sqlite": "results_sql.csv", "sqlite_opt": "results_sql_opt.csv",
         "spark": "results_spark.csv", "graph": "results_graph.csv"}
NL = chr(10)


def load():
    out = {}
    for engine, name in FILES.items():
        p = os.path.join(B, name)
        if not os.path.isfile(p):
            print("skip", name)
            continue
        with open(p, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                out.setdefault(row["query_id"], {"description": row["description"]})[engine] = int(row["elapsed_ms"])
    return out


def main():
    data = load()
    qids = sorted(data)
    engines = [e for e in FILES if any(e in data[q] for q in qids)]
    with open(os.path.join(B, "results_all.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description"] + engines)
        for q in qids:
            w.writerow([q, data[q]["description"]] + [data[q].get(e, "") for e in engines])

    lines = ["# 三存储查询耗时对比（毫秒）", "",
             "| 查询 | 说明 | " + " | ".join(engines) + " |",
             "|---|---|" + "---|" * len(engines)]
    for q in qids:
        row = [q, data[q]["description"]] + [
            ("%d" % data[q][e]) if e in data[q] else "-" for e in engines]
        lines.append("| " + " | ".join(row) + " |")
    text = NL.join(lines) + NL
    open(os.path.join(B, "对比表.md"), "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    main()
