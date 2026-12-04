# AGENTS.md — eval/dataset（中文）

这里是评测资产，不是单元测试夹具。`qa_v0.jsonl` 是 `docs/08-evaluation.md` 附录的 50 条草稿，尚未冻结，也还没有 gold 标注。

# 改这个目录的规则

- 不放真实姓名、真实病历、真实金额。只用合成数据或不可逆脱敏数据。
- `qa_v0.jsonl` 原则上只增不改：题目错了就出 `qa_v1.jsonl`，不要重写已冻结的版本；`frozen_at` 之前 `v0` 仍是草稿。
- 每条必须有 `id`、`category`、`scope`、`question`、`expect`；`gold.route` 只能是 `structured | narrative | refuse`。
- `gold.answer_keypoints` 与 `gold.gold_chunk_ids` 必须来自种子文档入库后的真实运行，不能凭记忆写。`gold` 为空表示这条题不能用于指标门禁。
- 冻结时：填 `frozen_at`，复制为下一版文件；只有门禁真的跑起来后，才更新 `docs/08-evaluation.md` 第 8 节的基线。
- 当前烟测集是 `backend/eval/m1_questions.json` + `m2_questions.json`，由 `backend/tests/integration/test_eval_m1.py` 消费。往那里加题时保持总数 50，`make eval-fast` 才仍然是快速门禁。
