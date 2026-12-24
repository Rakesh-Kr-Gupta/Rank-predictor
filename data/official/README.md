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
| `br_2024_oc_{r1,r2,r3,stray}_cutoffs.csv` | Opening + closing ranks: Bihar UGMAC per round | 437 | 2024 | BCECE opening/closing-rank PDFs (Drive copies) | **secondary** |
| `br_2026_oc_{r1,r2,r3,stray,final}_cutoffs.csv` | 〃 | 467 | 2026 | bceceboard.bihar.gov.in `UGMAC26_OCR_R1–R5.pdf` | official |
| `br_2024_oc_colleges.csv`, `br_2026_oc_colleges.csv` | Colleges (Bihar) with alternative spellings | 29 / 38 | 2024, 2026 | 〃 | as above |
| `hr_{2023…2026}_{round}_cutoffs.csv` | Closing ranks: Haryana state counselling per round | 1,032 | 2023–2026 | UHSR allotment-list PDFs (Drive copies) | **secondary** |
| `hr_{2023…2026}_pdf_colleges.csv` | Colleges (Haryana) | 85 | 2023–2026 | 〃 | **secondary** |
| `hr_{2023…2026}_pdf_marks_rank.csv` | Marks → AIR points | 10,426 | 2023–2026 | 〃 | **secondary** |
| `mcc_{year}_{round}_cutoffs.csv` (30 files) | Opening + closing ranks + seats: MCC (AIQ, Deemed, Central, AIIMS, JIPMER, ESIC, NRI, Minority, internal, CW quotas) for MBBS, BDS, B.Sc Nursing | 51,965 | 2019–2026 | MCC UG allotment-result PDFs, mcc.nic.in archive | official (2026: MCC marks it *provisional*) |
| `mcc_colleges.csv` | Colleges named in MCC results, with state and alternative spellings | 681 | 2019–2026 | 〃 | official |
| `mp_{2018…2026}_{round}_cutoffs.csv` (31 files) | Opening + closing AIR, closing NEET score, seats: MP state counselling (DME), MBBS + BDS, govt + private | 4,732 | 2018–2026 | DME Madhya Pradesh opening-closing lists, dme.mponline.gov.in (2026 R1 from the allotment list) | official |
| `mp_colleges.csv` | MP colleges by DME institute code | 49 | 2018–2026 | 〃 | official |
| `mp_{2018…2026}_marks_rank.csv` | Marks → AIR points (every printed opening/closing pair) | 15,252 | 2018–2026 | 〃 | official |
| `rj_{2023…2026}_{round}_cutoffs.csv` (13 files) | Opening + closing AIR, seats (2026: closing NEET score): Rajasthan state counselling, MBBS + BDS, govt + private (State, Management, NRI seats) | 5,807 | 2023–2026 | Rajasthan NEET UG Medical & Dental Admission Board allotment lists (Drive copies of the PDFs) | **secondary** |
| `rj_colleges.csv` | Rajasthan colleges, all printed spellings | 68 | 2023–2026 | 〃 | **secondary** |
| `rj_{2023,2026}_marks_rank.csv` | Marks → AIR points (every allotted seat with a printed score) | 16,213 | 2023, 2026 | 〃 | **secondary** |
| `up_2026_marks_rank.csv` | Marks → AIR points (UP state merit list, registered candidates) | 33,043 | 2026 | UP DGME *State Merit List of NEET-UG-2026, Round 2* (Drive copy) | **secondary** |
| `wb_{2023…2026}_{round}_cutoffs.csv` (14 files) | Opening + closing AIR, seats: West Bengal state counselling (WBMCC), MBBS + BDS, State / Private Management / NRI seats | 3,662 | 2023–2026 | WBMCC seat-allotment results (2024 lists and the 2026 second stray round from wbmcc.nic.in; others Drive copies) | 2024: official; others **secondary** |
| `wb_colleges.csv` | West Bengal colleges | 48 | 2023–2026 | 〃 | **secondary** |
| `mh_{2023…2026}_{round}_cutoffs.csv` (16 files) | Opening + closing AIR, seats: Maharashtra state CAP (State CET Cell), MBBS + BDS, state-quota category seats, institutional quota, minority, NRI | 12,741 | 2023–2026 | CET Cell provisional selection lists, CAP rounds 1–3 + stray rounds (Drive copies) | **secondary** |
| `mh_colleges.csv` | Maharashtra colleges (CET Cell code as `official_code`) | 101 | 2023–2026 | 〃 | **secondary** |
| `gj_{2023…2026}_{round}_cutoffs.csv` (16 files) | Opening + closing AIR, seats: Gujarat state counselling (ACPUGMEC), MBBS + BDS, government seats (state quota, categories + PwD), municipal-college local seats, management, NRI | 4,420 | 2023–2026 | ACPUGMEC merit-wise allotment lists, rounds 1–3 + stray rounds 4–6 (Drive copies) | **secondary** |
| `gj_colleges.csv` | Gujarat-counselling colleges (ACPUGMEC code as `official_code`) | 55 | 2023–2026 | 〃 | **secondary** |
| `od_{2023…2026}_{round}_cutoffs.csv` (13 files) | Opening + closing NEET AIR, seats: Odisha state quota (OJEE), MBBS + BDS, government + private colleges, categories incl. SEBC (2026) + PwD, NRI | 1,026 | 2023–2026 | OJEE allotment lists rounds 1–3 (+ 2026 stray); 2023–2025 AIR joined from the OJEE state merit lists (Drive copies) | **secondary** |
| `od_colleges.csv` | Odisha-counselling colleges (MCC spelling where MCC lists the college; OJEE printed names as `alt_names`) | 19 | 2023–2026 | 〃 + OJEE 2025 seat matrix (govt / private) | **secondary** |
| `cg_{2024…2026}_{round}_cutoffs.csv` (12 files) | Opening + closing NEET AIR, seats: Chhattisgarh counselling (DME CG), MBBS + BDS, government quota (categories + PwD), management (with category), NRI, Jain minority | 941 | 2024–2026 | CG NEET-UG provisional allotment lists: round 1, round 2, mop-up, stray rounds (Drive copies) | **secondary** |
| `cg_colleges.csv` | Chhattisgarh-counselling colleges (MCC spelling where MCC lists the college) | 28 | 2024–2026 | 〃 | **secondary** |
| `tg_{2023…2026}_{round}_cutoffs.csv` (16 files) | Opening + closing NEET AIR, seats: Telangana counselling (KNRUHS), MBBS + BDS, competent-authority quota (OPEN, BC-A..E, SC / SC-I..III from 2025, ST, EWS, PwD; 2023 unreserved 15% as OPEN_STATE), Muslim-minority seats, management B category local (MGMT_LOCAL) / unreserved (MGMT), C category (NRI) | 11,572 | 2023–2026 | KNRUHS college-wise allotment lists, every phase (Drive copies) | **secondary** |
| `ap_{2023…2026}_{round}_cutoffs.csv` (16 files) | Opening + closing NEET AIR, seats: Andhra Pradesh counselling (Dr. NTR UHS), MBBS, competent-authority quota by local area (AU → SQ_AU, SVU → SQ_SVU, unreserved → OPEN_STATE; OC, BC-A..E, SC-I..III, ST, EWS, PwD), local-area minority seats, management B2 (local only, MGMT_LOCAL) / B1 (MGMT), C (NRI) | 6983 | 2024–2026 | NTRUHS college-wise allotment lists, phases 1–3 + stray (Drive copies) | **secondary** |
| `ap_colleges.csv` | NTRUHS MBBS colleges with their NTRUHS code (MCC spelling where MCC lists the college) | 39 | 2024–2026 | 〃 | **secondary** |
| `hp_{2023…2026}_{round}_cutoffs.csv` (16 files) | Opening + closing NEET AIR, seats: Himachal Pradesh counselling (AMRU), MBBS + BDS, HP Quota (General, SC, ST, OBC, EWS, Physically Handicapped → GEN_PWD), Management Quota (MGMT), NRI Quota | 788 | 2024–2026 | AMRU seat allocation lists of every round + the year's merit lists (Drive copies) | **secondary** |
| `uk_{2023…2026}_{round}_cutoffs.csv` (15 files) | Opening + closing NEET AIR, seats: Uttarakhand counselling (HNBUMU), MBBS + BDS, state quota (UR / SC / ST / OBC(NCL) / EWS, PwD → _PWD), all-India open quota seats of the private colleges → OPEN_STATE, NRI. Rounds R1, R2, R3 and the stray rounds (2024: R1–R3 only) | HNBUMU provisional allotment broadsheets (Drive copies; secondary) |
| `py_2026_{round}_cutoffs.csv` (4 files) | Opening + closing NEET AIR, seats: Puducherry counselling (CENTAC), MBBS + BDS, government (U.T.) quota open to the whole U.T. → SQ (GEN / OBC / SC / ST / EWS, MBC / EBC / BCM / BT → PY_*), management → MGMT, NRI / OCI / PIO / FN → NRI. Rounds R1–R3 and the stray rounds | CENTAC provisional allotment lists linked from centacpuducherry.in (official) |
| `tn_{2023..2026}_{round}_cutoffs.csv` (12 files) | Opening + closing NEET AIR (**derived from the printed NEET mark**, see below), lowest NEET mark (`closing_marks`, as printed), seats: Tamil Nadu (DME Selection Committee), MBBS + BDS, government quota → SQ by community (OC → GEN, BC → OBC, BCM, MBC & DNC, SC, SCA, ST → TN_*), management → MGMT, NRI → NRI. 2023–2025 rounds R1–R3, 2026 R1, R2 and stray | 2026: provisional allotment lists on tnmedicalselection.net (official); 2023–2025: Drive copies of the same lists (secondary) |
| `hp_colleges.csv` | AMRU MBBS/BDS colleges (MCC spelling for the government colleges) | 11 | 2024–2026 | 〃 | **secondary** |
| `tg_colleges.csv` | KNRUHS colleges with their KNRUHS code (MCC spelling where MCC lists the college) | 75 | 2023–2026 | 〃 | **secondary** |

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
- **MCC** (`official_data.py mcc`, rows pre-extracted with `scripts/mcc_extract.py`; roll numbers are never written)
  - One row per institute / course / quota / category / round: opening rank = lowest AIR allotted in that round, closing rank = highest, seats = number allotted (fresh allotments and upgrades in that round).
  - Quota labels are matched on letters only (the PDFs split words). Muslim/Jain/Jamia quotas → MINORITY; DU, IP University, AMU, BHU, Jamia internal and Puducherry-domicile quotas → `INTERNAL`; armed-forces children/widows → `CW`; ESI insured persons → `ESIC_IP`; "Open Seat Quota" → AIIMS / JIPMER / CENTRAL by institute.
  - The eligibility engine hides NRI, MINORITY, INTERNAL, CW and ESIC_IP seats unless the student asks for that quota.
  - Institutes: grouped by the state + PIN printed after each name (2022 onwards). Names printed without an address (2019–2021, and many 2026 entries) are bound to the one known institute with the same name, the same printed address, or a name that one institute's name starts with. Otherwise the state comes from a city or state named in the text. Anything still ambiguous is excluded and counted (`unidentified_institutes` in the manifest; ≤2.2 % of seats in every file).
  - A college renamed between years (for example 2026 deemed universities) may appear twice, once per spelling.
  - Excluded and counted: female-only seats, Foreign Country quota, AMU self-finance all-India and JMI dental quotas.
  - Not available: MCC 2017–2018 results are not on the MCC archive; the 2019 Round-2 result is missing there as well.
