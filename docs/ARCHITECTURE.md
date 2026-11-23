# Architecture

## Overview

PraveshIQ is a **modular monolith**: one FastAPI codebase with clear service boundaries, one PostgreSQL database and a Postgres-backed job queue.

- It fits the team size and traffic profile: spiky on result days, otherwise moderate.
- It keeps transactions simple, e.g. an order, its invoice and its entitlement are created in one commit.
- Any module (AI, imports, notifications) can later be split out behind the same service interfaces.

```
web (React SPA + prerendered public pages)   mobile (Flutter)
                     \                         /
                      └──── REST /api/v1 ─────┘
                                 │
     ┌───────────────────────────┴─────────────────────────────┐
     │ FastAPI app  (app/main.py)                              │
     │  api/v1: auth · public · student(me) · portals · admin  │
     │          webhooks                                       │
     │  core:   config · db · security · rbac · ratelimit ·    │
     │          audit · storage · errors                       │
     │  services: rank · eligibility · choice · importer ·     │
     │    documents · billing · notifications · counselling ·  │
     │    privacy · knowledge · analytics · collectors ·       │
     │    ai/{tools, orchestrator} · jobs                      │
     └──────────────┬─────────────────────────────┬────────────┘
           PostgreSQL 16 + pgvector          Redis (rate limits)
                    │
     worker (app.worker): imports, OCR, notifications, exports,
     source checks, model training · scheduler: periodic jobs
```

## Repository layout

```
backend/   app/{core,models,services,api}, alembic/, tests/, scripts/, manage.py
web/       src/{lib,components,pages}, scripts/prerender.mjs, e2e/
mobile/    lib/{core,widgets,features}, test/, android/, ios/
infra/     docker-compose.yml, nginx/, backup/, loadtest/
docs/      this documentation + openapi.json + screenshots/
```

## Data model (89 tables, `backend/app/models/`)

| Area | Main tables |
|---|---|
| Identity | `users`, `roles`, `auth_sessions`, `otp_codes`, `consents`, `guardian_links`, `audit_logs` |
| Reference | `states` (GST codes), `categories`, `quotas`, `exams`, `courses`, `counselling_authorities`, `subjects`, `chapters` |
| Admission data (all with provenance + verify/publish status) | `colleges`, `college_courses`, `cutoffs`, `seat_matrix`, `fee_records`, `marks_rank_points`, `exam_year_stats`, `qualifying_cutoffs`, `eligibility_rules`, `counselling_events`, `notices` |
| Data operations | `data_sources`, `source_documents` (archived official files + checksum), `import_jobs`, `import_changes`, `record_versions`, `model_versions` |
| Student | `student_profiles`, `saved_colleges`, `choice_lists`, `counselling_cases`, `case_events`, `student_documents`, `document_events`, `student_tasks`, `rank_predictions`, `study_plan_items`, `test_attempts` |
| Mentoring and CRM | `mentor_profiles`, `mentor_slots`, `bookings`, `mentor_assignments`, `recommendations`, `leads`, `tickets`, `ticket_messages` |
| Commerce | `plans`, `subscriptions`, `orders`, `payments`, `invoices`, `refunds`, `coupons`, `coupon_redemptions`, `credit_ledger`, `referrals`, `commissions`, `payouts`, `webhook_events`, `organizations` |
| AI | `ai_conversations`, `ai_messages`, `ai_memory`, `ai_providers`, `ai_tools`, `prompt_versions`, `ai_eval_cases`, `knowledge_chunks` (pgvector) |
| Platform | `jobs`, `notifications`, `notification_templates`, `notification_preferences`, `blog_posts`, `faqs`, `redirects`, `site_settings`, `integrations`, `analytics_events`, `data_requests` |

**Multi-exam by design:**

- `exam_code` and `course_code` are on every admission row.
- Eligibility rules are data (JSON conditions per authority, quota, category and course).
- Adding NEET PG, INI-CET or JoSAA means adding reference rows and importing data. No code changes are needed.

## Engines

### Rank estimation (`services/rank.py`)

1. **Build per-year curves.** For each year, take the published (marks → rank) points and normalise rank by that year's candidate count. Fit a monotone curve, interpolating log-rank linearly in marks.
2. **Estimate.** For a score, read each covering year's normalised rank, scale it to the expected candidate count, and take a recency-weighted median.
3. **Set the uncertainty band.**
   - The band is the larger of the between-year spread and the empirical error from **leave-one-year-out** evaluation in the same score band.
   - Floor: ±5%.
4. **Report confidence** from years covered, spread and point density.
5. **No extrapolation.** A score outside observed data returns `insufficient_data`.
6. **Versioning.** Models are versioned by a hash of their input dataset. Evaluation metrics (MAPE, interval coverage) are stored and shown on the public methodology page.

