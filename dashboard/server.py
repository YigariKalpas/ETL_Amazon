# -*- coding: utf-8 -*-
"""查询控制台服务：同一组查询在 SQLite / 图(Cypher) / Spark(实时) 上执行并计时。

启动：.venv\\Scripts\\python.exe dashboard/server.py
访问：http://127.0.0.1:8765/

接口：
  GET /api/health                 -> 引擎可用性与数据规模
  GET /api/queries                -> 查询清单
  GET /api/query?qid=Q07&engine=sqlite|graph|spark&limit=200&offset=0

可靠性说明：
  - 启动时若当前解释器缺少 kuzu，会尝试把项目 .venv 的 site-packages 加入 sys.path 后重试，
    避免用系统 python 启动时图引擎不可用；
  - 端口绑定关闭 SO_REUSEADDR（Windows 默认允许同端口多实例监听，会让请求随机打到旧进程，
    表现为“只有第一次查询正常 / kuzu 时有时无”），第二个实例会直接启动失败而不是静默并存。
"""
from __future__ import annotations

import csv
import json
import os
import re
import site
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = r"E:\ETL_Amazon"
DB = os.path.join(ROOT, "data", "target", "target.db")
KUZU_DB = os.path.join(ROOT, "warehouse", "graph", "amazon.kuzu")
SPARK_CSV = os.path.join(ROOT, "warehouse", "bench", "results_spark.csv")
PAGE = os.path.join(ROOT, "dashboard", "console.html")

JUNK = "('Various','n/a','None','Multi','Jr.','Unknown','Standard Deviants','Sinister Cinema')"


def _ensure_kuzu():
    """允许用系统 python 启动时借用项目 .venv 里的 kuzu（C 扩展随 site-packages 一起可见）。"""
    try:
        import kuzu  # noqa: F401
        return True
    except Exception:
        pass
    venv_site = os.path.join(ROOT, ".venv", "Lib", "site-packages")
    if os.path.isdir(venv_site) and venv_site not in sys.path:
        try:
            site.addsitedir(venv_site)
        except Exception:
            pass
    try:
        import kuzu  # noqa: F401
        return True
    except Exception:
        return False


KUZU_OK = _ensure_kuzu()

_SPARK = None


def get_spark():
    """按需初始化 Spark 引擎（首次查询时启动会话并载入视图，之后复用）。"""
    global _SPARK
    if _SPARK is None:
        from spark_engine import SparkEngine
        _SPARK = SparkEngine()
    return _SPARK


def spark_info():
    if _SPARK is None:
        return {"mode": "live", "session": False, "startup_ms": None, "tables": {}, "error": None}
    try:
        return _SPARK.info()
    except Exception as e:
        return {"mode": "live", "session": False, "startup_ms": None, "tables": {},
                "error": str(e)[:160]}


def _kuzu_version():
    try:
        import kuzu
        return getattr(kuzu, "__version__", "ok")
    except Exception:
        return None

