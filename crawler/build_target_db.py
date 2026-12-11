# -*- coding: utf-8 -*-
"""【KEY-52】把"已确认"的成果建表落盘（目标层）。

数据来源全部是本地文件，不联网、不读原始 8.69 GB 评论文件：
  - 状态库      data/crawler/products.sqlite        -> source_record / quality_issue
  - 分类结果    data/staging/classification/*.csv   -> product_classification
  - 实体结果    data/staging/entities/*.csv         -> movie / product_edition / product_movie / merge_decision / boxset_member_candidate
  - 评论分片    data/staging/reviews/part-*.csv.gz  -> reviewer / review（只装已采集 ASIN 的评论）
  - 清单        collect_manifest.json / reviews/manifest.json -> source_record 哈希、source_file

用法：
  python crawler/build_target_db.py                  # 全量重建 data/target/target.db
  python crawler/build_target_db.py --keep           # 保留旧库（只补齐缺失表）
  python crawler/build_target_db.py --limit-reviews 0  # 0=不限
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

ROOT = r"E:\ETL_Amazon"
DB_OUT = os.path.join(ROOT, "data", "target", "target.db")
SCHEMA = os.path.join(ROOT, "sql", "target_schema.sqlite.sql")
SRC_DB = os.path.join(ROOT, "data", "crawler", "products.sqlite")
CLS = os.path.join(ROOT, "data", "staging", "classification", "classification.csv")
ENT = os.path.join(ROOT, "data", "staging", "entities")
REV = os.path.join(ROOT, "data", "staging", "reviews")
MAN_PAGES = os.path.join(ROOT, "data", "crawler", "collect_manifest.json")
MAN_REV = os.path.join(ROOT, "data", "staging", "reviews", "manifest.json")
RULE_VERSION = "target_build/v1"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rid(prefix: str, *parts) -> str:
    h = hashlib.md5("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]
    return "%s-%s" % (prefix, h)


def read_csv(path: str):
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}


def parse_release_parts(raw: str):
    """把页面商品发售日解析为 (ISO 日期, 年份)，失败返回 (None, None)。

    支持 "November 23, 1999" 与 "9 April 2003" 两种页面写法；原始文本仍保存在
    product_release_date 中，这里只生成便于按时间维度聚合的规范值（不改变语义）。
    """
    if not raw:
        return None, None
    s = raw.strip().replace(",", " ")
    parts = [p for p in s.split() if p]
    year = month = day = None
    for p in parts:
        low = p.lower()
        if low in MONTHS:
            month = MONTHS[low]
        elif p.isdigit() and len(p) == 4:
            y = int(p)
            if 1800 <= y <= 2100:
                year = y
        elif p.isdigit():
            d = int(p)
            if 1 <= d <= 31:
                day = d
    if year is None:
        return None, None
    iso = None
    if month and day:
        iso = "%04d-%02d-%02d" % (year, month, day)
    return iso, year


EXTRACT_COLS = ["part_file", "asin", "user_id", "profile_name", "score", "review_time_epoch",
                "review_time_iso", "helpful_num", "helpful_den", "summary", "text",
                "summary_len", "text_len", "record_index"]


def _extract_key(collected, parts):
    """【KEY-108】extract 缓存键 = collected 集合 + 分片(名/字节数/mtime)。"""
    h = hashlib.md5()
    h.update("|".join(sorted(collected)).encode("utf-8"))
    for n in parts:
        st = os.stat(os.path.join(REV, n))
        h.update(("%s:%d:%d;" % (n, st.st_size, int(st.st_mtime))).encode("utf-8"))
    return h.hexdigest()[:16]


def _scan_parts(parts, collected, cache_path):
    """首次扫描：边过滤边落盘 extract（.tmp -> rename，失败不留半成品）。"""
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    tmp = cache_path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(EXTRACT_COLS)
        for name in parts:
            with gzip.open(os.path.join(REV, name), "rt", encoding="utf-8", newline="") as fh:
                for rec in csv.DictReader(fh):
                    if rec["asin"] not in collected:
                        continue
                    row = [name, rec["asin"], rec["user_id"], rec["profile_name"], rec["score"],
                           rec["review_time_epoch"], rec["review_time_iso"], rec["helpful_num"],
                           rec["helpful_den"], rec["summary"], rec["text"], rec["summary_len"],
                           rec["text_len"], rec["record_index"]]
                    w.writerow(row)
                    yield name, row
    os.replace(tmp, cache_path)


def _read_extract(cache_path):
    """缓存命中：直接读过滤后的行（体积约为原分片的 2%）。"""
    with gzip.open(cache_path, "rt", encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        next(rd, None)
        for row in rd:
            yield row[0], row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB_OUT)
    ap.add_argument("--schema", default=SCHEMA)
    ap.add_argument("--keep", action="store_true", help="保留已有库")
    ap.add_argument("--limit-reviews", type=int, default=0, help="最多装入多少条评论（0=不限）")
    # 【KEY-120】P2：把"评论 extract 物化"独立成一步，3 次建库共享同一份缓存
    ap.add_argument("--extract-only", action="store_true", help="只物化评论 extract 后退出（不建库）")
    # 【KEY-120】P2：中间态建库跳过 4,500 万行断言，只有最终建库才装（省 2/3 的装载时间）
    ap.add_argument("--skip-assertions", action="store_true", help="跳过 field_assertion 装载")
    ap.add_argument("--rebuild-extract", action="store_true", help="忽略 extract 缓存，重新扫描评论分片")
    args = ap.parse_args(argv)

    started = now()

    # ---------- P2：只物化评论 extract（独立步骤，供后续多次建库复用）----------
    if args.extract_only:
        src_ro = sqlite3.connect("file:%s?mode=ro" % SRC_DB, uri=True)
        try:
            collected = {r[0] for r in src_ro.execute(
                "SELECT asin FROM product_page WHERE status='success'")}
        finally:
            src_ro.close()
        parts = sorted(f for f in os.listdir(REV) if f.startswith("part-") and f.endswith(".csv.gz"))
        cache_path = os.path.join(REV, "_extract", "collected_%s.csv.gz" % _extract_key(collected, parts))
        if os.path.isfile(cache_path):
            print("extract          = cache hit (%s)" % os.path.basename(cache_path))
            print("extract_collected = %d" % len(collected))
            return 0
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        n = 0
        for _name, _row in _scan_parts(parts, collected, cache_path):
            n += 1
        # 【KEY-121】把本轮使用的 extract "钉住"：同一轮管线内 3 次建库都用它，
        # 否则采集持续新增页面会让 collected 每几分钟变一次，缓存次次失效（实测 148-190s/次）
        pin = os.path.join(REV, "_extract", "current.json")
        with io.open(pin, "w", encoding="utf-8") as fh:
            json.dump({"key": os.path.basename(cache_path), "collected": len(collected),
                       "rows": n, "pinned_at": now()}, fh, ensure_ascii=False)
        print("extract          = built (%d rows -> %s)" % (n, os.path.basename(cache_path)))
        print("extract_collected = %d  (pinned)" % len(collected))
        return 0

    os.makedirs(os.path.dirname(os.path.abspath(args.db)), exist_ok=True)
    if not args.keep and os.path.isfile(args.db):
        os.remove(args.db)
    conn = sqlite3.connect(args.db)
    # 【KEY-107】批量装载调优：CPU/内存换时间（构建产物，装载期关闭崩溃保护）
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA cache_size = -262144")      # 256 MB 页缓存
    conn.execute("PRAGMA mmap_size = 1073741824")    # 1 GB mmap
    conn.execute("PRAGMA locking_mode = EXCLUSIVE")
    with io.open(args.schema, encoding="utf-8") as fh:
        conn.executescript(fh.read())
    # 【KEY-107】索引延后到装载完再建（大表插入期免维护索引）
    idx_sql = [r[0] for r in conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL")]
    for sql in idx_sql:
        name = sql.split(" ON ")[0].split()[-1]
        conn.execute("DROP INDEX IF EXISTS %s" % name)
    conn.commit()
    run_id = "RUN-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    conn.execute("INSERT OR REPLACE INTO etl_run(run_id,tool,rule_version,started_at,status,note) "
                 "VALUES(?,?,?,?,?,?)", (run_id, "python", RULE_VERSION, started, "running", "build_target_db"))

    stats = {}

    # ---------- source_record ----------
    src = sqlite3.connect(SRC_DB)
    rows = src.execute("SELECT asin, source_url, snapshot_path, content_sha256, content_length, "
                       "http_status, fetched_at, status, note FROM product_page").fetchall()
    conn.executemany(
        "INSERT OR REPLACE INTO source_record(source_record_id,asin,source_url,snapshot_path,"
        "content_sha256,content_length,http_status,fetched_at,status,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
        [(r[0], r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8]) for r in rows])
    src.close()
    stats["source_record"] = len(rows)
    collected = {r[0] for r in rows if r[7] == "success"}
    stats["collected_success"] = len(collected)

    # ---------- source_file ----------
    files = []
    if os.path.isfile(MAN_REV):
        with io.open(MAN_REV, encoding="utf-8") as fh:
            man = json.load(fh)
        for f in man.get("files", []):
            files.append((f["file"], f["rows"], f["gz_bytes"], f["sha256"], "extract_reviews/v1"))
    conn.executemany("INSERT OR REPLACE INTO source_file(file_name,rows,gz_bytes,sha256,rule_version) "
                     "VALUES(?,?,?,?,?)", files)
    stats["source_file"] = len(files)

    # ---------- movie / edition / product_movie / merge_decision / boxset ----------
    movies = read_csv(os.path.join(ENT, "movie.csv"))
    conn.executemany(
        "INSERT OR REPLACE INTO movie(movie_id,canonical_title,norm_title,work_type,release_year,"
        "status,rule_version,edition_count) VALUES(?,?,?,?,?,?,?,?)",
        [(m["movie_id"], m["canonical_title"], m["norm_title"], m["work_type"],
          int(m["release_year"]) if m["release_year"] else None, m["status"],
          m["rule_version"], int(m["edition_count"] or 1)) for m in movies])
    stats["movie"] = len(movies)

    cls = {r["asin"]: r for r in read_csv(CLS)}
    editions = read_csv(os.path.join(ENT, "product_edition.csv"))
    edition_rows = []
    for e in editions:
        c = cls.get(e["product_id"], {})
        iso, y = parse_release_parts(e["product_release_date"])
        edition_rows.append((e["product_id"], e["movie_id"], e["media_format"], e["language"],
                             e["discs"], e["studio"], e["product_release_date"], iso, y,
                             e["snapshot_path"], c.get("classification"), c.get("breadcrumb_top")))
    conn.executemany(
        "INSERT OR REPLACE INTO product_edition(product_id,movie_id,media_format,language,discs,"
        "studio,product_release_date,product_release_iso,product_release_year,snapshot_path,"
        "classification,breadcrumb_top) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", edition_rows)
    stats["product_edition"] = len(edition_rows)

    pm = read_csv(os.path.join(ENT, "product_movie.csv"))
    conn.executemany("INSERT OR REPLACE INTO product_movie(product_id,movie_id,relation_type,"
                     "rule_version,status) VALUES(?,?,?,?,?)",
                     [(r["product_id"], r["movie_id"], r["relation_type"], r["rule_version"], r["status"])
                      for r in pm])
    stats["product_movie"] = len(pm)

    md = read_csv(os.path.join(ENT, "merge_decision.csv"))
    conn.executemany(
        "INSERT OR REPLACE INTO merge_decision(decision_id,asin_a,asin_b,title_ratio,same_norm,"
        "director_match,director_conflict,cast_jaccard,runtime_delta,year_a,year_b,year_conflict,"
        "decision,rule_id,confidence,rule_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(rid("MD", r["asin_a"], r["asin_b"]), r["asin_a"], r["asin_b"],
          float(r["title_ratio"] or 0), int(r["same_norm"] == "True"),
          int(r["director_match"] == "True"), int(r["director_conflict"] == "True"),
          float(r["cast_jaccard"] or 0),
          int(r["runtime_delta"]) if r["runtime_delta"] else None,
          int(r["year_a"]) if r["year_a"] else None, int(r["year_b"]) if r["year_b"] else None,
          int(r["year_conflict"] == "True"), r["decision"], r["rule_id"],
          float(r["confidence"] or 0), "movie_entities/v1") for r in md])
    stats["merge_decision"] = len(md)

    bx = read_csv(os.path.join(ENT, "boxset_candidates.csv"))
    conn.executemany("INSERT OR REPLACE INTO boxset_member_candidate(product_id,member_index,"
                     "member_title_raw,status,rule_version) VALUES(?,?,?,?,?)",
                     [(r["product_id"], int(r["member_index"]), r["member_title_raw"],
                       r["status"], r["rule_version"]) for r in bx])
    stats["boxset_member_candidate"] = len(bx)

    # ---------- product_classification ----------
    conn.executemany(
        "INSERT OR REPLACE INTO product_classification(product_id,classification,labels,"
        "review_required,rule_id,strength,collection_status) VALUES(?,?,?,?,?,?,?)",
        [(r["asin"], r["classification"], r["labels"], int(r["review_required"] == "true"),
          r["rule_id"], r["strength"], r["collection_status"]) for r in cls.values()])
    stats["product_classification"] = len(cls)

    # ---------- quality_issue ----------
    issues = []
    for r in rows:
        if r[7] == "not_found":
            issues.append((rid("QI", r[0], "not_found"), "product", r[0], "page_not_found",
                           r[8] or "http_404", "products.sqlite", run_id))
        elif r[7] == "parse_failed":
            issues.append((rid("QI", r[0], "parse_failed"), "product", r[0], "template_unparsed",
                           r[8] or "", "products.sqlite", run_id))
    rejects = read_csv(os.path.join(REV, "rejects.csv"))
    for r in rejects:
        issues.append((rid("QI", r.get("record_index"), r.get("reasons", "")), "review",
                       r.get("product_id", ""), "review_field_invalid",
                       "%s; score=%s; time=%s; helpful=%s" % (r.get("reasons", ""), r.get("score_raw", ""),
                                                              r.get("time_raw", ""), r.get("helpfulness_raw", "")),
                       "rejects.csv", run_id))
    # 【KEY-90】任务8 检出的 helpful/评分异常也登记，保证"异常必须可追溯"
    for r in read_csv(os.path.join(ROOT, "data", "staging", "dedup", "quality_issues.csv")):
        issues.append((rid("QI", "dedup", r.get("entity_id", ""), r.get("issue_type", "")),
                       r.get("entity_type", "review"), r.get("entity_id", ""),
                       r.get("issue_type", "review_field_invalid"),
                       r.get("detail", ""), "dedup/quality_issues.csv", run_id))

    # 【KEY-84】任务7 的冲突/候选也进质量表，便于统一查询与统计
    conflict_csv = os.path.join(ROOT, "data", "staging", "conflicts", "conflicts.csv")
    for r in read_csv(conflict_csv):
        issues.append((rid("QI", "conflict", r.get("entity_id", ""), r.get("field_name", "")),
                       r.get("entity_type", ""), r.get("entity_id", ""),
                       "source_conflict_" + (r.get("status") or "candidate"),
                       "%s | %s" % (r.get("field_name", ""), r.get("detail", "")),
                       "conflicts.csv", run_id))
    conn.executemany("INSERT OR REPLACE INTO quality_issue(issue_id,entity_type,entity_id,issue_type,"
                     "detail,source,run_id) VALUES(?,?,?,?,?,?,?)", issues)
    stats["quality_issue"] = len(issues)

    # ---------- 任务5 人物 ----------
    PERSONS = os.path.join(ROOT, "data", "staging", "persons")
    persons = read_csv(os.path.join(PERSONS, "person.csv"))
    conn.executemany("INSERT OR REPLACE INTO person(person_id,canonical_name,status,rule_version) "
                     "VALUES(?,?,?,?)",
                     [(r["person_id"], r["canonical_name"], r["status"], r["rule_version"]) for r in persons])
    stats["person"] = len(persons)

    palias = read_csv(os.path.join(PERSONS, "person_alias.csv"))
    conn.executemany("INSERT OR REPLACE INTO person_alias(person_id,alias_raw,source) VALUES(?,?,?)",
                     [(r["person_id"], r["alias_raw"], r["source"]) for r in palias])
    stats["person_alias"] = len(palias)

    mperson = read_csv(os.path.join(PERSONS, "movie_person.csv"))
    conn.executemany("INSERT OR REPLACE INTO movie_person(movie_id,person_id,role,billing_order,source) "
                     "VALUES(?,?,?,?,?)",
                     [(r["movie_id"], r["person_id"], r["role"],
                       int(r["billing_order"] or 0), r["source"]) for r in mperson])
    stats["movie_person"] = len(mperson)

    # ---------- 任务8 去重映射 ----------
    DEDUP = os.path.join(ROOT, "data", "staging", "dedup")
    rmap = read_csv(os.path.join(DEDUP, "review_mapping.csv"))
    conn.executemany("INSERT OR REPLACE INTO review_mapping(review_id,logical_review_id,reason) "
                     "VALUES(?,?,?)",
                     [(r["review_id"], r["logical_review_id"], r["reason"]) for r in rmap])
    stats["review_mapping"] = len(rmap)

    # ---------- 任务9 血缘 + 任务7 选择 + 任务6 上映 ----------
    LIN = os.path.join(ROOT, "data", "staging", "lineage")
    # 【KEY-116】断言表全量约 4,500 万行：按批流式读 CSV + executemany，内存恒定
    fa_path = os.path.join(LIN, "field_assertion.csv")
    fa_sql = ("INSERT OR REPLACE INTO field_assertion(assertion_id,entity_type,entity_id,field_name,"
              "raw_value,normalized_value,source_record_id,locator,rule_id,run_id,confidence,created_at) "
              "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)")
    n_fa = 0
    if args.skip_assertions:
        print("field_assertion = SKIP (--skip-assertions)")
    elif os.path.isfile(fa_path):
        with io.open(fa_path, encoding="utf-8-sig", newline="") as fh:
            batch = []
            for r in csv.DictReader(fh):
                batch.append((r["assertion_id"], r["entity_type"], r["entity_id"], r["field_name"],
                              r["raw_value"], r["normalized_value"], r["source_record_id"],
                              r["locator"], r["rule_id"], run_id,
                              float(r["confidence"] or 0), r["created_at"]))
                if len(batch) >= 50000:
                    conn.executemany(fa_sql, batch)
                    conn.commit()
                    n_fa += len(batch)
                    batch = []
            if batch:
                conn.executemany(fa_sql, batch)
                conn.commit()
                n_fa += len(batch)
    stats["field_assertion"] = n_fa

    CONF = os.path.join(ROOT, "data", "staging", "conflicts")
    sels = read_csv(os.path.join(CONF, "field_selection.csv"))
    conn.executemany(
        "INSERT OR REPLACE INTO field_selection(entity_type,entity_id,field_name,"
        "selected_assertion_id,candidates,reason,rule_version,status) VALUES(?,?,?,?,?,?,?,?)",
        [(r["entity_type"], r["entity_id"], r["field_name"], r["selected_assertion_id"],
          int(r["candidates"] or 0), r["reason"], r["rule_version"], r["status"]) for r in sels])
    stats["field_selection"] = len(sels)

    REL = os.path.join(ROOT, "data", "staging", "release_dates")
    rels = read_csv(os.path.join(REL, "release_date.csv"))
    conn.executemany(
        "INSERT OR REPLACE INTO release_date(movie_id,value_date,value_year,precision,status,"
        "source,method,condition,confidence,retrieved_at,inferred_bound_date,inferred_bound_year) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["movie_id"], r["value_date"] or None, int(r["value_year"]) if r["value_year"] else None,
          r["precision"], r["status"], r["source"], r["method"], r["condition"],
          float(r["confidence"] or 0), r["retrieved_at"],
          r.get("inferred_bound_date") or None,
          int(r["inferred_bound_year"]) if r.get("inferred_bound_year") else None) for r in rels])
    stats["release_date"] = len(rels)

    # ---------- movie_rating（任务8 去重口径的作品评分汇总） ----------
    rating_csv = os.path.join(ROOT, "data", "staging", "dedup", "movie_rating.csv")
    ratings = read_csv(rating_csv)
    if ratings:
        conn.executemany(
            "INSERT OR REPLACE INTO movie_rating(movie_id,review_count_deduped,avg_score,rule_version) "
            "VALUES(?,?,?,?)",
            [(r["movie_id"], int(r["review_count_deduped"] or 0),
              float(r["avg_score"]) if r["avg_score"] else None, "dedup/v1") for r in ratings])
    stats["movie_rating"] = len(ratings)

    # ---------- reviewer / review（只装已采集 ASIN 的评论）----------
    # 【KEY-108】40 分片共 3.4 GB / 7.9M 行，全量解压 + CSV 解析约 140 s/次，而一轮管线要建 3 次库。
    # 同一 collected 集合（+ 分片体积/mtime）的结果可复用：首次扫描时把按 ASIN 过滤后的行落成 extract，
    # 后续直接读 extract（两个数量级更小），避免重复解压 3.4 GB。
    parts = sorted(f for f in os.listdir(REV) if f.startswith("part-") and f.endswith(".csv.gz"))
    seq = 0
    used_parts = 0
    cache_path = os.path.join(REV, "_extract", "collected_%s.csv.gz" % _extract_key(collected, parts))
    # 【KEY-121】优先用 extract 步骤钉住的那份（同一轮管线内稳定命中）
    pin_path = os.path.join(REV, "_extract", "current.json")
    if not args.rebuild_extract and os.path.isfile(pin_path):
        try:
            with io.open(pin_path, encoding="utf-8") as fh:
                pinned = os.path.join(REV, "_extract", json.load(fh)["key"])
            if os.path.isfile(pinned):
                cache_path = pinned
        except (OSError, ValueError, KeyError):
            pass
    if os.path.isfile(cache_path) and not args.rebuild_extract:
        print("review_extract   = cache hit (%s)" % os.path.basename(cache_path))
        src_iter = _read_extract(cache_path)
    else:
        print("review_extract   = scanning %d parts -> %s" % (len(parts), os.path.basename(cache_path)))
        src_iter = _scan_parts(parts, collected, cache_path)
    batch_rv, batch_ub = [], []
    last_part = None
    for name, cols in src_iter:
        if args.limit_reviews and seq >= args.limit_reviews:
            break
        if name != last_part:
            if last_part is not None:
                used_parts += 1
            last_part = name
        asin = cols[1]
        batch_ub.append((cols[2], cols[3]))
        batch_rv.append((rid("RV", asin, cols[13]), asin, cols[2],
                         float(cols[4]) if cols[4] else None,
                         int(cols[5]) if cols[5] else None,
                         cols[6] or None,
                         int(cols[7]) if cols[7] else None,
                         int(cols[8]) if cols[8] else None,
                         cols[9], cols[10], int(cols[11] or 0), int(cols[12] or 0),
                         int(cols[13]), name,
                         int(cols[6][:4]) if cols[6] and cols[6][:4].isdigit() else None))
        seq += 1
        if len(batch_rv) >= 20000:
            conn.executemany("INSERT OR IGNORE INTO reviewer(reviewer_id,profile_name) VALUES(?,?)",
                             batch_ub)
            conn.executemany(
                "INSERT OR REPLACE INTO review(review_id,product_id,reviewer_id,score,review_time_epoch,"
                "review_time_iso,helpful_num,helpful_den,summary,text,summary_len,text_len,record_index,"
                "part_file,review_year) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch_rv)
            conn.commit()
            batch_rv, batch_ub = [], []
    if batch_rv:
        conn.executemany("INSERT OR IGNORE INTO reviewer(reviewer_id,profile_name) VALUES(?,?)", batch_ub)
        conn.executemany(
            "INSERT OR REPLACE INTO review(review_id,product_id,reviewer_id,score,review_time_epoch,"
            "review_time_iso,helpful_num,helpful_den,summary,text,summary_len,text_len,record_index,"
            "part_file,review_year) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch_rv)
        conn.commit()
    if last_part is not None:
        used_parts += 1
    stats["review"] = seq
    stats["parts_scanned"] = used_parts
    # 【KEY-108】只保留最近 3 份 extract（采集中 collected 集合会变，旧键自动淘汰）
    try:
        ex = os.path.join(REV, "_extract")
        olds = sorted((os.path.join(ex, f) for f in os.listdir(ex) if f.endswith(".csv.gz")),
                      key=os.path.getmtime)
        for p in olds[:-3]:
            os.remove(p)
    except OSError:
        pass
    stats["reviewer"] = conn.execute("SELECT COUNT(*) FROM reviewer").fetchone()[0]

    # 【KEY-107】装载完重建索引 + 收集统计（顺序与原 schema 一致，便于 verify 比对）
    for sql in idx_sql:
        conn.execute(sql)
    conn.commit()
    try:
        conn.execute("ANALYZE")
        conn.commit()
    except sqlite3.Error:
        pass

    conn.execute("UPDATE etl_run SET status=?, finished_at=?, note=? WHERE run_id=?",
                 ("ok", now(), json.dumps(stats, ensure_ascii=False), run_id))
    conn.commit()

    summary = {"run_id": run_id, "db": args.db, "rule_version": RULE_VERSION,
               "built_at": now(), **stats}
    out = os.path.join(os.path.dirname(os.path.abspath(args.db)), "build_summary.json")
    with io.open(out, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    for k, v in stats.items():
        print("%-26s = %s" % (k, v))
    print("target_db = %s" % args.db)
    # 构建完成后恢复常规 journal 模式，避免产物在别的进程里以 OFF 运行
    try:
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.execute("PRAGMA locking_mode = NORMAL")
    except sqlite3.Error:
        pass
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
