# 爬虫中间件实现 Prompt（可直接粘贴给对话模型）

> 本 Prompt 只提供：**源位置、目标位置、拼接规则、输出与代码格式**。
> 其余业务规则（限速、重试、robots、验证页识别、失败分类、断点续跑等）**不提供**，由实现者自行设计并说明。

---

## 角色

你是一名 Python 数据采集中间件开发者。请实现一个「爬虫中间件」模块：读取 ASIN/URL 清单 → 按固定规则拼接目标网址 → 抓取响应 → 把**原始响应体**以 gzip 快照落盘 → 把每条处理结果写入本地 SQLite 状态库。

## 一、输入（源位置）

**方式 A：ASIN 清单（CSV）**

- 路径：`E:\ETL_Amazon\data\crawler\product_list.csv`
- 表头：`asin,source_url,first_line`
- 规模：253,059 行
- 说明：`asin` 为 10 位字母数字；`source_url` 已按下方模板拼好；`first_line` 是该 ASIN 在评论源文件中的首行号（可忽略）。

示例行：

```
B003AI2VGA,https://www.amazon.com/dp/B003AI2VGA,1
B00006HAXW,https://www.amazon.com/dp/B00006HAXW,64
```

**方式 B：URL 清单（TXT）**

- 路径：`E:\ETL_Amazon\data\crawler\product_urls.txt`
- 格式：每行一个 URL；共 253,059 行；9,363,183 字节；UTF-8 无 BOM
- 示例：

```
https://www.amazon.com/dp/B003AI2VGA
https://www.amazon.com/dp/B00006HAXW
```

## 二、拼接规则（必须严格一致）

```
target_url = "https://www.amazon.com/dp/" + ASIN
```

- ASIN 取自 CSV 的 `asin` 列，或从 URL 中 `/dp/` 之后截取前 10 位；
- 不做大小写转换、不加查询参数、不追加任何后缀；
- 若 ASIN 无法得到合法的 10 位字符串，视为无效输入（如何处理由你决定）。

## 三、输出（目标位置）

**1. 页面快照**

- 根目录：`E:\ETL_Amazon\data\raw\pages\`
- 分桶：`bucket = sha1(asin.encode("utf-8")).hexdigest()[:2]`（2 位十六进制）
- 文件：`<根目录>\<bucket>\<ASIN>.html.gz`
- 内容：**原始响应体 bytes 直接 gzip 压缩**（`gzip.compress(body, compresslevel=6)` 或等价写法），
  不得解码后再编码、不得改写 HTML、不得追加元信息
- 校验值：对**未压缩的原始响应体**计算 SHA-256（小写十六进制）

**2. 状态库**

- 路径：`E:\ETL_Amazon\data\crawler\products.sqlite`
- 表：`product_page`（已存在，不要改表结构），列定义：

```sql
CREATE TABLE product_page (
    asin            TEXT PRIMARY KEY,
    source_url      TEXT NOT NULL,
    final_url       TEXT,
    status          TEXT NOT NULL,
    http_status     INTEGER,
    attempts        INTEGER NOT NULL DEFAULT 0,
    fetched_at      TEXT,
    snapshot_path   TEXT,
    content_sha256  TEXT,
    content_length  INTEGER,
    note            TEXT,
    updated_at      TEXT
);
```

- 写入方式：`INSERT ... ON CONFLICT(asin) DO UPDATE SET ...`（按 asin 幂等更新）
- `status`、`final_url`、`attempts`、`note` 的**取值语义由你设计**，但必须能区分"拿到了页面"与"没拿到"，并在 README 说明。

## 四、代码与运行格式要求

- 语言：Python 3.13；**仅标准库**（不得引入 requests、scrapy、aiohttp 等第三方包）
- 单文件模块：`E:\ETL_Amazon\crawler\crawl_middleware.py`
- 必须提供两个可调用入口（供上层管线调用）：

```python
def fetch_one(asin: str, *, pages_dir: str, db_path: str) -> dict:
    """处理单个 ASIN，返回 dict，至少含 asin/status/http_status/snapshot_path/content_sha256"""

def run(source: str, *, pages_dir: str, db_path: str, limit: int | None = None) -> dict:
    """批量处理，返回汇总 dict（处理数/成功数等）"""
```

- 命令行入口：

```
python crawler\crawl_middleware.py --source <csv|txt 路径> --pages-dir <快照根目录> --db <sqlite 路径> [--limit N]
```

- 时间字段统一 UTC ISO8601：`YYYY-MM-DDTHH:MM:SSZ`
- 日志：追加写入 `E:\ETL_Amazon\logs\crawl_middleware.log`，每行含时间、ASIN、结果
- 控制台只输出 UTF-8 文本，不使用颜色/交互
- 所有路径使用 Windows 形式（`\\` 分隔），不要在代码里写死盘符以外的环境变量
## 五、附加目标
1.尽可能提高脚本运行效率，允许通过所有可信方案提高脚本的运行效率
2.确保能在实现1的前提下保证采集信息的快照完整度，减少页面问题而失败的占比

## 六、交付物

1. `crawl_middleware.py`（可运行、仅标准库）；
2. `README.md`：运行命令、状态取值说明、第五节 7 项取舍说明；
3. 一次 `--limit 20` 的实跑示例：贴出 3 条结果（含 asin / status / snapshot_path / content_sha256）。

## 七、验收（只看格式，不看规则）

| 检查 | 期望 |
|---|---|
| 快照路径 | 严格为 `<pages-dir>\<sha1(asin)[:2]>\<ASIN>.html.gz` |
| 快照内容 | gzip 可解压；解压后 SHA-256 等于库中 `content_sha256` |
| 状态库 | 同一 ASIN 仅一行；重复运行不新增行（UPSERT 生效） |
| 批量 | `--limit 20` 时只处理 20 个 ASIN |
| 依赖 | `pip freeze` 无新增第三方包 |

## 八、给实现者的自检清单

- [ ] 输入两种格式都能读（CSV 取 `asin` 列；TXT 按行）
- [ ] URL 拼接结果与 `product_urls.txt` 中已有行一致
- [ ] 快照是"原始字节 gzip"，不是解码后的字符串
- [ ] SHA-256 算的是未压缩字节
- [ ] 表结构未被修改
- [ ] 入口函数可被 `import` 调用，而不只是命令行
