# eval/

评测资产。M0 只落数据集骨架，运行器在 M1 实现。

```
eval/
├── dataset/qa_v0.jsonl      50 条题面（A-H 八类），gold 待绑定真实文档
├── dataset/README.md        字段说明与冻结流程
├── baseline/                达标版本的报告存档
└── reports/                 每次运行输出（gitignore）
```

指标、门禁与失败分类见 `docs/08-evaluation.md`。`make eval-fast` 目前只提示未实现。