QUERIES = {
    "Q01": {"name": "按年统计电影数",
            "sql": "SELECT release_year AS year, COUNT(*) AS movies FROM movie "
                   "WHERE release_year IS NOT NULL GROUP BY release_year ORDER BY year",
            "cypher": "MATCH (m:Movie) WHERE m.year > 0 RETURN m.year AS year, count(*) AS movies ORDER BY year"},
    "Q02": {"name": "按商品发售年月统计版本数",
            "sql": "SELECT substr(product_release_iso,1,7) AS ym, COUNT(*) AS editions "
                   "FROM product_edition WHERE product_release_iso IS NOT NULL GROUP BY ym ORDER BY ym",
            "cypher": None},
    "Q03": {"name": "按商品发售季度统计版本数",
            "sql": "SELECT CAST(substr(product_release_iso,1,4) AS INTEGER) AS y, "
                   "(CAST(substr(product_release_iso,6,2) AS INTEGER)+2)/3 AS q, COUNT(*) AS editions "
                   "FROM product_edition WHERE product_release_iso IS NOT NULL GROUP BY y, q ORDER BY y, q",
            "cypher": None},
    "Q11": {"name": "按商品发售年统计版本数",
            "sql": "SELECT product_release_year AS year, COUNT(*) AS editions FROM product_edition "
                   "WHERE product_release_year IS NOT NULL GROUP BY product_release_year ORDER BY year",
            "cypher": None},
    "Q12": {"name": "按推断上界年统计作品数（inferred）",
            "sql": "SELECT inferred_bound_year AS bound_year, COUNT(*) AS movies FROM release_date "
                   "WHERE status='inferred' AND inferred_bound_year IS NOT NULL "
                   "GROUP BY inferred_bound_year ORDER BY bound_year",
            "cypher": None},
    "Q13": {"name": "上映信息覆盖与缺失（已核实/推断/缺失）",
            "sql": "SELECT status, COUNT(*) AS movies, "
                   "SUM(CASE WHEN value_year IS NOT NULL THEN 1 ELSE 0 END) AS with_release_year, "
                   "SUM(CASE WHEN inferred_bound_year IS NOT NULL THEN 1 ELSE 0 END) AS with_inferred_bound, "
                   "MIN(value_year) AS min_year, MAX(value_year) AS max_year "
                   "FROM release_date GROUP BY status ORDER BY status",
            "cypher": None},
    "Q14": {"name": "按十年统计版本数",
            "sql": "SELECT (product_release_year/10)*10 AS decade, COUNT(*) AS editions "
                   "FROM product_edition WHERE product_release_year IS NOT NULL "
                   "GROUP BY decade ORDER BY decade",
            "cypher": None},
    "Q15": {"name": "评论时间趋势（按年）",
            "sql": "SELECT review_year, COUNT(*) AS reviews, "
                   "ROUND(AVG(score),3) AS avg_score FROM review "
                   "WHERE review_year IS NOT NULL GROUP BY review_year ORDER BY review_year",
            "cypher": None},
    "Q16": {"name": "评分分布（1-5）",
            "sql": "SELECT score, COUNT(*) AS reviews FROM review WHERE score IS NOT NULL "
                   "GROUP BY score ORDER BY score",
            "cypher": None},
    "Q17": {"name": "helpfulness 分布（分桶）",
            "sql": "SELECT CASE WHEN helpful_num IS NULL OR helpful_den IS NULL OR helpful_den=0 "
                   "THEN 'unknown' WHEN helpful_num*1.0/helpful_den=0 THEN '0' "
                   "WHEN helpful_num*1.0/helpful_den<0.25 THEN '(0,0.25)' "
                   "WHEN helpful_num*1.0/helpful_den<0.5 THEN '[0.25,0.5)' "
                   "WHEN helpful_num*1.0/helpful_den<0.75 THEN '[0.5,0.75)' ELSE '[0.75,1]' END AS bucket, "
                   "COUNT(*) AS reviews FROM review GROUP BY bucket ORDER BY bucket",
            "cypher": None},
    "Q18": {"name": "载体与语言分布 Top20",
            "sql": "SELECT media_format, language, COUNT(*) AS editions FROM product_edition "
                   "GROUP BY media_format, language ORDER BY editions DESC LIMIT 20",
            "cypher": "MATCH (e:Edition) RETURN e.media_format AS media_format, "
                      "e.classification AS classification, count(*) AS editions "
                      "ORDER BY editions DESC LIMIT 20"},
    "Q19": {"name": "上映年份覆盖度（按十年）",
            "sql": "SELECT (COALESCE(m.release_year, rd.inferred_bound_year)/10)*10 AS decade, "
                   "COUNT(*) AS movies, "
                   "SUM(CASE WHEN m.release_year IS NOT NULL THEN 1 ELSE 0 END) AS with_release_year, "
                   "SUM(CASE WHEN rd.inferred_bound_year IS NOT NULL THEN 1 ELSE 0 END) AS with_inferred_bound "
                   "FROM movie m LEFT JOIN release_date rd ON rd.movie_id=m.movie_id "
                   "GROUP BY decade ORDER BY decade",
            "cypher": None},
    "Q20": {"name": "字段覆盖率（作业 §十）",
            "sql": "SELECT 'movie.canonical_title' AS field, COUNT(*) AS total, "
                   "SUM(CASE WHEN canonical_title IS NOT NULL AND canonical_title<>'' THEN 1 ELSE 0 END) AS filled FROM movie "
                   "UNION ALL SELECT 'movie.release_year', COUNT(*), SUM(CASE WHEN release_year IS NOT NULL THEN 1 ELSE 0 END) FROM movie "
                   "UNION ALL SELECT 'product_edition.product_release_date', COUNT(*), SUM(CASE WHEN product_release_date IS NOT NULL AND product_release_date<>'' THEN 1 ELSE 0 END) FROM product_edition "
                   "UNION ALL SELECT 'movie_person.director', (SELECT COUNT(*) FROM movie), (SELECT COUNT(DISTINCT movie_id) FROM movie_person WHERE role='director') "
                   "UNION ALL SELECT 'movie_person.actor', (SELECT COUNT(*) FROM movie), (SELECT COUNT(DISTINCT movie_id) FROM movie_person WHERE role='actor') "
                   "UNION ALL SELECT 'review.score', (SELECT COUNT(*) FROM review), (SELECT COUNT(*) FROM review WHERE score IS NOT NULL)",
            "cypher": None},
    "Q21": {"name": "字段冲突按字段统计",
            "sql": "SELECT field_name, COUNT(*) AS conflicts FROM field_selection "
                   "WHERE status='conflict' GROUP BY field_name ORDER BY conflicts DESC",
            "cypher": None},
    "Q22": {"name": "每类作品评论最多 Top3（窗口函数）",
            "sql": "WITH mv AS (SELECT e.movie_id, MAX(e.classification) AS cls, "
                   "MAX(mr.review_count_deduped) AS reviews FROM product_edition e "
                   "JOIN movie_rating mr ON mr.movie_id=e.movie_id WHERE e.classification IS NOT NULL "
                   "GROUP BY e.movie_id), ranked AS (SELECT cls, movie_id, reviews, "
                   "ROW_NUMBER() OVER (PARTITION BY cls ORDER BY reviews DESC) AS rn FROM mv) "
                   "SELECT r.cls AS classification, m.canonical_title, r.reviews FROM ranked r "
                   "JOIN movie m ON m.movie_id=r.movie_id WHERE r.rn<=3 ORDER BY r.cls, r.rn",
            "cypher": None},
    "Q04": {"name": "按片名查版本数 Top20",
            "sql": "SELECT m.canonical_title AS title, COUNT(DISTINCT e.product_id) AS editions "
                   "FROM movie m JOIN product_edition e ON e.movie_id=m.movie_id "
                   "GROUP BY m.canonical_title ORDER BY editions DESC LIMIT 20",
            "cypher": "MATCH (m:Movie)<-[:VERSION_OF]-(e:Edition) RETURN m.title AS title, "
                      "count(e) AS editions ORDER BY editions DESC LIMIT 20"},
    "Q05": {"name": "按导演统计 Top20",
            "sql": "SELECT p.canonical_name AS director, COUNT(DISTINCT mp.movie_id) AS movies "
                   "FROM movie_person mp JOIN person p ON p.person_id=mp.person_id "
                   "WHERE mp.role='director' AND p.canonical_name NOT IN " + JUNK +
                   " GROUP BY p.person_id ORDER BY movies DESC LIMIT 20",
            "cypher": "MATCH (p:Person)-[:DIRECTED]->(m:Movie) RETURN p.name AS director, "
                      "count(m) AS movies ORDER BY movies DESC LIMIT 20"},
    "Q06": {"name": "按演员统计 Top20",
            "sql": "SELECT p.canonical_name AS actor, COUNT(DISTINCT mp.movie_id) AS movies "
                   "FROM movie_person mp JOIN person p ON p.person_id=mp.person_id "
                   "WHERE mp.role='actor' AND p.canonical_name NOT IN " + JUNK +
                   " GROUP BY p.person_id ORDER BY movies DESC LIMIT 20",
            "cypher": "MATCH (p:Person)-[:ACTED_IN]->(m:Movie) RETURN p.name AS actor, "
                      "count(m) AS movies ORDER BY movies DESC LIMIT 20"},
    "Q07": {"name": "演员-导演合作 Top20",
            "sql": "SELECT a.canonical_name AS actor, d.canonical_name AS director, "
                   "COUNT(DISTINCT ma.movie_id) AS together "
                   "FROM movie_person ma "
                   "JOIN movie_person md ON md.movie_id = ma.movie_id AND md.person_id <> ma.person_id "
                   "JOIN person a ON a.person_id = ma.person_id AND ma.role='actor' "
                   "JOIN person d ON d.person_id = md.person_id AND md.role='director' "
                   "WHERE a.canonical_name NOT IN " + JUNK +
                   " AND d.canonical_name NOT IN " + JUNK +
                   " GROUP BY a.person_id, d.person_id ORDER BY together DESC LIMIT 20",
            "cypher": "MATCH (a:Person)-[:ACTED_IN]->(m:Movie)<-[:DIRECTED]-(d:Person) "
                      "WHERE a.person_id <> d.person_id "
                      "RETURN a.name AS actor, d.name AS director, count(*) AS together "
                      "ORDER BY together DESC LIMIT 20"},
    "Q08": {"name": "按分类统计版本数",
            "sql": "SELECT classification, COUNT(*) AS n FROM product_edition "
                   "WHERE classification IS NOT NULL GROUP BY classification ORDER BY n DESC",
            "cypher": "MATCH (e:Edition) RETURN e.classification AS classification, count(*) AS n ORDER BY n DESC"},
    "Q09": {"name": "评分>=3 的电影数（仅 SQL/Spark）",
            "sql": "SELECT COUNT(DISTINCT e.movie_id) AS movies FROM review r "
                   "JOIN product_edition e ON e.product_id=r.product_id WHERE r.score >= 3",
            "cypher": None},
    "Q10": {"name": "高评分 Top 电影（仅 SQL/Spark）",
            "sql": "SELECT m.canonical_title AS title, ROUND(AVG(r.score),2) AS avg_score, "
                   "COUNT(*) AS reviews FROM review r "
                   "JOIN product_edition e ON e.product_id=r.product_id "
                   "JOIN movie m ON m.movie_id=e.movie_id "
                   "GROUP BY m.canonical_title HAVING COUNT(*) >= 20 AND AVG(r.score) >= 4 "
                   "ORDER BY reviews DESC LIMIT 20",
            "cypher": None},
    "R5": {"name": "按作品统计评论数与均分 Top20（口径见查询规范）",
           "sql": "SELECT mr.movie_id, m.canonical_title, mr.review_count_deduped AS review_n, "
                  "ROUND(mr.avg_score,3) AS avg_score FROM movie_rating mr "
                  "JOIN movie m ON m.movie_id=mr.movie_id "
                  "ORDER BY mr.review_count_deduped DESC LIMIT 20",
           "cypher": None},
    "L1": {"name": "血缘示例：某电影字段的最终值与候选（自动取样）",
           "sql": "SELECT fs.entity_id, fs.field_name, fs.status, fs.reason, fs.candidates, "
                  "fa.raw_value, fa.normalized_value, fa.source_record_id, fa.locator "
                  "FROM field_selection fs LEFT JOIN field_assertion fa "
                  "ON fa.assertion_id=fs.selected_assertion_id "
                  "WHERE fs.entity_type='movie' "
                  "AND fs.entity_id=(SELECT entity_id FROM field_selection WHERE entity_type='movie' LIMIT 1) "
                  "ORDER BY fs.field_name LIMIT 50",
           "cypher": None},
    "G11": {"name": "演员-演员合作网络 Top20（仅图）",
            "sql": None,
            "cypher": "MATCH (a:Person)-[:ACTED_IN]->(m:Movie)<-[:ACTED_IN]-(b:Person) "
                      "WHERE a.person_id < b.person_id "
                      "RETURN a.name AS actor_a, b.name AS actor_b, count(*) AS together "
                      "ORDER BY together DESC LIMIT 20"},
}


