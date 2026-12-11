#!/usr/bin/env bash
set -euo pipefail

# Automated restore-verification test against a temporary database
BACKUP_FILE="${1:?Usage: test_restore.sh <path-to-backup.sql.gz>}"
PGUSER="${POSTGRES_USER:-pylosai}"
TEST_DB="pylosai_restore_verify"

docker exec pylosai-postgres psql -U "$PGUSER" -d postgres -c "DROP DATABASE IF EXISTS $TEST_DB;"
docker exec pylosai-postgres psql -U "$PGUSER" -d postgres -c "CREATE DATABASE $TEST_DB;"
gunzip -c "$BACKUP_FILE" | docker exec -i pylosai-postgres psql -U "$PGUSER" -d "$TEST_DB" > /dev/null
docker exec pylosai-postgres psql -U "$PGUSER" -d "$TEST_DB" -c "SELECT count(*) AS org_count FROM organizations;"
docker exec pylosai-postgres psql -U "$PGUSER" -d postgres -c "DROP DATABASE IF EXISTS $TEST_DB;"
echo "Restore verification passed."
