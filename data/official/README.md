# Official NEET-UG data (converted, ready to import)

Every file here was converted from a published document by `backend/scripts/official_data.py`.
`manifest.json` lists each file with its dataset, its row count and its source: title, publisher, URL, reliability and the SHA-256 of the file that was converted.

- **Nothing is estimated.** Values not printed in the source are left empty.
- **No personal data.** Candidate names, roll numbers and application IDs are never written. The files hold only:
  - per-seat-group aggregates: opening rank, closing rank, seats allotted;
  - anonymous (NEET score, AIR) pairs.

## What is here

| File | Dataset | Rows | Years | Source | Reliability |
|---|---|---|---|---|---|
| `nta_exam_stats.csv` | Exam statistics (registered, appeared, qualified) | 8 | 2019–2026 | NTA *Key Data Points of NEET (UG)* | official |
| `nta_qualifying_cutoffs_2019.csv` | Qualifying cut-offs by category | 8 | 2019 | PIB press release, 05 Jun 2019 | official |
| `nta_qualifying_cutoffs_2020_2021.csv` | 〃 | 20 | 2020–2021 | NTA press release, 01 Nov 2021 | official |
| `nta_qualifying_cutoffs_2022_2023.csv` | 〃 | 20 | 2022–2023 | NTA press release, copy hosted by medicaldialogues.in | **secondary** |
| `nta_qualifying_cutoffs_2024_2026.csv` | 〃 | 30 | 2024–2026 | NTA *Key Data Points* | official |
| `hr_2024_colleges.csv` | Colleges (Haryana) | 21 | 2024 | Haryana Round-2 allotment list (UHSR) | **secondary** (docx copy) |
| `hr_2024_cutoffs.csv` | Closing ranks: Haryana state counselling, Round 1 + Round 2 | 250 | 2024 | 〃 | **secondary** |
| `hr_2024_marks_rank.csv` | Marks → AIR points (rank predictor) | 4,797 | 2024 | 〃 | **secondary** |
| `br_2024_colleges.csv` | Colleges (Bihar) | 29 | 2024 | Bihar UGMAC 2024 admitted list (BCECE) | **secondary** (docx copy) |
| `br_2024_cutoffs.csv` | Closing ranks: Bihar UGMAC, final | 132 | 2024 | 〃 | **secondary** |

### Mapping rules
- **Haryana**
  - OPEN_CAT → GEN. BCA / BCB / SC_DEPRIVED become their own Haryana categories: `HR_BCA`, `HR_BCB`, `HR_DSC`.
  - `*_PWBD` → the matching `_PWD` category.
  - MGT → quota MGMT. NRI Category I–VI → quota NRI. MINORITY → quota MINORITY.
  - **Management, NRI and Minority seats are never counted as open seats.**
  - Excluded: ESM/FF priority labels (4 seats).
- **Bihar**
  - UR → GEN. BC, EBC and RCG become their own Bihar categories: `BR_BC`, `BR_EBC`, `BR_RCG`. NRI → quota NRI.
  - Columns are found by header, so all three printed layouts (15, 16 and 17 columns) are read.
  - Excluded and counted in the manifest:
    - female-reserved seats (751), because the platform has no gender filter yet;
    - the labels DQ (116), MM (171) and SM (47), whose meaning is not printed in the list.
- **College type** comes only from the printed name ("Govt.", "Government", "ESIC"). Every other college is `unverified` until an admin confirms its type in Admin → Colleges.

## Load it

```bash
cd backend
python manage.py load-official-data                                   # imports as unverified drafts (Admin → verify → publish)
python manage.py load-official-data --verify-by reviewer@example.com  # reviewer who checked the files: verifies, publishes, retrains the rank model
```

The loader:
- goes through the same Import Centre pipeline (validate → import → change log → rollback);
- attaches a `SourceDocument` to every row;
- is idempotent: re-running it changes nothing.

**Before publishing, check the secondary sources.** Spot-check the Haryana and Bihar rows against the original PDFs on uhsr.ac.in and bceceboard.bihar.gov.in. The `.docx` copies used here were received via Google Drive. They are not kept in this repository because they contain candidate names.

## Regenerate

```bash
pip install -r backend/requirements-dev.txt
python backend/scripts/official_data.py nta     --src <folder with nta_*.csv> --out data/official
python backend/scripts/official_data.py haryana --src haryana-neet-ug-round-2-seat-allotment-result-2024.docx --out data/official
python backend/scripts/official_data.py bihar   --src UGMAC2024_FS_ADCL.docx --out data/official
```

## Not here yet (needs network access to the official sites)

| Missing | Source |
|---|---|
| MCC All-India-Quota closing ranks, 2019–2026 (46 result PDFs) | mcc.nic.in / cdnbbsr.s3waas.gov.in |
| Madhya Pradesh closing ranks with NEET scores, 2018–2026 (70 PDFs) | dme.mponline.gov.in |
| Other states: UP, Rajasthan, Maharashtra, TN, Karnataka, Gujarat, Kerala, WB, … | each state's counselling site |
| Marks-vs-rank for years other than 2024 | MP lists, NTA result data |
| NEET 2017–2018 statistics | conducted by CBSE, not NTA |
| College master: fees, intake, seat matrix | NMC, MCC, state fee notices |

These sites are blocked from the build environment. Allow them (see `docs/DATA_SOURCES.md`) or run the download scripts on a normal internet connection. Then convert and load the results the same way.
