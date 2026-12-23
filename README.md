# Amazon 电影数据仓库（ETL 项目收口版）

Stanford SNAP Amazon 评论（7,911,684 条）与 Amazon 商品页快照的端到端 ETL、实体合并、字段级血缘、
三存储建模（关系型 / 分布式 / 图）与查询性能对比。**单人项目**，全部数字由仓库脚本可复算。

数据基线：`docs/交付状态快照.md`（2026-12-18）。

---

## 快速开始

    # 1) 目标层校验与测试
    .venv/Scripts/python.exe crawler/verify_target_db.py      # 11 项约束
    .venv/Scripts/python.exe tests/test_tables.py             # 45 条表级断言

    # 2) 重建目标层（14 步管线；--from N 可从任意步骤续跑）
    .venv/Scripts/python.exe crawler/run_pipeline.py --from 12 --skip-pg

    # 3) 查询优化索引（可 --drop 回退基线）
    .venv/Scripts/python.exe crawler/optimize_target_db.py

    # 4) 查询与基准
    .venv/Scripts/python.exe crawler/run_required_queries.py       # 作业要求的结果/血缘查询
    .venv/Scripts/python.exe warehouse/bench/run_app_queries.py    # 35 条规范查询
    .venv/Scripts/python.exe warehouse/bench/bench_sql.py          # SQLite 基线
    .venv/Scripts/python.exe warehouse/graph/bench_graph.py        # 图基准
    .venv/Scripts/python.exe warehouse/spark/bench.py              # Spark 基准（需 env，见下）

    # 5) 展示
    .venv/Scripts/python.exe dashboard/server.py                   # 控制台 http://127.0.0.1:8765/
    # 打开 dashboard/warehouse_compare.html                          三存储对比看板（自包含）

Spark 环境变量：JAVA_HOME=environment/jdk17/jdk-17.0.2、SPARK_HOME=environment/spark-3.5.3-bin-hadoop3、
HADOOP_HOME=environment/hadoop、SPARK_LOCAL_IP=127.0.0.1（控制台 Spark 引擎会自动设置并强制用仓库 JDK17）。

---

## 目录结构

| 目录 | 内容 |
|---|---|
| `crawler/` | 采集、解析、分类、实体匹配、去重、上映补全、冲突选择、建库、血缘、校验；主入口 `run_pipeline.py`（14 步）；`archive/` 为采集阶段实验脚本 |
| `sql/` | `target_schema.sqlite.sql` / `target_schema.pg.sql`、`app_queries.sql`(35 条)、`required_queries.sql`(作业要求) |
| `warehouse/` | `export/`(导出 CSV)、`bench/`(基准与对比表)、`spark/`、`hive/`、`graph/`(Kuzu)、`neo4j/`(Cypher 模型)、`trace/` |
| `dashboard/` | 控制台服务 `server.py` + `spark_engine.py` + `console.html`；对比看板 `warehouse_compare.html` |
| `tests/` | 19 表 45 条断言与报告 `report.md` |
| `eval/` | 实体匹配评价集与指标 |
| `etl/` | PDI/Kettle 作业定义与作业说明 |
| `scripts/` | 辅助脚本（PPT 生成、环境安装等） |
| `docs/` | 报告、设计、规范、答辩材料（见下） |
| `design/` | ER 图、覆盖率报告、脚本进度总览 |
| `data/` | 原始快照（不随仓库提交）、暂存层、目标层 `target/target.db`（20.9 GB，含索引） |

---

## 文档索引

| 文档 | 用途 |
|---|---|
| `docs/主报告.md` | 项目报告（含架构、模型、合并、血缘、三存储、优化、日期语义、清理收束、技术选型等 29 章） |
| `docs/技术栈总结.md` | **技术栈总览 + 数据仓库分层建模 + 数据库选型特点/优势/依据** |
| `docs/数据存储设计说明.md` | 三存储协同、逻辑/物理模型、优化、适用性、测试 |
| `docs/查询规范.md` | 35 条查询的语义、参数、输出、口径与覆盖度；展示层说明 |
| `docs/答辩速查.md` | 一页速查（数字基线、演示流程、高频追问） |
| `docs/答辩讲稿.md` | 15 分钟逐页讲稿与现场演示 checkpoint |
| `docs/答辩PPT.pptx` | 18 页答辩 PPT（`scripts/build_ppt.py` 可重新生成） |
| `docs/文档统计与历史演进记录.md` | 文档统计（总量/阶段/状态分类）、采集/清洗/血缘/技术方案四条主线的历史变更与当前生效规则版本 |
| `docs/脚本收束与数据清理说明.md` | 作业评分项进度对照、数据清理记录、脚本收束清单 |
| `docs/交付清单.md` | 提交物对照与验收状态 |
| `docs/交付状态快照.md` | 最新数字基线（脚本生成） |
| `docs/采集收尾说明.md` | 采集最终状态与策略 |
| `warehouse/bench/基准说明.md` / `对比表.md` | 基准方法与三存储对比结果 |

---

## 当前基线（2026-12-18）

| 指标 | 数值 |
|---|---|
| 目录 ASIN / 台账 | 253,059（100%） |
| success / 合格页 | 227,322（89.8%）/ 211,813（83.7%） |
| 评论 / 用户 | 7,124,506 / 871,284 |
| 目标层 | movie 165,695 / edition 195,256 / person 80,444 / movie_person 211,110 |
| 血缘 | field_assertion 23,226,836 / field_selection 331,390 |
| 图库 | Movie 165,695 / Person 80,444 / Edition 195,256；ACTED 140,577 / DIRECTED 69,384 / VERSION_OF 195,256 |
| 校验 | verify 11 项通过；45 条断言全 PASS |
| 已知缺口 | 人物匹配评价 recall=0（待标注）、上映年仅 1.04%（需外部源）、Hive/Neo4j 集群待环境 |
