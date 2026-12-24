"""Official-data converters (docx -> Import Centre CSV), the loader, and the eligibility rules they rely on.

Converter fixtures are tiny hand-made tables in the printed layout of each authority's list; they never reach a
real database outside the test DB.
"""
from __future__ import annotations

import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import College, Cutoff, MarksRankPoint, QualifyingCutoff, SourceDocument
from app.services import eligibility as elig
from app.services.official_data import LoadError, load_dir
from tests.conftest import make_user

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("official_data_script", ROOT / "backend" / "scripts" / "official_data.py")
conv = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(conv)


def _docx(path: Path, tables: list[list[list[str]]]) -> Path:
    docx = pytest.importorskip("docx")
    d = docx.Document()
    for rows in tables:
        t = d.add_table(rows=len(rows), cols=len(rows[0]))
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                t.cell(r, c).text = v
    d.save(str(path))
    return path


def _rows(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(encoding="utf-8")))


HR_HDR = ["SrNo", "LoginId", "NEET\n Rank", "NEET\nScore", "CandName", "Institute", "Allotted Course\nRound - 1", "Allotted Category Round -",
          "Remark Round - 1", "Institute", "Allotted Course\nRound - 2", "Allotted Category Round -", "Remark Round - 2"]


def test_haryana_converter_keeps_quotas_and_categories_apart(tmp_path):
    a, b = "Alpha Govt. Medical College, Town", "Beta Medical College, City"
    src = _docx(tmp_path / "hr.docx", [
        [HR_HDR,
         ["1", "100", "1000", "690", "NAME ONE", "-", "-", "-", "Not Participated", a, "M.B.B.S.", "OPEN_CAT", "Allotted"],
         ["2", "101", "1500", "688", "NAME TWO", a, "M.B.B.S.", "OPEN_CAT", "Joined", a, "M.B.B.S.", "OPEN_CAT", "No Change"]],
        # header is printed only once; this table continues the list
        [["3", "102", "400000", "300", "NAME THREE", "-", "-", "-", "Not Participated", b, "M.B.B.S.", "MGT", "Allotted"],
         ["4", "103", "900000", "200", "NAME FOUR", "-", "-", "-", "Not Participated", b, "M.B.B.S.", "NRI Category - II", "Allotted"],
         ["5", "104", "20000", "640", "NAME FIVE", "-", "-", "-", "Not Participated", a, "B.D.S.", "BCA_PWBD", "Allotted"],
         ["6", "105", "25000", "630", "NAME SIX", "-", "-", "-", "Not Participated", a, "M.B.B.S.", "SC_ESM_FF Priority-VI", "Allotted"]],
    ])
    out = tmp_path / "out"
    rep = conv.convert_haryana(src, out, 2024)
    assert rep["candidates"] == 6 and rep["excluded"] == {"category:SC_ESM_FF Priority-VI": 1}
    cut = {(r["college"], r["course_code"], r["quota_code"], r["category_code"], r["round"]): r for r in _rows(out / "hr_2024_cutoffs.csv")}
    ka, kb = conv.college_ref(a, "HR"), conv.college_ref(b, "HR")
    assert cut[(ka, "MBBS", "SQ", "GEN", "R2")]["closing_rank"] == "1500" and cut[(ka, "MBBS", "SQ", "GEN", "R2")]["seats_allotted"] == "2"
    assert cut[(ka, "MBBS", "SQ", "GEN", "R1")]["closing_rank"] == "1500"
    assert (kb, "MBBS", "MGMT", "GEN", "R2") in cut and (kb, "MBBS", "NRI", "GEN", "R2") in cut
    assert (ka, "BDS", "SQ", "HR_BCA_PWD", "R2") in cut
    assert not any(k[3] == "GEN" and k[2] == "SQ" and k[0] == kb for k in cut), "management/NRI seats must never become open seats"
    cols = {r["name"]: r["institution_type"] for r in _rows(out / "hr_2024_colleges.csv")}
    assert cols == {a: "government", b: "unverified"}
    pts = _rows(out / "hr_2024_marks_rank.csv")
    assert len(pts) == 6 and {"marks", "rank"} <= set(pts[0])
    text = "".join(p.read_text() for p in out.iterdir())
    assert "NAME ONE" not in text and "100," not in text.replace("1000", ""), "no candidate names or login ids in outputs"
    man = json.loads((out / "manifest.json").read_text())
    assert {f["dataset"] for f in man["files"]} == {"colleges", "cutoffs", "marks_rank"}
    assert all(f["source"]["sha256"] and f["source"]["reliability"] == "secondary" for f in man["files"])


