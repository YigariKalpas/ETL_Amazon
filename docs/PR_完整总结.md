# PR：Amazon 电影数据仓库 —— 采集收尾、三存储建模与基准

> 本 PR 汇总此前全部阶段性工作（采集、ETL、目标层、数据治理、三存储、看板），
> 并给出接口与组件的使用方式，便于团队其他成员接手与继续完善。

## 1. 项目概览

数据来源：Stanford web-Movies 文本 + Amazon 商品页；目标是建立关系型 + 分布式文件型 + 图数据库三套存储，
完成数据治理、查询统计与性能对比，并输出 ETL 脚本、存储设计、测试用例、报告与答辩材料。

## 2. 当前状态（关键指标）

| 指标 | 数值 |
|---|---|
| 目录 ASIN 数 | 253,059 |
| 台账覆盖 | 100.0% |
| 采集 success | 227,322（89.8%） |
| 合格商品页（≥500 KB） | 211,813（83.7%） |
| not_found（确认不存在） | 24,103（9.5%） |
| 未采到（重试耗尽） | 1,634（0.6%） |
| 目标层 target.db | 17.24 GB |
| review | 7,124,506 |
| movie / product_edition | 165,695 / 195,256 |
| field_assertion（血缘） | 23,226,585 |
| 校验 | 11 项约束全部通过 |

## 3. 架构与数据流

```
Amazon 商品页 ──爬虫(多出口/短轮换IP)──> data/raw/pages/<bucket>/<ASIN>.html.gz
                                    └──> data/crawler/products.sqlite（台账/状态/重试计数）

台账 + 快照 ──run_pipeline.py（14 步）──> data/staging/**（JSON/CSV 中间层）
                                    └──> data/target/target.db（19 表，星型+规范混合，字段级血缘）

target.db ──export_warehouse.py──> warehouse/data/*.csv
          ├── Hive DDL + Spark SQL（分布式）
          ├── Neo4j Cypher 模型（图，本地 Kuzu 执行）
          └── SQLite/PG（关系型，含索引优化实验）

bench/*.csv ──build_dashboard.py──> dashboard/warehouse_compare.html（表格 + 柱状图）
```

## 4. 核心接口与用法

### 4.1 采集与调度

| 脚本 | 说明 | 关键参数 |
|---|---|---|
| crawler/duty_burst.py | 多出口短轮调度（当前主力） | --ports 7901,7902,7903,7904 --on-min 20 --rotate-min 7 --concurrency 4 --rate 1.5 --max-tries 6 |
| crawler/run_duty_supervised.py | 守护进程（异常自动重启） | 无参默认即上述配置 |
| crawler/crawl_middleware_async.py | 单出口异步爬虫 | --clash-proxy http://127.0.0.1:790X --clash-group 出口N --tag <批次> --pending-only |
| crawler/reset_invalid_snapshots.py | 判废快照并重置状态 | --apply（不加则只统计） |
| data/staging/duty.stop | 停止标记 | 写入即暂停；删除后重启守护 |

采集状态机：`success` / `not_found` / `validation_page` / `restricted` / `truncated` / `parse_failed` / `http_error` / `not_collected`；
`try_count` 为累计尝试次数，达到 `--max-tries` 自动退出待采队列。

### 4.2 全量管线

```
python crawler/run_pipeline.py --force --skip-pg        # 全量 14 步
python crawler/run_pipeline.py --from 9 --skip-pg       # 从第 9 步续跑
```

步骤：parse → classify → entities → persons → extract → target0 → lineage → target1 → release → conflicts → dedup → target2 → pg(可跳) → verify。
`pipeline.lock` 保证单实例；`--force` 忽略缓存；`--skip-pg` 不同步 PostgreSQL。

### 4.3 目标层与校验

| 命令 | 作用 |
|---|---|
| python crawler/verify_target_db.py | 11 项约束校验（外键/取值/一致性/血缘覆盖） |
| python crawler/db_query.py "<SQL>" --db data/target/target.db | 临时查询 |
| python crawler/run_required_queries.py | 执行 sql/required_queries.sql 的标准查询集 |
| python crawler/coverage_report.py / status_report.py | 覆盖率与状态报告 |

### 4.4 三存储

```
python warehouse/export/export_warehouse.py     # 导出 CSV（评论按年分区）
python warehouse/bench/bench_sql.py             # 关系型基线
python warehouse/bench/bench_sql_opt.py         # 建 6 个索引 + ANALYZE 后重跑
python warehouse/graph/build_graph.py           # 建图（Kuzu；Cypher 与 Neo4j 一致）
python warehouse/graph/bench_graph.py           # Cypher 基准
python warehouse/bench/merge_results.py         # 合并三份结果
python warehouse/bench/build_dashboard.py       # 生成 dashboard/warehouse_compare.html
```

