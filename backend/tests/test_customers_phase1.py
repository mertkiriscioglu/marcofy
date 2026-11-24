# Customer 360 Phase 1: registration (quick/advanced), validation, contacts, billing, drafts, list/search/export,
# profile RBAC, images (GridFS), saved views, settings, tenant isolation, hard-delete cascade, migration
import csv
import io
import re
import uuid

import pytest
import requests
from bson import ObjectId
from openpyxl import load_workbook
from pymongo import MongoClient

from conftest import API

mdb = MongoClient("mongodb://localhost:27017")["test_database"]
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
CREATED = []


def _q(name, **kw):
    return {"mode": "quick", "company": {"name": name, "industry": "Teknoloji", "lifecycle_status": "active", **kw}}


def _mk(ad, name=None, **kw):
    name = name or "TEST_Cust " + uuid.uuid4().hex[:6]
    r = ad.post("/customers", json=_q(name, **kw))
    assert r.status_code == 200, r.text
    CREATED.append((r.json()["id"], name))
    return r.json()["id"], name, r.json()["code"]


@pytest.fixture(scope="module", autouse=True)
def cleanup(C):
    yield
    for cid, name in CREATED:
        C["admin"].delete(f"/clients/{cid}", json={"confirm_name": name})


@pytest.fixture(scope="module")
def ca(users):
    return mdb.clients.find_one({"name": "TEST_Müşteri A", "deleted_at": None})


# ---------- Migration / legacy create ----------
class TestMigration:
    def test_existing_clients_have_code(self):
        missing = mdb.clients.count_documents({"code": {"$exists": False}})
        assert missing == 0
        for n in ("[DEMO] Nova Kozmetik", "[DEMO] Marmara Gıda"):
            c = mdb.clients.find_one({"name": n})
            if c:
                assert c.get("code") and c.get("lifecycle_status") and "industry" in c

    def test_legacy_post_clients_sets_code(self, C):
        name = "TEST_Legacy " + uuid.uuid4().hex[:6]
        r = C["admin"].post("/clients", json={"name": name, "sector": "Gıda"})
        assert r.status_code == 200, r.text
        cid = r.json()["id"]
        CREATED.append((cid, name))
        d = mdb.clients.find_one({"id": cid})
        assert re.fullmatch(r"[A-Z]{2,5}-\d{4,}", d["code"]) and d["lifecycle_status"] == "active" and d["industry"] == "Gıda"


# ---------- Create & validation ----------
class TestCreate:
    def test_quick_create_code_increments(self, C):
        a, _, c1 = _mk(C["admin"])
        b, _, c2 = _mk(C["admin"])
        assert c1.startswith("BLA-") and c2.startswith("BLA-")
        assert int(c2.split("-")[1]) > int(c1.split("-")[1])
        g = C["admin"].get(f"/customers/{a}").json()
        assert g["customer"]["code"] == c1 and g["customer"]["lifecycle_status"] == "active"

    @pytest.mark.parametrize("patch", [{"name": "A"}, {"industry": ""}, {"lifecycle_status": "bogus"},
                                       {"website": "ftp://x.com"}, {"website": "javascript:alert(1)"},
                                       {"established_on": "2024/01/01"}, {"acquired_on": "2024-13-40"}])
    def test_company_validation_422(self, C, patch):
        body = _q("TEST_Bad")
        body["company"].update(patch)
        assert C["admin"].post("/customers", json=body).status_code == 422

    def test_missing_industry_422(self, C):
        body = _q("TEST_Bad")
        body["company"].pop("industry")
        assert C["admin"].post("/customers", json=body).status_code == 422

    @pytest.mark.parametrize("bill", [{"company_name": "TEST_B Ltd", "tax_id": "12345"},
                                      {"company_name": "TEST_B Ltd", "tax_id": "12345abcde"},
                                      {"company_name": "TEST_B Ltd", "currency": "XYZ"}])
    def test_billing_validation_422(self, C, bill):
        body = _q("TEST_Bad")
        body["billing"] = [bill]
        assert C["admin"].post("/customers", json=body).status_code == 422

    def test_non_admin_cannot_create(self, C):
        for role in ("am", "specialist", "freelancer", "ca_admin"):
            assert C[role].post("/customers", json=_q("TEST_x Nope")).status_code == 403, role

    def test_advanced_create_primary_and_default(self, C):
        name = "TEST_Adv " + uuid.uuid4().hex[:6]
        body = {"mode": "advanced", "company": {"name": name, "industry": "Kozmetik", "lifecycle_status": "prospect",
                                                "website": "https://example.com", "city": "İzmir", "tags": ["vip", "vip", " x "]},
                "contacts": [{"first_name": "Ayşe", "last_name": "TEST", "email": "ayse.test@example.com"},
                             {"first_name": "Mehmet", "last_name": "TEST", "is_primary": True},
                             {"first_name": "Can", "last_name": "TEST", "is_primary": True}],
                "billing": [{"company_name": "TEST_Fatura 1", "tax_id": "1234567890", "is_default": True},
                            {"company_name": "TEST_Fatura 2", "tax_id": "12345678901", "currency": "EUR", "is_default": True}]}
        r = C["admin"].post("/customers", json=body)
        assert r.status_code == 200, r.text
        cid = r.json()["id"]
        CREATED.append((cid, name))
        g = C["admin"].get(f"/customers/{cid}").json()
        assert g["customer"]["tags"] == ["vip", "x"]
        prim = [c for c in g["contacts"] if c["is_primary"]]
        assert len(prim) == 1 and prim[0]["first_name"] == "Mehmet"
        assert len(g["billing"]) == 2
        defaults = [b for b in g["billing"] if b["is_default"]]
        assert len(defaults) == 1, f"expected one default billing, got {len(defaults)}"

    def test_first_contact_primary_when_none_flagged(self, C):
        name = "TEST_Prim " + uuid.uuid4().hex[:6]
        body = _q(name)
        body["contacts"] = [{"first_name": "A", "last_name": "One"}, {"first_name": "B", "last_name": "Two"}]
        r = C["admin"].post("/customers", json=body)
        CREATED.append((r.json()["id"], name))
        cs = C["admin"].get(f"/customers/{r.json()['id']}").json()["contacts"]
        assert [c["first_name"] for c in cs if c["is_primary"]] == ["A"]


