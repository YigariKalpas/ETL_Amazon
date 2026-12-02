# 三存储数据仓库（关系型 / 分布式文件型 / 图数据库）

本目录是新作业要求里“分布式文件型数仓 + 图数据库 + 性能对比”的落地位置。
关系型数仓仍沿用 `data/target/target.db`（SQLite，可切 PostgreSQL）。

## 1. 选型与环境

| 层 | 选型 | 本地部署方式 | 说明 |
|---|---|---|---|
| 关系型 | SQLite（默认）/ PostgreSQL | 已有 | 交付口径的数据源 |
| 分布式文件型 | **Apache Spark 3.5 (local) + Hive Metastore (Derby)** | `pip install pyspark==3.5.10` + 便携 JDK 17 | 表结构与 Hive DDL 兼容，可无缝迁到集群 Hive |
| 图数据库 | **Neo4j Community 5.x** | 便携 zip + JDK 17 | 节点/关系模型见 `neo4j/` |
| 计算框架 | Spark SQL | 同上 | 统一跑同一组查询做耗时对比 |

> JDK：Spark 3.5 / Neo4j 5 要求 Java 17；本机已有 JDK 25，但兼容性差，因此单独准备便携 JDK 17（`environment/jdk17`），通过 `JAVA_HOME` 指向它，不影响全局。

## 2. 目录

```
warehouse/
  export/export_warehouse.py   # 从 target.db 导出 CSV（含 review 按年分区）
  hive/schema.hql              # Hive 建库建表（分区表 + ORC 版本）
  hive/load.hql                # 装载 + ANALYZE
  neo4j/schema.cypher          # 约束/索引
  neo4j/import.cypher          # LOAD CSV 导入节点与关系
  spark/bench.py               # 同一组查询在 Spark SQL 上计时
  bench/results.csv            # 三存储耗时结果（运行后生成）
```

## 3. 使用顺序

1. `python warehouse/export/export_warehouse.py` 导出 CSV；
2. `spark-sql -f warehouse/hive/schema.hql`（或 bench.py 内建表）；
3. `cypher-shell -f warehouse/neo4j/schema.cypher` → `import.cypher`；
4. `python warehouse/spark/bench.py` 跑 Spark SQL 查询并记录耗时；
5. 关系型/图数据库耗时由 `dashboard/` 与 `bench` 汇总进 `bench/results.csv`。

## 4. 优化点（初版）

- **Hive**：review 按 `year` 分区 + 列式存储（ORC/Parquet）+ 压缩；movie 按 release_year 分区；大表 join 前过滤分区；`ANALYZE TABLE` 收集统计信息。
- **Neo4j**：`Movie.movie_id`/`Person.person_id` 唯一约束 + 名称索引；关系只建必要方向；多跳查询用 `MATCH (a)-[:ACTED_IN]->()<-[:ACTED_IN]-(b)` 并在中间节点加标签限定，避免全图扫描。
- **Spark**：`spark.sql.shuffle.partitions` 调小（本地）、广播小表（movie/person）、避免 `SELECT *`。
