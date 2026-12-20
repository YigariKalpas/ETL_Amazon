# 表级 Test Case 报告

- 断言总数：45
- 通过：45
- 失败/异常：0
- 信息项（已知口径差异）：1

| 表 | 断言 | 结果 | 实际值 | 期望 | 耗时(ms) |
|---|---|---|---|---|---|
| movie | PK 唯一 | PASS | 0 | 0 | 178 |
| movie | release_year 合理（1800-2030 或空） | PASS | 0 | 0 | 100 |
| movie | work_type 枚举 | PASS | 0 | 0 | 44 |
| movie | edition_count 非负 | PASS | 0 | 0 | 30 |
| product_edition | PK 唯一 | PASS | 0 | 0 | 197 |
| product_edition | movie_id 必须存在 | PASS | 0 | 0 | 131 |
| product_edition | product_id 必须来自已采集台账 | PASS | 0 | 0 | 334 |
| product_movie | 两侧外键存在 | PASS | 0 | 0 | 431 |
| review | review_id 唯一 | PASS | 0 | 0 | 9646 |
| review | product_id 必须存在于台账且采集成功 | PASS | 0 | 0 | 12416 |
| review | score 1..5 或空 | PASS | 0 | 0 | 0 |
| review | helpful 异常必须登记到 quality_issue | PASS | 0 | 0 | 26343 |
| review | 长度非负 | PASS | 0 | 0 | 32500 |
| review | 未形成版本的评论（口径差异） | INFO | 1101759 | 0 | 3632 |
| reviewer | PK 唯一 | PASS | 0 | 0 | 1223 |
| movie_person | movie_id 存在 | PASS | 0 | 0 | 402 |
| movie_person | person_id 存在 | PASS | 0 | 0 | 224 |
| movie_person | role 非空 | PASS | 0 | 0 | 30 |
| person | PK 唯一 | PASS | 0 | 0 | 27 |
| person | canonical_name 非空 | PASS | 0 | 0 | 41 |
| person_alias | person_id 存在 | PASS | 0 | 0 | 192 |
| release_date | movie_id 存在 | PASS | 0 | 0 | 295 |
| release_date | precision 枚举 | PASS | 0 | 0 | 150 |
| product_classification | PK 唯一 | PASS | 0 | 0 | 614 |
| product_classification | classification 枚举 | PASS | 0 | 0 | 266 |
| field_assertion | entity_type 枚举 | PASS | 0 | 0 | 7527 |
| field_assertion | locator 非空 | PASS | 0 | 0 | 43642 |
| field_assertion | confidence 0..1 | PASS | 0 | 0 | 44632 |
| field_selection | status 枚举 | PASS | 0 | 0 | 455 |
| quality_issue | issue_type 非空 | PASS | 0 | 0 | 38 |
| review_mapping | review_id 存在 | PASS | 0 | 0 | 35849 |
| review_mapping | logical_review_id 必须存在 | PASS | 0 | 0 | 44201 |
| merge_decision | decision 枚举 | PASS | 0 | 0 | 221 |
| source_record | PK 唯一 | PASS | 0 | 0 | 517 |
| source_record | status 枚举 | PASS | 0 | 0 | 59 |
| source_file | PK 唯一 | PASS | 0 | 0 | 0 |
| source_file | rows 非负 | PASS | 0 | 0 | 0 |
| boxset_member_candidate | product_id 存在 | PASS | 0 | 0 | 117 |
| etl_run | status 枚举 | PASS | 0 | 0 | 0 |
| etl_run | 恰好一条运行记录 | PASS | 1 | 1 | 0 |
| cross | movie.edition_count 与实际版本数一致 | PASS | 0 | 0 | 2852 |
| release_date | 推断值不得写入 value_date/value_year | PASS | 0 | 0 | 115 |
| release_date | 推断行必须有条件性上界 | PASS | 0 | 0 | 0 |
| release_date | 推断上界不得晚于评论最早时间所在年 | PASS | 0 | 0 | 71 |
| product_edition | product_release_year 与发售日年份一致 | PASS | 0 | 0 | 115 |
| product_edition | product_release_iso 年份与 product_release_year 一致 | PASS | 0 | 0 | 80 |

## 口径说明

- review.product_id 指向 source_record（台账），而 product_edition 只包含成功解析出版本的商品；
  因此存在“评论所属商品未形成版本”的情况，这是数据层与页面层粒度差异，按 INFO 记录，不作为失败。
- helpful 异常（票数>总数）已在质量层登记到 quality_issue，断言为“未登记数=0”。
