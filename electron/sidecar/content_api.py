"""المحتوى والتقارير: مكتبة المحتوى المحفوظ + أرقام المنصات.

الأرقام بتتقرأ من نفس محرّك التطبيق القديم (providers/stats.py) وتتخزن في
data.json تحت مفتاح stats، فالشاشة بتفتح على آخر أرقام معروفة وتحدّثها بطلب.
"""
import os
import time as _time

import app_log
import secure
from providers import stats as stats_engine, store

METRICS = [
    ("followers", "المتابعين"),
    ("posts", "المنشورات"),
    ("views", "المشاهدات"),
    ("likes", "الإعجابات"),
    ("comments", "التعليقات"),
    ("income", "الدخل"),
]


def _base(key):
    return (key or "").split("#")[0].strip().lower()


STALE_HOURS = 24  # بعد كده بنقول للمستخدم إن الأرقام قديمة


def _age_hours(stamp):
    """عمر آخر قراءة بالساعات من نص «YYYY-MM-DD HH:MM»، أو None لو مش معروف."""
    try:
        return round((_time.time() - _time.mktime(_time.strptime(stamp, "%Y-%m-%d %H:%M"))) / 3600, 1)
    except (TypeError, ValueError):
        return None


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _rows():
    snapshot = _snapshot()
    accounts = secure.open_all(snapshot.get("accounts") or {})
    saved = snapshot.get("stats") or {}
    rows = []
    for key, creds in accounts.items():
        numbers = saved.get(key) or {}
        platform = _base(key)
        fetcher = stats_engine.FETCHERS.get(platform)
        spec = stats_engine.FIELDS.get(platform) or []
        have = creds or {}
        public_field = stats_engine.PUBLIC_OK.get(platform)
        has_public = bool(public_field and (have.get(public_field) or "").strip())
        missing = [label for name, label in spec
                   if name in stats_engine.SECRET_FIELDS and not (have.get(name) or "").strip()
                   and not has_public]
        if platform == "facebook" and not has_public and not (have.get("token") or "").strip():
            missing = ["اسم الصفحة أو رابطها"]
        if not fetcher:
            state = "unsupported"
            reason = ("المنصة دي مفيش لها قراءة رسمية للأرقام، فمش بنجيبها. "
                      "اللي بتكتبه بنفسك هو اللي بيظهر.")
        elif missing:
            state = "missing"
            reason = "محتاج: " + " · ".join(missing)
        elif numbers.get("error"):
            state = "error"
            reason = numbers.get("error")
        elif numbers.get("followers") is None and numbers.get("views") is None:
            state = "empty"
            reason = "لسه ما اتقريتش — اضغط «حدّث الأرقام من المنصات»."
        else:
            state = "ok"
            reason = ""
        rows.append({
            "state": state,
            "reason": reason,
            "fields": [{"name": name, "label": label, "secret": name in stats_engine.SECRET_FIELDS}
                       for name, label in spec],
            "help": stats_engine.HELP.get(platform, ""),
            "canRead": bool(fetcher),
            "key": key,
            "platform": _base(key),
            "name": (creds or {}).get("name") or (creds or {}).get("label") or key,
            "profile": (creds or {}).get("profile") or "shared",
            "followers": numbers.get("followers"),
            "posts": numbers.get("posts"),
            "views": numbers.get("views"),
            "likes": numbers.get("likes"),
            "comments": numbers.get("comments"),
            "income": numbers.get("income"),
            "incomeManual": bool(numbers.get("incomeManual")),
            "handle": numbers.get("handle") or "",
            "error": numbers.get("error") or "",
            "updated": numbers.get("updated") or "",
            "ageHours": _age_hours(numbers.get("updated")),
            "stale": bool((_age_hours(numbers.get("updated")) or 0) >= STALE_HOURS),
        })
    rows.sort(key=lambda row: (row["platform"], row["name"]))
    return rows


def reports(_payload=None):
    rows = _rows()
    totals = {}
    for field, _label in METRICS:
        values = [row[field] for row in rows if isinstance(row.get(field), (int, float))]
        totals[field] = sum(values) if values else None
    return {"ok": True, "rows": rows, "totals": totals,
            "metrics": [{"key": key, "label": label} for key, label in METRICS],
            "history": _snapshot().get("history") or {},
            "count": len(rows)}


def refresh(_payload=None):
    snapshot = _snapshot()
    accounts = secure.open_all(snapshot.get("accounts") or {})
    saved = snapshot.get("stats") or {}
    results = []
    for key, creds in accounts.items():
        platform = _base(key)
        fetcher = stats_engine.FETCHERS.get(platform)
        if not fetcher:
            results.append({"key": key, "ok": False, "message": "مفيش قراءة للمنصة دي"})
            continue
        try:
            numbers = fetcher(creds or {}) or {}
            entry = {name: numbers.get(name) for name, _label in METRICS if numbers.get(name) is not None}
            entry["updated"] = __import__("time").strftime("%Y-%m-%d %H:%M")
            saved[key] = {**entry, "handle": numbers.get("handle") or ""}
            if isinstance(entry.get("followers"), (int, float)):
                day = __import__("time").strftime("%Y-%m-%d")
                history = snapshot.get("history")
                if not isinstance(history, dict):
                    history = snapshot["history"] = {}
                history.setdefault(day, {})[key] = entry["followers"]
            results.append({"key": key, "ok": True, "numbers": entry})
            app_log.log("reports.refresh", platform=platform, ok=True)
        except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
            message = str(error) or type(error).__name__
            saved.setdefault(key, {})["error"] = message
            results.append({"key": key, "ok": False, "message": message})
            app_log.log("reports.refresh", platform=platform, ok=False, error=message[:120])
    snapshot["stats"] = saved
    store.save_snapshot(snapshot)
    data = reports()
    data["results"] = results
    return data


def set_income(payload):
    key = (payload.get("key") or "").strip()
    raw = payload.get("income")
    snapshot = _snapshot()
    saved = snapshot.get("stats") or {}
    if key not in (snapshot.get("accounts") or {}):
        return {"ok": False, "message": "الحساب مش موجود"}
    entry = saved.get(key) or {}
    if raw in (None, ""):
        entry.pop("income", None)
        entry.pop("incomeManual", None)
    else:
        try:
            value = float(str(raw).replace(",", "").strip())
        except ValueError:
            return {"ok": False, "message": "الدخل لازم يكون رقم"}
        entry["income"] = int(value) if value == int(value) else value
        entry["incomeManual"] = True
    saved[key] = entry
    snapshot["stats"] = saved
    store.save_snapshot(snapshot)
    app_log.log("reports.income", key=key, manual=True)
    return reports()


def content(_payload=None):
    items = store.load_media()
    rows = []
    for item in reversed(items[-300:]):
        path = item.get("path") or ""
        rows.append({
            "id": item.get("id"),
            "title": item.get("title") or item.get("name") or os.path.basename(path) or "ملف",
            "kind": item.get("kind") or item.get("type") or "ملف",
            "path": path,
            "exists": bool(path) and os.path.isfile(path),
            "size": os.path.getsize(path) if path and os.path.isfile(path) else 0,
            "createdAt": item.get("created_at") or "",
            "draft": bool(item.get("draft")),
        })
    return {"ok": True, "items": rows, "count": len(items)}


def delete_item(payload):
    wanted = (payload.get("id") or "").strip()
    items = store.load_media()
    kept = [item for item in items if item.get("id") != wanted]
    if len(kept) == len(items):
        return {"ok": False, "message": "العنصر مش موجود"}
    store.save_media(kept)
    return content()