环境变量（Spark）：`JAVA_HOME=environment/jdk17/jdk-17.0.2`、`SPARK_HOME=environment/spark-3.5.3-bin-hadoop3`、`SPARK_LOCAL_IP=127.0.0.1`。

## 5. 三存储基准结果（毫秒）

| 查询 | 说明 | SQLite | SQLite+索引 | 图(Cypher) |
|---|---|---|---|---|
| Q01 | 按年统计电影数 | 108 | - | 39 |
| Q04 | 版本数 | 830 | 1,309 | 182 |
| Q05 | 按导演统计 | 3,983 | 1,291 | 38 |
| Q06 | 按演员统计 | 3,299 | 1,841 | 109 |
| Q07 | 演员-导演合作 | 4,549 | 2,603 | 222 |
| Q08 | 按分类统计 | 184 | - | 187 |
| Q09 | 评分≥3 电影数 | 193,124 | 1,352 | 未测 |
| Q10 | 高评分 Top 电影 | 214,021 | 5,163 | 未测 |
| G11 | 演员-演员合作网络 | - | - | 412 |

优化前后：Q09 142.8x、Q10 41.5x、Q05 3.1x、Q06 1.8x、Q07 1.7x；Q04 退化（索引导致分组代价上升）。

## 6. 数据治理

- 质量规则：score 1..5、helpful_num ≤ helpful_den、work_type 枚举、分类强度、合并判定（auto/review/reject）。
- 校验：verify_target_db 11 项；管线失败即中止并输出报告。
- 血缘：field_assertion（23.2M）记录 locator（快照 sha256 + JSON 路径 / 分片#记录号）与 rule_id；
  field_selection 记录最终值与选择理由，可回答“这个字段从哪来、为什么选它”。
- 复核：review_mapping/merge_decision 保留人工复核入口（review 状态）。

## 7. 复现步骤（新成员上手）

1. 安装 Python 依赖：`.venv\Scripts\pip install -r requirements.txt`（如无 requirements 则按 crawler/README 安装）。
2. 准备 mihomo 多出口（`crawler/gen_exit_listeners.py` 生成配置，监听 7901-7904）。
3. 采集：`python crawler/run_duty_supervised.py`（或先写 duty.stop 只跑管线）。
4. 管线：`python crawler/run_pipeline.py --force --skip-pg`。
5. 校验：`python crawler/verify_target_db.py`，应输出“结果: 全部通过”。
6. 三存储：按 4.4 依次执行，最后打开 `dashboard/warehouse_compare.html`。

## 8. 已知限制

- Spark：本机无 winutils 且沙箱禁止 Python worker IPC，pyspark 基准无法本地完成；集群可用 warehouse/hive/schema.hql + warehouse/spark/bench.py。
- Neo4j：官方/镜像下载均 403，本地以 Kuzu 执行同一套 Cypher；接真实 Neo4j 时执行 warehouse/neo4j/*.cypher。
- 上映日期精度：多数仅有年份，按“年月/季度”统计样本极少（Q02/Q03）。
- 实体归并：哈利波特等版本/语言后缀差异导致部分作品未合并（如第一部拆成 15 个 movie），已列入数据质量待改进项。

## 9. 后续计划

1. 表级 test case（19 表断言 + 执行报告）；
2. 项目报告补充三存储适用性、优化前后、数据质量、血缘场景章节；
3. 答辩 PPT（组员与分工）；
4. 有条件时在集群补测 Spark 基准。

## 10. 2026-12-08 增补（测试用例 / 查询程序 / 设计说明 / PPT / 控制台）

| 交付物 | 路径 | 说明 |
|---|---|---|
| 表级测试用例 | tests/test_tables.py、tests/report.md | 19 表 40 条断言全部 PASS，1 条 INFO 记录口径差异 |
| 8 类查询程序 | sql/app_queries.sql、warehouse/bench/run_app_queries.py | 13 条查询，结果与耗时写入 results_app.csv |
| 存储设计说明 | docs/数据存储设计说明.md | 三存储协同、逻辑/物理模型、优化、适用性、测试 |
| 主报告增补 | docs/主报告.md（21–25 章） | 三存储、性能对比、治理/血缘、测试、查询程序 |
| 答辩 PPT | docs/答辩PPT.pptx（14 页） | 架构、模型、基准、优化、治理、分工 |
| 查询控制台 | dashboard/server.py + console.html | 页面内执行 SQLite/图 Cypher（Spark 取预跑），返回耗时并画图 |
