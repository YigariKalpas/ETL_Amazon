# -*- coding: utf-8 -*-
"""生成三存储对比看板（自包含 HTML）。"""
import csv, os

ROOT = r"E:\ETL_Amazon"
B = os.path.join(ROOT, "warehouse", "bench")
OUT = os.path.join(ROOT, "dashboard", "warehouse_compare.html")
NL = chr(10)

def load():
    p = os.path.join(B, "results_all.csv")
    with open(p, encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        engines = [c for c in rd.fieldnames if c not in ("query_id", "description")]
        rows = []
        for r in rd:
            vals = {}
            for e in engines:
                v = r.get(e)
                vals[e] = int(v) if v else None
            rows.append((r["query_id"], r["description"], vals))
    return engines, rows

def bar_svg(engines, vals, width=520):
    present = [(e, vals[e]) for e in engines if vals.get(e)]
    if not present:
        return ""
    mx = max(v for _e, v in present)
    colors = {"sqlite": "#94a3b8", "sqlite_opt": "#22c55e", "spark": "#f59e0b", "graph": "#6366f1"}
    parts = []
    for i, (e, v) in enumerate(present):
        w = max(2, int(width * (v / mx)))
        y = i * 32
        parts.append('<text x="0" y="%d" font-size="11" fill="#334155">%s</text>' % (y + 16, e))
        parts.append('<rect x="70" y="%d" width="%d" height="20" fill="%s" rx="3"></rect>' % (y + 4, w, colors.get(e, "#64748b")))
        parts.append('<text x="%d" y="%d" font-size="11" fill="#475569">%s ms</text>' % (70 + w + 6, y + 18, format(v, ",")))
    return '<svg width="700" height="%d">%s</svg>' % (len(present) * 32, "".join(parts))

CSS = """body{font-family:Segoe UI,Microsoft YaHei,sans-serif;margin:24px;color:#0f172a;background:#f8fafc}
h1{font-size:22px}h2{font-size:16px;margin-top:28px;border-left:4px solid #6366f1;padding-left:8px}
table{border-collapse:collapse;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08)}
th,td{border-bottom:1px solid #e2e8f0;padding:7px 10px;font-size:13px;text-align:left}
th{background:#eef2ff}td.num{text-align:right;font-variant-numeric:tabular-nums}
.card{display:inline-block;background:#fff;border-radius:8px;padding:10px 16px;margin:6px 8px 6px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.card b{display:block;font-size:18px}.note{color:#475569;font-size:13px;line-height:1.8}"""

def main():
    engines, rows = load()
    h = []
    h.append('<!doctype html><html lang="zh"><meta charset="utf-8">')
    h.append('<title>三存储数仓对比</title><style>' + CSS + '</style>')
    h.append('<h1>Amazon 电影数据仓库 —— 三存储查询对比</h1>')
    h.append('<div class="note">关系型：SQLite（优化前/后）｜分布式：Spark SQL 3.5（local）｜图：Cypher（Neo4j 模型，本地 Kuzu 执行）</div>')
    h.append('<div><div class="card">商品页台账<b>253,059</b></div>'
             '<div class="card">合格页(>=500KB)<b>211,813</b></div>'
             '<div class="card">评论<b>7,124,506</b></div>'
             '<div class="card">版本(Edition)<b>195,256</b></div>'
             '<div class="card">图节点/关系<b>446,744 / 448,126</b></div></div>')
    h.append('<h2>查询耗时（毫秒，越低越好）</h2>')
    h.append('<table><tr><th>查询</th><th>说明</th>' + ''.join('<th>' + e + '</th>' for e in engines) + '<th>最快</th></tr>')
    for qid, desc, vals in rows:
        cells = []
        best = None
        for e in engines:
            v = vals.get(e)
            cells.append('<td class="num">%s</td>' % (format(v, ",") if v else "-"))
            if v and (best is None or v < best[1]):
                best = (e, v)
        best_txt = (best[0] + " (" + format(best[1], ",") + " ms)") if best else "-"
        h.append('<tr><td>' + qid + '</td><td>' + desc + '</td>' + ''.join(cells) + '<td>' + best_txt + '</td></tr>')
    h.append('</table>')
    h.append('<h2>逐查询对比图</h2>')
    for qid, desc, vals in rows:
        h.append('<div style="margin:10px 0"><b>' + qid + '</b> ' + desc + '<br>' + bar_svg(engines, vals) + '</div>')
    h.append('<h2>关系型优化前后（建索引 + ANALYZE）</h2>')
    h.append('<table><tr><th>查询</th><th>优化前(ms)</th><th>优化后(ms)</th><th>提升</th></tr>')
    base = {}
    for q, _d, v in rows:
        base[q] = v
    for qid in ("Q09", "Q10", "Q05", "Q06", "Q07"):
        v = base.get(qid, {})
        a, b = v.get("sqlite"), v.get("sqlite_opt")
        if a and b:
            h.append('<tr><td>' + qid + '</td><td class="num">' + format(a, ",") + '</td><td class="num">'
                     + format(b, ",") + '</td><td class="num">' + ('%.1f' % (a / b)) + 'x</td></tr>')
    h.append('</table>')
    h.append('<h2>存储适用性（本项目结论）</h2><div class="note">'
             '关系型：组合统计、事务型明细、字段级血缘查询；<br>'
             '分布式(Spark/Hive)：评论大表全量扫描与聚合、分区裁剪、海量 join；<br>'
             '图(Neo4j/Cypher)：多跳关系（演员-导演、演员-演员合作网络）、路径与社区发现。<br><br>'
             '实测：图在多跳关系上比未优化 SQLite 快 20–100 倍；SQLite 建索引后评论聚合从 193s/214s 降到 1.4s/5.2s（143x/41x）。'
             '</div>')
    h.append('</html>')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(NL.join(h))
    print("written", OUT)

if __name__ == "__main__":
    main()