# ---------- Drafts ----------
class TestDrafts:
    def test_draft_crud_and_consumed(self, C):
        ad = C["admin"]
        r = ad.post("/customer-drafts", json={"mode": "advanced", "step": 1, "data": {"company": {"name": "TEST_Draft"}}})
        assert r.status_code == 200
        did = r.json()["id"]
        assert ad.put(f"/customer-drafts/{did}", json={"mode": "advanced", "step": 2, "data": {"company": {"name": "TEST_Draft2"}}}).status_code == 200
        g = ad.get(f"/customer-drafts/{did}").json()
        assert g["step"] == 2 and g["title"] == "TEST_Draft2"
        assert any(d["id"] == did for d in ad.get("/customer-drafts").json())
        assert C["other"].get(f"/customer-drafts/{did}").status_code == 404
        for role in ("am", "specialist", "ca_admin"):
            assert C[role].get("/customer-drafts").status_code == 403, role
        name = "TEST_FromDraft " + uuid.uuid4().hex[:6]
        body = _q(name)
        body["draft_id"] = did
        cr = ad.post("/customers", json=body)
        CREATED.append((cr.json()["id"], name))
        assert ad.get(f"/customer-drafts/{did}").status_code == 404

    def test_draft_delete(self, C):
        did = C["admin"].post("/customer-drafts", json={"data": {}}).json()["id"]
        assert C["other"].delete(f"/customer-drafts/{did}").status_code == 404
        assert C["admin"].delete(f"/customer-drafts/{did}").status_code == 200
        assert C["admin"].get(f"/customer-drafts/{did}").status_code == 404


# ---------- List / search / export ----------
@pytest.fixture(scope="module")
def L(C):
    ad = C["admin"]
    tag = "tg" + uuid.uuid4().hex[:6]
    a = _mk(ad, None, lifecycle_status="prospect", city="TESTCity" + tag, tags=[tag], priority="vip")[0]
    b = _mk(ad, None, lifecycle_status="on_hold", tags=[tag], priority="low", website="https://=evil.com")[0]
    ad.post(f"/customers/{b}/contacts", json={"first_name": "Zeynep" + tag, "last_name": "TEST", "email": f"{tag}@example.com"})
    name = "=HYPERLINK(\"x\") TEST_" + tag
    r = ad.post("/customers", json=_q(name, tags=[tag]))
    CREATED.append((r.json()["id"], name))
    return {"tag": tag, "a": a, "b": b, "f": r.json()["id"]}


