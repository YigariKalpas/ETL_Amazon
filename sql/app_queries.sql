-- ============================================================================
-- 数据应用查询集（目标层 target.db / SQLite）
--   A 时间维度（上映年 / 商品发售年、年月、季度、周几 / 推断上界年 / 覆盖与缺失）
--   B-G 常见统计（版本、导演、演员、合作关系、类型、评分）
--   H 组合筛选
--   R 作业 §10 要求的 5 个结果查询（参数用 :name，由脚本自动取样）
--   L 作业 §9 要求的 4 类字段级血缘查询
-- 规范说明见 docs/查询规范.md；参数一律用 :name 占位，传 NULL 表示不过滤。
-- ============================================================================

-- A1 按上映年：XX 年有多少作品（仅统计已核实/标题年，不含推断）
SELECT release_year AS year, COUNT(*) AS movies
FROM movie WHERE release_year IS NOT NULL GROUP BY release_year ORDER BY year;

-- A2 按商品发售年：XX 年有多少商品版本（edition 维度，非上映年）
SELECT product_release_year AS year, COUNT(*) AS editions
FROM product_edition WHERE product_release_year IS NOT NULL
GROUP BY product_release_year ORDER BY year;

-- A3 按商品发售年月：XX 年 XX 月有多少商品版本
SELECT substr(product_release_iso,1,7) AS ym, COUNT(*) AS editions
FROM product_edition WHERE product_release_iso IS NOT NULL
GROUP BY ym ORDER BY ym;

-- A4 按商品发售季度：XX 年 XX 季度有多少商品版本
SELECT CAST(substr(product_release_iso,1,4) AS INTEGER) AS y,
       (CAST(substr(product_release_iso,6,2) AS INTEGER)+2)/3 AS q,
       COUNT(*) AS editions
FROM product_edition WHERE product_release_iso IS NOT NULL
GROUP BY y, q ORDER BY y, q;

-- A5 按周几：商品在周几发售最多（0=周日）
SELECT CAST(strftime('%w', product_release_iso) AS INTEGER) AS weekday,
       CASE CAST(strftime('%w', product_release_iso) AS INTEGER)
            WHEN 0 THEN '周日' WHEN 1 THEN '周一' WHEN 2 THEN '周二' WHEN 3 THEN '周三'
            WHEN 4 THEN '周四' WHEN 5 THEN '周五' ELSE '周六' END AS weekday_name,
       COUNT(*) AS editions
FROM product_edition WHERE product_release_iso IS NOT NULL
GROUP BY weekday ORDER BY weekday;

-- A6 按推断上界年：上映不晚于该年（status=inferred，仅作上界，不代表真实上映年）
SELECT inferred_bound_year AS bound_year, COUNT(*) AS movies
FROM release_date WHERE status = 'inferred' AND inferred_bound_year IS NOT NULL
GROUP BY inferred_bound_year ORDER BY bound_year;

-- A7 上映信息覆盖与缺失：已核实 / 推断 / 缺失的数量与年份覆盖
SELECT status,
       COUNT(*) AS movies,
       SUM(CASE WHEN value_year IS NOT NULL THEN 1 ELSE 0 END)  AS with_release_year,
       SUM(CASE WHEN inferred_bound_year IS NOT NULL THEN 1 ELSE 0 END) AS with_inferred_bound,
       MIN(value_year) AS min_year, MAX(value_year) AS max_year
FROM release_date GROUP BY status ORDER BY status;

-- B1 片名：XX 作品共有多少商品版本
SELECT COUNT(DISTINCT e.product_id) AS editions
FROM movie m JOIN product_edition e ON e.movie_id = m.movie_id
WHERE m.canonical_title = :title;

-- C1 导演：XX 导演共有多少作品
SELECT p.canonical_name AS director, COUNT(DISTINCT mp.movie_id) AS movies
FROM movie_person mp JOIN person p ON p.person_id = mp.person_id
WHERE mp.role = 'director' AND (:name IS NULL OR p.canonical_name = :name)
GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20;

-- D1 演员：XX 演员主演/参演多少作品
SELECT p.canonical_name AS actor, COUNT(DISTINCT mp.movie_id) AS movies
FROM movie_person mp JOIN person p ON p.person_id = mp.person_id
WHERE mp.role = 'actor' AND (:name IS NULL OR p.canonical_name = :name)
GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20;

-- E1 关系：经常合作的演员与导演（排除自导自演同一人 + 占位名）
SELECT a.canonical_name AS actor, d.canonical_name AS director, COUNT(DISTINCT ma.movie_id) AS together
FROM movie_person ma
JOIN movie_person md ON md.movie_id = ma.movie_id AND md.person_id <> ma.person_id
JOIN person a ON a.person_id = ma.person_id AND ma.role = 'actor'
JOIN person d ON d.person_id = md.person_id AND md.role = 'director'
WHERE a.canonical_name NOT IN ('Various','n/a','None','Multi','Jr.','Unknown')
  AND d.canonical_name NOT IN ('Various','n/a','None','Multi','Jr.','Unknown')
GROUP BY a.canonical_name, d.canonical_name ORDER BY together DESC LIMIT 20;

-- F1 类型：每种分类有多少商品版本
SELECT classification AS genre, COUNT(*) AS n
FROM product_classification WHERE classification IS NOT NULL
GROUP BY classification ORDER BY n DESC;

-- G1 评价：评分 3 分以上的作品数
SELECT COUNT(DISTINCT e.movie_id) AS movies_ge3
FROM review r JOIN product_edition e ON e.product_id = r.product_id
WHERE r.score >= 3;

