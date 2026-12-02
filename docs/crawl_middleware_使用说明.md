# 爬虫中间件使用说明（新采集方案）

> 脚本：`crawler/crawl_middleware.py`（272 行，仅标准库）
> 默认入口：`crawler\run_crawl.cmd`；旧引擎保留为 `crawler\run_crawl_classic.cmd`。

## 一、方案变更

| 项 | 旧方案（classic） | 新方案（middleware） |
|---|---|---|
| 入口 | `crawl_product_pages.py`（620 行） | `crawl_middleware.py`（272 行） |
| 并发 | 有界多线程（默认 2） | 单线程 |
| 节奏 | 固定间隔 + 预算窗口 + 自适应退避 | 固定间隔 14s + 抖动 0.8s |
| 配置项 | 20+（预算/窗口/退避/水位/优先级…） | 8 个（源/目录/库/limit/delay/timeout/attempts/水位） |
| 产物 | 同一张 `product_page` 表、同一快照目录 | 完全一致，可互换 |

**两者写同一套产物**，因此可以在不迁移数据的情况下切换引擎。

## 二、接口

### 命令行

`crawler\run_crawl.cmd [ --limit N ] [ --delay SEC ] [ --source FILE ]`

等价于：

`python crawler\crawl_middleware.py --source <csv|txt> --pages-dir <dir> --db <sqlite> --limit N`

参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--source` / `--list` | `data\crawler\product_list.csv` | CSV（取 `asin` 列）或 TXT（每行 URL） |
| `--pages-dir` | `data\raw\pages` | 快照根目录 |
| `--db` | `data\crawler\products.sqlite` | 状态库 |
| `--limit` | 0（全部） | 只处理前 N 个 |
| `--delay` | 14.0 | 相邻请求最小间隔（秒） |
| `--jitter` | 0.8 | 间隔上的随机抖动上限 |
| `--timeout` | 30 | 单次请求超时 |
| `--max-attempts` | 2 | 最大尝试次数 |
| `--stop-file` | 空 | 指定文件存在即停止 |
| `--min-free-gb` | 5.0 | 磁盘可用低于此值停止 |

### 代码调用

`python
from crawl_middleware import fetch_one, run
row = fetch_one("B003AI2VGA", pages_dir=r"data\raw\pages", db_path=r"data\crawler\products.sqlite")
stats = run(r"data\crawler\product_list.csv", pages_dir=..., db_path=..., limit=20)
`

`fetch_one` 返回 dict：`asin / status / http_status / snapshot_path / content_sha256 / content_length / attempts / note`。

## 三、输出格式

**快照**

`
bucket = sha1(asin.encode("utf-8")).hexdigest()[:2]
path   = <pages-dir>\<bucket>\<ASIN>.html.gz
`

- gzip 压缩的是**原始响应体 bytes**（compresslevel=6），不做解码/改写；
- `content_sha256` 是对**未压缩**字节计算的 SHA-256。

**状态库**：`products.sqlite` 的 `product_page` 表，按 `asin` UPSERT（重复运行不新增行）。

## 四、设计取舍（Prompt 第五节要求逐项说明）

| # | 问题 | 本实现的取舍 | 理由 |
|---|---|---|---|
| 1 | 请求间隔/并发 | 单线程，最小间隔 14s + 0–0.8s 抖动 | 站点按**请求预算**限流，实测并发不提升总产出；14s 是历史健康波区间 |
| 2 | 超时/重试 | 30s 超时，最多 2 次，仅对 timeout/5xx 退避（10s、20s） | 失败多为确定性（404/模板页），重试只会烧预算 |
| 3 | robots.txt | 启动抓一次，抓不到即 fail-closed（记 `restricted`） | 合规优先，不做绕过 |
| 4 | 验证页/错误页识别 | 验证页标记、soft-404 标记、正文必须含目标 ASIN | 200 也可能是验证页或错误模板，不能只看状态码 |
| 5 | 失败分类 | success / not_found / validation_page / restricted / timeout / http_error / parse_failed / invalid_asin | 每类都能在报告里解释，且决定是否重试 |
| 6 | 断点/去重 | 主键 UPSERT；输入按 ASIN 去重保序；`--limit` 截断 | 重复运行不产生重复行，天然可续跑 |
| 7 | 磁盘保护 | `--min-free-gb`（默认 5）低于即停 | 避免写满磁盘导致库损坏 |

## 五、与旧脚本的差异

| 维度 | classic | middleware |
|---|---|---|
| 自适应退避（滑动窗口） | ✅ | ❌（固定节奏） |
| 请求预算窗口 | ✅ | ❌ |
| 多线程 | ✅ | ❌ |
| Retry-After 处理 | ✅ | 仅记录在 note |
| 优先级/抽样 | ✅ | ❌（按清单顺序） |
| 代码量 | 620 行 | **272 行** |
| 可读性/可维护性 | 低 | **高** |

> 需要"被限流后自动冷却、按预算窗口推进"时用 classic；需要"简单、可审计、易改造"时用 middleware。

## 六、运行示例

`
crawler\run_crawl.cmd --limit 4 --delay 14
`

输出示例：

`
  B003AI2VGA  -> not_found       http=404  attempts=1 http_404
  B00006HAXW  -> success         http=200  attempts=1
  B00004CQT3  -> success         http=200  attempts=1
SUMMARY {'total': 4, 'success': 2, 'failed': 2, ...}
`

## 七、回退方式

`
crawler\run_crawl_classic.cmd --limit 20 --delay 14 --concurrency 1
`

两者共用同一数据库与快照目录，回退不需要迁移数据。

## 八、日志

`logs\crawl_middleware.log`，每行：`[UTC] ASIN status http=N attempts=N note`。


## 九、v2：requests + 可选并发

> 脚本：`crawler/crawl_middleware_v2.py`；依赖：`requests>=2.31`（核心 v1 仍为纯标准库）。

| 项 | v1 | v2 |
|---|---|---|
| 传输 | urllib，每次新建连接 | requests.Session + 连接池 |
| 并发 | 单线程 | `--workers N`（全局节流不变） |
| 适用 | 真实站点常规采集 | 本地镜像/回放/压测，或需要连接复用 |

用法：

```
.venv\Scripts\python.exe crawler\crawl_middleware_v2.py --limit 20 --delay 14 --workers 1
.venv\Scripts\python.exe crawler\crawl_middleware_v2.py --source list.csv --delay 0 --workers 4 --base-url http://127.0.0.1:8000 --skip-robots
```

效率结论见 `docs/中间件v2重构与效率分析.md`：
并发在"延迟主导"时有效（本地 1s 延迟 3.9×），在真实站点 14s 预算下收益≈0。
