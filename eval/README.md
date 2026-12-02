# eval 目录：实体匹配评价集与固定验收样本

> 对应作业 §十：实体匹配评价（电影/人物各 ≥100 对标注）+ 可复现的固定验收样本。
> 数字基线见 `docs/交付状态快照.md`。

## 一、目录内容

| 文件 | 说明 |
|---|---|
| `movie_eval_queue.csv` | 电影匹配评价集，100 对，待填 `label` |
| `person_eval_queue.csv` | 人物匹配评价集，100 对，待填 `label` |
| `fixtures/` | 7 类固定验收样本（跨版本、别名、非电影、合集、缺失日期、来源冲突、采集失败） |
| `eval/fixtures/expected.json` | 样本期望值 |

## 二、评价集怎么用（3 步）

### 1. 标注

在 `*_eval_queue.csv` 最后一列 `label` 填：

- `same`：同一作品 / 同一人
- `different`：不是同一作品 / 同一人
- `uncertain`：证据不足，无法判断（会单独统计，不计入 P/R）

> 提示列 `hint` 是规则来源（如 `A-MULTI-FEATURE`、`same_title_different_movie`），
> **不要**按 `predicted` 反向填，否则指标失真。

### 2. 计算指标

    .venv\Scripts\python.exe crawler\evaluate_entity_matching.py

输出 Precision / Recall / F1 到屏幕，并写 `eval/eval_report.json`。
分母为零时输出 `n/a`，不编造。

口径说明：
- 评价集来自**候选对**（规则真正比较过的 pair），因此 Recall 是"候选集内召回"，不是全 pair 空间召回；
- `abstain`（人工复核）视为"未合并"，标注为 same 时计入 FN。

### 3. 把结果写进报告

`docs/主报告.md` 的「任务4/任务5」与 `docs/完成度与证据对照.md` 的「3.3 实体匹配」。
填完后把该节的完成度从 70% 上调，并去掉「缺评价集」的缺口标注。

## 三、固定验收样本怎么用

    # 重新生成（目标层重建后执行）
    .venv\Scripts\python.exe crawler\build_eval_fixtures.py

    # 校验样本与目标层一致
    .venv\Scripts\python.exe crawler\check_fixtures.py

7 类样本各自的判定规则见 `crawler/check_fixtures.py`。

## 四、重新抽样

    .venv\Scripts\python.exe crawler\build_eval_sample.py --movie-n 100 --person-n 100 --seed 20261108

随机种子固定，同样输入可复现同一批样本。**评价集与规则开发样本要分开**：如需调阈值，
另建一份 `*_dev_queue.csv`，不要用本目录的队列调参。

## 五、标注过程（证据辅助 -> 人工复核）

1. 先用元数据证据生成初版标签（标题相似度、导演冲突、年份差、署名），不参考 `predicted` / `hint`：

       .venv\Scripts\python.exe crawler\label_eval_from_evidence.py

2. 再抽取需确认的 85 条生成极简表 `eval/review_min.csv`，由人逐条判断（s/d/u）；
3. 用 `crawler/apply_min_review.py` 回写并校验，最终以 queue 的 `label` 为准。
- 结果已同步写入 `eval/movie_eval_queue.csv`、`eval/person_eval_queue.csv` 的 `label` 列（以 queue 为唯一来源）；
- 校验：`crawler/check_eval_labels.py`；计算：`crawler/evaluate_entity_matching.py`。

**必须知道的局限**：标签与规则同源（都基于标题/导演/年份），
指标只能说明「规则与元数据判定的一致程度」，**不是独立人工评价**，不能宣称代表全量准确率。
若需严格口径，人工复核 `label` 列后重跑：

    .venv\Scripts\python.exe crawler\check_eval_labels.py
    .venv\Scripts\python.exe crawler\evaluate_entity_matching.py

## 六、当前指标（2026-11-08）

| 项 | 电影 | 人物 |
|---|---|---|
| 可计入对数 | 100 / 100 | 83 / 100 |
| TP / FP / FN / TN | 35 / 0 / 51 / 14 | 0 / 0 / 7 / 76 |
| Precision | 1.0000 | n/a |
| Recall | 0.4070 | 0.0000 |
| F1 | 0.5785 | n/a |

## 七、极简复核（推荐）

1. 打开 `eval/review_min.csv`（85 行，只列需确认的条目）；
2. 在最后一列填 `s` / `d` / `u`（留空 = 保持现状）；
3. 运行：

```
.venv\Scripts\python.exe crawler\apply_min_review.py
```

脚本会回写队列、校验取值并重算 P/R/F1。
