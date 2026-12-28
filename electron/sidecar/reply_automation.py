"""أتمتة ردود التعليقات والرسائل القابلة للاختيار داخل Social Counter.

المبدأ الحاكم (اختيار محمد): وضع الرد «حسب الصفحة ونوع الرسالة».
كل مصدر (منصة/حساب/صفحة/مجموعة/قناة/صندوق) وكل نوع
(comment|message) له وضع مستقل off|draft|auto داخل القواعد المعتمدة:

- تعليقات الصفحات: auto فقط داخل قاعدة معتمدة مطابقة ومن غير تصعيد.
- رسائل الصفحات: auto فقط لو فيه FAQ/نية معتمدة مطابقة، وغير كده draft
  (إلا لو الأدمن اختار auto صراحةً لهذا المصدر/النوع).
- واتساب/ماسنجر الشخصي: draft/يدوي دائماً، حتى لو القاعدة auto.
- التصعيد (حساس/غاضب/شكوى/قانوني/طبي/مالي/تفاوض سعر/حقائق مجهولة/
  بيانات خاصة/مواضيع ممنوعة) يلغي auto دائماً.

لا تنفيذ فعلي هنا: لا شبكة ولا إرسال ولا LLM. ``propose()`` يبني عنصر
طابور بقرار draft|auto_allowed|escalated|blocked ورد مقترح حتمي من
المعرفة المعتمدة/القوالب، أو رد يمرّره المنسّق/المدير في
``proposedReply`` بعد التحقق منه ضد المعرفة المعتمدة (لا أسعار/روابط/
منتجات/سياسات مخترعة). المنسّق ينفّذ الإرسال بمحوّلاته ويبلّغ النتيجة
عبر ``mark_sent()`` / ``mark_failed()`` / ``resolve_unknown()``.

التخزين: snapshot مساحة العمل الحالية فقط
(``providers.store.load_snapshot/save_snapshot``) تحت المفاتيح:
- ``reply_automation_rules``: قواعد الرد.
- ``reply_automation_knowledge``: قاعدة المعرفة المعتمدة (FAQ/منتجات/صفحات).
- ``reply_automation_queue``: عناصر الطابور وتاريخها.
- ``reply_automation_audit``: أحداث تدقيق (من غير نصوص أو أسرار).

Actor موثوق يمرّره المنسّق من جلسة المستخدم المحلي، شكله
``{id, username, role, profileId}`` والأدوار viewer/editor/admin/owner
(و``system`` داخلي للمنسّق: يقترح ويبلّغ نتائج، ولا يعتمد). لا يُقرأ
actor من payload أبداً. كل الدوال العامة ``(payload, actor)`` وترجع
dict فيه ``ok`` على الأقل ورسائل عربية. لا تُحفظ أسرار: الحقول التي
توحي بسر تُحذف، وقيم Bearer/sk-... وباراميترات التوكن في الروابط
تُخفى/تُشال، والبيانات الخاصة الواضحة في النصوص تُحجب.
"""
import copy
import hashlib
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

try:  # zoneinfo قد لا يجد tzdata على ويندوز من غير حزمة tzdata
    from zoneinfo import ZoneInfo
except Exception:  # noqa: BLE001
    ZoneInfo = None

from providers import store

RULES_KEY = "reply_automation_rules"
KNOWLEDGE_KEY = "reply_automation_knowledge"
QUEUE_KEY = "reply_automation_queue"
AUDIT_KEY = "reply_automation_audit"

ROLES = ("viewer", "editor", "admin", "owner")
ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4, "system": 2}
MODES = ("off", "draft", "auto", "mixed")
_MODE_ALIASES = {"manual": "draft", "draft_only": "draft", "automatic": "auto",
                 "auto_within_rules": "auto", "disabled": "off",
                 "none": "off", "per_source": "mixed", "by_source": "mixed"}
TYPES = ("comment", "message")
_TYPE_ALIASES = {"comments": "comment", "comment_reply": "comment",
                 "reply": "comment", "messages": "message", "dm": "message",
                 "inbox": "message", "chat": "message"}
DECISIONS = ("draft", "auto_allowed", "escalated", "blocked")
QUEUE_STATUSES = ("pending", "approved", "rejected", "sent", "failed",
                  "unknown_outcome", "escalated")
KNOWLEDGE_KINDS = ("faq", "product", "page", "policy", "general")
_PLATFORM_ALIASES = {"fb": "facebook", "facebook_page": "facebook",
                     "wa": "whatsapp", "whats_app": "whatsapp",
                     "ig": "instagram", "tg": "telegram",
                     "yt": "youtube", "twitter": "x"}
PERSONAL_PLATFORMS = ("whatsapp", "messenger")
DEFAULT_MESSAGE_WINDOW_HOURS = 24

_LOCK = threading.RLock()
_SECRET_WORDS = ("password", "passwd", "token", "secret", "api_key", "apikey",
                 "cookie", "authorization", "webhook", "private_key",
                 "credential", "session", "otp")
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]+|\b(sk-[A-Za-z0-9_\-]{8,})"
    r"|\b(EAA[A-Za-z0-9]{20,})")
_PRIVATE_VALUE_RE = re.compile(
    r"(?i)\b[\w.+-]+@[\w-]+\.[\w.-]+\b"                    # بريد
    r"|\b(?:\+?\d[\s\-]?){10,15}\d\b"                      # هاتف/بطاقة طويل
    r"|\b\d{4}[\s\-]\d{4}[\s\-]\d{4}[\s\-]\d{4}\b")      # بطاقة
_DAY_NAMES = {"mon": 0, "monday": 0, "tue": 1, "tuesday": 1, "wed": 2,
              "wednesday": 2, "thu": 3, "thursday": 3, "fri": 4,
              "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
              "الاثنين": 0, "الإثنين": 0, "الثلاثاء": 1, "الأربعاء": 2,
              "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6}

# نوايا معروفة بكلماتها (عربي/إنجليزي) — مطابقة حتمية من غير LLM.
INTENT_KEYWORDS = {
    "greeting": ("السلام عليكم", "سلام عليكم", "اهلا", "أهلا", "مرحبا",
                 "صباح الخير", "مساء الخير", "hello", "hi", "hey"),
    "thanks": ("شكرا", "شكراً", "متشكر", "تسلم", "thank", "thanks"),
    "price": ("بكام", "السعر", "سعر", "تكلفة", "price", "cost", "how much"),
    "availability": ("متوفر", "متاح", "موجود", "فيه", "available", "in stock"),
    "hours": ("مواعيد", "امتى", "إمتى", "بتفتحوا", "بتقفلوا", "ساعات العمل",
              "opening hours", "when do you open"),
    "location": ("العنوان", "فين", "المكان", "location", "address", "where"),
    "delivery": ("توصيل", "شحن", "delivery", "shipping"),
    "order": ("اطلب", "أطلب", "حجز", "احجز", "order", "book", "booking"),
    "link": ("الرابط", "لينك", "link", "url"),
}
# فئات التصعيد: أي مطابقة تلغي auto وتحوّل العنصر لإنسان.
ESCALATION_PATTERNS = (
    ("angry", ("غاضب", "زعلان جدا", "مستاء", "قرف", "زفت", "نصب", "احتيال",
               "angry", "furious", "scam", "fraud")),
    ("complaint", ("شكوى", "شكوي", "خدمة سيئة", "خدمه سيئه", "تجربة سيئة",
                   "complaint", "complain", "bad service")),
    ("legal", ("محامي", "قضية", "قضيه", "محكمة", "محكمه", "بلاغ", "قانوني",
               "lawyer", "lawsuit", "court", "legal action")),
    ("medical", ("دكتور", "طبيب", "تشخيص", "علاج", "دواء", "أعراض", "اعراض",
                 "مرض", "doctor", "diagnosis", "medicine", "symptoms")),
    ("financial", ("استرداد", "تحويل بنكي", "قرض", "دين", "خصم من الحساب",
                   "الدفع فشل", "فشل الدفع", "refund", "bank transfer",
                   "loan", "debt", "payment failed", "chargeback")),
    ("price_negotiation", ("خصم", "تفاوض", "آخر سعر", "اخر سعر", "نزل السعر",
                           "تخفيض", "discount", "negotiate", "best price")),
    ("private_data", ("كلمة السر", "كلمه السر", "كود التحقق", "رقم البطاقة",
                      "رقم البطاقه", "بياناتي الشخصية", "بياناتي الشخصيه",
                      "رقمي القومي", "password", "otp", "verification code",
                      "national id", "card number")),
    ("sensitive", ("حساس", "سري جدا", "خصوصية", "confidential", "sensitive")),
)
_PRICE_ASK = INTENT_KEYWORDS["price"]
_AVAILABILITY_ASK = INTENT_KEYWORDS["availability"]
_LINK_ASK = INTENT_KEYWORDS["link"]
_POLICY_WORDS = ("سياسة", "سياسه", "استرجاع", "ضمان", "policy", "warranty",
                 "return policy", "terms")
_QUESTION_WORDS = ("بكام", "امتى", "إمتى", "فين", "ازاي", "إزاي", "هل",
                   "ممكن", "عايز اعرف", "عاوز اعرف", "?", "؟",
                   "how", "when", "where", "what", "price")


# ---------------------------------------------------------------------------
# أدوات صغيرة: وقت، تنظيف، actor
# ---------------------------------------------------------------------------
def _parse_time(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(float(value), timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromtimestamp(float(text), timezone.utc)
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _now_ts(now=None, payload=None):
    candidate = now
    if candidate is None and isinstance(payload, dict):
        candidate = payload.get("now")
        if candidate is None:
            candidate = payload.get("at")
    parsed = _parse_time(candidate)
    return int(parsed.timestamp()) if parsed else int(time.time())


def _iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _tz(name):
    name = str(name or "Africa/Cairo").strip() or "Africa/Cairo"
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:  # noqa: BLE001
            pass
    if name.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    match = re.match(r"^(?:UTC|GMT)([+-])(\d{1,2})(?::?(\d{2}))?$", name.upper())
    if match:
        sign = 1 if match.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(match.group(2)),
                                         minutes=int(match.group(3) or 0)))
    return timezone(timedelta(hours=2))  # احتياطي محافظ لمصر شتاءً


def _clean_url(value):
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parts = urlparse(text)
    except ValueError:
        return text[:500]
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return text[:500]
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not any(word in k.lower() for word in _SECRET_WORDS)
             and k.lower() not in ("access_token", "auth", "key", "sig",
                                   "signature")]
    netloc = parts.hostname or ""
    if parts.port:
        netloc += ":%d" % parts.port
    return urlunparse((parts.scheme, netloc, parts.path, "",
                       urlencode(query), ""))[:1000]


