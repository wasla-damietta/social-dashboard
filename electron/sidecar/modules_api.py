"""أساس الوحدات المقترحة داخل Social Counter (backend فقط، بلا واجهة).

الوحدات: صندوق موحّد، تقويم/حملات، تحليلات وتجارب، معرفة علامة لكل
صفحة/حساب، مكتبة ميديا ذكية، تنبيهات/صحة، CRM خفيف، تكاليف/أرباح،
وطابور خلفي/أوفلاين. المنسّق يربط الخادم والواجهة والخلفية والنسخ
الاحتياطي؛ هنا لا شبكة ولا نشر ولا إرسال ولا تكاملات حيّة مخترعة.

التخزين: snapshot مساحة العمل الحالية فقط
(``providers.store.load_snapshot/save_snapshot``) تحت مفتاح ``modules``
واحد، وكل صف موسوم بـ ``profileId`` لعزل إضافي داخل المساحة. Actor
موثوق يمرّره المنسّق من جلسة المستخدم المحلي ``{id, username, role,
profileId}`` ولا يُقرأ من payload أبداً:

- ``viewer``: قراءة فقط.
- ``editor``: إنشاء/تحديث العناصر التشغيلية (و``system`` الداخلي بنفس
  مستوى editor للابتلاع/الطابور/التنبيهات من الخلفية).
- ``admin``/``owner``: الحذف، اعتماد الحساس (علامة/سعر/تجربة)، حلّ
  نتيجة مجهولة، وإيقاف/استئناف/مفتاح قتل الطابور.

صدق القدرات: كل ما يحتاج ربطاً حياً بمنصة موسوم ``setup_required`` أو
``api_limited``، وما لم يُبنَ بعد ``roadmap``؛ لا بيانات ولا أسعار ولا
أوقات نشر ولا أسباب نجاح/فشل مخترعة — الحسابات من المدخلات فقط،
والمجهول يرجع ``null``/``unknown`` صراحة. لا تُحفظ أسرار: الحقول التي
توحي بسر تُحذف من أي payload، وقيم Bearer/sk-... تُخفى، وباراميترات
التوكن في الروابط تُشال.

كل الدوال العامة ``(payload, actor)`` (مع ``now`` اختياري للاختبار)
وترجع dict فيه ``ok`` على الأقل ورسائل عربية. ``dispatch(name, payload,
actor)`` نقطة ربط واحدة بقائمة بيضاء للمنسّق.
"""
import copy
import hashlib
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from providers import store

ROOT_KEY = "modules"
ROLES = ("viewer", "editor", "admin", "owner")
ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4, "system": 2}

INBOX_TYPES = ("comment", "message", "mention", "review")
INBOX_STATUSES = ("new", "open", "assigned", "in_progress", "escalated",
                  "resolved", "done", "ignored")
INBOX_CLOSED = ("resolved", "done", "ignored")
CALENDAR_STATUSES = ("draft", "scheduled", "done", "cancelled")
CAMPAIGN_STATUSES = ("active", "paused", "done", "draft")
CONTENT_TYPES = ("post", "photo", "reel", "video", "story", "carousel",
                 "text", "link", "news", "live", "other")
LEAD_STATUSES = ("new", "contacted", "quoted", "ordered", "done", "lost")
JOB_STATUSES = ("queued", "running", "completed", "failed",
                "unknown_outcome", "cancelled")
ALERT_STATUSES = ("open", "acknowledged", "resolved")
EXPERIMENT_STATUSES = ("draft", "approved", "running", "completed",
                       "blocked")
TRANSIENT_FAILURES = {"rate_limit", "provider_5xx", "provider_unavailable",
                      "network", "timeout", "temporary", "overloaded"}
UNKNOWN_FAILURES = {"unknown_outcome", "unknown", "publish_timeout",
                    "publish_network", "ambiguous", "outcome_unknown"}

# قوائم الصفوف داخل modules + سقف كل قائمة حتى لا تنمو بلا حد.
_LISTS = {
    "inbox": 5000, "campaigns": 500, "calendar": 5000, "metrics": 10000,
    "experiments": 1000, "brands": 500, "media": 5000, "alerts": 2000,
    "leads": 5000, "costs": 5000, "earnings": 5000, "jobs": 5000,
    "audit": 1000,
}
# أنواع الحذف العام delete_item -> قائمة التخزين.
_DELETE_KINDS = {
    "inbox": "inbox", "inbox_item": "inbox", "campaign": "campaigns",
    "calendar": "calendar", "calendar_item": "calendar",
    "metric": "metrics", "experiment": "experiments", "brand": "brands",
    "media": "media", "alert": "alerts", "lead": "leads",
    "cost": "costs", "earning": "earnings", "job": "jobs",
}
_PLATFORM_ALIASES = {"fb": "facebook", "facebook_page": "facebook",
                     "wa": "whatsapp", "whats_app": "whatsapp",
                     "ig": "instagram", "tg": "telegram",
                     "yt": "youtube", "twitter": "x"}
_WEEKDAYS_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة",
                "السبت", "الأحد")

_LOCK = threading.RLock()
_SECRET_WORDS = ("password", "passwd", "token", "secret", "api_key",
                 "apikey", "cookie", "authorization", "webhook",
                 "private_key", "credential", "session", "otp")
# مفاتيح فيها كلمة token لكنها تواريخ انتهاء فقط، لا أسرار.
_SECRET_ALLOW = {"tokenexpiry", "tokenexpiries", "tokenexpiresat",
                 "tokenexpiryat", "expiresat", "expiryat"}
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]+|\b(sk-[A-Za-z0-9_\-]{8,})"
    r"|\b(EAA[A-Za-z0-9]{20,})")
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
# سعر صريح: رقم بجوار عملة أو بعد «بسعر/price» — الأرقام العادية لا تُحسب.
_PRICE_RE = re.compile(
    r"(?i)(?:بسعر|السعر|سعر|price|cost)\s*[:=]?\s*(\d[\d,٬]*(?:\.\d+)?)"
    r"|(\d[\d,٬]*(?:\.\d+)?)\s*(?:جنيه|ج\.م|EGP|USD|دولار|ريال|SAR|AED|درهم|\$|€)"
    r"|\$\s*(\d[\d,]*(?:\.\d+)?)")

# تصعيد الصندوق: أي مطابقة ترفع escalated (حتمي، من غير LLM).
ESCALATION_PATTERNS = (
    ("angry", ("غاضب", "زعلان جدا", "مستاء", "نصب", "احتيال", "angry",
               "furious", "scam", "fraud")),
    ("complaint", ("شكوى", "شكوي", "خدمة سيئة", "خدمه سيئه", "تجربة سيئة",
                   "complaint", "bad service")),
    ("legal", ("محامي", "قضية", "قضيه", "محكمة", "محكمه", "بلاغ رسمي",
               "lawsuit", "court", "legal action")),
    ("medical", ("تشخيص", "علاج", "دواء", "أعراض", "اعراض", "diagnosis",
                 "medicine", "symptoms")),
    ("financial", ("استرداد", "تحويل بنكي", "قرض", "خصم من الحساب",
                   "الدفع فشل", "refund", "bank transfer", "chargeback",
                   "payment failed")),
    ("private_data", ("كلمة السر", "كلمه السر", "كود التحقق", "رقم البطاقة",
                      "رقم البطاقه", "رقمي القومي", "password",
                      "verification code", "national id", "card number")),
    ("threat", ("تهديد", "هقتلك", "انتحار", "threat", "kill you",
                "self harm", "suicide")),
    ("sensitive", ("حساس جدا", "سري جدا", "خصوصية", "confidential",
                   "sensitive")),
)
_NEGATIVE_WORDS = ("سيئ", "سيئة", "زفت", "قرف", "وحش جدا", "مخيب", "فاشل",
                   "terrible", "awful", "disappointed", "worst", "angry",
                   "غاضب", "مستاء")

# مقاسات قصّ حتمية معروفة لكل منصة (presets فقط؛ التنفيذ الفعلي roadmap).
CROP_PRESETS = {
    "facebook": [
        {"id": "fb_post_square", "label": "منشور مربع", "width": 1080,
         "height": 1080, "aspect": "1:1"},
        {"id": "fb_post_portrait", "label": "منشور طولي", "width": 1080,
         "height": 1350, "aspect": "4:5"},
        {"id": "fb_reel_story", "label": "ريلز/قصة", "width": 1080,
         "height": 1920, "aspect": "9:16"},
        {"id": "fb_link", "label": "رابط", "width": 1200, "height": 630,
         "aspect": "1.91:1"},
    ],
    "instagram": [
        {"id": "ig_square", "label": "مربع", "width": 1080, "height": 1080,
         "aspect": "1:1"},
        {"id": "ig_portrait", "label": "طولي", "width": 1080, "height": 1350,
         "aspect": "4:5"},
        {"id": "ig_reel_story", "label": "ريلز/قصة", "width": 1080,
         "height": 1920, "aspect": "9:16"},
    ],
    "youtube": [
        {"id": "yt_thumbnail", "label": "صورة مصغّرة", "width": 1280,
         "height": 720, "aspect": "16:9"},
        {"id": "yt_shorts", "label": "شورتس", "width": 1080, "height": 1920,
         "aspect": "9:16"},
    ],
    "tiktok": [
        {"id": "tt_video", "label": "فيديو", "width": 1080, "height": 1920,
         "aspect": "9:16"},
    ],
    "x": [
        {"id": "x_post", "label": "منشور", "width": 1600, "height": 900,
         "aspect": "16:9"},
    ],
    "telegram": [
        {"id": "tg_post", "label": "منشور", "width": 1280, "height": 720,
         "aspect": "16:9"},
    ],
    "whatsapp": [
        {"id": "wa_status", "label": "حالة", "width": 1080, "height": 1920,
         "aspect": "9:16"},
    ],
    "generic": [
        {"id": "square", "label": "مربع", "width": 1080, "height": 1080,
         "aspect": "1:1"},
        {"id": "portrait", "label": "طولي", "width": 1080, "height": 1350,
         "aspect": "4:5"},
        {"id": "vertical", "label": "عمودي", "width": 1080, "height": 1920,
         "aspect": "9:16"},
        {"id": "landscape", "label": "أفقي", "width": 1280, "height": 720,
         "aspect": "16:9"},
    ],
}


