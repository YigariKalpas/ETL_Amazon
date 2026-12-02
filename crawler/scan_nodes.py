# -*- coding: utf-8 -*-
"""扫描所有节点可用性，输出 data/staging/node_health.json。"""
import sys, time, json, io, os
sys.path.insert(0, r'E:\ETL_Amazon\crawler')
from clash_pool import ClashPool

cp = ClashPool(api="http://127.0.0.1:9090", group="主代理", proxy_url="http://127.0.0.1:7892",
               probe_url="https://www.amazon.com/robots.txt", timeout=10)
nodes = cp.nodes()
print('total nodes:', len(nodes))
health = []
for i, n in enumerate(nodes, 1):
    cp.switch(n)
    time.sleep(0.3)
    ok, ms = cp.probe()
    health.append({"node": n, "ok": ok, "ms": ms})
    print('%3d/%d %-24s %s %sms' % (i, len(nodes), n[:24], 'OK ' if ok else 'no ', ms))
    if i % 10 == 0:
        io.open(r'E:\ETL_Amazon\data\staging\node_health.json', 'w', encoding='utf-8').write(
            json.dumps(health, ensure_ascii=False, indent=1))
io.open(r'E:\ETL_Amazon\data\staging\node_health.json', 'w', encoding='utf-8').write(
    json.dumps(health, ensure_ascii=False, indent=1))
okn = [h for h in health if h['ok']]
print('healthy:', len(okn), '/', len(health))