def _redact_text(text, limit=4000):
    text = _SECRET_VALUE_RE.sub(
        lambda m: (m.group(1) + "[محذوف]") if m.group(1) else "[محذوف]",
        str(text or ""))
    text = _PRIVATE_VALUE_RE.sub("[بيانات خاصة محجوبة]", text)
    return text[:limit]


def _sanitize(value, depth=0):
    if depth > 6:
        return ""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            name = str(key)
            if any(word in name.lower() for word in _SECRET_WORDS):
                continue
            out[name[:60]] = _sanitize(item, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, depth + 1) for item in list(value)[:100]]
    if isinstance(value, str):
        text = _redact_text(value)
        if text.startswith(("http://", "https://")):
            text = _clean_url(text)
        return text
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value
    return str(value)[:500]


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
            "لازم مستخدم محلي مسجّل دخوله؛ أتمتة الردود لا تعمل من غير هوية")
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
    info = dict(info, profileId=profile)
    return info, profile, None


def _field(payload, *names, default=None):
    for name in names:
        if isinstance(payload, dict) and payload.get(name) is not None:
            return payload[name]
    return default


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
        text = str(item or "").strip()
        if lower:
            text = text.lower()
        if text and text not in out:
            out.append(text[:200])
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
        number = float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default
    return number if number == number and abs(number) != float("inf") else default


def _int(value, default=None):
    number = _num(value, None)
    return int(number) if number is not None else default


def _norm_text(value):
    text = str(value or "").strip().lower()
    text = re.sub(r"[\u064b-\u0652\u0640]", "", text)
    text = text.replace("إ", "ا").replace("أ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"\s+", " ", text)


def _contains(haystack_norm, phrases):
    """أول عبارة مطابقة (بعد التطبيع) أو ''."""
    for phrase in phrases or []:
        needle = _norm_text(phrase)
        if needle and needle in haystack_norm:
            return str(phrase)
    return ""


def _platform(value):
    text = str(value or "").strip().lower().replace(" ", "_")
    return _PLATFORM_ALIASES.get(text, text)


def _type(value):
    text = str(value or "").strip().lower()
    return _TYPE_ALIASES.get(text, text if text in TYPES else "")


def _mode(value, default=""):
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    text = _MODE_ALIASES.get(text, text)
    return text if text in MODES else default


# ---------------------------------------------------------------------------
# التخزين والتدقيق
# ---------------------------------------------------------------------------
def _load():
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    for key in (RULES_KEY, KNOWLEDGE_KEY, QUEUE_KEY, AUDIT_KEY):
        if not isinstance(data.get(key), list):
            data[key] = []
    return data


def _save(data):
    data[RULES_KEY] = data.get(RULES_KEY, [])[-200:]
    data[KNOWLEDGE_KEY] = data.get(KNOWLEDGE_KEY, [])[-1000:]
    data[QUEUE_KEY] = data.get(QUEUE_KEY, [])[-5000:]
    data[AUDIT_KEY] = data.get(AUDIT_KEY, [])[-1000:]
    store.save_snapshot(data)


def _audit(data, action, actor=None, rule_id="", item_id="", decision="",
           details=None, now=None):
    info = normalize_actor(actor) or {}
    ts = _now_ts(now)
    event = {
        "id": "rae" + secrets.token_hex(6), "ts": ts, "at": _iso(ts),
        "action": str(action)[:80],
        "actorId": info.get("id") or "",
        "actorUsername": info.get("username") or "",
        "actorRole": info.get("role") or "",
        "profileId": info.get("profileId") or "",
        "ruleId": str(rule_id or ""), "itemId": str(item_id or ""),
        "decision": str(decision or ""),
        "details": _sanitize(details or {}),
    }
    data[AUDIT_KEY].append(event)
    return copy.deepcopy(event)


def _in_profile(row, profile):
    owner = str((row or {}).get("profileId") or "").strip()
    return not owner or owner == profile


def _find(rows, row_id, profile):
    wanted = str(row_id or "").strip()
    return next((r for r in rows if isinstance(r, dict)
                 and r.get("id") == wanted and _in_profile(r, profile)), None)


def _public(row):
    return _sanitize(copy.deepcopy(row or {}))


# ---------------------------------------------------------------------------
# المصادر والوضع حسب المصدر/النوع
# ---------------------------------------------------------------------------
_SOURCE_ID_FIELDS = ("accountId", "pageId", "groupId", "channelId", "inboxId")


def _normalize_source(raw):
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(":") if p.strip()]
        raw = {"platform": parts[0] if parts else "",
               "sourceId": parts[1] if len(parts) > 1 else ""}
    if not isinstance(raw, dict):
        return None
    source = {
        "platform": _platform(_field(raw, "platform", "provider", default="")),
        "accountId": str(_field(raw, "accountId", "account_id", "account",
                                default="") or "").strip(),
        "pageId": str(_field(raw, "pageId", "page_id", "page",
                             default="") or "").strip(),
        "groupId": str(_field(raw, "groupId", "group_id", "group",
                              default="") or "").strip(),
        "channelId": str(_field(raw, "channelId", "channel_id", "channel",
                                default="") or "").strip(),
        "inboxId": str(_field(raw, "inboxId", "inbox_id", "inbox",
                              default="") or "").strip(),
        "sourceId": str(_field(raw, "sourceId", "source_id", "id", "key",
                               default="") or "").strip(),
        "kind": str(_field(raw, "kind", "sourceKind", "accountKind", "type",
                           default="") or "").strip().lower(),
        "label": _redact_text(_field(raw, "label", "name", default=""), 200),
        "personal": _bool(_field(raw, "personal", "isPersonal")),
        "business": _bool(_field(raw, "business", "isBusiness")),
    }
    mode = _mode(_field(raw, "mode", default=""))
    if mode:
        source["mode"] = mode
    modes = _normalize_mode_map(_field(raw, "modes", "modeByType"))
    if modes:
        source["modes"] = modes
    return source


def _normalize_mode_map(raw):
    out = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            kind = _type(key)
            mode = _mode(value)
            if kind and mode and mode != "mixed":
                out[kind] = mode
    return out


def _normalize_mode_by_source(raw):
    """قائمة إدخالات {مصدر..., type?, mode} أو dict بمفتاح مركّب."""
    entries = []
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, dict):
                entry = dict(value)
                entry.setdefault("sourceId", key)
            else:
                parts = [p.strip() for p in str(key).split(":")]
                entry = {"mode": value}
                if parts:
                    entry["platform"] = parts[0]
                if len(parts) > 1:
                    entry["sourceId"] = parts[1]
                if len(parts) > 2:
                    entry["type"] = parts[2]
            entries.append(entry)
    else:
        entries = [e for e in _as_list(raw) if isinstance(e, dict)]
    out = []
    for entry in entries:
        source = _normalize_source(entry)
        mode = _mode(_field(entry, "mode", default=""))
        if source is None or not mode or mode == "mixed":
            continue
        source["mode"] = mode
        kind = _type(_field(entry, "type", "itemType", default=""))
        if kind:
            source["itemType"] = kind
        out.append(source)
    return out


def _source_key(source):
    source = source or {}
    ident = (source.get("pageId") or source.get("groupId")
             or source.get("channelId") or source.get("inboxId")
             or source.get("accountId") or source.get("sourceId") or "*")
    return "%s:%s" % (source.get("platform") or "*", ident)


def _source_matches(selector, source):
    """selector من القاعدة ضد مصدر العنصر؛ المحدّدات الفارغة لا تقيّد."""
    if selector.get("platform") and source.get("platform") \
            and selector["platform"] != source["platform"]:
        return False
    if selector.get("platform") and not source.get("platform"):
        return False
    specified = False
    for field_name in _SOURCE_ID_FIELDS:
        wanted = str(selector.get(field_name) or "").strip()
        if wanted:
            specified = True
            if str(source.get(field_name) or "").strip() != wanted:
                return False
    wanted_id = str(selector.get("sourceId") or "").strip()
    if wanted_id:
        specified = True
        ids = {str(source.get(f) or "").strip() for f in _SOURCE_ID_FIELDS}
        ids.add(str(source.get("sourceId") or "").strip())
        if wanted_id not in ids:
            return False
    kind = str(selector.get("kind") or "").strip().lower()
    if kind and kind not in ("any", "*"):
        specified = True
        source_kind = str(source.get("kind") or "").strip().lower()
        if kind == "personal":
            if not source.get("personal"):
                return False
        elif source_kind and source_kind != kind:
            return False
        elif not source_kind:
            # نوع ضمني من المعرّفات: pageId يعني صفحة وهكذا.
            implied = {"page": "pageId", "group": "groupId",
                       "channel": "channelId", "inbox": "inboxId",
                       "account": "accountId"}
            field_name = implied.get(kind)
            if field_name and not source.get(field_name):
                return False
    return True


def _source_specificity(selector):
    score = 0
    if selector.get("platform"):
        score += 1
    for field_name in _SOURCE_ID_FIELDS + ("sourceId",):
        if selector.get(field_name):
            score += 4
    if selector.get("kind"):
        score += 2
    return score