BR_HDR16 = ["UGMAC ID", "NEET APL", "NAME", "SEX", "CAT", "RANK", "UR R", "CAT R", "RCG R", "DQ R", "", "INSTITUTE", "COURSE",
            "ALLOTTED \nCATEGORY", "SEAT TYPE", "REMARK"]
BR_HDR15 = [h for h in BR_HDR16 if h != ""]


def test_bihar_converter_handles_both_layouts_and_excludes_uncertain_seats(tmp_path):
    src = _docx(tmp_path / "br.docx", [
        [BR_HDR16,
         ["724001", "2401", "A", "M", "BC", "20", "UR- 1", "", "", "", "P.M.C.PATNA", "", "M.B.B.S.", "UR", "GENERAL SEAT", "Against UR seat"],
         ["724002", "2402", "B", "F", "UR", "1094", "UR- 5", "", "", "", "P.M.C.PATNA", "", "M.B.B.S.", "UR", "FEMALE SEAT", "x"]],
        [BR_HDR15,
         ["724003", "2403", "C", "F", "EBC", "9706", "", "", "", "", "N.M.C. PATNA", "M.B.B.S.", "EBC", "GENERAL SEAT", "x"],
         ["724004", "2404", "D", "M", "BC", "9900", "", "", "", "", "N.M.C. PATNA", "M.B.B.S.", "RCG", "GENERAL SEAT", "x"],
         ["724005", "2405", "E", "M", "UR", "50000", "", "", "", "", "N.M.C. PATNA", "M.B.B.S.", "DQ", "GENERAL SEAT", "x"],
         ["724006", "2406", "F", "M", "UR", "70000", "", "", "", "", "B.V.C. PATNA", "B.V.Sc. & A.H.", "UR", "GENERAL SEAT", "x"]],
    ])
    out = tmp_path / "out"
    rep = conv.convert_bihar(src, out, 2024)
    assert rep["candidates"] == 6 and rep["seats"] == 4
    assert rep["excluded"] == {"seat_type:FEMALE SEAT": 1, "category:DQ": 1}
    cut = {(r["college"], r["course_code"], r["category_code"]): r["closing_rank"] for r in _rows(out / "br_2024_cutoffs.csv")}
    assert cut == {(conv.college_ref("P.M.C.PATNA", "BR"), "MBBS", "GEN"): "20", (conv.college_ref("N.M.C. PATNA", "BR"), "MBBS", "BR_EBC"): "9706",
                   (conv.college_ref("N.M.C. PATNA", "BR"), "MBBS", "BR_RCG"): "9900", (conv.college_ref("B.V.C. PATNA", "BR"), "BVSC", "GEN"): "70000"}


def test_nta_category_mapping():
    assert conv.nta_categories("UR") == ["GEN"]
    assert conv.nta_categories("UR/EWS") == ["GEN", "EWS"]
    assert conv.nta_categories("UR/EWS-PwBD") == ["GEN_PWD", "EWS_PWD"]
    with pytest.raises(ValueError):
        conv.nta_categories("OBC-NCL-XYZ")


def _mini_official_dir(tmp: Path) -> Path:
    tmp.mkdir()
    (tmp / "c.csv").write_text("name,state_code,institution_type\nGamma Govt. Medical College,BR,government\n")
    ref = conv.college_ref("Gamma Govt. Medical College", "BR")
    (tmp / "k.csv").write_text("exam_code,year,college,course_code,authority_code,quota_code,category_code,round,opening_rank,closing_rank,seats_allotted\n"
                               f"NEET_UG,2024,{ref},MBBS,BR_BCECE,SQ,BR_EBC,FINAL,9000,11000,4\n"
                               f"NEET_UG,2024,{ref},MBBS,BR_BCECE,SQ,GEN,FINAL,3000,7000,9\n"
                               f"NEET_UG,2024,{ref},MBBS,BR_BCECE,NRI,GEN,FINAL,900000,950000,2\n")
    src = {"title": "Test list", "publisher": "Test Board", "url": None, "reliability": "secondary", "doc_kind": "allotment",
           "sha256": "ab" * 32, "data_year": 2024}
    (tmp / "manifest.json").write_text(json.dumps({"files": [
        {"file": "c.csv", "dataset": "colleges", "order": 20, "source": src},
        {"file": "k.csv", "dataset": "cutoffs", "order": 30, "source": src}]}))
    return tmp


