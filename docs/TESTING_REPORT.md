# Final testing report

- **Date:** 2026-11-23, re-run 2026-12-10 after the official-data import and the UI merge.
- **Environment:** Linux container (4 vCPU), PostgreSQL 16.10 + pgvector, Redis 7, Python 3.13, Node 22, Flutter 3.50.1, Chromium (Playwright).

## Summary

| Suite | Result | Command |
|---|---|---|
| Backend unit + integration + security (pytest), incl. loading all official data files (MCC, MP, Rajasthan, West Bengal, Maharashtra, Gujarat, Odisha, Chhattisgarh, Telangana, Andhra Pradesh, Himachal Pradesh, Uttarakhand, Puducherry, Tamil Nadu, UP, Haryana, Bihar, NTA) | **99 / 99 passed** (24 Dec; the 2 OCR tests need the `tesseract` binary, installed with `apt-get install tesseract-ocr tesseract-ocr-hin`) | `cd backend && pytest -q` |
| Backend lint (ruff) | clean | `ruff check app tests` |
| Backend static security (bandit, medium+high) | **0 issues** | `bandit -q -r app -ll` |
| Python dependency audit (pip-audit) | **0 known vulnerabilities** | `pip-audit -r requirements.txt` |
| Web type-check (tsc) | clean | `npm run typecheck` |
| Web unit tests (Vitest) | **8 / 8 passed** (25 Dec, with the modal focus test) | `npm test` |
| Web production build + SSR prerender | 38 pages, 0 data errors, sitemap 38 URLs | `npm run build` |
| npm dependency audit | **0 vulnerabilities** | `npm audit` |
| End-to-end, desktop + mobile (Playwright) through nginx with production CSP | **12 / 12 passed**, 0 CSP violations (re-run 24 Dec against `vite preview` with the new Back-button journey: **13 / 13**; again 25 Dec with the counsellor case-page check: **13 / 13**) | `E2E_BASE_URL=http://localhost:8088 npm run e2e` |
| Flutter static analysis | no issues | `flutter analyze` |
| Flutter widget + client tests | **5 / 5 passed** | `flutter test` |
| Load test (Locust, 300 users, 2 min) | **24,897 requests, 0 failures, p95 170 ms, 209 req/s** | see [Load test](#load-test) |
| Encrypted backup → restore | row counts identical after restore | see [Backup / restore](#backup--restore) |

> The E2E and load tests run against an isolated database loaded with **synthetic fixtures** (`scripts/load_e2e_fixtures.py`: "Test Medical College 0–7", made-up numbers, refuses non-test databases). These records exist only to exercise the software. They are not admission data and are never shipped.

## Filters, search and Back button on the real data (24 Dec)

All official data files were loaded into a scratch database (1,081 colleges, 117,447 cutoff rows, 76,643 marks→rank points) and checked through the API and in Chromium:

- **API:** 253 checks. Each college / cutoff / seat-matrix filter (every state, type, course, round, quota, category, rank range, search, sort direction, pagination, invalid input → 422) returns only rows that match it.
- **Browser:** 55 checks. College finder filters, search, sort, pagination, detail page and Back to the list; cutoff explorer (6 filters, search, sort, then Back through every step); compare; rank predictor for five score / category / domicile cases; admission analysis with its classification filter; state and public pages.

Fixed in this pass:

- **Search boxes:** each keystroke added a history entry, so Back deleted the search one letter at a time. Typing now updates one entry, and the request waits 300 ms after the last key.
- **Rank predictor and admission analysis:** opening a college and pressing Back emptied the result and reset category and state. The submitted inputs now live in the URL, so Back and refresh show the same result.
- **Course filter and "match my rank":** these found nothing on the real data, because official files carry cutoffs but no intake rows. A college now counts as offering a course when its published cutoffs show it. Rank matching uses each college's own latest year and regular rounds only, as the admission analysis does.
- **Name sort:** ignores letter case, and empty values sort last.
- **College trend:** uses each year's last regular round, not a stray round.
- **Filtered URLs opened directly** (e.g. `/colleges?state=TN`): these no longer raise hydration errors.

Data limits seen on the real data, not code faults: official files carry no fees, hospital beds, hostel, bond, established year or city, and no seat matrix, so those filters show an explanatory empty state.

## Merge of the reviewed ZIP: state rule books, Gemini, chat widget (26 Dec)

Merged from the uploaded ZIP into the current code (3-way merge on the commit it was based on), keeping the official data and all earlier fixes:

- **State rule books:** new `state_rule_books` table (migration plus a merge migration, so databases created from either branch upgrade), public `/public/rule-books`, `/public/rule-books/{state}`, `/…/advisory`, the rule-book card on college/state pages and in the analysis, Admin → State rule books with a live tester, and an AI tool for the mentor.
- **Analysis inputs:** domicile, colleges-in-state, counselling round, counselling track and NRI eligibility; all kept in the URL so Back and refresh restore them. Round-wise table (R1 / R2 / R3-mop-up / stray) next to the detailed cards, with paging.
- **College page:** year- and category-wise opening/closing rank table with a year filter.
- **AI:** Google Gemini as a provider (env or Admin), public chat widget, student "AI note".

Changed while merging:

- The 36 rule summaries are drafts (not taken from a specific brochure; e.g. AP's authority was named after the former university name). They load as **published but unverified**, are labelled "Not yet verified" with a warning, and an unverified rule only **warns**; it never excludes a seat. Verified books are kept when the seeder runs again. Authorities are mapped to the codes the official cutoffs use (e.g. `DME_MP` → `MP_DME`).
- Not merged: an OCR fallback that, when Tesseract is missing, returned the *previous* document's text as the result for a new upload (one student's document text could appear on another's), together with its test hook.
- Not merged: `seed_demo_data.py` (formula-generated cutoffs published as real), `seed_mp_pilot.py` (hand-typed cutoffs without a source document), local Windows scripts, and a fake "rule book reference" source document per state.
- The counselling round decides rule access only; it no longer filters out the cutoff rows of other rounds (which emptied the result).
- Rank predictor: marks outside the published range still return "no extrapolation" (the ZIP clamped them to the nearest point); the easy/medium/hard-paper scenarios and a per-year difficulty index were kept, labelled as derived.
- Analysis: counts now cover every option and each group lists up to 300, so a long strong-match list no longer hides the competitive and aspirational ones.

Results: backend **110 / 110** (3 new tests: unverified rule never excludes, seeder keeps verified books and maps authorities, per-group listing), Vitest 8 / 8, E2E **13 / 13** (journey B extended: round + NRI in the URL, round-wise table and Back). Checked on the full official data: analysis 0.07–1.1 s, no horizontal scroll on phone or desktop.

## Fresh install from the release ZIP with Docker (26 Dec)

The ZIP was unpacked and run with the README steps (`docker compose up --build`, migrations, seed, super admin, `load-official-data`): 1,081 colleges, 117,447 cutoff rows and 76,643 marks→AIR points loaded in about 10 minutes, matching the scratch database. A browser check on http://localhost passed (rank predictor, college finder, cutoffs, admin login and dashboard, student registration, no page errors). Backend suite: **103 / 103**. Three faults found and fixed:

- **API did not start with the shipped `.env.example`:** `CORS_ORIGINS=a,b` was parsed as JSON. The list is now split on commas (JSON is still accepted).
- **Docker kept inline comments as values:** e.g. `SMS_PROVIDER=   # msg91 | twilio` became the value `# msg91 | twilio` and failed validation; `CLAMAV_HOST` and `BACKUP_PASSPHRASE` got junk too. Comments in `.env.example` are now on their own lines, and a test enforces it.
- **502 after the API container was recreated:** nginx resolved `api` once at start-up. It now resolves through Docker's DNS on each request.

## Found while recording the full product demo (25 Dec)

Every page and form was driven in Chromium for all six roles (public visitor, student, parent, mentor, super admin, counsellor) on the real data. Three faults turned up and are fixed:

- **Pop-up forms lost focus while typing.** Every modal re-ran its open effect on each keystroke, so focus jumped back to the button that opened it, then to the first field. Typing into the second field of any modal (e.g. Year in "New choice list") went wrong. The close callback is now kept in a ref. Vitest `modal.test.tsx` fails on the old code.
- **Counsellor case page crashed** as soon as the student had any document: the API sends the document list, the page expected status counts. The page now counts by status. The E2E counsellor journey opens a case whose student has a document; it fails on the old code.
- **"Add staff" said "Please correct the highlighted fields" but highlighted nothing.** Field errors (e.g. an invalid email) now show under the field.

## Backend tests (80)

| File | Tests | Covers |
|---|---|---|
| `test_auth_security.py` | 17 | Registration and consent, password policy, Argon2, login lockout (423), refresh rotation and **reuse detection**, token-version revocation, OTP hashing/expiry/limits, TOTP MFA, session list/revoke, RBAC denials, rate limiting |
| `test_engines.py` | 12 | Rank curve monotonicity, normalisation, leave-one-year-out evaluation, **no extrapolation**, insufficient-data path; eligibility rules (domicile, category, PwD, percentile); classification; choice strategies, validation, simulation |
| `test_import_admin.py` | 11 | CSV/XLSX/JSON/ZIP/PDF-table imports, mapping, validation errors CSV, dedupe/upsert, **rollback**, imports can't self-publish, verify-before-publish, generic admin CRUD + history + restore, college alias matching and "did you mean" |
| `test_billing.py` | 10 | GST split (CGST+SGST vs IGST), coupons, checkout **signature verification** (forged rejected), idempotency, webhook signature + de-duplication + amount check, invoice numbering per FY, refunds and credit notes, referrals and fraud flags, commissions |
| `test_docs_ai_jobs.py` | 9 | Upload type sniffing (extension mismatch), **active PDF rejected**, EXIF strip, OCR cross-checks, never auto-verified; AI mentor tool permissions, data-only fallback, quotas; job retry/backoff/dead-letter/reaper |
| `test_official_data.py` | 7 | Haryana/Bihar converters (header-based columns, both Bihar layouts, management/NRI never merged into open seats, no names in output), NTA category mapping, loader provenance + reviewer permission + idempotency, state-category and NRI-quota rules, **the shipped `data/official` files import with zero rejected rows** |
| `test_portals_public.py` | 14 | Public endpoints (published+verified only), parent guardian scopes, mentor and counsellor isolation, **DPDP export, consent withdrawal and erasure** (incl. tickets, predictions), admin dashboard live figures, health/ready, forwarded-IP spoofing blocked, admin test notification reports real status |

## End-to-end journeys (Playwright, 12)

The E2E suite runs against the production build served by nginx, using the repository's `nginx.conf` and security headers (strict CSP). Every test fails if the browser logs a CSP violation.

1. Home → rank predictor → admission analysis (anonymous).
2. College finder: filters, URL-driven pagination, detail page, compare.
3. Cutoff explorer: server-side filters and sort.
4. SEO: prerendered HTML has a unique title, canonical and JSON-LD; sitemap and robots.
5. Contact form validation and submit.
6. 404 page.
7. Student journey: login, profile, save college, choice list, counselling tracker, AI mentor, logout.
8. Document upload with validation.
9. RBAC: student cannot open admin.
10. Admin: CSV import → validate → import → verify → publish → export.
11. Parent requests access; counsellor portal opens.
12. Mobile viewport (Pixel 7): responsive navigation, no horizontal scroll, login and dashboard.

**Stability:** run three consecutive times through nginx with no failures or flakes, plus a final run after the last changes.

## Load test

`infra/loadtest/locustfile.py`, run headless:

- 300 users, ramp 30/s, 120 s.
- 4:1 anonymous visitors to signed-in students.
- Each simulated user sends its own client address, as nginx would.
- API: uvicorn with 4 workers on the same 4-vCPU container as Postgres, Redis and the load generator, so these are conservative numbers.

| Endpoint | Requests | Failures | p50 ms | p95 ms | p99 ms | req/s |
|---|---|---|---|---|---|---|
| GET /public/colleges (search) | 6,519 | 0 | 18 | 150 | 350 | 54.7 |
| GET /public/colleges/:slug | 4,992 | 0 | 25 | 160 | 300 | 41.9 |
| GET /public/cutoffs | 3,313 | 0 | 20 | 150 | 340 | 27.8 |
| POST /public/rank/predict | 3,253 | 0 | 24 | 160 | 390 | 27.3 |
| POST /public/eligibility/analyse | 1,697 | 0 | 32 | 180 | 460 | 14.2 |
| GET /public/reference | 1,723 | 0 | 17 | 120 | 300 | 14.4 |
| GET /me/dashboard | 1,634 | 0 | 51 | 310 | 570 | 13.7 |
| GET /me/notifications | 1,169 | 0 | 16 | 140 | 310 | 9.8 |
| GET /me/profile | 537 | 0 | 14 | 140 | 310 | 4.5 |
| POST /auth/login (Argon2, by design slow) | 60 | 0 | 470 | 690 | 700 | 0.5 |
| **Total** | **24,897** | **0 (0.00%)** | **23** | **170** | **400** | **208.8** |

**Finding fixed during load testing:**

- The first run, with all users on one IP, showed per-endpoint limits (30/min for rank and eligibility) firing as designed.
- While investigating, I found the API trusted `X-Forwarded-For` from any client, which would let anyone bypass rate limits by spoofing the header.
- Fix: the header is now honoured only from `TRUSTED_PROXIES` (`app/core/deps.py`). A regression test was added, and uvicorn's blanket `--forwarded-allow-ips *` was removed.

**Capacity note.**

- **Measured:** about 200 req/s (roughly 2,000 to 3,000 concurrent browsing users) on a single small box with p95 under 200 ms.
- **For result-day peaks:**
  - Put a CDN in front of the prerendered public pages.
  - Run 2+ API replicas behind the load balancer and use PgBouncer.
  - Re-run this test against staging with production-size data.

## Backup / restore

- **Run:** `infra/backup/backup.sh` (AES-256 + PBKDF2, SHA-256 checksum, passphrase from file), then `restore.sh` into a fresh database with the checksum verified first.
- **Result:** row counts identical, `cutoffs` 204 = 204 and `users` 6 = 6.

## Security checks performed

- **Headers:** CSP, X-Frame-Options, nosniff, Referrer-Policy and Permissions-Policy are present on every nginx location, including cached assets. This was a bug found and fixed: a location-level `add_header` silently dropped the inherited headers.
- **Internal endpoints:** `/api/v1/metrics` is restricted to private networks at nginx. API docs are disabled in production.
- **Secrets:** no real secrets, `.env` files or keystores in the repository or the ZIP. Only `.env.example`, with empty values.
- See [SECURITY.md](SECURITY.md) for the full control list and the DPDP mapping.

## Screenshots

Captured at 1440×900 (and Pixel 7) from the production build through nginx. Data shown is the synthetic test fixture.

| | |
|---|---|
| ![Home](screenshots/01-home.png) Home | ![Rank predictor](screenshots/02-rank-predictor.png) Rank predictor: range, confidence, sources, disclaimer |
| ![Admission analysis](screenshots/03-admission-analysis.png) Admission analysis | ![College finder](screenshots/04-college-finder.png) College finder |
| ![College detail](screenshots/05-college-detail.png) College detail with cutoff history | ![Pricing](screenshots/06-pricing.png) Plans |
| ![Student dashboard](screenshots/07-student-dashboard.png) Student dashboard | ![Choice lists](screenshots/08-choice-lists.png) Choice filling |
| ![Documents](screenshots/09-documents.png) Documents | ![AI mentor](screenshots/10-ai-mentor.png) AI mentor (data-only mode, no API key in test) |
| ![Admin](screenshots/11-admin-dashboard.png) Admin overview (live DB figures) | ![Imports](screenshots/12-admin-imports.png) Import centre |
| ![Mobile web](screenshots/13-mobile-web-home.png) Mobile web | |

## Official data check (10 Dec 2026)

`manage.py load-official-data --verify-by …` was run on a fresh migrated database: 5,315 rows in 10 files, each attached to its source document. A second run inserted and updated nothing (idempotent).

Spot checks against the source lists:

| Check | Result |
|---|---|
| Shaheed Hasan Khan Mewati Govt MC, MBBS, Haryana state quota, GEN, R2 closing | 14,223. The earlier ZIP showed 10,52,619 because management/NRI seats had been merged into GEN |
| PMC Patna, MBBS, Bihar UGMAC, EBC final closing | 7,380 (20 seats) |
| Marks → AIR points | 4,797 points, scores 127–695, **0 inversions** (a higher score never has a worse rank) |
| API: 650 marks | AIR range 22,809 – 30,859, confidence *low* (only 2024 data) |
| API: AIR 12,000, GEN, Haryana domicile | Mewat Govt MC (14,223) and Agroha (15,605) at the top. No NRI seats shown unasked |
| API: AIR 9,000, OBC + Bihar EBC, Bihar domicile | NMC Patna EBC (10,912) at the top. With Haryana domicile the Bihar EBC list is not applied |

## Not tested here, and why

| Item | Reason | How to verify |
|---|---|---|
| Real admission data accuracy | No official data was imported: the official portals are unreachable from this build environment, and fabricating data is prohibited | Import via the Import Centre, verify, then run `train-rank-model` and check the methodology page's evaluation metrics |
| Live Razorpay payment | No merchant keys. Signature, webhook and invoice logic are covered by tests using Razorpay's documented HMAC scheme | Test-mode keys → complete a test payment and refund |
| Live SMS / email / WhatsApp / push delivery | No provider credentials. Tests confirm these are recorded as `skipped` with the reason, never as sent | Admin → System & integrations → Send a test notification to yourself |
| Claude-generated answers | No API key in the test environment. The tool loop, permissions and data-only fallback are tested | Set `ANTHROPIC_API_KEY`, ask the AI mentor, check the citations |
| Android APK / iOS build on this machine | `dl.google.com` (Android SDK) is blocked here, and iOS needs macOS/Xcode. Flutter analyze and tests pass; CI (`.github/workflows/ci.yml`) builds the APK and an unsigned iOS build | GitHub Actions run, or `flutter build apk` locally |
| ClamAV scanning | Daemon not running in tests. The integration is coded and the absence is reported | `docker compose --profile security up -d clamav` |
| Cross-browser (Firefox, Safari) | Only Chromium is installed | Add `firefox` and `webkit` projects to `playwright.config.ts` |