def _is_personal(source, item_type):
    """واتساب/ماسنجر الشخصي: صريح، أو رسالة من غير هوية صفحة/عمل."""
    if source.get("personal") or source.get("kind") in ("personal", "private"):
        return True
    if source.get("business") or source.get("kind") in (
            "page", "business", "group", "channel"):
        return False
    if source.get("pageId") or source.get("groupId") \
            or source.get("channelId"):
        return False
    if source.get("platform") in PERSONAL_PLATFORMS and item_type == "message":
        # صندوق صفحة معلن (inbox + حساب) ليس شخصياً؛ غير كده لا نفترض auto.
        if source.get("kind") == "inbox" and source.get("accountId"):
            return False
        return True
    return False


def _resolve_mode(rule, source, item_type, personal, faq_or_intent):
    """حلّ الوضع لهذا المصدر/النوع بالذات، مع سبب القرار.

    الأولوية: إدخال مصدر+نوع > إدخال مصدر > وضع المصدر في sources >
    modeByType > الوضع العام > الافتراضات الآمنة (mixed). الشخصي
    يُفرض draft مهما كان المطلوب (off يبقى off).
    """
    requested, origin = "", ""
    best_score = -1
    for entry in rule.get("modeBySource") or []:
        entry_type = entry.get("itemType") or ""
        if entry_type and entry_type != item_type:
            continue
        if not _source_matches(entry, source):
            continue
        score = _source_specificity(entry) + (3 if entry_type else 0)
        if score > best_score:
            best_score, requested = score, entry.get("mode") or ""
            origin = "modeBySource"
    if not requested:
        for entry in rule.get("sources") or []:
            if not _source_matches(entry, source):
                continue
            modes = entry.get("modes") or {}
            candidate = modes.get(item_type) or entry.get("mode") or ""
            if candidate and candidate != "mixed":
                score = _source_specificity(entry) \
                    + (3 if modes.get(item_type) else 0)
                if score > best_score:
                    best_score, requested, origin = score, candidate, "source"
    if not requested:
        by_type = (rule.get("modeByType") or {}).get(item_type) or ""
        if by_type:
            requested, origin = by_type, "modeByType"
    if not requested:
        global_mode = rule.get("mode") or "mixed"
        if global_mode != "mixed":
            requested, origin = global_mode, "rule"
    if not requested:
        # افتراضات آمنة لما الوضع mixed/غير محدد.
        origin = "safe_default"
        if personal:
            requested = "draft"
        elif item_type == "comment":
            requested = "auto"   # فقط داخل قاعدة معتمدة (يُفرض لاحقاً)
        elif faq_or_intent:
            requested = "auto"   # رسائل الصفحات: FAQ/نية معتمدة فقط
        else:
            requested = "draft"
    effective, forced = requested, False
    if personal and requested == "auto":
        effective, forced = "draft", True
    return {
        "requestedMode": requested, "resolvedMode": effective,
        "effectiveMode": effective, "origin": origin,
        "sourceKey": _source_key(source), "platform": source.get("platform") or "",
        "type": item_type, "personal": bool(personal),
        "forcedDraft": forced, "manualOnly": bool(personal),
        "faqOrIntent": bool(faq_or_intent),
        "reason": ("personal_manual" if forced else
                   "safe_default" if origin == "safe_default" else origin),
    }


def _rule_has_explicit_auto(rule):
    if rule.get("mode") == "auto":
        return True
    if "auto" in (rule.get("modeByType") or {}).values():
        return True
    if any(e.get("mode") == "auto" for e in rule.get("modeBySource") or []):
        return True
    for entry in rule.get("sources") or []:
        if entry.get("mode") == "auto" \
                or "auto" in (entry.get("modes") or {}).values():
            return True
    return False


# ---------------------------------------------------------------------------
# تطبيع القاعدة والمعرفة
# ---------------------------------------------------------------------------
def _normalize_windows(raw):
    windows, errors = [], []
    for entry in _as_list(raw):
        if not isinstance(entry, dict):
            errors.append({"field": "operatingHours", "code": "invalid_window",
                           "message": "كل نافذة تشغيل لازم تكون {days,start,end}"})
            continue
        days = []
        for day in _as_list(_field(entry, "days", "weekdays", default=[])):
            if isinstance(day, (int, float)) and not isinstance(day, bool) \
                    and 0 <= int(day) <= 6:
                days.append(int(day))
            elif str(day).strip().lower() in _DAY_NAMES:
                days.append(_DAY_NAMES[str(day).strip().lower()])
        start = str(_field(entry, "start", "from", default="") or "").strip()
        end = str(_field(entry, "end", "to", default="") or "").strip()
        if not re.match(r"^\d{1,2}:\d{2}$", start) \
                or not re.match(r"^\d{1,2}:\d{2}$", end):
            errors.append({"field": "operatingHours", "code": "invalid_time",
                           "message": "وقت نافذة التشغيل لازم HH:MM"})
            continue
        windows.append({"days": sorted(set(days)) or list(range(7)),
                        "start": start, "end": end})
    return windows, errors


def _normalize_rule(payload, existing=None, actor=None, profile="", now=None):
    payload = payload if isinstance(payload, dict) else {}
    base = copy.deepcopy(existing or {})
    merged = dict(base)
    merged.update({k: v for k, v in payload.items() if v is not None})
    errors = []
    ts = _now_ts(now, payload)

    name = _redact_text(_field(merged, "name", "title", default=""), 200).strip()
    if not name:
        errors.append({"field": "name", "code": "required",
                       "message": "اكتب اسم للقاعدة"})

    sources = []
    for raw in _as_list(_field(merged, "sources", "source", default=[])):
        source = _normalize_source(raw)
        if source and (source["platform"] or source["sourceId"]
                       or any(source[f] for f in _SOURCE_ID_FIELDS)):
            sources.append(source)
    selectors = {
        "platforms": [_platform(p) for p in _str_list(
            _field(merged, "platforms", "platform", default=[]), lower=True)],
        "accountIds": _str_list(_field(merged, "accountIds", "accounts",
                                       "accountId", default=[])),
        "pageIds": _str_list(_field(merged, "pageIds", "pages", "pageId",
                                    default=[])),
        "groupIds": _str_list(_field(merged, "groupIds", "groups", "groupId",
                                     default=[])),
        "channelIds": _str_list(_field(merged, "channelIds", "channels",
                                       "channelId", default=[])),
        "inboxIds": _str_list(_field(merged, "inboxIds", "inboxes", "inboxId",
                                     default=[])),
    }
    selectors = {k: [v for v in vals if v] for k, vals in selectors.items()}

    types = []
    for raw in _as_list(_field(merged, "types", "type", "itemTypes",
                               default=[])):
        kind = _type(raw)
        if kind and kind not in types:
            types.append(kind)
    if not types:
        types = list(TYPES)

    scope_raw = _field(merged, "contentScope", "scope", default={})
    scope_raw = scope_raw if isinstance(scope_raw, dict) else {}
    content_scope = {
        "postIds": _str_list(_field(scope_raw, "postIds", "posts",
                                    default=_field(merged, "postIds",
                                                   default=[]))),
        "contentIds": _str_list(_field(scope_raw, "contentIds",
                                       default=_field(merged, "contentIds",
                                                      default=[]))),
        "keywords": _str_list(_field(scope_raw, "keywords",
                                     default=_field(merged, "scopeKeywords",
                                                    default=[]))),
        "topics": _str_list(_field(scope_raw, "topics", default=[])),
    }

    intents = []
    for raw in _as_list(_field(merged, "intents", "intent", default=[])):
        if isinstance(raw, dict):
            intent_name = str(_field(raw, "name", "id", "key",
                                     default="") or "").strip().lower()
            intent_keywords = _str_list(_field(raw, "keywords", default=[]))
        else:
            intent_name = str(raw or "").strip().lower()
            intent_keywords = []
        if intent_name:
            intents.append({"name": intent_name[:80],
                            "keywords": intent_keywords})

    mode_supplied = any(k in payload for k in
                        ("mode", "modeByType", "modes", "modeBySource",
                         "sourceModes")) or bool(base.get("modeExplicit"))
    mode = _mode(_field(merged, "mode", default=""), default="mixed")
    mode_by_type = _normalize_mode_map(
        _field(merged, "modeByType", "modes", default={}))
    mode_by_source = _normalize_mode_by_source(
        _field(merged, "modeBySource", "sourceModes", default=[]))

    style_raw = _field(merged, "replyStyle", "style", default={})
    style_raw = style_raw if isinstance(style_raw, dict) else {}
    max_chars = _int(_field(style_raw, "maxChars", "maxLength",
                            default=_field(merged, "maxChars", "maxLength",
                                           "replyLength", default=500)), 500)
    max_chars = max(20, min(max_chars or 500, 4000))
    reply_style = {
        "maxChars": max_chars,
        "style": _redact_text(_field(style_raw, "style", "format",
                                     default=_field(merged, "styleName",
                                                    default="short")), 80),
        "template": _redact_text(_field(style_raw, "template",
                                        default=_field(merged, "template",
                                                       default="")), 2000),
        "greeting": _redact_text(_field(style_raw, "greeting", default=""), 200),
        "signoff": _redact_text(_field(style_raw, "signoff", default=""), 200),
    }

    hours_raw = _field(merged, "operatingHours", "hours", "scheduleWindows",
                       default={})
    if isinstance(hours_raw, dict):
        windows, window_errors = _normalize_windows(
            _field(hours_raw, "windows", default=[]))
        tz_name = str(_field(hours_raw, "timezone", "tz",
                             default=_field(merged, "timezone",
                                            default="Africa/Cairo")) or "")
    else:
        windows, window_errors = _normalize_windows(hours_raw)
        tz_name = str(_field(merged, "timezone", default="Africa/Cairo") or "")
    errors.extend(window_errors)

    rate_raw = _field(merged, "rateLimit", default={})
    rate_raw = rate_raw if isinstance(rate_raw, dict) else {}
    max_per_hour = _int(_field(
        rate_raw, "maxPerHour", "perHour",
        default=_field(merged, "rateLimitPerHour", "maxRepliesPerHour",
                       "maxPerHour", default=30)), 30)
    max_per_hour = max(1, min(max_per_hour or 30, 1000))

    min_role = str(_field(merged, "minRole", "minimumRole",
                          default="editor") or "editor").strip().lower()
    if min_role not in ROLES:
        errors.append({"field": "minRole", "code": "invalid_role",
                       "message": "minRole لازم viewer/editor/admin/owner"})
        min_role = "editor"

    rule = {
        "id": str(base.get("id") or _field(payload, "id", default="") or "")
              .strip() or "rr" + secrets.token_hex(6),
        "name": name, "profileId": profile or base.get("profileId") or "",
        "status": "draft", "paused": _bool(_field(merged, "paused"),
                                           bool(base.get("paused"))),
        "enabled": _bool(_field(merged, "enabled"), True),
        "sources": sources, "selectors": selectors, "types": types,
        "contentScope": content_scope,
        "keywords": _str_list(_field(merged, "keywords", default=[])),
        "intents": intents,
        "language": str(_field(merged, "language", default="ar")
                        or "ar").strip()[:20],
        "tone": _redact_text(_field(merged, "tone", default="friendly"), 80),
        "allowedTopics": _str_list(_field(merged, "allowedTopics",
                                          "topics", default=[])),
        "forbiddenTopics": _str_list(_field(merged, "forbiddenTopics",
                                            default=[])),
        "escalationTopics": _str_list(_field(merged, "escalationTopics",
                                             default=[])),
        "replyStyle": reply_style,
        "knowledgeIds": _str_list(_field(merged, "knowledgeIds",
                                         "knowledge", default=[])),
        "operatingHours": {"timezone": tz_name or "Africa/Cairo",
                           "windows": windows},
        "rateLimit": {"maxPerHour": max_per_hour},
        "minRole": min_role,
        "mode": mode, "modeExplicit": bool(mode_supplied),
        "modeByType": mode_by_type, "modeBySource": mode_by_source,
        "personalManualOnly": True,
        "version": int(base.get("version") or 0) + 1,
        "createdAt": base.get("createdAt") or _iso(ts),
        "createdBy": base.get("createdBy") or (actor or {}).get("id") or "",
        "updatedAt": _iso(ts), "updatedBy": (actor or {}).get("id") or "",
        "approvedAt": "", "approvedBy": "",
    }
    if _rule_has_explicit_auto(rule) and not sources \
            and not any(selectors.values()):
        errors.append({"field": "sources", "code": "auto_needs_source",
                       "message": "وضع auto محتاج تحديد مصدر/صفحة/حساب صراحة"})
    return rule, errors


