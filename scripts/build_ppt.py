# -*- coding: utf-8 -*-
"""生成答辩 PPT（docs/答辩PPT.pptx），内容与仓库最新数字一致（2026-12-18）。"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

ROOT = r"E:\ETL_Amazon"
OUT = os.path.join(ROOT, "docs", "答辩PPT.pptx")
FONT = "Microsoft YaHei"
DARK = RGBColor(0x0F, 0x17, 0x2A)
GREY = RGBColor(0x47, 0x55, 0x69)
ACCENT = RGBColor(0x4F, 0x46, 0xE5)

prs = Presentation()
prs.slide_width = Inches(13.33)
prs.slide_height = Inches(7.5)


def new_slide():
    return prs.slides.add_slide(prs.slide_layouts[6])


def title_box(slide, text, sub=None):
    tb = slide.shapes.add_textbox(Inches(0.7), Inches(0.42), Inches(11.9), Inches(0.9))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run(); r.text = text
    r.font.size = Pt(28); r.font.bold = True; r.font.color.rgb = DARK; r.font.name = FONT
    if sub:
        sb = slide.shapes.add_textbox(Inches(0.72), Inches(1.1), Inches(11.9), Inches(0.5))
        p2 = sb.text_frame.paragraphs[0]
        r2 = p2.add_run(); r2.text = sub
        r2.font.size = Pt(13); r2.font.color.rgb = GREY; r2.font.name = FONT


def bullets(slide, items, top=1.7, size=17, height=5.2):
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(top), Inches(11.75), Inches(height))
    tf = tb.text_frame; tf.word_wrap = True
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(7)
        r = p.add_run()
        r.text = ("• " + it) if not it.startswith("  ") else it
        r.font.size = Pt(size if not it.startswith("  ") else size - 2)
        r.font.color.rgb = DARK if not it.startswith("  ") else GREY
        r.font.name = FONT


def table(slide, rows, top=1.6, width=11.95, height=4.9, size=12, first_col=2.0):
    shp = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.68), Inches(top),
                                 Inches(width), Inches(height))
    tbl = shp.table
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.text = str(val)
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(size); p.font.name = FONT
                p.font.bold = (i == 0)
                p.font.color.rgb = DARK if i == 0 else GREY


# 1 封面
s = new_slide()
tb = s.shapes.add_textbox(Inches(0.9), Inches(2.2), Inches(11.5), Inches(1.4))
p = tb.text_frame.paragraphs[0]
r = p.add_run(); r.text = "Amazon 电影数据仓库"
r.font.size = Pt(46); r.font.bold = True; r.font.color.rgb = DARK; r.font.name = FONT
sb = s.shapes.add_textbox(Inches(0.95), Inches(3.4), Inches(11.5), Inches(1.6))
tf = sb.text_frame
for i, line in enumerate(["关系型 + 分布式文件型 + 图数据库 ｜ 数据仓库分层 ｜ 字段级血缘",
                          "查询优化 ｜ 数据治理 ｜ 技术选型与性能对比"]):
    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
    r = p.add_run(); r.text = line
    r.font.size = Pt(20); r.font.color.rgb = ACCENT; r.font.name = FONT
nb = s.shapes.add_textbox(Inches(0.95), Inches(5.9), Inches(11.5), Inches(0.6))
p = nb.text_frame.paragraphs[0]
r = p.add_run(); r.text = "答辩汇报 ｜ 2026-12-18"
r.font.size = Pt(14); r.font.color.rgb = GREY; r.font.name = FONT

# 2 目标与交付
s = new_slide(); title_box(s, "项目目标与交付物")
bullets(s, [
    "数据源：Stanford SNAP web-Movies 评论（7,911,684 条）+ Amazon 商品页快照",
    "目标：可重复运行的 ETL 流程 + 字段级血缘 + 实体合并 + 三存储建模与性能对比",
    "交付：ETL 脚本、存储设计说明、查询规范与统计程序、表级测试、项目报告、答辩 PPT、可执行对比看板",
    "口径：全量评论已处理并核对；产品台账 253,059（100%），success 227,322（89.8%），合格页 211,813（83.7%）",
    "质量：目标层 11 项约束全部通过；表级 45 条断言全部 PASS",
])

# 3 总体架构
s = new_slide(); title_box(s, "总体架构与数据流", "原始层 → 暂存层 → 集成层 → 目标层 → 三存储投影")
bullets(s, [
    "原始层：评论原文（40 分片，sha256 可校验）+ 页面快照 data/raw/pages/**.html.gz",
    "采集层：4 出口短轮调度（20min 轮 / 7min 换 IP），状态机 + 重试上限 + 离线快照",
    "暂存层：解析 JSON（data/staging/product_pages）+ 评论抽取缓存 + 分类/实体 CSV",
    "集成层：实体匹配（电影/人物）+ 去重（D1/D2/D3）+ 上映补全 + 冲突选择 + 血缘",
    "目标层：SQLite target.db（19 表）；派生分布式（CSV→Hive/Spark）与图（Movie/Person/Edition）",
    "展示：控制台（SQLite / 图 Cypher / Spark 实时）与三存储对比看板",
])

# 4 技术栈总览
s = new_slide(); title_box(s, "技术栈总览")
table(s, [
    ["层次", "选型", "在本项目中的职责"],
    ["采集", "Python 3.13 + curl_cffi(async) + SQLite 状态库", "异步抓取、HTTP 指纹、原子快照、任务/重试状态机"],
    ["调度", "duty_burst.py 多出口短轮 + run_duty_supervised.py", "4 出口轮换、限速、停机恢复"],
    ["解析/清洗", "Python 正则 + 规则版本（parse_product_page/v1）", "字段抽取、人名过滤、标题年份"],
    ["ETL", "14 步 run_pipeline.py + PDI/Kettle 作业框架", "依赖顺序、断点续跑、失败分支、幂等"],
    ["关系存储", "SQLite 3（WAL）+ PostgreSQL DDL 镜像", "唯一事实源、事务、只读查询、字段级血缘"],
    ["分布式", "Hive DDL/load + Spark 3.5.3 local[2]", "CSV 分区表、列式扫描、大表聚合"],
    ["图", "Neo4j Cypher 模型 + Kuzu 0.11.3 本地执行", "多跳关系（合作网络、演员-导演）"],
    ["查询/展示", "sql/*.sql + http.server 控制台 + 自包含 HTML 看板", "35 条规范查询、25 个控制台入口、实时对照"],
], size=11.5)

# 5 数据资产
s = new_slide(); title_box(s, "数据资产（2026-12-18 基线）")
table(s, [
    ["指标", "数值", "说明"],
    ["目录 ASIN / 台账", "253,059 / 253,059", "100% 覆盖"],
    ["success / 合格页(≥500KB)", "227,322（89.8%）/ 211,813（83.7%）", "含 1,634 行未采（原因已记录）"],
    ["评论 / 用户", "7,124,506 / 871,284", "官方 7,911,684（差额为只装成功页评论）"],
    ["作品 movie / 版本 Edition", "165,695 / 195,256", "识别率 65.48%（作品/全部产品）"],
    ["人物 / 演职员关系", "80,444 / 211,110", "占位名/机构名过滤后"],
    ["字段断言 / 选择", "23,226,836 / 331,390", "字段级血缘"],
    ["作品评分汇总", "165,695", "movie_rating（dedup 口径）"],
], size=12.5)

# 6 数据仓库分层
s = new_slide(); title_box(s, "数据仓库分层与建模", "作业 §八：原始层 / 暂存层 / 集成层 / 目标层")
bullets(s, [
    "原始层（ODS）：评论源文件分片 + 页面 gzip 快照（不可变，sha256 定位）",
    "暂存层（STG）：逐页解析 JSON、评论抽取缓存、分类/实体/去重中间 CSV",
    "集成层（DWD）：movie_entities（候选/判定/聚类）、person_entities（别名归并）、release_dates（推断上界）、field_conflicts（候选选择）",
    "目标层（ADS/数据集市）：19 张表——维度 movie/person/product_edition；事实 review/movie_person/release_date；治理 source_record/field_assertion/field_selection/quality_issue",
    "星型为主 + 适度规范化：movie.edition_count 反规范化、product_edition.classification 冗余、movie_rating 预聚合",
    "日期语义三分：上映年（标题证据）/ 商品发售日（edition 维度）/ 推断上界（inferred_bound_*）",
])

# 7 关系型模型
s = new_slide(); title_box(s, "关系型存储模型（SQLite / PostgreSQL）", "唯一事实源：19 表 + 字段级血缘")
bullets(s, [
    "维度：movie（作品）、person（人物）、product_edition（版本=结构化字段组合）",
    "事实：review（逻辑评论）、movie_person（角色/署名顺序/来源）、release_date（上映信息）",
    "关系与派生：product_movie（多对多，支持合集）、product_classification、merge_decision、boxset_member_candidate",
    "治理：source_record / source_file / field_assertion / field_selection / quality_issue / etl_run",
    "物理：主键 + 外键 + 枚举约束；14 个查询索引（含 field_assertion 复合索引）；ANALYZE",
    "只读查询约束：所有应用查询 mode=ro，写路径仅管线",
])

# 8 SQLite vs PG 选型
s = new_slide(); title_box(s, "数据库选型（一）：关系型 —— SQLite / PostgreSQL")
table(s, [
    ["维度", "SQLite（本项目权威副本）", "PostgreSQL（等价 DDL 镜像）"],
    ["部署", "嵌入式单文件，零运维，备份即拷贝", "C/S 服务，需实例与连接管理"],
    ["并发", "单写多读（WAL），适合离线 ETL 批量装载", "高并发写、行锁、MVCC"],
    ["查询", "单机聚合 700 万行毫秒–秒级（有索引）", "并行查询、更强调优器：大表 join/聚合"],
    ["扩展", "无分布式；靠反规范化/预聚合优化", "分区表、并行、扩展模块（PostGIS 等）"],
    ["适用", "数据量 < 数十 GB 的单机仓库、只读分析、交付便携", "多用户并发、服务化、更大数据量"],
    ["本项目", "开发、校验、基准、控制台均以 SQLite 为准", "DDL 完全一致，load_target_pg.py 可重建；本机未常驻实例"],
], size=11.5)

# 9 Spark/Hive 选型
s = new_slide(); title_box(s, "数据库选型（二）：分布式文件型 —— Hive / Spark")
table(s, [
    ["维度", "Hive（DDL/装载脚本）", "Spark SQL（本机 local[2] 实测）"],
    ["存储模型", "外部表 + 按年分区（review/year=YYYY）", "直读 CSV（可换 Hive 表，SQL 不变）"],
    ["优化", "分区裁剪、ORC/Parquet 列存、ANALYZE 统计", "Catalyst 优化、列式缓存、并行执行"],
    ["优势", "海量数据线性扩展、存储计算分离", "全表扫描/聚合吞吐高；Q09 5.7s、Q10 7.5s"],
    ["局限", "需要集群与元数据服务", "单机 JVM 启动 40–65s，不如索引化 SQLite 快"],
    ["适用", "超大规模、多租户、批处理平台", "大表全量聚合、ETL 清洗、机器学习特征"],
], size=11.5)
bullets(s, ["本项目结论：分布式赢在并行与规模，单机小数据量下不是最优；索引用对的关系型可快 13–52 倍"], top=6.0, size=13)

# 10 图数据库选型
s = new_slide(); title_box(s, "数据库选型（三）：图数据库 —— Neo4j / Kuzu")
table(s, [
    ["维度", "Neo4j（Cypher 模型/脚本）", "Kuzu（本地执行引擎）"],
    ["数据模型", "节点 Movie/Person/Edition，关系 ACTED_IN/DIRECTED/VERSION_OF", "同构 Cypher，嵌入式零部署"],
    ["优势", "多跳遍历、路径/社区发现、关系语义直观", "无服务启动开销，毫秒级多跳查询"],
    ["局限", "社区版集群能力有限；服务端需部署", "生态与分布式能力弱于 Neo4j"],
    ["本项目", "schema.cypher / import.cypher 可直接迁移", "Movie 165,695 / Person 80,444 / Edition 195,256；ACTED_IN 140,577 / DIRECTED 69,384 / VERSION_OF 195,256"],
    ["实测", "—", "Q05 41ms、Q07 235ms、G11 336ms（同 SQL Q05 1,223ms、Q07 1,624ms）"],
], size=11.5)
bullets(s, ["图适用场景：演员-导演合作、演员-演员网络、版本-作品映射；评论聚合仍应留关系/分布式"], top=6.0, size=13)

# 11 三存储对比
s = new_slide(); title_box(s, "三存储查询耗时对比（毫秒）")
table(s, [
    ["查询", "SQLite", "SQLite+索引", "Spark", "图"],
    ["Q01 按上映年", "92", "-", "1,279", "66"],
    ["Q04 版本数", "856", "1,163", "2,869", "191"],
    ["Q05 按导演", "1,223", "1,256", "1,252", "41"],
    ["Q07 演员-导演", "1,624", "2,207", "1,558", "235"],
    ["Q09 评分≥3", "63,169", "1,225", "5,710", "-"],
    ["Q10 高分 Top", "55,893", "4,115", "7,488", "-"],
    ["G11 演员网络", "-", "-", "-", "336"],
], size=13)

# 12 查询优化
s = new_slide(); title_box(s, "查询优化：按根因逐条处理")
table(s, [
    ["症状", "根因", "处理", "效果"],
    ["血缘查询 21–23s", "field_assertion 2,322 万行只有主键索引", "ix_fa_entity / ix_fa_source", "1–2 ms"],
    ["作品评论统计 125s", "每次现场聚合 712 万评论", "预计算 movie_rating", "0 ms"],
    ["评论时间趋势 27.9s", "substr(review_time_iso) 无法走索引", "review_year 列 + 覆盖索引", "678 ms"],
    ["评分分布 29.5s", "无 score 索引", "ix_review_score", "522 ms"],
    ["Q09/Q10 63/56s", "缺 review(product_id,score) 覆盖索引", "补索引 + ANALYZE", "51.6x / 13.6x"],
    ["Q04/Q06/Q07 变慢", "索引过多导致分组计划变化", "记录为取舍示例", "0.74–0.97x"],
], size=11.5)

# 13 数据治理
s = new_slide(); title_box(s, "数据治理与质量保障")
bullets(s, [
    "规则：score∈[1,5]、helpful_num≤helpful_den（异常入 quality_issue）、枚举约束、合并判定 auto/review/reject",
    "校验：verify_target_db 11 项约束（失败即中止）；tests/test_tables.py 45 条表级断言全部 PASS",
    "口径差异显式登记：约 110 万条评论属于“已采到页但未形成版本”的商品（INFO，不作失败）",
    "数据清理（2026-12-18）：过滤 Artist Not Provided / Various <群体> 等 33 个占位人物（431 条关系）；",
    "  用 <title> 兜底回填 251 部旧模板作品标题并补齐 field_assertion；标题年份正则补回 5 部",
    "采集侧返工：53,203 行逐文件校验，判废 39,530 行并重采；反爬壳页/断流页不入 success",
])

# 14 血缘
s = new_slide(); title_box(s, "字段级血缘与使用场景")
bullets(s, [
    "field_assertion：entity_type/entity_id/field_name/raw_value/normalized_value/source_record_id/locator/rule_id/confidence",
    "locator 约定：页面 = 快照 sha256 + #$.JSON路径；评论 = 分片文件名#record_index",
    "field_selection：最终值、候选数、选择理由、状态（selected/inferred_only/conflict/missing）、规则版本",
    "场景1 问题定位：字段异常直接回到原始页面/记录",
    "场景2 口径解释：为什么取这个值（如 movie 标题取首个成员页面标题）",
    "场景3 增量重算：按 rule_id/rule_version 圈定受影响字段",
    "场景4 审计：source_file 分片 sha256 校验原始文件未变",
])

# 15 查询规范与展示
s = new_slide(); title_box(s, "查询规范、控制台与对比看板")
bullets(s, [
    "查询规范 docs/查询规范.md：A 时间(11) / B–H 常规(14) / R 结果查询(7) / L 血缘查询(5)，共 35 条；参数 :name 自动取样",
    "结果查询（作业 §10）：版本清单、导演作品与来源、缺失与推断上映、冲突与选择理由、作品评论数与评分",
    "控制台 dashboard/server.py：25 个入口，SQLite / 图 Cypher / Spark 实时执行（全量返回、分页/排序/筛选/CSV、切换清空）",
    "Spark 实时：首次 40–65s 启动会话并缓存 8 张 CSV 视图，后续 0.2–4s；血缘表未装载给出明确提示",
    "对比看板 dashboard/warehouse_compare.html：6 张汇总卡片 + 可筛选耗时表 + 逐查询柱状图",
])

# 16 限制与改进
s = new_slide(); title_box(s, "已知限制与改进方向")
bullets(s, [
    "人物匹配评价 recall = 0（评价集 83 对，缺“应合并”别名样本），需补人工标注并按当前阈值重算",
    "上映年覆盖 1,730 / 165,695（1.04%），仅来自标题年份；扩大需接入 IMDb 等外部源（不能用发售日/评论时间回填）",
    "Hive/Neo4j 集群未在本机跑（环境/网络限制），以 Spark local[2] 与 Kuzu 等价验证，脚本保留可迁移",
    "合集成员仅作候选（boxset_member_candidate），未实体化为独立作品；按设计保持 product_movie 多对多",
    "改进：人物别名标注与阈值调优；图谱加评论节点做“评论-作品-人”链路分析（课程范围外，暂不做）",
])

# 17 总结
s = new_slide(); title_box(s, "总结：数据仓库与数据库选型的核心结论")
bullets(s, [
    "数据仓库：四层分层 + 星型事实/维度 + 字段级血缘，任何结论都能回到原始快照/分片记录",
    "关系型是唯一事实源：单机 165,695 作品 / 195,256 版本 / 7,124,506 评论，SQLite 便携且查询快",
    "分布式不是默认答案：Spark 适合大表全量与并行，单机下不如有索引的 SQLite（Q09 5.7s vs 1.2s）",
    "图数据库赢在多跳：演员-导演合作/演员网络在图上快 7–20 倍，但不适合聚合与事务",
    "工程上最有效的是按查询模式建索引 + 预计算汇总，而不是堆技术组件",
    "复现入口：run_pipeline.py → verify_target_db.py → tests/test_tables.py → console/dashboard",
])

# 18 分工
s = new_slide(); title_box(s, "成员分工与复现入口")
table(s, [
    ["角色", "工作内容", "占比"],
    ["数据采集", "爬虫/调度/质量修复/返工/合规", "35%"],
    ["ETL 与目标层", "解析/实体/去重/血缘/校验/清洗", "30%"],
    ["三存储与基准", "Hive/图/Spark/导出/对比/优化", "20%"],
    ["文档与答辩", "报告/设计说明/查询规范/PPT/看板", "15%"],
], size=14)
bullets(s, [
    "单人项目：以上角色由同一人承担；AI 编码助手用于代码起草与文档整理，全部数值可由仓库脚本复算",
    "复现：.venv\\Scripts\\python.exe crawler\\run_pipeline.py --from 12 --skip-pg → verify → tests → dashboard/server.py",
], top=4.9, size=13)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
