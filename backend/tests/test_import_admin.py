"""Import engine (CSV/XLSX/JSON/PDF/ZIP), rollback, admin generic CRUD, publish workflow, exports."""
import io
import json
import zipfile

from openpyxl import Workbook, load_workbook

from app.models import College, Cutoff, ImportJob, RecordVersion
from tests.conftest import auth, make_user

COLLEGES_CSV = """College Name,Code,State,Type,City,Established,Hostel
Alpha Medical College,A001,Maharashtra,government,Pune,1990,yes
Beta Medical College,B002,KA,private,Mysuru,2001,no
Gamma Medical College,,MH,deemed,Mumbai,not-a-year,yes
Beta Medical College,B002,KA,private,Mysuru,2001,no
Delta Medical College,D004,ZZ,government,Nowhere,1980,yes
"""


def upload(client, h, dataset, filename, data, **form):
    return client.post("/api/v1/admin/imports", headers=h, data={"dataset": dataset, **form}, files={"file": (filename, data)})


def test_csv_import_full_flow_and_rollback(client, db):
    adm = make_user(db, "data_admin")
    h = auth(adm)
    r = upload(client, h, "colleges", "colleges.csv", COLLEGES_CSV.encode())
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["preview"]["total_rows"] == 5
    assert job["mapping"]["name"] == "College Name" and job["mapping"]["official_code"] == "Code" and job["mapping"]["state_code"] == "State"
    v = client.post(f"/api/v1/admin/imports/{job['id']}/validate", headers=h, json={"mapping": {**job["mapping"], "institution_type": "Type",
                                                                                                "established_year": "Established", "hostel_available": "Hostel"}}).json()
    assert v["valid_rows"] == 2 and v["duplicate_rows"] == 1 and v["invalid_rows"] == 2
    msgs = " ".join(e["message"] for e in v["errors"])
    assert "whole number" in msgs and "unknown state" in msgs and "duplicate of row 3" in msgs
    assert client.get(f"/api/v1/admin/imports/{job['id']}/errors.csv", headers=h).text.startswith("row,field,value,message")
    run = client.post(f"/api/v1/admin/imports/{job['id']}/run", headers=h, json={}).json()
    assert run["status"] == "completed" and run["inserted_rows"] == 2
    cols = db.query(College).all()
    assert {c.official_code for c in cols} == {"A001", "B002"}
    assert all(c.publish_status == "draft" and c.verification_status == "unverified" and c.import_job_id == job["id"] for c in cols)
    # re-import with a change → update + version bump; then rollback restores
    r2 = upload(client, h, "colleges", "c2.csv", b"name,official_code,state_code,institution_type,city\nAlpha Medical College,A001,MH,government,Pimpri\n")
    j2 = r2.json()
    client.post(f"/api/v1/admin/imports/{j2['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{j2['id']}/run", headers=h, json={}).json()["updated_rows"] == 1
    db.expire_all()
    assert db.query(College).filter_by(official_code="A001").one().city == "Pimpri"
    rb = client.post(f"/api/v1/admin/imports/{j2['id']}/rollback", headers=h).json()
    assert rb["rollback"]["restored"] == 1
    db.expire_all()
    assert db.query(College).filter_by(official_code="A001").one().city == "Pune"
    rb1 = client.post(f"/api/v1/admin/imports/{job['id']}/rollback", headers=h).json()
    assert rb1["rollback"]["deleted"] == 2
    assert db.query(College).count() == 0


def test_imports_refuse_direct_publish(client, db):
    h = auth(make_user(db, "data_admin"))
    j = upload(client, h, "colleges", "c.csv", b"name,official_code,state_code,institution_type\nX College,X1,MH,government\n").json()
    client.post(f"/api/v1/admin/imports/{j['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{j['id']}/run", headers=h, json={"publish_status": "published"}).json()["error"]["code"] == "publish_after_verify"


def _college(db, code="C1", name="Cutoff College"):
    c = College(slug=code.lower(), name=name, official_code=code, state_code="MH", institution_type="government", publish_status="published", verification_status="verified")
    db.add(c)
    db.commit()
    return c


