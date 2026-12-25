"""عدّاد حصة Gemini اليومية: كام نداء نجح النهاردة لكل نوع، وإمتى ننبّه.

جوجل بتصفّر حد الطبقة المجانية نص الليل بتوقيت المحيط الهادي (مش القاهرة).
صفحة المستندات مش منشورة فيها أرقام RPD لموديلات الصور والصوت اللي بنستخدمها،
فمبنخمّنش: بنعدّ نداءاتنا، ولو المنصة رجّعت 429 بنسجّل الرقم اللي اتقفل عنده
ونستخدمه كحد فعلي بعد كده (رقم مقيس مش تخمين).
"""
import json
import os
import time

from .store import folder

KINDS = ("text", "image", "audio")
LABELS = {"text": "نص", "image": "صور", "audio": "صوت"}
PACIFIC_OFFSET_HOURS = -8   # PST (UTC-8): نص الليل بتوقيت جوجل


def _path():
    return os.path.join(folder(), "gemini-quota.json")


def _today():
    """تاريخ اليوم بتوقيت المحيط الهادي — نفس اليوم اللي جوجل بتصفّر عليه."""
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + PACIFIC_OFFSET_HOURS * 3600))


def _load():
    try:
        with open(_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if data.get("day") != _today():
        data = {"day": _today(), "counts": {}, "observed": data.get("observed") or {},
                "exhausted": {}}
    data.setdefault("counts", {})
    data.setdefault("observed", {})
    data.setdefault("exhausted", {})
    return data


def _save(data):
    try:
        os.makedirs(folder(), exist_ok=True)
        with open(_path(), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
    except OSError:
        pass


def record(kind):
    """نداء Gemini نجح — نزوّد عدّاد النهاردة."""
    if kind not in KINDS:
        return
    data = _load()
    data["counts"][kind] = int(data["counts"].get(kind) or 0) + 1
    _save(data)


def record_quota_hit(kind):
    """المنصة قالت 429/quota: نسجّل الرقم اللي اتقفل عنده النهاردة كحد مقيس."""
    if kind not in KINDS:
        return
    data = _load()
    used = int(data["counts"].get(kind) or 0)
    data["exhausted"][kind] = True
    if used:
        data["observed"][kind] = max(int(data["observed"].get(kind) or 0), used)
    _save(data)


def record_error(kind, text):
    """آخر خطأ مهم (موديل مدفوع مثلاً) عشان يظهر كإنذار في الشات."""
    data = _load()
    data["last_error"] = {"kind": kind, "text": text, "day": _today()}
    _save(data)


def summary():
    """{day, counts, limits, percent, exhausted} — للعرض في الشات وشاشة المزوّدين."""
    data = _load()
    counts = {kind: int(data["counts"].get(kind) or 0) for kind in KINDS}
    limits, percent = {}, {}
    for kind in KINDS:
        limit = data["observed"].get(kind) or None   # مقيس فقط، مفيش تخمين
        limits[kind] = limit
        percent[kind] = (round(counts[kind] * 100.0 / limit) if limit else None)
    exhausted = {kind: bool(data["exhausted"].get(kind)) for kind in KINDS}
    total = sum(counts.values())
    last_error = data.get("last_error") or {}
    if last_error.get("day") != data["day"]:
        last_error = {}
    return {"day": data["day"], "counts": counts, "limits": limits,
            "percent": percent, "exhausted": exhausted, "total": total,
            "labels": LABELS, "lastError": last_error}


def line():
    """سطر عربي واحد للعرض: «النهاردة: ٣ نص · ١ صورة · ٠ صوت»."""
    data = summary()
    parts = [str(data["counts"][kind]) + " " + LABELS[kind] for kind in KINDS
             if data["counts"][kind]]
    return "النهاردة: " + (" · ".join(parts) if parts else "مفيش نداءات")
