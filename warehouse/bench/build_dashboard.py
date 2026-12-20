# -*- coding: utf-8 -*-
"""生成三存储对比看板（自包含 HTML，无外部依赖）。

输入：warehouse/bench/results_all.csv（merge_results.py 产物）
输出：dashboard/warehouse_compare.html
"""
import csv, os

ROOT = r"E:\ETL_Amazon"
B = os.path.join(ROOT, "warehouse", "bench")
OUT = os.path.join(ROOT, "dashboard", "warehouse_compare.html")
NL = chr(10)

COLORS = {"sqlite": "#64748b", "sqlite_opt": "#16a34a", "spark": "#f59e0b", "graph": "#6366f1"}
ENG_LABEL = {"sqlite": "SQLite", "sqlite_opt": "SQLite+索引", "spark": "Spark(local)",
             "graph": "图(Cypher)"}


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


def bar_svg(engines, vals, width=460):
    present = [(e, vals[e]) for e in engines if vals.get(e)]
    if not present:
        return ""
    mx = max(v for _e, v in present)
    parts = []
    for i, (e, v) in enumerate(present):
        w = max(2, int(width * (v / mx)))
        y = i * 30
        parts.append('<text x="0" y="%d" font-size="11" fill="#334155">%s</text>' % (y + 16, ENG_LABEL.get(e, e)))
        parts.append('<rect x="92" y="%d" width="%d" height="18" fill="%s" rx="3"></rect>' % (y + 5, w, COLORS.get(e, "#64748b")))
        parts.append('<text x="%d" y="%d" font-size="11" fill="#475569">%s ms</text>' % (92 + w + 6, y + 18, format(v, ",")))
    return '<svg width="720" height="%d">%s</svg>' % (len(present) * 30, "".join(parts))


CSS = """body{font-family:Segoe UI,Microsoft YaHei,sans-serif;margin:0;color:#0f172a;background:#f1f5f9}
header{background:linear-gradient(120deg,#312e81,#4f46e5);color:#fff;padding:18px 26px}
header h1{font-size:21px;margin:0 0 4px}header .sub{font-size:13px;opacity:.85}
main{padding:18px 26px;max-width:1360px}
.cards{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}
.card{background:#fff;border-radius:12px;padding:12px 18px;min-width:150px;box-shadow:0 1px 3px rgba(15,23,42,.08)}
.card b{display:block;font-size:19px;margin-top:2px;font-variant-numeric:tabular-nums}
.card span{font-size:12px;color:#64748b}
h2{font-size:16px;margin:24px 0 10px;border-left:4px solid #6366f1;padding-left:9px}
.wrap{background:#fff;border-radius:12px;box-shadow:0 1px 3px rgba(15,23,42,.08);overflow:auto}
table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #e2e8f0;padding:7px 12px;font-size:13px;text-align:left;white-space:nowrap}
th{background:#eef2ff;position:sticky;top:0;cursor:pointer;user-select:none}
th:hover{background:#e0e7ff}
tbody tr:nth-child(even){background:#f8fafc}tbody tr:hover{background:#eef2ff}
td.num{text-align:right;font-variant-numeric:tabular-nums}
td.best{color:#15803d;font-weight:600;background:#dcfce7}
.tools{display:flex;gap:10px;align-items:center;margin:0 0 10px;font-size:13px;color:#475569;flex-wrap:wrap}
input,button{font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff}
button{cursor:pointer}button.on{background:#4f46e5;color:#fff;border-color:#4f46e5}
.qcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(520px,1fr));gap:12px}
.qcard{background:#fff;border-radius:12px;padding:12px 16px;box-shadow:0 1px 3px rgba(15,23,42,.08)}
.qcard b{font-size:13px}.qcard .desc{font-size:12px;color:#64748b;margin-left:6px}
.note{color:#475569;font-size:13px;line-height:1.8;background:#fff;border-radius:12px;padding:14px 18px;box-shadow:0 1px 3px rgba(15,23,42,.08)}
"""
JS = """const state={rows:[],engines:[],sort:{col:null,dir:1},filter:''};
function esc(v){return String(v??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function fmt(v){return v===null||v===undefined?'-':Number(v).toLocaleString();}
function renderTable(){
  const tbl=document.getElementById('tbl');const engs=state.engines;
  let rows=state.rows.slice();
  const f=state.filter.trim().toLowerCase();
  if(f)rows=rows.filter(r=>(r[0]+' '+r[1]).toLowerCase().includes(f));
  if(state.sort.col!==null){const c=state.sort.col,dir=state.sort.dir;
    rows.sort((a,b)=>{const x=a[c],y=b[c];if(x===y)return 0;if(x==null)return 1;if(y==null)return -1;return (x>y?1:-1)*dir;});}
  let h='<thead><tr><th onclick="sortBy(0)">查询</th><th onclick="sortBy(1)">说明</th>';
  engs.forEach((e,i)=>h+='<th onclick="sortBy('+(2+i)+')">'+esc(e)+'</th>');
  h+='</tr></thead><tbody>';
  for(const r of rows){
    const vals=r.slice(2);
    const ok=vals.filter(v=>v);
    const min=ok.length?Math.min.apply(null,ok):null;
    h+='<tr><td>'+esc(r[0])+'</td><td>'+esc(r[1])+'</td>';
    vals.forEach(v=>{h+='<td class="num'+(v&&v===min&&ok.length>1?' best':'')+'">'+(v?fmt(v):'-')+'</td>';});
    h+='</tr>';
  }
  tbl.innerHTML=h+'</tbody>';
}
function sortBy(i){if(state.sort.col===i)state.sort.dir*=-1;else{state.sort.col=i;state.sort.dir=1;}renderTable();}
function filterTable(v){state.filter=v;renderTable();}
window.addEventListener('DOMContentLoaded',()=>{
  state.rows=JSON.parse(document.getElementById('data').textContent);
  state.engines=JSON.parse(document.getElementById('engines').textContent);
  renderTable();
});
"""


