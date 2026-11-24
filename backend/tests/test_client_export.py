# Client data export (agency_admin only): ZIP with veriler.xlsx (one sheet per data type) + uploaded files, RBAC, tenant isolation, audit
import io
import re
import uuid
import zipfile
from datetime import datetime, timezone
from urllib.parse import unquote

import pytest
from openpyxl import load_workbook
from pymongo import MongoClient

mdb = MongoClient("mongodb://localhost:27017")["test_database"]
SHEETS = ["Müşteri", "Projeler", "Görevler", "Yorumlar", "Kampanyalar", "Plan versiyonları", "Plan içe aktarmaları",
          "İçerikler", "İçerik versiyonları", "Onay talepleri", "Onay kararları", "Acil talepler", "Dosyalar",
          "Müşteri kullanıcıları", "Yetkili kişiler", "Fatura bilgileri"]
SHEET_COLL = dict(zip(SHEETS, ["clients", "projects", "tasks", "comments", "campaigns", "plan_versions", "plan_imports",
                               "content_items", "artifact_versions", "approval_cycles", "approval_decisions", "requests",
                               "files", "memberships", "customer_contacts", "customer_billing_entities"]))
TASK_BYTES = b"TEST export bytes \x00\x01\x02 " + uuid.uuid4().bytes
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + uuid.uuid4().bytes * 4


def _unzip(r):
    return zipfile.ZipFile(io.BytesIO(r.content))


def _sheets(z):
    wb = load_workbook(io.BytesIO(z.read("veriler.xlsx")))
    out = {}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        out[ws.title] = {"header": list(rows[0]) if rows else [], "rows": rows[1:]}
    return wb.sheetnames, out


@pytest.fixture(scope="module")
def X(C, users):
    ad = C["admin"]
    name = "TEST_Export Ğüş " + uuid.uuid4().hex[:6]
    cid = ad.post("/clients", json={"name": name, "sector": "Test"}).json()["id"]
    p = ad.post("/projects", json={"client_id": cid, "name": "TEST_Exp proj"}).json()
    t = ad.post("/tasks", json={"project_id": p["id"], "title": "TEST_Exp task", "visibility": "client"}).json()
    ad.post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_exp comment", "visibility": "client"})
    f = ad.post("/files", files={"file": ("TEST_exp file.txt", TASK_BYTES, "text/plain")},
                data={"entity_type": "task", "entity_id": t["id"], "visibility": "client"}).json()
    ad.post("/campaigns", json={"client_id": cid, "name": "TEST_Exp camp", "period_start": "2026-01-01", "period_end": "2026-01-31"})
    ci = ad.post("/content", json={"client_id": cid, "title": "TEST_Exp content"}).json()
    ad.post(f"/content/{ci['id']}/versions", files={"file": ("TEST_v1.png", PNG_BYTES, "image/png")})
    ad.post(f"/content/{ci['id']}/internal-review")
    ad.post(f"/content/{ci['id']}/internal-decision", json={"decision": "approved"})
    cy = ad.post(f"/content/{ci['id']}/request-approval", json={"message": "TEST"}).json()
    rq = ad.post("/requests", json={"client_id": cid, "title": "TEST_Exp req", "type": "social_post", "channels": ["instagram"],
                                    "format": "1080x1080", "purpose": "TEST purpose", "audience": "TEST audience", "urgency": "urgent",
                                    "impact": "TEST impact", "submit": True, "requested_due_at": "2027-01-01T10:00:00+00:00"}).json()
    empty_name = "TEST_Export Empty " + uuid.uuid4().hex[:6]
    eid = ad.post("/clients", json={"name": empty_name}).json()["id"]
    yield {"cid": cid, "name": name, "fid": f["id"], "eid": eid, "empty_name": empty_name, "cy": cy.get("id"), "rq": rq.get("id")}
    for c, n in ((cid, name), (eid, empty_name)):
        if mdb.clients.find_one({"id": c}):
            ad.delete(f"/clients/{c}", json={"confirm_name": n})


@pytest.fixture(scope="module")
def R(C, X):
    r = C["admin"].get(f"/clients/{X['cid']}/export", timeout=120)
    assert r.status_code == 200, r.text[:300]
    return r


