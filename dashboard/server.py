# -*- coding: utf-8 -*-
"""本地查询服务：在界面里执行查询，返回三种存储的行数与耗时。

启动：python dashboard/server.py  → http://127.0.0.1:8765/
接口：/api/query?qid=Q05&engine=sqlite|graph|spark
说明：spark 引擎返回的是 warehouse/bench/results_spark.csv 中的预跑耗时（本机 Spark 启动慢，避免阻塞界面）。
"""
from __future__ import annotations

import csv
import json
import os
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
KUZU_DB = os.path.join(ROOT, "warehouse", "graph", "amazon.kuzu")
SPARK_CSV = os.path.join(ROOT, "warehouse", "bench", "results_spark.csv")
PAGE = os.path.join(ROOT, "dashboard", "console.html")

SQL = {
    "Q01": ("按年统计电影数",
            "SELECT release_year AS year, COUNT(*) AS movies FROM movie "
            "WHERE release_year IS NOT NULL GROUP BY release_year ORDER BY year"),
    "Q04": ("版本数 Top20",
            "SELECT m.canonical_title, COUNT(DISTINCT e.product_id) AS editions FROM movie m "
            "JOIN product_edition e ON e.movie_id=m.movie_id GROUP BY m.canonical_title "
            "ORDER BY editions DESC LIMIT 20"),
    "Q05": ("按导演统计 Top20",
            "SELECT p.canonical_name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp "
            "JOIN person p ON p.person_id=mp.person_id WHERE mp.role='director' "
            "GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20"),
    "Q06": ("按演员统计 Top20",
            "SELECT p.canonical_name, COUNT(DISTINCT mp.movie_id) AS movies FROM movie_person mp "
            "JOIN person p ON p.person_id=mp.person_id WHERE mp.role='actor' "
            "GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20"),
    "Q07": ("演员-导演合作 Top20",
            "SELECT a.canonical_name AS actor, d.canonical_name AS director, "
            "COUNT(DISTINCT ma.movie_id) AS together FROM movie_person ma "
            "JOIN movie_person md ON md.movie_id=ma.movie_id "
            "JOIN person a ON a.person_id=ma.person_id AND ma.role='actor' "
            "JOIN person d ON d.person_id=md.person_id AND md.role='director' "
            "GROUP BY a.canonical_name, d.canonical_name ORDER BY together DESC LIMIT 20"),
    "Q08": ("按分类统计版本数",
            "SELECT classification, COUNT(*) AS n FROM product_edition "
            "WHERE classification IS NOT NULL GROUP BY classification ORDER BY n DESC"),
}

CYPHER = {
    "Q01": ("按年统计电影数",
            "MATCH (m:Movie) WHERE m.year > 0 RETURN m.year AS year, count(*) AS movies ORDER BY year"),
    "Q04": ("版本数 Top20",
            "MATCH (m:Movie)<-[:VERSION_OF]-(e:Edition) RETURN m.title AS title, count(e) AS editions "
            "ORDER BY editions DESC LIMIT 20"),
    "Q05": ("按导演统计 Top20",
            "MATCH (p:Person)-[:DIRECTED]->(m:Movie) RETURN p.name AS director, count(m) AS movies "
            "ORDER BY movies DESC LIMIT 20"),
    "Q06": ("按演员统计 Top20",
            "MATCH (p:Person)-[:ACTED_IN]->(m:Movie) RETURN p.name AS actor, count(m) AS movies "
            "ORDER BY movies DESC LIMIT 20"),
    "Q07": ("演员-导演合作 Top20",
            "MATCH (a:Person)-[:ACTED_IN]->(m:Movie)<-[:DIRECTED]-(d:Person) "
            "RETURN a.name AS actor, d.name AS director, count(*) AS together "
            "ORDER BY together DESC LIMIT 20"),
    "Q08": ("按分类统计版本数",
            "MATCH (e:Edition) RETURN e.classification AS classification, count(*) AS n ORDER BY n DESC"),
}


def load_spark():
    out = {}
    if os.path.isfile(SPARK_CSV):
        with open(SPARK_CSV, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                out[row["query_id"]] = int(row["elapsed_ms"])
    return out


SPARK_MS = load_spark()


def run_sqlite(qid):
    conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=120)
    t0 = time.time()
    cur = conn.execute(SQL[qid][1])
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    ms = int((time.time() - t0) * 1000)
    conn.close()
    return cols, rows, ms


def run_graph(qid):
    import kuzu
    conn = kuzu.Connection(kuzu.Database(KUZU_DB))
    t0 = time.time()
    res = conn.execute(CYPHER[qid][1])
    cols = res.get_column_names()
    rows = []
    while res.has_next():
        rows.append(res.get_next())
    ms = int((time.time() - t0) * 1000)
    return cols, rows, ms


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html", "/console.html"):
            data = open(PAGE, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if u.path == "/api/query":
            q = parse_qs(u.query)
            qid = (q.get("qid") or ["Q05"])[0]
            engine = (q.get("engine") or ["sqlite"])[0]
            try:
                if engine == "sqlite":
                    cols, rows, ms = run_sqlite(qid)
                    payload = {"engine": "sqlite", "cols": cols, "rows": rows, "ms": ms}
                elif engine == "graph":
                    cols, rows, ms = run_graph(qid)
                    payload = {"engine": "graph", "cols": cols, "rows": rows, "ms": ms}
                elif engine == "spark":
                    payload = {"engine": "spark", "cols": ["precomputed"],
                               "rows": [[SPARK_MS.get(qid, -1)]], "ms": SPARK_MS.get(qid, -1),
                               "note": "Spark 为基准预跑结果"}
                else:
                    payload = {"error": "unknown engine"}
            except Exception as e:
                payload = {"error": type(e).__name__ + ": " + str(e)[:120]}
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("serving on http://127.0.0.1:8765/", flush=True)
    srv.serve_forever()