-- G2 评价：高评分作品 Top（评论数>=20 且均分>=4）
SELECT m.canonical_title, ROUND(AVG(r.score),2) AS avg_score, COUNT(*) AS reviews
FROM review r JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
GROUP BY m.canonical_title HAVING COUNT(*) >= 20 AND AVG(r.score) >= 4
ORDER BY reviews DESC LIMIT 20;

-- H1 组合：某类型 + 某上映年，评论最多的作品
SELECT m.canonical_title, COUNT(*) AS reviews
FROM review r JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
JOIN product_classification pc ON pc.product_id = e.product_id
WHERE (:genre IS NULL OR pc.classification = :genre)
  AND (:year IS NULL OR m.release_year = :year)
GROUP BY m.canonical_title ORDER BY reviews DESC LIMIT 20;

-- R1 结果查询1：作品的所有商品版本（版本=结构化字段组合，不是自由文本）
SELECT e.product_id, e.media_format, e.language, e.discs, e.studio,
       e.product_release_date, e.classification, e.snapshot_path
FROM product_edition e WHERE e.movie_id = :movie_id ORDER BY e.product_id;

-- R2 结果查询2：某导演的作品及来源
SELECT m.movie_id, m.canonical_title, m.work_type, m.release_year,
       mp.role, mp.billing_order, mp.source
FROM person p
JOIN movie_person mp ON mp.person_id = p.person_id
JOIN movie m ON m.movie_id = mp.movie_id
WHERE p.canonical_name = :person_name AND mp.role = 'director'
ORDER BY m.canonical_title;

-- R3 结果查询3：缺失与推断的上映信息（含条件与置信度，可人工复核）
SELECT rd.movie_id, m.canonical_title, rd.status, rd.precision,
       rd.value_date, rd.value_year, rd.inferred_bound_date, rd.inferred_bound_year,
       rd.method, rd.condition, rd.confidence
FROM release_date rd JOIN movie m ON m.movie_id = rd.movie_id
WHERE rd.status IN ('inferred','missing')
ORDER BY rd.status, rd.movie_id LIMIT :limit;

-- R4 结果查询4：字段冲突与选择理由
SELECT fs.entity_type, fs.entity_id, fs.field_name, fs.status, fs.reason,
       fs.candidates, fs.selected_assertion_id, fs.rule_version
FROM field_selection fs WHERE fs.status = 'conflict' LIMIT :limit;

-- R5 结果查询5：按作品统计评论数量与评分
-- 口径：review 为已去重逻辑评论；合集评论归商品自身，不复制给每个成员作品；
--       作品级评分按 product_edition 归并后的全部评论计算，不按版本重复计权。
SELECT e.movie_id, m.canonical_title, COUNT(r.review_id) AS review_n,
       ROUND(AVG(r.score), 3) AS avg_score,
       SUM(CASE WHEN r.score >= 4 THEN 1 ELSE 0 END) AS high_score_n
FROM review r
JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
GROUP BY e.movie_id ORDER BY review_n DESC LIMIT :limit;

-- L1 血缘1：输入 movie_id + 字段名，返回最终值、候选与选择理由
SELECT fs.entity_type, fs.entity_id, fs.field_name, fs.status, fs.reason,
       fs.selected_assertion_id, fs.candidates, fs.rule_version,
       fa.raw_value, fa.normalized_value, fa.source_record_id, fa.locator, fa.rule_id
FROM field_selection fs
LEFT JOIN field_assertion fa ON fa.assertion_id = fs.selected_assertion_id
WHERE fs.entity_type = 'movie' AND fs.entity_id = :movie_id AND fs.field_name = :field_name;

-- L2 血缘1b：同一字段的全部候选（含未采用）
SELECT fa.assertion_id, fa.raw_value, fa.normalized_value, fa.source_record_id,
       fa.locator, fa.rule_id, fa.confidence, fa.created_at
FROM field_assertion fa
WHERE fa.entity_type = 'movie' AND fa.entity_id = :movie_id AND fa.field_name = :field_name
ORDER BY fa.confidence DESC;

-- L3 血缘2：输入 ASIN，返回版本、作品与匹配状态
SELECT e.product_id, e.movie_id, m.canonical_title, m.work_type,
       pm.relation_type, pm.status AS link_status, pc.classification, e.snapshot_path
FROM product_edition e
JOIN movie m ON m.movie_id = e.movie_id
LEFT JOIN product_movie pm ON pm.product_id = e.product_id AND pm.movie_id = e.movie_id
LEFT JOIN product_classification pc ON pc.product_id = e.product_id
WHERE e.product_id = :asin;

-- L4 血缘3：输入源记录 ID，列出受影响的最终实体与字段
SELECT fa.entity_type, fa.entity_id, fa.field_name, fa.rule_id, fa.assertion_id,
       sr.asin, sr.snapshot_path, sr.content_sha256, sr.fetched_at
FROM field_assertion fa
JOIN source_record sr ON sr.source_record_id = fa.source_record_id
WHERE fa.source_record_id = :source_record_id
ORDER BY fa.entity_type, fa.field_name LIMIT :limit;

-- L5 血缘4：输入 person_id，返回原始署名、别名归并与参与作品
SELECT p.person_id, p.canonical_name, pa.alias_raw, pa.source,
       mp.movie_id, m.canonical_title, mp.role, mp.billing_order, mp.source AS credit_source
FROM person p
LEFT JOIN person_alias pa ON pa.person_id = p.person_id
LEFT JOIN movie_person mp ON mp.person_id = p.person_id
LEFT JOIN movie m ON m.movie_id = mp.movie_id
WHERE p.person_id = :person_id
ORDER BY mp.role, mp.billing_order LIMIT :limit;
