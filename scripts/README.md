# scripts/

运维脚本。

| 脚本 | 作用 |
| --- | --- |
| `backup.sh` | `pg_dump -Fc` + 附件 tar，设置 `FHK_BACKUP_PASSPHRASE` 且装了 `age` 时加密；保留 7 日 |
| `restore_check.sh` | 把最新 dump 导入临时库 `fhk_restore_check`，校验表行数与向量维度 |
| `seed_demo.py` | 给当前家庭补齐本人、妻子、女儿、父亲、母亲五位 demo 成员；幂等，不删除已有成员 |

`seed_demo.py` 从仓库根执行，读取根目录 `.env`；支持 `--dry-run` 和 `--household-id`。备份脚本依赖 `docker compose` 里的 `db` 服务在线；备份未加密时会显式警告。
