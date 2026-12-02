# -*- coding: utf-8 -*-
"""在图上用 Cypher 跑同一组查询并计时（Kuzu 嵌入式；Neo4j 语法一致）。"""
from __future__ import annotations

import csv
import os
import time

import kuzu

ROOT = r"E:\ETL_Amazon"
DBDIR = os.path.join(ROOT, "warehouse", "graph", "amazon.kuzu")
OUT = os.path.join(ROOT, "warehouse", "bench", "results_graph.csv")

QUERIES = [
    ("Q01", "按年统计电影数",
     "MATCH (m:Movie) WHERE m.year > 0 RETURN m.year AS year, count(*) AS movies ORDER BY year"),
    ("Q04", "按片名查版本数",
     "MATCH (m:Movie)<-[:VERSION_OF]-(e:Edition) RETURN m.title AS title, count(e) AS editions ORDER BY editions DESC LIMIT 20"),
    ("Q05", "按导演统计电影数",
     "MATCH (p:Person)-[:DIRECTED]->(m:Movie) RETURN p.name AS director, count(m) AS movies ORDER BY movies DESC LIMIT 20"),
    ("Q06", "按演员统计参演数",
     "MATCH (p:Person)-[:ACTED_IN]->(m:Movie) RETURN p.name AS actor, count(m) AS movies ORDER BY movies DESC LIMIT 20"),
    ("Q07", "演员-导演合作次数",
     "MATCH (a:Person)-[:ACTED_IN]->(m:Movie)<-[:DIRECTED]-(d:Person) RETURN a.name AS actor, d.name AS director, count(*) AS together ORDER BY together DESC LIMIT 20"),
    ("Q08", "按分类统计版本数",
     "MATCH (e:Edition) RETURN e.classification AS classification, count(*) AS n ORDER BY n DESC"),
    ("G11", "演员-演员合作网络（图原生）",
     "MATCH (a:Person)-[:ACTED_IN]->(m:Movie)<-[:ACTED_IN]-(b:Person) WHERE a.person_id < b.person_id RETURN a.name AS a1, b.name AS a2, count(*) AS together ORDER BY together DESC LIMIT 20"),
]


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    conn = kuzu.Connection(kuzu.Database(DBDIR))
    rows = []
    for qid, desc, cypher in QUERIES:
        t0 = time.time()
        res = conn.execute(cypher)
        n = 0
        while res.has_next():
            res.get_next()
            n += 1
        ms = int((time.time() - t0) * 1000)
        rows.append([qid, desc, "kuzu(cypher)", n, ms])
        print(f"{qid} {desc} rows={n} {ms}ms", flush=True)

    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["query_id", "description", "engine", "rows", "elapsed_ms"])
        w.writerows(rows)
    print("written", OUT)


if __name__ == "__main__":
    main()