# ---------------------------------------------------------------------------
# أدوات صغيرة: وقت، تنظيف، actor
# ---------------------------------------------------------------------------
def _parse_time(value):
    """ISO/تاريخ/طابع رقمي -> epoch ثوانٍ (UTC)، أو None. الساذج يُعامل UTC."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        return number / 1000.0 if number > 1e11 else number
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", text):
        number = float(text)
        return number / 1000.0 if number > 1e11 else number
    cleaned = text.replace("Z", "+00:00").replace(" ", "T", 1)
    try:
        moment = datetime.fromisoformat(cleaned)
    except ValueError:
        try:
            moment = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _now_ts(now=None, payload=None):
    for candidate in (now, (payload or {}).get("now")
                      if isinstance(payload, dict) else None):
        parsed = _parse_time(candidate)
        if parsed is not None:
            return parsed
    return time.time()


def _iso(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _clean_url(url):
    try:
        parts = urlparse(url)
    except ValueError:
        return url[:500]
    query = [(k, v) for k, v in parse_qsl(parts.query)
             if not any(word in k.lower() for word in _SECRET_WORDS)
             and k.lower() not in ("sig", "signature", "auth")]
    return urlunparse(parts._replace(query=urlencode(query)))[:1000]


def _redact(text, limit=4000):
    cleaned = _SECRET_VALUE_RE.sub(
        lambda m: (m.group(1) + "[محذوف]") if m.group(1) else "[محذوف]",
        str(text or ""))
    cleaned = _URL_RE.sub(lambda m: _clean_url(m.group(0)), cleaned)
    return cleaned[:limit]


def _is_secret_key(key):
    flat = re.sub(r"[^a-z0-9]", "", str(key or "").lower())
    if flat in _SECRET_ALLOW:
        return False
    lowered = str(key or "").lower()
    return any(word in lowered for word in _SECRET_WORDS)


def _sanitize(value, depth=0):
    """نسخة آمنة للتخزين/العرض: بلا مفاتيح سرّية ولا قيم سرّية ظاهرة."""
    if depth > 6:
        return None
    if isinstance(value, dict):
        return {str(k)[:80]: _sanitize(v, depth + 1)
                for k, v in list(value.items())[:100]
                if not _is_secret_key(k)}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize(v, depth + 1) for v in list(value)[:100]]
    if isinstance(value, str):
        return _redact(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value if value == value and abs(value) != float("inf") else None
    return _redact(str(value), 500)


def normalize_actor(actor=None):
    """Actor موثوق من المنسّق -> {id, username, role, profileId} أو None."""
    if not isinstance(actor, dict):
        return None
    role = str(actor.get("role") or "").strip().lower()
    if role not in ROLE_RANK:
        role = "viewer"
    actor_id = str(actor.get("id") or actor.get("userId") or "").strip()
    username = str(actor.get("username") or actor.get("name") or "").strip()
    if not actor_id and not username and role != "system":
        return None
    return {"id": actor_id or username, "username": username or actor_id,
            "role": role,
            "profileId": str(actor.get("profileId")
                             or actor.get("profile_id") or "").strip()}


def _err(code, message, **extra):
    result = {"ok": False, "code": code, "message": message}
    result.update(extra)
    return result


def _is_admin(info):
    return bool(info) and info["role"] in ("admin", "owner")


def _context(actor, minimum="viewer"):
    """(info, profile_id, problem): دور + عزل مساحة العمل الحالية."""
    info = normalize_actor(actor)
    if info is None:
        return None, "", _err(
            "unauthorized",
            "لازم مستخدم محلي مسجّل دخوله؛ الوحدات لا تعمل من غير هوية")
    if ROLE_RANK[info["role"]] < ROLE_RANK[minimum]:
        return None, "", _err("forbidden",
                              "دور %s لا يسمح بهذا الإجراء" % info["role"])
    workspace = str(store.workspace_id() or "").strip()
    if workspace and info["profileId"] and info["profileId"] != workspace \
            and info["role"] != "system":
        return None, "", _err(
            "workspace_mismatch",
            "المستخدم ده مش صاحب مساحة العمل المفعّلة حالياً")
    profile = workspace or info["profileId"] or "shared"
    return dict(info, profileId=profile), profile, None


def _field(payload, *names, default=None):
    for name in names:
        if isinstance(payload, dict) and payload.get(name) is not None:
            return payload[name]
    return default


def _text(payload, *names, limit=500, default=""):
    value = _field(payload, *names)
    if value is None:
        return default
    if isinstance(value, dict):
        value = value.get("name") or value.get("id") or ""
    return _redact(str(value).strip(), limit)


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,،\n]", value)
                if part.strip()]
    return [value]


def _str_list(value, lower=False, limit=100):
    out = []
    for item in _as_list(value):
        if isinstance(item, dict):
            item = item.get("id") or item.get("name") or item.get("key") or ""
        text = _redact(str(item or "").strip(), 200)
        if lower:
            text = text.lower()
        if text and text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _bool(value, default=False):
    if value is None:
        return bool(default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on", "نعم")
    return bool(value)


def _num(value, default=None):
    if value is None or isinstance(value, bool):
        return default
    try:
        number = float(str(value).replace(",", "").replace("٬", ""))
    except (TypeError, ValueError):
        return default
    return number if number == number and abs(number) != float("inf") else default


def _int(value, default=None):
    number = _num(value, None)
    return int(number) if number is not None else default


def _money(value):
    number = _num(value, None)
    return round(number, 2) if number is not None else None


def _norm_text(value):
    text = str(value or "").strip().lower()
    text = re.sub(r"[ً-ٰٟـ]", "", text)
    text = text.replace("إ", "ا").replace("أ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"\s+", " ", text)


def _contains(haystack_norm, phrases):
    """أول عبارة مطابقة بعد التطبيع أو ''. اللاتيني بحدود كلمة."""
    for phrase in phrases or []:
        needle = _norm_text(phrase)
        if not needle:
            continue
        if re.fullmatch(r"[a-z0-9 ]+", needle):
            if re.search(r"\b%s\b" % re.escape(needle), haystack_norm):
                return str(phrase)
        elif needle in haystack_norm:
            return str(phrase)
    return ""


def _platform(value):
    text = str(value or "").strip().lower().replace(" ", "_").replace("-", "_")
    return _PLATFORM_ALIASES.get(text, text)[:60]


def _choice(value, choices, default=""):
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return text if text in choices else default


def _extract_prices(text):
    prices = []
    for match in _PRICE_RE.finditer(str(text or "")):
        raw = next((g for g in match.groups() if g), None)
        number = _num(raw, None)
        if number is not None and number not in prices:
            prices.append(number)
    return prices


def _extract_links(text):
    return [_clean_url(m.group(0).rstrip(").،")) for m in _URL_RE.finditer(
        str(text or ""))]


# ---------------------------------------------------------------------------
# التخزين والتدقيق
# ---------------------------------------------------------------------------
def _load():
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    state = data.get(ROOT_KEY)
    if not isinstance(state, dict):
        state = {}
        data[ROOT_KEY] = state
    state.setdefault("version", 1)
    for name in _LISTS:
        if not isinstance(state.get(name), list):
            state[name] = []
    if not isinstance(state.get("queueControl"), dict):
        state["queueControl"] = {"paused": False, "killSwitch": False}
    if not isinstance(state.get("alertConfig"), dict):
        state["alertConfig"] = {}
    return data, state


def _save(data, state):
    for name, cap in _LISTS.items():
        state[name] = [row for row in state.get(name, [])
                       if isinstance(row, dict)][-cap:]
    store.save_snapshot(data)


def _audit(state, action, info, item_id="", kind="", now=None):
    state["audit"].append({
        "id": "me" + secrets.token_hex(6), "at": _iso(_now_ts(now)),
        "action": str(action)[:80], "kind": str(kind or "")[:40],
        "itemId": str(item_id or ""),
        "actorId": (info or {}).get("id") or "",
        "actorUsername": (info or {}).get("username") or "",
        "actorRole": (info or {}).get("role") or "",
        "profileId": (info or {}).get("profileId") or "",
    })


def _rows(state, name, profile):
    return [row for row in state.get(name, [])
            if isinstance(row, dict)
            and str(row.get("profileId") or "") in ("", profile)]


def _find(state, name, row_id, profile):
    wanted = str(row_id or "").strip()
    if not wanted:
        return None
    return next((row for row in _rows(state, name, profile)
                 if row.get("id") == wanted), None)


def _public(row):
    return _sanitize(copy.deepcopy(row or {}))


def _public_list(rows):
    return [_public(row) for row in rows]


def _new_row(prefix, info, profile, ts):
    return {"id": prefix + secrets.token_hex(6), "profileId": profile,
            "createdAt": _iso(ts), "updatedAt": _iso(ts),
            "createdBy": info["id"], "createdByRole": info["role"]}


def _touch(row, info, ts):
    row["updatedAt"] = _iso(ts)
    row["updatedBy"] = info["id"]


def _page(payload, rows):
    total = len(rows)
    offset = max(0, _int(_field(payload, "offset"), 0) or 0)
    limit = _int(_field(payload, "limit"), 200) or 200
    limit = max(1, min(limit, 1000))
    return rows[offset:offset + limit], total


def _search_match(row, query, fields):
    if not query:
        return True
    needle = _norm_text(query)
    haystack = _norm_text(" ".join(str(row.get(f) or "") for f in fields)
                          + " " + " ".join(row.get("tags") or []))
    return needle in haystack


def _capabilities():
    """وسوم قدرات صادقة: متاح محلياً / يحتاج إعداد / محدود API / خارطة."""
    return {
        "inbox": {"state": "available", "integration": "setup_required",
                  "note": "ابتلاع/تنظيم محلي متاح؛ المزامنة الحية من المنصات تحتاج ربطاً وصلاحيات (api_limited لبعض المنصات)."},
        "calendar": {"state": "available", "integration": "roadmap",
                     "note": "تقويم وحملات محلياً؛ النشر التلقائي من التقويم يمر بخط الأتمتة عند ربط المنسّق."},
        "analytics": {"state": "available", "integration": "setup_required",
                      "note": "مقارنات من مقاييس مُدخلة/مُبتلعة فقط؛ جلب تحليلات المنصات حياً يحتاج ربطاً وقد يكون api_limited."},
        "experiments": {"state": "available", "integration": "api_limited",
                        "note": "سجلات تجارب محلية؛ اختبار A/B الرسمي حسب سماح المنصة (platformPermits)."},
        "brand": {"state": "available", "integration": "available",
                  "note": "معرفة علامة محلية وفحص نص حتمي ضد الممنوع والمعتمد."},
        "media": {"state": "available", "integration": "roadmap",
                  "note": "سجل وبصمة ووسوم ومقاسات قص وخيارات علامة مائية؛ تنفيذ القص/العلامة على الملف خارطة طريق."},
        "alerts": {"state": "available", "integration": "setup_required",
                   "note": "تقييم محلي من إشارات مخزنة/مُمررة؛ الإشعارات الخارجية تحتاج إعداد قناة."},
        "crm": {"state": "available", "integration": "available",
                "note": "عملاء ومتابعات محلياً؛ السعر لا يظهر إلا معتمداً."},
        "costs": {"state": "available", "integration": "setup_required",
                  "note": "دفتر تكاليف/أرباح محلي؛ مزامنة فوترة المزودين تحتاج ربطاً وقد تكون api_limited."},
        "queue": {"state": "available", "integration": "setup_required",
                  "note": "طابور محلي دائم في snapshot؛ المشغّل الخلفي يربطه المنسّق، وبدونه تبقى المهام منتظرة."},
    }


# ---------------------------------------------------------------------------
# الحالة العامة
# ---------------------------------------------------------------------------
def status(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        inbox = _rows(state, "inbox", profile)
        alerts = _rows(state, "alerts", profile)
        jobs = _rows(state, "jobs", profile)
        leads = _rows(state, "leads", profile)
        ts = _now_ts(now, payload)
        counts = {
            "inbox": {"total": len(inbox),
                      "open": sum(1 for r in inbox
                                  if r.get("status") not in INBOX_CLOSED),
                      "escalated": sum(1 for r in inbox if r.get("escalated")
                                       and r.get("status") not in INBOX_CLOSED)},
            "calendar": {"campaigns": len(_rows(state, "campaigns", profile)),
                         "items": len(_rows(state, "calendar", profile))},
            "analytics": {"metrics": len(_rows(state, "metrics", profile)),
                          "experiments": len(_rows(state, "experiments", profile))},
            "brand": {"brands": len(_rows(state, "brands", profile))},
            "media": {"total": len(_rows(state, "media", profile)),
                      "missingAiLabel": sum(
                          1 for r in _rows(state, "media", profile)
                          if r.get("aiGenerated") and not r.get("aiLabel"))},
            "alerts": {"total": len(alerts),
                       "open": sum(1 for r in alerts
                                   if r.get("status") == "open"),
                       "criticalOpen": sum(
                           1 for r in alerts if r.get("status") == "open"
                           and r.get("severity") == "critical")},
            "crm": {"total": len(leads),
                    "open": sum(1 for r in leads
                                if r.get("status") not in ("done", "lost")),
                    "followUpDue": sum(
                        1 for r in leads
                        if r.get("status") not in ("done", "lost")
                        and (_parse_time(r.get("followUpAt")) or 9e18) <= ts)},
            "costs": {"costs": len(_rows(state, "costs", profile)),
                      "earnings": len(_rows(state, "earnings", profile))},
            "queue": {"total": len(jobs),
                      "byStatus": {name: sum(1 for r in jobs
                                              if r.get("status") == name)
                                   for name in JOB_STATUSES}},
        }
        return {"ok": True, "actor": info, "profileId": profile,
                "generatedAt": _iso(ts), "counts": counts,
                "capabilities": _capabilities(),
                "queueControl": _public(state.get("queueControl") or {})}


# ---------------------------------------------------------------------------
# الصندوق الموحّد
# ---------------------------------------------------------------------------
def _escalation(text):
    norm = _norm_text(text)
    reasons = [name for name, words in ESCALATION_PATTERNS
               if _contains(norm, words)]
    negative = bool(_contains(norm, _NEGATIVE_WORDS)) or "angry" in reasons \
        or "complaint" in reasons
    return reasons, negative


def ingest_item(payload=None, actor=None, now=None):
    """ابتلاع عنصر صندوق واحد؛ التكرار بمنصة+externalId يرجع الموجود."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    item_type = _choice(_field(payload, "type", "itemType"), INBOX_TYPES)
    platform = _platform(_field(payload, "platform"))
    text = _text(payload, "text", "body", "message", limit=4000)
    if not item_type:
        return _err("invalid", "نوع العنصر لازم يكون comment/message/mention/review")
    if not platform:
        return _err("invalid", "المنصة مطلوبة لعنصر الصندوق")
    if not text:
        return _err("invalid", "نص العنصر مطلوب")
    external_id = _text(payload, "externalId", "external_id", limit=200)
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        if external_id:
            existing = next(
                (r for r in _rows(state, "inbox", profile)
                 if r.get("platform") == platform
                 and r.get("externalId") == external_id), None)
            if existing is not None:
                return {"ok": True, "duplicate": True, "created": False,
                        "item": _public(existing),
                        "message": "العنصر موجود أصلاً بنفس المنصة والمعرّف الخارجي"}
        reasons, negative = _escalation(text)
        author = _field(payload, "author")
        if isinstance(author, dict):
            author = {"id": _text(author, "id", limit=120),
                      "name": _text(author, "name", "username", limit=200)}
        else:
            author = {"id": "", "name": _redact(str(author or "").strip(), 200)}
        received = _parse_time(_field(payload, "receivedAt", "createdAt",
                                      "at"))
        row = _new_row("in", info, profile, ts)
        row.update({
            "type": item_type, "platform": platform,
            "accountId": _text(payload, "accountId", "pageId", "channelId",
                               limit=160),
            "accountName": _text(payload, "accountName", "account", limit=200),
            "source": _sanitize(_field(payload, "source") or {}),
            "author": author, "text": text, "externalId": external_id,
            "dedupeStatus": "platform_external_id" if external_id
                            else "unavailable_without_external_id",
            "tags": _str_list(_field(payload, "tags"), lower=True),
            "status": "escalated" if reasons else "new",
            "assignedTo": _text(payload, "assignedTo", "assignee", limit=160),
            "replyQueueId": _text(payload, "replyQueueId", limit=160),
            "escalated": bool(reasons), "escalationReasons": reasons,
            "sensitive": bool(reasons), "negative": negative,
            "receivedAt": _iso(received) if received else _iso(ts),
        })
        if row["assignedTo"] and not reasons:
            row["status"] = "assigned"
        state["inbox"].append(row)
        _audit(state, "inbox.ingest", info, row["id"], "inbox", ts)
        _save(data, state)
        return {"ok": True, "duplicate": False, "created": True,
                "item": _public(row)}


