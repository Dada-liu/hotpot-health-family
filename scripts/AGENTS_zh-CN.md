# AGENTS.md（中文备份）— scripts

- 破坏性脚本先打印将影响什么，并支持 dry run。
- 不回显密钥；口令从环境变量取。
- 尽量幂等；任何错误都要非零退出（`set -euo pipefail`）。
- `seed_demo.py` 只补齐五个 demo 关系，不删除已有成员；保持 `--dry-run` 可用。
- 恢复演练只对临时库执行，绝不动生产库。