class TestList:
    def test_search_and_filters(self, C, L):
        ad = C["admin"]
        ids = lambda r: {i["id"] for i in r.json()["items"]}
        assert ids(ad.get("/customers", params={"tag": L["tag"]})) == {L["a"], L["b"], L["f"]}
        assert ids(ad.get("/customers", params={"q": "TESTCity" + L["tag"]})) == {L["a"]}
        assert L["b"] in ids(ad.get("/customers", params={"q": "zeynep" + L["tag"]}))
        assert L["b"] in ids(ad.get("/customers", params={"q": L["tag"] + "@example"}))
        assert ids(ad.get("/customers", params={"tag": L["tag"], "segment": "prospect"})) == {L["a"]}
        assert ids(ad.get("/customers", params={"tag": L["tag"], "segment": "inactive"})) == {L["b"]}
        assert ids(ad.get("/customers", params={"tag": L["tag"], "status": "prospect,on_hold"})) == {L["a"], L["b"]}
        assert ids(ad.get("/customers", params={"tag": L["tag"], "priority": "vip"})) == {L["a"]}
        r = ad.get("/customers", params={"tag": L["tag"], "sort": "priority", "order": "desc"}).json()
        assert r["items"][0]["id"] == L["a"]
        assert set(r["segment_counts"]) >= {"all", "active", "prospect", "inactive"}
        p = ad.get("/customers", params={"tag": L["tag"], "page_size": 2, "page": 2}).json()
        assert p["total"] == 3 and len(p["items"]) == 1
        assert "internal_notes" not in r["items"][0] and "_id" not in r["items"][0]
        q = ad.get("/customers", params={"q": ".*"}).json()
        assert q["total"] == 0 or all(".*" in str(i) for i in q["items"])

    def test_specialist_scoped(self, C, ca, L):
        r = C["specialist"].get("/customers", params={"page_size": 100})
        assert r.status_code == 200
        ids = {i["id"] for i in r.json()["items"]}
        assert L["a"] not in ids and ca["id"] in ids

    def test_export_csv_xlsx(self, C, L):
        r = C["admin"].get("/customers/export", params={"format": "csv", "tag": L["tag"], "columns": "code,name,website"})
        assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
        rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
        assert len(rows[0]) == 3 and len(rows) == 4
        assert not any(cell.startswith(("=", "+", "@")) for row in rows[1:] for cell in row)
        x = C["admin"].get("/customers/export", params={"format": "xlsx", "tag": L["tag"]})
        assert x.status_code == 200
        ws = load_workbook(io.BytesIO(x.content)).active
        vals = [c.value for row in ws.iter_rows(min_row=2) for c in row if isinstance(c.value, str)]
        assert not any(v.startswith("=") for v in vals) and ws.max_row == 4

    def test_client_side_forbidden(self, C, L):
        for role in ("ca_admin", "ca_approver", "cb_admin"):
            u = C[role]
            assert u.get("/customers").status_code == 403, role
            assert u.get(f"/customers/{L['a']}").status_code in (403, 404), role
            assert u.get("/customers/export").status_code == 403, role
            assert u.get("/customer-views").status_code == 403, role
            assert u.get("/customer-settings").status_code == 403, role

    def test_unauth_401(self):
        assert requests.get(API + "/customers", timeout=30).status_code == 401