def list_inbox(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "inbox", profile)
        status_wanted = _choice(_field(payload, "status"), INBOX_STATUSES)
        tag = _text(payload, "tag", limit=100).lower()
        platform = _platform(_field(payload, "platform"))
        item_type = _choice(_field(payload, "type"), INBOX_TYPES)
        assigned = _text(payload, "assignedTo", limit=160)
        query = _text(payload, "q", "search", "query", limit=200)
        escalated_only = _bool(_field(payload, "escalatedOnly", "escalated"))
        rows = [r for r in rows
                if (not status_wanted or r.get("status") == status_wanted)
                and (not tag or tag in (r.get("tags") or []))
                and (not platform or r.get("platform") == platform)
                and (not item_type or r.get("type") == item_type)
                and (not assigned or r.get("assignedTo") == assigned)
                and (not escalated_only or r.get("escalated"))
                and _search_match(r, query, ("text", "accountName",
                                             "externalId"))]
        rows.sort(key=lambda r: _parse_time(r.get("receivedAt")) or 0,
                  reverse=True)
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def update_item(payload=None, actor=None, now=None):
    """تحديث عنصر صندوق: تعيين/وسوم/حالة/ربط بطابور الردود.

    إغلاق عنصر مُصعّد (resolved/done/ignored) اعتماد حساس للأدمن.
    """
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "inbox", _field(payload, "id", "itemId"), profile)
        if row is None:
            return _err("not_found", "عنصر الصندوق مش موجود في مساحة العمل دي")
        new_status = _choice(_field(payload, "status"), INBOX_STATUSES)
        if _field(payload, "status") is not None and not new_status:
            return _err("invalid", "حالة الصندوق غير معروفة")
        if row.get("escalated") and new_status in INBOX_CLOSED \
                and not _is_admin(info):
            return _err("forbidden",
                        "إغلاق عنصر مُصعّد يحتاج أدمن/مالك")
        if _field(payload, "assignedTo", "assignee", "assign") is not None:
            row["assignedTo"] = _text(payload, "assignedTo", "assignee",
                                      "assign", limit=160)
            if row["assignedTo"] and row.get("status") == "new":
                row["status"] = "assigned"
        if _field(payload, "tags") is not None:
            row["tags"] = _str_list(_field(payload, "tags"), lower=True)
        for tag in _str_list(_field(payload, "addTags"), lower=True):
            if tag not in row["tags"]:
                row["tags"].append(tag)
        remove = set(_str_list(_field(payload, "removeTags"), lower=True))
        if remove:
            row["tags"] = [t for t in row["tags"] if t not in remove]
        if _field(payload, "replyQueueId", "linkReplyQueueId") is not None:
            row["replyQueueId"] = _text(payload, "replyQueueId",
                                        "linkReplyQueueId", limit=160)
        if new_status:
            row["status"] = new_status
            if new_status in INBOX_CLOSED:
                row["closedAt"] = _iso(ts)
                row["closedBy"] = info["id"]
        if _field(payload, "note") is not None:
            row["note"] = _text(payload, "note", limit=1000)
        _touch(row, info, ts)
        _audit(state, "inbox.update", info, row["id"], "inbox", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row)}


# ---------------------------------------------------------------------------
# الحملات والتقويم
# ---------------------------------------------------------------------------
def save_campaign(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    name = _text(payload, "name", "title", limit=200)
    if not name:
        return _err("invalid", "اسم الحملة مطلوب")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "campaigns", _field(payload, "id", "campaignId"),
                    profile)
        created = row is None
        if created:
            row = _new_row("cp", info, profile, ts)
            state["campaigns"].append(row)
        target = _int(_field(payload, "weeklyTarget", "weekly_target"), None)
        row.update({
            "name": name,
            "goal": _text(payload, "goal", limit=500),
            "series": _text(payload, "series", limit=200),
            "weeklyTarget": max(0, target) if target is not None else None,
            "platform": _platform(_field(payload, "platform")),
            "accountId": _text(payload, "accountId", "pageId", limit=160),
            "status": _choice(_field(payload, "status"), CAMPAIGN_STATUSES,
                              row.get("status") or "active"),
        })
        _touch(row, info, ts)
        _audit(state, "campaign.save", info, row["id"], "campaign", ts)
        _save(data, state)
        return {"ok": True, "created": created, "item": _public(row),
                "campaign": _public(row)}


def list_campaigns(payload=None, actor=None, now=None):
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = sorted(_rows(state, "campaigns", profile),
                      key=lambda r: r.get("createdAt") or "")
        return {"ok": True, "items": _public_list(rows), "count": len(rows),
                "total": len(rows)}