class TestExportZip:
    def test_headers(self, R, X):
        assert R.headers["content-type"].startswith("application/zip")
        cd = R.headers["content-disposition"]
        m = re.search(r"filename\*=UTF-8''([^;]+)", cd)
        assert m, cd
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        assert unquote(m.group(1)) == f"{X['name']}_{today}.zip", cd

    def test_sheets_and_counts(self, R, X):
        z = _unzip(R)
        names, sh = _sheets(z)
        assert names == SHEETS, names
        aid = mdb.clients.find_one({"id": X["cid"]})["agency_id"]
        cyc = [c["id"] for c in mdb.approval_cycles.find({"client_id": X["cid"]})]
        for title, coll in SHEET_COLL.items():
            if coll == "clients":
                exp = 1
            elif coll == "approval_decisions":
                exp = mdb.approval_decisions.count_documents({"agency_id": aid, "approval_cycle_id": {"$in": cyc}})
            elif coll == "memberships":
                exp = mdb.memberships.count_documents({"agency_id": aid, "client_id": X["cid"], "side": "client"})
            else:
                exp = mdb[coll].count_documents({"agency_id": aid, "client_id": X["cid"]})
            assert len(sh[title]["rows"]) == exp, (title, len(sh[title]["rows"]), exp)
        for t in ("Projeler", "Görevler", "Yorumlar", "Kampanyalar", "İçerikler", "İçerik versiyonları", "Onay talepleri",
                  "Acil talepler", "Plan versiyonları"):
            assert len(sh[t]["rows"]) >= 1, t
        assert len(sh["Dosyalar"]["rows"]) >= 2

    def test_no_storage_path_and_zip_yolu(self, R):
        _, sh = _sheets(_unzip(R))
        for t, s in sh.items():
            assert "storage_path" not in s["header"], t
        assert "zip_yolu" in sh["Dosyalar"]["header"]

    def test_file_bytes(self, R, X):
        z = _unzip(R)
        _, sh = _sheets(z)
        hdr = sh["Dosyalar"]["header"]
        paths = [r[hdr.index("zip_yolu")] for r in sh["Dosyalar"]["rows"]]
        assert "İNDİRİLEMEDİ" not in paths, paths
        names = z.namelist()
        for pth in paths:
            assert pth in names and pth.startswith("dosyalar/"), (pth, names)
        task_arc = f"dosyalar/task/{X['fid'][:8]}_TEST_exp file.txt"
        assert task_arc in names, names
        assert z.read(task_arc) == TASK_BYTES
        pngs = [n for n in names if n.endswith("TEST_v1.png")]
        assert pngs and z.read(pngs[0]) == PNG_BYTES, names

    def test_audit_event(self, R, X):
        ev = mdb.audit_events.find_one({"entity_id": X["cid"], "action": "exported"})
        assert ev and ev["new"]["name"] == X["name"] and ev["new"]["files"] >= 2, ev


class TestExportGuards:
    @pytest.mark.parametrize("role", ["am", "specialist", "freelancer", "ca_admin", "ca_approver", "cb_admin"])
    def test_non_admin_forbidden(self, C, X, role):
        assert C[role].get(f"/clients/{X['cid']}/export").status_code == 403

    def test_other_agency_404(self, C, X):
        assert C["other"].get(f"/clients/{X['cid']}/export").status_code == 404

    def test_unknown_404(self, C):
        assert C["admin"].get(f"/clients/{uuid.uuid4()}/export").status_code == 404

    def test_no_token_401(self, C, X):
        import requests
        from conftest import API
        assert requests.get(f"{API}/clients/{X['cid']}/export", timeout=30).status_code == 401


class TestExportEmptyAndDelete:
    def test_empty_client(self, C, X):
        r = C["admin"].get(f"/clients/{X['eid']}/export")
        assert r.status_code == 200, r.text[:300]
        z = _unzip(r)
        assert [n for n in z.namelist() if n.startswith("dosyalar/")] == []
        names, sh = _sheets(z)
        assert names == SHEETS
        assert len(sh["Müşteri"]["rows"]) == 1
        for t in SHEETS[1:]:
            assert sh[t]["header"] == ["kayıt yok"] and sh[t]["rows"] == [], t

    def test_delete_still_works_after_export(self, C, X):
        r = C["admin"].delete(f"/clients/{X['cid']}", json={"confirm_name": X["name"]})
        assert r.status_code == 200 and r.json()["ok"] is True, r.text
        assert mdb.clients.count_documents({"id": X["cid"]}) == 0
        assert C["admin"].get(f"/clients/{X['cid']}/export").status_code == 404
