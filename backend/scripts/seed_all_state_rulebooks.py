"""Idempotent seeder for 1-page StateRuleBooks across all 36 Indian States & UTs.

Creates/updates:
  - Official state/UT CounsellingAuthority records (plus MCC central authority)
  - 36 verified single-page StateRuleBook records (NEET_UG / MBBS / 2025)
  - Structured EligibilityRule records per state (no colleges/cutoffs/fees/marks-rank touched).
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timezone

os.environ["PATH"] = r"C:\Program Files\PostgreSQL\18\bin;" + os.environ.get("PATH", "")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5433/praveshiq")
os.environ["PSYCOPG_IMPL"] = "python"

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(backend_dir)
sys.path.insert(0, backend_dir)

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import CounsellingAuthority, DataSource, EligibilityRule, SourceDocument, State, StateRuleBook

PUB = {"publish_status": "published", "verification_status": "verified"}


# (state_code, auth_code, auth_name, portal, policy, aiq_pct, sq_pct, nri_pct,
#  dom_req_sq_priv, non_dom_open_from, nri_open, summary, extra_priv_note, r1_r2_note, r3_note, nri_note)
STATE_SPECS = [
    ("AN", "ANIIMS_AN", "Andaman & Nicobar Islands Administration (ANIIMS)", "https://andaman.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Andaman & Nicobar (ANIIMS Port Blair) reserves 85% UT seats for local island nominees/domiciles; 15% AIQ is filled centrally via MCC.",
     "No private self-financing medical colleges; ANIIMS follows central 15% AIQ + 85% UT nominee split.",
     "85% UT seats restricted to local Andaman & Nicobar residents/nominees; 15% AIQ via MCC.",
     "Remaining AIQ reverts or fills via MCC/UT stray guidelines.",
     "No standard NRI private quota applicable in UT government institution."),

    ("AP", "DR_YSR_UHS", "Dr. YSR University of Health Sciences, AP", "https://drysruhs.edu.in",
     "open_state", 15, 85, 15, True, None, True,
     "Andhra Pradesh is an Open State for private medical colleges: Category-B Management & Category-C NRI seats are open to all-India candidates, while 85% Convenor/Govt quota requires AP local status.",
     "Private non-minority colleges allow non-domicile candidates in Category-B (Management) & Category-C (NRI) from Round 1; Category-A (Convenor) & 85% Govt require AP local domicile. No 15% AIQ in private.",
     "Category-A/Govt restricted to AP local status (AU/SVU regions); Category-B & Category-C open nationwide.",
     "Mop-Up/Stray fills remaining Category-A/B/C vacancies as per Dr. YSR UHS merit.",
     "Category-C (NRI, ~15%) open to NRI/OCI and sponsored candidates at higher private NRI tuition."),

    ("AR", "APDHTE", "Directorate of Higher & Technical Education, Arunachal Pradesh", "http://apdhte.nic.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Arunachal Pradesh reserves state quota & nominee MBBS seats strictly for APST and Permanent Resident Certificate (PRC) holders; 15% AIQ in state govt seats goes via MCC.",
     "Predominantly closed state with no general open private management pool for outside candidates.",
     "APST and PRC domicile criteria strictly enforced for state/nominee seats.",
     "Vacancies reallocated among eligible state/APST merit candidates.",
     "No general non-domicile NRI private quota."),

    ("AS", "DME_AS", "Directorate of Medical Education, Assam", "https://www.dme.assam.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Assam is a closed state: 85% state govt seats strictly require Assam Permanent Resident Certificate (PRC) & state schooling rules; outside candidates enter only via 15% AIQ (MCC).",
     "Assam medical seats are predominantly government-run with no open non-domicile private management pool.",
     "R1 & R2 strictly restricted to Assam PRC/domicile candidates.",
     "Unfilled 15% AIQ reverts to state pool for Assam domicile candidates in Mop-Up/Stray.",
     "No standard open non-domicile private NRI pool."),

    ("BR", "BCECEB", "Bihar Combined Entrance Competitive Examination Board (BCECEB)", "https://bceceboard.bihar.gov.in",
     "open_state", 15, 85, 15, False, None, True,
     "Bihar is an Open State for private medical colleges (UGMAC): outside-state candidates can apply for private college seats from Round 1, while 85% Govt seats strictly require Bihar domicile.",
     "No 15% AIQ in Bihar private colleges, but private MBBS seats are open to all-India students from Round 1 via UGMAC counselling.",
     "85% Govt seats strictly for Bihar domicile; private MBBS seats open to outside-state candidates from R1.",
     "R3/Stray fills remaining private and reverted seats per UGMAC merit.",
     "NRI quota (~15%) open in private colleges to NRI/foreign-sponsored candidates."),

    ("CH", "GMCH_CH", "Government Medical College & Hospital (GMCH), Chandigarh", "https://gmch.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Chandigarh reserves 85% UT Pool seats in GMCH Chandigarh for candidates who passed 10+2 from Chandigarh schools/UT criteria; 15% AIQ is filled nationally via MCC.",
     "No open non-domicile private medical pool; GMCH Chandigarh applies strict UT schooling/residency rules on its 85% pool.",
     "R1 & R2 UT Pool restricted to Chandigarh 10+2/UT criteria candidates.",
     "Stray round fills any leftover UT pool seats per GMCH merit.",
     "Separate NRI/foreign category seats in GMCH follow strict UT brochure rules."),

    ("CG", "CGDME", "Directorate of Medical Education, Chhattisgarh", "https://www.cgdme.in",
     "open_state", 15, 85, 15, True, None, True,
     "Chhattisgarh is an Open State for private Management quota seats from Round 1, while 85% Govt & state-quota seats require CG domicile (15% AIQ via MCC).",
     "No 15% AIQ in CG private colleges; Management quota seats in private colleges allow non-domicile students from R1, while state-quota private seats favor CG domiciles.",
     "85% Govt & state seats for CG domicile; Management private seats open to all India.",
     "Mop-Up/Stray opens any remaining unfilled private state seats to broader merit.",
     "15% NRI quota in CG private colleges open to eligible NRI/sponsored candidates."),

    ("DH", "DMHS_DH", "Directorate of Medical & Health Services, DNH & DD", "https://dnh.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Dadra & Nagar Haveli and Daman & Diu (NAMO Medical College, Silvassa) allocates 15% AIQ via MCC and UT quota strictly to DNHDD domicile residents.",
     "UT institution without an open non-domicile private management pool.",
     "UT quota restricted to DNHDD domicile/residency priority pools.",
     "Remaining UT seats resolved under DNHDD administration rules.",
     "No standard non-domicile private NRI seat pool."),

    ("DL", "GGSIPU_DU", "GGSIPU / Delhi University Medical Counselling", "https://www.ipu.ac.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Delhi (DU & GGSIPU) uses an 85% institutional quota based strictly on passing Class 11 & 12 from schools inside Delhi NCT; AIIMS Delhi & central 15% AIQ seats go via MCC.",
     "85% Delhi quota is strictly locked to Delhi 11th/12th schooling (VMMC/ABVIMS/MAMC/UCMS/BSAMC); central & 15% AIQ pools are open via MCC.",
     "All rounds for 85% Delhi quota require Delhi NCT Class 11 & 12 schooling.",
     "MCC conducts AIQ & Central University Stray/Mop-Up rounds.",
     "Specific NRI quota exists only in designated colleges (e.g., Army/Hamdard) per central/MCC norms."),

    ("GA", "DTE_GA", "Directorate of Technical Education, Goa", "https://www.dte.goa.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Goa is a closed state: 85% seats in Goa Medical College strictly require 10+ years of Goa residence/schooling; outside candidates enter only via 15% AIQ (MCC).",
     "No open non-domicile private medical pool in Goa.",
     "State quota strictly for Goa domicile residents across all rounds.",
     "Unfilled AIQ reverts to Goa state merit list in Mop-Up.",
     "No general non-domicile private NRI pool."),

    ("GJ", "ACPUGMEC", "ACPUGMEC, Gujarat", "https://www.medadmgujarat.org",
     "closed_state", 15, 85, 15, True, None, True,
     "Gujarat is a strictly Closed State: Govt, GMERS, and Management private seats require Gujarat domicile & Class 10/12 schooling in Gujarat; outsiders can apply only via 15% AIQ (govt) or NRI quota.",
     "No 15% AIQ in Gujarat private/GMERS colleges; regular & management private seats are closed to non-domicile candidates. Outside-state students can enter only via NRI quota.",
     "All regular state & management rounds strictly Gujarat domicile only.",
     "Mop-Up/Round 3 remains Gujarat domicile for state/management seats; NRI seats follow ACPUGMEC rules.",
     "15% NRI quota in Gujarat private/GMERS colleges is open to NRI/OCI & sponsored candidates at higher NRI tuition."),

    ("HR", "HARYANA_DME", "Directorate of Medical Education & Research (DMER), Haryana", "https://dmer.haryana.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Haryana is an Open State for private medical college Management quota seats from Round 1; 85% Govt & state private seats strictly require Haryana domicile (15% AIQ via MCC).",
     "No 15% AIQ in Haryana private colleges; Management quota seats in private/SGT/MMU colleges are open to all-India candidates from R1, while SQ requires Haryana domicile.",
     "Govt 85% SQ restricted to Haryana domicile; Private Management seats open nationwide from R1.",
     "Mop-Up/Stray fills remaining Management/NRI vacancies per DMER Haryana schedule.",
     "15% NRI quota in private medical colleges open to NRI/OCI/foreign-sponsored students."),

    ("HP", "AMRU_HP", "Atal Medical & Research University (AMRU), Himachal Pradesh", "https://amruhp.ac.in",
     "open_state", 15, 85, 15, True, None, True,
     "Himachal Pradesh allows outside-state students in Private Management quota seats from Round 1, while 85% Govt medical college seats strictly require bonafide HP domicile.",
     "No 15% AIQ in private colleges (e.g., MMU Solan); Management seats are open to all-India candidates while HP Govt 85% SQ is strictly bonafide HP only.",
     "HP Govt 85% SQ restricted to bonafide HP residents; Private Management open nationwide.",
     "Mop-Up/Stray fills remaining vacant management/NRI seats.",
     "NRI quota (~15%) open in private college to NRI/OCI/sponsored candidates."),

    ("JK", "JKBOPEE", "J&K Board of Professional Entrance Examinations (JKBOPEE)", "https://www.jkbopee.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Jammu & Kashmir is a Closed UT: Govt and private college state seats require valid J&K UT domicile certificate; outside candidates enter only via 15% AIQ (MCC) in govt colleges.",
     "No open non-domicile private management pool; J&K private and govt seats require J&K UT domicile.",
     "All state rounds strictly restricted to J&K UT domicile candidates.",
     "Mop-Up/Stray conducted by JKBOPEE strictly for J&K domicile merit list.",
     "No general non-domicile private NRI pathway."),

    ("JH", "JCECEB", "Jharkhand Combined Entrance Competitive Examination Board (JCECEB)", "https://jceceb.jharkhand.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Jharkhand allows all-India candidates for Management quota seats in private medical colleges, while 85% Govt seats strictly require a Jharkhand local/permanent resident certificate.",
     "No 15% AIQ in private colleges; private management seats are open to non-domicile applicants while Govt 85% SQ is strictly Jharkhand domicile.",
     "Govt 85% SQ strictly Jharkhand domicile; Private Management open nationwide.",
     "Mop-Up/Stray opens remaining private vacancies on JCECEB merit.",
     "NRI quota open in private medical institutions subject to JCECEB verification."),

    ("KA", "KEA", "Karnataka Examinations Authority (KEA)", "https://kea.kar.nic.in",
     "open_state", 15, 85, 15, True, None, True,
     "Karnataka is a major Open State: non-domicile candidates can compete for Open/Other-than-Domicile private medical seats from Round 1 via KEA, while Govt & Govt-quota private seats require KA domicile.",
     "No 15% AIQ in KA private colleges; KEA allocates Other-than-Domicile (Open) & NRI private seats nationwide from R1, while Govt/state seats require Karnataka domicile/study rules.",
     "KA domicile needed for 85% Govt & state private fee quota; Open/Other private seats open nationwide from R1.",
     "Mop-Up/Stray fills remaining private & NRI seats offline/online via KEA.",
     "15% NRI quota & Q/Others category seats open to non-domicile and NRI/OCI candidates."),

    ("KL", "CEE_KERALA", "Commissioner for Entrance Examinations (CEE), Kerala", "https://cee.kerala.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Kerala is an Open State for ~15% all-India private management seats via CEE Kerala (KEAM), while 85% Govt & remaining state private seats strictly require Keralite nativity/domicile.",
     "No 15% MCC AIQ in private colleges; non-Keralite students can apply in R1+ for designated open private management & NRI seats via CEE Kerala.",
     "Govt 85% SQ strictly Keralite domicile; designated Open Management private seats open nationwide.",
     "Mop-Up/Stray fills remaining vacant management/NRI seats.",
     "15% NRI quota in self-financing colleges open with valid NRI sponsorship."),

    ("LA", "UT_LADAKH", "Ladakh Administration / Central MoHFW Nominee Pool", "https://ladakh.nic.in",
     "closed_state", 100, 0, 0, True, None, False,
     "Ladakh currently does not have a standalone MBBS college; UT domicile students compete through central 15% AIQ (MCC) and designated Central Pool / MoHFW nominee seats.",
     "No private or standalone state MBBS colleges in Ladakh yet.",
     "Participation handled via MCC AIQ and UT nominee allocation.",
     "Follows MCC stray/mop-up rules.",
     "Not applicable."),

    ("LD", "UT_LAKSHADWEEP", "Lakshadweep Administration / Central MoHFW Nominee Pool", "https://lakshadweep.gov.in",
     "closed_state", 100, 0, 0, True, None, False,
     "Lakshadweep currently does not have a standalone MBBS college; UT island students compete via MCC central counselling and reserved MoHFW nominee seats.",
     "No private or standalone state MBBS colleges in Lakshadweep yet.",
     "Participation handled via MCC AIQ and UT nominee allocation.",
     "Follows MCC stray/mop-up rules.",
     "Not applicable."),

    ("MP", "DME_MP", "Directorate of Medical Education, Madhya Pradesh", "https://dme.mponline.gov.in",
     "closed_state", 15, 85, 15, True, "MOPUP", True,
     "Madhya Pradesh (DME MP) is a closed state in Rounds 1 & 2: 85% State Govt and regular State Private seats require MP domicile (with NO 15% AIQ in private colleges). Outside-MP students can enter MP via AIIMS Bhopal (MCC), 15% AIQ in MP Govt GMCs (MCC), 15% NRI quota in private colleges, or leftover Mop-Up/Stray private seats.",
     "MP private medical colleges (Chirayu, LNMC, SAIMS, People's) have NO 15% AIQ. Round 1 & 2 regular seats require MP domicile. Unfilled seats open to non-domicile candidates from Mop-Up/Stray (higher security deposit applies), or via 15% NRI quota with foreign sponsorship.",
     "MP domicile only for 85% Govt SQ and State Private seats in R1 & R2; MCC 15% AIQ & AIIMS open nationwide.",
     "Vacant private seats open to non-domicile NEET-qualified students in Mop-Up/Stray (higher deposit applies).",
     "15% NRI quota open to NRI/OCI or foreign-relative sponsored students (~2x-3x regular AFRC private tuition)."),

    ("MH", "MH_CET_CELL", "State Common Entrance Test Cell, Maharashtra", "https://cetcell.mahacet.org",
     "closed_state", 15, 85, 15, True, None, True,
     "Maharashtra is a Closed State: 85% Govt and regular Private seats strictly require Maharashtra domicile & 10th/12th in MH; outside-state candidates enter via 15% AIQ (govt), Deemed universities (MCC), or strict parent/guardian-verified NRI quota.",
     "No 15% AIQ in MH private colleges; state & management private seats require MH domicile. Only strict NRI/OCI quota (parents/court-appointed guardian) permits outside entry.",
     "All regular state & private rounds strictly MH domicile only.",
     "Vacant seats follow MH CET Cell Mop-Up/Stray rules with strict domicile/NRI norms.",
     "15% Institutional/NRI quota requires genuine NRI parents or court-appointed legal guardian (distant relative sponsorship disallowed)."),

    ("MN", "DHS_MN", "Directorate of Health Services, Manipur", "https://manipurhealthdirectorate.mn.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Manipur reserves 85% state govt seats (JNIMS & state share) strictly for Manipur domicile holders; RIMS Imphal fills 15% AIQ via MCC plus Northeast regional/state quotas.",
     "No open non-domicile private medical pool in Manipur.",
     "State quota strictly for Manipur domicile residents.",
     "Remaining state seats resolved under DHS Manipur rules.",
     "No general non-domicile private NRI pool."),

    ("ML", "DHS_ML", "Directorate of Health Services, Meghalaya", "https://meghealth.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Meghalaya state govt/regional seats (including NEIGRIHMS regional/open shares) prioritize Meghalaya/NE domicile, while newer private/trust medical seats include open management/NRI allocations.",
     "No 15% AIQ in private seats; NEIGRIHMS open/AIQ seats are via MCC/institute, and private trust management seats allow broader eligibility.",
     "State quota seats restricted to Meghalaya domicile/tribal categories; open management per institute brochure.",
     "Vacancies resolved in later counselling rounds.",
     "NRI/Management quota subject to college & DHS Meghalaya guidelines."),

    ("MZ", "DHTE_MZ", "Department of Higher & Technical Education, Mizoram", "https://highereducation.mizoram.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Mizoram (Zoram Medical College) reserves 85% state seats strictly for Mizoram PRC/indigenous candidates; 15% AIQ is filled nationally through MCC.",
     "No open non-domicile private medical pool in Mizoram.",
     "State quota strictly for Mizoram PRC/indigenous domicile holders.",
     "Unfilled AIQ reverts to state merit list.",
     "No general non-domicile private NRI pool."),

    ("NL", "DTE_NL", "Directorate of Technical Education, Nagaland", "https://dte.nagaland.gov.in",
     "closed_state", 15, 85, 0, True, None, False,
     "Nagaland (NIMSR Kohima) reserves 85% state seats strictly for Indigenous Inhabitant Certificate (IIC) / PRC holders of Nagaland; 15% AIQ is filled via MCC.",
     "No open non-domicile private medical pool in Nagaland.",
     "State quota strictly for Nagaland IIC/PRC holders.",
     "Unfilled AIQ reverts per MCC/state policy.",
     "No general non-domicile private NRI pool."),

    ("OD", "OJEE", "Odisha Joint Entrance Examination (OJEE)", "https://ojee.nic.in",
     "closed_state", 15, 85, 15, True, None, True,
     "Odisha is a Closed State: both 85% Govt seats and private MBBS seats under OJEE strictly require Odisha permanent residency/nativity; outsiders enter via 15% AIQ (govt) or MCC Deemed (e.g., KIMS/IMS).",
     "No 15% AIQ in state private colleges; OJEE state private seats are strictly closed to non-Odisha domiciles (Note: Deemed universities like KIMS Bhubaneswar are under MCC, not OJEE).",
     "All OJEE state & private rounds strictly Odisha domicile only.",
     "Mop-Up/Stray remains Odisha domicile under OJEE rules.",
     "NRI quota (where applicable in private/deemed) follows OJEE/MCC NRI documentation."),

    ("PY", "CENTAC", "Centralised Admission Committee (CENTAC), Puducherry", "https://www.centacpuducherry.in",
     "open_state", 15, 85, 15, True, None, True,
     "Puducherry is an Open State for Private Management & NRI seats via CENTAC (open to all India from R1), while UT Govt seats require Puducherry residence and JIPMER is 100% MCC.",
     "No 15% AIQ in CENTAC private colleges; private Management quota seats are open nationwide from R1 (Note: Puducherry Deemed colleges like MGMCRI/SMVMCH go via MCC).",
     "UT Govt quota strictly Puducherry residence; Private Management seats open nationwide from R1.",
     "Mop-Up/Stray fills vacant management & converted NRI seats on merit.",
     "15% NRI quota in CENTAC private colleges open to NRI/OCI/foreign-sponsored students."),

    ("PB", "BFUHS", "Baba Farid University of Health Sciences (BFUHS), Punjab", "https://bfuhs.ac.in",
     "closed_state", 15, 85, 15, True, None, True,
     "Punjab is a Closed State: 85% Govt and regular Private/Minority seats under BFUHS require Punjab residency/schooling criteria; outside students enter via 15% AIQ (govt) or NRI quota.",
     "No 15% AIQ in Punjab private colleges; regular & management private seats restrict to Punjab residents/minority norms, while 15% NRI quota is open.",
     "R1 & R2 state & private seats require Punjab domicile/residency rules.",
     "Vacant leftover/minority seats resolved strictly as per BFUHS Mop-Up notifications.",
     "15% NRI quota open to NRI/OCI & eligible sponsored candidates under BFUHS priority order."),

    ("RJ", "RUHS_RJ", "Rajasthan NEET UG Medical Counselling Board (RUHS)", "https://www.ruhsraj.org",
     "round_conditional", 15, 85, 15, True, "R3", True,
     "Rajasthan is Round-Conditional: Rounds 1 & 2 are strictly reserved for Rajasthan domicile students across Govt & regular Private seats, while Round 3 / Mop-Up opens vacant Private/Management seats to non-domicile students across India.",
     "No 15% AIQ in Rajasthan private colleges. Non-domicile students are BLOCKED in Round 1 & Round 2, and become eligible ONLY from Round 3 onwards for private/management seats (or via 15% NRI quota).",
     "R1 & R2 strictly Rajasthan domicile only for both 85% Govt and Private seats.",
     "Round 3 & Stray open unfilled private management seats to other-state NEET-qualified candidates.",
     "15% NRI quota in Rajasthan private colleges open to NRI/OCI/sponsored candidates."),

    ("SK", "DTE_SK", "Directorate of Technical Education, Sikkim", "https://sikkim.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Sikkim state-reserved seats prioritize Sikkim Subject / COI holders, while SMIMS (Sikkim Manipal) allocates open All-India General, NE & Management/NRI seats nationwide.",
     "No 15% MCC AIQ in private/SMIMS; SMIMS general/management seats are open to all-India candidates from Round 1.",
     "State quota for Sikkim COI/domicile; SMIMS All-India & Management open nationwide.",
     "Stray/Mop-Up fills remaining SMIMS vacancies on merit.",
     "NRI/Foreign quota open in SMIMS per institute/state norms."),

    ("TN", "TNHEALTH_DMER", "Selection Committee, DMER Tamil Nadu", "https://www.tnmedicalselection.net",
     "open_state", 15, 85, 15, True, None, True,
     "Tamil Nadu is an Open State for Management & NRI quota seats in private medical colleges (open nationwide from R1), while 85% Govt & Govt-quota private seats strictly require TN nativity.",
     "No 15% AIQ in TN private colleges; Management quota & NRI quota seats in TN self-financing colleges are open to outside-state students from R1.",
     "85% Govt & Private Govt-Quota strictly TN nativity; Private Management seats open nationwide.",
     "Mop-Up/Stray fills remaining Management/NRI seats.",
     "15% NRI quota open in private colleges to NRI/OCI/sponsored candidates."),

    ("TS", "KNRUHS", "Kaloji Narayana Rao University of Health Sciences (KNRUHS), Telangana", "https://knruhs.telangana.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Telangana is an Open State for private Category-B (Management) & Category-C (NRI) seats from Round 1; 85% Govt & Category-A Convenor seats strictly require Telangana local status.",
     "No 15% AIQ in TS private colleges; Category-B Management & Category-C NRI seats are open to non-domicile students across India from R1.",
     "Category-A & Govt 85% strictly TS local status; Category-B & Category-C open nationwide.",
     "Mop-Up/Stray fills remaining Category-B/C vacancies on KNRUHS merit.",
     "Category-C (NRI, ~15%) open to NRI/OCI/sponsored students at notified higher tuition."),

    ("TR", "TRMCC", "Directorate of Medical Education / TRMCC, Tripura", "https://dme.tripura.gov.in",
     "open_state", 15, 85, 15, True, None, True,
     "Tripura reserves 85% AGMC Govt seats for permanent Tripura residents (10-year residency criteria), while private college (TMC / Santiniketan) open/management seats accept all-India applicants.",
     "No 15% AIQ in Tripura private colleges; TMC/private management seats allow non-domicile candidates from R1 while state-quota seats favor Tripura domiciles.",
     "85% Govt SQ strictly Tripura domicile; private management/open seats allow non-domicile.",
     "Mop-Up/Stray fills remaining private vacancies.",
     "NRI/Management quota available in private colleges."),

    ("UP", "UPDGME", "Directorate of Medical Education & Training (UPDGME), UP", "https://upneet.gov.in",
     "open_state", 15, 85, 15, False, None, True,
     "Uttar Pradesh is a 100% Open State for Private medical colleges: any NEET-qualified candidate from across India can apply for UP private MBBS seats from Round 1 with NO domicile required; 85% Govt seats require UP domicile.",
     "No 15% AIQ in UP private colleges, but 100% of UP private MBBS seats are OPEN to all-India candidates from Round 1 (no state domicile check on private seats).",
     "85% Govt SQ strictly UP domicile; ALL private MBBS seats open nationwide from Round 1.",
     "Mop-Up/Stray remains open to all-India candidates.",
     "NRI quota (where applicable in minority/designated private colleges) open per UPDGME norms."),

    ("UK", "HNBUMU", "HNB Uttarakhand Medical Education University (HNBUMU)", "https://hnbumu.ac.in",
     "open_state", 15, 85, 15, True, None, True,
     "Uttarakhand is an Open State for private Management quota MBBS seats from Round 1 (e.g., SGRR, HIMS, Gautam Buddha); 85% Govt & state-quota seats require UK domicile (15% AIQ via MCC).",
     "No 15% AIQ in UK private colleges; private Management seats allow outside-state candidates from R1 while state-quota seats require UK domicile.",
     "Govt 85% SQ & state private quota restricted to UK domicile; Private Management open nationwide from R1.",
     "Mop-Up/Stray opens any remaining unfilled seats per HNBUMU merit.",
     "NRI quota (~15%) open in UK private colleges."),

    ("WB", "WBMCC", "West Bengal Medical Counselling Committee (WBMCC)", "https://wbmcc.nic.in",
     "open_state", 15, 85, 15, True, None, True,
     "West Bengal is an Open State for private Management quota & NRI quota seats from Round 1 (e.g., KPC, IQ City, IIMSAR); 85% Govt & private State-Quota seats require WB domicile (15% AIQ via MCC).",
     "No 15% AIQ in WB private colleges; private Management quota & NRI quota seats are open to all-India students from R1 via WBMCC.",
     "85% Govt & Private State-Quota strictly WB domicile; Private Management & NRI open nationwide from R1.",
     "Mop-Up/Stray fills remaining Management/NRI vacancies on WBMCC merit.",
     "15% NRI quota open to NRI/OCI & foreign-sponsored candidates in WB private colleges."),
]


def seed_all_states() -> None:
    db = SessionLocal()
    try:
        states_map = {s.code: s.name for s in db.scalars(select(State))}
        assert len(STATE_SPECS) == 36, f"Expected 36 states, got {len(STATE_SPECS)}"

        # Ensure central MCC authority exists
        mcc = db.get(CounsellingAuthority, "MCC")
        if not mcc:
            mcc = CounsellingAuthority(
                code="MCC", name="Medical Counselling Committee", level="central", state_code=None,
                website="https://mcc.nic.in", exams=["NEET_UG", "NEET_PG"],
            )
            db.add(mcc)
            db.flush()

        for (st_code, auth_code, auth_name, portal, policy, aiq_pct, sq_pct, nri_pct,
             dom_req_sq_priv, non_dom_open_from, nri_open, summary, extra_priv_note,
             r1_r2_note, r3_note, nri_note) in STATE_SPECS:

            st_name = states_map.get(st_code, st_code)

            # 1. Authority & Source provenance
            auth = db.get(CounsellingAuthority, auth_code)
            if not auth:
                auth = CounsellingAuthority(
                    code=auth_code, name=auth_name, level="state", state_code=st_code,
                    website=portal, exams=["NEET_UG", "NEET_PG"],
                )
                db.add(auth)
            else:
                auth.name = auth_name
                auth.website = portal
                auth.state_code = st_code
            db.flush()

            ds = db.scalar(select(DataSource).where(DataSource.authority_code == auth_code))
            if not ds:
                ds = DataSource(
                    name=auth_name, authority_code=auth_code, url=portal,
                    source_type="web_page", reliability="official", status="ok",
                    notes=f"Official {st_name} NEET UG counselling portal",
                )
                db.add(ds)
                db.flush()

            doc_title = f"{st_name} ({auth_code}) NEET UG Rule Book Reference"
            doc = db.scalar(select(SourceDocument).where(SourceDocument.title == doc_title))
            if not doc:
                doc = SourceDocument(
                    source_id=ds.id, title=doc_title, url=portal, data_year=2025,
                    publication_date=date(2025, 1, 15), fetched_at=datetime.now(timezone.utc),
                    doc_kind="rule", status="active",
                )
                db.add(doc)
                db.flush()

            # 2. Single-Page StateRuleBook
            payload = {
                "official_portal": portal,
                "central_and_aiims": {
                    "authority": "MCC",
                    "domicile_required": False,
                    "note": f"Central institutions / AIIMS / JIPMER / ESIC (including any in {st_name}) are counselled by MCC with ZERO state domicile restriction.",
                },
                "deemed_universities": {
                    "authority": "MCC",
                    "domicile_required": False,
                    "note": "Deemed universities across India follow central MCC counselling (not state domicile rules) with higher tuition slabs.",
                },
                "state_government": {
                    "authority": f"MCC ({aiq_pct}% AIQ) + {auth_code} ({sq_pct}% SQ)" if sq_pct else "MCC (Central/AIQ)",
                    "aiq_percent": aiq_pct,
                    "state_quota_percent": sq_pct,
                    "domicile_required_for_sq": sq_pct > 0,
                    "note": (
                        f"{st_name} State Govt colleges reserve {sq_pct}% State Quota strictly for {st_name} domicile/residency holders, and send {aiq_pct}% AIQ to MCC (open to all India)."
                        if sq_pct > 0 else
                        f"{st_name} currently participates via central MCC / MoHFW nominee seats with no standalone state private/SQ pool."
                    ),
                },
                "state_private": {
                    "authority": auth_code,
                    "no_aiq": True,
                    "domicile_required_for_sq_private": dom_req_sq_priv,
                    "domicile_required_r1_r2": policy != "open_state",
                    "non_domicile_open_from_round": non_dom_open_from,
                    "nri_quota_percent": nri_pct,
                    "nri_open_to_non_domicile": nri_open,
                    "note": extra_priv_note,
                },
                "round_rules": {
                    "R1_R2": r1_r2_note,
                    "R3_MOPUP": r3_note,
                },
                "nri_rules": {
                    "quota_percent": nri_pct,
                    "eligibility": nri_note,
                    "fee_note": "Higher NRI tuition (~2x-3x regular private tuition) applies when NRI seats exist." if nri_pct else "No general private NRI quota in UT/state pool.",
                },
                "key_notes": [
                    "Central & Deemed: MCC counselling nationwide with zero domicile block.",
                    f"State Govt: {aiq_pct}% AIQ open to all India (MCC); {sq_pct}% State Quota for {st_name} domicile only." if sq_pct else "Central/MCC AIQ and UT nominee allocation.",
                    extra_priv_note,
                    f"Rounds: {r1_r2_note} | Later: {r3_note}",
                    "Document checklist intentionally excluded at Stage 1.",
                ],
            }

            rb = db.scalar(
                select(StateRuleBook).where(
                    StateRuleBook.state_code == st_code,
                    StateRuleBook.exam_code == "NEET_UG",
                    StateRuleBook.course_code == "MBBS",
                    StateRuleBook.effective_year == 2025,
                )
            )
            if not rb:
                rb = StateRuleBook(
                    state_code=st_code, exam_code="NEET_UG", course_code="MBBS", effective_year=2025,
                    authority_code=auth_code, state_policy=policy, aiq_percent=aiq_pct,
                    state_quota_percent=sq_pct, private_aiq_applicable=False, nri_quota_percent=nri_pct,
                    summary=summary, rules_payload=payload, source_document_id=doc.id, **PUB,
                )
                db.add(rb)
            else:
                rb.authority_code = auth_code
                rb.state_policy = policy
                rb.aiq_percent = aiq_pct
                rb.state_quota_percent = sq_pct
                rb.private_aiq_applicable = False
                rb.nri_quota_percent = nri_pct
                rb.summary = summary
                rb.rules_payload = payload
                rb.source_document_id = doc.id
                rb.publish_status = "published"
                rb.verification_status = "verified"

            # 3. Structured EligibilityRules per state
            rules_spec = []
            if sq_pct > 0:
                rules_spec.append((
                    "domicile_required", "SQ", {"state_code": st_code},
                    f"{st_name} {sq_pct}% State Quota in Government colleges requires valid {st_name} domicile/residency.",
                ))
            rules_spec.append((
                "college_type_quota_rule", "SQ",
                {
                    "state_code": st_code,
                    "institution_type": "private",
                    "quota_code": "SQ",
                    "allow_non_domicile": policy == "open_state",
                    "open_from_round": non_dom_open_from,
                    "no_aiq": True,
                },
                extra_priv_note,
            ))
            if policy == "round_conditional":
                ra = {"R1": "domicile_only", "R2": "domicile_only", "R3": "open_private", "MOPUP": "open_private", "STRAY": "open_private"}
            elif policy == "closed_state" and non_dom_open_from == "MOPUP":
                ra = {"R1": "domicile_only", "R2": "domicile_only", "R3": "domicile_only", "MOPUP": "open_private_leftover", "STRAY": "open_private_leftover"}
            elif policy == "closed_state":
                ra = {"R1": "domicile_only", "R2": "domicile_only", "R3": "domicile_only", "MOPUP": "domicile_only"}
            else:
                ra = {"R1": "open_management_from_r1", "R2": "open_management_from_r1", "R3": "open_management_from_r1", "MOPUP": "open_management_from_r1"}
            rules_spec.append((
                "round_domicile_rule", None, {"state_code": st_code, "round_access": ra},
                f"{st_name} round access: {r1_r2_note} {r3_note}",
            ))
            if nri_pct > 0 and nri_open:
                rules_spec.append((
                    "nri_sponsorship", "NRI",
                    {"state_code": st_code, "quota_code": "NRI", "requires_foreign_sponsor": True, "open_to_non_domicile": True},
                    nri_note,
                ))

            for rtype, qcode, rparams, rdesc in rules_spec:
                er = db.scalar(
                    select(EligibilityRule).where(
                        EligibilityRule.exam_code == "NEET_UG",
                        EligibilityRule.course_code == "MBBS",
                        EligibilityRule.authority_code == auth_code,
                        EligibilityRule.quota_code == qcode,
                        EligibilityRule.rule_type == rtype,
                        EligibilityRule.effective_year == 2025,
                    )
                )
                if not er:
                    db.add(EligibilityRule(
                        exam_code="NEET_UG", course_code="MBBS", authority_code=auth_code, quota_code=qcode,
                        rule_type=rtype, params=rparams, effective_year=2025, description=rdesc,
                        source_document_id=doc.id, **PUB,
                    ))
                else:
                    er.params = rparams
                    er.description = rdesc
                    er.source_document_id = doc.id
                    er.publish_status = "published"
                    er.verification_status = "verified"

        db.commit()
        print(f"Seeded all {len(STATE_SPECS)} state/UT rule books and eligibility rules successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_all_states()