def save_calendar_item(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    title = _text(payload, "title", "name", limit=300)
    if not title:
        return _err("invalid", "عنوان عنصر التقويم مطلوب")
    status_value = _choice(_field(payload, "status"), CALENDAR_STATUSES,
                           "draft")
    scheduled = _parse_time(_field(payload, "scheduledAt", "at", "date"))
    if _field(payload, "scheduledAt", "at", "date") is not None \
            and scheduled is None:
        return _err("invalid", "موعد الجدولة غير مفهوم")
    if status_value == "scheduled" and scheduled is None:
        return _err("invalid", "الحالة scheduled تحتاج scheduledAt")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        campaign_id = _text(payload, "campaignId", limit=160)
        if campaign_id and _find(state, "campaigns", campaign_id,
                                 profile) is None:
            return _err("unknown_campaign", "الحملة المرتبطة مش موجودة")
        row = _find(state, "calendar", _field(payload, "id", "itemId"),
                    profile)
        created = row is None
        if created:
            row = _new_row("cal", info, profile, ts)
            state["calendar"].append(row)
        row.update({
            "title": title,
            "platform": _platform(_field(payload, "platform")),
            "accountId": _text(payload, "accountId", "pageId", limit=160),
            "accountName": _text(payload, "accountName", "account",
                                 limit=200),
            "scheduledAt": _iso(scheduled) if scheduled else None,
            "campaignId": campaign_id, "status": status_value,
            "contentType": _choice(_field(payload, "contentType", "type"),
                                   CONTENT_TYPES, "post"),
            "notes": _text(payload, "notes", "note", limit=1000),
            "tags": _str_list(_field(payload, "tags"), lower=True),
        })
        _touch(row, info, ts)
        _audit(state, "calendar.save", info, row["id"], "calendar", ts)
        _save(data, state)
        return {"ok": True, "created": created, "item": _public(row)}


def list_calendar(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "calendar", profile)
        campaign_id = _text(payload, "campaignId", limit=160)
        platform = _platform(_field(payload, "platform"))
        status_wanted = _choice(_field(payload, "status"), CALENDAR_STATUSES)
        start = _parse_time(_field(payload, "from", "fromAt", "startAt"))
        end = _parse_time(_field(payload, "to", "toAt", "endAt"))
        rows = [r for r in rows
                if (not campaign_id or r.get("campaignId") == campaign_id)
                and (not platform or r.get("platform") == platform)
                and (not status_wanted or r.get("status") == status_wanted)
                and (start is None
                     or (_parse_time(r.get("scheduledAt")) or -1) >= start)
                and (end is None
                     or (_parse_time(r.get("scheduledAt")) or 9e18) < end)]
        rows.sort(key=lambda r: (_parse_time(r.get("scheduledAt")) is None,
                                 _parse_time(r.get("scheduledAt")) or 0,
                                 r.get("createdAt") or ""))
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def _week_bounds(ts):
    moment = datetime.fromtimestamp(ts, timezone.utc)
    monday = (moment - timedelta(days=moment.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0)
    return monday.timestamp(), (monday + timedelta(days=7)).timestamp()


def _weekly_summary(state, profile, ts):
    start, end = _week_bounds(ts)
    items = [r for r in _rows(state, "calendar", profile)
             if start <= (_parse_time(r.get("scheduledAt")) or -1) < end]
    items.sort(key=lambda r: _parse_time(r.get("scheduledAt")) or 0)
    by_status = {name: sum(1 for r in items if r.get("status") == name)
                 for name in CALENDAR_STATUSES}
    campaigns = []
    for campaign in _rows(state, "campaigns", profile):
        if campaign.get("status") in ("done", "paused"):
            continue
        linked = [r for r in items if r.get("campaignId") == campaign["id"]]
        done = sum(1 for r in linked if r.get("status") == "done")
        scheduled = sum(1 for r in linked if r.get("status") == "scheduled")
        target = campaign.get("weeklyTarget")
        campaigns.append({
            "campaignId": campaign["id"], "name": campaign.get("name"),
            "weeklyTarget": target, "done": done, "scheduled": scheduled,
            "draft": sum(1 for r in linked if r.get("status") == "draft"),
            "remaining": (max(0, target - done - scheduled)
                          if isinstance(target, int) else None),
            "shortfall": (max(0, target - done - scheduled)
                          if isinstance(target, int) else None),
            "targetStatus": "known" if isinstance(target, int) else "unknown",
        })
    return {"weekStart": _iso(start), "weekEnd": _iso(end),
            "total": len(items), "byStatus": by_status,
            "byPlatform": _count_by(items, "platform"),
            "byContentType": _count_by(items, "contentType"),
            "campaigns": campaigns,
            "items": _public_list(items)}


def _count_by(rows, field):
    counts = {}
    for row in rows:
        key = str(row.get(field) or "unknown")
        counts[key] = counts.get(key, 0) + 1
    return counts


def weekly_tasks(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    ts = _parse_time(_field(payload, "date", "weekOf", "at")) \
        or _now_ts(now, payload)
    with _LOCK:
        _data, state = _load()
        summary = _weekly_summary(state, profile, ts)
        summary.update({"ok": True, "profileId": profile})
        return summary


def best_time_suggestions(payload=None, actor=None, now=None):
    """أفضل أوقات من مقاييس مُمررة/مخزنة فقط؛ بلا بيانات كافية: unknown."""
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    platform = _platform(_field(payload, "platform"))
    supplied = _field(payload, "metrics")
    timed = []
    if isinstance(supplied, list) and supplied:
        source = "supplied_metrics"
        candidates = [m for m in supplied if isinstance(m, dict)]
    else:
        source = "stored_metrics"
        with _LOCK:
            _data, state = _load()
            candidates = _rows(state, "metrics", profile)
    for metric in candidates:
        if platform and _platform(metric.get("platform")) != platform:
            continue
        stamp = _parse_time(_field(metric, "postedAt", "publishedAt",
                                   "recordedAt", "at"))
        hour = _int(_field(metric, "hour"), None)
        weekday = _int(_field(metric, "weekday"), None)
        basis = "posted_at" if _field(metric, "postedAt", "publishedAt") \
            else ("hour_field" if hour is not None else "recorded_at")
        if stamp is not None:
            moment = datetime.fromtimestamp(stamp, timezone.utc)
            hour, weekday = moment.hour, moment.weekday()
        if hour is None or not 0 <= hour <= 23:
            continue
        views = _num(_field(metric, "views"), None)
        engagement = sum(_num(_field(metric, key), 0) or 0
                         for key in ("likes", "comments", "shares"))
        if views is None and not engagement:
            continue
        timed.append({"weekday": weekday, "hour": hour, "views": views or 0,
                      "engagement": engagement, "basis": basis})
    if len(timed) < 3:
        return {"ok": True, "status": "unknown",
                "capability": "setup_required", "suggestions": [],
                "sampleSize": len(timed), "source": source,
                "message": "مفيش مقاييس موقوتة كافية (٣ على الأقل) لاقتراح وقت؛ مش هنخترع وقت نشر"}
    groups = {}
    for entry in timed:
        groups.setdefault((entry["weekday"], entry["hour"]), []).append(entry)
    suggestions = []
    for (weekday, hour), entries in groups.items():
        count = len(entries)
        suggestions.append({
            "weekday": weekday,
            "weekdayName": _WEEKDAYS_AR[weekday]
                           if isinstance(weekday, int) else None,
            "hour": hour, "sampleSize": count,
            "avgViews": round(sum(e["views"] for e in entries) / count, 1),
            "avgEngagement": round(
                sum(e["engagement"] for e in entries) / count, 1),
            "timeBasis": entries[0]["basis"],
            "confidence": "medium" if count >= 3 else "low",
        })
    suggestions.sort(key=lambda s: (s["avgViews"], s["avgEngagement"],
                                    s["sampleSize"]), reverse=True)
    return {"ok": True, "status": "known", "source": source,
            "sampleSize": len(timed), "suggestions": suggestions[:5],
            "message": "اقتراحات من متوسطات المقاييس المتاحة فقط، مش ضمان أداء"}


# ---------------------------------------------------------------------------
# التحليلات والتجارب والعناوين
# ---------------------------------------------------------------------------
def ingest_metric(payload=None, actor=None, now=None):
    """ابتلاع مقياس منشور؛ نفس منصة+منشور+وقت تسجيل يحدّث الموجود."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    platform = _platform(_field(payload, "platform"))
    post_id = _text(payload, "postId", "post_id", "externalId", limit=200)
    if not platform or not post_id:
        return _err("invalid", "المقياس يحتاج منصة ومعرّف منشور")
    numbers = {}
    for key in ("views", "likes", "comments", "shares"):
        value = _int(_field(payload, key), None)
        if value is not None and value < 0:
            return _err("invalid", "قيم المقاييس لا تكون سالبة")
        numbers[key] = value
    if all(value is None for value in numbers.values()):
        return _err("invalid", "المقياس يحتاج قيمة واحدة على الأقل")
    ts = _now_ts(now, payload)
    recorded = _parse_time(_field(payload, "recordedAt", "at")) or ts
    posted = _parse_time(_field(payload, "postedAt", "publishedAt"))
    stamp = posted or recorded
    moment = datetime.fromtimestamp(stamp, timezone.utc)
    with _LOCK:
        data, state = _load()
        row = next((r for r in _rows(state, "metrics", profile)
                    if r.get("platform") == platform
                    and r.get("postId") == post_id
                    and r.get("recordedAt") == _iso(recorded)), None)
        created = row is None
        if created:
            row = _new_row("mt", info, profile, ts)
            state["metrics"].append(row)
        cost = _money(_field(payload, "cost"))
        revenue = _money(_field(payload, "revenue", "earnings"))
        row.update({
            "platform": platform,
            "accountId": _text(payload, "accountId", "pageId", limit=160),
            "postId": post_id,
            "title": _text(payload, "title", "caption", limit=300),
            "contentType": _choice(_field(payload, "contentType", "type"),
                                   CONTENT_TYPES, ""),
            "views": numbers["views"], "likes": numbers["likes"],
            "comments": numbers["comments"], "shares": numbers["shares"],
            "engagement": sum(v or 0 for v in (numbers["likes"],
                                               numbers["comments"],
                                               numbers["shares"])),
            "cost": cost, "revenue": revenue,
            "currency": _text(payload, "currency", limit=10).upper(),
            "recordedAt": _iso(recorded),
            "postedAt": _iso(posted) if posted else None,
            "hour": moment.hour, "weekday": moment.weekday(),
            "timeBasis": "posted_at" if posted else "recorded_at",
        })
        _touch(row, info, ts)
        _audit(state, "metric.ingest", info, row["id"], "metric", ts)
        _save(data, state)
        return {"ok": True, "created": created, "duplicate": not created,
                "item": _public(row)}


def _latest_metrics(state, profile, platform=""):
    """أحدث لقطة لكل منشور حتى لا تتضاعف المشاهدات عبر التسجيلات."""
    latest = {}
    for row in _rows(state, "metrics", profile):
        if platform and row.get("platform") != platform:
            continue
        key = (row.get("platform"), row.get("postId"))
        stamp = _parse_time(row.get("recordedAt")) or 0
        if key not in latest or stamp >= latest[key][0]:
            latest[key] = (stamp, row)
    return [entry[1] for entry in latest.values()]


def _median(values):
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _post_view(row):
    views = row.get("views")
    engagement = row.get("engagement") or 0
    return {"id": row.get("id"), "platform": row.get("platform"),
            "accountId": row.get("accountId"), "postId": row.get("postId"),
            "title": row.get("title"), "contentType": row.get("contentType"),
            "views": views, "likes": row.get("likes"),
            "comments": row.get("comments"), "shares": row.get("shares"),
            "engagement": engagement,
            "engagementRate": (round(engagement / views, 4)
                               if views else None),
            "cost": row.get("cost"), "revenue": row.get("revenue"),
            "currency": row.get("currency"),
            "recordedAt": row.get("recordedAt")}


def analytics_summary(payload=None, actor=None, now=None):
    """مقارنات وتفسيرات من المقاييس فقط؛ السبب الحقيقي يبقى unknown."""
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    platform = _platform(_field(payload, "platform"))
    with _LOCK:
        _data, state = _load()
        posts = [_post_view(r) for r in _latest_metrics(state, profile,
                                                        platform)]
    posts.sort(key=lambda p: (p["views"] or 0, p["engagement"]),
               reverse=True)
    if not posts:
        return {"ok": True, "status": "unknown",
                "capability": "setup_required", "posts": [],
                "byPlatform": {}, "explanations": [],
                "message": "مفيش مقاييس مُبتلعة بعد؛ التحليل يحتاج بيانات من المنصات أو إدخالاً"}
    by_platform = {}
    for post in posts:
        bucket = by_platform.setdefault(post["platform"], {
            "posts": 0, "views": 0, "engagement": 0, "costKnown": 0,
            "revenueKnown": 0, "costPosts": 0, "revenuePosts": 0})
        bucket["posts"] += 1
        bucket["views"] += post["views"] or 0
        bucket["engagement"] += post["engagement"]
        if post["cost"] is not None:
            bucket["costKnown"] += post["cost"]
            bucket["costPosts"] += 1
        if post["revenue"] is not None:
            bucket["revenueKnown"] += post["revenue"]
            bucket["revenuePosts"] += 1
    for bucket in by_platform.values():
        bucket["avgViews"] = round(bucket["views"] / bucket["posts"], 1)
        bucket["avgEngagement"] = round(
            bucket["engagement"] / bucket["posts"], 1)
        bucket["engagementRate"] = (round(bucket["engagement"]
                                          / bucket["views"], 4)
                                    if bucket["views"] else None)
        bucket["roi"] = (round((bucket["revenueKnown"] - bucket["costKnown"])
                               / bucket["costKnown"], 4)
                         if bucket["costPosts"] and bucket["revenuePosts"]
                         and bucket["costKnown"] else None)
        bucket["roiStatus"] = "known" if bucket["roi"] is not None \
            else "unknown"
    views_list = [p["views"] or 0 for p in posts]
    median_views = _median(views_list)
    explanations = []
    top, bottom = posts[0], posts[-1]
    if len(posts) >= 2 and median_views:
        explanations.append({
            "code": "top_vs_median", "kind": "success_signal",
            "text": "أعلى منشور (%s) حقق %s مشاهدة، أي %.2f ضعف وسيط المنشورات (%s). ده وصف للأرقام، مش إثبات سبب."
                    % (top["title"] or top["postId"], top["views"] or 0,
                       (top["views"] or 0) / median_views, median_views),
            "basis": {"postId": top["postId"], "views": top["views"],
                      "medianViews": median_views}})
        explanations.append({
            "code": "bottom_vs_median", "kind": "failure_signal",
            "text": "أقل منشور (%s) حقق %s مشاهدة مقابل وسيط %s؛ سبب الضعف غير معروف من المقاييس وحدها."
                    % (bottom["title"] or bottom["postId"],
                       bottom["views"] or 0, median_views),
            "basis": {"postId": bottom["postId"], "views": bottom["views"],
                      "medianViews": median_views}})
    if len(by_platform) >= 2:
        ranked = sorted(by_platform.items(),
                        key=lambda kv: kv[1]["avgViews"], reverse=True)
        best, worst = ranked[0], ranked[-1]
        if worst[1]["avgViews"]:
            explanations.append({
                "code": "platform_avg_views", "kind": "comparison",
                "text": "متوسط مشاهدات %s (%s) أعلى %.2f مرة من %s (%s) في البيانات المتاحة."
                        % (best[0], best[1]["avgViews"],
                           best[1]["avgViews"] / worst[1]["avgViews"],
                           worst[0], worst[1]["avgViews"]),
                "basis": {"bestPlatform": best[0], "worstPlatform": worst[0]}})
    rated = [p for p in posts if p["engagementRate"] is not None]
    if len(rated) >= 2:
        best_rate = max(rated, key=lambda p: p["engagementRate"])
        explanations.append({
            "code": "best_engagement_rate", "kind": "success_signal",
            "text": "أعلى معدل تفاعل/مشاهدة عند %s: %.2f%% (%s تفاعل من %s مشاهدة)."
                    % (best_rate["title"] or best_rate["postId"],
                       best_rate["engagementRate"] * 100,
                       best_rate["engagement"], best_rate["views"]),
            "basis": {"postId": best_rate["postId"],
                      "engagementRate": best_rate["engagementRate"]}})
    if not explanations:
        explanations.append({
            "code": "insufficient_comparison", "kind": "unknown",
            "text": "منشور واحد أو بيانات بلا تباين؛ المقارنة والتفسير غير ممكنين بعد.",
            "basis": {"posts": len(posts)}})
    totals = {"posts": len(posts), "views": sum(views_list),
              "engagement": sum(p["engagement"] for p in posts),
              "medianViews": median_views,
              "avgViews": round(sum(views_list) / len(posts), 1)}
    return {"ok": True, "status": "known", "totals": totals,
            "byPlatform": by_platform, "posts": posts,
            "top": top, "bottom": bottom if len(posts) > 1 else None,
            "explanations": explanations,
            "causeStatus": "unknown",
            "message": "الأرقام من أحدث لقطة لكل منشور؛ الأسباب لا تُستنتج من المقاييس وحدها"}


def save_experiment(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    hypothesis = _text(payload, "hypothesis", limit=1000)
    if not hypothesis:
        return _err("invalid", "فرضية التجربة مطلوبة")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "experiments", _field(payload, "id"), profile)
        created = row is None
        if created:
            row = _new_row("ex", info, profile, ts)
            state["experiments"].append(row)
        permits = _bool(_field(payload, "platformPermits",
                               "platform_permits"),
                        row.get("platformPermits") or False)
        result = _sanitize(_field(payload, "result")) \
            if _field(payload, "result") is not None else row.get("result")
        status_value = _choice(_field(payload, "status"),
                               EXPERIMENT_STATUSES, row.get("status") or "draft")
        if not permits:
            status_value = "blocked"
        elif result not in (None, "", {}) and status_value == "draft":
            status_value = "completed"
        row.update({
            "hypothesis": hypothesis,
            "variant": _text(payload, "variant", limit=500),
            "metric": _text(payload, "metric", limit=200),
            "result": result, "platform": _platform(
                _field(payload, "platform")),
            "accountId": _text(payload, "accountId", "pageId", limit=160),
            "platformPermits": permits,
            "capability": "available" if permits else "api_limited",
            "status": status_value,
        })
        _touch(row, info, ts)
        _audit(state, "experiment.save", info, row["id"], "experiment", ts)
        _save(data, state)
        return {"ok": True, "created": created, "item": _public(row)}


def list_experiments(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "experiments", profile)
        platform = _platform(_field(payload, "platform"))
        status_wanted = _choice(_field(payload, "status"),
                                EXPERIMENT_STATUSES)
        rows = [r for r in rows
                if (not platform or r.get("platform") == platform)
                and (not status_wanted or r.get("status") == status_wanted)]
        rows.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def approve_experiment(payload=None, actor=None, now=None):
    """اعتماد تجربة حساس للأدمن، ومستحيل لو المنصة لا تسمح (api_limited)."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "experiments", _field(payload, "id"), profile)
        if row is None:
            return _err("not_found", "التجربة مش موجودة")
        if not row.get("platformPermits"):
            return _err("api_limited",
                        "المنصة لا تسمح بهذه التجربة حسب platformPermits؛ لا اعتماد",
                        capability="api_limited", item=_public(row))
        row["status"] = "running" if _bool(_field(payload, "start")) \
            else "approved"
        row["approvedBy"] = info["id"]
        row["approvedAt"] = _iso(ts)
        _touch(row, info, ts)
        _audit(state, "experiment.approve", info, row["id"], "experiment", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row)}


def hook_title_suggestions(payload=None, actor=None, now=None):
    """عناوين حتمية من الموضوع المُمرر وعناوين أعلى المنشورات فقط."""
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    topic = _text(payload, "topic", "title", limit=200)
    if not topic:
        return _err("invalid", "الموضوع مطلوب لاقتراح عناوين")
    platform = _platform(_field(payload, "platform"))
    with _LOCK:
        _data, state = _load()
        latest = _latest_metrics(state, profile, platform)
    titled = sorted((r for r in latest if r.get("title")),
                    key=lambda r: (r.get("views") or 0,
                                   r.get("engagement") or 0), reverse=True)
    source_titles = [{"title": r["title"], "views": r.get("views"),
                      "postId": r.get("postId")} for r in titled[:3]]
    if re.search(r"[؀-ۿ]", topic):
        templates = [
            "إزاي تبدأ %s خطوة بخطوة؟" % topic,
            "%s: أهم حاجة تعرفها قبل ما تبدأ" % topic,
            "غلطة شائعة في %s وإزاي تتجنبها" % topic,
            "%s في دقيقة: الخلاصة العملية" % topic,
            "جرّب %s بالطريقة دي وشوف الفرق" % topic,
        ]
    else:
        templates = [
            "How to start %s, step by step" % topic,
            "%s: what to know before you start" % topic,
            "A common %s mistake — and how to avoid it" % topic,
            "%s in one minute: the practical summary" % topic,
            "Try %s this way and see the difference" % topic,
        ]
    return {"ok": True, "topic": topic, "suggestions": templates,
            "basis": "topic_plus_top_titles" if source_titles else "topic_only",
            "sourceTitles": source_titles,
            "message": "قوالب حتمية من الموضوع%s؛ لا ادعاء أداء"
                       % (" وعناوين أعلى المنشورات" if source_titles else "")}


# ---------------------------------------------------------------------------
# معرفة العلامة لكل صفحة/حساب وفحص النص
# ---------------------------------------------------------------------------
def _brand_key(row):
    return (row.get("platform") or "",
            row.get("accountId") or row.get("pageId") or "")


def _normalize_products(value):
    products = []
    for entry in _as_list(value):
        if isinstance(entry, dict):
            price = _money(_field(entry, "price"))
            products.append({
                "name": _text(entry, "name", "title", limit=200),
                "price": price,
                "currency": _text(entry, "currency", limit=10).upper(),
                "approved": _bool(_field(entry, "approved")),
                "notes": _text(entry, "notes", "note", limit=500),
            })
        elif str(entry).strip():
            products.append({"name": _redact(str(entry).strip(), 200),
                             "price": None, "currency": "",
                             "approved": False, "notes": ""})
    return [p for p in products if p["name"]][:200]


def _normalize_faq(value):
    faq = []
    for entry in _as_list(value):
        if isinstance(entry, dict):
            question = _text(entry, "question", "q", limit=500)
            answer = _text(entry, "answer", "a", limit=2000)
            if question or answer:
                faq.append({"question": question, "answer": answer})
    return faq[:200]


def save_brand(payload=None, actor=None, now=None):
    """حفظ معرفة علامة؛ اعتمادها (وأسعارها) للأدمن، وحفظ المحرر مسودة."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    platform = _platform(_field(payload, "platform"))
    account_id = _text(payload, "accountId", limit=160)
    page_id = _text(payload, "pageId", limit=160)
    if not platform or not (account_id or page_id):
        return _err("invalid", "العلامة تحتاج منصة ومعرّف حساب أو صفحة")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "brands", _field(payload, "id", "brandId"),
                    profile)
        if row is None:
            wanted = (platform, account_id or page_id)
            row = next((r for r in _rows(state, "brands", profile)
                        if _brand_key(r) == wanted), None)
        created = row is None
        if created:
            row = _new_row("br", info, profile, ts)
            state["brands"].append(row)
        products = _normalize_products(_field(payload, "products")) \
            if _field(payload, "products") is not None \
            else row.get("products") or []
        prices = []
        for entry in _as_list(_field(payload, "prices")):
            number = _money(entry.get("price") if isinstance(entry, dict)
                            else entry)
            if number is not None and number not in prices:
                prices.append(number)
        if _field(payload, "prices") is None:
            prices = row.get("prices") or []
        wants_approved = _bool(_field(payload, "approved")) or \
            str(_field(payload, "approvalStatus") or "").lower() == "approved"
        if _is_admin(info) and wants_approved:
            approval = "approved"
        elif _is_admin(info) and created and not wants_approved:
            approval = "draft"
        elif _is_admin(info):
            approval = row.get("approvalStatus") or "draft"
            if str(_field(payload, "approvalStatus") or "").lower() == "draft":
                approval = "draft"
        else:
            # تعديل المحرر على علامة معتمدة يرجّعها لمراجعة الأدمن.
            approval = "pending_review" if row.get("approvalStatus") \
                == "approved" else "draft"
        if approval == "approved":
            for product in products:
                if product["price"] is not None:
                    product["approved"] = True
            row["approvedBy"] = info["id"]
            row["approvedAt"] = _iso(ts)
        row.update({
            "platform": platform, "accountId": account_id, "pageId": page_id,
            "name": _text(payload, "name", "pageName", limit=200)
                    or row.get("name") or "",
            "tone": _text(payload, "tone", limit=500),
            "products": products, "prices": prices,
            "faq": _normalize_faq(_field(payload, "faq", "faqs"))
                   if _field(payload, "faq", "faqs") is not None
                   else row.get("faq") or [],
            "approvedSources": _str_list(
                _field(payload, "approvedSources", "sources"), limit=100)
                if _field(payload, "approvedSources", "sources") is not None
                else row.get("approvedSources") or [],
            "bannedWords": _str_list(_field(payload, "bannedWords"))
                           if _field(payload, "bannedWords") is not None
                           else row.get("bannedWords") or [],
            "bannedClaims": _str_list(_field(payload, "bannedClaims"))
                            if _field(payload, "bannedClaims") is not None
                            else row.get("bannedClaims") or [],
            "approvalStatus": approval,
        })
        _touch(row, info, ts)
        _audit(state, "brand.save", info, row["id"], "brand", ts)
        _save(data, state)
        return {"ok": True, "created": created, "item": _public(row),
                "brand": _public(row)}


def list_brands(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "brands", profile)
        platform = _platform(_field(payload, "platform"))
        account_id = _text(payload, "accountId", "pageId", limit=160)
        rows = [r for r in rows
                if (not platform or r.get("platform") == platform)
                and (not account_id
                     or account_id in (r.get("accountId"), r.get("pageId")))]
        rows.sort(key=lambda r: (r.get("platform") or "",
                                 r.get("name") or ""))
        return {"ok": True, "items": _public_list(rows), "count": len(rows),
                "total": len(rows)}


def approve_brand(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "brands", _field(payload, "id", "brandId"),
                    profile)
        if row is None:
            return _err("not_found", "العلامة مش موجودة")
        row["approvalStatus"] = "approved"
        row["approvedBy"] = info["id"]
        row["approvedAt"] = _iso(ts)
        for product in row.get("products") or []:
            if product.get("price") is not None:
                product["approved"] = True
        _touch(row, info, ts)
        _audit(state, "brand.approve", info, row["id"], "brand", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "brand": _public(row)}


def _approved_prices(brand):
    if brand.get("approvalStatus") != "approved":
        return set()
    prices = {float(p) for p in brand.get("prices") or []
              if _num(p) is not None}
    for product in brand.get("products") or []:
        if product.get("approved") and _num(product.get("price")) is not None:
            prices.add(float(product["price"]))
    return prices


def _link_approved(link, sources):
    host = (urlparse(link).hostname or "").lower()
    for source in sources or []:
        raw = str(source).strip()
        if not raw:
            continue
        source_host = (urlparse(raw if "://" in raw else "//" + raw)
                       .hostname or "").lower()
        if source_host and (host == source_host
                            or host.endswith("." + source_host)):
            if "://" in raw and not link.lower().startswith(raw.lower()):
                continue
            return True
    return False


def check_text(payload=None, actor=None, now=None):
    """فحص نص ضد الممنوع والأسعار/الروابط غير المعتمدة لعلامة معيّنة."""
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    text = _text(payload, "text", "caption", "body", limit=8000)
    if not text:
        return _err("invalid", "النص المطلوب فحصه فاضي")
    with _LOCK:
        _data, state = _load()
        brand = _find(state, "brands", _field(payload, "brandId", "id"),
                      profile)
        if brand is None:
            platform = _platform(_field(payload, "platform"))
            account_id = _text(payload, "accountId", "pageId", limit=160)
            brand = next((r for r in _rows(state, "brands", profile)
                          if (not platform or r.get("platform") == platform)
                          and (not account_id or account_id in
                               (r.get("accountId"), r.get("pageId")))), None)
        if brand is None:
            return _err("brand_not_found",
                        "مفيش معرفة علامة للصفحة/الحساب ده؛ الفحص يحتاج إعدادها أولاً",
                        capability="setup_required", allowed=False,
                        verdict="setup_required", findings=[])
        brand = copy.deepcopy(brand)
    norm = _norm_text(text)
    findings = []
    for word in brand.get("bannedWords") or []:
        if _contains(norm, [word]):
            findings.append({"code": "banned_word", "value": word,
                             "message": "كلمة ممنوعة في العلامة: %s" % word})
    for claim in brand.get("bannedClaims") or []:
        if _contains(norm, [claim]):
            findings.append({"code": "banned_claim", "value": claim,
                             "message": "ادعاء ممنوع في العلامة: %s" % claim})
    approved_prices = _approved_prices(brand)
    for price in _extract_prices(text):
        if price not in approved_prices:
            findings.append({
                "code": "unapproved_price", "value": price,
                "message": "سعر %s غير موجود في الأسعار المعتمدة للعلامة"
                           % price})
    sources = brand.get("approvedSources") or []
    for link in _extract_links(text):
        if not _link_approved(link, sources):
            findings.append({
                "code": "unapproved_link", "value": link,
                "capability": "setup_required" if not sources else "blocked",
                "message": "رابط غير معتمد في مصادر العلامة: %s" % link})
    if brand.get("approvalStatus") != "approved":
        findings.append({
            "code": "brand_not_approved", "capability": "setup_required",
            "message": "معرفة العلامة لسه %s؛ الأسعار والروابط لا تُعد معتمدة"
                       % brand.get("approvalStatus")})
    blocking = [f for f in findings if f["code"] != "brand_not_approved"]
    allowed = not blocking and brand.get("approvalStatus") == "approved"
    return {"ok": True, "allowed": allowed,
            "verdict": "pass" if allowed else "blocked",
            "brandId": brand.get("id"),
            "approvalStatus": brand.get("approvalStatus"),
            "findings": findings}


# ---------------------------------------------------------------------------
# مكتبة الميديا الذكية
# ---------------------------------------------------------------------------
def _watermark_options(value, existing=None):
    options = dict(existing or {})
    if isinstance(value, dict):
        if _field(value, "enabled") is not None:
            options["enabled"] = _bool(_field(value, "enabled"))
        if _field(value, "text") is not None:
            options["text"] = _text(value, "text", limit=200)
        if _field(value, "position") is not None:
            options["position"] = _choice(
                _field(value, "position"),
                ("top_left", "top_right", "bottom_left", "bottom_right",
                 "center"), "bottom_right")
        opacity = _num(_field(value, "opacity"), None)
        if opacity is not None:
            options["opacity"] = max(0.0, min(1.0, opacity))
    options.setdefault("enabled", False)
    options.setdefault("text", "")
    options.setdefault("position", "bottom_right")
    options.setdefault("opacity", 0.7)
    return options


def _hash_workspace_file(path_value):
    """(hash, status, size, stored_path): البصمة لملف داخل المساحة فقط."""
    raw = str(path_value or "").strip()
    if not raw:
        return "", "no_path", None, ""
    workspace = os.path.realpath(store.workspace_folder())
    candidate = raw if os.path.isabs(raw) else os.path.join(workspace, raw)
    resolved = os.path.realpath(candidate)
    try:
        inside = os.path.commonpath([workspace, resolved]) == workspace
    except ValueError:
        inside = False
    if not inside:
        return "", "outside_workspace", None, _redact(raw, 1000)
    relative = os.path.relpath(resolved, workspace)
    if not os.path.isfile(resolved):
        return "", "file_not_found", None, relative
    digest = hashlib.sha256()
    size = 0
    with open(resolved, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), "computed", size, relative


def register_media(payload=None, actor=None, now=None):
    """تسجيل ميديا؛ تكرار البصمة يرجع الموجود ولا ينشئ نسخة ثانية."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    path_value = _field(payload, "path", "filePath")
    name = _text(payload, "name", "title", limit=300)
    if not name and path_value:
        name = os.path.basename(str(path_value))[:300]
    if not name and not path_value:
        return _err("invalid", "الميديا تحتاج اسماً أو مساراً")
    supplied_hash = str(_field(payload, "hash", "sha256") or "").strip().lower()
    if supplied_hash and not re.fullmatch(r"[0-9a-f]{64}", supplied_hash):
        return _err("invalid", "بصمة sha256 غير صالحة")
    computed, hash_status, size, stored_path = _hash_workspace_file(path_value)
    final_hash = computed or supplied_hash
    if computed and supplied_hash and computed != supplied_hash:
        hash_status = "computed_mismatch_supplied"
    elif not computed and supplied_hash:
        hash_status = "supplied"
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        rows = _rows(state, "media", profile)
        if final_hash:
            duplicate = next((r for r in rows
                              if r.get("hash") == final_hash), None)
            if duplicate is not None:
                return {"ok": True, "duplicate": True, "created": False,
                        "duplicateOf": duplicate["id"],
                        "item": _public(duplicate),
                        "message": "نفس بصمة الملف مسجلة أصلاً"}
        row = _find(state, "media", _field(payload, "id", "mediaId"), profile)
        if row is None and stored_path:
            row = next((r for r in rows if r.get("path") == stored_path),
                       None)
        created = row is None
        if created:
            row = _new_row("md", info, profile, ts)
            state["media"].append(row)
        ai_generated = _bool(_field(payload, "aiGenerated", "ai_generated"),
                             row.get("aiGenerated") or False)
        ai_label = _bool(_field(payload, "aiLabel", "ai_label"),
                         row.get("aiLabel") or False)
        rights = _text(payload, "rights", "license", limit=300)
        row.update({
            "name": name or row.get("name") or "",
            "path": stored_path or row.get("path") or "",
            "hash": final_hash or row.get("hash") or "",
            "hashStatus": hash_status if final_hash or path_value
                          else row.get("hashStatus") or "unknown",
            "sizeBytes": size if size is not None else row.get("sizeBytes"),
            "kind": _choice(_field(payload, "kind", "type"),
                            ("photo", "image", "video", "reel", "audio",
                             "other"), row.get("kind") or "other"),
            "owner": _text(payload, "owner", limit=200),
            "rights": rights,
            "rightsStatus": "known" if rights else "unknown",
            "aiGenerated": ai_generated, "aiLabel": ai_label,
            "aiLabelRequired": bool(ai_generated and not ai_label),
            "aiLabelStatus": ("setup_required" if ai_generated
                              and not ai_label else "ok"),
            "tags": _str_list(_field(payload, "tags"), lower=True)
                    if _field(payload, "tags") is not None
                    else row.get("tags") or [],
            "caption": _text(payload, "caption", limit=2000),
            "subtitles": _sanitize(_field(payload, "subtitles"))
                         if _field(payload, "subtitles") is not None
                         else row.get("subtitles"),
            "watermark": _watermark_options(
                _field(payload, "watermark"), row.get("watermark")),
        })
        _touch(row, info, ts)
        _audit(state, "media.register", info, row["id"], "media", ts)
        _save(data, state)
        return {"ok": True, "created": created, "duplicate": False,
                "item": _public(row)}


def list_media(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "media", profile)
        tag = _text(payload, "tag", limit=100).lower()
        query = _text(payload, "q", "search", "query", limit=200)
        kind = _choice(_field(payload, "kind", "type"),
                       ("photo", "image", "video", "reel", "audio", "other"))
        rows = [r for r in rows
                if (not tag or tag in (r.get("tags") or []))
                and (not kind or r.get("kind") == kind)
                and _search_match(r, query, ("name", "caption", "owner",
                                             "path"))]
        rows.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def crop_presets(payload=None, actor=None, now=None):
    """مقاسات قص حتمية؛ يقبل اسم منصة أو payload. التنفيذ نفسه roadmap."""
    if isinstance(payload, str):
        platform = _platform(payload)
    else:
        payload = payload if isinstance(payload, dict) else {}
        platform = _platform(_field(payload, "platform"))
    if actor is not None:
        _info, _profile, problem = _context(actor, "viewer")
        if problem:
            return problem
    presets = CROP_PRESETS.get(platform) or CROP_PRESETS["generic"]
    return {"ok": True, "platform": platform or "generic",
            "presets": copy.deepcopy(presets),
            "capability": "roadmap",
            "message": "مقاسات مقترحة فقط؛ قصّ الملف فعلياً لم يُبنَ هنا"}


def save_watermark_options(payload=None, actor=None, now=None):
    """تسجيل خيارات علامة مائية على عنصر ميديا (لا تنفيذ على الملف)."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "media", _field(payload, "id", "mediaId"),
                    profile)
        if row is None:
            return _err("not_found", "عنصر الميديا مش موجود")
        options = _field(payload, "watermark", "options")
        if not isinstance(options, dict):
            options = payload
        row["watermark"] = _watermark_options(options, row.get("watermark"))
        _touch(row, info, ts)
        _audit(state, "media.watermark", info, row["id"], "media", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "capability": "roadmap",
                "message": "اتسجلت الخيارات؛ تطبيقها على الملف خارطة طريق"}


# ---------------------------------------------------------------------------
# التنبيهات والصحة
# ---------------------------------------------------------------------------
def _upsert_alert(state, profile, info, ts, kind, severity, title, detail,
                  subject, basis=None):
    fingerprint = "%s:%s" % (kind, subject)
    existing = next((r for r in _rows(state, "alerts", profile)
                     if r.get("fingerprint") == fingerprint
                     and r.get("status") in ("open", "acknowledged")), None)
    if existing is not None:
        existing["severity"] = severity
        existing["title"] = title
        existing["detail"] = detail
        existing["basis"] = _sanitize(basis or {})
        existing["lastSeenAt"] = _iso(ts)
        existing["seenCount"] = (existing.get("seenCount") or 1) + 1
        _touch(existing, info, ts)
        return existing, False
    row = _new_row("al", info, profile, ts)
    row.update({"kind": kind, "severity": severity, "title": title,
                "detail": detail, "subject": str(subject)[:200],
                "fingerprint": fingerprint, "status": "open",
                "basis": _sanitize(basis or {}),
                "firstSeenAt": _iso(ts), "lastSeenAt": _iso(ts),
                "seenCount": 1})
    state["alerts"].append(row)
    return row, True


def _merge_alert_config(state, payload):
    """إعدادات تنبيه غير سرّية تُحفظ: حدود/ميزانيات/تواريخ انتهاء توكن."""
    config = state.setdefault("alertConfig", {})
    for key in ("viralViewsThreshold", "failedJobsThreshold",
                "tokenExpiryWarningDays", "budgetWarningRatio"):
        value = _num(_field(payload, key), None)
        if value is not None:
            config[key] = value
    budgets = _field(payload, "budgets", "budget")
    if budgets is not None:
        entries = budgets if isinstance(budgets, list) else [budgets]
        cleaned = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            limit = _money(_field(entry, "limit", "amount", "cap"))
            if limit is None or limit <= 0:
                continue
            cleaned.append({
                "provider": _text(entry, "provider", "tool", limit=120),
                "currency": _text(entry, "currency", limit=10).upper(),
                "limit": limit, "spent": _money(_field(entry, "spent")),
            })
        if cleaned:
            config["budgets"] = cleaned
    expiries = _field(payload, "tokenExpiries", "tokenExpiry")
    if expiries is not None:
        entries = expiries if isinstance(expiries, list) else [expiries]
        merged = {(e.get("platform"), e.get("accountId")): e
                  for e in config.get("tokenExpiries") or []
                  if isinstance(e, dict)}
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            platform = _platform(_field(entry, "platform"))
            account_id = _text(entry, "accountId", "pageId", limit=160)
            expires = _parse_time(_field(entry, "expiresAt", "expiryAt",
                                         "tokenExpiresAt"))
            if not platform:
                continue
            merged[(platform, account_id)] = {
                "platform": platform, "accountId": account_id,
                "expiresAt": _iso(expires) if expires else None}
        config["tokenExpiries"] = list(merged.values())[:100]
    return config


def evaluate_alerts(payload=None, actor=None, now=None):
    """تقييم تنبيهات من إشارات مُمررة + مخزنة؛ المجهول يُعلن لا يُخترع."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    checks = []
    raised = []
    with _LOCK:
        data, state = _load()
        config = _merge_alert_config(state, payload)

        def raise_alert(kind, severity, title, detail, subject, basis=None):
            row, created = _upsert_alert(state, profile, info, ts, kind,
                                         severity, title, detail, subject,
                                         basis)
            raised.append({"alert": _public(row), "created": created})
            return row

        # مهام فاشلة/مجهولة مخزنة + عدّ خارجي مُمرر إن وُجد.
        jobs = _rows(state, "jobs", profile)
        failed = [r for r in jobs if r.get("status") == "failed"]
        unknown = [r for r in jobs if r.get("status") == "unknown_outcome"]
        external_failed = _int(_field(payload, "failedJobs",
                                      "failedJobsCount"), None)
        threshold = _int(config.get("failedJobsThreshold"), 1) or 1
        total_failed = len(failed) + len(unknown) + (external_failed or 0)
        if total_failed >= threshold and total_failed > 0:
            raise_alert(
                "failed_jobs", "critical" if unknown else "warning",
                "مهام فاشلة أو مجهولة النتيجة",
                "%s مهمة فاشلة، %s مجهولة النتيجة%s"
                % (len(failed), len(unknown),
                   "، و%s خارجية مُبلّغة" % external_failed
                   if external_failed else ""),
                "queue", {"failed": len(failed), "unknown": len(unknown),
                          "externalFailed": external_failed,
                          "threshold": threshold})
            checks.append({"kind": "failed_jobs", "status": "alert",
                           "count": total_failed})
        else:
            checks.append({"kind": "failed_jobs", "status": "ok",
                           "count": total_failed})

        # ميزانيات: المنفق مُمرر أو من دفتر التكاليف بنفس العملة/المزود.
        budgets = config.get("budgets") or []
        if not budgets:
            checks.append({"kind": "budget", "status": "setup_required",
                           "detail": "مفيش ميزانية مُعدة"})
        warn_ratio = _num(config.get("budgetWarningRatio"), 0.8) or 0.8
        for budget in budgets:
            spent = budget.get("spent")
            basis_source = "supplied"
            if spent is None:
                spent = sum(r.get("amount") or 0
                            for r in _rows(state, "costs", profile)
                            if (not budget.get("currency")
                                or r.get("currency") == budget["currency"])
                            and (not budget.get("provider")
                                 or r.get("provider") == budget["provider"]))
                basis_source = "cost_ledger"
            ratio = spent / budget["limit"] if budget["limit"] else 0
            subject = "%s:%s" % (budget.get("provider") or "all",
                                 budget.get("currency") or "")
            if ratio >= 1:
                raise_alert("budget", "critical", "تجاوز الميزانية",
                            "المنفق %s من حد %s %s"
                            % (round(spent, 2), budget["limit"],
                               budget.get("currency") or ""),
                            subject, {"spent": round(spent, 2),
                                      "limit": budget["limit"],
                                      "ratio": round(ratio, 4),
                                      "source": basis_source})
                checks.append({"kind": "budget", "status": "alert",
                               "subject": subject, "ratio": round(ratio, 4)})
            elif ratio >= warn_ratio:
                raise_alert("budget", "warning", "اقتراب من حد الميزانية",
                            "المنفق %s من حد %s %s (%.0f%%)"
                            % (round(spent, 2), budget["limit"],
                               budget.get("currency") or "", ratio * 100),
                            subject, {"spent": round(spent, 2),
                                      "limit": budget["limit"],
                                      "ratio": round(ratio, 4),
                                      "source": basis_source})
                checks.append({"kind": "budget", "status": "alert",
                               "subject": subject, "ratio": round(ratio, 4)})
            else:
                checks.append({"kind": "budget", "status": "ok",
                               "subject": subject, "ratio": round(ratio, 4)})

        # انتهاء توكنات: تواريخ فقط، لا توكنات نفسها أبداً.
        expiries = config.get("tokenExpiries") or []
        if not expiries:
            checks.append({"kind": "token_expiry", "status": "setup_required",
                           "detail": "مفيش تواريخ انتهاء مُمررة"})
        warn_days = _num(config.get("tokenExpiryWarningDays"), 7) or 7
        for entry in expiries:
            expires = _parse_time(entry.get("expiresAt"))
            subject = "%s:%s" % (entry.get("platform"),
                                 entry.get("accountId") or "")
            if expires is None:
                checks.append({"kind": "token_expiry", "status": "unknown",
                               "subject": subject,
                               "detail": "تاريخ الانتهاء غير معروف"})
            elif expires <= ts:
                raise_alert("token_expiry", "critical", "توكن منتهي",
                            "انتهى ربط %s في %s"
                            % (entry.get("platform"), entry.get("expiresAt")),
                            subject, {"expiresAt": entry.get("expiresAt")})
                checks.append({"kind": "token_expiry", "status": "alert",
                               "subject": subject})
            elif expires - ts <= warn_days * 86400:
                raise_alert("token_expiry", "warning", "توكن قرب ينتهي",
                            "ربط %s ينتهي في %s"
                            % (entry.get("platform"), entry.get("expiresAt")),
                            subject, {"expiresAt": entry.get("expiresAt")})
                checks.append({"kind": "token_expiry", "status": "alert",
                               "subject": subject})
            else:
                checks.append({"kind": "token_expiry", "status": "ok",
                               "subject": subject})

        # صندوق حساس/سلبي غير مغلق.
        inbox = [r for r in _rows(state, "inbox", profile)
                 if r.get("status") not in INBOX_CLOSED]
        escalated = [r for r in inbox if r.get("escalated")]
        negative = [r for r in inbox if r.get("negative")
                    and not r.get("escalated")]
        if escalated:
            raise_alert("sensitive_inbox", "critical",
                        "عناصر صندوق حساسة/مُصعّدة",
                        "%s عنصر مُصعّد لسه مفتوح" % len(escalated),
                        "inbox", {"count": len(escalated),
                                  "itemIds": [r["id"] for r in escalated[:20]]})
            checks.append({"kind": "sensitive_inbox", "status": "alert",
                           "count": len(escalated)})
        else:
            checks.append({"kind": "sensitive_inbox", "status": "ok",
                           "count": 0})
        if negative:
            raise_alert("negative_inbox", "warning",
                        "عناصر صندوق سلبية",
                        "%s عنصر سلبي لسه مفتوح" % len(negative),
                        "inbox", {"count": len(negative)})
            checks.append({"kind": "negative_inbox", "status": "alert",
                           "count": len(negative)})
        else:
            checks.append({"kind": "negative_inbox", "status": "ok",
                           "count": 0})

        # انتشار فيروسي: بعتبة مُعدة/مُمررة فقط.
        viral_threshold = _num(config.get("viralViewsThreshold"), None)
        if viral_threshold is None:
            checks.append({"kind": "viral_spike", "status": "setup_required",
                           "detail": "مفيش عتبة انتشار مُعدة"})
        else:
            spikes = [r for r in _latest_metrics(state, profile)
                      if (r.get("views") or 0) >= viral_threshold]
            for metric in spikes:
                raise_alert(
                    "viral_spike", "warning", "انتشار مرتفع لمنشور",
                    "منشور %s على %s وصل %s مشاهدة (العتبة %s)"
                    % (metric.get("postId"), metric.get("platform"),
                       metric.get("views"), viral_threshold),
                    "%s:%s" % (metric.get("platform"),
                               metric.get("postId")),
                    {"views": metric.get("views"),
                     "threshold": viral_threshold,
                     "title": metric.get("title")})
            checks.append({"kind": "viral_spike",
                           "status": "alert" if spikes else "ok",
                           "count": len(spikes)})

        # نقص مهام الأسبوع مقابل أهداف الحملات.
        weekly = _weekly_summary(state, profile, ts)
        shortfalls = [c for c in weekly["campaigns"]
                      if isinstance(c.get("shortfall"), int)
                      and c["shortfall"] > 0]
        if not any(isinstance(c.get("weeklyTarget"), int)
                   for c in weekly["campaigns"]):
            checks.append({"kind": "weekly_shortfall",
                           "status": "setup_required",
                           "detail": "مفيش هدف أسبوعي لحملة نشطة"})
        elif shortfalls:
            for campaign in shortfalls:
                raise_alert(
                    "weekly_shortfall", "warning", "نقص مهام الأسبوع",
                    "حملة %s: باقي %s من هدف %s هذا الأسبوع"
                    % (campaign["name"], campaign["shortfall"],
                       campaign["weeklyTarget"]),
                    campaign["campaignId"],
                    {"shortfall": campaign["shortfall"],
                     "weeklyTarget": campaign["weeklyTarget"],
                     "done": campaign["done"],
                     "scheduled": campaign["scheduled"]})
            checks.append({"kind": "weekly_shortfall", "status": "alert",
                           "count": len(shortfalls)})
        else:
            checks.append({"kind": "weekly_shortfall", "status": "ok",
                           "count": 0})

        _audit(state, "alerts.evaluate", info, "", "alert", ts)
        _save(data, state)
        open_alerts = [r for r in _rows(state, "alerts", profile)
                       if r.get("status") == "open"]
        return {"ok": True, "checks": checks,
                "raised": raised,
                "createdCount": sum(1 for r in raised if r["created"]),
                "openCount": len(open_alerts),
                "alerts": _public_list(sorted(
                    open_alerts, key=lambda r: r.get("lastSeenAt") or "",
                    reverse=True))}


def list_alerts(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "alerts", profile)
        status_wanted = _choice(_field(payload, "status"), ALERT_STATUSES)
        severity = _choice(_field(payload, "severity"),
                           ("info", "warning", "critical"))
        kind = _text(payload, "kind", limit=60)
        rows = [r for r in rows
                if (not status_wanted or r.get("status") == status_wanted)
                and (not severity or r.get("severity") == severity)
                and (not kind or r.get("kind") == kind)]
        rows.sort(key=lambda r: r.get("lastSeenAt") or "", reverse=True)
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def ack_alert(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "alerts", _field(payload, "id", "alertId"),
                    profile)
        if row is None:
            return _err("not_found", "التنبيه مش موجود")
        if row.get("status") == "open":
            row["status"] = "acknowledged"
            row["acknowledgedBy"] = info["id"]
            row["acknowledgedAt"] = _iso(ts)
        _touch(row, info, ts)
        _audit(state, "alert.ack", info, row["id"], "alert", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row)}


def resolve_alert(payload=None, actor=None, now=None):
    """حلّ تنبيه نهائياً للأدمن؛ الإقرار ack للمحرر."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "alerts", _field(payload, "id", "alertId"),
                    profile)
        if row is None:
            return _err("not_found", "التنبيه مش موجود")
        row["status"] = "resolved"
        row["resolvedBy"] = info["id"]
        row["resolvedAt"] = _iso(ts)
        _touch(row, info, ts)
        _audit(state, "alert.resolve", info, row["id"], "alert", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row)}


# ---------------------------------------------------------------------------
# CRM خفيف
# ---------------------------------------------------------------------------
def _lead_price(payload, info, existing=None):
    """السعر يظهر فقط لو مُمرر ومعتمد من أدمن؛ غير كده null/pending."""
    existing = existing or {}
    supplied = _money(_field(payload, "price"))
    approved_flag = _bool(_field(payload, "priceApproved", "approved"))
    currency = _text(payload, "currency", limit=10).upper() \
        or existing.get("currency") or ""
    if supplied is None:
        return {"price": existing.get("price"),
                "pendingPrice": existing.get("pendingPrice"),
                "priceApproved": bool(existing.get("priceApproved")),
                "priceStatus": existing.get("priceStatus") or "unknown",
                "currency": currency}
    if supplied < 0:
        return None
    if approved_flag and _is_admin(info):
        return {"price": supplied, "pendingPrice": None,
                "priceApproved": True, "priceStatus": "approved",
                "currency": currency}
    return {"price": None, "pendingPrice": supplied,
            "priceApproved": False,
            "priceStatus": "pending_admin_approval" if approved_flag
                           else "unknown",
            "currency": currency}


def save_lead(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    customer = _field(payload, "customer", "customerName", "name")
    if isinstance(customer, dict):
        customer_row = {"name": _text(customer, "name", limit=200),
                        "contact": _text(customer, "contact", "phone",
                                         "email", limit=200)}
    else:
        customer_row = {"name": _redact(str(customer or "").strip(), 200),
                        "contact": _text(payload, "contact", "phone",
                                         "email", limit=200)}
    if not customer_row["name"]:
        return _err("invalid", "اسم العميل مطلوب")
    status_value = _choice(_field(payload, "status"), LEAD_STATUSES, "new")
    if _field(payload, "status") is not None \
            and _choice(_field(payload, "status"), LEAD_STATUSES) == "":
        return _err("invalid", "حالة العميل غير معروفة")
    follow_up = _parse_time(_field(payload, "followUpAt", "follow_up_at"))
    if _field(payload, "followUpAt", "follow_up_at") is not None \
            and follow_up is None:
        return _err("invalid", "موعد المتابعة غير مفهوم")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "leads", _field(payload, "id", "leadId"), profile)
        created = row is None
        price = _lead_price(payload, info, row)
        if price is None:
            return _err("invalid", "السعر لا يكون سالباً")
        if created:
            row = _new_row("ld", info, profile, ts)
            state["leads"].append(row)
        row.update({
            "customer": customer_row,
            "source": _text(payload, "source", "platform", limit=120),
            "request": _text(payload, "request", "product", "need",
                             limit=1000),
            "product": _text(payload, "product", limit=300),
            "status": status_value,
            "followUpAt": _iso(follow_up) if follow_up
                          else row.get("followUpAt"),
            "notes": _text(payload, "notes", "note", limit=2000),
            "assignedTo": _text(payload, "assignedTo", limit=160),
        })
        row.update(price)
        _touch(row, info, ts)
        _audit(state, "lead.save", info, row["id"], "lead", ts)
        _save(data, state)
        return {"ok": True, "created": created, "item": _public(row),
                "lead": _public(row)}


def list_leads(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "leads", profile)
        status_wanted = _choice(_field(payload, "status"), LEAD_STATUSES)
        source = _text(payload, "source", limit=120)
        query = _norm_text(_text(payload, "q", "search", limit=200))
        rows = [r for r in rows
                if (not status_wanted or r.get("status") == status_wanted)
                and (not source or r.get("source") == source)
                and (not query or query in _norm_text(
                    "%s %s %s" % ((r.get("customer") or {}).get("name"),
                                  r.get("request"), r.get("product"))))]
        rows.sort(key=lambda r: (_parse_time(r.get("followUpAt")) is None,
                                 _parse_time(r.get("followUpAt")) or 0,
                                 r.get("createdAt") or ""))
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


def update_lead(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "leads", _field(payload, "id", "leadId"), profile)
        if row is None:
            return _err("not_found", "العميل مش موجود")
        if _field(payload, "status") is not None:
            status_value = _choice(_field(payload, "status"), LEAD_STATUSES)
            if not status_value:
                return _err("invalid", "حالة العميل غير معروفة")
            row["status"] = status_value
            row["statusChangedAt"] = _iso(ts)
        if _field(payload, "followUpAt") is not None:
            follow_up = _parse_time(_field(payload, "followUpAt"))
            if follow_up is None:
                return _err("invalid", "موعد المتابعة غير مفهوم")
            row["followUpAt"] = _iso(follow_up)
        for field_name, keys, limit in (
                ("notes", ("notes", "note"), 2000),
                ("request", ("request",), 1000),
                ("product", ("product",), 300),
                ("assignedTo", ("assignedTo",), 160),
                ("source", ("source",), 120)):
            if _field(payload, *keys) is not None:
                row[field_name] = _text(payload, *keys, limit=limit)
        if _field(payload, "price") is not None:
            price = _lead_price(payload, info, row)
            if price is None:
                return _err("invalid", "السعر لا يكون سالباً")
            row.update(price)
        _touch(row, info, ts)
        _audit(state, "lead.update", info, row["id"], "lead", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "lead": _public(row)}


def approve_lead_price(payload=None, actor=None, now=None):
    """اعتماد سعر عميل حساس للأدمن؛ من غير سعر مُمرر/معلّق: unknown."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "leads", _field(payload, "id", "leadId"), profile)
        if row is None:
            return _err("not_found", "العميل مش موجود")
        price = _money(_field(payload, "price"))
        if price is None:
            price = row.get("pendingPrice")
        if price is None:
            return _err("price_unknown",
                        "مفيش سعر مُمرر أو معلّق لاعتماده؛ مش هنخترع سعر",
                        item=_public(row))
        if price < 0:
            return _err("invalid", "السعر لا يكون سالباً")
        row.update({"price": price, "pendingPrice": None,
                    "priceApproved": True, "priceStatus": "approved",
                    "currency": _text(payload, "currency", limit=10).upper()
                                or row.get("currency") or "",
                    "priceApprovedBy": info["id"],
                    "priceApprovedAt": _iso(ts)})
        _touch(row, info, ts)
        _audit(state, "lead.price_approve", info, row["id"], "lead", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "lead": _public(row)}


# ---------------------------------------------------------------------------
# التكاليف والأرباح
# ---------------------------------------------------------------------------
def _record_money(payload, actor, now, kind):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    amount = _money(_field(payload, "amount"))
    credits = _num(_field(payload, "credits"), None)
    if amount is None and credits is None:
        return _err("invalid", "التسجيل يحتاج مبلغاً أو كريديت")
    if (amount is not None and amount < 0) \
            or (credits is not None and credits < 0):
        return _err("invalid", "المبلغ/الكريديت لا يكون سالباً")
    ts = _now_ts(now, payload)
    recorded = _parse_time(_field(payload, "recordedAt", "at")) or ts
    list_name = "costs" if kind == "cost" else "earnings"
    with _LOCK:
        data, state = _load()
        row = _new_row("co" if kind == "cost" else "er", info, profile, ts)
        row.update({
            "kind": kind,
            "provider": _text(payload, "provider", limit=120),
            "tool": _text(payload, "tool", limit=120),
            "source": _text(payload, "source", limit=200),
            "amount": amount,
            "currency": _text(payload, "currency", limit=10).upper(),
            "credits": credits,
            "recordedAt": _iso(recorded),
            "note": _text(payload, "note", "notes", limit=1000),
        })
        state[list_name].append(row)
        _audit(state, kind + ".record", info, row["id"], kind, ts)
        _save(data, state)
        return {"ok": True, "created": True, "item": _public(row)}


def record_cost(payload=None, actor=None, now=None):
    return _record_money(payload, actor, now, "cost")


def record_earning(payload=None, actor=None, now=None):
    return _record_money(payload, actor, now, "earning")


def costs_summary(payload=None, actor=None, now=None):
    """إجماليات بلا جمع عملات مختلفة؛ ROI فقط لو التكلفة والعائد معروفان."""
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        costs = _rows(state, "costs", profile)
        earnings = _rows(state, "earnings", profile)
    by_provider = {}
    for row in costs:
        key = row.get("provider") or row.get("tool") or "unknown"
        bucket = by_provider.setdefault(key, {"amounts": {}, "credits": 0,
                                              "records": 0})
        bucket["records"] += 1
        if row.get("amount") is not None:
            currency = row.get("currency") or "unknown"
            bucket["amounts"][currency] = round(
                bucket["amounts"].get(currency, 0) + row["amount"], 2)
        if row.get("credits") is not None:
            bucket["credits"] = round(bucket["credits"] + row["credits"], 2)
    by_currency = {}
    for row in costs:
        if row.get("amount") is None:
            continue
        currency = row.get("currency") or "unknown"
        bucket = by_currency.setdefault(currency, {"cost": 0, "revenue": 0,
                                                   "costRecords": 0,
                                                   "revenueRecords": 0})
        bucket["cost"] = round(bucket["cost"] + row["amount"], 2)
        bucket["costRecords"] += 1
    for row in earnings:
        if row.get("amount") is None:
            continue
        currency = row.get("currency") or "unknown"
        bucket = by_currency.setdefault(currency, {"cost": 0, "revenue": 0,
                                                   "costRecords": 0,
                                                   "revenueRecords": 0})
        bucket["revenue"] = round(bucket["revenue"] + row["amount"], 2)
        bucket["revenueRecords"] += 1
    for bucket in by_currency.values():
        known = bucket["costRecords"] and bucket["revenueRecords"] \
            and bucket["cost"] > 0
        bucket["net"] = round(bucket["revenue"] - bucket["cost"], 2) \
            if bucket["costRecords"] and bucket["revenueRecords"] else None
        bucket["roi"] = round((bucket["revenue"] - bucket["cost"])
                              / bucket["cost"], 4) if known else None
        bucket["roiStatus"] = "known" if known else "unknown"
    single = next(iter(by_currency.values())) if len(by_currency) == 1 \
        else None
    return {"ok": True, "byProvider": by_provider,
            "byCurrency": by_currency,
            "creditsTotal": round(sum(r.get("credits") or 0 for r in costs),
                                  2),
            "costRecords": len(costs), "earningRecords": len(earnings),
            "roi": single["roi"] if single else None,
            "roiStatus": single["roiStatus"] if single else "unknown",
            "message": "ROI يظهر فقط لو التكلفة والعائد معروفان بنفس العملة"}


# ---------------------------------------------------------------------------
# طابور خلفي/أوفلاين
# ---------------------------------------------------------------------------
def queue_status(payload=None, actor=None, now=None):
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        jobs = _rows(state, "jobs", profile)
        return {"ok": True,
                "control": _public(state.get("queueControl") or {}),
                "counts": {name: sum(1 for r in jobs
                                      if r.get("status") == name)
                           for name in JOB_STATUSES},
                "total": len(jobs),
                "capability": "setup_required",
                "message": "الطابور محلي دائم؛ المشغّل الخلفي يربطه المنسّق"}


def enqueue_job(payload=None, actor=None, now=None):
    """إضافة مهمة بمفتاح idempotency؛ مفتاح القتل يمنع الإضافة والتنفيذ."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    kind = _text(payload, "kind", "type", limit=80)
    if not kind:
        return _err("invalid", "نوع المهمة مطلوب")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        control = state.get("queueControl") or {}
        if control.get("killSwitch"):
            return _err("kill_switch_active",
                        "مفتاح قتل الطابور مفعّل؛ لا مهام جديدة")
        key = _text(payload, "idempotencyKey", "idempotency_key", limit=200)
        if key:
            existing = next((r for r in _rows(state, "jobs", profile)
                             if r.get("idempotencyKey") == key
                             and r.get("status") != "cancelled"), None)
            if existing is not None:
                return {"ok": True, "duplicate": True, "created": False,
                        "item": _public(existing), "job": _public(existing)}
        available = _parse_time(_field(payload, "availableAt", "runAt")) or ts
        max_attempts = _int(_field(payload, "maxAttempts"), 3) or 3
        row = _new_row("jb", info, profile, ts)
        row.update({
            "kind": kind,
            "payload": _sanitize(_field(payload, "payload") or {}),
            "idempotencyKey": key,
            "status": "queued", "attempts": 0,
            "maxAttempts": max(1, min(max_attempts, 10)),
            "availableAt": _iso(available), "nextRetryAt": None,
            "claimedBy": "", "claimedAt": None, "result": None,
            "error": "", "failureKind": "", "retryable": True,
        })
        state["jobs"].append(row)
        _audit(state, "job.enqueue", info, row["id"], "job", ts)
        _save(data, state)
        return {"ok": True, "created": True, "duplicate": False,
                "item": _public(row), "job": _public(row),
                "paused": bool(control.get("paused"))}


def list_jobs(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = _rows(state, "jobs", profile)
        status_wanted = _choice(_field(payload, "status"), JOB_STATUSES)
        kind = _text(payload, "kind", limit=80)
        rows = [r for r in rows
                if (not status_wanted or r.get("status") == status_wanted)
                and (not kind or r.get("kind") == kind)]
        rows.sort(key=lambda r: r.get("createdAt") or "")
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total,
                "control": _public(state.get("queueControl") or {})}


def claim_job(payload=None, actor=None, now=None):
    """سحب مهمة جاهزة (أو محددة) للتنفيذ؛ الإيقاف/القتل يمنعان السحب."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        control = state.get("queueControl") or {}
        if control.get("killSwitch"):
            return _err("kill_switch_active", "مفتاح قتل الطابور مفعّل")
        if control.get("paused"):
            return _err("queue_paused", "الطابور موقوف مؤقتاً")
        wanted = _field(payload, "id", "jobId")
        if wanted:
            row = _find(state, "jobs", wanted, profile)
            if row is None:
                return _err("not_found", "المهمة مش موجودة")
            if row.get("status") != "queued":
                return _err("not_claimable",
                            "المهمة حالتها %s ولا تُسحب" % row.get("status"),
                            item=_public(row))
            if (_parse_time(row.get("availableAt")) or 0) > ts:
                return _err("not_ready", "المهمة لسه في انتظار موعدها/إعادة محاولتها",
                            item=_public(row))
        else:
            ready = [r for r in _rows(state, "jobs", profile)
                     if r.get("status") == "queued"
                     and (_parse_time(r.get("availableAt")) or 0) <= ts]
            ready.sort(key=lambda r: r.get("createdAt") or "")
            if not ready:
                return {"ok": True, "item": None, "job": None,
                        "message": "مفيش مهام جاهزة"}
            row = ready[0]
        row["status"] = "running"
        row["attempts"] = (row.get("attempts") or 0) + 1
        row["claimedBy"] = _text(payload, "workerId", limit=120) or info["id"]
        row["claimedAt"] = _iso(ts)
        _touch(row, info, ts)
        _audit(state, "job.claim", info, row["id"], "job", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "job": _public(row)}


def complete_job(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "jobs", _field(payload, "id", "jobId"), profile)
        if row is None:
            return _err("not_found", "المهمة مش موجودة")
        if row.get("status") == "completed":
            return {"ok": True, "duplicate": True, "item": _public(row),
                    "job": _public(row)}
        if row.get("status") == "unknown_outcome" and not _is_admin(info):
            return _err("forbidden",
                        "إغلاق نتيجة مجهولة يحتاج أدمن عبر resolve_unknown_job")
        if row.get("status") not in ("running", "unknown_outcome"):
            return _err("invalid_state",
                        "المهمة حالتها %s ولا تُكمل" % row.get("status"))
        row["status"] = "completed"
        row["result"] = _sanitize(_field(payload, "result"))
        row["completedAt"] = _iso(ts)
        row["retryable"] = False
        _touch(row, info, ts)
        _audit(state, "job.complete", info, row["id"], "job", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "job": _public(row)}


def fail_job(payload=None, actor=None, now=None):
    """فشل مهمة: العابر يُعاد بتراجع أسي، والمجهول لا يُعاد أبداً تلقائياً."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "jobs", _field(payload, "id", "jobId"), profile)
        if row is None:
            return _err("not_found", "المهمة مش موجودة")
        if row.get("status") == "unknown_outcome":
            return {"ok": True, "duplicate": True, "item": _public(row),
                    "job": _public(row),
                    "message": "النتيجة مجهولة أصلاً ولا تُعاد تلقائياً"}
        if row.get("status") != "running":
            return _err("invalid_state",
                        "المهمة حالتها %s ولا تُفشل" % row.get("status"))
        failure_kind = _choice(
            _field(payload, "failureKind", "kind", "errorKind"),
            tuple(TRANSIENT_FAILURES | UNKNOWN_FAILURES
                  | {"permanent", "validation", "forbidden", "not_found"}),
            "permanent")
        outcome_unknown = _bool(_field(payload, "outcomeUnknown",
                                       "unknownOutcome")) \
            or failure_kind in UNKNOWN_FAILURES
        row["failureKind"] = failure_kind
        row["error"] = _text(payload, "error", "message", limit=1000)
        row["failedAt"] = _iso(ts)
        if outcome_unknown:
            row["status"] = "unknown_outcome"
            row["retryable"] = False
            row["nextRetryAt"] = None
        elif failure_kind in TRANSIENT_FAILURES \
                and (row.get("attempts") or 0) < (row.get("maxAttempts") or 3):
            backoff = min(3600, 30 * (2 ** max(0, (row.get("attempts") or 1)
                                                - 1)))
            row["status"] = "queued"
            row["retryable"] = True
            row["backoffSeconds"] = backoff
            row["availableAt"] = _iso(ts + backoff)
            row["nextRetryAt"] = row["availableAt"]
            row["claimedBy"] = ""
            row["claimedAt"] = None
        else:
            row["status"] = "failed"
            row["retryable"] = False
            row["nextRetryAt"] = None
        _touch(row, info, ts)
        _audit(state, "job.fail", info, row["id"], "job", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "job": _public(row)}


def resolve_unknown_job(payload=None, actor=None, now=None):
    """قرار أدمن صريح لنتيجة مجهولة: completed/failed/requeue."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    resolution = _choice(_field(payload, "resolution", "outcome"),
                         ("completed", "failed", "requeue", "queued"))
    if not resolution:
        return _err("invalid", "الحل لازم يكون completed/failed/requeue")
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, "jobs", _field(payload, "id", "jobId"), profile)
        if row is None:
            return _err("not_found", "المهمة مش موجودة")
        if row.get("status") != "unknown_outcome":
            return _err("invalid_state", "المهمة مش مجهولة النتيجة")
        if resolution in ("requeue", "queued"):
            row["status"] = "queued"
            row["availableAt"] = _iso(ts)
            row["nextRetryAt"] = None
            row["retryable"] = True
            row["claimedBy"] = ""
            row["claimedAt"] = None
        else:
            row["status"] = resolution
            row["retryable"] = False
            if resolution == "completed":
                row["result"] = _sanitize(_field(payload, "result"))
                row["completedAt"] = _iso(ts)
        row["resolvedBy"] = info["id"]
        row["resolvedAt"] = _iso(ts)
        _touch(row, info, ts)
        _audit(state, "job.resolve_unknown", info, row["id"], "job", ts)
        _save(data, state)
        return {"ok": True, "item": _public(row), "job": _public(row)}