def load_spark():
    out = {}
    if os.path.isfile(SPARK_CSV):
        with open(SPARK_CSV, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                try:
                    out[row["query_id"]] = int(row["elapsed_ms"])
                except (KeyError, ValueError):
                    pass
    return out


SPARK_MS = load_spark()


def apply_limit(text, limit):
    """行数控制：limit<=0 表示全量（去掉 SQL/cypher 末尾的 LIMIT N）；否则替换为请求的 limit。"""
    if not text:
        return text
    s = text.rstrip()
    if "{limit}" in s:
        return s.replace("{limit}", str(limit)) if limit > 0 else re.sub(r"\s+limit\s+\{limit\}\s*$", "", s, flags=re.I)
    if limit <= 0:
        return re.sub(r"\s+limit\s+\d+\s*$", "", s, flags=re.I)
    if s.lower().endswith("limit 20"):
        return s[:-len("LIMIT 20")] + "LIMIT %d" % limit
    if s.lower().endswith("limit 50"):
        return s[:-len("LIMIT 50")] + "LIMIT %d" % limit
    return s


def run_sqlite(qid, retries=3, limit=200):
    sql = apply_limit(QUERIES[qid]["sql"], limit)
    last = None
    for _ in range(retries):
        try:
            conn = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro",
                                   uri=True, timeout=180)
            conn.execute("PRAGMA busy_timeout=180000")
            t0 = time.time()
            cur = conn.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
            ms = int((time.time() - t0) * 1000)
            conn.close()
            return cols, rows, ms
        except Exception as e:
            last = e
            time.sleep(3)
    raise last


