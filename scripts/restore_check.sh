#!/usr/bin/env bash
# 恢复演练：把最新备份导入临时库，校验表行数与向量维度。
set -euo pipefail

cd "$(dirname "$0")/.."

LATEST="$(ls -t data/backups/fhk-*.dump 2>/dev/null | head -1 || true)"
if [ -z "$LATEST" ]; then
  echo "没有找到 data/backups/fhk-*.dump，先执行 make backup" >&2
  exit 1
fi

echo "==> 使用备份：$LATEST"
docker compose exec -T db psql -U fhk -d postgres -c "DROP DATABASE IF EXISTS fhk_restore_check;"
docker compose exec -T db psql -U fhk -d postgres -c "CREATE DATABASE fhk_restore_check;"
docker compose exec -T db pg_restore -U fhk -d fhk_restore_check --no-owner < "$LATEST"

docker compose exec -T db psql -U fhk -d fhk_restore_check -c \
  "SELECT 'household' AS t, count(*) FROM household UNION ALL
   SELECT 'member', count(*) FROM member UNION ALL
   SELECT 'document', count(*) FROM document;"

docker compose exec -T db psql -U fhk -d fhk_restore_check -c \
  "SELECT count(*) AS chunks, min(vector_dims(dense)) AS dims FROM chunk;" 2>/dev/null || \
  echo "(chunk 表尚未存在，M2 起生效)"

echo "恢复演练完成，可手工删除 fhk_restore_check。"