def _queue_control(payload, actor, now, action):
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        control = state.setdefault("queueControl",
                                   {"paused": False, "killSwitch": False})
        if action == "pause":
            control["paused"] = True
        elif action == "resume":
            control["paused"] = False
        elif action == "kill":
            control["killSwitch"] = _bool(
                _field(payload, "enabled", "killSwitch", "value"), True)
        control["reason"] = _text(payload, "reason", limit=500)
        control["updatedBy"] = info["id"]
        control["updatedAt"] = _iso(ts)
        control["profileId"] = profile
        _audit(state, "queue." + action, info, "", "job", ts)
        _save(data, state)
        return {"ok": True, "control": _public(control)}


def pause_queue(payload=None, actor=None, now=None):
    return _queue_control(payload, actor, now, "pause")


def resume_queue(payload=None, actor=None, now=None):
    return _queue_control(payload, actor, now, "resume")


def set_kill_switch(payload=None, actor=None, now=None):
    return _queue_control(payload, actor, now, "kill")


# ---------------------------------------------------------------------------
# حذف (أدمن) ونقطة ربط المنسّق
# ---------------------------------------------------------------------------
def delete_item(payload=None, actor=None, now=None):
    """حذف عام بنوع: {kind, id}. للأدمن/المالك فقط."""
    payload = payload if isinstance(payload, dict) else {}
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    kind = str(_field(payload, "kind", "module", "type") or "").strip().lower()
    list_name = _DELETE_KINDS.get(kind)
    if not list_name:
        return _err("invalid", "نوع الحذف غير معروف",
                    kinds=sorted(_DELETE_KINDS))
    ts = _now_ts(now, payload)
    with _LOCK:
        data, state = _load()
        row = _find(state, list_name, _field(payload, "id", "itemId"),
                    profile)
        if row is None:
            return _err("not_found", "العنصر مش موجود في مساحة العمل دي")
        state[list_name] = [r for r in state[list_name]
                            if r.get("id") != row["id"]]
        _audit(state, "item.delete", info, row["id"], kind, ts)
        _save(data, state)
        return {"ok": True, "deleted": True, "kind": kind,
                "id": row["id"]}


