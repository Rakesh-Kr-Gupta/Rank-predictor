#!/usr/bin/env bash
# Encrypted PostgreSQL + file-storage backup with retention.
#   DATABASE_URL=postgresql://user:pass@host:5432/db BACKUP_PASSPHRASE=... (or BACKUP_PASSPHRASE_FILE=/root/.piq_backup_pass) ./backup.sh
# Schedule daily via cron/systemd timer; also enable continuous WAL archiving / managed PITR in production.
set -euo pipefail
: "${DATABASE_URL:?DATABASE_URL required}"
if [ -n "${BACKUP_PASSPHRASE_FILE:-}" ]; then BACKUP_PASSPHRASE="$(cat "$BACKUP_PASSPHRASE_FILE")"; export BACKUP_PASSPHRASE; fi  # preferred for cron
: "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE required (backups are always encrypted)}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/praveshiq}"
RETENTION="${BACKUP_RETENTION_DAYS:-30}"
STORAGE_PATH="${STORAGE_LOCAL_PATH:-}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
PGURL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
mkdir -p "$BACKUP_DIR"; umask 077

DB_OUT="$BACKUP_DIR/db-$TS.dump.enc"
pg_dump --format=custom --no-owner --no-privileges "$PGURL" \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_PASSPHRASE -out "$DB_OUT"
sha256sum "$DB_OUT" > "$DB_OUT.sha256"

if [[ -n "$STORAGE_PATH" && -d "$STORAGE_PATH" ]]; then
  FILES_OUT="$BACKUP_DIR/files-$TS.tar.gz.enc"
  tar -C "$STORAGE_PATH" -czf - . | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_PASSPHRASE -out "$FILES_OUT"
  sha256sum "$FILES_OUT" > "$FILES_OUT.sha256"
fi

find "$BACKUP_DIR" -name '*.enc*' -type f -mtime +"$RETENTION" -delete
echo "backup ok: $DB_OUT"
