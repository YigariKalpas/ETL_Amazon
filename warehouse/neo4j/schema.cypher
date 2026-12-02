// 图模型：Movie / Person / Reviewer / Genre / Edition
// 关系：ACTED_IN / DIRECTED / REVIEWED / HAS_GENRE / VERSION_OF

CREATE CONSTRAINT movie_id IF NOT EXISTS FOR (m:Movie) REQUIRE m.movie_id IS UNIQUE;
CREATE CONSTRAINT person_id IF NOT EXISTS FOR (p:Person) REQUIRE p.person_id IS UNIQUE;
CREATE CONSTRAINT reviewer_id IF NOT EXISTS FOR (r:Reviewer) REQUIRE r.reviewer_id IS UNIQUE;
CREATE CONSTRAINT edition_id IF NOT EXISTS FOR (e:Edition) REQUIRE e.product_id IS UNIQUE;
CREATE CONSTRAINT genre_name IF NOT EXISTS FOR (g:Genre) REQUIRE g.name IS UNIQUE;

CREATE INDEX movie_title IF NOT EXISTS FOR (m:Movie) ON (m.canonical_title);
CREATE INDEX movie_year IF NOT EXISTS FOR (m:Movie) ON (m.release_year);
CREATE INDEX person_name IF NOT EXISTS FOR (p:Person) ON (p.canonical_name);