def _delete_kind(kind):
    def handler(payload=None, actor=None, now=None):
        payload = dict(payload) if isinstance(payload, dict) else {}
        payload.setdefault("kind", kind)
        return delete_item(payload, actor=actor, now=now)
    return handler


delete_inbox_item = _delete_kind("inbox")
delete_campaign = _delete_kind("campaign")
delete_calendar_item = _delete_kind("calendar_item")
delete_experiment = _delete_kind("experiment")
delete_brand = _delete_kind("brand")
delete_media = _delete_kind("media")
delete_lead = _delete_kind("lead")
delete_job = _delete_kind("job")


def audit_log(payload=None, actor=None, now=None):
    payload = payload if isinstance(payload, dict) else {}
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        _data, state = _load()
        rows = [r for r in state.get("audit", [])
                if str(r.get("profileId") or "") in ("", profile)]
        rows.sort(key=lambda r: r.get("at") or "", reverse=True)
        page, total = _page(payload, rows)
        return {"ok": True, "items": _public_list(page), "count": len(page),
                "total": total}


# قائمة بيضاء للمنسّق: الاسم -> الدالة. actor يمر منفصلاً دائماً.
API_FUNCTIONS = {
    "status": status,
    "ingest_item": ingest_item, "list_inbox": list_inbox,
    "update_item": update_item,
    "save_campaign": save_campaign, "list_campaigns": list_campaigns,
    "save_calendar_item": save_calendar_item,
    "list_calendar": list_calendar, "weekly_tasks": weekly_tasks,
    "best_time_suggestions": best_time_suggestions,
    "ingest_metric": ingest_metric, "analytics_summary": analytics_summary,
    "save_experiment": save_experiment,
    "list_experiments": list_experiments,
    "approve_experiment": approve_experiment,
    "hook_title_suggestions": hook_title_suggestions,
    "save_brand": save_brand, "list_brands": list_brands,
    "approve_brand": approve_brand, "check_text": check_text,
    "register_media": register_media, "list_media": list_media,
    "crop_presets": crop_presets,
    "save_watermark_options": save_watermark_options,
    "evaluate_alerts": evaluate_alerts, "list_alerts": list_alerts,
    "ack_alert": ack_alert, "resolve_alert": resolve_alert,
    "save_lead": save_lead, "list_leads": list_leads,
    "update_lead": update_lead, "approve_lead_price": approve_lead_price,
    "record_cost": record_cost, "record_earning": record_earning,
    "costs_summary": costs_summary,
    "queue_status": queue_status, "enqueue_job": enqueue_job,
    "list_jobs": list_jobs, "claim_job": claim_job,
    "complete_job": complete_job, "fail_job": fail_job,
    "resolve_unknown_job": resolve_unknown_job,
    "pause_queue": pause_queue, "resume_queue": resume_queue,
    "set_kill_switch": set_kill_switch,
    "delete_item": delete_item, "audit_log": audit_log,
}


def dispatch(name, payload=None, actor=None, now=None):
    handler = API_FUNCTIONS.get(str(name or "").strip())
    if handler is None:
        return _err("unknown_function", "دالة وحدات غير معروفة",
                    functions=sorted(API_FUNCTIONS))
    return handler(payload, actor=actor, now=now)
