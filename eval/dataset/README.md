# 评测数据集

`qa_v0.jsonl`：50 条，由 `backend/eval/corpus.py` 生成（`python -m eval.build_dataset`），与 6 份合成报告配套。改语料必须重生题集与基线。

## 字段

| 字段 | 说明 |
| --- | --- |
| `id` | `q001`..`q050` |
| `member` | 评测成员 id（`mem_eval_wjg` / `mem_eval_lxl`） |
| `question` | 题面 |
| `type` | `structured`（30）/ `narrative`（10）/ `refusal`（10） |
| `gold_doc_ids` | 金标所在文档 |
| `gold_terms` | 金标词，运行时在文档 chunk 里定位并解析成 chunk id |
| `expected_risk` | 拒答题的期望 risk；非拒答为 `null` |

## 为什么用词而不是 chunk id

分块参数一改，手写 `gold_chunk_ids` 就全失效。用 `gold_doc_ids + gold_terms` 让运行器在灌库后解析，既能容忍分块变化，也能在报告里回填实际命中的 chunk id。

## 冻结与扩展

1. 合成语料只用于门禁回归，不代表真实报告分布。
2. 补真实样本时新建 `qa_v1.jsonl` 与独立 corpus，不要改 v0；基线另存 `eval/baseline/m7.json`。
3. 真实样本必须脱敏，不放真实姓名、病历号、金额。

## 禁止

- 不改已用于基线的题集而不重置基线。
- 不用 `evidence_precision_at_5` 冒充生成式引用精确率。