def test_loader_imports_with_provenance_and_is_idempotent(db, tmp_path):
    d = _mini_official_dir(tmp_path / "off")
    plain = make_user(db, "student", email="nobody@example.com")
    with pytest.raises(LoadError):
        load_dir(db, d, verify_by=plain.email)
    reviewer = make_user(db, "super_admin", email="rev@example.com", name="Reviewer")
    rep = load_dir(db, d, verify_by=reviewer.email)
    assert [r["inserted"] for r in rep] == [1, 3]
    c = db.scalar(select(Cutoff).where(Cutoff.category_code == "BR_EBC"))
    assert c.publish_status == "published" and c.verification_status == "verified" and c.verified_by_id == reviewer.id
    doc = db.get(SourceDocument, c.source_document_id)
    assert doc.sha256 == "ab" * 32 and doc.data_year == 2024
    again = load_dir(db, d, verify_by=reviewer.email)
    assert [(r["inserted"], r["updated"]) for r in again] == [(0, 0), (0, 0)]
    assert db.scalar(select(func.count()).select_from(College)) == 1


def test_loader_without_reviewer_leaves_drafts(db, tmp_path):
    load_dir(db, _mini_official_dir(tmp_path / "off"))
    assert {c.publish_status for c in db.scalars(select(Cutoff))} == {"draft"}


def test_state_category_and_restricted_quotas(db, tmp_path):
    reviewer = make_user(db, "super_admin", email="rev@example.com", name="Reviewer")
    load_dir(db, _mini_official_dir(tmp_path / "off"), verify_by=reviewer.email)
    # EBC candidate from Bihar: competes for EBC seats (11,000) as well as open seats; NRI seats are not shown unasked
    r = elig.analyse(db, elig.StudentInput(rank=10_000, category_code="OBC", state_category_code="BR_EBC", domicile_state="BR"))
    got = {(o["quota_code"], o["category_code"]) for o in r["options"]}
    assert ("SQ", "BR_EBC") in got and ("NRI", "GEN") not in got
    assert r["seat_categories_considered"] == ["OBC", "BR_EBC", "GEN"]
    # same state category claimed by a non-domicile candidate is never applied
    r = elig.analyse(db, elig.StudentInput(rank=10_000, category_code="OBC", state_category_code="BR_EBC", domicile_state="HR"))
    assert all(o["category_code"] != "BR_EBC" for o in r["options"])
    # NRI seats appear when the NRI quota is requested
    r = elig.analyse(db, elig.StudentInput(rank=900_000, quotas=["NRI"], domicile_state="BR"))
    assert {o["quota_code"] for o in r["options"]} == {"NRI"}


def test_repository_official_data_is_consistent(db):
    """The shipped data/official files validate cleanly against the seeded reference data (no row may be dropped)."""
    d = ROOT / "data" / "official"
    if not (d / "manifest.json").exists():
        pytest.skip("data/official not present")
    rep = load_dir(db, d)
    man = json.loads((d / "manifest.json").read_text())
    assert [r["file"] for r in rep] == [f["file"] for f in man["files"]]
    for r, f in zip(rep, man["files"]):
        assert r["rows"] == f["rows"], f["file"]  # every row validated (the loader stops on any invalid row)
        # a college, or a (marks, AIR) point printed in two lists of one year, is loaded once
        if f["dataset"] in ("colleges", "marks_rank"):
            assert r["inserted"] + r["updated"] <= f["rows"], f["file"]
        else:
            assert r["inserted"] == f["rows"], f["file"]
    assert db.scalar(select(func.count()).select_from(QualifyingCutoff)) == 78
    assert db.scalar(select(func.count()).select_from(MarksRankPoint)) > 4000
    # every imported row carries provenance
    assert db.scalar(select(func.count()).select_from(Cutoff).where(Cutoff.source_document_id.is_(None))) == 0