# ---------- Profile / patch / contacts / billing ----------
class TestProfile:
    def test_billing_visibility(self, C, ca):
        g = C["specialist"].get(f"/customers/{ca['id']}")
        assert g.status_code == 200 and g.json()["billing"] is None and g.json()["billing_visible"] is False
        g2 = C["am"].get(f"/customers/{ca['id']}")
        assert g2.status_code == 200 and isinstance(g2.json()["billing"], list) and g2.json()["billing_visible"]

    def test_patch_rbac_and_audit(self, C, ca):
        cid = _mk(C["admin"])[0]
        assert C["am"].patch(f"/customers/{ca['id']}", json={"city": "X"}).status_code == 403
        assert C["specialist"].patch(f"/customers/{ca['id']}", json={"city": "X"}).status_code == 403
        r = C["admin"].patch(f"/customers/{cid}", json={"lifecycle_status": "on_hold", "priority": "high", "city": "Bursa"})
        assert r.status_code == 200
        c = C["admin"].get(f"/customers/{cid}").json()["customer"]
        assert c["lifecycle_status"] == "on_hold" and c["priority"] == "high" and c["city"] == "Bursa"
        assert mdb.audit_events.find_one({"entity_id": cid, "action": "status_changed"})
        assert C["admin"].patch(f"/customers/{cid}", json={"lifecycle_status": "nope"}).status_code == 422

    def test_contacts_crud(self, C):
        ad = C["admin"]
        cid = _mk(ad)[0]
        c1 = ad.post(f"/customers/{cid}/contacts", json={"first_name": "İlk", "last_name": "TEST", "roles": ["ceo"]}).json()
        assert c1["is_primary"] is True
        c2 = ad.post(f"/customers/{cid}/contacts", json={"first_name": "İki", "last_name": "TEST", "is_primary": True}).json()
        cs = ad.get(f"/customers/{cid}").json()["contacts"]
        assert [c["id"] for c in cs if c["is_primary"]] == [c2["id"]]
        assert ad.post(f"/customers/{cid}/contacts", json={"first_name": "x", "last_name": "y", "roles": ["king"]}).status_code == 422
        u = ad.patch(f"/customers/{cid}/contacts/{c1['id']}", json={"last_name": "Yeni", "job_title": "CMO"})
        assert u.status_code == 200 and u.json()["full_name"] == "İlk Yeni"
        prof = ad.get(f"/customers/{cid}/contacts/{c1['id']}")
        assert prof.status_code == 200 and prof.json()["contact"]["job_title"] == "CMO" and prof.json()["customer"]["id"] == cid
        assert ad.delete(f"/customers/{cid}/contacts/{c2['id']}").status_code == 200
        cs = ad.get(f"/customers/{cid}").json()["contacts"]
        assert [c["id"] for c in cs] == [c1["id"]] and cs[0]["is_primary"]
        assert mdb.customer_contacts.find_one({"id": c2["id"]})["deleted_at"]
        assert C["am"].post(f"/customers/{cid}/contacts", json={"first_name": "a", "last_name": "b"}).status_code in (403, 404)
        assert C["other"].get(f"/customers/{cid}/contacts/{c1['id']}").status_code == 404

    def test_billing_crud(self, C):
        ad = C["admin"]
        cid = _mk(ad)[0]
        b1 = ad.post(f"/customers/{cid}/billing", json={"company_name": "TEST_F1", "tax_id": "1234567890"}).json()
        assert b1["is_default"]
        b2 = ad.post(f"/customers/{cid}/billing", json={"company_name": "TEST_F2", "is_default": True}).json()
        bl = ad.get(f"/customers/{cid}").json()["billing"]
        assert [b["id"] for b in bl if b["is_default"]] == [b2["id"]]
        assert ad.patch(f"/customers/{cid}/billing/{b1['id']}", json={"tax_id": "12"}).status_code == 422
        assert ad.patch(f"/customers/{cid}/billing/{b1['id']}", json={"currency": "ZZZ"}).status_code == 422
        u = ad.patch(f"/customers/{cid}/billing/{b1['id']}", json={"tax_office": "Kadıköy"})
        assert u.status_code == 200 and u.json()["tax_office"] == "Kadıköy"
        assert ad.delete(f"/customers/{cid}/billing/{b1['id']}").status_code == 200
        assert ad.delete(f"/customers/{cid}/billing/{b1['id']}").status_code == 404
        assert len(ad.get(f"/customers/{cid}").json()["billing"]) == 1
        assert C["other"].patch(f"/customers/{cid}/billing/{b2['id']}", json={"tax_office": "x"}).status_code == 404


# ---------- Images ----------
class TestImages:
    def test_logo_and_photo(self, C):
        ad = C["admin"]
        cid = _mk(ad)[0]
        assert ad.get(f"/customers/{cid}/logo").status_code == 404
        assert ad.post(f"/customers/{cid}/logo", files={"file": ("fake.png", b"hello text", "image/png")}).status_code == 415
        big = b"\x89PNG" + b"\x00" * (2 * 1024 * 1024 + 10)
        assert ad.post(f"/customers/{cid}/logo", files={"file": ("big.png", big, "image/png")}).status_code == 413
        assert ad.post(f"/customers/{cid}/logo", files={"file": ("l.png", PNG, "image/png")}).status_code == 200
        g = ad.get(f"/customers/{cid}/logo")
        assert g.status_code == 200 and g.content == PNG and g.headers["content-type"] == "image/png"
        bid = mdb.clients.find_one({"id": cid})["logo_blob_id"]
        assert mdb["blobs.files"].find_one({"_id": ObjectId(bid)})
        assert requests.get(f"{API}/customers/{cid}/logo", timeout=30).status_code == 401
        assert C["other"].get(f"/customers/{cid}/logo").status_code == 404
        assert C["other"].post(f"/customers/{cid}/logo", files={"file": ("l.png", PNG, "image/png")}).status_code == 404
        # replace deletes old blob
        assert ad.post(f"/customers/{cid}/logo", files={"file": ("l2.png", PNG + b"1", "image/png")}).status_code == 200
        assert not mdb["blobs.files"].find_one({"_id": ObjectId(bid)})
        ct = ad.post(f"/customers/{cid}/contacts", json={"first_name": "Foto", "last_name": "TEST"}).json()
        jpg = b"\xff\xd8\xff\xe0" + b"\x00" * 40
        assert ad.post(f"/customers/{cid}/contacts/{ct['id']}/photo", files={"file": ("p.jpg", jpg, "image/jpeg")}).status_code == 200
        assert ad.get(f"/customers/{cid}/contacts/{ct['id']}/photo").content == jpg
        CREATED_BLOBS.append((cid, ct["id"]))


