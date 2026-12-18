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
| Q01 | 按年统计电影数 | 33 | - | 84 |
| Q04 | 版本数 | 379 | 1,491 | 193 |
| Q05 | 按导演统计 | 1,676 | 1,119 | 59 |
| Q06 | 按演员统计 | 1,326 | 1,524 | 102 |
| Q07 | 演员-导演合作 | 1,907 | 2,162 | 181 |
| Q08 | 按分类统计 | 145 | - | 29 |
| Q09 | 评分≥3 电影数 | 39,853 | 1,412 | 未测 |
| Q10 | 高评分 Top 电影 | 44,748 | 4,729 | 未测 |
| G11 | 演员-演员合作网络 | - | - | 275 |

优化前后：Q09 28.2x、Q10 9.5x、Q05 1.5x；Q06/Q07/Q04 因分组计划变化略有退化（索引并非越多越好）。
口径：2026-12-09 重建后重测，SQLite 基线含管线自建 4 个基础索引。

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
| 查询控制台 | dashboard/server.py + spark_engine.py + console.html | 页面内执行 SQLite / 图 Cypher / Spark SQL（实时执行，按需启动会话），返回耗时并画图 |
## 11. 2026-12-09 增补（人名清洗重建 / Q07 口径修正 / 控制台重做）

**问题**：Q07（演员-导演合作）结果中 actor 与 director 大量同名，不符合常理。

**根因**：
1. 查询缺少自连接排除条件，同一人既当 actor 又当 director 的记录被算成“合作”；
2. 人名抽取把占位名（Various 1,759、n/a 981）与机构名（Sinister Cinema 236、Standard Deviants 114、Cerebellum Corporation 等）当成人物入库；
3. 单 token 碎片名（如 Robert、Trigger）把不同影片串到同一个 person 上。

**修复**：
1. `sql/app_queries.sql` E1、`dashboard/server.py` Q07 均加入 `md.person_id <> ma.person_id`；
2. 新增 `crawler/name_filters.py`（占位名/机构词/品牌黑名单/单词名白名单），`parse_product_page` 与 `person_entities` 统一调用；
3. 从 step 12 重建目标层：`person` 89,588→80,477、`movie_person` 257,874→211,541，占位名与机构名归零；
4. 同步重建图库与基准：Movie 165,695 / Person 80,477 / Edition 195,256，ACTED_IN 140,788 / DIRECTED 69,604 / VERSION_OF 195,256。

**修复后 Q07 Top（SQLite 与 Cypher 完全一致）**：

| actor | director | 合作部数 |
|---|---|---|
| Roy Rogers | Joseph Kane | 54 |
| Oliver Hardy | Stan Laurel | 50 |
| Masako Nozawa | Daisuke Nishio | 46 |
| Roy Rogers | William Witney | 30 |
| Harrison Chad | Arnie Wong | 30 |

**控制台重做**：`dashboard/server.py` 改为 QUERIES 注册表（Q01/Q04–Q10/G11，SQL 与 Cypher 成对维护，缺失侧返回明确提示），
新增 `/api/health`、`/api/queries`、`/api/query?qid=&engine=sqlite|graph|spark`；
`dashboard/console.html` 重写为：查询下拉 + 三引擎按钮 + 三存储对比 + 错误横幅 + 耗时条形图 + 结果表（最多 20 行）。
SQLite 只读连接并重试 3 次（busy_timeout 180s），图引擎每次请求新建 Kuzu 连接，Spark 由 `dashboard/spark_engine.py` 按需启动会话后实时执行。

启动：`.venv\Scripts\python.exe dashboard\server.py`，访问 http://127.0.0.1:8765/

**基准重测**（详见 `warehouse/bench/基准说明.md`）：Q07 由图 181ms 对 SQLite 1,907ms；Q09/Q10 索引后 1,412/4,729ms。

**环境修复**：Spark 启动报 `UnsatisfiedLinkError: NativeIO$Windows.access0`。Spark 会覆盖 `java.library.path`，
仅设 HADOOP_HOME/PATH 无效；将 `hadoop.dll`、`winutils.exe` 复制到 JDK `bin` 目录后正常（local[2] 全量基准 10 条查询通过）。
### 11.1 时间维度与查询规范（2026-12-09 追加）

