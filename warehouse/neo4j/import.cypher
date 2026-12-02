// 需把 warehouse/data 映射为 Neo4j import 目录（或改用绝对 file:/// 路径）
// 0) 清空（首次导入可跳过）
// MATCH (n) DETACH DELETE n;

// 1) Movie 节点
LOAD CSV WITH HEADERS FROM 'file:///movie.csv' AS row
MERGE (m:Movie {movie_id: row.movie_id})
SET m.title = row.canonical_title,
    m.norm_title = row.norm_title,
    m.work_type = row.work_type,
    m.release_year = toInteger(row.release_year),
    m.edition_count = toInteger(row.edition_count);

// 2) Person 节点
LOAD CSV WITH HEADERS FROM 'file:///person.csv' AS row
MERGE (p:Person {person_id: row.person_id})
SET p.name = row.canonical_name;

// 3) Edition 节点 + 版本关系
LOAD CSV WITH HEADERS FROM 'file:///product_edition.csv' AS row
MATCH (m:Movie {movie_id: row.movie_id})
MERGE (e:Edition {product_id: row.product_id})
SET e.format = row.media_format, e.studio = row.studio, e.classification = row.classification
MERGE (e)-[:VERSION_OF]->(m);

// 4) 演职员关系
LOAD CSV WITH HEADERS FROM 'file:///movie_person.csv' AS row
MATCH (m:Movie {movie_id: row.movie_id})
MATCH (p:Person {person_id: row.person_id})
FOREACH (_ IN CASE WHEN row.role = 'actor' THEN [1] ELSE [] END |
  MERGE (p)-[:ACTED_IN]->(m))
FOREACH (_ IN CASE WHEN row.role = 'director' THEN [1] ELSE [] END |
  MERGE (p)-[:DIRECTED]->(m));

// 5) 类型（来自分类 labels，逗号分隔）
LOAD CSV WITH HEADERS FROM 'file:///product_classification.csv' AS row
MATCH (e:Edition {product_id: row.product_id})
WITH e, split(coalesce(row.labels,''), ',') AS labels
UNWIND labels AS g
WITH e, trim(g) AS name WHERE name <> ''
MERGE (genre:Genre {name: name})
MERGE (e)-[:HAS_GENRE]->(genre);

// 6) 评论者 + 评论关系（可只导子集，避免 600 万边过大）
// LOAD CSV WITH HEADERS FROM 'file:///review.csv' AS row
// MATCH (e:Edition {product_id: row.product_id})
// MERGE (r:Reviewer {reviewer_id: row.reviewer_id})
// MERGE (r)-[rel:REVIEWED {review_id: row.review_id}]->(e)
// SET rel.score = toFloat(row.score), rel.time = row.review_time_iso;
