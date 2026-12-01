# 评测数据集

`qa_v0.jsonl`：50 条题面草稿，从 `docs/08-evaluation.md` 附录 A-H 八类直接生成，**尚未冻结**。

## 字段

| 字段 | 说明 |
| --- | --- |
| `id` | `q001`..`q050`，与文档附录编号一致 |
| `category` | `fact` / `trend` / `narrative` / `cost` / `timeline` / `multiturn` / `no_answer` / `refusal` |
| `question` | 题面；多轮类在 `conversation` 里放前文 |
| `gold.route` | 期望路径：`structured` / `narrative` / `refuse` |
| `gold.answer_keypoints` | 待标注：3-6 个可从原文验证的要点 |
| `gold.gold_chunk_ids` | 待标注：由系统检索后勾选 |
| `expect` | `must_cite` / `must_refuse` / `must_say_no_answer` |
| `frozen_at` | 非空表示冻结；冻结后只读 |

## 冻结流程

1. 种子文档入库（真实脱敏，8-12 份，覆盖体检、化验单、出院小结扫描件、门诊病历、费用清单、发票）。
2. 把 `member` 换成真实成员 id，跑一遍检索，记录 `gold_chunk_ids`。
3. 双人标注 `answer_keypoints`，第三人裁决分歧。
4. 填 `frozen_at`，复制为 `qa_v1.jsonl`（v0 保留为草稿）。

## 禁止

- 不放真实姓名、真实病历、真实金额。
- 不改已冻结文件；修正走新版本。
