# 表级 Test Case 报告

- 断言总数：40
- 通过：40
- 失败/异常：0
- 信息项（已知口径差异）：1

| 表 | 断言 | 结果 | 实际值 | 期望 | 耗时(ms) |
|---|---|---|---|---|---|
| movie | PK 唯一 | PASS | 0 | 0 | 38 |
| movie | release_year 合理（1800-2030 或空） | PASS | 0 | 0 | 32 |
| movie | work_type 枚举 | PASS | 0 | 0 | 57 |
| movie | edition_count 非负 | PASS | 0 | 0 | 33 |
| product_edition | PK 唯一 | PASS | 0 | 0 | 37 |
| product_edition | movie_id 必须存在 | PASS | 0 | 0 | 80 |
| product_edition | product_id 必须来自已采集台账 | PASS | 0 | 0 | 89 |
| product_movie | 两侧外键存在 | PASS | 0 | 0 | 157 |
| review | review_id 唯一 | PASS | 0 | 0 | 1417 |
| review | product_id 必须存在于台账且采集成功 | PASS | 0 | 0 | 9653 |
| review | score 1..5 或空 | PASS | 0 | 0 | 0 |
| review | helpful 异常必须登记到 quality_issue | PASS | 0 | 0 | 25341 |
| review | 长度非负 | PASS | 0 | 0 | 19714 |
| review | 未形成版本的评论（口径差异） | INFO | 1101759 | 0 | 3107 |
| reviewer | PK 唯一 | PASS | 0 | 0 | 908 |
| movie_person | movie_id 存在 | PASS | 0 | 0 | 402 |
| movie_person | person_id 存在 | PASS | 0 | 0 | 212 |
| movie_person | role 非空 | PASS | 0 | 0 | 24 |
| person | PK 唯一 | PASS | 0 | 0 | 36 |
| person | canonical_name 非空 | PASS | 0 | 0 | 55 |
| person_alias | person_id 存在 | PASS | 0 | 0 | 217 |
| release_date | movie_id 存在 | PASS | 0 | 0 | 219 |
| release_date | precision 枚举 | PASS | 0 | 0 | 125 |
| product_classification | PK 唯一 | PASS | 0 | 0 | 393 |
| product_classification | classification 枚举 | PASS | 0 | 0 | 167 |
| field_assertion | entity_type 枚举 | PASS | 0 | 0 | 26075 |
| field_assertion | locator 非空 | PASS | 0 | 0 | 23095 |
| field_assertion | confidence 0..1 | PASS | 0 | 0 | 24548 |
| field_selection | status 枚举 | PASS | 0 | 0 | 277 |
| quality_issue | issue_type 非空 | PASS | 0 | 0 | 57 |
| review_mapping | review_id 存在 | PASS | 0 | 0 | 30255 |
| review_mapping | logical_review_id 必须存在 | PASS | 0 | 0 | 34839 |
| merge_decision | decision 枚举 | PASS | 0 | 0 | 158 |
| source_record | PK 唯一 | PASS | 0 | 0 | 461 |
| source_record | status 枚举 | PASS | 0 | 0 | 53 |
| source_file | PK 唯一 | PASS | 0 | 0 | 0 |
| source_file | rows 非负 | PASS | 0 | 0 | 0 |
| boxset_member_candidate | product_id 存在 | PASS | 0 | 0 | 148 |
| etl_run | status 枚举 | PASS | 0 | 0 | 0 |
| etl_run | 恰好一条运行记录 | PASS | 1 | 1 | 0 |
| cross | movie.edition_count 与实际版本数一致 | PASS | 0 | 0 | 2198 |

## 口径说明

- review.product_id 指向 source_record（台账），而 product_edition 只包含成功解析出版本的商品；
  因此存在“评论所属商品未形成版本”的情况，这是数据层与页面层粒度差异，按 INFO 记录，不作为失败。
- helpful 异常（票数>总数）已在质量层登记到 quality_issue，断言为“未登记数=0”。
