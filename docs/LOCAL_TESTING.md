# Run PraveshIQ on your computer with all the official data

Tested end to end from the release ZIP with Docker on 26 Dec 2026: build, migrations, seed, data load (1,081 colleges, 117,447 cutoff rows, 76,643 marks→AIR points, about 10 minutes), login and the main pages.

## You need

- Docker Desktop (Windows / macOS) or Docker Engine + Compose (Linux), about 6 GB free disk.
- Port 80 free on your computer.
- Python 3 only to generate two keys (no extra packages).

## 1. Start

```bash
cd PraveshIQ
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"                          # paste as SECRET_KEY
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"  # paste as DATA_ENCRYPTION_KEY
```

Open `.env` and set `SECRET_KEY`, `DATA_ENCRYPTION_KEY` and `POSTGRES_PASSWORD` (any password). Then:

```bash
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
docker compose -f infra/docker-compose.yml --env-file .env exec api alembic upgrade head
docker compose -f infra/docker-compose.yml --env-file .env exec api python manage.py seed
docker compose -f infra/docker-compose.yml --env-file .env exec api python manage.py create-superadmin --email admin@example.com
```

## 2. Load the official data

```bash
docker compose -f infra/docker-compose.yml --env-file .env cp data/official api:/app/official
docker compose -f infra/docker-compose.yml --env-file .env exec api python manage.py load-official-data --dir /app/official --verify-by admin@example.com
```

Check the counts:

```bash
docker compose -f infra/docker-compose.yml --env-file .env exec db psql -U praveshiq -d praveshiq -c "select (select count(*) from colleges) colleges, (select count(*) from cutoffs) cutoffs, (select count(*) from marks_rank_points) marks_rank"
```

Expected: `1081 | 117447 | 76643`. The same command also loads 36 draft state rule summaries (`select count(*) from state_rule_books` → 36).

## 3. Test in the browser (http://localhost)

| # | Where | Do | Expect |
|---|---|---|---|
| 1 | `/rank-predictor` | marks 600, category OBC, domicile MP → Estimate | AIR range, most likely rank, matching MBBS seats |
| 2 | "See all matching colleges" | change college type → Analyse | colleges grouped strong / competitive / aspirational with closing ranks |
| 2a | `/admission-analysis` | AIR 20000, OBC, domicile Karnataka, colleges in Madhya Pradesh, round 1 → Analyse | "Smart counselling & domicile advisory", "View MP rule book" (marked *Not yet verified*), MP state-quota seats shown as *Eligibility concern* |
| 2b | same page | "Round-wise table", next page, open a college, browser Back | table, page and filters come back exactly as they were |
| 2c | same page | tick "Eligible for NRI quota" → Analyse | NRI-quota seats appear |
| 2d | any page | "Ask AI Bot" (bottom right) → "MP me 15000 rank par govt college?" | answer from the rule books and database (full AI prose only with an AI key) |
| 3 | `/colleges` | state TN, type Government, course MBBS, search "Madras", then browser Back | count changes each time; Back undoes one step |
| 4 | a college page | change "Trend series" | closing-rank trend per year, source link at top |
| 5 | `/cutoffs` | year 2026, quota SQ, category OBC, state MP, sort "Closing" | official rows with source links; 2021 asks for a plan (anonymous sees 2 years) |
| 6 | `/register` | create a student account | lands on the student dashboard |
| 7 | student → My profile | fill marks, AIR, category, state → Save | dashboard readiness goes up |
| 8 | student → Admission analysis, Choice filling, Counselling tracker, Documents, Preparation | use each form | choice-filling and detailed analysis need a paid plan: as admin, All modules → Subscriptions → Add (user id, plan id of "premium", status active, start and end dates) |
| 9 | `/login` as admin | Admin dashboard | 1,081 colleges, 1,17,447 cutoff rows; Admin → Completeness & sources lists missing years/states |
| 9a | Admin → State rule books | pick a state, try the tester (domicile, AIR, round, NRI) | rules and live result; "Edit rule books" to correct and verify a state after checking its official bulletin |
| 9b | Admin → AI management | Add provider → Google Gemini or Anthropic | provider saved encrypted; "Test" needs your own API key |
| 10 | parent / mentor / counsellor | create via Admin → Users → Add staff (counsellor) or Register (parent, mentor) | each portal opens; parent sees a student only after the student approves in Settings → Family |

## Not available without your own keys

- AI mentor answers in data-only mode until an AI provider key is added (Admin → AI management).
- Online payments need Razorpay keys; email/SMS/WhatsApp/push need their providers; malware scanning needs ClamAV (`--profile security`). See [EXTERNAL_DEPENDENCIES.md](EXTERNAL_DEPENDENCIES.md).

## Stop / reset

```bash
docker compose -f infra/docker-compose.yml --env-file .env down        # stop, keep data
docker compose -f infra/docker-compose.yml --env-file .env down -v     # stop and delete the database
```
