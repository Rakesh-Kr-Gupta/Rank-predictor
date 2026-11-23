# Production deployment guide

## Reference topology

```
            Internet ──► TLS edge (Caddy / certbot-nginx / cloud LB, HTTP→HTTPS, HSTS)
                               │ :80
                        ┌──────▼──────┐
                        │ web (nginx) │  prerendered pages, SPA, CSP + security headers, rate limits
                        └──────┬──────┘
                               │ /api/  (X-Forwarded-For overwritten with the real client IP)
                 ┌─────────────▼─────────────┐
                 │ api (FastAPI, uvicorn ×N)  │──► PostgreSQL 16 + pgvector (managed, PITR)
                 └─────────────┬─────────────┘──► Redis (rate limits, cache)
                 worker ×N + scheduler ×1  ──────► S3-compatible storage (documents, imports, invoices)
                               └────────────────► Razorpay · Anthropic · SMTP · SMS · WhatsApp · FCM · Sentry · ClamAV
```

- Suitable starting size: 2 vCPU / 4 GB for api+web, 1 vCPU / 2 GB for the worker, and a managed Postgres.
- The API is stateless, so scale it horizontally.
- Run exactly **one** `scheduler`. Run any number of `worker`s: jobs are claimed with `FOR UPDATE SKIP LOCKED`.

## 1. Prepare the server

```bash
# Ubuntu 24.04 with Docker Engine + compose plugin
git clone https://github.com/Rakesh-Kr-Gupta/Rank-predictor.git praveshiq && cd praveshiq
cp .env.example .env && chmod 600 .env
```

### Settings to fill in `.env`

- **Core:**
  - `ENVIRONMENT=production` and `DEBUG=false`.
  - Strong, unique `SECRET_KEY` and `DATA_ENCRYPTION_KEY`.
  - `POSTGRES_PASSWORD`.
  - `PUBLIC_WEB_URL` and `CORS_ORIGINS` (your domain).
  - `VITE_SITE_URL`.
- **Integrations:** see [EXTERNAL_DEPENDENCIES.md](EXTERNAL_DEPENDENCIES.md). Each one is optional and degrades gracefully.
- **Storage:** `STORAGE_BACKEND=s3` with `S3_BUCKET`, `S3_REGION`, and optionally `S3_ENDPOINT_URL` for R2/MinIO/Spaces.
  - Use an IAM user scoped to that bucket only.
  - Block all public access: files are streamed through the API only after a permission check.
- **Company / GST details** printed on invoices: `COMPANY_LEGAL_NAME`, `COMPANY_GSTIN`, `COMPANY_STATE_CODE`, `INVOICE_PREFIX`.

### Validate before starting

```bash
docker compose -f infra/docker-compose.yml --env-file .env run --rm api python manage.py check-config
```

`check-config` exits non-zero in production when secrets are weak or default, or when `DEBUG` is on.

## 2. Start, migrate, seed

```bash
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
docker compose -f infra/docker-compose.yml exec api alembic upgrade head
docker compose -f infra/docker-compose.yml exec api python manage.py seed
docker compose -f infra/docker-compose.yml exec api python manage.py create-superadmin --email ops@yourdomain.in
# optional malware scanning of uploads:
docker compose -f infra/docker-compose.yml --profile security up -d clamav   # then set CLAMAV_HOST=clamav
```

### After first start

1. Sign in to `/admin`.
2. Review and set **plan prices** (Admin → Plans & pricing). The defaults are placeholders, not recommendations.
3. Set **coupons, commission rates and the GST rate**.
4. Finalise the **legal pages** (terms, privacy, refund, disclaimer). They are bundled in `web/src/pages/public/Content.tsx` (`LEGAL`) so they are prerendered and versioned with the code. Have them reviewed by counsel, add the grievance officer details, edit them, then rebuild the web image.
5. Import official data through the **Import Centre**: see [DATA_SOURCES.md](DATA_SOURCES.md).
6. Run `python manage.py train-rank-model` once marks-vs-rank data is published.

## 3. SSL / HTTPS

The `web` container listens on :80, so put a TLS edge in front of it. Pick one option.

### Option A: Caddy (automatic Let's Encrypt)

`/etc/caddy/Caddyfile`:

```
www.yourdomain.in, yourdomain.in {
    encode zstd gzip
    header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"
    reverse_proxy 127.0.0.1:8080
}
```