def test_xlsx_json_zip_imports(client, db):
    _college(db)
    h = auth(make_user(db, "data_admin"))
    wb = Workbook()
    ws = wb.active
    ws.append(["Year", "College Code", "Course", "Authority", "Quota", "Category", "Round", "Opening", "Closing AIR"])
    ws.append([2024, "C1", "MBBS", "MCC", "AIQ", "UR", "R1", 100, 900])
    ws.append([2024, "C1", "MBBS", "MCC", "AIQ", "OBC", "R1", 500, 300])  # opening > closing → invalid
    buf = io.BytesIO()
    wb.save(buf)
    j = upload(client, h, "cutoffs", "cut.xlsx", buf.getvalue()).json()
    assert j["mapping"]["college"] == "College Code" and j["mapping"]["closing_rank"] == "Closing AIR"
    v = client.post(f"/api/v1/admin/imports/{j['id']}/validate", headers=h, json={}).json()
    assert v["valid_rows"] == 1 and v["invalid_rows"] == 1
    client.post(f"/api/v1/admin/imports/{j['id']}/run", headers=h, json={})
    c = db.query(Cutoff).one()
    assert c.category_code == "GEN" and c.closing_rank == 900  # 'UR' normalised to GEN
    rows = [{"year": 2023, "college": "C1", "course": "MBBS", "authority": "MCC", "quota": "AIQ", "category": "GEN", "round": "R2", "closing_rank": 1100}]
    jj = upload(client, h, "cutoffs", "cut.json", json.dumps(rows).encode()).json()
    client.post(f"/api/v1/admin/imports/{jj['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{jj['id']}/run", headers=h, json={}).json()["inserted_rows"] == 1
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.csv", "year,college,course,authority,quota,category,round,closing_rank\n2022,C1,MBBS,MCC,AIQ,GEN,R1,1200\n")
        zf.writestr("b.csv", "year,college,course,authority,quota,category,round,closing_rank\n2021,C1,MBBS,MCC,AIQ,GEN,R1,1300\n")
    jz = upload(client, h, "cutoffs", "bundle.zip", z.getvalue()).json()
    assert jz["total_rows"] == 2
    client.post(f"/api/v1/admin/imports/{jz['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{jz['id']}/run", headers=h, json={}).json()["inserted_rows"] == 2


def test_pdf_table_import(client, db):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table

    _college(db)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    doc.build([Table([["year", "college", "course", "authority", "quota", "category", "round", "closing_rank"],
                      ["2024", "C1", "MBBS", "MCC", "AIQ", "GEN", "R3", "1500"]], style=[("GRID", (0, 0), (-1, -1), 0.5, "black")])])
    h = auth(make_user(db, "data_admin"))
    j = upload(client, h, "cutoffs", "allotment.pdf", buf.getvalue()).json()
    assert j["total_rows"] == 1, j
    client.post(f"/api/v1/admin/imports/{j['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{j['id']}/run", headers=h, json={}).json()["inserted_rows"] == 1


def test_background_import_via_job(client, db):
    from app.services.jobs import drain

    _college(db)
    h = auth(make_user(db, "data_admin"))
    lines = ["year,college,course,authority,quota,category,round,closing_rank"] + [f"{2000 + i % 25},C1,MBBS,MCC,AIQ,GEN,R{1 + i // 25},{1000 + i}" for i in range(75)]
    j = upload(client, h, "cutoffs", "big.csv", "\n".join(lines).encode()).json()
    client.post(f"/api/v1/admin/imports/{j['id']}/validate", headers=h, json={})
    assert client.post(f"/api/v1/admin/imports/{j['id']}/run", headers=h, json={"background": True}).json()["status"] == "importing"
    assert drain(db) >= 1
    db.expire_all()
    assert db.get(ImportJob, j["id"]).status == "completed" and db.query(Cutoff).count() == 75


def test_unsupported_import_format(client, db):
    h = auth(make_user(db, "data_admin"))
    assert upload(client, h, "colleges", "x.xls", b"junk").json()["error"]["code"] == "import_invalid"
    assert upload(client, h, "nope", "x.csv", b"a,b").json()["error"]["code"] == "import_invalid"