def _normalize_knowledge(payload, existing=None, actor=None, profile="",
                         now=None):
    payload = payload if isinstance(payload, dict) else {}
    base = copy.deepcopy(existing or {})
    merged = dict(base)
    merged.update({k: v for k, v in payload.items() if v is not None})
    errors = []
    ts = _now_ts(now, payload)
    title = _redact_text(_field(merged, "title", "name", default=""), 300).strip()
    body = _redact_text(_field(merged, "body", "answer", "text",
                               default=""), 4000).strip()
    if not title:
        errors.append({"field": "title", "code": "required",
                       "message": "اكتب عنوان للمعرفة"})
    if not body:
        errors.append({"field": "body", "code": "required",
                       "message": "اكتب نص الإجابة/المعرفة"})
    kind = str(_field(merged, "kind", "type", default="faq")
               or "faq").strip().lower()
    if kind not in KNOWLEDGE_KINDS:
        kind = "faq"
    links = []
    for raw in _as_list(_field(merged, "links", "link", "url", default=[])):
        if isinstance(raw, dict):
            raw = raw.get("url") or raw.get("href") or ""
        cleaned = _clean_url(str(raw or "").strip())
        if cleaned.startswith(("http://", "https://")) \
                and cleaned not in links:
            links.append(cleaned)
    price = _num(_field(merged, "price", default=None))
    if price is not None and price < 0:
        errors.append({"field": "price", "code": "invalid_price",
                       "message": "السعر لا يمكن يكون سالب"})
        price = None
    approved = _bool(_field(merged, "approved"),
                     bool(base.get("approved")))
    entry = {
        "id": str(base.get("id") or _field(payload, "id", default="") or "")
              .strip() or "rk" + secrets.token_hex(6),
        "title": title, "body": body, "kind": kind,
        "keywords": _str_list(_field(merged, "keywords", default=[])),
        "links": links, "price": price,
        "currency": str(_field(merged, "currency", default="EGP")
                        or "EGP").strip()[:10],
        "approved": approved,
        "status": "approved" if approved else "draft",
        "profileId": profile or base.get("profileId") or "",
        "createdAt": base.get("createdAt") or _iso(ts),
        "createdBy": base.get("createdBy") or (actor or {}).get("id") or "",
        "updatedAt": _iso(ts), "updatedBy": (actor or {}).get("id") or "",
    }
    return entry, errors


# ---------------------------------------------------------------------------
# مطابقة المعرفة والتحقق من الرد
# ---------------------------------------------------------------------------
def _approved_knowledge(data, profile, rule=None):
    rows = [r for r in data[KNOWLEDGE_KEY] if isinstance(r, dict)
            and r.get("approved") and _in_profile(r, profile)]
    wanted = set((rule or {}).get("knowledgeIds") or [])
    if wanted:
        rows = [r for r in rows if r.get("id") in wanted]
    return rows


def _match_knowledge(rows, text_norm):
    best, best_score = None, 0
    for row in rows:
        score = 0
        for keyword in row.get("keywords") or []:
            if _norm_text(keyword) and _norm_text(keyword) in text_norm:
                score += 3
        title_norm = _norm_text(row.get("title"))
        if title_norm and title_norm in text_norm:
            score += 4
        else:
            tokens = [t for t in re.split(r"\W+", title_norm) if len(t) > 2]
            score += min(2, sum(1 for t in tokens if t in text_norm))
        if score > best_score:
            best, best_score = row, score
    if best is not None and best_score >= 2:
        return best, best_score
    return None, 0


_URL_RE = re.compile(r"https?://[^\s<>\]\)\"']+")
_PRICE_RE = re.compile(
    r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(جنيه|ج\.م|egp|ريال|sar|\$|دولار|usd)"
    r"|(?:بسعر|سعره|price)\s*[:：]?\s*(\d[\d,]*(?:\.\d+)?)")


def _extract_prices(text):
    prices = []
    for match in _PRICE_RE.finditer(str(text or "")):
        value = _num(match.group(1) or match.group(3))
        if value is not None:
            prices.append(value)
    return prices


def _allowed_prices(rows):
    allowed = []
    for row in rows:
        if row.get("price") is not None:
            allowed.append(float(row["price"]))
        allowed.extend(_extract_prices(row.get("body")))
    return allowed


def _validate_reply_text(reply, knowledge_rows, matched=None):
    """روابط/أسعار/ادعاءات توفر وسياسة لازم تكون من معرفة معتمدة."""
    problems = []
    allowed_links = set()
    for row in knowledge_rows:
        for link in row.get("links") or []:
            allowed_links.add(_clean_url(link).rstrip("/"))
    for url in _URL_RE.findall(reply or ""):
        if _clean_url(url.rstrip(".,،؛")).rstrip("/") not in allowed_links:
            problems.append({"code": "unknown_link",
                             "message": "الرد فيه رابط مش موجود في المعرفة المعتمدة"})
            break
    allowed = _allowed_prices(knowledge_rows)
    for price in _extract_prices(reply):
        if not any(abs(price - known) < 0.01 for known in allowed):
            problems.append({"code": "unknown_price",
                             "message": "الرد فيه سعر مش موجود في المعرفة المعتمدة"})
            break
    reply_norm = _norm_text(reply)
    matched_norm = _norm_text((matched or {}).get("body")) + " " \
        + _norm_text((matched or {}).get("title"))
    if _contains(reply_norm, ("متوفر", "متاح الان", "available", "in stock")) \
            and not _contains(matched_norm,
                              ("متوفر", "متاح", "available", "in stock")):
        problems.append({"code": "unknown_availability",
                         "message": "ادعاء التوفر مش مثبت في المعرفة المعتمدة"})
    policy_hit = _contains(reply_norm, _POLICY_WORDS)
    if policy_hit and policy_hit not in matched_norm \
            and not any(_contains(_norm_text(r.get("body")), _POLICY_WORDS)
                        for r in knowledge_rows):
        problems.append({"code": "unknown_policy",
                         "message": "كلام السياسة/الضمان مش موجود في المعرفة المعتمدة"})
    return problems


def _truncate(reply, max_chars):
    reply = str(reply or "").strip()
    if len(reply) <= max_chars:
        return reply
    cut = reply[:max_chars].rsplit(" ", 1)[0].strip()
    return (cut or reply[:max_chars]).strip()


