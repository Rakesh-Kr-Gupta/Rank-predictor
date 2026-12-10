# PraveshIQ — AI admission intelligence platform

PraveshIQ helps NEET UG aspirants and their parents go from a score to a college seat with evidence at every step.

- **Rank prediction:** estimated AIR ranges, not single numbers.
- **Admission data:** round-wise cutoffs and seat matrices.
- **Planning:** eligibility rules, college comparison and choice-list strategy.
- **Documents and help:** document checks, counselling tracking and an AI mentor that answers only from verified, source-linked data.

The data model and engines are exam-agnostic. NEET PG, INI-CET, BDS, AYUSH, Nursing and Engineering (JoSAA) are configuration and data, not new code.

> **Admission data:** the database seed contains none. `data/official/` ships converted official files:
> - NTA exam statistics and qualifying cut-offs, 2019–2026;
> - Haryana and Bihar 2024 state-counselling closing ranks;
> - 4,797 marks→AIR points.
>
> Each file records its source document and checksum. Load them with `cd backend && python manage.py load-official-data --verify-by <reviewer email>`.
> Everything not yet imported (MCC AIQ, other states, other years, fees) shows an honest "no verified data yet" state.
> See [data/official/README.md](data/official/README.md) and [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## What's in the box

| Part | Stack | Path |
|---|---|---|
| API + background worker | Python 3.12, FastAPI, SQLAlchemy 2, PostgreSQL 16 (+pgvector), Redis, Alembic | `backend/` |
| Website + student / parent / mentor / counsellor portals + admin panel | React 18, Vite 6, React Router 7, TanStack Query, Tailwind; prerendered public pages for SEO | `web/` |
| Android + iOS app | Flutter 3.50 (Material UI package), dio, go_router, secure storage | `mobile/` |
| Deployment | Docker Compose, nginx (TLS, CSP, caching), encrypted backups, CI | `infra/`, `.github/` |

**Main modules:**

- **Admission intelligence:** rank predictor with confidence bands and model evaluation; eligibility engine (rule-based by authority, quota, category and domicile); admission analysis (strong match / competitive / aspirational / eligibility concern); college finder and compare.
- **Admission data views:** cutoffs (round-wise), seat matrix with version diffs, fees calculator.
- **Counselling:** choice-filling builder with 7 strategies, validation and scenario simulation; counselling tracker; official schedule with reminders.
- **Documents:** upload with malware/format checks, OCR, cross-checks and human review.
- **AI mentor:** Claude with 15 permission-checked data tools and a data-only fallback mode; mentor marketplace with booking.
- **Users and roles:** parent access (DPDP guardian consent, scoped); counsellor CRM; support tickets.
- **Revenue:** plans and entitlements, Razorpay checkout with verified webhooks, GST invoices and credit notes, coupons, referrals with fraud flags, mentor commissions and payouts.
- **Admin:** generic CRUD for ~50 resources, Import Centre (CSV/XLSX/JSON/PDF/ZIP → map → validate → dedupe → publish → rollback), data completeness and missing-data report, source monitoring, review queues, RBAC, audit log, jobs and dead-letter queue, notifications, CMS, SEO.
- **Privacy and preparation:** DPDP consents, export and erasure; preparation (NCERT chapters, question bank, mock tests).

## Quick start (local)

```bash
cp .env.example .env            # then fill SECRET_KEY, DATA_ENCRYPTION_KEY, DB password
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
docker compose -f infra/docker-compose.yml exec api alembic upgrade head
docker compose -f infra/docker-compose.yml exec api python manage.py seed
docker compose -f infra/docker-compose.yml exec api python manage.py create-superadmin --email you@example.com
```

Open http://localhost. API docs (non-production only) are at http://localhost/api/v1/docs.

Full instructions: [docs/SETUP.md](docs/SETUP.md) (development without Docker, mobile) and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) (production, SSL, backups, monitoring, rollback, app-store builds).

## Documentation

| Doc | What |
|---|---|
| [docs/SETUP.md](docs/SETUP.md) | Developer setup, env vars, seeding, running tests |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production deployment, SSL, scaling, backups, monitoring, rollback, mobile release |
| [docs/API.md](docs/API.md) + [docs/openapi.json](docs/openapi.json) | API overview, auth, errors, all 215 operations |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, data model, engines, jobs |
| [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) | Data policy, official sources, import workflow, **current missing-data report** |
| [docs/SECURITY.md](docs/SECURITY.md) | Security controls, DPDP compliance, incident response |
| [docs/EXTERNAL_DEPENDENCIES.md](docs/EXTERNAL_DEPENDENCIES.md) | Every credential / paid service and what happens without it |
| [docs/BRANDING.md](docs/BRANDING.md) | Logo, colours, typography, voice |
| [docs/PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md) | Non-technical product guide in Hinglish: features, users, revenue, admin, launch steps |
| [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md) | Final test report with results, load test, screenshots, limitations |

## Disclaimer built into the product

Rank ranges and admission classifications are estimates from published historical data. They are not official ranks, admission probabilities or guarantees. Official counselling authorities' rules and notices always prevail.
