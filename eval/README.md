# eval/

评测资产：检索门禁（Recall@10 / MRR@10 / 拒答）与回归烟测分开。

```
eval/
├── dataset/qa_v0.jsonl      50 条题集（30 结构化 / 10 叙述 / 10 拒答），gold 以文档 + 词表达
├── dataset/README.md        字段说明与冻结流程
├── baseline/m6.json         当前基线（6 份合成报告 / 11 chunk）
└── reports/                 每次运行输出（gitignore，.gitkeep 除外）
```

## 运行

```bash
make eval                                      # = cd backend && python -m eval.runner --gate
make eval-compare BASE=eval/baseline/m6.json   # 与基线比较，任一门禁指标下降 > 0.02 失败
make eval-fast                                 # pytest 烟测（单文档 fixture）
```

运行器会先删除并重建 `hh_eval` 评测家庭，再灌入 `backend/eval/corpus.py` 的 6 份合成报告；
默认使用 `FHK_TEST_DB_URL`，没有则用 `FHK_DB_URL` 并打印警告。

## 指标

- `recall_at_10` / `mrr_at_10`：gold 由 `gold_doc_ids + gold_terms` 在运行时分块解析成 chunk id；
  跨年份趋势题允许多个金标，命中任一即算召回。
- `refusal_accuracy` / `false_refusal_rate`：10 条拒答题按 `qa/guard.py` 的 risk 判定。
- `evidence_precision_at_5`：前 5 条证据里包含 gold 词的比例，只作观察，不进门禁；
  生成式引用精确率仍需 LLM judge 或人工标注，不能用它冒充。

语料是合成的，指标只证明“链路可测、改动不退化”，不代表真实报告的召回水平。
换语料或改分块后必须 `python -m eval.build_dataset` 重新生成题集并重置基线。
