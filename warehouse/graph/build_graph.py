# -*- coding: utf-8 -*-
"""构建图数据库（Cypher / Neo4j 模型，本地用 Kuzu 嵌入式执行）。

节点：Movie / Person / Edition
关系：ACTED_IN / DIRECTED / VERSION_OF

Kuzu 与 Neo4j 的 Cypher 语法高度一致；warehouse/neo4j/*.cypher 是等价的 Neo4j 版本，
迁移到 Neo4j 服务时执行那份即可。
"""
from __future__ import annotations

import csv
import os
import shutil

import kuzu

ROOT = r"E:\ETL_Amazon"
DATA = os.path.join(ROOT, "warehouse", "data")
GDIR = os.path.join(ROOT, "warehouse", "graph")
DBDIR = os.path.join(GDIR, "amazon.kuzu")


def write_rels():
    """把 movie_person 拆成 acted_in / directed 两个关系 CSV。"""
    acted = os.path.join(GDIR, "acted_in.csv")
    directed = os.path.join(GDIR, "directed.csv")
    na = nd = 0
    with open(os.path.join(DATA, "movie_person.csv"), encoding="utf-8", newline="") as fh, \
         open(acted, "w", encoding="utf-8", newline="") as fa, \
         open(directed, "w", encoding="utf-8", newline="") as fd:
        rd = csv.DictReader(fh)
        wa = csv.writer(fa); wa.writerow(["person_id", "movie_id", "billing"])
        wd = csv.writer(fd); wd.writerow(["person_id", "movie_id"])
        for row in rd:
            role = (row.get("role") or "").lower()
            if role == "actor":
                wa.writerow([row["person_id"], row["movie_id"], row.get("billing_order") or 0])
                na += 1
            elif role == "director":
                wd.writerow([row["person_id"], row["movie_id"]])
                nd += 1
    print("acted_in", na, "directed", nd, flush=True)


def write_nodes():
    """图节点/关系的精简 CSV（列名与图 schema 一一对应）。"""
    def dump(name, header, rows):
        path = os.path.join(GDIR, name)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            for r in rows:
                w.writerow(r)
        return path

    with open(os.path.join(DATA, "movie.csv"), encoding="utf-8", newline="") as fh:
        rows = [[r["movie_id"], r["canonical_title"], r["norm_title"],
                 r["release_year"] or 0, r["work_type"]] for r in csv.DictReader(fh)]
    mv = dump("movie_graph.csv", ["movie_id", "title", "norm_title", "year", "work_type"], rows)

    with open(os.path.join(DATA, "person.csv"), encoding="utf-8", newline="") as fh:
        rows = [[r["person_id"], r["canonical_name"]] for r in csv.DictReader(fh)]
    ps = dump("person_graph.csv", ["person_id", "name"], rows)

    with open(os.path.join(DATA, "product_edition.csv"), encoding="utf-8", newline="") as fh:
        recs = list(csv.DictReader(fh))
    ed = dump("edition_graph.csv", ["product_id", "classification", "media_format"],
              [[r["product_id"], r["classification"], r["media_format"]] for r in recs])
    vo = dump("version_of.csv", ["product_id", "movie_id"],
              [[r["product_id"], r["movie_id"]] for r in recs])
    return mv, ps, ed, vo


def main():
    os.makedirs(GDIR, exist_ok=True)
    if os.path.exists(DBDIR):
        try:
            if os.path.isdir(DBDIR):
                shutil.rmtree(DBDIR)
            else:
                os.remove(DBDIR)
        except OSError:
            bak = DBDIR + ".bak%d" % int(os.path.getmtime(DBDIR))
            os.replace(DBDIR, bak)
            print("old db moved to", bak, flush=True)
    write_rels()
    db = kuzu.Database(DBDIR)
    conn = kuzu.Connection(db)
    stmts = [
        "CREATE NODE TABLE Movie(movie_id STRING, title STRING, norm_title STRING, year INT64, work_type STRING, PRIMARY KEY(movie_id))",
        "CREATE NODE TABLE Person(person_id STRING, name STRING, PRIMARY KEY(person_id))",
        "CREATE NODE TABLE Edition(product_id STRING, classification STRING, media_format STRING, PRIMARY KEY(product_id))",
        "CREATE REL TABLE ACTED_IN(FROM Person TO Movie, billing INT64)",
        "CREATE REL TABLE DIRECTED(FROM Person TO Movie)",
        "CREATE REL TABLE VERSION_OF(FROM Edition TO Movie)",
    ]
    for s in stmts:
        conn.execute(s)
    mv, ps, ed, vo = write_nodes()
    copies = [
        ('Movie', mv),
        ('Person', ps),
        ('Edition', ed),
        ('ACTED_IN', os.path.join(GDIR, "acted_in.csv")),
        ('DIRECTED', os.path.join(GDIR, "directed.csv")),
        ('VERSION_OF', vo),
    ]
    # Edition CSV 列多，COPY 只取匹配列；movie/person 同理按列名匹配
    for table, path in copies:
        conn.execute('COPY %s FROM "%s" (HEADER=true)' % (table, path.replace(os.sep, "/")))
        print("copied", table, flush=True)
    for q in ("MATCH (m:Movie) RETURN count(*)",
              "MATCH (p:Person) RETURN count(*)",
              "MATCH (e:Edition) RETURN count(*)",
              "MATCH ()-[r:ACTED_IN]->() RETURN count(*)",
              "MATCH ()-[r:DIRECTED]->() RETURN count(*)",
              "MATCH ()-[r:VERSION_OF]->() RETURN count(*)"):
        res = conn.execute(q)
        print(q, "->", res.get_next(), flush=True)
    print("graph built at", DBDIR)


if __name__ == "__main__":
    main()