def _build_reply(rule, matched, text_norm, supplied):
    """(reply, confidence, source) — حتمي، من معرفة/قالب/مقترح المنسّق."""
    style = rule.get("replyStyle") or {}
    max_chars = int(style.get("maxChars") or 500)
    if supplied:
        return _truncate(_redact_text(supplied), max_chars), 0.65, "supplied"
    template = style.get("template") or ""
    if matched:
        body = str(matched.get("body") or "").strip()
        price = matched.get("price")
        link = (matched.get("links") or [""])[0]
        if template:
            reply = template.replace("{title}", matched.get("title") or "") \
                .replace("{body}", body) \
                .replace("{price}", ("%s %s" % (price, matched.get("currency")
                                                or "EGP")) if price is not None
                         else "") \
                .replace("{link}", link)
            reply = re.sub(r"\s+", " ", reply).strip()
            if body and body not in reply and "{body}" not in template:
                reply = (reply + " " + body).strip()
        else:
            reply = body
        if price is not None and _contains(text_norm, _PRICE_ASK) \
                and not _extract_prices(reply):
            reply += " السعر %s %s." % (price, matched.get("currency") or "EGP")
        if link and (_contains(text_norm, _LINK_ASK) or matched.get("kind") == "page") \
                and link not in reply:
            reply += " " + link
        greeting = style.get("greeting") or ""
        signoff = style.get("signoff") or ""
        if greeting and not reply.startswith(greeting):
            reply = greeting + " " + reply
        if signoff and not reply.endswith(signoff):
            reply = reply + " " + signoff
        return _truncate(reply, max_chars), 0.92, "knowledge"
    if _contains(text_norm, INTENT_KEYWORDS["thanks"]):
        return _truncate("العفو، تحت أمرك في أي وقت.", max_chars), 0.9, "template"
    if _contains(text_norm, INTENT_KEYWORDS["greeting"]):
        return _truncate("أهلاً بيك، تحت أمرك. إزاي نقدر نساعدك؟",
                         max_chars), 0.9, "template"
    if template:
        reply = re.sub(r"\{[a-zA-Z]+\}", "", template)
        reply = re.sub(r"\s+", " ", reply).strip()
        if reply:
            return _truncate(reply, max_chars), 0.5, "template"
    return _truncate("شكراً لرسالتك، هنراجع طلبك ونرد عليك قريباً.",
                     max_chars), 0.3, "acknowledgement"


# ---------------------------------------------------------------------------
# مطابقة القواعد وبوابات القرار
# ---------------------------------------------------------------------------
def _intent_match(rule, text_norm):
    matched = []
    for intent in rule.get("intents") or []:
        phrases = list(intent.get("keywords") or [])
        phrases.extend(INTENT_KEYWORDS.get(intent.get("name") or "", ()))
        if phrases and _contains(text_norm, phrases):
            matched.append(intent.get("name"))
        elif intent.get("name") and _norm_text(intent["name"]) in text_norm:
            matched.append(intent.get("name"))
    return matched


def _rule_match(rule, source, item_type, text_norm, item):
    """(score, reasons) أو (None, []) لو القاعدة لا تنطبق أصلاً."""
    if not rule.get("enabled", True):
        return None, []
    if item_type not in (rule.get("types") or list(TYPES)):
        return None, []
    score = 0
    sources = rule.get("sources") or []
    if sources:
        matching = [s for s in sources if _source_matches(s, source)]
        if not matching:
            return None, []
        score += max(_source_specificity(s) for s in matching)
    selectors = rule.get("selectors") or {}
    checks = (("platforms", source.get("platform")),
              ("accountIds", source.get("accountId")),
              ("pageIds", source.get("pageId")),
              ("groupIds", source.get("groupId")),
              ("channelIds", source.get("channelId")),
              ("inboxIds", source.get("inboxId")))
    for key, value in checks:
        wanted = selectors.get(key) or []
        if wanted:
            if str(value or "") not in [str(w) for w in wanted]:
                return None, []
            score += 4
    scope = rule.get("contentScope") or {}
    post_ids = [str(p) for p in (scope.get("postIds") or [])
                + (scope.get("contentIds") or [])]
    if post_ids:
        item_post = str(item.get("postId") or item.get("contentId") or "")
        if item_post not in post_ids:
            return None, []
        score += 5
    if scope.get("keywords"):
        haystack = text_norm + " " + _norm_text(item.get("postTitle"))
        if not _contains(haystack, scope["keywords"]):
            return None, []
        score += 2
    keywords = rule.get("keywords") or []
    intents = _intent_match(rule, text_norm)
    if keywords or rule.get("intents"):
        keyword_hit = _contains(text_norm, keywords)
        if not keyword_hit and not intents:
            return None, []
        score += 3 if keyword_hit else 2
    return score, intents


def _within_operating_hours(rule, ts):
    windows = (rule.get("operatingHours") or {}).get("windows") or []
    if not windows:
        return True
    tz_name = (rule.get("operatingHours") or {}).get("timezone")
    moment = datetime.fromtimestamp(ts, timezone.utc).astimezone(_tz(tz_name))
    minutes = moment.hour * 60 + moment.minute
    for window in windows:
        start_h, start_m = [int(p) for p in window["start"].split(":")]
        end_h, end_m = [int(p) for p in window["end"].split(":")]
        start, end = start_h * 60 + start_m, end_h * 60 + end_m
        days = window.get("days") or list(range(7))
        if start <= end:
            if moment.weekday() in days and start <= minutes < end:
                return True
        else:  # نافذة تعبر منتصف الليل
            if (moment.weekday() in days and minutes >= start) or \
                    ((moment.weekday() - 1) % 7 in days and minutes < end):
                return True
    return False


def _rate_limited(data, rule, profile, ts):
    limit = int((rule.get("rateLimit") or {}).get("maxPerHour") or 30)
    counted = 0
    for item in data[QUEUE_KEY]:
        if not isinstance(item, dict) or item.get("ruleId") != rule.get("id") \
                or not _in_profile(item, profile):
            continue
        if item.get("status") in ("rejected", "failed", "escalated"):
            continue
        if item.get("decision") not in ("auto_allowed", "draft"):
            continue
        created = _parse_time(item.get("createdAt"))
        if created and ts - 3600 < created.timestamp() <= ts:
            counted += 1
    return counted >= limit, counted, limit


def _escalation_categories(rule, text, text_norm):
    categories = []
    for category, phrases in ESCALATION_PATTERNS:
        if _contains(text_norm, phrases):
            categories.append(category)
    if _PRIVATE_VALUE_RE.search(str(text or "")) \
            and "private_data" not in categories:
        categories.append("private_data")
    if rule:
        if _contains(text_norm, rule.get("forbiddenTopics") or []):
            categories.append("forbidden_topic")
        if _contains(text_norm, rule.get("escalationTopics") or []):
            categories.append("escalation_topic")
        allowed = rule.get("allowedTopics") or []
        if allowed and not _contains(text_norm, allowed):
            categories.append("topic_not_allowed")
    return categories


def _history(item, action, actor, ts, details=None):
    item.setdefault("history", []).append({
        "at": _iso(ts), "ts": ts, "action": action,
        "actorId": (actor or {}).get("id") or "",
        "actorRole": (actor or {}).get("role") or "",
        "details": _sanitize(details or {}),
    })
    item["history"] = item["history"][-100:]
    item["updatedAt"] = _iso(ts)


# ---------------------------------------------------------------------------
# API: الحالة والقواعد
# ---------------------------------------------------------------------------
def status(payload=None, actor=None):
    info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        data = _load()
        rules = [r for r in data[RULES_KEY] if _in_profile(r, profile)]
        knowledge = [r for r in data[KNOWLEDGE_KEY]
                     if _in_profile(r, profile)]
        queue = [r for r in data[QUEUE_KEY] if _in_profile(r, profile)]
        counts = {name: 0 for name in QUEUE_STATUSES}
        decisions = {name: 0 for name in DECISIONS}
        for item in queue:
            if item.get("status") in counts:
                counts[item["status"]] += 1
            if item.get("decision") in decisions:
                decisions[item["decision"]] += 1
        return {
            "ok": True, "profileId": profile,
            "actor": {"id": info["id"], "username": info["username"],
                      "role": info["role"], "profileId": profile},
            "rules": {"total": len(rules),
                      "approved": sum(1 for r in rules
                                      if r.get("status") == "approved"
                                      and not r.get("paused")),
                      "draft": sum(1 for r in rules
                                   if r.get("status") != "approved"),
                      "paused": sum(1 for r in rules if r.get("paused"))},
            "knowledge": {"total": len(knowledge),
                          "approved": sum(1 for r in knowledge
                                          if r.get("approved"))},
            "queue": {"total": len(queue), "counts": counts,
                      "decisions": decisions},
            "modes": list(MODES), "types": list(TYPES),
            "personalManualOnly": True,
            "defaults": {
                "pageComment": "auto داخل قاعدة معتمدة فقط",
                "pageMessage": "auto لFAQ/نية معتمدة فقط، وغير كده draft",
                "personalWhatsappMessenger": "draft/يدوي دائماً",
                "escalationOverridesAuto": True,
            },
            "note": ("الوضع حسب الصفحة/المصدر ونوع الرسالة؛ التنفيذ الفعلي "
                     "عند المنسّق، وهنا القرار والطابور والتدقيق فقط."),
        }


def list_rules(payload=None, actor=None):
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        data = _load()
        items = [_public(r) for r in data[RULES_KEY]
                 if _in_profile(r, profile)]
        return {"ok": True, "items": items, "total": len(items)}


def save_rule(payload=None, actor=None, now=None):
    """إنشاء/تحديث قاعدة كمسودة؛ أي auto صريح محتاج admin/owner."""
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        existing = None
        wanted = str(_field(payload, "id", "ruleId", default="") or "").strip()
        if wanted:
            existing = _find(data[RULES_KEY], wanted, profile)
            if existing is None:
                return _err("not_found", "القاعدة مش موجودة في مساحة العمل دي")
        rule, errors = _normalize_rule(payload, existing, info, profile, now)
        if errors:
            return _err("validation", "راجع بيانات القاعدة", errors=errors,
                        item=_public(rule))
        if _rule_has_explicit_auto(rule) and not _is_admin(info):
            return _err("forbidden",
                        "وضع auto الصريح محتاج admin أو owner")
        if existing is not None:
            data[RULES_KEY][data[RULES_KEY].index(existing)] = rule
            action = "rule_updated"
        else:
            if _find(data[RULES_KEY], rule["id"], profile) is not None:
                return _err("duplicate_id", "معرّف القاعدة مستخدم بالفعل")
            data[RULES_KEY].append(rule)
            action = "rule_created"
        _audit(data, action, info, rule_id=rule["id"],
               details={"mode": rule["mode"], "types": rule["types"],
                        "explicitAuto": _rule_has_explicit_auto(rule)},
               now=_now_ts(now, payload))
        _save(data)
        return {"ok": True, "item": _public(rule),
                "message": "اتحفظت القاعدة كمسودة؛ الاعتماد من admin/owner"}