def run_graph(qid, limit=200):
    import kuzu
    conn = kuzu.Connection(kuzu.Database(KUZU_DB))
    t0 = time.time()
    res = conn.execute(apply_limit(QUERIES[qid]["cypher"], limit))
    cols = res.get_column_names()
    rows = []
    while res.has_next():
        rows.append(res.get_next())
    return cols, rows, int((time.time() - t0) * 1000)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if u.path in ("/", "/index.html", "/console.html"):
                self._send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
                return
            if u.path == "/api/queries":
                payload = {k: {"name": v["name"], "sql": v["sql"], "cypher": v["cypher"]}
                           for k, v in QUERIES.items()}
                self._send(200, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")
                return
            if u.path == "/api/health":
                info = {"db_exists": os.path.isfile(DB),
                        "db_mb": round(os.path.getsize(DB) / 1e6, 1) if os.path.isfile(DB) else 0,
                        "kuzu_exists": os.path.exists(KUZU_DB),
                        "spark_cached": len(SPARK_MS),   # 兼容旧字段：基准预跑条数（仅参考）
                        "spark": spark_info(),
                        "kuzu_module": bool(KUZU_OK),
                        "kuzu_version": _kuzu_version(),
                        "python": sys.executable,
                        "pid": os.getpid()}
                self._send(200, json.dumps(info, ensure_ascii=False).encode(), "application/json; charset=utf-8")
                return
            if u.path == "/api/query":
                q = parse_qs(u.query)
                qid = (q.get("qid") or ["Q07"])[0]
                engine = (q.get("engine") or ["sqlite"])[0]
                raw_limit = (q.get("limit") or ["0"])[0]
                if raw_limit in ("0", "all", "full", ""):
                    limit = 0          # 0 = 全量（控制台默认）
                else:
                    try:
                        limit = max(1, min(int(raw_limit), 5000))
                    except ValueError:
                        limit = 0
                offset = 0
                try:
                    offset = max(0, int((q.get("offset") or ["0"])[0]))
                except ValueError:
                    offset = 0
                if qid not in QUERIES:
                    self._send(404, b'{"error":"unknown qid"}', "application/json")
                    return
                try:
                    if engine == "sqlite":
                        if not QUERIES[qid]["sql"]:
                            raise ValueError("该查询没有 SQL 版本")
                        cols, rows, ms = run_sqlite(qid, limit=limit)
                        payload = {"query": qid, "engine": "sqlite", "cols": cols, "rows": rows, "ms": ms}
                    elif engine == "graph":
                        if not QUERIES[qid]["cypher"]:
                            raise ValueError("该查询在图模型上没有对应关系（如评论聚合）")
                        cols, rows, ms = run_graph(qid, limit=limit)
                        payload = {"query": qid, "engine": "graph", "cols": cols, "rows": rows, "ms": ms}
                    elif engine == "spark":
                        if not QUERIES[qid]["sql"]:
                            raise ValueError("该查询没有 SQL 版本（图原生查询请用图引擎）")
                        spark_sql = apply_limit(QUERIES[qid]["sql"], limit)
                        cols, rows, ms, note = get_spark().run(spark_sql, limit=limit)
                        payload = {"query": qid, "engine": "spark", "cols": cols, "rows": rows,
                                   "ms": ms, "note": note}
                    else:
                        raise ValueError("未知引擎")
                    all_rows = payload.get("rows") or []
                    payload["total"] = len(all_rows)
                    payload["limit"] = limit
                    payload["offset"] = offset
                    payload["rows"] = all_rows[offset:] if limit <= 0 else all_rows[offset:offset + limit]
                    payload["returned"] = len(payload["rows"])
                    payload["sql"] = QUERIES[qid]["sql"]
                    payload["cypher"] = QUERIES[qid]["cypher"]
                except Exception as e:
                    payload = {"query": qid, "engine": engine,
                               "error": type(e).__name__ + ": " + str(e)[:160]}
                self._send(200, json.dumps(payload, ensure_ascii=False, default=str).encode(),
                           "application/json; charset=utf-8")
                return
        except Exception as e:
            self._send(500, json.dumps({"error": type(e).__name__ + ": " + str(e)[:160]}).encode(),
                       "application/json; charset=utf-8")
            return
        self._send(404, b"not found", "text/plain")


class ConsoleServer(ThreadingHTTPServer):
    # Windows 下 SO_REUSEADDR 允许两个进程同时监听同一端口（请求随机落到旧进程），
    # 这里显式关闭，保证 8765 只可能有一个控制台实例。
    allow_reuse_address = False
    daemon_threads = True


if __name__ == "__main__":
    if not KUZU_OK:
        print("WARN: 当前解释器未找到 kuzu，图引擎将不可用；建议用 .venv\\Scripts\\python.exe 启动", flush=True)
    try:
        srv = ConsoleServer(("127.0.0.1", 8765), Handler)
    except OSError as e:
        print("端口 8765 已被占用（可能已有控制台在运行）: %s" % e, flush=True)
        raise SystemExit(2)
    print("serving http://127.0.0.1:8765/ (pid=%d, python=%s, kuzu=%s)" % (
        os.getpid(), sys.executable, _kuzu_version()), flush=True)
    srv.serve_forever()