def main():
    engines, rows = load()
    data = [[q, d] + [v.get(e) for e in engines] for q, d, v in rows]
    h = []
    h.append('<!doctype html><html lang="zh"><meta charset="utf-8">')
    h.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    h.append('<title>三存储数仓对比</title><style>' + CSS + '</style>')
    h.append('<header><h1>Amazon 电影数据仓库 —— 三存储查询对比</h1>'
             '<div class="sub">关系型：SQLite（默认索引 / 追加索引+ANALYZE）｜分布式：Spark SQL 3.5 local[2] ｜图：Neo4j 模型，本地 Kuzu 0.11 执行</div></header><main>')
    h.append('<div class="cards">'
             '<div class="card"><span>商品页台账</span><b>253,059</b></div>'
             '<div class="card"><span>success / 合格页</span><b>227,322 / 211,813</b></div>'
             '<div class="card"><span>评论</span><b>7,124,506</b></div>'
             '<div class="card"><span>作品 / 版本</span><b>165,695 / 195,256</b></div>'
             '<div class="card"><span>人物 / 演职员关系</span><b>80,444 / 211,110</b></div>'
             '<div class="card"><span>图节点 / 关系</span><b>441,395 / 405,217</b></div>'
             '</div>')
    h.append('<h2>查询耗时（毫秒，越低越好）</h2>')
    h.append('<div class="tools"><label>筛选</label>'
             '<input type="text" placeholder="按查询编号或说明过滤…" oninput="filterTable(this.value)"></div>')
    h.append('<div class="wrap" style="max-height:520px"><table id="tbl"></table></div>')
    h.append('<h2>逐查询对比图（采样说明：SQLite 为默认索引状态；SQLite+索引为补 6 类复合索引并 ANALYZE 后）</h2>')
    h.append('<div class="qcards">')
    for qid, desc, vals in rows:
        h.append('<div class="qcard"><b>' + qid + '</b><span class="desc">' + desc + '</span><br>' + bar_svg(engines, vals) + '</div>')
    h.append('</div>')
    h.append('<h2>关系型优化前后（建索引 + ANALYZE）</h2><div class="wrap"><table>'
             '<tr><th>查询</th><th>优化前(ms)</th><th>优化后(ms)</th><th>提升</th></tr>')
    base = {q: v for q, _d, v in rows}
    for qid in sorted(base):
        v = base[qid]
        a, b = v.get("sqlite"), v.get("sqlite_opt")
        if a and b:
            h.append('<tr><td>' + qid + '</td><td class="num">' + format(a, ",") + '</td><td class="num">' + format(b, ",")
                     + '</td><td class="num">' + ('%.1f' % (a / b)) + 'x</td></tr>')
    h.append('</table></div>')
    h.append('<h2>存储适用性（本项目结论）</h2><div class="note">'
             '关系型：组合统计、事务型明细、字段级血缘查询；评论聚合按需建索引后提升 13–52 倍；<br>'
             '分布式(Spark/Hive)：评论大表全量扫描与聚合、分区裁剪、海量 join，单机不追平索引化 SQLite，价值在并行与集群；<br>'
             '图(Neo4j/Cypher)：多跳关系（演员-导演、演员-演员合作网络）、路径与社区发现，Q05/Q07/G11 均优于未优化 SQLite。<br><br>'
             '提示：索引并非越多越好，Q04/Q06/Q07 在建索引后因分组计划变化反而变慢（见上表 0.7–1.0x）。'
             '</div>')
    h.append('<script id="data" type="application/json">' + __import__("json").dumps(data, ensure_ascii=False) + '</script>')
    h.append('<script id="engines" type="application/json">' + __import__("json").dumps(engines) + '</script>')
    h.append('<script>' + JS + '</script></main></html>')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(NL.join(h))
    print("written", OUT)


if __name__ == "__main__":
    main()
