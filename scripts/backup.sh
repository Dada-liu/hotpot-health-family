#!/usr/bin/env bash
# 备份：pg_dump + 附件归档，默认用 age 加密（存在时）。
set -euo pipefail

cd "$(dirname "$0")/.."
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="${FHK_BACKUP_DIR:-./data/backups}"
mkdir -p "$OUT_DIR"

DUMP="$OUT_DIR/fhk-$STAMP.dump"
echo "==> pg_dump"
docker compose exec -T db pg_dump -U fhk -Fc fhk > "$DUMP"

echo "==> files"
tar -czf "$OUT_DIR/files-$STAMP.tar.gz" -C ./data files 2>/dev/null || echo "(无 files 目录，跳过)"

if command -v age >/dev/null 2>&1 && [ -n "${FHK_BACKUP_PASSPHRASE:-}" ]; then
  for f in "$DUMP" "$OUT_DIR/files-$STAMP.tar.gz"; do
    [ -f "$f" ] || continue
    age -p -o "$f.age" "$f" <<<"$FHK_BACKUP_PASSPHRASE"
    shred -u "$f" 2>/dev/null || rm -f "$f"
  done
  echo "已加密：$OUT_DIR/*.age"
else
  echo "警告：未设置 age 或 FHK_BACKUP_PASSPHRASE，备份未加密。生产环境必须加密。"
fi

echo "==> 保留策略（7 日）"
find "$OUT_DIR" -name 'fhk-*' -mtime +7 -delete
find "$OUT_DIR" -name 'files-*' -mtime +7 -delete
