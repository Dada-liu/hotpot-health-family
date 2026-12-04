# eval/

评测资产。M0 只落数据集骨架，运行器在 M1 实现。

```
eval/
├── dataset/qa_v0.jsonl      50 条题面（A-H 八类），gold 待绑定真实文档
├── dataset/README.md        字段说明与冻结流程
├── baseline/                达标版本的报告存档
└── reports/                 每次运行输出（gitignore）
```

指标、门禁与失败分类见 `docs/08-evaluation.md`。v1 的 `make eval-fast` 实际跑 `backend/tests/integration/test_eval_m1.py`（`backend/eval/m1_questions.json` + `m2_questions.json`，共 50 条烟测，单文档 fixture，断言意图 / 子串 / 拒答 / 无答案）。`eval/dataset/qa_v0.jsonl` 的 gold 尚未标注，Recall/MRR 等指标门禁未启用，口径见 `docs/08-evaluation.md` 第 12 节。
