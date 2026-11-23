#!/usr/bin/env bash
# Restore an encrypted dump into a target database (verifies checksum first).
#   TARGET_DATABASE_URL=postgresql://.../praveshiq_restore BACKUP_PASSPHRASE=... ./restore.sh /var/backups/praveshiq/db-<ts>.dump.enc
set -euo pipefail
FILE="${1:?usage: restore.sh <db-*.dump.enc>}"
: "${TARGET_DATABASE_URL:?TARGET_DATABASE_URL required}"
: "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE required}"
PGURL="${TARGET_DATABASE_URL/postgresql+psycopg:/postgresql:}"
sha256sum -c "$FILE.sha256"
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_PASSPHRASE -in "$FILE" \
  | pg_restore --no-owner --no-privileges --clean --if-exists --exit-on-error -d "$PGURL"
echo "restore ok into ${PGURL##*/}"
