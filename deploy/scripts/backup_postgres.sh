#!/usr/bin/env bash
set -euo pipefail

# Automated PostgreSQL backup script
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

PGUSER="${POSTGRES_USER:-pylosai}"
PGDB="${POSTGRES_DB:-pylosai}"
OUT_FILE="$BACKUP_DIR/pylosai_${TIMESTAMP}.sql.gz"

docker exec pylosai-postgres pg_dump -U "$PGUSER" "$PGDB" | gzip > "$OUT_FILE"
echo "Backup written to $OUT_FILE"
