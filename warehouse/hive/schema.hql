-- Hive 兼容 DDL（Spark SQL 可直接执行；迁移到集群 Hive 时只改 LOCATION）
CREATE DATABASE IF NOT EXISTS amazon_dw;
USE amazon_dw;

-- 作品（电影/TV 等），星型模型的维度
CREATE EXTERNAL TABLE IF NOT EXISTS movie (
  movie_id      STRING,
  canonical_title STRING,
  norm_title    STRING,
  work_type     STRING,
  release_year  INT,
  status        STRING,
  edition_count INT
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/movie';

-- 版本（商品页），事实的载体
CREATE EXTERNAL TABLE IF NOT EXISTS product_edition (
  product_id   STRING,
  movie_id     STRING,
  media_format STRING,
  language     STRING,
  discs        STRING,
  studio       STRING,
  product_release_date STRING,
  classification STRING,
  breadcrumb_top STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/product_edition';

-- 人员维度
CREATE EXTERNAL TABLE IF NOT EXISTS person (
  person_id STRING, canonical_name STRING, status STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/person';

-- 演职员关系
CREATE EXTERNAL TABLE IF NOT EXISTS movie_person (
  movie_id STRING, person_id STRING, role STRING, billing_order INT, source STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/movie_person';

-- 评论事实表：按年分区（优化点 1）
CREATE EXTERNAL TABLE IF NOT EXISTS review (
  review_id STRING,
  product_id STRING,
  reviewer_id STRING,
  score DOUBLE,
  review_time_epoch BIGINT,
  review_time_iso STRING,
  helpful_num INT,
  helpful_den INT,
  summary_len INT,
  text_len INT,
  record_index INT,
  part_file STRING
)
PARTITIONED BY (year INT)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/review';

-- 分类
CREATE EXTERNAL TABLE IF NOT EXISTS product_classification (
  product_id STRING, classification STRING, labels STRING,
  review_required STRING, rule_id STRING, strength STRING, collection_status STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'warehouse/data/product_classification';

-- 优化版：列式 + 压缩（生产用，需先 CTAS）
-- CREATE TABLE review_orc STORED AS ORC TBLPROPERTIES ('orc.compress'='ZLIB')
-- AS SELECT * FROM review;
