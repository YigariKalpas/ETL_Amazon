# Amazon 商品页爬虫中间件（高性能异步版）操作文档

## 一、 模块概述

`crawl_middleware.py` 是面向大规模（25 万级）Amazon 商品详情页的数据采集中间件。它负责从本地清单读取 ASIN 或 URL，按统一规则拼接目标网址，利用底层 TLS 指纹仿真与异步高并发机制抓取页面，将**原始未解码的 HTML 响应体**直接以 Gzip 压缩快照形式分桶落盘，并将采集状态幂等写入本地 SQLite 状态库。

### 核心特性
- **底层反爬穿透**：基于 `curl_cffi` 模拟真实 Chrome/Edge 浏览器的 TLS 指纹（JA3/JA4）与 HTTP/2 帧特征。
- **异步高并发**：基于 `asyncio` 协程调度与信号量（`Semaphore`）流控，单进程即可维持数十至上百并发连接。
- **代理 IP 池轮换**：支持动态加载本地代理列表，每次请求及失败重试时自动切换代理与浏览器指纹。
- **快照完整度校验**：内置 Amazon 验证码页（CAPTCHA）特征识别与最小体积校验，杜绝拦截页污染快照库。
- **秒级断点续跑**：启动时自动过滤数据库中已成功（`SUCCESS`）的 ASIN，支持大规模任务分批或中断续采。

---

## 二、 环境与依赖准备

### 1. 运行环境要求
- **操作系统**：Windows（路径规范默认适配 Windows `\` 分隔符）
- **Python 版本**：Python 3.13+

### 2. 安装第三方依赖
在执行脚本前，请确保已安装以下两个核心高性能依赖库：

```bash
pip install curl_cffi aiosqlite
```

### 3. 目录结构约定
在运行脚本前，建议确认以下项目目录结构（脚本会自动创建缺失的输出与日志目录）：

```text
E:\ETL_Amazon\
├── crawler\
│   └── crawl_middleware.py         # 核心爬虫中间件脚本
├── data\
│   ├── crawler\
│   │   ├── product_list.csv        # 输入方式 A：ASIN 清单（含 asin,source_url,first_line）
│   │   ├── product_urls.txt        # 输入方式 B：URL 清单（每行一个 URL）
│   │   ├── proxies.txt             # [可选] 代理 IP 池配置文件
│   │   └── products.sqlite         # 输出：SQLite 状态库（表 product_page 需预先存在）
│   └── raw\
│       └── pages\                  # 输出：页面 Gzip 快照根目录（按 SHA1 前两位分桶）
└── logs\
    └── crawl_middleware.log        # 运行日志（自动追加写入）
```

### 4. 代理池文件格式（`proxies.txt`）
若使用 `--proxy-file` 参数，请按每行一个代理 URL 的格式编写（支持 `#` 注释与账密认证）：

```text
# HTTP/HTTPS 代理示例
http://192.168.1.100:8080
http://user_name:password@gate.proxyprovider.com:7777
socks5://127.0.0.1:1080
```

---

## 三、 运行指南

### 1. 命令行参数说明

| 参数 | 必填 | 默认值 | 说明 |
| :--- | :---: | :---: | :--- |
| `--source` | 是 | 无 | 输入清单文件路径，支持 `.csv`（读取 `asin` 列）或 `.txt`（按行解析 URL） |
| `--pages-dir` | 是 | 无 | 页面快照落盘根目录（如 `E:\ETL_Amazon\data\raw\pages`） |
| `--db` | 是 | 无 | 本地 SQLite 状态库路径（如 `E:\ETL_Amazon\data\crawler\products.sqlite`） |
| `--limit` | 否 | `None` | 限制本次最多处理的**未完成** ASIN 数量（适合小批量测试） |
| `--concurrency` | 否 | `30` | 异步并发协程数（建议根据代理 IP 池带宽设置为 `20` ~ `100`） |
| `--proxy-file` | 否 | `None` | 代理 IP 列表文件路径；不传则使用本机直连网络 |

### 2. 常用运行命令示例

**示例 1：小批量测试运行（抓取 20 条，不使用代理）**
```bash
python crawler\crawl_middleware.py --source E:\ETL_Amazon\data\crawler\product_list.csv --pages-dir E:\ETL_Amazon\data\raw\pages --db E:\ETL_Amazon\data\crawler\products.sqlite --limit 20 --concurrency 5
```

**示例 2：生产环境全量高并发采集（接入代理池，50 并发）**
```bash
python crawler\crawl_middleware.py --source E:\ETL_Amazon\data\crawler\product_list.csv --pages-dir E:\ETL_Amazon\data\raw\pages --db E:\ETL_Amazon\data\crawler\products.sqlite --concurrency 50 --proxy-file E:\ETL_Amazon\data\crawler\proxies.txt
```

**示例 3：读取纯文本 URL 清单**
```bash
python crawler\crawl_middleware.py --source E:\ETL_Amazon\data\crawler\product_urls.txt --pages-dir E:\ETL_Amazon\data\raw\pages --db E:\ETL_Amazon\data\crawler\products.sqlite --limit 1000 --concurrency 30 --proxy-file E:\ETL_Amazon\data\crawler\proxies.txt
```

### 3. 作为 Python 模块被上层管线调用

