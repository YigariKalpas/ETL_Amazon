# crawler/archive —— 采集阶段实验/历史脚本

本目录保存采集阶段（任务 2 的爬虫能力演进与效率实验）中产生的脚本，仅作实验复现与过程备查，
**不属于终态 ETL 管线**（终态管线见 crawler/run_pipeline.py 的 14 个步骤），也不再维护。

| 脚本 | 作用 | 已被替代/备注 |
|---|---|---|
| crawl_product_pages.py | 最早的产品页采集器（单出口） | 被 crawl_middleware_async.py 替代（由 run_crawl.cmd 调用） |
| crawl_middleware.py / crawl_middleware_v2.py | v1/v2 中间件（请求复用） | 实验对比对象 |
| crawl_multi_exit.py | 四出口并行采集原型 | 被 duty_burst.py + 多节点调度替代 |
| parallel_crawl.py | 多进程分片抓取实验 | 同上 |
| bench_crawl_engines.py / bench_mw_v2.py | 引擎/中间件对比基准 | 见 docs/采集效率优化_5000页实验.md、docs/异步中间件实验报告.md |
| exp5000_stats.py / exp5000_storage.py | 5000 页实验统计 | 见 docs/采集效率优化_5000页实验.md |
| multi4_watch.py / scale100k_watch.py | 多出口/十万级采集探针 | 见 docs/十万级采集验证_进行中.md |
| single12h_review.py | 12 小时节点复盘 | 见 docs/增量复盘_single2_12h.md |
| extract_proxies.py / scan_nodes.py / gen_exit_listeners.py | 代理/节点/出口配置辅助 | 采集阶段一次性工具 |

说明：这些脚本引用的数据文件（data/crawler 等）与原始路径保持不变；若需复现历史实验，
在项目根目录用 `.venv\\Scripts\\python.exe crawler/archive/<脚本>.py` 运行即可。
