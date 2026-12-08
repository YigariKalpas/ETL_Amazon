-- ============================================================================
-- 数据应用：8 类常见查询（占总查询 80%）
-- 目标层 target.db（SQLite）；参数用 :name，传 NULL 表示不过滤
-- ============================================================================

-- A1 按年：XX 年有多少电影
SELECT release_year AS year, COUNT(*) AS movies
FROM movie WHERE release_year IS NOT NULL GROUP BY release_year ORDER BY year;

-- A2 按年月：XX 年 XX 月有多少电影（仅日/月精度）
SELECT substr(value_date,1,7) AS ym, COUNT(*) AS movies
FROM release_date WHERE value_date IS NOT NULL GROUP BY 1 ORDER BY ym;

-- A3 按季度：XX 年 XX 季度有多少电影
SELECT value_year AS y, (CAST(substr(value_date,6,2) AS INTEGER)+2)/3 AS q, COUNT(*) AS movies
FROM release_date WHERE value_date IS NOT NULL GROUP BY value_year, q ORDER BY y, q;

-- A4 按周几：周二新增多少电影（0=周日）
SELECT CAST(strftime('%w', value_date) AS INTEGER) AS weekday, COUNT(*) AS movies
FROM release_date WHERE value_date IS NOT NULL GROUP BY weekday ORDER BY weekday;

-- B1 片名：XX 电影共有多少版本
SELECT COUNT(DISTINCT e.product_id) AS editions
FROM movie m JOIN product_edition e ON e.movie_id = m.movie_id
WHERE m.canonical_title = :title;

-- C1 导演：XX 导演共有多少电影
SELECT p.canonical_name AS director, COUNT(DISTINCT mp.movie_id) AS movies
FROM movie_person mp JOIN person p ON p.person_id = mp.person_id
WHERE mp.role = 'director' AND (:name IS NULL OR p.canonical_name = :name)
GROUP BY p.canonical_name ORDER BY movies DESC LIMIT 20;

-- D1 演员：XX 演员主演/参演多少电影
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

-- F1 类型：每种类型有多少版本
SELECT classification AS genre, COUNT(*) AS n
FROM product_classification WHERE classification IS NOT NULL
GROUP BY classification ORDER BY n DESC;

-- G1 评价：评分 3 分以上的电影数
SELECT COUNT(DISTINCT e.movie_id) AS movies_ge3
FROM review r JOIN product_edition e ON e.product_id = r.product_id
WHERE r.score >= 3;

-- G2 评价：高评分电影 Top（评论数>=20 且均分>=4）
SELECT m.canonical_title, ROUND(AVG(r.score),2) AS avg_score, COUNT(*) AS reviews
FROM review r JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
GROUP BY m.canonical_title HAVING COUNT(*) >= 20 AND AVG(r.score) >= 4
ORDER BY reviews DESC LIMIT 20;

-- H1 组合：某类型 + 某年，评论最多的电影
SELECT m.canonical_title, COUNT(*) AS reviews
FROM review r JOIN product_edition e ON e.product_id = r.product_id
JOIN movie m ON m.movie_id = e.movie_id
JOIN product_classification pc ON pc.product_id = e.product_id
WHERE (:genre IS NULL OR pc.classification = :genre)
  AND (:year IS NULL OR m.release_year = :year)
GROUP BY m.canonical_title ORDER BY reviews DESC LIMIT 20;