def test_mcc_labels_and_institute_identity():
    # quota labels are matched on letters only (the PDFs split words: 'Deemed/Pai d Seats Quota')
    assert conv._MCC_QUOTA_KEYS["deemedpaidseatsquota"] == "DEEMED"
    assert conv._MCC_QUOTA_KEYS["delhiuniversityquota"] == "INTERNAL"
    assert "foreigncountryquota" not in conv._MCC_QUOTA_KEYS  # unmapped quotas are excluded, never guessed
    assert conv.mcc_category("EWS PwD") == "EWS_PWD" and conv.mcc_category("Open (Priority: 1)") == "GEN"
    assert conv._place_state("Kasturba Medical College, Mangalore, India") == "KA"
    assert conv._place_state("Some College, Pune, Chennai") is None  # two states named: not identified
    raws = {
        "Maulana Azad Medical College, New Delhi, Bahadur Shah Zafar Marg, Delhi (NCT), 110002": 5,
        "GOVT. DENTAL COLLEGE & HOSP.,NAGPUR, Medical Square, Maharashtra, 440003": 3,
        "GOVT. DENTAL COLLEGE & HOSP.,MUMBAI, P D Mello Road, Maharashtra, 400001": 3,
        "Maulana Azad Medical College, New Delhi": 2,  # 2019-21 style: no address
        "Unknown Institute": 1,
    }
    from collections import Counter

    ident_of, name_of, _v, unmatched = conv._mcc_institutes(Counter(raws))
    keys = list(raws)
    assert ident_of[keys[0]] == ident_of[keys[3]] and ident_of[keys[0]][0] == "DL"
    assert ident_of[keys[1]] != ident_of[keys[2]]  # generic name: one institute per place
    assert "Unknown Institute" in unmatched


def test_mp_category_classes_and_number_layouts():
    spec = importlib.util.spec_from_file_location("mp_extract", ROOT / "backend" / "scripts" / "mp_extract.py")
    mpx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mpx)
    # 4-number layout (AIR, AIR, score, score) and the 2019 8-number layout (AIR, merit rank, percentile, score)
    assert mpx._numbers(["4624", "13656", "686", "668"]) == (4624, 13656, 686.0, 668.0)
    assert mpx._numbers(["31847", "31847", "1236", "1236", "97.71", "97.71", "532", "532"]) == (31847, 31847, 532.0, 532.0)
    assert mpx._numbers(["13656", "4624", "686", "668"]) is None  # out of order: never guessed
    g = conv._mp_seat_groups
    assert g({"cat": "UR/X/OP", "domicile": "Y"}) == ("SQ", "GEN")
    assert g({"cat": "OBC/PH/OP", "domicile": "Y"}) == ("SQ", "OBC_PWD")
    assert g({"cat": "UR/X/OP", "domicile": "N"}) == ("OPEN_STATE", "GEN")
    assert g({"cat": "NRI", "domicile": "Y"}) == ("NRI", "GEN")
    assert g({"cat": "SC/GS/OP", "domicile": "Y"}) == "class:GS"  # government-school seats need a certificate: excluded


def test_rj_seat_codes_and_horizontal_holders():
    seat, grp = conv._rj_seat, conv._rj_group
    # 2023-25 cell and 2026 columns
    assert seat({"college": "MBBS, SMS MC, Jaipur (Govt. Seat)"}) == ("MBBS", "SMS MC, Jaipur", "Government")
    assert seat({"college": "BDS-Jaipur Dental College, Jaipur (Gen. Seat)"}) == ("BDS", "Jaipur Dental College, Jaipur", "General")
    assert seat({"course": "MBBS", "college": "JIET Medical College and Hospital, Jodhpur (Management)"})[2] == "Management"
    assert seat({"college": "MBBS, Geetanjali MC, Udaipur (Gen. Seat) - Court Order"}) == "court_order"
    assert seat({"course": "BDS", "college": "Dr. S. S. Tantia Dental College, Hospital &"}) == "seat_type_not_printed"
    # seat category: 2nd token in 2023-25 ('MBC OBB -' = MBC candidate on an OBC seat), the whole code in 2026
    assert grp({"cat_allotted": "MBC OBB -", "cat_considered": "MBC - -"}) == ("OBC", "OBB")
    assert grp({"cat_allotted": "EBB", "cat_considered": "EWS", "addl": "--"}) == ("EWS", "EBB")
    assert grp({"cat_allotted": "SAB", "cat_considered": "ST", "addl": "--"}) == ("RJ_SA", "SAB")
    assert grp({"cat_allotted": "GEN URG -", "cat_considered": "GEN - -"}) == "women_reserved_seat"
    # PwD / ex-servicemen holders can sit far below the category's closing rank: excluded in every layout
    assert grp({"cat_allotted": "OBC OBB -", "cat_considered": "OBC PwD -"}) == "horizontal_reservation_holder"
    assert grp({"cat_allotted": "URB", "cat_considered": "General", "addl": "PwBD"}) == "horizontal_reservation_holder"
    assert grp({"cat_allotted": "URB", "cat_considered": "OBC NCL"}) == ("GEN", "URB")  # 'NCL' is not an extra category
    assert grp({"cat_allotted": "URB", "cat_considered": "General", "addl": "NRI Verified (Rajasthan)"}) == ("GEN", "URB")
    # every printed college spelling binds to exactly one college
    keys = {}
    for printed, _mcc, alts in conv.RJ_COLLEGES:
        for n in [printed, *alts]:
            assert keys.setdefault(conv._name_key(n), printed) == printed


