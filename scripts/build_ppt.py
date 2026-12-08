# -*- coding: utf-8 -*-
"""生成答辩 PPT（docs/答辩PPT.pptx）。"""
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
    tb = slide.shapes.add_textbox(Inches(0.7), Inches(0.45), Inches(11.9), Inches(0.9))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.size = Pt(30)
    r.font.bold = True
    r.font.color.rgb = DARK
    r.font.name = FONT
    if sub:
        sb = slide.shapes.add_textbox(Inches(0.72), Inches(1.2), Inches(11.9), Inches(0.5))
        p2 = sb.text_frame.paragraphs[0]
        r2 = p2.add_run()
        r2.text = sub
        r2.font.size = Pt(14)
        r2.font.color.rgb = GREY
        r2.font.name = FONT


def bullets(slide, items, top=1.8, size=18):
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(top), Inches(11.7), Inches(5.2))
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(8)
        r = p.add_run()
        r.text = ("• " + it) if not it.startswith("  ") else it
        r.font.size = Pt(size if not it.startswith("  ") else size - 2)
        r.font.color.rgb = DARK if not it.startswith("  ") else GREY
        r.font.name = FONT


def table(slide, rows, top=1.9, width=12.0, height=4.6, size=12):
    shp = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.7), Inches(top),
                                 Inches(width), Inches(height))
    tbl = shp.table
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.text = str(val)
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(size)
                p.font.name = FONT
                p.font.bold = (i == 0)
                p.font.color.rgb = DARK if i == 0 else GREY


# 1 封面
s = new_slide()
tb = s.shapes.add_textbox(Inches(0.9), Inches(2.4), Inches(11.5), Inches(1.6))
p = tb.text_frame.paragraphs[0]
r = p.add_run()
r.text = "Amazon 电影数据仓库"
r.font.size = Pt(44)
r.font.bold = True
r.font.color.rgb = DARK
r.font.name = FONT
sb = s.shapes.add_textbox(Inches(0.95), Inches(3.6), Inches(11.5), Inches(0.9))
p = sb.text_frame.paragraphs[0]
r = p.add_run()
r.text = "关系型 + 分布式文件型 + 图数据库 ｜ 数据治理 ｜ 性能对比"
r.font.size = Pt(20)
r.font.color.rgb = ACCENT
r.font.name = FONT
nb = s.shapes.add_textbox(Inches(0.95), Inches(5.6), Inches(11.5), Inches(0.6))
p = nb.text_frame.paragraphs[0]
r = p.add_run()
r.text = "答辩汇报 ｜ 2026-12"
r.font.size = Pt(14)
r.font.color.rgb = GREY
r.font.name = FONT

# 2 目标与交付物
s = new_slide(); title_box(s, "项目目标与交付物")
bullets(s, [
    "数据源：Stanford web-Movies 文本 + Amazon 商品页",
    "目标：三套存储（关系型 / 分布式文件型 / 图）+ 数据治理 + 性能对比",
    "交付：ETL 脚本、存储设计说明、查询统计程序、表级测试用例",
    "     项目报告、答辩 PPT、可执行对比看板",
    "质量基线：台账 100% 覆盖，合格页 211,813（83.7%），11 项约束全部通过",
])

# 3 架构
s = new_slide(); title_box(s, "总体架构与数据流", "原始快照 → 关系型事实源 → 派生投影")
bullets(s, [
    "原始层：data/raw/pages/**.html.gz（不可变快照，sha256 校验）",
    "采集层：4 出口短轮调度（20min 轮 / 7min 换 IP），状态机 + 重试上限",
    "关系型：target.db 19 表（作品/版本/人物/评论/分类/血缘/质量）",
    "分布式：CSV → Hive 分区表（review 按年）→ Spark SQL",
    "图：Movie / Person / Edition + ACTED_IN / DIRECTED / VERSION_OF",
    "界面：dashboard 对比看板（表格 + 柱状图）",
])

# 4 数据资产
s = new_slide(); title_box(s, "数据资产（截至 2026-12-01）")
table(s, [
    ["指标", "数值", "说明"],
    ["目录 ASIN", "253,059", "全量目录"],
    ["台账覆盖", "100.0%", "253,059 行"],
    ["success", "227,322", "89.8%"],
    ["合格页（≥500KB）", "211,813", "83.7%"],
    ["not_found", "24,103", "确认不存在"],
    ["评论", "7,124,506", "17 个年份分区"],
    ["field_assertion", "23,226,585", "字段级血缘"],
], size=14)

# 5 关系型模型
s = new_slide(); title_box(s, "关系型存储模型", "星型为主 + 适度规范化")
bullets(s, [
    "维度：movie（作品）、person（人物）、product_edition（版本）",
    "事实：review（评论）、movie_person（演职员）、release_date（上映）",
    "治理：source_record / field_assertion / field_selection / quality_issue",
    "物理优化：6 个索引 + movie.edition_count 反规范化 + ANALYZE",
    "DDL：sql/target_schema.sqlite.sql ｜ PostgreSQL 版另附",
])