def test_admin_crud_publish_workflow_history_export(client, db):
    adm = make_user(db, "data_admin")
    h = auth(adm)
    meta = client.get("/api/v1/admin/r", headers=h).json()
    assert any(r["name"] == "colleges" and r["can_publish"] for r in meta)
    assert not any(r["name"] == "plans" for r in meta)  # data admin cannot see finance
    bad = client.post("/api/v1/admin/r/colleges", headers=h, json={"name": "X", "state_code": "MH", "institution_type": "spaceship"})
    assert bad.status_code == 422 and any(d["field"] == "institution_type" for d in bad.json()["error"]["details"])
    unknown = client.post("/api/v1/admin/r/colleges", headers=h, json={"name": "X", "state_code": "MH", "institution_type": "government", "evil": 1})
    assert unknown.status_code == 422
    c = client.post("/api/v1/admin/r/colleges", headers=h, json={"name": "Omega Medical College", "state_code": "MH", "institution_type": "government",
                                                                 "publish_status": "published"}).json()
    assert c["publish_status"] == "draft" and c["slug"] == "omega-medical-college-mh"  # cannot self-publish on create
    pub = client.post(f"/api/v1/admin/r/colleges/{c['id']}/status", headers=h, json={"publish_status": "published"})
    assert pub.json()["error"]["code"] == "not_verified"
    client.post(f"/api/v1/admin/r/colleges/{c['id']}/status", headers=h, json={"verification_status": "verified"})
    assert client.post(f"/api/v1/admin/r/colleges/{c['id']}/status", headers=h, json={"publish_status": "published"}).json()["publish_status"] == "published"
    assert client.get("/api/v1/public/colleges/omega-medical-college-mh").status_code == 200
    up = client.patch(f"/api/v1/admin/r/colleges/{c['id']}", headers=h, json={"city": "Nagpur", "_version": 1}).json()
    assert up["city"] == "Nagpur" and up["version"] == 2 and up["verification_status"] == "unverified"  # edit requires re-verification
    stale = client.patch(f"/api/v1/admin/r/colleges/{c['id']}", headers=h, json={"city": "X", "_version": 1})
    assert stale.json()["error"]["code"] == "version_conflict"
    hist = client.get(f"/api/v1/admin/r/colleges/{c['id']}/history", headers=h).json()
    assert [x["action"] for x in hist][:2] == ["update", "published"] and hist[0]["diff"]["city"] == {"from": None, "to": "Nagpur"}
    page = client.get("/api/v1/admin/r/colleges", headers=h, params={"q": "omega", "filter.state_code": "MH", "page_size": 5, "sort": "-name"}).json()
    assert page["total"] == 1 and page["page_size"] == 5
    csv_ = client.get("/api/v1/admin/r/colleges/export", headers=h, params={"format": "csv"})
    assert csv_.status_code == 200 and "Omega Medical College" in csv_.text
    xl = client.get("/api/v1/admin/r/colleges/export", headers=h, params={"format": "xlsx"})
    assert load_workbook(io.BytesIO(xl.content)).active.max_row == 2
    assert client.delete(f"/api/v1/admin/r/colleges/{c['id']}", headers=h).json()["status"] == "archived"
    assert client.get("/api/v1/public/colleges/omega-medical-college-mh").status_code == 404
    assert client.post(f"/api/v1/admin/r/colleges/{c['id']}/restore", headers=h).json()["publish_status"] == "draft"
    assert db.query(RecordVersion).filter_by(entity="colleges").count() >= 5


def test_admin_bulk_actions(client, db):
    h = auth(make_user(db, "data_admin"))
    ids = [client.post("/api/v1/admin/r/colleges", headers=h, json={"name": f"Bulk {i}", "state_code": "MH", "institution_type": "private"}).json()["id"] for i in range(3)]
    r = client.post("/api/v1/admin/r/colleges/bulk", headers=h, json={"ids": ids, "action": "publish"}).json()
    assert r["done"] == 0 and len(r["failed"]) == 3  # unverified cannot be published
    client.post("/api/v1/admin/r/colleges/bulk", headers=h, json={"ids": ids, "action": "verify"})
    assert client.post("/api/v1/admin/r/colleges/bulk", headers=h, json={"ids": ids, "action": "publish"}).json()["done"] == 3
    assert client.post("/api/v1/admin/r/colleges/bulk", headers=h, json={"ids": ids, "action": "update", "values": {"city": "Thane"}}).json()["done"] == 3


def test_read_only_resources_and_hidden_fields(client, db, admin):
    h = auth(admin)
    assert client.post("/api/v1/admin/r/audit_logs", headers=h, json={"action": "x"}).status_code == 403
    users = client.get("/api/v1/admin/users", headers=h).json()["items"]
    assert users and all("password_hash" not in u and "mfa_secret_enc" not in u for u in users)


def test_data_completeness_reports_missing_not_fabricated(client, db, admin):
    _college(db)
    rep = client.get("/api/v1/admin/reports/data-completeness", headers=auth(admin)).json()
    assert len(rep["datasets"]["cutoffs"]["missing_years_last_15"]) == 16
    assert "Maharashtra" not in rep["states_without_colleges"] and "Kerala" in rep["states_without_colleges"]


def test_college_resolver_alt_names_and_suggestions(db):
    import pytest

    from app.services.importer import RefResolver

    c = _college(db, code="ALT1", name="Government Medical College Nagpur")
    c.alt_names = ["GMC Nagpur"]
    db.flush()
    r = RefResolver(db)
    assert r.resolve("college", "gmc nagpur") == c.id
    with pytest.raises(ValueError, match="did you mean: Government Medical College Nagpur"):
        r.resolve("college", "Government Medical Colege Nagpur")