- **Madhya Pradesh** (`official_data.py mp`, rows pre-extracted with `scripts/mp_extract.py`; names and roll numbers are never written)
  - Values are copied from DME's own opening-closing lists. 2026 Round 1 has no such list, so it is aggregated from the allotment list.
  - Category/class `UR/X` → GEN, `PH` → the PwD category, `NRI` → quota NRI. MP-domicile seats → `SQ`; seats open to non-domicile candidates → `OPEN_STATE`.
  - Excluded and counted: GS (government-school), SN (Sainik) and FF (freedom-fighter) horizontal seats, which need a certificate the platform does not model; 10 rows of the 2019 Round-1 list whose text overprints. The 2018 re-allocation rounds (RKDF, Modern/Advance) and the 2025 special court round are not loaded.
  - One DME institute code = one college across years. When exactly one MCC college has the same name, MCC's spelling is used, so AIQ and state cutoffs land on one college.
  - Marks → rank: every printed (opening score, opening AIR) and (closing score, closing AIR) pair. Not one pair in 2018–2026 contradicts its year's order.
- **Rajasthan** (`official_data.py rj`, rows pre-extracted with `scripts/rj_extract.py`; names, father's names, registration IDs and roll numbers are never written)
  - Source: the board's allotment-list PDFs, from a Google-Drive archive. The board publishes at ug.neetrajasthan.com, which this build environment cannot reach, so the copies are marked **secondary** until their hashes are checked against the originals.
  - Each list holds every seat held after that round, so one row per college / course / quota / category gives opening AIR = lowest, closing AIR = highest, seats = count. Rounds: R1, R2, R3; the stray and special-stray lists of a year are merged into `STRAY` (shown only as a note, never rated). 2026 uses the revised R1/R2 lists.
  - Seat code = category + B (open) / G (reserved for women): UR → GEN, OB → OBC, SC, ST, EW/EB → EWS, MB → `RJ_MBC`, SA (ST of the Scheduled/TSP Area) → `RJ_SA`. A code like `MBC OBB` (MBC candidate on an OBC seat) counts for the seat's category.
  - Government and General (private state-fee) seats → `SQ` (`OPEN_STATE` when the 2026 lists print a non-Rajasthan domicile); Management → `MGMT`; NRI → `NRI`.
  - Excluded and counted: women-reserved seats (no gender filter yet), holders of a PwD / ex-servicemen / WPP additional category (in 2026 R1 their AIRs ran up to 10 lakh on seats that otherwise closed near 5,000), court-order allotments, and 25 rows whose seat type the PDF cuts off. The 2026 stray lists print no additional category, so their closings may include such holders.
  - Colleges: the 2023–25 lists abbreviate ("SMS MC, Jaipur"); every spelling is bound by hand to the 2026 name, and to MCC's spelling where MCC lists the college. GMC Bharatpur (2023–25) is the renamed SJP Medical College, Bharatpur (2026).
  - Not loaded: 2023 Round 2 and the 2023 combined final list print no allotted category (the final list gives the 2023 marks → AIR points only); 2024–2025 print percentiles, not scores, so they give no marks points; 2026 PwBD-only revised lists and the 2026 BDS round 6; the official 2017–2022 lists.
  - Check: 6,638 MP 2026 (score, AIR) pairs fall inside the AIR range Rajasthan's 2026 lists give for the same score; none contradicts.
- **West Bengal** (`official_data.py wb`, rows pre-extracted with `scripts/wb_extract.py`; WBMCC's results print no candidate identity at all)
  - Each result lists every seat held after that round (fresh, retained, upgraded), so one row per institute / course / quota / category gives opening AIR = lowest, closing AIR = highest, seats = count. Stray, extended-stray, special-stray and late BDS rounds of a year are merged into `STRAY` (note only, never rated).
  - State Quota → `SQ`, Private Management Quota → `MGMT`, NRI Quota → `NRI`. UR → GEN; OBC-A / OBC-B → `WB_OBCA` / `WB_OBCB`; in 2026 WBMCC prints one OBC list → `WB_OBC`; ESIC Joka's "OBC" seats follow the central list in every year → `OBC`. PwD seats → the matching `_PWD` category. No row was excluded.
  - Completeness: extracted rows equal the rows in each PDF's text (checked on four lists of different years).
  - Official vs copies: the 2024 lists and the 2026 second stray round were downloaded from wbmcc.nic.in. 2023, 2025 and 2026 come from a Drive archive (filed there under "UttarPradesh"); the Drive copies of the 2024 lists are byte-for-byte the same size as the official files.
  - Missing: 2025 Round 3 (not in the archive or on the site); 2026 Round 3 (the PDF uses unmapped Type-3 fonts, so its text cannot be read without OCR); 2026 online stray round; 2017–2022.
- **Maharashtra** (`official_data.py mh`, rows pre-extracted with `scripts/mh_extract.py`, which splits each fixed-width row by the header's column positions and never reads roll numbers, form numbers or names)
  - Source: the State CET Cell's provisional selection lists for NEET(UG) MBBS/BDS, 2023–2026 (CAP rounds 1–3, then every stray / special-stray list), from a Drive archive. Every page carries the CET Cell's heading; the CET Cell's health-science counselling site was not reachable from the build environment, so the copies are marked secondary.
  - Round 1 lists every allotted seat; later lists reprint the candidates taking part in that round (new allotments, upgrades, retained seats), so a round's opening AIR and seat count cover the seats that list prints. All stray / special-stray lists of a year are merged into `STRAY` (note only, never rated); a candidate reprinted in a later list keeps only the latest seat.
  - Seat types: OPEN (and OPEN (EMD), a reserved-category candidate on an OPEN seat) → `SQ` GEN; SC / ST / OBC / EWS → central codes; SEBC, VJ-A, NT-B, NT-C, NT-D → `MH_SEBC`, `MH_VJA`, `MH_NTB`, `MH_NTC`, `MH_NTD`; PWD-x PH → the `_PWD` category; I.Q. (institutional quota) → `MGMT`; OPEN MINO → `MINORITY`; NRI → `NRI`.
  - Left out (counted per file in the manifest): women-only (W), defence (DEF), hilly-area (H…), orphan, Maharashtra–Karnataka border (MKB), EM/PEM "(EMR)" seat types (meaning not stated in the lists), institutional-minority, AIQ seats handed back to the state, and converted ("against" / "inter-se") seats.
  - Colleges: MCC's spelling for the 45 government colleges MCC also lists; other colleges keep the CET Cell's short name with code `MH-<code>`.
  - Check: the CET Cell's official 2023 "first & last admitted" table matches the 2023 lists, e.g. GSMC Mumbai OPEN last 3,331, OBC 5,775, SC 3,032–48,493; Grant (JJ) SC last 60,805, OBC 12,460, EWS 10,959; BJMC Pune OPEN 740–7,716. A few closings differ by a few hundred ranks (GSMC EWS 5,683 vs 5,437) because the table counts seats this file leaves out.
  - Completeness: extracted rows equal the rows with a college in each PDF's text (checked on the 2024, 2025 and 2026 Round 2 lists and every stray list). Rows printing "Choice Not Available" hold no seat and are skipped.
  - Not loaded: the 2023 Round 5 stray list (different layout, 1 page), the 2023 cutoff table (used only as the check above), 2017–2022.
- **Telangana** (`official_data.py tg`, rows pre-extracted with `scripts/tg_extract.py`; it keeps only the college code, course, NEET rank, the printed seat (Adm Details) and the candidate flag columns (MSM, EWS, NCC, CAP …), never roll numbers or names). The KNRUHS lists are cumulative: each phase prints everyone holding a seat after it. So R1, R2 and MOPUP are phases 1–3, and STRAY is the last cumulative stray list plus any later lists that print only new allotments. A third-party all-allotments CSV on the same Drive was not used, because it drops the PwD rows with 7-digit ranks. Left out: women's (FEM), CAP, sports, Anglo-Indian, NCC/PMC-candidate rows (NCC seats print as plain category seats), the Army College of Dental Sciences (army wards), unreserved- and NRI-minority seats, 2023 AU/OU/SVU regional seats, and "NRI(CONVERTED)" seats.
- **Andhra Pradesh** (`official_data.py ap`, rows pre-extracted with `scripts/ap_extract.py`; it keeps only the college code, course, NEET rank, score, the printed allotment seat and the phase, never roll numbers or names). Phases 1–3 lists are cumulative → R1, R2, MOPUP; STRAY = the phase-3 list plus the stray list. B2 management seats went only to Andhra Pradesh local candidates in every 2026 row, so B2 → MGMT_LOCAL and B1 → MGMT; C → NRI. Left out: women's (F), CAP, NCC, sports, scouts & guides, PMC and Anglo-Indian seats, seats printed as converted (CON), unreserved-minority seats, and the management codes the lists do not explain (C-L, CA-SF, CA-NRI). 2024 phases I–II print seats as AREA_CAT_G; phase III uses an APL area code the list does not explain (left out). The 2023 lists (old AU / SVU / OU local areas) are on the Drive but not converted yet; the lists carry no BDS seats.
- **Himachal Pradesh** (`official_data.py hp`, rows pre-extracted with `scripts/hp_extract.py`). Each AMRU round list prints only that round's allotments, and most print no all-India rank. So the extractor reads the lists in round order, follows every candidate's latest allotment by application number in memory, and takes the rank from the year's merit lists by the same number. It writes only anonymous holdings after each round (round, institute, course, rank, quota, category); application numbers, merit numbers and names are never written. Left out: HP's special-category seats (Backward Area, Single Girl Child, defence / ex-servicemen wards, J&K migrants, Tibetan refugees, freedom fighters, IRDP/BPL), candidates missing from the merit lists (13–16 a year), and the one-page 2025 BDS 4th stray list (no readable table). 2023 is on the Drive but not converted yet.
- **Andhra Pradesh 2023 / Himachal Pradesh 2023.** NTRUHS's 2023 lists print the seat as CODE - [MBBS -] L | UR | APUR - CAT[ - PH][ - MRC], where L is a local-area seat of the candidate's own local area (the Local Area column); management lists print Cat_B1 / Cat_B2 / Cat_C / CA_SF. The 2023 mop-up lists print only that phase's allotments, so the converter carries the phase-II holdings forward (keyed by NEET rank, in memory) and replaces the seat of each candidate the mop-up list re-allots. Osmania University (OU) local-area seats of 2023 (the last year of the common admission arrangement with Telangana) are left out (`ou_area_seat`). The 2023 "Mop-up 1" / stray lists are the STRAY round. Himachal 2023 uses the same AMRU merit-list + allotment-list method as 2024–2026.
- **Uttarakhand** (`official_data.py uk`, rows pre-extracted with `scripts/uk_extract.py`). Each HNBUMU broadsheet prints the NEET AIR and the quota / category / college allotted in that round, but only for the candidates taking part in it; so the lists are read in round order and each candidate's latest allotment is followed by roll number in memory, and the holdings after each round are aggregated (roll numbers and names are never written). 2024's wrapped cells are centred on the candidate's block, so the extractor groups consecutive rows with allotted text into runs; 111 allotments of 2024 where two candidates' runs touch are left out (`ambiguous_wrap`), as are the few cells still unreadable (`unknown_quota` / `unknown_category` / `unknown_institute` in the manifest). Horizontal seats (women, dependants of freedom fighters / defence personnel, WKM, orphans) are left out. Haldwani's GMC uses MCC's name "UTTARANCHAL F HOSP TRUST MC".
- **Puducherry** (`official_data.py py`, rows pre-extracted with `scripts/py_extract.py`). CENTAC's provisional allotment lists (one table per college / course / quota, with NEET AIR and the allotted category) print only each round's allotments, so each candidate's latest allotment is followed by application number in memory and the holdings after each round are aggregated. Seats reserved for the Karaikal / Mahe / Yanam regions, the horizontal seats (/GSS, /FF, /ESM, /MSP) and the Telugu linguistic-minority seats are left out. 2024 and 2025 are not loaded: CENTAC's archive holds only "admitted lists" for those years, and they look incomplete (e.g. 75 government-quota admissions at IGMCRI against 148 allotments in 2026).
- **Tamil Nadu** (`official_data.py tn`, rows pre-extracted with `scripts/tn_extract.py`; it keeps only the state merit rank, community, NEET mark, allotted quota / course / college and the CATEGORY cell, never names or application numbers). TN lists print the NEET **mark**, not the AIR. Each candidate's AIR is the largest AIR that the same year's official (mark, AIR) points in this data centre (MP / Rajasthan / Haryana / UP allotment and merit lists) show for that mark; a mark with no point gets one less than the smallest AIR seen at the next lower mark. One mark's tie band is about 1–2% of the rank, so TN ranks are accurate to that. TN does not print the reserved category a government seat was filled under, so rows are grouped by the candidate's community: the closing rank is the last rank of that community allotted, on an open or a reserved seat, which is what a student of that community can expect. Round 2 and 3 lists are cumulative (retained + new). The 2026 round-3 list is on a host this build cannot reach (stgaccbarathi.blob.core.windows.net); 2026 STRAY holds only the stray / special-stray allotments. Left out: the 7.5% government-school quota, ESIC insured-persons seats, PwD / sports / ex-servicemen seats, and minority / CMC / IRT-ward seats.
- **Chhattisgarh** (`official_data.py cg`, rows pre-extracted with `scripts/cg_extract.py`; it keeps only the institute code, course, quota, allotted category, seat gender, NEET AIR, state rank and remark, never roll numbers or names). Institutes are recognised from a distinctive part of the printed name inside the row's ruled cell, because the lists wrap names over several lines. Check: the round-1 extracts reproduce the official round-1 OR-CR lists (state-rank opening/closing per institute, quota and category): 2026 331 of 331 groups, 2025 252 of 254 (the other two are a Special-ST group we leave out and a minority-quota label the checker misread). Round 2 and mop-up lists give seat details only for fresh allotments and upgrades. Retained seats show no seat, and in 2024 not even the AIR, so those rounds count only seats allotted in that round. Left out: female (xx-F), ex-servicemen, freedom-fighter and Special-ST seats. 2023 is not converted: its round-1 list prints no NEET AIR, and the round-2/3 files are larger than the 10 MB Drive download limit.
- **Odisha** (`official_data.py od`, rows pre-extracted with `scripts/od_extract.py`; it keeps only NEET AIR, OJEE state rank, candidate category, institute, course, quota and allotted category, never names or application numbers). The 2023–2025 allotment lists print only the OJEE state rank, so NEET AIR comes from the state merit list of the same round, matched on state rank. Each round was checked against the merit list's category column: at most 2 mismatches per list. Unmatched rows are left out and counted in the manifest note (0–3 per list); state ranks printed twice in a merit list are not used. Left out on purpose: SGS (7% government-school quota), green-card (GC) and ex-servicemen (EX) horizontal seats.
- **Gujarat** (`official_data.py gj`, rows pre-extracted with `scripts/gj_extract.py`, which matches each line from the right and keeps only AIR, seat category, college code, seat quota and round; names, merit numbers and user ids are never written)
  - Source: ACPUGMEC (Gandhinagar) merit-wise allotment lists for NEET-UG MBBS/BDS, 2023–2026: rounds 1–3 and the stray / special-stray rounds 4–6, from a Drive archive. Every page carries ACPUGMEC's heading. The official files are served from medadmgujarat.ncode.in, which the build environment's network does not allow, so the copies are marked secondary and their hashes were not compared.
  - Rounds 1–3 reprint every seat held after the round (retained seats keep their first round), so each of those rounds covers all seats held then. Rounds 4–6 list only new allotments and are merged into `STRAY` (note only, never rated).
  - Seat types: GQ (government seat = state quota) OP / SC / ST / EW → `SQ` GEN / SC / ST / EWS; SE (SEBC) → `GJ_SEBC`; xxPH → the `_PWD` category; LQ (local seats of the municipal colleges NHL Ahmedabad and SMIMER Surat) → `INTERNAL`; MQ → `MGMT`; NQ → `NRI`. AYUSH colleges in the combined 2023 Round 3 list and 15% AIQ AYUSH seats (AQ) are left out.
  - Colleges: MCC's spelling for the 13 colleges MCC also lists; others keep ACPUGMEC's name from the final institute-wise lists, with code `GJ-<code>`. Type: government for the colleges ACPUGMEC stars as government; ESIC Naroda esic; NAMO Silvassa government (its printed name); other colleges with management seats private; GMERS society and municipal colleges stay unverified. Vaidik Dental (Daman) and NAMO Silvassa are filed under DH (Dadra and Nagar Haveli and Daman and Diu).
  - Check: in 2026, the closing AIR of Round 3 plus the stray rounds equals the highest AIR in ACPUGMEC's final institute-wise admitted list for 223 college / seat-type groups. The remaining 9 come from the check script reading some college headings wrongly, not from the data. Seat counts can be higher than the final list because candidates who did not report are still counted at allotment.
  - Completeness: every numbered line carrying a seat in all 24 lists is extracted (0 unmatched), and serial numbers run without gaps.
  - Not loaded: the final institute-wise lists and the last-rank closure tables (state merit numbers, not AIR; used only as the check above), 2017–2022.
- **Uttar Pradesh** (`official_data.py up`, rows pre-extracted with `scripts/up_extract.py`; only NEET marks and AIR are kept, never roll numbers or names)
  - Only the 2026 state merit list (Round 2, 33,043 registered candidates) is used. Its pairs never contradict each other, and 16,806 Rajasthan/MP 2026 pairs with the same marks fall inside its AIR range.
  - **No UP cutoffs yet.** The available UP files (2026 merit lists and seat matrices) name no allotted college. UP's allotment results are only on upneet.gov.in, which sends an incomplete TLS certificate chain (the SSL.com intermediate is missing), so it cannot be fetched safely from the build environment. The Drive folder labelled "UttarPradesh" for 2023–2025 actually holds West Bengal (WBMCC) files.
  - Not used: the Round 1 and Round 3 merit lists (over the Drive connector's 10 MB limit), the stray-round list (several rows print every digit twice), and the seat matrices (no seat-matrix dataset yet; institute names partly overprint).
- **College type** comes only from the printed name ("Govt.", "Government", "ESIC"). Every other college is `unverified` until an admin confirms its type in Admin → Colleges.

## How accurate are predictions on this data?

**Rank from marks (backtest).** Each year 2018–2026 was predicted from the other years, over 29,846 points (Haryana + MP lists).
- The typical error is large: the median is 28%. NEET difficulty swings a lot between years. For example, 652 marks was AIR 68 in 2025, while 695 marks was AIR 2,059 in 2024.
- The predictor therefore widens each range by the error it actually made in that rank band. After widening, 84% of held-out ranks fall inside the range, against 72% before.
- These bands are fitted on the same backtest, so 80% is the target the calibration was built to hit, not a measurement on fresh data.
- Confidence is shown as *low* whenever past errors in that band were large.
- Every answer also lists what the score meant in each individual year.

**College chances** compare the rank with the closing rank of the last *regular* round (R1, R2, R3 or mop-up) in each year.
- Stray and special-stray rounds are left out of the rating, because they fill a few left-over seats at much worse ranks. In MCC 2023, 95 of 210 AIQ MBBS GEN groups closed more than 1.5× higher in the stray round than in Round 3.
- Stray-round closing ranks are still shown, as a note on the result.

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
python backend/scripts/official_data.py bihar-oc    --src <folder with the opening/closing PDFs + sources.json> --out data/official
python backend/scripts/official_data.py haryana-pdf --src <folder with the allotment PDFs + sources.json> --out data/official
python backend/scripts/mcc_extract.py <result.pdf> <folder>/<year>_<round>.jsonl   # once per MCC result PDF
python backend/scripts/official_data.py mcc         --src <folder with selection.json, PDFs and JSONL> --out data/official
```

## Not here yet

| Missing | Why |
|---|---|
| MCC 2017–2018 results, MCC 2019 Round 2 | not published on the MCC archive |
| UP cutoffs, Karnataka, Kerala and other state quotas; TN 2017–2022 and 2026 round 3; Gujarat 2017–2022; Odisha 2017–2022; Chhattisgarh 2017–2023; Telangana 2017–2022; Andhra Pradesh 2017–2022 and BDS; Himachal Pradesh 2017–2022; Uttarakhand 2017–2022; J&K and Assam (lists print only the UT / state rank, no NEET AIR); Puducherry 2017–2025 | not yet converted; each state's counselling site |
| Bihar 2024 on the official site | only Google-Drive copies were available (marked secondary) |
| Rajasthan 2017–2022; official-site hash check for 2023–2026 | ug.neetrajasthan.com is not reachable from the build environment |
| NEET 2017–2018 statistics | conducted by CBSE, not NTA |
| College master: fees, intake, seat matrix | NMC, MCC, state fee notices |

Convert and load these the same way when the documents are available.