def test_up_merit_list_points_keep_order(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    (src / "m.pdf").write_bytes(b"%PDF-1.4 test")
    (src / "sources.json").write_text(json.dumps({"files": [{"file": "m.pdf", "year": 2026, "title": "t", "url": "https://example.org/m.pdf"}]}))
    lines = [{"marks": 710, "rank": 7}, {"marks": 690, "rank": 107}, {"marks": 700, "rank": 200},  # 700 after 690: dropped
             {"marks": 690, "rank": 107}, {"marks": 800, "rank": 1}]  # duplicate and impossible marks: ignored
    (src / "m.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    rep = conv.convert_up(src, out)
    assert rep["up_2026_marks_rank.csv"] == {"points": 2, "dropped_out_of_order": 1}
    rows = list(csv.DictReader((out / "up_2026_marks_rank.csv").open()))
    assert [(r["marks"], r["rank"]) for r in rows] == [("710", "7"), ("690", "107")]


def test_wb_category_labels():
    c = conv._wb_category
    assert c("UR", "MEDICAL COLLEGE, KOLKATA", 2024) == "GEN"
    assert c("OBC-A (Non- Creamy Layer)", "MEDICAL COLLEGE, KOLKATA", 2024) == "WB_OBCA"
    assert c("OBC-B (Non- Creamy Layer) PwD", "MEDICAL COLLEGE, KOLKATA", 2025) == "WB_OBCB_PWD"
    assert c("UR PwD", "MEDICAL COLLEGE, KOLKATA", 2026) == "GEN_PWD"
    # 'OBC' is ESIC's central list in every year, and West Bengal's single list elsewhere from 2026
    assert c("OBC (Non-Creamy Layer)", "ESI PGI MSR AND ESIC MEDICAL COLLEGE JOKA KOLKATA", 2026) == "OBC"
    assert c("OBC (Non-Creamy Layer)", "MEDICAL COLLEGE, KOLKATA", 2026) == "WB_OBC"
    assert c("XYZ", "MEDICAL COLLEGE, KOLKATA", 2026) is None


def test_mh_seat_types():
    s = conv._mh_seat
    assert s("OPEN") == ("SQ", "GEN")
    assert s("OPEN (EMD)") == ("SQ", "GEN")  # reserved-category candidate on an OPEN seat: still an OPEN seat
    assert s("SEBC") == ("SQ", "MH_SEBC")
    assert s("NTC") == ("SQ", "MH_NTC")
    assert s("PWD-OBC PH") == ("SQ", "OBC_PWD")
    assert s("PWD-OPEN (EMD)") == ("SQ", "GEN_PWD")
    assert s("PWD PH") == ("SQ", "GEN_PWD")  # 2023 label
    assert s("I.Q.") == ("MGMT", "GEN")
    assert s("OPEN MINO") == ("MINORITY", "GEN")
    assert s("NRI NRI") == ("NRI", "GEN")
    # horizontal / special seats never set a category's cutoff
    for q, why in (("OPEN (W)", "women_reserved_seat"), ("OBC(W)", "women_reserved_seat"),
                   ("OPEN (W) (EMD)", "women_reserved_seat"), ("HOPENW", "women_reserved_seat"),
                   ("HOBC", "hilly_area_seat"), ("DEF1", "defence_seat"), ("MKB", "border_area_seat"),
                   ("ORPHANC OrphanC", "orphan_seat"), ("EMOBC (EMR)", "emr_seat_type"),
                   ("I.Q. MINO", "minority_institutional_seat"), ("AIQ AIQ", "aiq_reverted_seat"),
                   ("PWD-SC Against PH-SC", "converted_seat"),
                   ("SEBC Against SEBC", "converted_seat"), ("NTC Inter-se NT2-NT", "converted_seat"), ("XYZ", "unknown_seat_type")):
        assert s(q) == why, q


def test_gj_seat_types():
    s = conv._gj_seat
    assert s("GQ", "OP") == ("SQ", "GEN")
    assert s("GQ", "SE") == ("SQ", "GJ_SEBC")
    assert s("GQ", "EW") == ("SQ", "EWS")
    assert s("GQ", "SEPH") == ("SQ", "GJ_SEBC_PWD")
    assert s("GQ", "OPPH") == ("SQ", "GEN_PWD")
    assert s("LQ", "SC") == ("INTERNAL", "SC")  # municipal college local seats
    assert s("MQ", "MQ") == ("MGMT", "GEN")
    assert s("NQ", "NRI") == ("NRI", "GEN")
    assert s("AQ", "OP") == "aiq_ayush_seat"
    assert s("GQ", "XX") == "unknown_seat_type"
    assert s("MQ", "OP") == "unknown_seat_type"
    # MCC's spelling for colleges MCC also lists; Daman / Silvassa colleges keep their own UT
    assert conv._gj_display("AMED") == "B.J. MEDICAL COLLEGE, AHMEDABAD"
    assert conv._gj_state("DAMD") == "DH"


def test_od_seat_types():
    s = conv._od_seat
    assert s("HS", "OPNO") == ("SQ", "GEN")
    assert s("HS", "EBNO") == ("SQ", "OD_SEBC")
    assert s("HS", "EWNO") == ("SQ", "EWS")
    assert s("HS", "SCPH") == ("SQ", "SC_PWD")
    assert s("NRI", "OPNO") == ("NRI", "GEN")
    assert s("SGS", "OPNO") == "sgs_govt_school_quota"  # 7% government-school quota is left out
    assert s("HS", "OPGC") == "green_card_horizontal"
    assert s("HS", "STEX") == "ex_servicemen_horizontal"
    assert s("HS", "XXNO") == "unknown_seat_type"
    # OJEE spelling variants fold onto one college; MCC's spelling is the display name
    k = conv._OD_KEYS
    assert k[conv._od_key("DRIEMS Institute of Health Sciences and Hospital, Kairapari")] == ("DRIEMS", "MBBS")
    assert k[conv._od_key("JKMCH, Jajpur")] == k[conv._od_key("JKMCH, JAJPUR")]
    assert conv.OD_NAMES["SCB"] == "S.C.B. MEDICAL COLLEGE, CUTTACK"


def test_cg_seat_types_and_institutes():
    s = conv._cg_seat
    assert s("GQ", "UR-NC") == ("SQ", "GEN")
    assert s("GQ", "OBC-PH") == ("SQ", "OBC_PWD")
    assert s("GQ", "EWS-NC") == ("SQ", "EWS")
    assert s("Mgmt", "OBC-NC") == ("MGMT", "OBC")  # CG management seats carry a category
    assert s("NRI", "UR-NC") == ("NRI", "GEN")
    assert s("Minority", "UR-NC") == ("MINORITY", "GEN")
    assert s("NRI", "OBC-NC") == "unknown_seat_type"
    assert s("GQ", "ST-F") == "female_horizontal"
    assert s("GQ", "UR-EX") == "ex_servicemen_horizontal"
    assert s("GQ", "UR-FF") == "freedom_fighter_horizontal"
    assert s("GQ", "SST-NC") == "special_st_seat"
    ci = conv.cg_institute
    assert ci(["PT.JAWAHAR LAL NEHRU MEMORIAL MEDICAL COLLEGE, RAIPUR"], "MBBS") == "JNM"
    # 2025 prints only "GOVERNMENT MEDICAL COLLEGE, AMBIKAPUR": the place in the row's own cell wins over the
    # neighbouring row's full name in a wider window
    assert ci(["GOVERNMENT MEDICAL COLLEGE, AMBIKAPUR", "x", "y", "AMBIKAPUR PT.JAWAHAR LAL NEHRU"], "MBBS") == "AMBIKAPUR"
    assert ci(["Shri Balaji Institute of Dental Seciences, Raipur"], "BDS") == "BALAJI_DENTAL"
    assert ci(["Shri Balaji Institute Of Medical Science, Mowa Raipur"], "MBBS") == "BALAJI"
    assert ci(["Government MBBS & Dental BDS College,Raipur"], "BDS") == "GDC_RAIPUR"
    assert ci(["Jawahar ... Shankaracharya"], "MBBS") is None  # two names in one window: not guessed
    assert conv._cg_display("JNM") == "Pt. J N M MEDICAL COLLEGE, RAIPUR"


def test_tg_seat_types():
    s = conv._tg_seat
    assert s("OPEN-GEN") == ("SQ", "GEN")
    assert s("BCB-GEN-MRC") == ("SQ", "TS_BCB")  # meritorious reserved candidate still holds a BC-B seat
    assert s("SC2-GEN") == ("SQ", "TS_SC2")
    assert s("SC-GEN") == ("SQ", "SC")  # before the 2025 SC sub-classification
    assert s("ST-GEN-PHO") == ("SQ", "ST_PWD")
    assert s("MIN-GEN-MSM") == ("MINORITY", "GEN")
    assert s("OPEN-FEM") == "female_horizontal"
    assert s("OPEN-GEN-CAP") == "cap_horizontal"
    assert s("CTB-LOC-OPEN-GEN") == ("MGMT_LOCAL", "GEN")
    assert s("CTB-UNR-OPEN-GEN") == ("MGMT", "GEN")
    assert s("NRI-UNR-OPEN-GEN") == ("NRI", "GEN")
    assert s("CTB-LOC-MIN-GEN-MSM") == ("MINORITY", "GEN")
    assert s("NRI-UNR-MIN-GEN-MSM") == "nri_minority_seat"
    assert s("REG-LOC-BCD-GEN") == ("SQ", "TS_BCD")  # 2023 local seat
    assert s("REG-UNR-OPEN-GEN") == ("OPEN_STATE", "GEN")  # 2023 15% unreserved seat
    assert s("REG-AU-OPEN-GEN") == "regional_local_area_seat"
    assert s("MIN-GEN") == "unknown_seat_type"  # a minority seat must carry the MSM flag


def test_ap_seat_types():
    s = conv._ap_seat
    assert s("AU-OC-G") == ("SQ_AU", "GEN")
    assert s("SVU-BCD-G-MRC") == ("SQ_SVU", "AP_BCD")  # meritorious reserved candidate still holds a BC-D seat
    assert s("UR-OC-G") == ("OPEN_STATE", "GEN") == s("APUR-OC-G")
    assert s("AU-SC2-PH-G") == ("SQ_AU", "AP_SC2_PWD")
    assert s("SVU-MINORITY-G") == ("MINORITY", "GEN")
    assert s("UR-MINORITY-G") == "minority_unreserved_seat"
    assert s("AU-OC-F") == "female_horizontal"
    assert s("AU-OC-PH-G-CON") == "converted_seat"
    assert s("UR-OC-CAP-G") == "cap_horizontal"
    assert s("UR-ANGLO-G") == "anglo_horizontal"
    assert s("B2") == ("MGMT_LOCAL", "GEN")
    assert s("B1") == ("MGMT", "GEN")
    assert s("C") == ("NRI", "GEN")
    assert s("CA-SF") == s("C-L") == "unexplained_management_code"


def test_hp_seat_types_and_institutes():
    s = conv._hp_seat
    assert s("HP Quota", "General") == ("SQ", "GEN")
    assert s("HP Quota", "Economicaly Weaker Sections") == ("SQ", "EWS")  # header and cell text wrap inside words
    assert s("HP Quota", "Physically Handicap ped") == ("SQ", "GEN_PWD")
    assert s("HP Quota", "Single Girl child") == "special_category_seat"
    assert s("Managem ent Quota", "General") == ("MGMT", "GEN")
    assert s("NRI Quota", "NRI") == ("NRI", "GEN")
    assert s("", "General") == "unknown_quota"
    i = conv._hp_institute
    assert i("Dr RadhaKrishanan Govt Medical College Hamirpur")[1] == "government"
    assert i("Himachal Institute of Dental Sciences, Paonta Sahib, Sirmour.")[1] == "private"
    assert i("Some Other College") is None


def test_uk_seat_types_and_institutes():
    s = conv._uk_seat
    assert s("STATE QUOTA SEATS", "UR(OPEN)") == ("SQ", "GEN")
    assert s("STATE QUOTA", "OBC(NCL)( OPEN)") == ("SQ", "OBC")  # cell text wraps inside words
    assert s("STATE QUOTA SEATS", "SC") == ("SQ", "SC")
    assert s("STATE QUOTA SEATS", "EWS(PWD)") == ("SQ", "EWS_PWD")
    assert s("STATE QUOTA SEATS", "UR(WOME N)") == "women_horizontal"
    assert s("ALL INDIA - MANAGEME NT QUOTA", "UR") == ("OPEN_STATE", "GEN")
    assert s("NRI QUOTA SEATS", "UR") == ("NRI", "GEN")
    assert s("SEATS", "UR") == "unknown_quota"
    assert s("STATE QUOTA SEATS", "N)") == "unknown_category"
    i = conv._uk_institute
    assert i("Government Medical College, Haldwani")[0] == "UTTARANCHAL F HOSP TRUST MC"
    assert i("Seema Dental College, Rishikesh")[1:] == ("BDS", "private")
    assert i("Rishikesh") is None


def test_ap_2023_seat_layouts():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import ap_extract

    m = ap_extract.ALLOT_2023.search("AMCV - L - BC_B_G - PH - MRC")
    assert m.group(1, 4, 5, 6) == ("AMCV", "L", "BC_B_G", " - PH - MRC")
    m = ap_extract.ALLOT_2023.search("AU SMCV - AU - L - OC_F")  # a local-area value left of the code is no code
    assert m.group(1, 3, 4) == ("SMCV", "AU", "L")
    assert ap_extract.ALLOT_MQ_2023.search("GMCV - CA_SF").group(3) == "CA_SF"
    s = conv._ap_seat
    assert s("AU-BC-B-G-PH-MRC") == ("SQ_AU", "AP_BCB_PWD")
    assert s("OU-OC-G") == "ou_area_seat"
    assert s("APUR-OC-G") == ("OPEN_STATE", "GEN")
    assert s("B2") == ("MGMT_LOCAL", "GEN")


def test_py_seat_types():
    s = conv._py_seat
    assert s("GOVERNMENT QUOTA - U.T.", "UGE", "Indira Gandhi Medical College") == ("SQ", "GEN")
    assert s("GOVERNMENT QUOTA - U.T.", "UMB", "x") == ("SQ", "PY_MBC")
    assert s("GOVERNMENT QUOTA - U.T.", "UOB/GSS", "x") == "gss_horizontal"
    assert s("GOVERNMENT QUOTA - U.T.", "KGE", "x") == "karaikal_region_seat"
    assert s("MANAGEMENT QUOTA", "AGE", "x") == ("MGMT", "GEN")
    assert s("MANAGEMENT QUOTA", "UGE", "x") == "unexplained_category"
    assert s("NRI / NRI SPONSORED / OCI / PIO / FN", "AGE", "x") == ("NRI", "GEN")
    assert s("MANAGEMENT QUOTA", "AGE", "TELUGU MINORITY - Sri Venkateshwaraa") == "linguistic_minority_seat"


def test_tn_seat_types_and_mark_to_air():
    s = conv._tn_seat
    gq = {"list": "GQ", "quota": "GQ", "category": "", "community": "MBC&DNC"}
    assert s(gq) == ("SQ", "TN_MBC")
    assert s({**gq, "community": "OC"}) == ("SQ", "GEN")
    assert s({**gq, "category": "PWD"}) == "horizontal_seat"
    assert s({**gq, "quota": "A1"}) == "esic_insured_persons_quota"
    mq = {"list": "MQ", "quota": "MQ", "category": "Management Retained Quota", "community": None}
    assert s(mq) == ("MGMT", "GEN")
    assert s({**mq, "category": "Telugu Minority"}) == "minority_or_institution_seat"
    assert s({**mq, "quota": "NRI", "category": "NRI"}) == ("NRI", "GEN")
    # largest AIR seen at a mark; a mark between two seen marks ranks ahead of the next lower one
    table = {600: 9900, -601: 9800, 598: 10400, -599: 10300}
    assert conv._tn_air(table, 600) == 9900
    assert conv._tn_air(table, 599) == 10299
    assert conv._tn_air(table, 700) is None
    canon = conv._tn_canon(Counter({"MADRAS MEDICAL COLLEGE, CHENNAI": 300, "MADRAS MEDICAL COLLEGE": 25,
                                    "SREE MOOKAMBIKA INSTITUTE OF DENTAL SCIENCES, KANYAKUMARI": 80,
                                    "SREE MOOKAMBIKA INSTITUTE OF MEDICAL SCIENCES, KANYAKUMARI": 90}))
    assert canon["MADRAS MEDICAL COLLEGE"] == "MADRAS MEDICAL COLLEGE, CHENNAI"
    assert canon["SREE MOOKAMBIKA INSTITUTE OF DENTAL SCIENCES, KANYAKUMARI"] != \
        canon["SREE MOOKAMBIKA INSTITUTE OF MEDICAL SCIENCES, KANYAKUMARI"]
