# Developer setup

## Prerequisites

- **Backend:** Python 3.12, PostgreSQL 16 with the `pgvector` extension, Redis 7.
  - Redis is optional in development: the rate limiter falls back to in-process counters.
- **Web:** Node.js 20+.
- **Mobile:** Flutter 3.50+, plus the Android SDK and/or Xcode (macOS) for builds.
- **Optional:**
  - Tesseract OCR (`apt install tesseract-ocr`) for document OCR.
  - ClamAV daemon for malware scanning of uploads.

## 1. Configuration

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"                                  # → SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"    # → DATA_ENCRYPTION_KEY
```

- Every variable is documented inline in `.env.example`.
- Never commit `.env`; it is git-ignored.
- `python manage.py check-config` validates the configuration for production use: weak or default secrets, debug flags and missing required keys. For integration status, see Admin → System & integrations and [EXTERNAL_DEPENDENCIES.md](EXTERNAL_DEPENDENCIES.md).

## 2. Backend

```bash
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # or: pip install -r requirements.lock.txt
createdb praveshiq && psql praveshiq -c "CREATE EXTENSION IF NOT EXISTS vector"
alembic upgrade head                      # 89 tables
python manage.py seed                     # definitional reference data only (see below)
python manage.py create-superadmin --email you@example.com   # prompts for a password
uvicorn app.main:app --reload --port 8000
python -m app.worker                      # background jobs (imports, notifications, OCR, monitoring)
python -m app.worker --scheduler          # periodic jobs (reminders, source checks, cleanup)
```

### What `seed` loads

`seed` loads definitional data that is not admission statistics:

- the 36 states/UTs with GST state codes;
- reservation categories and quotas;
- exam and course definitions;
- the NCERT chapter list;
- official source portal URLs;
- roles and permissions;
- default plan definitions, with prices you must review in Admin → Plans & pricing;
- notification templates, FAQs and integration placeholders.

`seed` is idempotent.

### Management commands

| Command | Purpose |
|---|---|
| `python manage.py seed` | Load or refresh reference data |
| `python manage.py create-superadmin --email …` | Create/promote an admin (password via prompt or `SUPERADMIN_PASSWORD`) |
| `python manage.py run-jobs` | Process queued jobs once (cron-friendly) |
| `python manage.py train-rank-model --exam NEET_UG` | Re-fit the rank model after importing marks-vs-rank data |
| `python manage.py check-config` | Validate config for production (non-zero exit on problems) |

### Migrations

```bash
alembic revision --autogenerate -m "describe change"   # after editing app/models
alembic upgrade head
alembic downgrade -1                                    # roll back one step
```

## 3. Web

```bash
cd web
npm ci
VITE_API_URL=http://localhost:8000/api/v1 npm run dev      # http://localhost:5173
npm run build                                              # type-check + client build + SSR prerender of public pages
npm run preview
```

### What `npm run build` produces

- `dist/` holds the SPA.
- Every public route is prerendered to `dist/<path>.html` for SEO, along with `sitemap.xml` and `robots.txt`.
- Prerendering fetches live data from `PRERENDER_API`. It defaults to `http://localhost:8000/api/v1`.

## 4. Mobile

```bash
cd mobile
flutter pub get
flutter run --dart-define=API_BASE=http://10.0.2.2:8000/api/v1 --dart-define=WEB_BASE=http://10.0.2.2:5173
```

`10.0.2.2` is the Android emulator's address for your machine. Use your LAN IP on a real device.

Release builds are covered in [DEPLOYMENT.md](DEPLOYMENT.md#mobile-apps).

## 5. Tests

```bash
# Backend: needs a database whose name contains "test" (the suite refuses anything else)
createdb praveshiq_test && psql praveshiq_test -c "CREATE EXTENSION IF NOT EXISTS vector"
cd backend && DATABASE_URL_TEST=postgresql+psycopg://postgres@localhost:5432/praveshiq_test pytest -q
ruff check app tests && bandit -q -r app && pip-audit -r requirements.txt

# Web unit tests
cd web && npm test

# End-to-end: API on :8000 against praveshiq_e2e, then preview on :4173
createdb praveshiq_e2e && psql praveshiq_e2e -c "CREATE EXTENSION IF NOT EXISTS vector"
cd backend && DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/praveshiq_e2e python scripts/load_e2e_fixtures.py
DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/praveshiq_e2e uvicorn app.main:app --port 8000 &
cd ../web && npm run build && (npm run preview &) && npm run e2e

# Mobile
cd mobile && flutter analyze && flutter test

# Load test
pip install locust
locust -f infra/loadtest/locustfile.py --host http://localhost:8000 --headless -u 300 -r 30 -t 2m
```

### About the E2E fixtures

`scripts/load_e2e_fixtures.py` loads **synthetic** records, clearly named "Test Medical College N". It refuses to run against any database whose name lacks `e2e` or `test`, so it can never pollute production.