# 6 分布式
s = new_slide(); title_box(s, "分布式文件型存储（Hive / Spark）")
bullets(s, [
    "review 按 year 分区（17 个分区），按时间过滤只扫相关分区",
    "列式存储：生产用 ORC/Parquet + 压缩（DDL 含示例）",
    "统计信息：MSCK REPAIR + ANALYZE，改善 join 顺序",
    "本地执行：Spark 3.5.3 local[2] + winutils（CSV 直读）",
    "集群可切换 Hive 表，SQL 不变",
])

# 7 图
s = new_slide(); title_box(s, "图数据库模型（Neo4j / Cypher）")
bullets(s, [
    "节点：Movie 164,308 ｜ Person 89,006 ｜ Edition 193,430",
    "关系：ACTED_IN 165,757 ｜ DIRECTED 88,539 ｜ VERSION_OF 193,430",
    "约束/索引：movie_id / person_id / product_id 唯一 + title/year/name 索引",
    "优化：关系方向固定、中间节点限定标签、避免全图扫描",
    "本地以 Kuzu 执行同一套 Cypher；Neo4j 脚本保留可迁移",
])

# 8 性能对比
s = new_slide(); title_box(s, "三存储查询耗时对比（毫秒）")
table(s, [
    ["查询", "SQLite", "SQLite+索引", "Spark", "图"],
    ["Q01 按年", "108", "-", "1,520", "39"],
    ["Q04 版本数", "830", "1,309", "3,399", "182"],
    ["Q05 按导演", "3,983", "1,291", "1,482", "38"],
    ["Q07 演员-导演", "4,549", "2,603", "2,329", "222"],
    ["Q09 评分≥3", "193,124", "1,352", "6,242", "-"],
    ["Q10 高分 Top", "214,021", "5,163", "7,994", "-"],
    ["G11 演员网络", "-", "-", "-", "412"],
], size=13)

# 9 优化前后
s = new_slide(); title_box(s, "关系型优化前后", "6 个索引 + ANALYZE")
table(s, [
    ["查询", "优化前(ms)", "优化后(ms)", "提升"],
    ["Q09 评分≥3", "193,124", "1,352", "142.8x"],
    ["Q10 高分 Top", "214,021", "5,163", "41.5x"],
    ["Q05 按导演", "3,983", "1,291", "3.1x"],
    ["Q06 按演员", "3,299", "1,841", "1.8x"],
    ["Q07 演员-导演", "4,549", "2,603", "1.7x"],
    ["Q04 版本数", "830", "1,309", "0.6x（退化）"],
], size=14)
bullets(s, ["结论：索引收益集中在评论聚合；Q04 因分组计划变化退化，说明索引需按查询模式评估"], top=5.6, size=14)

# 10 治理
s = new_slide(); title_box(s, "数据治理与质量保障")
bullets(s, [
    "规则：score∈[1,5]、helpful_num≤helpful_den、work_type/classification 枚举",
    "校验：verify_target_db 11 项约束，失败即中止",
    "测试：tests/test_tables.py 40 条断言全部通过（19 表）",
    "口径记录：约 110 万条评论属于“采到页但未形成版本”的商品（INFO）",
    "返工：53,203 行逐文件校验，判废 39,530 行并重采",
])

# 11 血缘
s = new_slide(); title_box(s, "字段级血缘与使用场景")
bullets(s, [
    "field_assertion：locator = 快照 sha256 + JSON 路径 / 分片#记录号",
    "field_selection：最终值、候选、选择理由、规则版本",
    "场景1 问题定位：字段异常直接回到原始页面",
    "场景2 口径解释：为什么取这个值",
    "场景3 增量重算：按 rule_id 圈定受影响字段",
    "场景4 审计：source_file 分片 sha256 可校验",
])

# 12 界面
s = new_slide(); title_box(s, "界面演示：三存储对比看板")
bullets(s, [
    "dashboard/warehouse_compare.html：表格 + 逐查询柱状图",
    "展示 SQLite / SQLite+索引 / Spark / 图 的耗时",
    "附关系型优化前后倍率与存储适用性结论",
    "可扩展为本地服务（SQLite / Kuzu 实时执行）",
])

# 13 限制与后续
s = new_slide(); title_box(s, "已知限制与后续计划")
bullets(s, [
    "Neo4j 服务端下载受地域限制（403），本地以 Kuzu 执行同套 Cypher",
    "上映日期多为年份精度，按年月/季度统计样本极少",
    "实体归并粒度不足（哈利波特第一部拆成 15 个 movie）",
    "后续：补 Hive/Neo4j 集群实测、实体归并优化、界面实时执行",
])

# 14 分工
s = new_slide(); title_box(s, "成员分工与贡献")
table(s, [
    ["角色", "工作内容", "占比"],
    ["数据采集", "爬虫/调度/质量修复/返工", "35%"],
    ["ETL 与目标层", "解析/实体/去重/血缘/校验", "30%"],
    ["三存储与基准", "Hive/图/Spark/导出/对比", "20%"],
    ["文档与答辩", "报告/设计说明/PPT/看板", "15%"],
], size=14)
bullets(s, ["单人项目：以上角色由同一人承担；AI 编码助手用于代码起草与文档整理，所有数值均可由仓库脚本复算"], top=4.9, size=13)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