脚本暴露了两个同步阻塞包装接口，可直接被外部调度程序 `import` 调用：

```python
from crawler.crawl_middleware import fetch_one, run

# 1. 抓取单个 ASIN
res = fetch_one(
    "B003AI2VGA",
    pages_dir=r"E:\ETL_Amazon\data\raw\pages",
    db_path=r"E:\ETL_Amazon\data\crawler\products.sqlite",
    proxy_file=r"E:\ETL_Amazon\data\crawler\proxies.txt"
)
print(res)
# 输出示例: {'asin': 'B003AI2VGA', 'status': 'SUCCESS', 'http_status': 200, 'snapshot_path': '...', 'content_sha256': '...'}

# 2. 批量运行
summary = run(
    r"E:\ETL_Amazon\data\crawler\product_list.csv",
    pages_dir=r"E:\ETL_Amazon\data\raw\pages",
    db_path=r"E:\ETL_Amazon\data\crawler\products.sqlite",
    limit=500,
    concurrency=40,
    proxy_file=r"E:\ETL_Amazon\data\crawler\proxies.txt"
)
print(summary)
# 输出示例: {'total': 500, 'success': 492, 'failed': 8}
```

---

## 四、 输出规范与状态定义

### 1. 页面快照规范
- **目标 URL 拼接**：严格遵循 `https://www.amazon.com/dp/<ASIN>`，不做大小写修改，不附带额外查询参数。
- **分桶路径规则**：计算 `sha1(asin.encode("utf-8")).hexdigest()[:2]` 作为两级十六进制目录，完整路径为：
  `<pages-dir>\<bucket>\<ASIN>.html.gz`
- **压缩与校验**：对 HTTP 响应的**原始未解码字节流（`bytes`）**直接执行 `gzip.compress(..., compresslevel=6)` 写入磁盘；`content_sha256` 为**压缩前原始字节**的小写 SHA-256 哈希值。

### 2. 状态库字段与 `status` 取值说明
脚本通过 `INSERT ... ON CONFLICT(asin) DO UPDATE` 幂等更新 `product_page` 表，确保同一 ASIN 仅保留最新状态记录。

| `status` 取值 | 含义说明 | 是否落盘快照 | 重试策略 |
| :--- | :--- | :---: | :--- |
| `SUCCESS` | HTTP 200 且通过验证码与体积校验，快照已完整落盘 | **是** | 后续运行自动跳过 |
| `CAPTCHA` | 触发 Amazon 机器人验证页（Robot Check） | 否 | 自动切换代理/指纹重试最多 3 次；仍失败则记录此状态 |
| `INCOMPLETE` | 响应体过小（`< 2048` 字节），疑似空壳页或异常截断 | 否 | 自动切换代理/指纹重试最多 3 次 |
| `NOT_FOUND` | HTTP 状态码为 `404` 或 `410`（商品已下架/不存在） | 否 | 明确无效页面，**不重试**，直接落库 |
| `FAILED` | 网络超时、代理连接失败、HTTP 503/403 等其他异常 | 否 | 重试最多 3 次后记录具体异常信息至 `note` 字段 |

---

## 五、 架构优化与工程设计说明

1. **计算与网络 I/O 隔离**：Gzip 压缩与 SHA-256 计算属于 CPU 密集型操作，脚本通过 `loop.run_in_executor` 将其卸载至后台线程池，避免阻塞 `asyncio` 主事件循环。
2. **SQLite 高并发吞吐优化**：
   - 自动开启 `PRAGMA journal_mode=WAL` 与 `PRAGMA synchronous=NORMAL`，消除高并发读写锁冲突。
   - 采用 `batch_size = 50` 的内存缓冲队列批量 `commit()`，将 25 万次磁盘事务刷写缩减为 5,000 次，大幅保护 SSD 寿命并提升写入速度。
3. **流式读取与断点续跑**：启动时先将库中 `status = 'SUCCESS'` 的 ASIN 加载至内存 `set`（25 万条仅占用约 15MB 内存），随后流式读取输入源并跳过已完成项，遇到 `--limit N` 时即刻停止加载，实现毫秒级冷启动。

---

## 六、 常见问题与调优建议

- **Q1：为什么运行一段时间后 `CAPTCHA` 比例升高？**
  - **原因**：单个代理 IP 请求过密或代理池 IP 质量较低。
  - **解决**：适当调低 `--concurrency`（例如从 `50` 降至 `15`~`20`），或扩充住宅/高质量轮换代理池；已完成的数据已入库，调整参数后直接重新运行原命令即可续跑。
- **Q2：如何单独重跑之前失败（`FAILED` / `CAPTCHA`）的记录？**
  - **解决**：脚本默认仅跳过 `status = 'SUCCESS'` 的记录。因此，只需直接重新执行相同的 `run` 命令，所有处于 `CAPTCHA`、`INCOMPLETE`、`FAILED` 状态的 ASIN 都会被自动重新抓取并覆盖更新状态。
- **Q3：报错 `sqlite3.OperationalError: no such table: product_page`？**
  - **解决**：根据设计规范，中间件不负责建表。请确认 `--db` 指定的 SQLite 文件路径正确，且已提前执行过 `CREATE TABLE product_page (...)` 建表语句。