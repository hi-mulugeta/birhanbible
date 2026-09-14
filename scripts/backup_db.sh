#!/usr/bin/env bash
# Dumps the Postgres DB to ./backups/ with a timestamp.
# Usage:
#   ./scripts/backup_db.sh                       # uses defaults
#   DB=catenabible_am ./scripts/backup_db.sh     # custom DB
set -euo pipefail

DB="${DB:-catenabible_am}"
USER="${POSTGRES_USER:-postgres}"
HOST="${POSTGRES_HOST:-localhost}"
PORT="${POSTGRES_PORT:-5432}"
OUT_DIR="${OUT_DIR:-backups}"

mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$OUT_DIR/${DB}_${STAMP}.sql.gz"

echo "?? Dumping $DB from $HOST:$PORT as $USER ? $FILE"
PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
    -h "$HOST" -p "$PORT" -U "$USER" -d "$DB" \
    --no-owner --no-privileges \
    | gzip > "$FILE"

echo "? Backup written: $FILE ($(du -h "$FILE" | cut -f1))"