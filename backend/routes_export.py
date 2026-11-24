import asyncio
import json
import logging
import re
import tempfile
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font

from core import db, require, audit, get_object, now
from routes_org import _client_admin_scope

router = APIRouter(prefix="/api")
log = logging.getLogger("blacklion")

SHEETS = [("Müşteri", "clients"), ("Projeler", "projects"), ("Görevler", "tasks"), ("Yorumlar", "comments"),
          ("Kampanyalar", "campaigns"), ("Plan versiyonları", "plan_versions"), ("Plan içe aktarmaları", "plan_imports"),
          ("İçerikler", "content_items"), ("İçerik versiyonları", "artifact_versions"), ("Onay talepleri", "approval_cycles"),
          ("Onay kararları", "approval_decisions"), ("Acil talepler", "requests"), ("Dosyalar", "files"),
          ("Müşteri kullanıcıları", "memberships"), ("Yetkili kişiler", "customer_contacts"), ("Fatura bilgileri", "customer_billing_entities")]
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _cell(v):
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False, default=str)
    if isinstance(v, str):
        return _ILLEGAL.sub("", v)[:32000]
    return v


def _sheet(wb, title, rows):
    ws = wb.create_sheet(title)
    cols = list(dict.fromkeys(k for r in rows for k in r)) or ["kayıt yok"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([_cell(r.get(k)) for k in cols])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, str) and c.data_type == "f":
                c.data_type = "s"
    ws.freeze_panes = "A2"


async def _collect(aid, cid):
    q = {"agency_id": aid, "client_id": cid}
    data = {}
    for _, coll in SHEETS:
        if coll == "clients":
            data[coll] = await db.clients.find({"agency_id": aid, "id": cid}, {"_id": 0}).to_list(1)
        elif coll == "approval_decisions":
            cyc = [c["id"] for c in data["approval_cycles"]]
            data[coll] = await db.approval_decisions.find({"agency_id": aid, "approval_cycle_id": {"$in": cyc}}, {"_id": 0}).to_list(100000)
        elif coll == "memberships":
            data[coll] = await db.memberships.find({**q, "side": "client"}, {"_id": 0}).to_list(10000)
        else:
            data[coll] = await db[coll].find(q, {"_id": 0}).to_list(100000)
    return data


def _safe(name):
    return re.sub(r"[^\w.\- ]", "_", name).strip()[:80] or "dosya"


def _build_zip(data):
    files = data["files"]
    tmp = tempfile.SpooledTemporaryFile(max_size=50 * 1024 * 1024)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            path = f.pop("storage_path", None)
            arc = f"dosyalar/{f.get('entity_type', 'diger')}/{f['id'][:8]}_{_safe(f.get('filename', ''))}"
            try:
                content, _ = get_object(path)
                z.writestr(arc, content)
                f["zip_yolu"] = arc
            except Exception as e:
                log.warning(f"export file fetch failed {f['id']}: {e}")
                f["zip_yolu"] = "İNDİRİLEMEDİ"
        wb = Workbook()
        wb.remove(wb.active)
        for title, coll in SHEETS:
            _sheet(wb, title, data[coll])
        with z.open("veriler.xlsx", "w") as fh:
            wb.save(fh)
    tmp.seek(0)
    return tmp


@router.get("/clients/{cid}/export")
async def export_client(cid: str, p: dict = Depends(require("client:manage"))):
    c = await _client_admin_scope(cid, p)
    data = await _collect(p["agency_id"], cid)
    tmp = await asyncio.to_thread(_build_zip, data)
    await audit(p, "client", cid, "exported", None, {"name": c["name"], "files": len(data["files"])})
    fname = f"{_safe(c['name'])}_{now().strftime('%Y-%m-%d')}.zip"

    def stream():
        try:
            while chunk := tmp.read(1024 * 1024):
                yield chunk
        finally:
            tmp.close()
    return StreamingResponse(stream(), media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename=\"{fname.encode('ascii', 'ignore').decode() or 'export.zip'}\"; filename*=UTF-8''{quote(fname)}",
                                      "Cache-Control": "private, no-store"})
