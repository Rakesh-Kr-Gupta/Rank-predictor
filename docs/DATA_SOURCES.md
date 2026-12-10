# Admission data: policy, sources, import workflow and missing-data report

## Policy (enforced in code, not just documented)

1. **No invented numbers.** Ranks, cutoffs, seats, fees, bonds, stipends and dates come only from official documents or authorised imports. The database seed creates **none** of them. Converted official files live in `data/official/` (each with its source document and checksum) and are loaded through the Import Centre pipeline.
2. **Verify before publishing.** Every admission row has `verification_status` (`unverified → verified | rejected`) and `publish_status` (`draft → published | archived`). Public, student and AI endpoints read **only** rows that are `verified` **and** `published`.
   - The API refuses to publish an unverified row (`publish_after_verify`).
   - The verifier is recorded (`verified_by_id`, `verified_at`).
3. **Provenance on every row.** `source_document_id` points to an archived copy of the official file: URL, publisher, fetch time, SHA-256 checksum and stored bytes. Each row also carries the `import_job_id` that created it and a `version`.
4. **Full history.** Every change writes a `record_versions` entry. Every import writes `import_changes` (old/new values), so a whole batch can be rolled back.
5. **Gaps are shown, never filled.** Missing years or states appear as "no verified data", in the UI and in the AI mentor's answers. The rank engine does not extrapolate beyond observed marks.
6. **Respectful collection.**
   - Source monitoring checks `robots.txt` and refuses disallowed URLs (`robots_disallowed`).
   - It uses a descriptive user-agent and rate-limited, admin-triggered checks.
   - It never bypasses logins, CAPTCHAs or other access controls.
   - It downloads only public documents.

## Official sources (seeded; monitoring is off until a data admin enables it)

| Source | URL | Provides |
|---|---|---|
| NTA — NEET (UG) | https://neet.nta.nic.in | Results, qualifying percentiles, information bulletins, candidate counts |
| Medical Counselling Committee | https://mcc.nic.in | AIQ / deemed / central institutions: schedules, seat matrix, round-wise allotments |
| National Medical Commission | https://www.nmc.org.in | Recognised colleges, annual intake |
| NBEMS | https://natboard.edu.in | NEET PG / MDS |
| AIIMS Examinations | https://www.aiimsexams.ac.in | INI-CET |
| Ministry of Ayush — AACCC | https://aaccc.gov.in | AYUSH counselling |
| JoSAA | https://josaa.nic.in | Engineering (IIT/NIT/IIIT) counselling |

**State counselling authorities** (DME/CET cells of each state) are added in Admin → All modules → Counselling authorities, with their own source URL. Their portals change every year, so they are not hard-coded.

> **No public government API exists** for any of these datasets as of this writing. They are published as PDF, HTML and XLSX files. PraveshIQ therefore ingests documents. It does not claim or call any official API.

## Import workflow (Admin → Import Centre)

1. **Upload.**
   - Formats: CSV, XLSX, JSON, a text-based PDF (tables extracted with pdfplumber), or a ZIP of these.
   - Choose the dataset: colleges, cutoffs, seat matrix, fees, marks-vs-rank, exam statistics, counselling events, eligibility rules, questions…
   - Attach or select the **source document**.
2. **Map columns.**
   - Auto-suggested from header names and known aliases (e.g. `institute_name` → college). Adjust any column before validating.
3. **Validate.**
   - Type and range checks: rank ≥ 1, opening ≤ closing, seats ≥ 0, year in range.
   - Reference checks: college, course, category, quota and state codes exist.
   - Duplicate detection within the file and against the database.
   - College references match on official code, slug, name, name + state, or any of the college's `alt_names`. Unmatched names get "did you mean" suggestions.
   - Errors are downloadable as CSV.
4. **Commit** runs as a background job. It upserts by natural key (e.g. year + college + course + authority + quota + category + round), records each change and leaves rows `unverified`/`draft`.
5. **Verify.** A second person with `data:verify` spot-checks the rows against the archived source document and marks the batch verified.
6. **Publish** (`data:publish`). Live within seconds. Re-run `python manage.py train-rank-model` after marks-vs-rank imports.
7. **Rollback** is available at any time: it restores previous values for every row the batch touched.

## Missing-data report — current state (10 Dec 2026)

`data/official/` holds the datasets that could be obtained and checked so far. Load them with `python manage.py load-official-data`. Details, mapping rules and exclusions are in [`data/official/README.md`](../data/official/README.md).

| Dataset | Years available | Source | Still missing |
|---|---|---|---|
| Exam statistics (registered, appeared, qualified) | **2019–2026** | NTA *Key Data Points* | 2017–2018 (CBSE-run years) |
| Qualifying cut-offs by category (incl. PwD) | **2019–2026** | NTA / PIB press releases; 2022–23 from a secondary copy | 2017–2018 |
| Marks → AIR points (rank predictor) | **2024** (4,797 points) | Haryana round-2 allotment list | All other years. The predictor works, but with *low* confidence until ≥ 3 years are loaded |
| Cutoffs: Haryana state counselling | **2024** (R1, R2) | UHSR allotment list (docx copy) | 2017–2023, 2025–2026 |
| Cutoffs: Bihar UGMAC | **2024** (final) | BCECE admitted list (docx copy) | Female-reserved seats; other years |
| Cutoffs: MCC All-India Quota | none | mcc.nic.in (46 PDFs catalogued) | 2019–2026: site blocked from the build environment |
| Cutoffs: other states | none | state portals | all |
| Seat matrix, fees, college details | none | MCC, NMC, state fee notices | all |

**Why the rest is missing:**
- The build environment cannot reach `*.nic.in`, `*.gov.in`, state portals or the Internet Archive. The network policy refuses them.
- Nothing is filled in by hand or estimated.

**What users see meanwhile:**
- **Rank predictor:** an AIR range with *low* confidence, labelled with the years used.
- **College analysis:** Haryana and Bihar state-quota seats only. NRI and minority seats appear only when the student asks for them.
- **Gaps:** shown as "no verified data", never as numbers.

### First-load plan (recommended order)

| # | Dataset | Source | Effort |
|---|---|---|---|
| 1 | Colleges + MBBS/BDS intake | NMC college list (XLSX/PDF) | ~1 day incl. de-duplication |
| 2 | NEET UG exam statistics (appeared, qualified, cutoff percentiles) 2016–2025 | NTA press releases / result notices | hours |
| 3 | Marks-vs-rank points | NTA results statistics, **only if officially published**; otherwise leave the rank predictor in `insufficient_data` | depends on availability |
| 4 | MCC round-wise allotment / closing ranks, last 5 years | MCC "Results" PDFs → PDF import | 2–4 days |
| 5 | MCC seat matrix per round | MCC seat matrix PDFs | 1–2 days |
| 6 | Fees, bond, stipend | MCC/state fee notices, college prospectuses | ongoing |
| 7 | State quota cutoffs | Each state DME/CET portal | per state |
| 8 | Older years (back to 2011) | Same sources where archives exist; NEET started 2013 (AIPMT before; treat as a separate exam code) | as available |

Each step goes through the same verify → publish gate.

## How to enable collection from this environment

To run collection and source monitoring inside this hosted environment, allow these hosts in its network settings:

- `neet.nta.nic.in`
- `mcc.nic.in`
- `www.nmc.org.in`
- `natboard.edu.in`
- `www.aiimsexams.ac.in`
- `aaccc.gov.in`
- `josaa.nic.in`
- the relevant state portals

In production, no change is needed: the server has normal internet access.
