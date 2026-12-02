# -*- coding: utf-8 -*-
"""构建提交包 submit/（严格白名单，仅保留《说明》§十一 要求相关的文件）。

一条命令重建：报告 / 实现 / 证据 / 复现 + README + MANIFEST。
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys

ROOT = r"E:\ETL_Amazon"
DST = os.path.join(ROOT, "submit")
B = chr(96)
F = B * 3

# ---- 报告（仅项目报告；内部过程文档不入包）----
REPORT_FILES = ["主报告.md"]

# ---- 实现：整目录复制，排除打包脚本 ----
IMPL_DIRS = ["crawler", "sql", "etl", "environment"]
IMPL_EXCLUDE = {"build_submission.py", "Git经验文档.md", "make_labeling_sheet.py",
                "make_human_review_sheet.py", "make_min_review.py", "apply_min_review.py",
                "crawl_middleware_async.py", "bench_mw_v2.py",
                "proxy_pool.py", "check_proxies.py"}
SCRIPT_KEEP = {
    "pdi.cmd", "pg.cmd", "pg.ps1", "setup_pdi.cmd", "setup_pdi.ps1",
    "run_scheduler.cmd", "crawl_forever.cmd", "crawl_status.cmd",
    "bootstrap_env.cmd", "bootstrap_env.ps1", "healthcheck.cmd", "healthcheck.ps1",
}

# ---- 设计文档与配置模板（报告 7 处引用 + §六 要求 ER 图/字段字典 + 复现依赖规则 JSON）----
DESIGN_FILES = [
    (r"design\ER图.md", "ER图.md"),
    (r"design\字段字典.md", "字段字典.md"),
    (r"design\classify_rules_v0.4.json", "classify_rules_v0.4.json"),
    (r"design\产品分类规则_v0.4.json", "产品分类规则_v0.4.json"),
    (r"design\覆盖率报告.md", "覆盖率报告.md"),
    (r"design\采集与落盘比对.md", "采集与落盘比对.md"),
    (r"design\产品分类口径_裁定.md", "产品分类口径_裁定.md"),
    (r"design\Stage0_采集结果与限流观察.md", "Stage0_采集结果与限流观察.md"),
    (r"design\设计说明书.md", "设计说明书.md"),
]

# ---- 证据 ----
EVIDENCE = [
    (r"docs\交付状态快照.md", "统计"),
    (r"data\staging\reviews\stats.json", "统计"),
    (r"data\staging\reviews\source_registry.json", "统计"),
    (r"data\staging\reviews\user_stats.json", "统计"),
    (r"data\staging\reviews\manifest.json", "统计/manifest_reviews.json"),
    (r"data\crawler\collect_manifest.json", "统计/manifest.json"),
    (r"data\staging\coverage\summary.json", "统计/summary_coverage.json"),
    (r"data\staging\status_report.json", "统计"),
    (r"data\staging\idempotency_report.json", "统计"),
    (r"data\staging\entities\summary.json", "统计/summary.json"),
    (r"data\staging\classification\summary.json", "统计/summary_classification.json"),
    (r"data\staging\dedup\dedup_stats.json", "统计"),
    (r"data\staging\conflicts\stats.json", "统计/stats_conflicts.json"),
    (r"data\staging\lineage\assertion_stats.json", "统计"),
    (r"data\crawler\product_list.csv", "采集清单"),
    (r"data\staging\product_status.csv", "采集清单"),
    (r"data\staging\reviews\rejects.csv", "异常"),
    (r"data\staging\audit_sample.csv", "异常"),
    (r"data\staging\entities\merge_decision.csv", "合并"),
    (r"data\staging\entities\review_queue_decisions.csv", "合并"),
    (r"data\staging\entities\movie.csv", "合并"),
    (r"data\staging\entities\product_edition.csv", "合并"),
    (r"data\staging\entities\product_movie.csv", "合并"),
    (r"data\staging\entities\boxset_candidates.csv", "合并"),
    (r"data\staging\persons\person.csv", "人物"),
    (r"data\staging\persons\person_alias.csv", "人物"),
    (r"data\staging\persons\movie_person.csv", "人物"),
    (r"data\staging\persons\same_name_review.csv", "人物"),
    (r"data\staging\lineage\field_selection.csv", "血缘"),
    (r"data\staging\dedup\review_mapping.csv", "去重"),
    (r"data\staging\dedup\movie_rating.csv", "去重"),
    (r"data\staging\conflicts\conflicts.csv", "冲突"),
    (r"data\staging\release_dates\release_date.csv", "上映"),
]
EVAL_KEEP = {"README.md", "movie_eval_queue.csv", "person_eval_queue.csv",
             "eval_report.json", "review_min.csv", "fixtures"}

# ---- 复现 ----
REPRO_FILES = [
    (r"docs\幂等与恢复验证.md", "幂等与恢复验证.md"),
    (r"docs\答辩速查.md", "答辩速查.md"),
    (r"docs\中间件v2重构与效率分析.md", "中间件v2重构与效率分析.md"),
    (r"docs\采集方案更新与效率对比.md", "采集方案更新与效率对比.md"),
    (r"docs\采集效率优化_5000页实验.md", "采集效率优化_5000页实验.md"),
    (r"docs\四出口方案与效率分析.md", "四出口方案与效率分析.md"),
    (r"docs\全量复盘_2026-11-15.md", "全量复盘_2026-11-15.md"),
    (r"sql\required_queries.sql", "required_queries.sql"),
]


def md(*lines):
    return "\n".join(lines) + "\n"


def write(rel, text):
    p = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def large_sha(rel, cache_rel):
    """大文件哈希：写入缓存（sha256 + size），体积不变时不重复计算。"""
    p = os.path.join(ROOT, rel)
    if not os.path.isfile(p):
        return "（文件不在本机，按目录清单重取）"
    size = os.path.getsize(p)
    cache = os.path.join(ROOT, cache_rel)
    if os.path.isfile(cache):
        try:
            parts = io.open(cache, encoding="utf-8").read().split()
            if len(parts) >= 2 and int(parts[1]) == size:
                return parts[0]
        except (OSError, ValueError):
            pass
    h = sha256_file(p)
    try:
        with io.open(cache, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("%s %d\n" % (h, size))
    except OSError:
        pass
    return h


def cp(src_rel, dst_rel):
    s = os.path.join(ROOT, src_rel)
    if not os.path.isfile(s):
        return False
    d = os.path.join(DST, dst_rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copy2(s, d)
    return True


def copy_dir(name, dst_sub):
    src = os.path.join(ROOT, name)
    if not os.path.isdir(src):
        return 0
    n = 0
    for dp, dn, fns in os.walk(src):
        rel = os.path.relpath(dp, src)
        out = os.path.join(DST, dst_sub, rel) if rel != "." else os.path.join(DST, dst_sub)
        os.makedirs(out, exist_ok=True)
        for f in fns:
            if f in IMPL_EXCLUDE:
                continue
            if name == "crawler" and not f.endswith(".py"):
                continue
            shutil.copy2(os.path.join(dp, f), os.path.join(out, f))
            n += 1
    return n


def head_copy(src_rel, dst_rel, n):
    s = os.path.join(ROOT, src_rel)
    if not os.path.isfile(s):
        return False
    d = os.path.join(DST, dst_rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    with io.open(s, encoding="utf-8-sig", newline="") as fh:
        lines = [line for i, line in enumerate(fh) if i < n]
    with io.open(d, "w", encoding="utf-8-sig", newline="") as fh:
        fh.writelines(lines)
    return True


def write_manifest():
    entries = []
    for dp, _, fns in os.walk(DST):
        for f in sorted(fns):
            if f == "MANIFEST.sha256":
                continue
            p = os.path.join(dp, f)
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            entries.append("%s  %s" % (h.hexdigest(), os.path.relpath(p, DST).replace("\\", "/")))
    with io.open(os.path.join(DST, "MANIFEST.sha256"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(entries)) + "\n")
    print("files:", len(entries))


def main() -> int:
    if "--manifest-only" in sys.argv[1:]:
        write_manifest()
        return 0
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    for d in ("1_项目报告", "2_完整实现", "3_数据与证据", "4_演示与复现"):
        os.makedirs(os.path.join(DST, d), exist_ok=True)

    for f in REPORT_FILES:
        cp(os.path.join("docs", f), os.path.join("1_项目报告", f))

    for d in IMPL_DIRS:
        copy_dir(d, os.path.join("2_完整实现", d))
    for rel, name in DESIGN_FILES:
        cp(rel, os.path.join("2_完整实现", "design", name))
    srcdir = os.path.join(ROOT, "scripts")
    if os.path.isdir(srcdir):
        os.makedirs(os.path.join(DST, "2_完整实现", "scripts"), exist_ok=True)
        for f in sorted(os.listdir(srcdir)):
            if f in SCRIPT_KEEP and os.path.isfile(os.path.join(srcdir, f)):
                shutil.copy2(os.path.join(srcdir, f), os.path.join(DST, "2_完整实现", "scripts", f))
    write(os.path.join("2_完整实现", "requirements.txt"),
          "# 核心仅标准库；v2 传输层可选 requests>=2.31\n# 运行环境：Python 3.13（venv）\n")
    cp(os.path.join("docs", "crawl_middleware_使用说明.md"),
       os.path.join("2_完整实现", "crawl_middleware_使用说明.md"))

    for rel, sub in EVIDENCE:
        # sub 若带文件名（同名文件加后缀时）则直接用，避免 summary.json / manifest.json 互相覆盖
        if sub.lower().endswith((".json", ".md", ".csv")):
            dst = os.path.join("3_数据与证据", sub.replace("/", os.sep))
        else:
            dst = os.path.join("3_数据与证据", sub, os.path.basename(rel))
        cp(rel, dst)
    evaldir = os.path.join(ROOT, "eval")
    if os.path.isdir(evaldir):
        base = os.path.join(DST, "3_数据与证据", "eval")
        os.makedirs(base, exist_ok=True)
        for f in os.listdir(evaldir):
            p = os.path.join(evaldir, f)
            if f in EVAL_KEEP and os.path.isfile(p):
                shutil.copy2(p, os.path.join(base, f))
        fx = os.path.join(evaldir, "fixtures")
        if os.path.isdir(fx):
            shutil.copytree(fx, os.path.join(base, "fixtures"))
    head_copy(r"data\staging\lineage\field_assertion.csv",
              os.path.join("3_数据与证据", "血缘", "field_assertion_head5000.csv"), 5001)

    for rel, name in REPRO_FILES:
        cp(rel, os.path.join("4_演示与复现", name))

    write(os.path.join("4_演示与复现", "运行步骤.md"), md(
        "# 端到端运行步骤", "",
        "> 需在完整仓库执行（脚本内 ROOT 指向 E:\\ETL_Amazon；data/ 与 tools/ 未打包）。", "",
        "## 1. 环境", "", F,
        "python -m venv .venv",
        ".venv\\Scripts\\python.exe -m pip install -r 2_完整实现\\requirements.txt   # 核心无依赖；v2 需 requests",
        F, "", "## 2. 评论抽取", "", F,
        ".venv\\Scripts\\python.exe crawler\\extract_reviews.py",
        ".venv\\Scripts\\python.exe crawler\\verify_reviews.py --manifest data\\staging\\reviews\\manifest.json",
        F, "", "## 3. 管线", "", F,
        ".venv\\Scripts\\python.exe crawler\\run_pipeline.py --force --skip-pg",
        F, "", "## 4. PostgreSQL（可选）", "", F,
        "scripts\\pg.cmd serve",
        ".venv\\Scripts\\python.exe crawler\\load_target_pg.py",
        F, "", "## 5. 自检", "", F,
        ".venv\\Scripts\\python.exe crawler\\verify_target_db.py",
        ".venv\\Scripts\\python.exe crawler\\landing_compare.py",
        ".venv\\Scripts\\python.exe crawler\\trace_evidence.py",
        ".venv\\Scripts\\python.exe crawler\\check_fixtures.py",
        ".venv\\Scripts\\python.exe crawler\\run_required_queries.py",
        F,
    ))

    write(os.path.join("4_演示与复现", "环境要求.md"), md(
        "# 环境与资源需求", "",
        "| 组件 | 版本 | 说明 |", "|---|---|---|",
        "| 操作系统 | Windows 10/11 | 路径固定 E:\\ETL_Amazon |",
        "| Python | 3.13（venv） | 核心仅标准库；v2 可选 requests |",
        "| SQLite | 内置 | 权威副本 data/target/target.db |",
        "| PostgreSQL | 17（tools/pgsql） | 可重建镜像，scripts\\pg.cmd serve |",
        "| ETL 工具 | Pentaho PDI | etl/jobs/j_etl_pipeline.kjb |",
        "| 磁盘 | 约 15 GB | 原始 8.7 GiB + 快照 1.2 GB + 目标库 0.4 GB |",
        "| 内存 | 8 GB+ | 抽取为流式，内存恒定 |",
    ))

    db_bytes = os.path.getsize(os.path.join(ROOT, "data", "target", "target.db")) \
        if os.path.isfile(os.path.join(ROOT, "data", "target", "target.db")) else 0
    movie_src = next((r for r in ("movies.txt\\movies.txt", "movies.txt") if os.path.isfile(os.path.join(ROOT, r))),
                     "movies.txt\\movies.txt")
    sha_movies = large_sha(movie_src, os.path.join("data", "crawler", "movies_sha256.txt"))
    sha_rev_man = large_sha(os.path.join("data", "staging", "reviews", "manifest.json"),
                            os.path.join("data", "crawler", "reviews_manifest_sha256.txt"))
    sha_col_man = large_sha(os.path.join("data", "crawler", "collect_manifest.json"),
                            os.path.join("data", "crawler", "collect_manifest_sha256.txt"))
    sha_target = large_sha(os.path.join("data", "target", "target.db"),
                           os.path.join("data", "crawler", "target_db_sha256.txt"))
    write(os.path.join("4_演示与复现", "数据说明.md"), md(
        "# 数据与校验值（未打包部分）", "",
        "原始数据（8.7 GiB）与工具链（2.5 GB）不打包，按《说明》要求提交「校验值 + 保存位置 + 恢复方法」。",
        "包内证据文件（统计、清单、合并决策、血缘样本等）的 SHA-256 见根目录 " + B + "MANIFEST.sha256" + B + "。", "",
        "## 一、未打包数据", "",
        "| 数据 | 位置 | 大小 | 校验方式 | 恢复方法 |", "|---|---|---|---|---|",
        "| 评论源 | %s | 8.69 GiB | sha256 见下节 | extract_reviews.py 重切 40 分片 |" % movie_src.replace("\\", "\\"),
        "| 评论分片 | data/staging/reviews/part-*.csv.gz | 3.2 GB | 每片 sha256 见 reviews/manifest.json | verify_reviews.py --manifest data\\\\staging\\\\reviews\\\\manifest.json |",
        "| 页面快照 | data/raw/pages/**/*.html.gz | 2,545.7 MB | 14,618 条逐条 sha256 见 collect_manifest.json | verify_snapshots.py --manifest data\\\\crawler\\\\collect_manifest.json |",
        "| 目标库 | data/target/target.db | %s MB | sha256 见下节 | build_target_db.py 可重建（幂等） |" % ("%.1f" % (db_bytes / 1048576.0)),
        "| 产品状态清单 | data/staging/product_status.csv | 253,059 行 | 已随包提交 | export_product_status.py 重导 |",
        "| 工具链 | tools/ | 2.5 GB | — | 重装同版本（environment/PDI.md、PostgreSQL.md） |", "",
        "## 二、校验值（sha256）", "", F,
        "%s  %s" % (sha_movies, movie_src.replace("\\", "/")),
        "%s  data/staging/reviews/manifest.json" % sha_rev_man,
        "%s  data/crawler/collect_manifest.json" % sha_col_man,
        "%s  data/target/target.db" % sha_target,
        F, "",
        "> 大文件哈希缓存在 " + B + "data/crawler/*_sha256.txt" + B + "（sha256 + 字节数），体积不变时复用。", "",
        "> 证据目录同名文件按来源加后缀：" + B + "统计/summary.json" + B + "（实体合并）、" + B + "summary_classification.json" + B + "、" + B + "summary_coverage.json" + B + "、" + B + "manifest.json" + B + "（页面快照 14,618 条）、" + B + "manifest_reviews.json" + B + "（评论 40 分片）、" + B + "stats_conflicts.json" + B + "。", "",
        "## 三、恢复顺序", "",
        "1. 评论抽取：extract_reviews.py -> verify_reviews.py（分片数与 sha256 一致）；",
        "2. 页面解析：parse_product_page.py（快照 -> data/staging/product_pages）；",
        "3. 管线：run_pipeline.py --force（分类 -> 实体 -> 目标层 -> 血缘 -> 去重）；",
        "4. （可选）PostgreSQL：scripts\\\\pg.cmd serve -> load_target_pg.py（19 表逐表一致）。", "",
        "## 四、数量核对", "",
        "| 项 | 值 |", "|---|---|",
        "| 全量 ASIN | 253,059 |",
        "| success / not_found / parse_failed / timeout / validation_page / pending | 6,740 / 822 / 500 / 2 / 0 / 244,995 |",
        "| 合计 | 253,059（互斥状态之和 = ASIN 总数） |",
    ))

    write("README.md", md(
        "# 提交包（Amazon 电影数据 ETL）", "",
        "> 严格按《说明》第十一部分四类材料组织，**只含提交相关内容**。",
        "> 原始数据（8.7 GiB）与工具链（2.5 GB）不打包，按「校验值 + 位置 + 恢复方法」提交。", "",
        "## 目录", "", F,
        "submit/",
        "  README.md              本说明",
        "  MANIFEST.sha256        包内全部文件 SHA-256",
        "  1_项目报告/            主报告（含问题定义/来源/规模/架构/语义/规则/质量/血缘/局限）",
        "  2_完整实现/            crawler、sql、etl、scripts、environment、design（ER图/字段字典/规则）、requirements",
        "  3_数据与证据/          统计、采集清单（含状态）、异常、合并、人物、血缘、去重、冲突、上映、eval",
        "  4_演示与复现/          运行步骤、环境、数据说明、幂等恢复、查询 SQL",
        F, "",
        "## 材料对照", "",
        "| 《说明》要求 | 目录 | 对应内容 |", "|---|---|---|",
        "| 项目报告 | 1_项目报告/ | 主报告.md |",
        "| 完整实现 | 2_完整实现/ | 爬虫/解析/匹配、ETL 作业、建表与装载、依赖、配置模板（design/ 规则 JSON）、ER 图与字段字典、运行命令 |",
        "| 数据与证据 | 3_数据与证据/ | 全量统计、产品清单（含互斥最终状态）、异常、合并决策、字段血缘、评价集、验收样本 |",
        "| 演示与复现 | 4_演示与复现/ | 端到端步骤、环境资源、幂等恢复证据、查询脚本、成员贡献（主报告 §19） |", "",
        "## 数字基线（2026-11-13）", "",
        "| 项 | 值 |", "|---|---|",
        "| 评论 | 7,911,684 / 253,059 产品 / 889,176 用户 |",
        "| 采集 | 11,794（4.66%）/ 14,618 快照（其中 5,091 页为代理实验，已打标） |",
        "| 目标层 | movie 10,460 / edition 10,771 / review 363,734 |",
        "| 血缘 | 断言 1,196,771 / 选择 20,920 |",
        "| 双库 | 19 表一致 |",
        "| 评价 | 电影 P=1.00 / R=0.41 / F1=0.58；人物 R=0（人工复核 85 条） |", "",
        "## 如实声明", "",
        "1. 采集为抽样：11,794 / 253,059 = 4.66%（其中 5,091 页来自代理轮换研究性实验，单独打标）；",
        "2. 外部上映数据舍弃，verified = 0；",
        "3. 实体匹配规则偏保守（高精度、低召回），评价集已人工复核。", "",
        "## 未打包的文档（内部过程记录，非提交要求）", "",
        "完成度与证据对照、交付矩阵、交付说明、提交前检查清单、提交条目清单、最终核对报告、",
        "效率复盘、项目任务分析与阶段规划、作业说明提取文本、agent.md、git 工具脚本。", "",
        "## 校验", "",
        "对照 MANIFEST.sha256 逐个核验；运行脚本需回到完整仓库。",
    ))

    write_manifest()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
