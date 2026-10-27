import io
import csv
import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, StreamDone

from core import db, now_iso, new_id, nf, can, forbidden, require, get_scoped, audit, logger
from routes_requests import REQ_TYPES
from routes_content import CHANNELS

router = APIRouter(prefix="/api/ai")
MODEL = ("anthropic", "claude-sonnet-5-5")
DAILY_LIMIT = 40
CONTENT_TYPES = ["post", "story", "reel", "carousel", "video", "banner"]


async def _quota(p):
    key = f"ai:{p['user_id']}:{datetime.now(timezone.utc).date().isoformat()}"
    doc = await db.counters.find_one_and_update({"agency_id": p["agency_id"], "kind": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    if doc["seq"] > DAILY_LIMIT:
        raise HTTPException(status_code=429, detail="Günlük AI kullanım sınırına ulaşıldı")


async def llm_json(system: str, prompt: str) -> dict:
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=new_id(), system_message=system).with_model(*MODEL)
    text = ""
    try:
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            if isinstance(ev, TextDelta):
                text += ev.content
            elif isinstance(ev, StreamDone):
                break
    except Exception as e:
        logger.error(f"LLM error: {e}")
        raise HTTPException(status_code=502, detail="AI servisi şu an yanıt vermiyor, lütfen tekrar deneyin")
    try:
        return json.loads(text[text.index("{"): text.rindex("}") + 1])
    except ValueError:
        raise HTTPException(status_code=502, detail="AI yanıtı işlenemedi, lütfen tekrar deneyin")


# ---------- Brief helper ----------
class BriefIn(BaseModel):
    title: Optional[str] = ""
    type: Optional[str] = ""
    channels: List[str] = []
    format: Optional[str] = ""
    purpose: Optional[str] = ""
    audience: Optional[str] = ""
    brand_materials: Optional[str] = ""
    delivery_expectation: Optional[str] = ""
    urgency: Optional[str] = "normal"
    impact: Optional[str] = ""
    client_id: Optional[str] = None


BRIEF_FIELDS = ["title", "format", "purpose", "audience", "brand_materials", "delivery_expectation", "impact"]


@router.post("/brief-assist")
async def brief_assist(body: BriefIn, p: dict = Depends(require("request:create"))):
    cid = p["client_id"] if p["side"] == "client" else body.client_id
    client = await get_scoped(p, "clients", cid) if cid else {}
    await _quota(p)
    system = ("Sen bir pazarlama ajansında kıdemli bir brif editörüsün. Türkçe yaz. Müşterinin yarım brifini tamamlamak için "
              "kısa, somut öneriler üret. Uydurma rakam, marka iddiası veya tarih ekleme; bilinmeyen bilgiyi soru olarak sor. "
              "Yalnızca geçerli JSON döndür.")
    prompt = (f"Müşteri: {client.get('name', '-')} (sektör: {client.get('sector', '-')})\n"
              f"Mevcut brif: {json.dumps(body.model_dump(exclude={'client_id'}), ensure_ascii=False)}\n"
              f"İş türleri: {sorted(REQ_TYPES)}; kanallar: {CHANNELS}\n"
              'Şu JSON şemasıyla yanıt ver: {"suggestions": {"title": str, "format": str, "purpose": str, "audience": str, '
              '"brand_materials": str, "delivery_expectation": str, "impact": str}, "suggested_channels": [str], '
              '"questions": [str], "quality_note": str}. Dolu alanları iyileştir, boş alanlar için öneri ver; '
              "impact yalnızca aciliyet 'urgent' ise doldur, değilse boş bırak. questions en fazla 4 madde.")
    data = await llm_json(system, prompt)
    sugg = {k: str(v)[:1500] for k, v in (data.get("suggestions") or {}).items() if k in BRIEF_FIELDS and v}
    chans = [c for c in data.get("suggested_channels") or [] if c in CHANNELS]
    await db.ai_runs.insert_one({"id": new_id(), "agency_id": p["agency_id"], "user_id": p["user_id"], "kind": "brief_assist", "created_at": now_iso()})
    return {"suggestions": sugg, "suggested_channels": chans, "questions": [str(q)[:300] for q in (data.get("questions") or [])][:4],
            "quality_note": str(data.get("quality_note") or "")[:500]}


# ---------- Plan spreadsheet import ----------
def _rows(filename: str, data: bytes) -> list[list[str]]:
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "csv":
        text = data.decode("utf-8-sig", errors="replace")
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
        return [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
    if ext == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets[:3]:
            for row in ws.iter_rows(values_only=True):
                cells = ["" if c is None else (c.isoformat() if hasattr(c, "isoformat") else str(c)) for c in row]
                if any(x.strip() for x in cells):
                    out.append(cells)
        return out
    raise HTTPException(status_code=422, detail="Yalnızca .xlsx veya .csv dosyaları desteklenir")


@router.post("/plan-import")
async def plan_import(file: UploadFile = File(...), client_id: str = Form(...), campaign_id: Optional[str] = Form(None),
                      p: dict = Depends(require("content:manage"))):
    if not can(p, "ai:use"):
        raise forbidden()
    client = await get_scoped(p, "clients", client_id)
    camp = None
    if campaign_id:
        camp = await get_scoped(p, "campaigns", campaign_id)
        if camp["client_id"] != client_id:
            raise HTTPException(status_code=422, detail="Kampanya bu müşteriye ait değil")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Dosya 5 MB sınırını aşıyor")
    try:
        rows = _rows(file.filename or "", data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="Dosya okunamadı")
    if len(rows) < 2:
        raise HTTPException(status_code=422, detail="Dosyada içe aktarılacak satır bulunamadı")
    rows = rows[:201]
    await _quota(p)
    table = "\n".join(" | ".join(c.strip()[:200] for c in r[:15]) for r in rows)
    system = ("Sen bir sosyal medya planlama uzmanısın. Bir pazarlama planı tablosunu içerik kartlarına dönüştürürsün. "
              "Tablodaki bilgilere sadık kal, bilgi uydurma. Yalnızca geçerli JSON döndür.")
    prompt = (f"Bugün: {datetime.now(timezone.utc).date().isoformat()}. Müşteri: {client['name']}."
              f"{' Kampanya dönemi: ' + camp['period_start'] + ' – ' + camp['period_end'] if camp else ''}\n"
              f"Tablo (ilk satır başlık olabilir):\n{table}\n\n"
              f'Şema: {{"cards": [{{"title": str, "channel": one of {CHANNELS}, "content_type": one of {CONTENT_TYPES}, '
              '"publish_at": "YYYY-MM-DD" veya "YYYY-MM-DDTHH:MM" veya null, "caption": str, "notes": str}], "warnings": [str]}. '
              "Her içerik/yayın satırı bir kart olsun (en fazla 100). Tarih belirsizse null ver ve warnings'e yaz. "
              "warnings maddelerini Türkçe yaz ve alan adları yerine Türkçe etiketler kullan (başlık, platform, format, yayın tarihi, metin).")
    data = await llm_json(system, prompt)
    tz = ZoneInfo((client.get("sla") or {}).get("timezone") or "Europe/Istanbul")
    cards = []
    for c in (data.get("cards") or [])[:100]:
        title = str(c.get("title") or "").strip()[:200]
        if not title:
            continue
        pub = c.get("publish_at")
        try:
            if pub:
                d = datetime.fromisoformat(str(pub))
                if len(str(pub)) <= 10:
                    d = d.replace(hour=10)
                pub = (d if d.tzinfo else d.replace(tzinfo=tz)).astimezone(timezone.utc).isoformat()
            else:
                pub = None
        except ValueError:
            pub = None
        cards.append({"key": new_id(), "title": title, "channel": c.get("channel") if c.get("channel") in CHANNELS else "instagram",
                      "content_type": c.get("content_type") if c.get("content_type") in CONTENT_TYPES else "post",
                      "publish_at": pub, "caption": str(c.get("caption") or "")[:2000], "notes": str(c.get("notes") or "")[:500]})
    doc = {"id": new_id(), "agency_id": p["agency_id"], "client_id": client_id, "campaign_id": campaign_id, "filename": file.filename,
           "row_count": len(rows), "status": "draft", "cards": cards, "warnings": [str(w)[:300] for w in (data.get("warnings") or [])][:10],
           "created_by": p["user_id"], "created_at": now_iso()}
    await db.plan_imports.insert_one(dict(doc))
    await audit(p, "plan_import", doc["id"], "parsed", None, {"cards": len(cards), "filename": file.filename})
    return doc


async def _get_import(p, iid):
    doc = await db.plan_imports.find_one({"agency_id": p["agency_id"], "id": iid}, {"_id": 0})
    if not doc:
        raise nf()
    await get_scoped(p, "clients", doc["client_id"])
    return doc


@router.get("/plan-imports/{iid}")
async def get_import(iid: str, p: dict = Depends(require("content:manage"))):
    return await _get_import(p, iid)


class CardIn(BaseModel):
    title: str
    channel: str
    content_type: str = "post"
    publish_at: Optional[str] = None
    caption: Optional[str] = ""


class ConfirmIn(BaseModel):
    cards: List[CardIn]


@router.post("/plan-imports/{iid}/confirm")
async def confirm_import(iid: str, body: ConfirmIn, p: dict = Depends(require("content:manage"))):
    doc = await _get_import(p, iid)
    if doc["status"] != "draft":
        raise HTTPException(status_code=409, detail="Bu içe aktarma zaten onaylandı")
    if not body.cards:
        raise HTTPException(status_code=422, detail="En az bir kart seçin")
    res = await db.plan_imports.update_one({"id": iid, "agency_id": p["agency_id"], "status": "draft"}, {"$set": {"status": "confirming"}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="Bu içe aktarma zaten onaylandı")
    ids = []
    for c in body.cards[:100]:
        item = {"id": new_id(), "agency_id": p["agency_id"], "client_id": doc["client_id"], "campaign_id": doc.get("campaign_id"),
                "project_id": None, "title": c.title.strip()[:200], "channel": c.channel if c.channel in CHANNELS else "instagram",
                "content_type": c.content_type if c.content_type in CONTENT_TYPES else "post", "publish_at": c.publish_at,
                "caption": (c.caption or "")[:2000], "visibility": "internal", "internal_notes": f"AI plan içe aktarma: {doc['filename']}",
                "status": "draft", "latest_version": 0, "source_import_id": iid, "created_by": p["user_id"],
                "created_at": now_iso(), "updated_at": now_iso()}
        await db.content_items.insert_one(dict(item))
        ids.append(item["id"])
    await db.plan_imports.update_one({"id": iid}, {"$set": {"status": "confirmed", "confirmed_at": now_iso(), "content_item_ids": ids}})
    await audit(p, "plan_import", iid, "confirmed", None, {"created": len(ids)})
    return {"created": len(ids), "content_item_ids": ids}