def approve_rule(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        rule = _find(data[RULES_KEY],
                     _field(payload, "id", "ruleId", default=""), profile)
        if rule is None:
            return _err("not_found", "القاعدة مش موجودة")
        ts = _now_ts(now, payload)
        rule["status"] = "approved"
        rule["paused"] = False
        rule["approvedAt"] = _iso(ts)
        rule["approvedBy"] = info["id"]
        rule["updatedAt"] = _iso(ts)
        _audit(data, "rule_approved", info, rule_id=rule["id"], now=ts)
        _save(data)
        return {"ok": True, "item": _public(rule),
                "message": "اتعتمدت القاعدة داخل حدودها"}


def pause_rule(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        rule = _find(data[RULES_KEY],
                     _field(payload, "id", "ruleId", default=""), profile)
        if rule is None:
            return _err("not_found", "القاعدة مش موجودة")
        ts = _now_ts(now, payload)
        rule["paused"] = _bool(_field(payload, "paused"), True)
        rule["updatedAt"] = _iso(ts)
        _audit(data, "rule_paused" if rule["paused"] else "rule_unpaused",
               info, rule_id=rule["id"], now=ts)
        _save(data)
        return {"ok": True, "item": _public(rule),
                "message": "اتوقفت القاعدة" if rule["paused"]
                           else "رجعت القاعدة (لسه محتاجة اعتماد لو مسودة)"}


def delete_rule(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        rule = _find(data[RULES_KEY],
                     _field(payload, "id", "ruleId", default=""), profile)
        if rule is None:
            return _err("not_found", "القاعدة مش موجودة")
        if rule.get("status") == "approved" and not _is_admin(info):
            return _err("forbidden",
                        "حذف قاعدة معتمدة محتاج admin أو owner")
        data[RULES_KEY].remove(rule)
        _audit(data, "rule_deleted", info, rule_id=rule["id"],
               now=_now_ts(now, payload))
        _save(data)
        return {"ok": True, "id": rule["id"], "message": "اتمسحت القاعدة"}


# ---------------------------------------------------------------------------
# API: قاعدة المعرفة
# ---------------------------------------------------------------------------
def list_knowledge(payload=None, actor=None):
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        items = [r for r in data[KNOWLEDGE_KEY] if _in_profile(r, profile)]
        if payload.get("approvedOnly"):
            items = [r for r in items if r.get("approved")]
        items = [_public(r) for r in items]
        return {"ok": True, "items": items, "total": len(items)}


def save_knowledge(payload=None, actor=None, now=None):
    """editor يحفظ مسودة معرفة؛ الاعتماد (approved) للأدمن/المالك فقط."""
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        existing = None
        wanted = str(_field(payload, "id", "knowledgeId",
                            default="") or "").strip()
        if wanted:
            existing = _find(data[KNOWLEDGE_KEY], wanted, profile)
            if existing is None:
                return _err("not_found", "عنصر المعرفة مش موجود")
        entry, errors = _normalize_knowledge(payload, existing, info,
                                             profile, now)
        if errors:
            return _err("validation", "راجع بيانات المعرفة", errors=errors)
        if _is_admin(info):
            if "approved" not in payload and existing is None:
                entry["approved"] = True
                entry["status"] = "approved"
        else:
            # تعديل المحرر يلغي الاعتماد حتى يراجعه أدمن.
            entry["approved"] = False
            entry["status"] = "draft"
        if existing is not None:
            data[KNOWLEDGE_KEY][data[KNOWLEDGE_KEY].index(existing)] = entry
            action = "knowledge_updated"
        else:
            if _find(data[KNOWLEDGE_KEY], entry["id"], profile) is not None:
                return _err("duplicate_id", "معرّف المعرفة مستخدم بالفعل")
            data[KNOWLEDGE_KEY].append(entry)
            action = "knowledge_created"
        _audit(data, action, info,
               details={"knowledgeId": entry["id"], "kind": entry["kind"],
                        "approved": entry["approved"]},
               now=_now_ts(now, payload))
        _save(data)
        return {"ok": True, "item": _public(entry),
                "message": "اتحفظت المعرفة" + ("" if entry["approved"]
                                               else " كمسودة غير معتمدة")}


def delete_knowledge(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        entry = _find(data[KNOWLEDGE_KEY],
                      _field(payload, "id", "knowledgeId", default=""),
                      profile)
        if entry is None:
            return _err("not_found", "عنصر المعرفة مش موجود")
        if entry.get("approved") and not _is_admin(info):
            return _err("forbidden",
                        "حذف معرفة معتمدة محتاج admin أو owner")
        data[KNOWLEDGE_KEY].remove(entry)
        _audit(data, "knowledge_deleted", info,
               details={"knowledgeId": entry["id"]},
               now=_now_ts(now, payload))
        _save(data)
        return {"ok": True, "id": entry["id"], "message": "اتمسحت المعرفة"}


# ---------------------------------------------------------------------------
# API: الاقتراح والطابور
# ---------------------------------------------------------------------------
def _item_source(payload):
    nested = payload.get("source") if isinstance(payload.get("source"), dict) \
        else {}
    merged = dict(nested)
    for key in ("platform", "accountId", "pageId", "groupId", "channelId",
                "inboxId", "sourceId", "kind", "sourceKind", "accountKind",
                "personal", "isPersonal", "business", "isBusiness", "label"):
        if payload.get(key) is not None:
            merged[key] = payload[key]
    if payload.get("accountKind") and not merged.get("kind"):
        merged["kind"] = payload["accountKind"]
    return _normalize_source(merged) or _normalize_source({})


def propose(payload=None, actor=None, now=None):
    """استقبال تعليق/رسالة -> عنصر طابور بقرار ورد مقترح (من غير إرسال)."""
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    item_in = payload.get("item") if isinstance(payload.get("item"), dict) \
        else payload
    ts = _now_ts(now, payload)
    item_type = _type(_field(item_in, "type", "itemType", "kind",
                             default="comment")) or "comment"
    text = str(_field(item_in, "text", "originalText", "message", "body",
                      default="") or "").strip()
    if not text:
        return _err("validation", "نص التعليق/الرسالة الأصلي مطلوب")
    source = _item_source(item_in)
    personal = _is_personal(source, item_type)
    source["personal"] = bool(personal)
    original_id = str(_field(item_in, "originalId", "id", "commentId",
                             "messageId", default="") or "").strip()
    author_raw = item_in.get("author") if isinstance(item_in.get("author"),
                                                     dict) else {}
    author = {
        "id": str(_field(author_raw, "id", default=_field(
            item_in, "authorId", default="")) or "").strip(),
        "name": _redact_text(_field(author_raw, "name", default=_field(
            item_in, "authorName", default="")), 200),
    }
    post_id = str(_field(item_in, "postId", "contentId", "post_id",
                         default="") or "").strip()
    if not original_id:
        digest = hashlib.sha256(("|".join(
            [_source_key(source), item_type, post_id, author["id"], text])
        ).encode("utf-8")).hexdigest()[:24]
        original_id = "gen-" + digest
    dedupe_key = hashlib.sha256(("|".join(
        [profile, _source_key(source), item_type, original_id])
    ).encode("utf-8")).hexdigest()

    with _LOCK:
        data = _load()
        existing = next((r for r in data[QUEUE_KEY]
                         if isinstance(r, dict)
                         and r.get("dedupeKey") == dedupe_key
                         and _in_profile(r, profile)), None)
        if existing is not None:
            _audit(data, "propose_duplicate", info,
                   rule_id=existing.get("ruleId") or "",
                   item_id=existing["id"], decision=existing.get("decision"),
                   details={"status": existing.get("status")}, now=ts)
            _save(data)
            return {"ok": True, "duplicate": True, "item": _public(existing),
                    "decision": existing.get("decision"),
                    "message": "العنصر ده موجود بالفعل؛ مفيش رد مكرر"}

        text_norm = _norm_text(text)
        candidates = []
        for rule in data[RULES_KEY]:
            if not _in_profile(rule, profile):
                continue
            score, intents = _rule_match(rule, source, item_type,
                                         text_norm, item_in)
            if score is None:
                continue
            rank = (2 if rule.get("status") == "approved"
                    and not rule.get("paused") else
                    0 if rule.get("paused") else 1)
            candidates.append((rank, score, rule, intents))
        candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
        rule = candidates[0][2] if candidates else None
        matched_intents = candidates[0][3] if candidates else []

        knowledge_pool = _approved_knowledge(data, profile, rule)
        matched_knowledge, knowledge_score = _match_knowledge(
            knowledge_pool, text_norm)
        faq_or_intent = bool(matched_knowledge) or bool(matched_intents)
        supplied = str(_field(item_in, "proposedReply", "reply", "draftReply",
                              default="") or "").strip()

        reasons = []

        def reason(code, message):
            reasons.append({"code": code, "message": message})

        if rule is None:
            resolution = {
                "requestedMode": "draft", "resolvedMode": "draft",
                "effectiveMode": "draft", "origin": "no_rule",
                "sourceKey": _source_key(source),
                "platform": source.get("platform") or "", "type": item_type,
                "personal": personal, "forcedDraft": personal,
                "manualOnly": personal, "faqOrIntent": faq_or_intent,
                "reason": "no_matching_rule",
            }
            reason("no_matching_rule",
                   "مفيش قاعدة مطابقة للمصدر/النوع/الكلمات دي")
            effective_rule = {"replyStyle": {"maxChars": 500},
                              "language": "ar", "tone": "friendly"}
        else:
            resolution = _resolve_mode(rule, source, item_type, personal,
                                       faq_or_intent)
            effective_rule = rule
            if resolution["forcedDraft"]:
                reason("personal_manual",
                       "واتساب/ماسنجر الشخصي يدوي دائماً؛ اتفرض draft")
            elif resolution["origin"] == "safe_default":
                reason("safe_default",
                       "الوضع الافتراضي الآمن حسب الصفحة ونوع الرسالة")

        reply, confidence, reply_source = _build_reply(
            effective_rule, matched_knowledge, text_norm, supplied)
        if matched_knowledge:
            confidence = max(confidence, min(0.95, 0.8 + knowledge_score * 0.03)) \
                if reply_source == "knowledge" else confidence
            reason("knowledge_match",
                   "اتطابقت معرفة معتمدة: %s" % matched_knowledge.get("title"))
        if matched_intents:
            reason("intent_match", "نية مطابقة: %s" % ", ".join(matched_intents))

        categories = _escalation_categories(rule, text, text_norm)
        # حقائق مجهولة: سؤال فعلي من غير معرفة معتمدة تغطيه.
        asks_price = bool(_contains(text_norm, _PRICE_ASK))
        asks_availability = bool(_contains(text_norm, _AVAILABILITY_ASK))
        asks_link = bool(_contains(text_norm, _LINK_ASK))
        asks_policy = bool(_contains(text_norm, _POLICY_WORDS))
        is_question = bool(_contains(text_norm, _QUESTION_WORDS))
        matched_body_norm = _norm_text((matched_knowledge or {}).get("body"))
        if asks_price and not (matched_knowledge
                               and (matched_knowledge.get("price") is not None
                                    or _extract_prices(
                                        matched_knowledge.get("body")))):
            categories.append("unknown_price")
        if asks_availability and not _contains(
                matched_body_norm, ("متوفر", "متاح", "available", "in stock")):
            categories.append("unknown_availability")
        if asks_link and not (matched_knowledge
                              and matched_knowledge.get("links")):
            categories.append("unknown_link")
        if asks_policy and not _contains(matched_body_norm, _POLICY_WORDS):
            categories.append("unknown_policy")
        if is_question and not matched_knowledge and not categories \
                and not _contains(text_norm, INTENT_KEYWORDS["greeting"]) \
                and not _contains(text_norm, INTENT_KEYWORDS["thanks"]):
            categories.append("unknown_facts")
        # سؤال مكان/مواعيد/توصيل والمعرفة المطابقة لا تغطيه: حقيقة مجهولة.
        for intent_name in ("location", "hours", "delivery"):
            if _contains(text_norm, INTENT_KEYWORDS[intent_name]) \
                    and not _contains(matched_body_norm,
                                      INTENT_KEYWORDS[intent_name]):
                categories.append("unknown_facts")
        categories = sorted(set(categories))
        for category in categories:
            reason("escalate_" + category, "تصعيد لإنسان: %s" % category)

        reply_problems = _validate_reply_text(reply, knowledge_pool,
                                              matched_knowledge)
        for entry in reply_problems:
            reason(entry["code"], entry["message"])

        # نافذة مراسلة المنصة.
        window_expires = _parse_time(_field(
            item_in, "windowExpiresAt", "window_expires_at", default=None))
        last_inbound = _parse_time(_field(
            item_in, "lastInboundAt", "last_inbound_at", default=None))
        if window_expires is None and last_inbound is not None \
                and item_type == "message":
            window_hours = _num(_field(item_in, "windowHours",
                                       default=DEFAULT_MESSAGE_WINDOW_HOURS),
                                DEFAULT_MESSAGE_WINDOW_HOURS)
            window_expires = last_inbound + timedelta(hours=window_hours)
        window_expired = bool(window_expires
                              and window_expires.timestamp() <= ts)
        if window_expired:
            reason("messaging_window_expired",
                   "نافذة مراسلة المنصة انتهت؛ ممنوع الإرسال")

        # بوابات القاعدة: اعتماد/إيقاف/دور/ساعات/معدل.
        rule_approved = bool(rule and rule.get("status") == "approved"
                             and not rule.get("paused"))
        if rule and rule.get("paused"):
            reason("rule_paused", "القاعدة المطابقة موقوفة")
        elif rule and not rule_approved:
            reason("rule_not_approved",
                   "القاعدة لسه مسودة؛ الرد draft لحد الاعتماد")
        min_role = (rule or {}).get("minRole") or "editor"
        role_ok = ROLE_RANK[info["role"]] >= ROLE_RANK.get(min_role, 2)
        if rule and not role_ok:
            reason("min_role", "القاعدة محتاجة دور %s على الأقل" % min_role)
        within_hours = _within_operating_hours(rule, ts) if rule else True
        if rule and not within_hours:
            reason("outside_operating_hours", "بره ساعات تشغيل القاعدة")
        limited, rate_count, rate_limit = (False, 0, 0)
        if rule:
            limited, rate_count, rate_limit = _rate_limited(
                data, rule, profile, ts)
            if limited:
                reason("rate_limited",
                       "وصلنا حد الردود في الساعة (%d/%d)"
                       % (rate_count, rate_limit))

        resolved = resolution["resolvedMode"]
        if window_expired or resolved == "off" or (rule and rule.get("paused")) \
                or (rule and not role_ok) or reply_problems:
            decision = "blocked"
            if resolved == "off":
                reason("mode_off", "وضع الرد off لهذا المصدر/النوع")
        elif categories or rule is None:
            decision = "escalated"
        elif resolved == "auto" and rule_approved and within_hours \
                and not limited:
            decision = "auto_allowed"
        elif resolved == "auto" and (not within_hours or limited):
            decision = "blocked"
        else:
            decision = "draft"
        resolution["effectiveMode"] = (
            "auto" if decision == "auto_allowed" else
            "off" if resolved == "off" else "draft")
        if decision == "auto_allowed":
            reason("auto_allowed", "auto داخل قاعدة معتمدة ومن غير تصعيد")
            status_value = "approved"
        elif decision == "draft":
            status_value = "pending"
        else:
            status_value = "escalated"

        item = {
            "id": "rq" + secrets.token_hex(6), "profileId": profile,
            "ruleId": (rule or {}).get("id") or "",
            "ruleName": (rule or {}).get("name") or "",
            "decision": decision, "status": status_value,
            "modeResolution": resolution,
            "manualOnly": bool(personal), "requiresManual": bool(personal),
            "type": item_type, "source": source,
            "platform": source.get("platform") or "",
            "accountId": source.get("accountId") or "",
            "pageId": source.get("pageId") or "",
            "originalId": original_id,
            "originalText": _redact_text(text),
            "author": author, "postId": post_id,
            "contentId": str(_field(item_in, "contentId", default=post_id)
                             or ""),
            "proposedReply": reply, "finalReply": "",
            "replySource": reply_source, "confidence": round(confidence, 3),
            "reasons": reasons,
            "escalation": {"required": bool(categories)
                           or decision == "escalated",
                           "categories": categories},
            "matchedKnowledgeId": (matched_knowledge or {}).get("id") or "",
            "matchedIntents": matched_intents,
            "windowExpiresAt": _iso(int(window_expires.timestamp()))
                               if window_expires else "",
            "lastInboundAt": _iso(int(last_inbound.timestamp()))
                             if last_inbound else "",
            "dedupeKey": dedupe_key,
            "language": (rule or {}).get("language") or "ar",
            "tone": (rule or {}).get("tone") or "friendly",
            "autoApproved": decision == "auto_allowed",
            "approvedBy": ("rule:" + rule["id"]) if decision == "auto_allowed"
                          and rule else "",
            "approvedAt": _iso(ts) if decision == "auto_allowed" else "",
            "sentAt": "", "externalReplyId": "", "failure": "",
            "unknownOutcome": False, "retryAllowed": False,
            "createdAt": _iso(ts), "updatedAt": _iso(ts), "history": [],
        }
        _history(item, "proposed", info, ts,
                 {"decision": decision, "mode": resolution["effectiveMode"],
                  "categories": categories})
        data[QUEUE_KEY].append(item)
        _audit(data, "propose", info, rule_id=item["ruleId"],
               item_id=item["id"], decision=decision,
               details={"type": item_type, "platform": item["platform"],
                        "mode": resolution["effectiveMode"],
                        "origin": resolution["origin"],
                        "personal": personal, "categories": categories},
               now=ts)
        _save(data)
        return {"ok": True, "duplicate": False, "item": _public(item),
                "decision": decision,
                "modeResolution": copy.deepcopy(resolution),
                "message": {
                    "auto_allowed": "الرد مسموح تلقائياً داخل القاعدة المعتمدة",
                    "draft": "اتعملت مسودة رد للمراجعة",
                    "escalated": "اتصعّد العنصر لإنسان",
                    "blocked": "الرد محظور حالياً (شوف الأسباب)",
                }[decision]}


def list_queue(payload=None, actor=None):
    _info, profile, problem = _context(actor, "viewer")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        items = [r for r in data[QUEUE_KEY] if _in_profile(r, profile)]
        for key, field_name in (("status", "status"),
                                ("decision", "decision"),
                                ("ruleId", "ruleId"),
                                ("platform", "platform"),
                                ("type", "type")):
            wanted = str(payload.get(key) or "").strip()
            if wanted:
                items = [r for r in items
                         if str(r.get(field_name) or "") == wanted]
        limit = max(1, min(_int(payload.get("limit"), 100) or 100, 500))
        items = [_public(r) for r in items[-limit:]][::-1]
        return {"ok": True, "items": items, "total": len(items)}


def _find_item(data, payload, profile):
    return _find(data[QUEUE_KEY],
                 _field(payload, "id", "itemId", "queueId", default=""),
                 profile)


def approve_item(payload=None, actor=None, now=None):
    """اعتماد إرسال (admin/owner) مع تعديل اختياري وإعادة تحقق."""
    info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        item = _find_item(data, payload, profile)
        if item is None:
            return _err("not_found", "عنصر الطابور مش موجود")
        ts = _now_ts(now, payload)
        if item.get("status") == "unknown_outcome":
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ لازم قراءة رجوعية قبل أي إعادة",
                        item=_public(item))
        if item.get("status") not in ("pending", "escalated", "approved"):
            return _err("invalid_status",
                        "العنصر في حالة %s ولا يمكن اعتماده"
                        % item.get("status"), item=_public(item))
        resolution = item.get("modeResolution") or {}
        if resolution.get("resolvedMode") == "off":
            return _err("mode_off",
                        "وضع الرد off لهذا المصدر/النوع؛ الاعتماد محظور",
                        item=_public(item))
        expires = _parse_time(item.get("windowExpiresAt"))
        if expires and expires.timestamp() <= ts:
            item["status"] = "escalated"
            item["decision"] = "blocked"
            _history(item, "window_expired", info, ts)
            _audit(data, "approve_blocked_window", info,
                   rule_id=item.get("ruleId"), item_id=item["id"],
                   decision="blocked", now=ts)
            _save(data)
            return _err("messaging_window_expired",
                        "نافذة مراسلة المنصة انتهت؛ ممنوع الإرسال",
                        item=_public(item))
        edited = _field(payload, "editedReply", "reply", "finalReply",
                        "proposedReply", default=None)
        final = _redact_text(edited) if edited is not None \
            else item.get("proposedReply") or ""
        rule = _find(data[RULES_KEY], item.get("ruleId"), profile)
        max_chars = int(((rule or {}).get("replyStyle") or {})
                        .get("maxChars") or 500)
        final = _truncate(final, max_chars)
        if not final:
            return _err("validation", "نص الرد فاضي")
        pool = _approved_knowledge(data, profile, rule)
        matched = _find(data[KNOWLEDGE_KEY],
                        item.get("matchedKnowledgeId"), profile)
        problems = _validate_reply_text(final, pool, matched)
        if problems:
            return _err("unknown_facts",
                        "الرد فيه سعر/رابط/ادعاء مش في المعرفة المعتمدة",
                        errors=problems, item=_public(item))
        item["finalReply"] = final
        if edited is not None:
            item["proposedReply"] = final
        item["status"] = "approved"
        item["approvedBy"] = info["id"]
        item["approvedAt"] = _iso(ts)
        item["retryAllowed"] = True
        _history(item, "approved", info, ts,
                 {"edited": edited is not None,
                  "manualOnly": bool(item.get("manualOnly"))})
        _audit(data, "item_approved", info, rule_id=item.get("ruleId"),
               item_id=item["id"], decision=item.get("decision"), now=ts)
        _save(data)
        return {"ok": True, "item": _public(item),
                "message": "اتعتمد الرد وجاهز للتنفيذ عند المنسّق"}


def reject_item(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        item = _find_item(data, payload, profile)
        if item is None:
            return _err("not_found", "عنصر الطابور مش موجود")
        if item.get("status") in ("sent", "unknown_outcome", "rejected"):
            return _err("invalid_status",
                        "العنصر في حالة %s ولا يمكن رفضه"
                        % item.get("status"), item=_public(item))
        ts = _now_ts(now, payload)
        item["status"] = "rejected"
        _history(item, "rejected", info, ts,
                 {"reason": _redact_text(payload.get("reason") or "", 300)})
        _audit(data, "item_rejected", info, rule_id=item.get("ruleId"),
               item_id=item["id"], decision=item.get("decision"), now=ts)
        _save(data)
        return {"ok": True, "item": _public(item), "message": "اترفض العنصر"}


def mark_sent(payload=None, actor=None, now=None):
    """نتيجة محوّل المنسّق: اتبعت، أو unknownOutcome لو النتيجة غامضة."""
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        item = _find_item(data, payload, profile)
        if item is None:
            return _err("not_found", "عنصر الطابور مش موجود")
        ts = _now_ts(now, payload)
        if item.get("status") == "unknown_outcome":
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ ممنوع إعادة الإرسال قبل القراءة الرجوعية",
                        item=_public(item))
        if item.get("status") != "approved":
            return _err("invalid_status",
                        "الإرسال مسموح فقط لعنصر معتمد/auto_allowed",
                        item=_public(item))
        expires = _parse_time(item.get("windowExpiresAt"))
        if expires and expires.timestamp() <= ts:
            item["status"] = "escalated"
            item["decision"] = "blocked"
            _history(item, "window_expired", info, ts)
            _save(data)
            return _err("messaging_window_expired",
                        "نافذة مراسلة المنصة انتهت؛ ممنوع الإرسال",
                        item=_public(item))
        unknown = _bool(_field(payload, "unknownOutcome", "unknown_outcome"))
        external_id = str(_field(payload, "externalReplyId", "externalId",
                                 "messageId", "replyId", default="")
                          or "").strip()
        if unknown:
            item["status"] = "unknown_outcome"
            item["unknownOutcome"] = True
            item["retryAllowed"] = False
            if external_id:
                item["externalReplyId"] = external_id[:200]
            _history(item, "unknown_outcome", info, ts)
            _audit(data, "item_unknown_outcome", info,
                   rule_id=item.get("ruleId"), item_id=item["id"],
                   decision=item.get("decision"), now=ts)
            _save(data)
            return {"ok": True, "item": _public(item),
                    "message": "النتيجة غير مؤكدة؛ الإعادة محظورة لحد القراءة الرجوعية"}
        item["status"] = "sent"
        item["sentAt"] = _iso(ts)
        item["unknownOutcome"] = False
        item["retryAllowed"] = False
        if external_id:
            item["externalReplyId"] = external_id[:200]
        if not item.get("finalReply"):
            item["finalReply"] = item.get("proposedReply") or ""
        _history(item, "sent", info, ts,
                 {"externalReplyId": item.get("externalReplyId") or ""})
        _audit(data, "item_sent", info, rule_id=item.get("ruleId"),
               item_id=item["id"], decision=item.get("decision"), now=ts)
        _save(data)
        return {"ok": True, "item": _public(item), "message": "اتسجل الإرسال"}


def mark_failed(payload=None, actor=None, now=None):
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        item = _find_item(data, payload, profile)
        if item is None:
            return _err("not_found", "عنصر الطابور مش موجود")
        if item.get("status") == "unknown_outcome":
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ لازم قراءة رجوعية الأول",
                        item=_public(item))
        if item.get("status") not in ("approved", "pending", "escalated"):
            return _err("invalid_status",
                        "العنصر في حالة %s" % item.get("status"),
                        item=_public(item))
        ts = _now_ts(now, payload)
        failure = _redact_text(_field(payload, "error", "message", "reason",
                                      default="فشل الإرسال"), 500)
        if _bool(_field(payload, "unknownOutcome", "unknown_outcome")):
            item["status"] = "unknown_outcome"
            item["unknownOutcome"] = True
            item["retryAllowed"] = False
            item["failure"] = failure
            _history(item, "unknown_outcome", info, ts, {"error": failure})
            _audit(data, "item_unknown_outcome", info,
                   rule_id=item.get("ruleId"), item_id=item["id"],
                   decision=item.get("decision"), now=ts)
            _save(data)
            return {"ok": True, "item": _public(item),
                    "message": "النتيجة غير مؤكدة؛ الإعادة محظورة"}
        item["status"] = "failed"
        item["failure"] = failure
        item["retryAllowed"] = True
        _history(item, "failed", info, ts, {"error": failure})
        _audit(data, "item_failed", info, rule_id=item.get("ruleId"),
               item_id=item["id"], decision=item.get("decision"), now=ts)
        _save(data)
        return {"ok": True, "item": _public(item), "message": "اتسجل الفشل"}


def resolve_unknown(payload=None, actor=None, now=None):
    """قراءة رجوعية: found -> sent؛ not_found -> approved جاهز إعادة آمنة."""
    info, profile, problem = _context(actor, "editor")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    outcome = str(_field(payload, "outcome", "result", "readback",
                         default="") or "").strip().lower()
    if outcome in ("found", "sent", "exists", "confirmed"):
        found = True
    elif outcome in ("not_found", "notfound", "not_sent", "missing", "absent"):
        found = False
    elif payload.get("found") is not None:
        found = _bool(payload.get("found"))
    else:
        return _err("validation", "حدد outcome: found أو not_found")
    with _LOCK:
        data = _load()
        item = _find_item(data, payload, profile)
        if item is None:
            return _err("not_found", "عنصر الطابور مش موجود")
        if item.get("status") != "unknown_outcome":
            return _err("invalid_status",
                        "العنصر مش في حالة unknown_outcome",
                        item=_public(item))
        ts = _now_ts(now, payload)
        external_id = str(_field(payload, "externalReplyId", "externalId",
                                 "messageId", default="") or "").strip()
        if external_id:
            item["externalReplyId"] = external_id[:200]
        item["unknownOutcome"] = False
        if found:
            item["status"] = "sent"
            item["sentAt"] = item.get("sentAt") or _iso(ts)
            item["retryAllowed"] = False
            if not item.get("finalReply"):
                item["finalReply"] = item.get("proposedReply") or ""
            message = "القراءة الرجوعية أكدت الإرسال"
        else:
            item["status"] = "approved"
            item["retryAllowed"] = True
            message = "القراءة الرجوعية أكدت عدم الإرسال؛ الإعادة آمنة دلوقتي"
        _history(item, "unknown_resolved", info, ts,
                 {"outcome": "found" if found else "not_found"})
        _audit(data, "item_unknown_resolved", info,
               rule_id=item.get("ruleId"), item_id=item["id"],
               decision=item.get("decision"),
               details={"outcome": "found" if found else "not_found"}, now=ts)
        _save(data)
        return {"ok": True, "item": _public(item), "message": message}


def audit_log(payload=None, actor=None):
    _info, profile, problem = _context(actor, "admin")
    if problem:
        return problem
    payload = payload if isinstance(payload, dict) else {}
    with _LOCK:
        data = _load()
        items = [r for r in data[AUDIT_KEY] if _in_profile(r, profile)]
        limit = max(1, min(_int(payload.get("limit"), 100) or 100, 500))
        items = [_public(r) for r in items[-limit:]][::-1]
        return {"ok": True, "items": items, "total": len(items)}