CREATED_BLOBS = []


# ---------- Saved views ----------
class TestViews:
    def test_views_per_user(self, C):
        v = C["admin"].post("/customer-views", json={"name": "TEST_view", "filters": {"segment": "active", "evil": "x"}, "columns": ["code"]})
        assert v.status_code == 200 and "evil" not in v.json()["filters"]
        vid = v.json()["id"]
        assert vid in [x["id"] for x in C["admin"].get("/customer-views").json()]
        assert vid not in [x["id"] for x in C["am"].get("/customer-views").json()]
        assert C["am"].delete(f"/customer-views/{vid}").status_code == 404
        assert C["other"].delete(f"/customer-views/{vid}").status_code == 404
        assert C["admin"].delete(f"/customer-views/{vid}").status_code == 200


# ---------- Settings ----------
class TestSettings:
    def test_settings(self, C):
        g = C["admin"].get("/customer-settings").json()
        assert g["code_prefix"] and "statuses" in g
        orig_cs = g["custom_statuses"]
        assert C["am"].put("/customer-settings", json={"tags": ["x"]}).status_code == 403
        assert C["admin"].put("/customer-settings", json={"code_prefix": "bl"}).status_code == 422
        assert C["admin"].put("/customer-settings", json={"code_prefix": "ABCDEF"}).status_code == 422
        try:
            r = C["admin"].put("/customer-settings", json={"custom_statuses": orig_cs + [{"key": "test_pilot", "label": "TEST Pilot"}]})
            assert r.status_code == 200
            cid = _mk(C["admin"], None, lifecycle_status="test_pilot")[0]
            assert C["admin"].get(f"/customers/{cid}").json()["customer"]["lifecycle_status"] == "test_pilot"
        finally:
            C["admin"].put("/customer-settings", json={"custom_statuses": orig_cs})
        assert C["admin"].get("/customer-settings").json()["code_prefix"] == g["code_prefix"]


# ---------- Tenant isolation ----------
class TestTenant:
    def test_other_agency_404(self, C):
        ad = C["admin"]
        cid = _mk(ad)[0]
        ct = ad.post(f"/customers/{cid}/contacts", json={"first_name": "T", "last_name": "TEST"}).json()
        o = C["other"]
        assert o.get(f"/customers/{cid}").status_code == 404
        assert o.patch(f"/customers/{cid}", json={"city": "x"}).status_code == 404
        assert o.post(f"/customers/{cid}/contacts", json={"first_name": "a", "last_name": "b"}).status_code == 404
        assert o.delete(f"/customers/{cid}/contacts/{ct['id']}").status_code == 404
        assert o.post(f"/customers/{cid}/billing", json={"company_name": "TEST_x"}).status_code == 404
        assert cid not in [i["id"] for i in o.get("/customers", params={"page_size": 100}).json()["items"]]


# ---------- Hard delete cascade + export sheets ----------
class TestCascade:
    def test_hard_delete_removes_contacts_billing_blobs(self, C):
        ad = C["admin"]
        name = "TEST_Cascade " + uuid.uuid4().hex[:6]
        body = _q(name)
        body["contacts"] = [{"first_name": "C", "last_name": "TEST"}]
        body["billing"] = [{"company_name": "TEST_CB"}]
        cid = ad.post("/customers", json=body).json()["id"]
        ad.post(f"/customers/{cid}/logo", files={"file": ("l.png", PNG, "image/png")})
        ex = ad.get(f"/clients/{cid}/export", timeout=120)
        assert ex.status_code == 200
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(ex.content))
        names = load_workbook(io.BytesIO(z.read("veriler.xlsx"))).sheetnames
        assert "Yetkili kişiler" in names and "Fatura bilgileri" in names
        assert mdb["blobs.files"].count_documents({"metadata.client_id": cid}) == 1
        r = ad.delete(f"/clients/{cid}", json={"confirm_name": name})
        assert r.status_code == 200
        assert mdb.customer_contacts.count_documents({"client_id": cid}) == 0
        assert mdb.customer_billing_entities.count_documents({"client_id": cid}) == 0
        assert mdb["blobs.files"].count_documents({"metadata.client_id": cid}) == 0