**问题**：按年/年月/季度的查询行数过少（A2/A3 只有 1 行），与“按时间维度分析”的验收要求不符。

**根因**：`crawler/release_dates.py` 算出了最早评论时间却没写进 `value_date/value_year`，只写空串且精度标成 `day`；
同时把“最早评论时间”当上映日期语义使用，违反作业 §七 任务6。

**修复**：
1. `release_date` 增加 `inferred_bound_date` / `inferred_bound_year`，推断值只入上界列，`value_*` 保持 NULL；
2. `product_edition` 增加 `product_release_iso` / `product_release_year`（由页面发售日文本解析，原文本保留），支撑年月/季度/周几聚合；
3. `run_pipeline.py` 中 `_run_steps` 被重复定义，导致管线创建锁后立即返回 0（静默不执行），已删除重复定义；
4. 重建目标层（`--from 12`）→ 图库 → 全量基准 → 应用查询 → 表级测试（45 条断言全 PASS）。

**效果**：A2 101 行、A3 609 行、A4 270 行、A5 7 行、A6 16 行；Q02/Q03 从 1/0 行恢复为 609/270 行。

**查询规范**：新增 `docs/查询规范.md`，定义 A（时间）/B–H（常规）/R（作业 §10 五个结果查询）/L（作业 §9 四类血缘查询）四组共 33 条查询，
### 11.2 查询优化与覆盖扩展（2026-12-11）

**优化（按根因）**：

| 症状 | 根因 | 处理 | 效果 |
|---|---|---|---|
| 血缘 L2/L4 21–23 s | field_assertion 2,322 万行只有主键索引 | `ix_fa_entity`、`ix_fa_source` | 1–2 ms |
| R5 125 s | 现场聚合 712 万评论 | 预计算 `movie_rating`（dedup 口径） | 0 ms |
| 评论趋势 27.9 s | `substr(iso,1,4)` 无法走索引 | 新增 `review.review_year` + 覆盖索引 | 678 ms |
| 评分分布 29.5 s | 无 score 索引 | `ix_review_score` | 522 ms |
| Q09/Q10 63/56 s | 缺 `review(product_id,score)` | 补索引 + ANALYZE | 51.6× / 13.6× |

**覆盖扩展**：查询规范从 33 条扩到 35 条（A8 十年、A9 评论趋势、A10 发售年×分类、A11 年份覆盖度、
F2 载体语言、G3 评分分布、G4 helpfulness 分布、H2 分类内 Top3 窗口查询、R6 字段覆盖率、R7 冲突分布），
控制台新增 Q14–Q22；数据层新增 `movie_rating`、`review.review_year`、`product_release_iso/year`、
`inferred_bound_*`，使时间维度从“1 行”扩展到 609 个月/270 个季度/13 个十年。

**重建校验**：目标层 `--from 12` 重建（17.26 GB，verify 11/11 通过），表级 45 条断言全 PASS。
写明语义、参数、输出、口径、覆盖度与执行方式；`sql/app_queries.sql`、`sql/required_queries.sql` 与 `dashboard/server.py` 同步扩充
（控制台新增 Q02/Q03/Q11/Q12/Q13/R5/L1）。
### 11.3 控制台交互与年份口径说明（2026-12-18）

- 切换查询时清空上一轮结果：表格、摘要、数据小图、耗时对比条、错误横幅、筛选框全部重置，
  并让在途请求失效（REQ_SEQ++），避免旧查询结果残留造成误读。
- 年份统计（Q01/A1）偏少的说明写入 `docs/查询规范.md §1.1`：数据库未损坏，已识别作品 165,695 部，
  但 `movie.release_year` 只能来自标题年份证据（覆盖 1,730 部 / 1.04%）；`release_date.value_year` 为 0（未接外部源），
  最早评论时间只入 `inferred_bound_*`，商品发售日只作 edition 维度（125,469 条 / 101 年）。
- 修复 `movie_entities.YEAR_RE` 不识别 `( 1990 )` 带空格写法的问题（补回 5 部作品年份），
  并同步更新 staging entities 与目标库，重新生成交付状态快照。
