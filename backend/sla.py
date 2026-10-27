from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEFAULT_SLA = {
    "enabled": True,
    "timezone": "Europe/Istanbul",
    "work_start": 9,
    "work_end": 18,
    "work_days": [0, 1, 2, 3, 4],
    "holidays": [],
    "policies": {
        "P1": {"response_minutes": 30, "resolution_minutes": 240},
        "P2": {"response_minutes": 60, "resolution_minutes": 960},
        "P3": {"response_minutes": 240, "resolution_minutes": 2700},
        "P4": {"response_minutes": 480, "resolution_minutes": 5400},
    },
}

PAUSE_REASONS = {"awaiting_client_info": "Müşteriden bilgi bekleniyor",
                 "awaiting_client_assets": "Müşteriden materyal bekleniyor",
                 "client_requested_hold": "Müşteri beklemeye aldı"}


def merge_sla(sla):
    out = {**DEFAULT_SLA, **(sla or {})}
    out["policies"] = {**DEFAULT_SLA["policies"], **((sla or {}).get("policies") or {})}
    return out


def _workday(d, cal):
    return d.weekday() in cal["work_days"] and d.date().isoformat() not in cal.get("holidays", [])


def _next_day_start(t, cal):
    n = (t + timedelta(days=1)).replace(hour=cal["work_start"], minute=0, second=0, microsecond=0)
    return n


def add_business_minutes(start, minutes, cal):
    tz = ZoneInfo(cal["timezone"])
    t = start.astimezone(tz)
    remaining = timedelta(minutes=minutes)
    for _ in range(800):
        if not _workday(t, cal):
            t = _next_day_start(t, cal)
            continue
        ds = t.replace(hour=cal["work_start"], minute=0, second=0, microsecond=0)
        de = t.replace(hour=cal["work_end"], minute=0, second=0, microsecond=0)
        if t < ds:
            t = ds
        if t >= de:
            t = _next_day_start(t, cal)
            continue
        avail = de - t
        if remaining <= avail:
            return (t + remaining).astimezone(timezone.utc)
        remaining -= avail
        t = _next_day_start(t, cal)
    return t.astimezone(timezone.utc)


def business_minutes_between(a, b, cal):
    if b <= a:
        return 0
    tz = ZoneInfo(cal["timezone"])
    t, end, total = a.astimezone(tz), b.astimezone(tz), timedelta()
    for _ in range(800):
        if t >= end:
            break
        if not _workday(t, cal):
            t = _next_day_start(t, cal)
            continue
        ds = t.replace(hour=cal["work_start"], minute=0, second=0, microsecond=0)
        de = t.replace(hour=cal["work_end"], minute=0, second=0, microsecond=0)
        if t < ds:
            t = ds
        if t >= de:
            t = _next_day_start(t, cal)
            continue
        seg_end = min(de, end)
        if seg_end > t:
            total += seg_end - t
        t = _next_day_start(t, cal)
    return int(total.total_seconds() // 60)


def _p(v):
    if not v:
        return None
    d = datetime.fromisoformat(v)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _clock(started, due, done_at, paused_at, now):
    if not due:
        return None
    due_d, start_d = _p(due), _p(started)
    if done_at:
        return {"due_at": due, "state": "met" if _p(done_at) <= due_d else "missed", "remaining_seconds": None}
    if paused_at:
        return {"due_at": due, "state": "paused", "remaining_seconds": int((due_d - _p(paused_at)).total_seconds())}
    rem = int((due_d - now).total_seconds())
    span = max((due_d - start_d).total_seconds(), 1) if start_d else 1
    state = "breached" if rem < 0 else ("at_risk" if rem < span * 0.25 else "running")
    return {"due_at": due, "state": state, "remaining_seconds": rem}


def sla_view(req, now=None):
    s = req.get("sla")
    if not s:
        return None
    now = now or datetime.now(timezone.utc)
    return {
        "response": _clock(s.get("started_at"), s.get("response_due_at"), s.get("first_response_at"), s.get("paused_at"), now),
        "resolution": _clock(s.get("started_at"), s.get("resolution_due_at"), s.get("resolved_at"), s.get("paused_at"), now),
        "paused": bool(s.get("paused_at")), "pause_reason": s.get("pause_reason"),
        "paused_minutes": s.get("paused_minutes", 0), "priority": s.get("priority"),
    }