### Eligibility and admission analysis (`services/eligibility.py`)

1. **Eligibility check.**
   - Eligibility rules: domicile, category, PwD, minimum percentile, age, nationality, course and quota.
   - Rules are evaluated per (authority, quota, category) route.
   - Routes the student is not eligible for are explained, not hidden.
2. **Rank comparison.** For each eligible route and college, compare the student's rank with verified closing ranks by year and round.
3. **Classification** (thresholds are documented in code):
   - `strong_match`, `competitive`, `aspirational`
   - `eligibility_concern`, `not_eligible`
   - `insufficient_data`, `unlikely`
4. **Evidence.** Every option carries the closing ranks and the source documents behind it.

### Choice-list builder (`services/choice.py`)

**Seven strategies:**

- `preference_first`: your preferred colleges first.
- `budget_first`: options within budget first, lowest cost first.
- `government_first`: government and central institutions first.
- `location_first`: preferred states first.
- `historical_rank`: most competitive first, so a better option is never placed below a safer one.
- `broad`: every eligible option, for maximum coverage.
- `custom`: your own order.

**Validation:** duplicates, ineligible routes, missing safety options, budget overruns and the authority's choice limit.

**Scenario simulation:** "what if my rank changes ±x%?" re-runs the classification.

### Import engine (`services/importer.py`)

Pipeline: parse (CSV, XLSX, JSON, PDF tables, ZIP) → map → validate → dedupe → upsert → `import_changes` → rollback.

### Documents (`services/documents.py`)

1. **Safety checks:** type sniffing, active-content scan, EXIF strip, optional ClamAV.
2. **Read:** Tesseract OCR (English + Hindi).
3. **Extract:** name, DOB, roll number, category and certificate date.
4. **Cross-check:** against the profile and other documents, e.g. name mismatch or an expired income certificate.
5. **Human review queue.**

### Billing (`services/billing.py`)

- **Quote → order → gateway order → signature verify / webhook → fulfil (entitlement) → invoice.**
  - GST is split as CGST/SGST or IGST by place of supply.
- **Refunds** create credit notes.
- **Coupons** support validity, limits, per-user use and plan scope.
- **Referral rewards** go to a credit ledger.
- **Mentor commissions** accrue as payouts.

### AI mentor (`services/ai/`)

- **Manual tool loop with the Anthropic SDK.**
  - The system prompt forbids inventing numbers.
  - 15 tools (search colleges, get cutoffs, analyse rank, check eligibility, profile, deadlines, documents status, knowledge search, …) each run the same permission checks as the API.
  - Tool results are wrapped in a data notice (prompt-injection hardening).
  - Answers cite the tool data they used.
- **Fallback:** provider failover across the configured `ai_providers`, then `tools_only` mode with no generation.
- **Limits and governance:**
  - Per-plan daily quotas.
  - Token and cost accounting per message.
  - Prompt versions and evaluation cases are managed in admin.
  - AI memory is consent-gated.

### Jobs (`services/jobs.py`, `app/worker.py`)

- **Queue:** a Postgres table claimed with `FOR UPDATE SKIP LOCKED`.
- **Retries:** exponential backoff, then dead-letter after `max_attempts`.
- **Recovery:** a reaper requeues jobs from crashed workers.
- **Duplicates:** prevented with dedupe keys.
- **Scheduling:** the scheduler enqueues periodic jobs (reminders, subscription expiry, scheduled posts) and due source checks.

## Web app

- **Stack:** Vite + React 18 + React Router 7 + TanStack Query.
- **Code splitting:** each portal is a lazy chunk, so the public bundle stays small.
- **SEO:**
  - `scripts/prerender.mjs` renders every public route (home, tools, colleges and their detail pages, guides, legal) with live API data to static HTML, plus `sitemap.xml` and `robots.txt`.
  - The client hydrates prerendered pages and renders portal routes as an SPA.
  - `react-helmet-async` provides titles, meta, canonical, Open Graph and JSON-LD.
- **Auth:**
  - The access token is held in memory.
  - Refresh happens silently with single-flight de-duplication.
  - Portal routes are guarded by role and permission.
- **Accessibility:** labelled inputs, keyboard navigation, focus rings, `prefers-reduced-motion`, and colour contrast at AA.

## Mobile app

- **Stack:** Flutter with `material_ui`, `go_router` (StatefulShellRoute with bottom navigation), `dio` and `flutter_secure_storage`.
- **API client:** a single-flight refresh and bounded retries for GET requests when offline. An offline banner shows connectivity status.
- **Features:**
  - Dashboard, college search and detail, compare, rank, analysis, cutoffs, seat matrix.
  - Documents (camera, gallery, file picker), choice lists, counselling tracker.
  - AI mentor with voice input/output.
  - Mentors and booking, plans/payments (via web checkout), notifications, support, settings and privacy.
