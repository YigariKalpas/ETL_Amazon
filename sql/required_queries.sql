-- ============================================================================
-- 作业要求的可执行查询集（SQLite 目标层）
--   第九部分 任务9：4 类血缘查询
--   第十部分：至少 5 个结果查询
-- 全部只读；参数用 :name 占位，由 crawler/run_required_queries.py 自动取样执行。
-- 也可手工：python crawler/db_query.py "<SQL>" --db data\target\target.db
-- ============================================================================

-- ---------------------------------------------------------------------------
-- A. 血缘查询 1：输入 movie_id + 字段名，返回最终值、候选、证据与选择理由
-- ---------------------------------------------------------------------------
-- A1 最终选择与理由
SELECT fs.entity_type, fs.entity_id, fs.field_name,
       fs.selected_assertion_id, fs.candidates, fs.status, fs.reason, fs.rule_version
FROM field_selection fs
WHERE fs.entity_type = 'movie' AND fs.entity_id = :movie_id AND fs.field_name = :field_name;

-- A2 该字段的全部候选（含未采用），带原始证据定位
SELECT fa.assertion_id, fa.raw_value, fa.normalized_value,
       fa.source_record_id, fa.locator, fa.rule_id, fa.confidence, fa.created_at
FROM field_assertion fa
WHERE fa.entity_type = 'movie' AND fa.entity_id = :movie_id AND fa.field_name = :field_name
ORDER BY fa.confidence DESC;

-- ---------------------------------------------------------------------------
-- B. 血缘查询 2：输入 ASIN 或原始评论记录 ID，返回版本、作品与匹配状态
-- ---------------------------------------------------------------------------
-- B1 按 ASIN
SELECT e.product_id, e.movie_id, m.canonical_title, m.work_type, m.status AS movie_status,
       pm.relation_type, pm.status AS link_status, pc.classification, e.snapshot_path
FROM product_edition e
JOIN movie m ON m.movie_id = e.movie_id
LEFT JOIN product_movie pm ON pm.product_id = e.product_id AND pm.movie_id = e.movie_id
LEFT JOIN product_classification pc ON pc.product_id = e.product_id
WHERE e.product_id = :asin;

-- B2 按原始评论记录（review_id 或 分片#record_index）
SELECT r.review_id, r.product_id, e.movie_id, m.canonical_title,
       r.record_index, r.part_file, r.score, r.review_time_iso
FROM review r
LEFT JOIN product_edition e ON e.product_id = r.product_id
LEFT JOIN movie m ON m.movie_id = e.movie_id
WHERE r.review_id = :review_id;

-- ---------------------------------------------------------------------------
-- C. 血缘查询 3：输入原始页面/源记录 ID，列出受影响的最终实体与字段
-- ---------------------------------------------------------------------------
SELECT fa.entity_type, fa.entity_id, fa.field_name, fa.rule_id, fa.assertion_id,
       sr.asin, sr.snapshot_path, sr.content_sha256, sr.fetched_at
FROM field_assertion fa
JOIN source_record sr ON sr.source_record_id = fa.source_record_id
WHERE fa.source_record_id = :source_record_id
ORDER BY fa.entity_type, fa.field_name;

-- ---------------------------------------------------------------------------
-- D. 血缘查询 4：输入 person_id，查询原始署名、别名归并过程与参与作品
-- ---------------------------------------------------------------------------
-- D1 别名与规范名
SELECT p.person_id, p.canonical_name, p.status, p.rule_version,
       pa.alias_raw, pa.source
FROM person p
LEFT JOIN person_alias pa ON pa.person_id = p.person_id
WHERE p.person_id = :person_id;

-- D2 参与作品与角色（含来源）
SELECT mp.movie_id, m.canonical_title, mp.role, mp.billing_order, mp.source
FROM movie_person mp
JOIN movie m ON m.movie_id = mp.movie_id
WHERE mp.person_id = :person_id
ORDER BY mp.role, mp.billing_order;

-- ---------------------------------------------------------------------------
-- E. 结果查询 1：查询作品的所有商品版本
-- ---------------------------------------------------------------------------
SELECT m.movie_id, m.canonical_title, m.edition_count,
       e.product_id, e.media_format, e.language, e.studio, e.product_release_date
FROM movie m
JOIN product_edition e ON e.movie_id = m.movie_id
WHERE m.movie_id = :movie_id
ORDER BY e.product_id;

-- ---------------------------------------------------------------------------
-- F. 结果查询 2：查询某导演的作品及来源
-- ---------------------------------------------------------------------------
SELECT p.person_id, p.canonical_name, m.movie_id, m.canonical_title,
       mp.role, mp.billing_order, mp.source
FROM person p
JOIN movie_person mp ON mp.person_id = p.person_id
JOIN movie m ON m.movie_id = mp.movie_id
WHERE p.canonical_name = :person_name AND mp.role = 'director'
ORDER BY m.canonical_title;

-- ---------------------------------------------------------------------------
-- G. 结果查询 3：查询缺失与推断的上映信息
-- ---------------------------------------------------------------------------
-- 覆盖度：已核实 year 与推断上界 year 分开统计（口径见 docs/查询规范.md §1）
SELECT rd.status, COUNT(*) AS n,
       SUM(CASE WHEN rd.value_year IS NOT NULL THEN 1 ELSE 0 END) AS with_release_year,
       SUM(CASE WHEN rd.inferred_bound_year IS NOT NULL THEN 1 ELSE 0 END) AS with_inferred_bound,
       MIN(rd.value_year) AS min_year, MAX(rd.value_year) AS max_year
FROM release_date rd
GROUP BY rd.status;

SELECT rd.movie_id, m.canonical_title, rd.status, rd.precision,
       rd.value_date, rd.value_year, rd.inferred_bound_date, rd.inferred_bound_year,
       rd.method, rd.condition, rd.confidence
FROM release_date rd
JOIN movie m ON m.movie_id = rd.movie_id
WHERE rd.status IN ('inferred','missing')
ORDER BY rd.status, rd.movie_id
LIMIT :limit;

-- ---------------------------------------------------------------------------
-- H. 结果查询 4：查询字段冲突与选择理由
-- ---------------------------------------------------------------------------
SELECT fs.entity_type, fs.entity_id, fs.field_name, fs.status, fs.reason,
       fs.candidates, fs.rule_version
FROM field_selection fs
WHERE fs.status = 'conflict'
LIMIT :limit;

SELECT qi.issue_type, COUNT(*) AS n
FROM quality_issue qi
WHERE qi.issue_type LIKE 'source_conflict%'
GROUP BY qi.issue_type;

-- ---------------------------------------------------------------------------
-- I. 结果查询 5：按产品或作品统计评论数量与评分
--   口径：review 表为已去重后的逻辑评论（D1/D2 已归并，D3 仅标记不删除）；
--         合集评论归商品自身，不复制给作品；因此作品级统计按 product_edition 归并。
-- ---------------------------------------------------------------------------
-- I1 按作品
SELECT e.movie_id, m.canonical_title, COUNT(r.review_id) AS review_n,
       ROUND(AVG(r.score), 3) AS avg_score,
       SUM(CASE WHEN r.score >= 4 THEN 1 ELSE 0 END) AS high_score_n
FROM review r
JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
GROUP BY e.movie_id
ORDER BY review_n DESC
LIMIT :limit;

-- I2 按商品
SELECT r.product_id, COUNT(*) AS review_n, ROUND(AVG(r.score), 3) AS avg_score
FROM review r
GROUP BY r.product_id
ORDER BY review_n DESC
LIMIT :limit;