Then change the web port mapping to `"127.0.0.1:8080:80"`.

### Option B: cloud load balancer

Terminate TLS on AWS ALB, GCP LB or Cloudflare, and forward to :80.

Add the LB's address range to `TRUSTED_PROXIES` only if the LB talks to the API directly. Normally nginx is the only hop the API sees: nginx sets `X-Forwarded-For` to the real client, and the API trusts it only from private ranges.

### Keep the real client IP correct

When a CDN or LB sits in front of nginx, configure nginx's `real_ip` module to trust the CDN ranges. Otherwise every client appears to share one IP and gets rate-limited together.

### Domains

Configure `api.` and `www.` as you prefer. The bundled config serves both the site and `/api/` from one origin, which keeps CSP and cookies simple.

## 4. Scaling and performance

- **API:** set uvicorn workers to about the number of vCPUs with `WEB_CONCURRENCY` (default 4).
  - The DB pool per worker is `DB_POOL_SIZE` + `DB_MAX_OVERFLOW`.
  - Keep (workers × pool) below Postgres `max_connections`, or put PgBouncer in transaction mode in front.
- **Measured:** 300 concurrent users sustained 209 req/s with 0 errors and p95 170 ms on a shared 4-vCPU container. The load generator ran on the same box. See [TESTING_REPORT.md](TESTING_REPORT.md#load-test).
- **Static assets:** hashed and cached for 1 year (`immutable`). HTML is revalidated.
  - Put a CDN in front for result-day spikes.
  - Re-run the web build (prerender) after large data imports so SEO pages carry fresh numbers.
- **Search:** cutoff lookups are served by a composite index (course, year, quota, category) plus a unique key per (year, college, course, authority, quota, category, round). Colleges are indexed by slug, name, official code, state and city. Add `pg_trgm` GIN indexes on `colleges.name` if fuzzy search becomes slow at scale.

## 5. Backups and restore

```bash
# Daily encrypted logical backup + storage tarball, with retention (cron example)
15 2 * * *  cd /opt/praveshiq && DATABASE_URL=postgresql://praveshiq:***@localhost:5432/praveshiq \
            BACKUP_PASSPHRASE_FILE=/root/.piq_backup_pass BACKUP_DIR=/backups ./infra/backup/backup.sh >> /var/log/piq-backup.log 2>&1
```

### How backups work

- `backup.sh` writes `db-<timestamp>.dump.enc` (`pg_dump` custom format) and, when `STORAGE_LOCAL_PATH` is set, `files-<timestamp>.tar.gz.enc`.
- Both are encrypted with AES-256 (openssl, PBKDF2), with SHA-256 checksums.
- Files older than `BACKUP_RETENTION_DAYS` are pruned.
- Copy `/backups` off-site to a separate account or bucket with object lock.
- With S3 storage, enable bucket versioning plus cross-region or cross-account replication for uploaded files instead.
- The passphrase is read from `BACKUP_PASSPHRASE_FILE` (mode 600) or `BACKUP_PASSPHRASE`. Store a copy in your password manager: without it, backups cannot be decrypted.

### Restore (verified in testing; row counts matched)

```bash
createdb praveshiq_restore && psql praveshiq_restore -c "CREATE EXTENSION IF NOT EXISTS vector"
TARGET_DATABASE_URL=postgresql://…/praveshiq_restore BACKUP_PASSPHRASE_FILE=/root/.piq_backup_pass ./infra/backup/restore.sh /backups/db-YYYYmmddTHHMMSSZ.dump.enc
# verify, then switch DATABASE_URL (or rename databases) during a maintenance window
```

### Recovery targets

- Also enable **continuous WAL archiving / managed PITR**: RPO of minutes rather than 24 h.
- Run a restore drill monthly into a scratch database.
- Targets: RPO ≤ 15 min (with PITR), RTO ≤ 2 h.

## 6. Monitoring and alerting

| Signal | Where |
|---|---|
| Liveness / readiness | `GET /api/v1/health`, `GET /api/v1/ready` (checks DB) |
| Metrics | `GET /api/v1/metrics` (Prometheus text: requests, 5xx, latency sum, jobs by status). nginx allows it only from private networks |
| Errors and traces | `SENTRY_DSN` (backend). Request IDs (`X-Request-ID`) are in every log line and error response |
| Logs | JSON to stdout. Ship with your log agent (Loki, CloudWatch, ELK). Logs never contain passwords, OTPs, tokens or document contents |
| Jobs | Admin → System & integrations: queued/failed jobs and the dead-letter queue, with retry |
| Data health | Admin → Completeness & sources: missing years/states, stale sources, failed imports |
| Uptime | External check on `/api/v1/ready` and `/` every minute |

### Suggested alerts

- 5xx rate above 1% for 5 minutes.
- `/ready` failing.
- `app_jobs{status="dead"}` increasing.
- Backup job failed or older than 26 h.
- Disk above 80%.
- Payment webhook failures (Admin → All modules → Payment webhook events shows signature validity, processing time and errors).

## 7. Release and rollback

### Release

```bash
git fetch && git checkout <release-tag>
docker compose -f infra/docker-compose.yml --env-file .env build
./infra/backup/backup.sh                                     # always back up before migrating
docker compose -f infra/docker-compose.yml --env-file .env run --rm api alembic upgrade head
docker compose -f infra/docker-compose.yml --env-file .env up -d
```

### Rollback

```bash
git checkout <previous-tag>
docker compose -f infra/docker-compose.yml --env-file .env run --rm api alembic downgrade <previous-revision>   # only if the release added migrations
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

- Prefer forward-compatible migrations: add columns as nullable, backfill, then enforce in a later release.
- That way a code-only rollback never needs a schema downgrade.
- If a downgrade would drop data, restore from the pre-release backup instead.

### Data rollback

Every import batch can be rolled back from Admin → Import Centre. It restores the previous values of every changed row, from `import_changes`.

## 8. Mobile apps

API and web URLs are compile-time constants:

```bash
cd mobile
flutter build appbundle --release --dart-define=API_BASE=https://www.yourdomain.in/api/v1 --dart-define=WEB_BASE=https://www.yourdomain.in
flutter build ipa --release --dart-define=API_BASE=https://www.yourdomain.in/api/v1 --dart-define=WEB_BASE=https://www.yourdomain.in   # macOS + Xcode
```

### Android

1. Create an upload keystore (`keytool -genkey -v -keystore upload.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload`).
2. Reference it from `android/key.properties`. Never commit either file; both are git-ignored.
3. Set `applicationId` in `android/app/build.gradle.kts` to your reverse domain.
4. Release builds disallow cleartext HTTP.
5. Upload the `.aab` to Play Console.
6. Complete the Data safety form. It must match [SECURITY.md](SECURITY.md#data-inventory).

### iOS

1. Set the bundle identifier and team in Xcode.
2. Usage descriptions for camera, photos and microphone are already in `Info.plist`.
3. Archive and upload with Xcode or `xcrun altool`.
4. Fill in App Privacy details.

### Push notifications

1. Create a Firebase project.
2. Add `google-services.json` (Android) and `GoogleService-Info.plist` (iOS). These are not committed.
3. Set `FCM_PROJECT_ID` and `FCM_SERVICE_ACCOUNT_JSON` on the server.

### CI builds

`.github/workflows/ci.yml` builds a debug APK and an unsigned iOS build on every push. Add signing secrets to GitHub Actions to produce store builds.

## 9. Go-live checklist

- [ ] `check-config` passes; `.env` is mode 600 and not in git.
- [ ] HTTPS only, with HSTS. CSP verified in the browser console (no violations).
- [ ] Plan prices, GST rate, company GSTIN and invoice prefix reviewed by finance.
- [ ] Razorpay live keys set. Webhook URL `https://<domain>/api/v1/webhooks/razorpay` registered with the secret. A test payment completed end-to-end and a refund tested.
- [ ] SMTP, SMS DLT templates and WhatsApp templates approved and tested from Admin → System & integrations (test notification).
- [ ] Legal pages (terms, privacy, refund, disclaimer) reviewed by counsel. Grievance officer details published (DPDP).
- [ ] Official data imported, verified and published for at least the current year. The missing-data report has been reviewed.
- [ ] Backups scheduled, off-site copy configured, restore drill done.
- [ ] Monitoring and alerts wired. Sentry receiving events.
- [ ] Google Search Console verified (`VITE_GOOGLE_SITE_VERIFICATION`) and sitemap submitted.
