"""سياسة وخط أتمتة التوليد والنشر داخل Social Counter.

المبدأ الحاكم (اختيار محمد): «توليد ونشر تلقائي بمساعدة أدوات الذكاء»
لكن تلقائي **فقط داخل قواعد وحدود يوافق عليها**. أي شيء خارج القاعدة
يقف (needs_approval) أو يُحظر (blocked)؛ لا يوجد هنا أي تنفيذ فعلي:
لا توليد، لا نشر، لا صرف، لا شبكة. المنسّق/orchestrator ينفّذ المراحل
الموصوفة في ``pipeline_stages()`` ويبلّغ النتائج عبر
``transition_run()`` / ``mark_failure()``، والسياسة هنا تحكم قبل وبعد.

التخزين: snapshot مساحة العمل الحالية فقط
(``providers.store.load_snapshot/save_snapshot``) تحت المفاتيح:
- ``automation_rules``: قواعد الأتمتة.
- ``automation_runs``: تشغيلات/عناصر مقترحة وحالتها ومراحلها.
- ``automation_audit``: أحداث تدقيق (من غير أي أسرار).

Actor موثوق يمرّره المنسّق من جلسة المستخدم المحلي، شكله
``{id, username, role, profileId}`` والأدوار viewer/editor/admin/owner.
لا يُقرأ actor من payload أبداً (حتى لا يزوّر العميل دوره). دور
``system`` داخلي فقط لجدولة المنسّق: يقدر ينشئ/يتابع تشغيلات داخل
قاعدة معتمدة، ولا يقدر ينشئ/يعتمد/يعدّل/يقتل قاعدة.

كل الدوال العامة ترجع dict فيه ``ok`` على الأقل، ورسائل عربية.
لا تُحفظ مفاتيح/توكنات/كلمات مرور في القواعد أو التشغيلات أو التدقيق:
أي حقل اسمه يوحي بسر يُحذف، وقيم Bearer/sk-... تُخفى، وباراميترات
التوكن في الروابط تُشال.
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

RULES_KEY = "automation_rules"
RUNS_KEY = "automation_runs"
AUDIT_KEY = "automation_audit"

ROLES = ("viewer", "editor", "admin", "owner")
ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4, "system": 2}
RULE_STATUSES = ("draft", "approved", "paused", "killed")
RUN_STATUSES = ("queued", "running", "awaiting_approval", "paused", "blocked",
                "failed", "unknown_outcome", "published", "completed",
                "rejected", "cancelled", "skipped")
TERMINAL_RUN_STATUSES = ("completed", "rejected", "cancelled", "skipped")
COUNTED_RUN_STATUSES = ("queued", "running", "paused", "published",
                        "completed", "unknown_outcome")
CONTENT_TYPES = ("post", "photo", "reel", "video", "story", "carousel",
                 "text", "link", "news", "comment_reply")
_CONTENT_ALIASES = {"image": "photo", "picture": "photo", "reels": "reel",
                    "short": "reel", "shorts": "reel", "article": "post",
                    "comment": "comment_reply", "reply": "comment_reply"}
# أفعال لا تنفّذها الأتمتة أبداً مهما كانت القاعدة.
NEVER_AUTO_ACTIONS = {"delete", "security", "account", "connect", "install",
                      "enable", "link", "setup", "disconnect", "password"}
TRANSIENT_FAILURES = {"rate_limit", "provider_5xx", "provider_unavailable",
                      "network", "timeout", "temporary", "overloaded"}
UNKNOWN_FAILURES = {"unknown_outcome", "unknown", "publish_timeout",
                    "publish_network", "ambiguous"}

_LOCK = threading.RLock()
_SECRET_WORDS = ("password", "passwd", "token", "secret", "api_key", "apikey",
                 "cookie", "authorization", "webhook", "private_key",
                 "credential", "session")
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]+|\b(sk-[A-Za-z0-9_\-]{8,})"
    r"|\b(EAA[A-Za-z0-9]{20,})")
_DAY_NAMES = {"mon": 0, "monday": 0, "tue": 1, "tuesday": 1, "wed": 2,
              "wednesday": 2, "thu": 3, "thursday": 3, "fri": 4,
              "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
              "الاثنين": 0, "الإثنين": 0, "الثلاثاء": 1, "الأربعاء": 2,
              "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6}

# ---------------------------------------------------------------------------
# مراحل الخط وربطها بقدرات التطبيق الحالية (وصف فقط — لا تنفيذ هنا)
# ---------------------------------------------------------------------------
STAGES = (
    {"id": "idea_source", "labelAr": "الفكرة/المصدر",
     "capabilityIds": ["internal:chat", "internal:memory"],
     "toolIds": ["chat", "memory"], "pluginIds": [],
     "routeHints": ["/chat", "/memory/search"], "specialistRole": "researcher",
     "approvalGate": "policy", "costRisk": "low",
     "inputs": ["topic", "sources"], "outputs": ["idea", "sourceLinks"],
     "note": "اختيار موضوع/مصدر داخل topics/sources في القاعدة فقط."},
    {"id": "research_verify", "labelAr": "البحث والتحقق",
     "capabilityIds": ["internal:chat", "meta:fb_comments"],
     "toolIds": ["chat", "facebook", "meta"], "pluginIds": [],
     "routeHints": ["/chat"], "specialistRole": "researcher",
     "approvalGate": "policy", "costRisk": "low",
     "inputs": ["idea", "sourceLinks"],
     "outputs": ["facts", "verificationStatus", "sourceLink"],
     "note": "تحقق من المصدر والتاريخ؛ الادعاء الحساس/غير المؤكد يقف للموافقة."},
    {"id": "script_caption_hashtags", "labelAr": "السكريبت/الكابشن/الهاشتاجات",
     "capabilityIds": ["internal:chat", "publish_assistant.caption"],
     "toolIds": ["chat"], "pluginIds": [],
     "routeHints": ["/chat", "/assistant/publish/caption"],
     "specialistRole": "writer", "approvalGate": "policy", "costRisk": "low",
     "inputs": ["facts", "language", "dialect", "hashtags"],
     "outputs": ["caption", "script", "hashtags", "aiDisclosure"],
     "note": "لغة/لهجة القاعدة، هاشتاجاتها، وإفصاح الذكاء الاصطناعي."},
    {"id": "media_generation", "labelAr": "توليد الميديا",
     "capabilityIds": ["internal:studio_image", "internal:studio_video"],
     "toolIds": ["image", "video"], "pluginIds": [],
     "routeHints": ["/studio/generate"], "specialistRole": "designer",
     "approvalGate": "policy_budget", "costRisk": "paid_or_credits",
     "inputs": ["script", "contentType"], "outputs": ["mediaPath", "mediaKind"],
     "note": "الميديا لازم تبيّن الموضوع نفسه؛ التكلفة داخل سقف القاعدة."},
    {"id": "review", "labelAr": "المراجعة والجودة",
     "capabilityIds": ["internal:chat", "orchestrator.reviewer"],
     "toolIds": ["chat"], "pluginIds": [], "routeHints": ["/chat"],
     "specialistRole": "reviewer", "approvalGate": "quality_checks",
     "costRisk": "low", "inputs": ["caption", "mediaPath", "facts"],
     "outputs": ["qualityReport", "flags"],
     "note": "تكرار/مصدر/ملصق AI/حساسية/مطابقة الميديا للموضوع."},
    {"id": "adaptation", "labelAr": "تكييف المنصة",
     "capabilityIds": ["publish_api.save_post", "internal:publish_draft"],
     "toolIds": ["publish"], "pluginIds": [],
     "routeHints": ["/posts/save", "/assistant/publish/preview"],
     "specialistRole": "publisher", "approvalGate": "policy",
     "costRisk": "none", "inputs": ["caption", "mediaPath", "platform"],
     "outputs": ["adaptedDraft"], "note": "مسودة مكيّفة للمنصة/الحساب/الصفحة المسموحة."},
    {"id": "schedule_publish", "labelAr": "الجدولة/النشر",
     "capabilityIds": ["internal:facebook_publish", "internal:publish_schedule",
                       "publish_assistant.create", "publish_assistant.publish",
                       "publish_assistant.run_due", "meta:fb_publish"],
     "toolIds": ["publish", "facebook"], "pluginIds": ["facebook"],
     "routeHints": ["/assistant/publish/create", "/assistant/publish/go",
                    "/assistant/publish/run-due", "/publish"],
     "specialistRole": "publisher", "approvalGate": "policy_and_ai_label",
     "costRisk": "none", "inputs": ["adaptedDraft", "scheduledAt"],
     "outputs": ["postId", "permalink"],
     "note": "نتيجة غير مؤكدة = unknown_outcome من غير إعادة تلقائية؛ لازم قراءة رجوعية."},
    {"id": "story_companion", "labelAr": "قصة مرافقة",
     "capabilityIds": ["facebook_story"], "toolIds": ["facebook", "publish"],
     "pluginIds": ["facebook"], "routeHints": [],
     "specialistRole": "publisher", "approvalGate": "policy",
     "costRisk": "none", "inputs": ["mediaPath", "headline"],
     "outputs": ["storyId", "storyLink"], "adapterStatus": "adapter_missing",
     "note": "لا يوجد محوّل نشر قصص في التطبيق حالياً؛ لو القاعدة تطلب قصة والregistry لا يثبت قدرة قصص، السياسة تقف بخطوة إعداد."},
    {"id": "verify_live", "labelAr": "التحقق أن المنشور حي",
     "capabilityIds": ["meta:fb_insights", "publish_assistant.history",
                       "internal:content_reports"],
     "toolIds": ["facebook", "meta"], "pluginIds": ["facebook"],
     "routeHints": ["/assistant/publish/history", "/reports"],
     "specialistRole": "analyst", "approvalGate": "readback",
     "costRisk": "none", "inputs": ["postId"], "outputs": ["permalink", "live"],
     "note": "قراءة رجوعية للرابط/المعرّف قبل اعتبار النشر ناجحاً."},
    {"id": "comments_analytics", "labelAr": "التعليقات والأرقام",
     "capabilityIds": ["meta:fb_comments", "meta:fb_reply",
                       "meta:fb_insights", "internal:content_reports"],
     "toolIds": ["facebook", "meta"], "pluginIds": ["facebook"],
     "routeHints": ["/meta", "/reports"], "specialistRole": "comments",
     "approvalGate": "comment_reply_policy", "costRisk": "none",
     "inputs": ["postId", "commentReplyPolicy"],
     "outputs": ["commentReplies", "analytics"],
     "note": "الرد التلقائي فقط لو commentReplyPolicy تسمح صراحة؛ الافتراضي مسودة."},
    {"id": "report", "labelAr": "التقرير",
     "capabilityIds": ["internal:content_reports", "internal:automation"],
     "toolIds": ["chat", "memory"], "pluginIds": [],
     "routeHints": ["/reports", "/reports/auto"],
     "specialistRole": "manager", "approvalGate": "none", "costRisk": "none",
     "inputs": ["runRecord"], "outputs": ["report"],
     "note": "ملخص للمنسّق/المستخدم: روابط، تكلفة، أخطاء، خطوة تالية."},
)
STAGE_IDS = tuple(stage["id"] for stage in STAGES)

_MATERIAL_FIELDS = ("topics", "sources", "platforms", "accounts", "pages",
                    "contentTypes", "scheduleWindows", "timezone",
                    "maxPostsPerDay", "minSpacingMinutes", "language",
                    "dialect", "requireSourceLink", "hashtags",
                    "minHashtags", "storyCompanion", "requireAiLabel",
                    "aiDisclosure", "duplicateCheck", "qualityChecks",
                    "budgetCapPerRun", "budgetCapPerDay", "budgetCurrency",
                    "allowedProviders", "allowedTools", "allowedPlugins",
                    "retryLimit", "commentReplyPolicy")


# ---------------------------------------------------------------------------
# أدوات صغيرة: تنظيف، actor، وقت
# ---------------------------------------------------------------------------
def _now_ts(now=None):
    if now is None:
        return int(time.time())
    parsed = _parse_time(now)
    return int(parsed.timestamp()) if parsed else int(time.time())


def _iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _parse_time(value):
    """epoch أو ISO-8601 أو datetime -> datetime واعٍ بالمنطقة، أو None."""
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


def _tz(name):
    name = str(name or "Africa/Cairo").strip() or "Africa/Cairo"
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:  # noqa: BLE001 - اسم/بيانات منطقة غير متاحة
            pass
    if name.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    match = re.match(r"^(?:UTC|GMT)([+-])(\d{1,2})(?::?(\d{2}))?$", name.upper())
    if match:
        sign = 1 if match.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(match.group(2)),
                                         minutes=int(match.group(3) or 0)))
    # احتياطي محافظ لمصر شتاءً لو tzdata غير موجودة على الجهاز.
    return timezone(timedelta(hours=2))


def _valid_timezone(name):
    name = str(name or "").strip()
    if not name:
        return False
    if name.upper() in ("UTC", "GMT", "Z") or re.match(
            r"^(?:UTC|GMT)[+-]\d{1,2}(?::?\d{2})?$", name.upper()):
        return True
    if ZoneInfo is None:
        return bool(re.match(r"^[A-Za-z_]+/[A-Za-z_]+$", name))
    try:
        ZoneInfo(name)
        return True
    except Exception:  # noqa: BLE001
        return False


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


def _sanitize(value, depth=0):
    """نسخة آمنة للتخزين/العرض: لا أسرار، ونصوص محدودة الطول."""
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
        text = _SECRET_VALUE_RE.sub(
            lambda m: (m.group(1) + "[محذوف]") if m.group(1) else "[محذوف]",
            value)
        if text.startswith(("http://", "https://")):
            text = _clean_url(text)
        return text[:4000]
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


def _require_actor(actor, minimum="viewer"):
    info = normalize_actor(actor)
    if info is None:
        return None, _err("unauthorized",
                          "لازم مستخدم محلي مسجّل دخوله؛ الأتمتة لا تعمل من غير هوية")
    if ROLE_RANK[info["role"]] < ROLE_RANK[minimum]:
        return None, _err("forbidden",
                          "دور %s لا يسمح بهذا الإجراء" % info["role"])
    return info, None


def _is_admin(info):
    return info and info["role"] in ("admin", "owner")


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
        number = float(value)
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


# ---------------------------------------------------------------------------
# التخزين والتدقيق
# ---------------------------------------------------------------------------
def _load():
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    for key in (RULES_KEY, RUNS_KEY, AUDIT_KEY):
        if not isinstance(data.get(key), list):
            data[key] = []
    return data


def _save(data):
    data[RULES_KEY] = data.get(RULES_KEY, [])[-200:]
    data[RUNS_KEY] = data.get(RUNS_KEY, [])[-1000:]
    data[AUDIT_KEY] = data.get(AUDIT_KEY, [])[-1000:]
    store.save_snapshot(data)


def _audit(data, action, actor=None, rule_id="", run_id="", decision="",
           details=None, now=None):
    info = normalize_actor(actor) or {}
    event = {
        "id": "ae" + secrets.token_hex(6), "ts": _now_ts(now),
        "at": _iso(_now_ts(now)), "action": str(action)[:80],
        "actorId": info.get("id") or "", "actorUsername": info.get("username") or "",
        "actorRole": info.get("role") or "", "profileId": info.get("profileId") or "",
        "ruleId": str(rule_id or ""), "runId": str(run_id or ""),
        "decision": str(decision or ""), "details": _sanitize(details or {}),
    }
    data[AUDIT_KEY].append(event)
    return copy.deepcopy(event)


def _find_rule(data, rule_id):
    wanted = str(rule_id or "").strip()
    return next((r for r in data[RULES_KEY]
                 if isinstance(r, dict) and r.get("id") == wanted), None)


def _find_run(data, run_id):
    wanted = str(run_id or "").strip()
    return next((r for r in data[RUNS_KEY]
                 if isinstance(r, dict) and r.get("id") == wanted), None)


def _scope_problem(info, rule):
    """المحرر/المشاهد داخل بروفايله فقط؛ الأدمن/المالك/system أوسع."""
    if _is_admin(info) or info["role"] == "system":
        return None
    rule_profile = str(rule.get("profileId") or "").strip()
    if rule_profile and info.get("profileId") \
            and rule_profile != info["profileId"]:
        return _err("forbidden", "القاعدة دي خارج مساحة/بروفايل المستخدم")
    return None


# ---------------------------------------------------------------------------
# مخطط القاعدة: تطبيع وتحقق
# ---------------------------------------------------------------------------
def _normalize_windows(raw):
    windows, errors = [], []
    for entry in _as_list(raw):
        if not isinstance(entry, dict):
            errors.append({"field": "scheduleWindows", "code": "invalid_window",
                           "message": "كل نافذة جدولة لازم تكون {days,start,end}"})
            continue
        days = []
        for day in _as_list(_field(entry, "days", "weekdays", default=[])):
            if isinstance(day, int) and not isinstance(day, bool) \
                    and 0 <= day <= 6:
                value = day
            else:
                value = _DAY_NAMES.get(str(day).strip().lower())
            if value is None:
                errors.append({"field": "scheduleWindows.days",
                               "code": "invalid_day",
                               "message": "اليوم غير معروف (0=الاثنين ... 6=الأحد)"})
            elif value not in days:
                days.append(value)
        start = str(_field(entry, "start", "from", default="09:00")).strip()
        end = str(_field(entry, "end", "to", default="21:00")).strip()
        for label, value in (("start", start), ("end", end)):
            if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", value):
                errors.append({"field": "scheduleWindows." + label,
                               "code": "invalid_time",
                               "message": "الوقت لازم يكون HH:MM بنظام 24 ساعة"})
        windows.append({"days": sorted(days) if days else list(range(7)),
                        "start": start, "end": end})
    return windows, errors


def _normalize_comment_policy(raw):
    if isinstance(raw, str):
        raw = {"mode": raw}
    raw = raw if isinstance(raw, dict) else {}
    mode = str(raw.get("mode") or "draft_only").strip().lower()
    if mode not in ("off", "draft_only", "auto_within_rule"):
        mode = "draft_only"
    return {
        "mode": mode,
        "requireApproval": _bool(raw.get("requireApproval"),
                                 mode != "auto_within_rule"),
        "maxPerDay": max(0, min(_int(raw.get("maxPerDay"), 10), 200)),
        "language": str(raw.get("language") or "").strip().lower()[:20],
        "dialect": str(raw.get("dialect") or "").strip()[:40],
        "topics": _str_list(raw.get("topics")),
    }


def _normalize_quality(raw, duplicate_default=True):
    raw = raw if isinstance(raw, dict) else {}
    return {
        "duplicateCheck": _bool(raw.get("duplicateCheck"), duplicate_default),
        "duplicateWindowDays": max(1, min(_int(raw.get("duplicateWindowDays"), 7), 90)),
        "requireFactCheck": _bool(raw.get("requireFactCheck"), True),
        "requireMediaMatchesTopic": _bool(raw.get("requireMediaMatchesTopic"), True),
        "minCaptionChars": max(0, min(_int(raw.get("minCaptionChars"), 20), 2000)),
        "maxHashtags": max(0, min(_int(raw.get("maxHashtags"), 10), 50)),
        "blockSensitiveClaims": _bool(raw.get("blockSensitiveClaims"), True),
        "requireHumanReviewForSensitive": _bool(
            raw.get("requireHumanReviewForSensitive"), True),
    }


def normalize_rule(payload, existing=None, actor=None, now=None):
    """يطبّع قاعدة خام إلى المخطط الكامل. يرجع (rule, errors, warnings).

    لا يمنح اعتماداً: الحالة/التفعيل/الاعتماد تُضبط من دوال الإدارة فقط،
    إلا لو القاعدة موجودة أصلاً فيُحفظ وضعها حتى يقرر المحدّث غير ذلك.
    """
    payload = payload if isinstance(payload, dict) else {}
    # قبول {rule: {...}} من المنسّق
    if isinstance(payload.get("rule"), dict):
        merged = dict(payload["rule"])
        merged.update({k: v for k, v in payload.items() if k != "rule"})
        payload = merged
    base = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    errors, warnings = [], []

    def pick(name, *aliases, default=None):
        value = _field(payload, name, *aliases)
        if value is not None:
            return value
        if name in base:
            return base[name]
        return default

    schedule = payload.get("schedule") if isinstance(payload.get("schedule"), dict) else {}
    raw_windows = _field(payload, "scheduleWindows", "windows")
    if raw_windows is None:
        raw_windows = schedule.get("windows")
    if raw_windows is None:
        raw_windows = base.get("scheduleWindows")
    if raw_windows is None:
        raw_windows = [{"days": list(range(7)), "start": "09:00", "end": "21:00"}]
    windows, window_errors = _normalize_windows(raw_windows)
    errors.extend(window_errors)
    tz_name = str(_field(payload, "timezone", "timeZone")
                  or schedule.get("timezone")
                  or base.get("timezone") or "Africa/Cairo").strip()
    if not _valid_timezone(tz_name):
        errors.append({"field": "timezone", "code": "invalid_timezone",
                       "message": "المنطقة الزمنية غير معروفة: %s" % tz_name})

    content_types = []
    for raw_type in _str_list(pick("contentTypes", "content_types",
                                   default=["post"]), lower=True):
        value = _CONTENT_ALIASES.get(raw_type, raw_type)
        if value not in CONTENT_TYPES:
            errors.append({"field": "contentTypes", "code": "invalid_content_type",
                           "message": "نوع محتوى غير معروف: %s" % raw_type})
        elif value not in content_types:
            content_types.append(value)

    max_posts = _int(pick("maxPostsPerDay", "max_posts_per_day", default=3), None)
    spacing = _int(pick("minSpacingMinutes", "min_spacing_minutes", default=180), None)
    cap_run = _num(pick("budgetCapPerRun", "budget_cap_per_run", default=0.5), None)
    cap_day = _num(pick("budgetCapPerDay", "budget_cap_per_day", default=2.0), None)
    retry_limit = _int(pick("retryLimit", "retry_limit", default=2), None)
    for field_name, value, low, high in (
            ("maxPostsPerDay", max_posts, 1, 100),
            ("minSpacingMinutes", spacing, 0, 7 * 24 * 60),
            ("budgetCapPerRun", cap_run, 0, 100000),
            ("budgetCapPerDay", cap_day, 0, 1000000),
            ("retryLimit", retry_limit, 0, 5)):
        if value is None or value < low or value > high:
            errors.append({"field": field_name, "code": "out_of_range",
                           "message": "%s لازم يكون بين %s و%s"
                                      % (field_name, low, high)})
    if cap_run is not None and cap_day is not None and cap_day < cap_run:
        warnings.append("سقف اليوم أقل من سقف التشغيل الواحد؛ سقف اليوم هو الحاكم فعلياً")

    name = str(pick("name", default="") or "").strip()[:160]
    if not name:
        errors.append({"field": "name", "code": "required",
                       "message": "اسم القاعدة مطلوب"})
    duplicate = _bool(pick("duplicateCheck", default=True), True)
    quality = _normalize_quality(pick("qualityChecks", default={}), duplicate)
    duplicate = quality["duplicateCheck"]

    info = normalize_actor(actor) or {}
    ts = _now_ts(now)
    rule = {
        "id": str(base.get("id") or payload.get("id") or "").strip()
              or ("ar" + secrets.token_hex(6)),
        "name": name,
        "description": str(pick("description", default="") or "").strip()[:1000],
        "status": base.get("status") if base.get("status") in RULE_STATUSES else "draft",
        "enabled": bool(base.get("enabled")) if base else False,
        "killSwitch": bool(base.get("killSwitch")) if base else False,
        "topics": _str_list(pick("topics", default=[])),
        "sources": _str_list(pick("sources", default=[])),
        "platforms": _str_list(pick("platforms", default=[]), lower=True),
        "accounts": _str_list(pick("accounts", "accountIds", default=[])),
        "pages": _str_list(pick("pages", "pageIds", default=[])),
        "contentTypes": content_types,
        "scheduleWindows": windows,
        "timezone": tz_name,
        "maxPostsPerDay": max_posts if max_posts is not None else 3,
        "minSpacingMinutes": spacing if spacing is not None else 180,
        "language": str(pick("language", default="ar") or "ar").strip().lower()[:20],
        "dialect": str(pick("dialect", default="ar-EG") or "").strip()[:40],
        "requireSourceLink": _bool(pick("requireSourceLink", default=True), True),
        "hashtags": ["#" + tag.lstrip("#") for tag in
                     _str_list(pick("hashtags", default=[]))],
        "minHashtags": max(0, min(_int(pick("minHashtags", default=1), 1), 30)),
        "storyCompanion": _bool(pick("storyCompanion", default=False), False),
        "requireAiLabel": _bool(pick("requireAiLabel", default=True), True),
        "aiDisclosure": str(pick("aiDisclosure",
                                 default="محتوى مولّد بمساعدة الذكاء الاصطناعي")
                            or "").strip()[:300],
        "duplicateCheck": duplicate,
        "qualityChecks": quality,
        "budgetCapPerRun": cap_run if cap_run is not None else 0.5,
        "budgetCapPerDay": cap_day if cap_day is not None else 2.0,
        "budgetCurrency": str(pick("budgetCurrency", default="USD")
                              or "USD").strip().upper()[:8],
        "allowedProviders": _str_list(pick("allowedProviders", "providers",
                                           default=[]), lower=True),
        "allowedTools": _str_list(pick("allowedTools", "tools", default=[]),
                                  lower=True),
        "allowedPlugins": _str_list(pick("allowedPlugins", "plugins",
                                         default=[]), lower=True),
        "retryLimit": retry_limit if retry_limit is not None else 2,
        "commentReplyPolicy": _normalize_comment_policy(
            pick("commentReplyPolicy", default={})),
        "profileId": str(base.get("profileId") or info.get("profileId") or ""),
        "createdBy": str(base.get("createdBy") or info.get("id") or ""),
        "createdByUsername": str(base.get("createdByUsername")
                                 or info.get("username") or ""),
        "createdAt": int(base.get("createdAt") or ts),
        "updatedAt": ts,
        "approvedBy": str(base.get("approvedBy") or ""),
        "approvedByUsername": str(base.get("approvedByUsername") or ""),
        "approvedAt": int(base.get("approvedAt") or 0),
        "version": int(base.get("version") or 1),
    }
    if not rule["requireAiLabel"]:
        warnings.append("ملصق/إفصاح الذكاء الاصطناعي غير مطلوب في القاعدة؛ المنصات قد تطلبه للمحتوى المولّد")
    if not rule["requireSourceLink"]:
        warnings.append("رابط المصدر غير مطلوب؛ لا تستخدم هذا للأخبار")
    return _sanitize(rule), errors, warnings


def approval_readiness(rule):
    """ما ينقص القاعدة قبل اعتمادها للتشغيل التلقائي (أخطاء عربية)."""
    problems = []
    if not rule.get("topics") and not rule.get("sources"):
        problems.append("حدّد topics أو sources؛ من غير نطاق موضوع لا أتمتة")
    if not rule.get("platforms"):
        problems.append("حدّد platforms المسموحة")
    if not rule.get("accounts") and not rule.get("pages"):
        problems.append("حدّد accounts أو pages المسموحة؛ النشر من غير حساب/صفحة محددة ممنوع")
    if not rule.get("contentTypes"):
        problems.append("حدّد contentTypes المسموحة")
    if not rule.get("scheduleWindows"):
        problems.append("حدّد نافذة جدولة واحدة على الأقل")
    if not (rule.get("allowedProviders") or rule.get("allowedTools")
            or rule.get("allowedPlugins")):
        problems.append("حدّد allowedProviders/allowedTools/allowedPlugins؛ الفارغ يعني لا أداة تلقائية")
    if rule.get("requireAiLabel") and not rule.get("aiDisclosure"):
        problems.append("aiDisclosure مطلوب ما دام ملصق الذكاء الاصطناعي مطلوباً")
    return problems


def validate_rule(payload=None, actor=None):
    """تحقق/تطبيع فقط — لا تخزين. آمن للمشاهد."""
    rule, errors, warnings = normalize_rule(payload or {}, actor=actor)
    readiness = approval_readiness(rule)
    return {"ok": not errors, "valid": not errors, "rule": rule,
            "errors": errors, "warnings": warnings,
            "approvalReady": not errors and not readiness,
            "approvalProblems": readiness,
            "message": "القاعدة صالحة كمسودة" if not errors else "فيه أخطاء في القاعدة"}


# ---------------------------------------------------------------------------
# إدارة القواعد
# ---------------------------------------------------------------------------
def list_rules(payload=None, actor=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        data = _load()
        items = [copy.deepcopy(r) for r in data[RULES_KEY]
                 if isinstance(r, dict) and not _scope_problem(info, r)]
    return {"ok": True, "items": items, "count": len(items)}


def get_rule(payload=None, actor=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        rule = _find_rule(_load(), _field(payload, "id", "ruleId"))
        if not rule:
            return _err("rule_not_found", "القاعدة مش موجودة")
        problem = _scope_problem(info, rule)
        if problem:
            return problem
        return {"ok": True, "item": copy.deepcopy(rule)}


def create_rule(payload=None, actor=None):
    """محرر فأعلى ينشئ مسودة دائماً؛ الاعتماد خطوة أدمن/مالك منفصلة
    (أو approve=true من أدمن/مالك في نفس النداء)."""
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    if info["role"] == "system":
        return _err("forbidden", "system لا ينشئ قواعد")
    payload = payload or {}
    with _LOCK:
        data = _load()
        rule, errors, warnings = normalize_rule(payload, actor=info)
        if errors:
            return _err("invalid_rule", "القاعدة غير صالحة", errors=errors,
                        warnings=warnings)
        if _find_rule(data, rule["id"]):
            rule["id"] = "ar" + secrets.token_hex(6)
        rule["status"], rule["enabled"], rule["killSwitch"] = "draft", False, False
        rule["approvedBy"] = rule["approvedByUsername"] = ""
        rule["approvedAt"] = 0
        wants_approve = _bool(_field(payload, "approve", "approved"), False) \
            or str(payload.get("status") or "").lower() == "approved" \
            or _bool(payload.get("enabled"), False)
        event = _audit(data, "rule_created", info, rule_id=rule["id"],
                       details={"name": rule["name"], "version": rule["version"]})
        data[RULES_KEY].append(rule)
        if wants_approve and _is_admin(info):
            ready = approval_readiness(rule)
            if ready:
                _save(data)
                return {"ok": True, "item": copy.deepcopy(rule),
                        "warnings": warnings, "approvalProblems": ready,
                        "auditEvent": event,
                        "message": "اتعملت مسودة؛ الاعتماد ناقصه: " + " · ".join(ready)}
            rule.update({"status": "approved", "enabled": True,
                         "approvedBy": info["id"],
                         "approvedByUsername": info["username"],
                         "approvedAt": _now_ts()})
            event = _audit(data, "rule_approved", info, rule_id=rule["id"],
                           details={"version": rule["version"]})
        elif wants_approve:
            warnings = warnings + ["المحرر لا يعتمد القاعدة؛ اتحفظت مسودة لاعتماد أدمن/مالك"]
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule), "warnings": warnings,
                "auditEvent": event,
                "message": "القاعدة اتحفظت %s" % (
                    "ومعتمدة ومفعّلة" if rule["status"] == "approved"
                    else "كمسودة غير مفعّلة")}


def update_rule(payload=None, actor=None):
    """تعديل قاعدة. المحرر: مسودته فقط، ولا يغيّر الميزانية/الاعتماد.
    أي تعديل جوهري على قاعدة معتمدة يرجّعها مسودة إلا لو أدمن/مالك
    مرّر approveAfterEdit=true صراحة فيُعاد اعتمادها باسمه."""
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    if info["role"] == "system":
        return _err("forbidden", "system لا يعدّل قواعد")
    payload = payload or {}
    with _LOCK:
        data = _load()
        existing = _find_rule(data, _field(payload, "id", "ruleId"))
        if not existing:
            return _err("rule_not_found", "القاعدة مش موجودة")
        problem = _scope_problem(info, existing)
        if problem:
            return problem
        if not _is_admin(info):
            if existing.get("status") != "draft":
                return _err("forbidden",
                            "المحرر يعدّل المسودات فقط؛ القاعدة المعتمدة/الموقوفة للأدمن أو المالك")
            if existing.get("createdBy") and existing["createdBy"] != info["id"]:
                return _err("forbidden", "المسودة دي بتاعة مستخدم تاني")
            for budget_field in ("budgetCapPerRun", "budgetCapPerDay",
                                 "budgetCurrency"):
                if payload.get(budget_field) is not None and _num(
                        payload.get(budget_field), -1) != _num(
                        existing.get(budget_field), -2) \
                        and str(payload.get(budget_field)) != str(existing.get(budget_field)):
                    return _err("forbidden",
                                "تعديل سقوف الميزانية للأدمن أو المالك فقط")
        rule, errors, warnings = normalize_rule(payload, existing=existing,
                                                actor=info)
        if errors:
            return _err("invalid_rule", "القاعدة غير صالحة", errors=errors,
                        warnings=warnings)
        material = any(rule.get(f) != existing.get(f) for f in _MATERIAL_FIELDS)
        rule["version"] = int(existing.get("version") or 1) + (1 if material else 0)
        rule["createdBy"] = existing.get("createdBy") or rule["createdBy"]
        rule["createdByUsername"] = existing.get("createdByUsername") or ""
        rule["profileId"] = existing.get("profileId") or rule["profileId"]
        reset = False
        if _is_admin(info) and _bool(payload.get("approveAfterEdit"), False) \
                and existing.get("status") != "killed" \
                and not existing.get("killSwitch"):
            ready = approval_readiness(rule)
            if ready:
                return _err("not_ready", "لا يمكن إعادة الاعتماد: "
                            + " · ".join(ready), approvalProblems=ready)
            rule.update({"status": "approved", "enabled": True,
                         "approvedBy": info["id"],
                         "approvedByUsername": info["username"],
                         "approvedAt": _now_ts()})
        elif material and existing.get("status") in ("approved", "paused"):
            rule.update({"status": "draft", "enabled": False,
                         "approvedBy": "", "approvedByUsername": "",
                         "approvedAt": 0})
            reset = True
        data[RULES_KEY] = [rule if r.get("id") == rule["id"] else r
                           for r in data[RULES_KEY]]
        event = _audit(data, "rule_updated", info, rule_id=rule["id"],
                       details={"version": rule["version"], "material": material,
                                "resetToDraft": reset})
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule), "warnings": warnings,
                "resetToDraft": reset, "auditEvent": event,
                "message": "القاعدة اتعدّلت" + (" ورجعت مسودة للاعتماد من جديد" if reset else "")}


def approve_rule(payload=None, actor=None):
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        rule = _find_rule(data, _field(payload, "id", "ruleId"))
        if not rule:
            return _err("rule_not_found", "القاعدة مش موجودة")
        if rule.get("status") == "killed" or rule.get("killSwitch"):
            return _err("killed", "القاعدة مقتولة بمفتاح الإيقاف؛ الاستئناف أولاً بقرار أدمن/مالك")
        ready = approval_readiness(rule)
        if ready:
            return _err("not_ready", "القاعدة ناقصها قبل الاعتماد: "
                        + " · ".join(ready), approvalProblems=ready)
        rule.update({"status": "approved", "enabled": True,
                     "approvedBy": info["id"],
                     "approvedByUsername": info["username"],
                     "approvedAt": _now_ts(), "updatedAt": _now_ts()})
        event = _audit(data, "rule_approved", info, rule_id=rule["id"],
                       details={"version": rule.get("version")})
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule), "auditEvent": event,
                "message": "القاعدة معتمدة ومفعّلة داخل حدودها فقط"}


def pause_rule(payload=None, actor=None):
    """إيقاف مؤقت آمن: أي محرر فأعلى. التشغيلات المنتظرة تقف معها."""
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        rule = _find_rule(data, _field(payload, "id", "ruleId"))
        if not rule:
            return _err("rule_not_found", "القاعدة مش موجودة")
        problem = _scope_problem(info, rule)
        if problem:
            return problem
        if rule.get("status") == "killed":
            return _err("killed", "القاعدة مقتولة أصلاً")
        rule.update({"status": "paused", "enabled": False,
                     "updatedAt": _now_ts()})
        paused = 0
        for run in data[RUNS_KEY]:
            if run.get("ruleId") == rule["id"] and run.get("status") == "queued":
                run["status"] = "paused"
                run["pauseReason"] = "rule_paused"
                run["updatedAt"] = _now_ts()
                paused += 1
        event = _audit(data, "rule_paused", info, rule_id=rule["id"],
                       details={"pausedRuns": paused})
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule), "pausedRuns": paused,
                "auditEvent": event, "message": "القاعدة موقوفة مؤقتاً"}


def resume_rule(payload=None, actor=None):
    """استئناف/إحياء قاعدة: أدمن/مالك فقط، وبعد فحص جاهزية الاعتماد."""
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        rule = _find_rule(data, _field(payload, "id", "ruleId"))
        if not rule:
            return _err("rule_not_found", "القاعدة مش موجودة")
        ready = approval_readiness(rule)
        if ready:
            return _err("not_ready", "لا يمكن الاستئناف: " + " · ".join(ready),
                        approvalProblems=ready)
        was_killed = rule.get("status") == "killed" or rule.get("killSwitch")
        rule.update({"status": "approved", "enabled": True, "killSwitch": False,
                     "approvedBy": info["id"],
                     "approvedByUsername": info["username"],
                     "approvedAt": _now_ts(), "updatedAt": _now_ts()})
        resumed = 0
        for run in data[RUNS_KEY]:
            if run.get("ruleId") == rule["id"] and run.get("status") == "paused" \
                    and run.get("pauseReason") == "rule_paused":
                decision = _evaluate(data, rule, run.get("item") or {},
                                     actor=info, exclude_run_id=run["id"])
                run["status"] = "queued" if decision["decision"] == "auto_allowed" \
                    else "awaiting_approval"
                run["decision"] = decision
                run["pauseReason"] = ""
                run["updatedAt"] = _now_ts()
                resumed += 1
        event = _audit(data, "rule_resumed", info, rule_id=rule["id"],
                       details={"wasKilled": bool(was_killed),
                                "resumedRuns": resumed})
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule),
                "resumedRuns": resumed, "auditEvent": event,
                "message": "القاعدة رجعت معتمدة ومفعّلة"}


def kill_rule(payload=None, actor=None):
    """مفتاح قتل: أدمن/مالك. المنتظر يُلغى، والجاري يُطلب إيقافه ولا
    يُفترض أنه لم ينشر — المنسّق لازم يعمل قراءة رجوعية."""
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        rule = _find_rule(data, _field(payload, "id", "ruleId"))
        if not rule:
            return _err("rule_not_found", "القاعدة مش موجودة")
        rule.update({"status": "killed", "enabled": False, "killSwitch": True,
                     "updatedAt": _now_ts()})
        cancelled, stop_requested = 0, 0
        for run in data[RUNS_KEY]:
            if run.get("ruleId") != rule["id"]:
                continue
            if run.get("status") in ("queued", "awaiting_approval", "paused"):
                run.update({"status": "cancelled", "cancelReason": "rule_killed",
                            "updatedAt": _now_ts()})
                cancelled += 1
            elif run.get("status") == "running":
                run["stopRequested"] = True
                run["updatedAt"] = _now_ts()
                stop_requested += 1
        event = _audit(data, "rule_killed", info, rule_id=rule["id"],
                       details={"cancelledRuns": cancelled,
                                "stopRequestedRuns": stop_requested})
        _save(data)
        return {"ok": True, "item": copy.deepcopy(rule),
                "cancelledRuns": cancelled, "stopRequestedRuns": stop_requested,
                "auditEvent": event,
                "message": "القاعدة مقتولة؛ أي تشغيل جارٍ يحتاج قراءة رجوعية قبل أي إعادة"}


stop_rule = pause_rule
archive_rule = kill_rule


# ---------------------------------------------------------------------------
# العنصر المقترح والسياسة
# ---------------------------------------------------------------------------
def _normalize_item(payload):
    payload = payload if isinstance(payload, dict) else {}
    raw = {}
    for key in ("item", "proposed", "content"):
        if isinstance(payload.get(key), dict):
            raw.update(payload[key])
    raw.update({k: v for k, v in payload.items()
                if k not in ("item", "proposed", "content", "rule",
                             "ruleId", "registry", "actor")})
    caption = str(_field(raw, "caption", "text", "body", default="") or "")
    hashtags = ["#" + tag.lstrip("#") for tag in
                _str_list(_field(raw, "hashtags", default=[]))]
    if not hashtags and caption:
        hashtags = list(dict.fromkeys(re.findall(r"#[\w\u0600-\u06FF]+", caption)))
    content_type = str(_field(raw, "contentType", "type", "kind",
                              default="post") or "post").strip().lower()
    content_type = _CONTENT_ALIASES.get(content_type, content_type)
    flags = _str_list(_field(raw, "flags", "riskFlags", default=[]), lower=True)
    quality = raw.get("quality") if isinstance(raw.get("quality"), dict) else {}
    item = {
        "title": str(raw.get("title") or "").strip()[:300],
        "topic": str(raw.get("topic") or "").strip()[:300],
        "caption": caption[:4000],
        "hashtags": hashtags[:50],
        "sourceName": str(_field(raw, "sourceName", "source", default="")
                          or "").strip()[:200],
        "sourceUrl": _clean_url(_field(raw, "sourceUrl", "sourceLink", "link",
                                       "url", default="")),
        "platform": str(raw.get("platform") or "").strip().lower()[:60],
        "accountId": str(_field(raw, "accountId", "account", default="")
                         or "").strip()[:200],
        "pageId": str(_field(raw, "pageId", "page", default="")
                      or "").strip()[:200],
        "contentType": content_type,
        "language": str(raw.get("language") or "").strip().lower()[:20],
        "dialect": str(raw.get("dialect") or "").strip()[:40],
        "action": str(raw.get("action") or "publish").strip().lower()[:60],
        "aiGenerated": _bool(_field(raw, "aiGenerated", "generated"), True),
        "aiLabelPlanned": _bool(_field(raw, "aiLabelPlanned", "aiLabel",
                                       "aiLabelEnabled"), False),
        "aiLabelCapable": raw.get("aiLabelCapable"),
        "aiDisclosure": str(raw.get("aiDisclosure") or "").strip()[:300],
        "storyPlanned": _bool(_field(raw, "storyPlanned", "story"), False),
        "provider": str(raw.get("provider") or "").strip().lower()[:100],
        "providers": _str_list(raw.get("providers"), lower=True),
        "tool": str(_field(raw, "tool", "toolId", default="") or "").strip().lower()[:120],
        "tools": _str_list(raw.get("tools"), lower=True),
        "plugin": str(_field(raw, "plugin", "pluginId", default="")
                      or "").strip().lower()[:120],
        "plugins": _str_list(raw.get("plugins"), lower=True),
        "estimatedCost": _num(_field(raw, "estimatedCost", "costEstimate",
                                     "estimateCost")),
        "costKnownFree": _bool(raw.get("costKnownFree"), False),
        "scheduledAt": raw.get("scheduledAt") or raw.get("when") or "",
        "flags": flags,
        "sensitiveClaim": _bool(_field(raw, "sensitiveClaim", "sensitive"),
                                False),
        "uncertainClaim": _bool(_field(raw, "uncertainClaim", "uncertain"),
                                False),
        "verificationStatus": str(_field(raw, "verificationStatus",
                                         "verifiedStatus", default="")
                                  or "").strip().lower()[:60],
        "officialSource": _bool(_field(raw, "officialSource", "official"),
                                False),
        "mediaMatchesTopic": _field(raw, "mediaMatchesTopic"),
        "quality": _sanitize(quality),
        "idempotencyKey": str(raw.get("idempotencyKey") or "").strip()[:200],
    }
    if item["provider"] and item["provider"] not in item["providers"]:
        item["providers"].insert(0, item["provider"])
    if item["tool"] and item["tool"] not in item["tools"]:
        item["tools"].insert(0, item["tool"])
    if item["plugin"] and item["plugin"] not in item["plugins"]:
        item["plugins"].insert(0, item["plugin"])
    return _sanitize(item)


def _fingerprint(rule, item):
    basis = "|".join([
        str(rule.get("id") or ""), item.get("platform") or "",
        item.get("accountId") or "", item.get("pageId") or "",
        item.get("contentType") or "",
        _norm_text(item.get("caption") or item.get("title") or item.get("topic")),
        (item.get("sourceUrl") or "").lower()])
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def _registry_items(registry):
    if registry is None:
        return None
    if isinstance(registry, dict) and isinstance(registry.get("items"), list):
        rows = registry["items"]
    elif isinstance(registry, list):
        rows = registry
    elif isinstance(registry, dict):
        rows = []
        for key, value in registry.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("id", str(key))
                row.setdefault("key", str(key).split(":")[-1])
                rows.append(row)
            elif isinstance(value, bool):
                rows.append({"id": str(key), "key": str(key).split(":")[-1],
                             "usable": value, "connected": value})
    else:
        return []
    return [row for row in rows if isinstance(row, dict)]


def _registry_lookup(rows, wanted, prefixes=()):
    wanted = str(wanted or "").strip().lower()
    if not wanted or rows is None:
        return None
    variants = {wanted} | {"%s:%s" % (p, wanted.split(":")[-1]) for p in prefixes}
    for row in rows:
        if str(row.get("id") or "").strip().lower() in variants:
            return row
    matches = [row for row in rows
               if str(row.get("key") or "").strip().lower() == wanted.split(":")[-1]]
    if not matches:
        return None
    order = {"plugins": 0, "internal": 1, "meta_tools": 2, "ai_providers": 3,
             "external": 4, "platforms_catalog": 5, "ai_tools_catalog": 6}
    matches.sort(key=lambda r: order.get(r.get("category"), 9))
    return matches[0]


def _registry_usable(row):
    if not row or row.get("manualOnly"):
        return False
    if row.get("usable") or row.get("usableWithApproval"):
        return True
    return str(row.get("status") or "").lower() in (
        "connected", "ready", "free_ready", "configured") \
        and bool(row.get("connected") or row.get("configured"))


def _run_effective_ts(run):
    for key in ("publishedAt", "scheduledAtTs", "createdAt"):
        value = _int(run.get(key), 0)
        if value:
            return value
    parsed = _parse_time((run.get("item") or {}).get("scheduledAt"))
    return int(parsed.timestamp()) if parsed else 0


def _budget_usage(data, rule, day_start_ts, day_end_ts, exclude_run_id=""):
    spent = reserved = 0.0
    for run in data[RUNS_KEY]:
        if run.get("ruleId") != rule.get("id") or run.get("id") == exclude_run_id:
            continue
        ts = _run_effective_ts(run)
        if not (day_start_ts <= ts < day_end_ts):
            continue
        actual = _num(run.get("actualCost"), 0) or 0
        spent += actual
        if run.get("status") in COUNTED_RUN_STATUSES and not actual:
            reserved += _num(run.get("estimatedCost"), 0) or 0
    return {"spent": round(spent, 6), "reserved": round(reserved, 6),
            "total": round(spent + reserved, 6)}


def _reason(code, message, severity="needs_approval", overridable=True,
            setup_step=""):
    return {"code": code, "messageAr": message, "severity": severity,
            "overridableByAdmin": bool(overridable and severity != "blocked"),
            "setupStep": setup_step}


def _in_window(rule, moment):
    local = moment.astimezone(_tz(rule.get("timezone")))
    minute = local.hour * 60 + local.minute
    for window in rule.get("scheduleWindows") or []:
        days = window.get("days") or list(range(7))
        start_h, start_m = [int(p) for p in window["start"].split(":")]
        end_h, end_m = [int(p) for p in window["end"].split(":")]
        start, end = start_h * 60 + start_m, end_h * 60 + end_m
        if start <= end:
            if local.weekday() in days and start <= minute < end:
                return True
        else:  # نافذة عابرة لمنتصف الليل
            if (local.weekday() in days and minute >= start) or \
                    ((local.weekday() - 1) % 7 in days and minute < end):
                return True
    return False


def _evaluate(data, rule, item, actor=None, registry=None, now=None,
              exclude_run_id=""):
    """قلب السياسة. لا كتابة. decision: auto_allowed/needs_approval/blocked."""
    info = normalize_actor(actor) if actor else None
    reasons = []
    moment = _parse_time(item.get("scheduledAt")) or _parse_time(now) \
        or datetime.now(timezone.utc)
    tz = _tz(rule.get("timezone"))
    local = moment.astimezone(tz)
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    day_start_ts = int(day_start.timestamp())
    day_end_ts = int((day_start + timedelta(days=1)).timestamp())

    # تقييم السياسة قراءة/معاينة؛ منع المشاهد من الإنشاء/التشغيل في دوال
    # create_run/dry_run نفسها، حتى يرى القرار الحقيقي للعنصر.
    if info and _scope_problem(info, rule):
        reasons.append(_reason("actor_scope", "القاعدة خارج بروفايل المستخدم",
                               "blocked", False))
    if rule.get("status") == "killed" or rule.get("killSwitch"):
        reasons.append(_reason("rule_killed",
                               "مفتاح القتل مفعّل؛ لا تشغيل ولا إعادة حتى يستأنف أدمن/مالك",
                               "blocked", False))
    elif rule.get("status") != "approved" or not rule.get("enabled"):
        reasons.append(_reason("rule_not_approved",
                               "القاعدة ليست معتمدة ومفعّلة (الحالة: %s)"
                               % rule.get("status"), "needs_approval", False,
                               "اعتماد القاعدة من أدمن/مالك أولاً"))
    action = item.get("action") or "publish"
    if action in NEVER_AUTO_ACTIONS:
        reasons.append(_reason("never_auto_action",
                               "إجراء %s لا تنفّذه الأتمتة أبداً؛ يدوياً وبقرار أدمن/مالك خارج الخط" % action,
                               "blocked", False))

    # النطاق: منصة/حساب/صفحة/نوع/موضوع/مصدر
    if not item.get("platform"):
        reasons.append(_reason("platform_missing", "المنصة غير محددة",
                               "needs_approval", False))
    elif rule.get("platforms") and item["platform"] not in rule["platforms"]:
        reasons.append(_reason("platform_not_allowed",
                               "المنصة %s خارج منصات القاعدة" % item["platform"]))
    elif not rule.get("platforms"):
        reasons.append(_reason("platform_scope_empty",
                               "القاعدة لا تحدد منصات مسموحة",
                               "needs_approval", False))
    if rule.get("accounts") and item.get("accountId") not in rule["accounts"]:
        reasons.append(_reason("account_not_allowed",
                               "الحساب خارج حسابات القاعدة المسموحة"))
    if rule.get("pages") and item.get("pageId") not in rule["pages"]:
        reasons.append(_reason("page_not_allowed",
                               "الصفحة خارج صفحات القاعدة المسموحة"))
    if not rule.get("accounts") and not rule.get("pages"):
        reasons.append(_reason("destination_scope_empty",
                               "القاعدة لا تحدد حساباً/صفحة للنشر",
                               "needs_approval", False))
    if item.get("contentType") not in (rule.get("contentTypes") or []):
        reasons.append(_reason("content_type_not_allowed",
                               "نوع المحتوى %s خارج أنواع القاعدة"
                               % item.get("contentType")))
    topic_text = _norm_text(item.get("topic") or item.get("title")
                            or item.get("caption"))
    if rule.get("topics"):
        if not any(_norm_text(t) and (_norm_text(t) in topic_text
                                      or topic_text in _norm_text(t))
                   for t in rule["topics"]):
            reasons.append(_reason("topic_not_allowed",
                                   "الموضوع خارج topics القاعدة"))
    elif not rule.get("sources"):
        reasons.append(_reason("topic_scope_empty",
                               "القاعدة لا تحدد موضوعات/مصادر",
                               "needs_approval", False))
    if rule.get("sources"):
        source_text = _norm_text(item.get("sourceName") + " "
                                 + item.get("sourceUrl"))
        if not any(_norm_text(s) and _norm_text(s) in source_text
                   for s in rule["sources"]):
            reasons.append(_reason("source_not_allowed",
                                   "المصدر خارج sources القاعدة"))

    # مصدر/لغة/هاشتاجات/قصة/ملصق AI
    is_news = item.get("contentType") == "news" or "news" in (item.get("flags") or [])
    if rule.get("requireSourceLink") and not item.get("sourceUrl"):
        reasons.append(_reason("source_link_missing",
                               "رابط المصدر مطلوب في القاعدة وغير موجود",
                               "needs_approval", False,
                               "أضف رابط المصدر الأصلي قبل أي نشر"))
    if is_news and item.get("verificationStatus") not in (
            "verified", "official", "confirmed") and not item.get("officialSource"):
        reasons.append(_reason("news_unverified",
                               "خبر من غير تحقق/مصدر رسمي مؤكد؛ يقف للمراجعة"))
    if rule.get("language"):
        item_lang = item.get("language")
        if not item_lang and item.get("caption"):
            item_lang = "ar" if re.search(r"[\u0600-\u06FF]", item["caption"]) else "en"
        if item_lang and item_lang != rule["language"]:
            reasons.append(_reason("language_mismatch",
                                   "لغة المحتوى %s غير لغة القاعدة %s"
                                   % (item_lang, rule["language"])))
    if rule.get("dialect") and item.get("dialect") \
            and _norm_text(item["dialect"]) != _norm_text(rule["dialect"]):
        reasons.append(_reason("dialect_mismatch",
                               "لهجة المحتوى غير لهجة القاعدة"))
    missing_tags = [tag for tag in rule.get("hashtags") or []
                    if _norm_text(tag) not in
                    [_norm_text(t) for t in item.get("hashtags") or []]]
    if missing_tags:
        reasons.append(_reason("hashtags_missing",
                               "هاشتاجات القاعدة الناقصة: " + " ".join(missing_tags)))
    if len(item.get("hashtags") or []) < int(rule.get("minHashtags") or 0):
        reasons.append(_reason("hashtags_too_few",
                               "عدد الهاشتاجات أقل من حد القاعدة"))
    quality = rule.get("qualityChecks") or {}
    if len(item.get("hashtags") or []) > int(quality.get("maxHashtags") or 50):
        reasons.append(_reason("hashtags_too_many",
                               "عدد الهاشتاجات فوق حد الجودة في القاعدة"))
    if item.get("caption") and len(item["caption"].strip()) < int(
            quality.get("minCaptionChars") or 0):
        reasons.append(_reason("caption_too_short",
                               "الكابشن أقصر من حد الجودة في القاعدة"))
    if quality.get("requireMediaMatchesTopic") \
            and item.get("mediaMatchesTopic") is False:
        reasons.append(_reason("media_topic_mismatch",
                               "الميديا لا تبيّن الموضوع؛ أعد التوليد/الاختيار",
                               "needs_approval", False))
    if rule.get("storyCompanion") and not item.get("storyPlanned"):
        reasons.append(_reason("story_not_planned",
                               "القاعدة تطلب قصة مرافقة وغير مخططة في العنصر",
                               "needs_approval", False))
    if rule.get("requireAiLabel") and item.get("aiGenerated"):
        if item.get("aiLabelCapable") is False:
            reasons.append(_reason("ai_label_unavailable",
                                   "المنصة/الأداة لا تدعم ملصق الذكاء الاصطناعي المطلوب",
                                   "blocked", False,
                                   "استخدم أداة/منصة تدعم الملصق أو انشر يدوياً بتصنيف صحيح"))
        elif not item.get("aiLabelPlanned"):
            reasons.append(_reason("ai_label_not_planned",
                                   "ملصق/إفصاح الذكاء الاصطناعي مطلوب وغير مخطط",
                                   "needs_approval", False,
                                   "فعّل ملصق AI وأضف الإفصاح قبل النشر"))
        if not (item.get("aiDisclosure") or rule.get("aiDisclosure")):
            reasons.append(_reason("ai_disclosure_missing",
                                   "نص إفصاح الذكاء الاصطناعي غير موجود",
                                   "needs_approval", False))

    # حساسية/عدم يقين
    flags = set(item.get("flags") or [])
    sensitive = item.get("sensitiveClaim") or bool(flags & {
        "sensitive", "casualty", "death", "health", "financial", "legal",
        "political", "personal_data", "accident"})
    uncertain = item.get("uncertainClaim") or bool(flags & {
        "uncertain", "unverified", "rumor", "conflicting"})
    if uncertain:
        reasons.append(_reason("uncertain_claim",
                               "ادعاء غير مؤكد/متضارب؛ لا نشر تلقائي"))
    if sensitive and quality.get("requireHumanReviewForSensitive", True) \
            and item.get("verificationStatus") not in ("verified", "official", "confirmed"):
        reasons.append(_reason("sensitive_claim",
                               "ادعاء حساس من غير تحقق رسمي؛ يحتاج مراجعة بشرية"))

    # جدولة وحد يومي وتباعد
    if not _in_window(rule, moment):
        reasons.append(_reason("outside_schedule_window",
                               "الوقت خارج نوافذ جدولة القاعدة (%s)"
                               % rule.get("timezone")))
    todays = [run for run in data[RUNS_KEY]
              if run.get("ruleId") == rule.get("id")
              and run.get("id") != exclude_run_id
              and run.get("status") in COUNTED_RUN_STATUSES
              and day_start_ts <= _run_effective_ts(run) < day_end_ts]
    if len(todays) >= int(rule.get("maxPostsPerDay") or 0):
        reasons.append(_reason("daily_limit_reached",
                               "وصل حد المنشورات اليومي (%d)"
                               % int(rule.get("maxPostsPerDay") or 0)))
    spacing_seconds = int(rule.get("minSpacingMinutes") or 0) * 60
    if spacing_seconds:
        proposed_ts = int(moment.timestamp())
        for run in data[RUNS_KEY]:
            if run.get("ruleId") != rule.get("id") \
                    or run.get("id") == exclude_run_id \
                    or run.get("status") not in COUNTED_RUN_STATUSES:
                continue
            other = _run_effective_ts(run)
            if other and abs(proposed_ts - other) < spacing_seconds:
                reasons.append(_reason(
                    "spacing_too_close",
                    "أقرب من حد التباعد (%d دقيقة) لتشغيل آخر"
                    % int(rule.get("minSpacingMinutes") or 0)))
                break

    # تكرار/بصمة
    fingerprint = _fingerprint(rule, item)
    duplicate_of = ""
    if rule.get("duplicateCheck"):
        window_start = int(moment.timestamp()) - int(
            quality.get("duplicateWindowDays") or 7) * 86400
        for run in data[RUNS_KEY]:
            if run.get("ruleId") != rule.get("id") \
                    or run.get("id") == exclude_run_id \
                    or run.get("status") in ("rejected", "cancelled", "skipped", "blocked"):
                continue
            if _run_effective_ts(run) < window_start:
                continue
            if run.get("fingerprint") == fingerprint:
                duplicate_of = run.get("id") or ""
                break
            other = run.get("item") or {}
            if other.get("platform") == item.get("platform") \
                    and other.get("pageId") == item.get("pageId") \
                    and other.get("accountId") == item.get("accountId"):
                mine = set(_norm_text(item.get("caption") or item.get("title")).split())
                theirs = set(_norm_text(other.get("caption")
                                        or other.get("title")).split())
                if mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.9:
                    reasons.append(_reason(
                        "duplicate_similar",
                        "المحتوى شبه مكرر من تشغيل %s؛ يحتاج مراجعة"
                        % (run.get("id") or "")))
                    break
        if duplicate_of:
            reasons.append(_reason("duplicate",
                                   "نفس المحتوى/الوجهة موجود في تشغيل %s؛ لا تكرار"
                                   % duplicate_of, "blocked", False))
    if set(item.get("flags") or []) & {"quality_failed", "fact_check_failed",
                                       "media_mismatch"}:
        reasons.append(_reason("quality_check_failed",
                               "فحص الجودة/الحقائق فشل؛ أصلح المحتوى قبل أي نشر",
                               "needs_approval", False))

    # مزوّدون/أدوات/بلجينات مسموحة + registry
    rows = _registry_items(registry)
    for kind, wanted_list, allowed, prefixes in (
            ("provider", item.get("providers") or [], rule.get("allowedProviders") or [], ("provider",)),
            ("tool", item.get("tools") or [], rule.get("allowedTools") or [], ("internal", "meta")),
            ("plugin", item.get("plugins") or [], rule.get("allowedPlugins") or [], ("plugin",))):
        for wanted in wanted_list:
            short = wanted.split(":")[-1]
            if allowed and wanted not in allowed and short not in allowed \
                    and not any(a.split(":")[-1] == short for a in allowed):
                reasons.append(_reason("%s_not_allowed" % kind,
                                       "%s %s خارج المسموح في القاعدة" % (kind, wanted)))
            elif not allowed:
                reasons.append(_reason("%s_scope_empty" % kind,
                                       "القاعدة لا تسمح بأي %s؛ %s يحتاج اعتماداً"
                                       % (kind, wanted)))
            if rows is not None:
                row = _registry_lookup(rows, wanted, prefixes)
                if not _registry_usable(row):
                    setup = (row or {}).get("setupStep") or \
                        "اربط/فعّل %s داخل التطبيق ثم اختبره وحدّث السجل" % wanted
                    reasons.append(_reason(
                        "%s_not_connected" % kind,
                        "%s %s غير متصل/غير قابل للاستخدام داخل التطبيق"
                        % (kind, wanted), "needs_approval", False, setup))
                elif kind in ("plugin", "tool") and rule.get("requireAiLabel") \
                        and item.get("aiGenerated"):
                    meta = row.get("metadata") or {}
                    if meta.get("aiLabelCapable") is False \
                            or row.get("aiLabelCapable") is False:
                        reasons.append(_reason(
                            "ai_label_unavailable",
                            "أداة النشر لا تدعم ملصق الذكاء الاصطناعي المطلوب",
                            "blocked", False))
    if rows is not None and action in ("publish", "schedule", "generate"):
        # لو العنصر لم يسمِّ أداة، لازم على الأقل مسموح واحد قابل للاستخدام.
        if not item.get("providers") and rule.get("allowedProviders"):
            if not any(_registry_usable(_registry_lookup(rows, p, ("provider",)))
                       for p in rule["allowedProviders"]):
                reasons.append(_reason(
                    "provider_not_connected",
                    "لا مزوّد مسموح متصل داخل التطبيق", "needs_approval",
                    False, "اربط مزوّداً مسموحاً داخل التطبيق واختبره"))
        if not item.get("plugins") and not item.get("tools") \
                and (rule.get("allowedPlugins") or rule.get("allowedTools")):
            candidates = [(p, ("plugin",)) for p in rule.get("allowedPlugins") or []] \
                + [(t, ("internal", "meta")) for t in rule.get("allowedTools") or []]
            if not any(_registry_usable(_registry_lookup(rows, c, prefixes))
                       for c, prefixes in candidates):
                reasons.append(_reason(
                    "publish_tool_not_connected",
                    "لا أداة/بلجن نشر مسموح متصل داخل التطبيق",
                    "needs_approval", False,
                    "اربط منصة النشر داخل التطبيق واختبرها قبل الأتمتة"))
        if rule.get("storyCompanion"):
            story_rows = [r for r in rows
                          if "story" in str(r.get("id") or "").lower()
                          or "story_publish" in (r.get("capabilities") or [])]
            if not any(_registry_usable(r) for r in story_rows):
                reasons.append(_reason(
                    "story_tool_not_connected",
                    "لا قدرة نشر قصص مثبتة في السجل", "needs_approval",
                    False, "أضف/اربط محوّل قصص داخل التطبيق أو عطّل storyCompanion بقرار معتمد"))

    # تعليقات
    if action == "comment_reply" or item.get("contentType") == "comment_reply":
        policy = rule.get("commentReplyPolicy") or {}
        if policy.get("mode") != "auto_within_rule" or policy.get("requireApproval"):
            reasons.append(_reason("comment_reply_needs_approval",
                                   "سياسة التعليقات لا تسمح برد تلقائي من غير موافقة"))
        replies_today = sum(
            1 for run in data[RUNS_KEY]
            if run.get("ruleId") == rule.get("id")
            and run.get("id") != exclude_run_id
            and run.get("status") in COUNTED_RUN_STATUSES
            and (run.get("item") or {}).get("contentType") == "comment_reply"
            and day_start_ts <= _run_effective_ts(run) < day_end_ts)
        if replies_today >= int(policy.get("maxPerDay") or 0):
            reasons.append(_reason("comment_reply_daily_limit",
                                   "وصل حد الردود التلقائية اليومي في القاعدة"))

    # ميزانية
    estimate = item.get("estimatedCost")
    usage = _budget_usage(data, rule, day_start_ts, day_end_ts, exclude_run_id)
    if estimate is None and not item.get("costKnownFree"):
        reasons.append(_reason("cost_unknown",
                               "تكلفة التشغيل غير مقدّرة؛ لا صرف تلقائي بتكلفة مجهولة",
                               "needs_approval", False,
                               "قدّم estimatedCost من المزوّد أو costKnownFree=true لو مجاني فعلاً"))
        estimate_value = 0.0
    else:
        estimate_value = float(estimate or 0)
    if estimate_value < 0:
        reasons.append(_reason("cost_invalid", "التكلفة المقدرة سالبة",
                               "blocked", False))
    if estimate_value > float(rule.get("budgetCapPerRun") or 0):
        reasons.append(_reason("budget_per_run_exceeded",
                               "التكلفة المقدرة %.4f فوق سقف التشغيل %.4f %s"
                               % (estimate_value, float(rule.get("budgetCapPerRun") or 0),
                                  rule.get("budgetCurrency") or "")))
    if usage["total"] + estimate_value > float(rule.get("budgetCapPerDay") or 0):
        reasons.append(_reason("budget_per_day_exceeded",
                               "استخدام اليوم %.4f + المقدر %.4f فوق سقف اليوم %.4f %s"
                               % (usage["total"], estimate_value,
                                  float(rule.get("budgetCapPerDay") or 0),
                                  rule.get("budgetCurrency") or "")))
    if action == "spend" and estimate_value > float(rule.get("budgetCapPerRun") or 0):
        reasons.append(_reason("spending_beyond_cap",
                               "صرف فوق سقف القاعدة يحتاج موافقة أدمن/مالك صريحة"))

    blocked = [r for r in reasons if r["severity"] == "blocked"]
    decision = "blocked" if blocked else ("needs_approval" if reasons
                                           else "auto_allowed")
    required = []
    if decision == "needs_approval":
        required = ["admin_or_owner"] if any(
            r["overridableByAdmin"] for r in reasons) else []
        if any(r["setupStep"] for r in reasons):
            required.append("setup_or_fix")
    next_step = {
        "auto_allowed": "المنسّق ينفّذ المراحل داخل القاعدة ويبلّغ كل مرحلة",
        "needs_approval": "يقف العنصر؛ أدمن/مالك يوافق على الاستثناء القابل للتجاوز أو تُصلح الأسباب/الإعداد",
        "blocked": "لا تنفيذ؛ أصلح السبب الحاجب أو نفّذ يدوياً خارج الأتمتة إن كان مسموحاً",
    }[decision]
    return {
        "decision": decision, "allowed": decision == "auto_allowed",
        "reasons": reasons, "reasonsAr": [r["messageAr"] for r in reasons],
        "requiredApprovals": required, "nextStep": next_step,
        "fingerprint": fingerprint, "duplicateOf": duplicate_of,
        "estimatedCost": estimate_value, "budgetUsage": usage,
        "budgetCaps": {"perRun": rule.get("budgetCapPerRun"),
                       "perDay": rule.get("budgetCapPerDay"),
                       "currency": rule.get("budgetCurrency")},
        "dailyCount": len(todays), "maxPostsPerDay": rule.get("maxPostsPerDay"),
        "evaluatedAt": _iso(_now_ts(now)), "registryChecked": rows is not None,
    }


def _resolve_rule_item(data, payload):
    payload = payload if isinstance(payload, dict) else {}
    rule = None
    if isinstance(payload.get("rule"), dict) and payload["rule"].get("id"):
        rule = _find_rule(data, payload["rule"]["id"])
    if rule is None:
        rule = _find_rule(data, _field(payload, "ruleId", "id"))
    if rule is None and isinstance(payload.get("rule"), dict):
        # قاعدة خام للمعاينة/التحقق فقط؛ لا تُخزّن ولا تُعتمد ضمنياً.
        rule, errors, _warnings = normalize_rule(payload["rule"])
        if errors:
            return None, None, _err("invalid_rule", "القاعدة غير صالحة",
                                    errors=errors)
    if rule is None:
        return None, None, _err("rule_not_found", "اختار قاعدة أتمتة موجودة")
    return rule, _normalize_item(payload), None


def evaluate_policy(payload=None, actor=None, registry=None, now=None):
    """تقييم سياسة فقط — لا تخزين ولا تنفيذ. المشاهد يقدر يقيّم."""
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        rule, item, problem = _resolve_rule_item(data, payload)
        if problem:
            return problem
        decision = _evaluate(data, rule, item, actor=info, registry=registry,
                             now=now or payload.get("now"))
    return {"ok": True, "ruleId": rule["id"], "item": item, **decision}


evaluate = evaluate_policy


# ---------------------------------------------------------------------------
# خط التنفيذ: وصف المراحل، تجربة جافة، إنشاء تشغيل
# ---------------------------------------------------------------------------
def pipeline_stages(payload=None, actor=None):
    """وصف مراحل التكامل مع قدرات التطبيق الحالية. لا تنفيذ هنا."""
    if actor is not None:
        _info, problem = _require_actor(actor, "viewer")
        if problem:
            return problem
    stages = []
    for stage in STAGES:
        row = copy.deepcopy(stage)
        row.update({"executesHere": False, "executionOwner": "coordinator_orchestrator",
                    "verifyBeforeClaim": True})
        stages.append(row)
    return {"ok": True, "items": stages, "stages": stages,
            "count": len(stages),
            "note": "automation.py يحكم ويخطط فقط؛ المنسّق/orchestrator ينفّذ ويبلّغ النتائج"}


integration_descriptors = pipeline_stages


def _stage_plan(rule, item, decision):
    plan = []
    for stage in STAGES:
        status = "planned"
        if stage["id"] == "media_generation" and item.get("contentType") in (
                "text", "link", "comment_reply"):
            status = "skipped"
        if stage["id"] == "story_companion" and not rule.get("storyCompanion"):
            status = "skipped"
        if stage["id"] == "comments_analytics" and (
                (rule.get("commentReplyPolicy") or {}).get("mode") == "off"):
            status = "skipped"
        row = copy.deepcopy(stage)
        row.update({"status": status, "executesHere": False,
                    "executionOwner": "coordinator_orchestrator",
                    "provider": item.get("provider") or "",
                    "tool": item.get("tool") or "",
                    "plugin": item.get("plugin") or "",
                    "model": "", "estimatedCost": None, "actualCost": None,
                    "outputs": {}, "links": {}})
        plan.append(row)
    # توزيع التقدير المقدّم على مراحل التوليد/الكتابة للعرض فقط.
    estimate = decision.get("estimatedCost") or 0
    weighted = {"research_verify": 0.1, "script_caption_hashtags": 0.2,
                "media_generation": 0.6, "review": 0.1}
    active = [r for r in plan if r["id"] in weighted and r["status"] == "planned"]
    total_weight = sum(weighted[r["id"]] for r in active) or 1
    for row in plan:
        if row in active:
            row["estimatedCost"] = round(estimate * weighted[row["id"]]
                                         / total_weight, 6)
        elif row["status"] == "planned":
            row["estimatedCost"] = 0
    return plan


def dry_run(payload=None, actor=None, registry=None, now=None):
    """معاينة/خطة/تقدير تكلفة من غير نشر أو صرف أو إنشاء تشغيل.

    المحرر يقدر يعمل dry-run لمسودة؛ القرار يوضح ما ينقص للاعتماد.
    """
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        rule, item, problem = _resolve_rule_item(data, payload)
        if problem:
            return problem
        problem = _scope_problem(info, rule)
        if problem:
            return problem
        decision = _evaluate(data, rule, item, actor=info, registry=registry,
                             now=now or payload.get("now"))
        plan = _stage_plan(rule, item, decision)
    preview = {
        "title": item.get("title"), "topic": item.get("topic"),
        "caption": item.get("caption"), "hashtags": item.get("hashtags"),
        "sourceName": item.get("sourceName"), "sourceUrl": item.get("sourceUrl"),
        "platform": item.get("platform"), "accountId": item.get("accountId"),
        "pageId": item.get("pageId"), "contentType": item.get("contentType"),
        "language": item.get("language") or rule.get("language"),
        "dialect": item.get("dialect") or rule.get("dialect"),
        "aiDisclosure": item.get("aiDisclosure") or rule.get("aiDisclosure"),
        "aiLabelPlanned": item.get("aiLabelPlanned"),
        "storyPlanned": bool(rule.get("storyCompanion") and item.get("storyPlanned")),
        "scheduledAt": item.get("scheduledAt") or "",
        "timezone": rule.get("timezone"),
    }
    return {"ok": True, "dryRun": True, "wouldPublish": False,
            "wouldSpend": False, "ruleId": rule["id"], "item": item,
            "preview": preview, "plan": plan, "stages": plan,
            "estimatedCost": decision["estimatedCost"],
            "costEstimateSource": "supplied" if item.get("estimatedCost") is not None
            else ("known_free" if item.get("costKnownFree") else "unknown"),
            "decision": decision,
            "message": "تجربة جافة فقط: لا نشر ولا صرف ولا تشغيل اتخزّن"}


def create_run(payload=None, actor=None, registry=None, now=None):
    """ينشئ سجل تشغيل/عنصر مقترح فقط؛ التنفيذ على المنسّق.

    auto_allowed -> queued، needs_approval -> awaiting_approval،
    blocked -> blocked. نفس idempotencyKey يرجع نفس التشغيل من غير تكرار.
    """
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        rule, item, problem = _resolve_rule_item(data, payload)
        if problem:
            return problem
        if not _find_rule(data, rule["id"]):
            return _err("rule_not_found",
                        "التشغيل يحتاج قاعدة محفوظة؛ القاعدة الخام للمعاينة فقط")
        problem = _scope_problem(info, rule)
        if problem:
            return problem
        decision = _evaluate(data, rule, item, actor=info, registry=registry,
                             now=now or payload.get("now"))
        idem = item.get("idempotencyKey") or hashlib.sha256(
            (decision["fingerprint"] + "|" + str(item.get("scheduledAt") or ""))
            .encode("utf-8")).hexdigest()
        existing = next((r for r in data[RUNS_KEY]
                         if r.get("ruleId") == rule["id"]
                         and r.get("idempotencyKey") == idem), None)
        if existing:
            return {"ok": True, "item": copy.deepcopy(existing),
                    "duplicate": True, "decision": existing.get("decision"),
                    "message": "نفس مفتاح عدم التكرار؛ رجعنا التشغيل الموجود من غير إنشاء جديد"}
        ts = _now_ts(now or payload.get("now"))
        scheduled = _parse_time(item.get("scheduledAt"))
        status = {"auto_allowed": "queued",
                  "needs_approval": "awaiting_approval",
                  "blocked": "blocked"}[decision["decision"]]
        stages = []
        for row in _stage_plan(rule, item, decision):
            stages.append({
                "id": row["id"], "labelAr": row["labelAr"],
                "status": "skipped" if row["status"] == "skipped" else "pending",
                "capabilityIds": row["capabilityIds"], "toolIds": row["toolIds"],
                "pluginIds": row["pluginIds"], "routeHints": row["routeHints"],
                "specialistRole": row["specialistRole"],
                "provider": row.get("provider") or "", "tool": row.get("tool") or "",
                "plugin": row.get("plugin") or "", "model": "",
                "estimatedCost": row.get("estimatedCost"), "actualCost": None,
                "outputs": {}, "links": {}, "error": "", "attempts": 0,
                "startedAt": 0, "finishedAt": 0})
        run = {
            "id": "run" + secrets.token_hex(6), "ruleId": rule["id"],
            "ruleVersion": rule.get("version"), "status": status,
            "item": item, "decision": decision,
            "fingerprint": decision["fingerprint"], "idempotencyKey": idem,
            "stages": stages, "attempt": 1, "retryCount": 0,
            "retryLimit": rule.get("retryLimit"),
            "estimatedCost": decision["estimatedCost"], "actualCost": 0,
            "budgetCurrency": rule.get("budgetCurrency"),
            "outputs": {}, "links": {}, "postId": "", "permalink": "",
            "failure": None, "failureQueue": [],
            "createdBy": info["id"], "createdByUsername": info["username"],
            "createdByRole": info["role"], "profileId": rule.get("profileId") or info.get("profileId") or "",
            "createdAt": ts, "updatedAt": ts,
            "scheduledAtTs": int(scheduled.timestamp()) if scheduled else ts,
            "publishedAt": 0, "approvedBy": "", "approvedAt": 0,
            "approvalOverrideCodes": [], "stopRequested": False,
            "pauseReason": "", "cancelReason": "",
        }
        if status != "queued":
            run["failureQueue"] = [{
                "reason": decision["decision"], "reasonsAr": decision["reasonsAr"],
                "retryable": False, "skipAllowed": True,
                "nextStep": decision["nextStep"], "at": ts}]
        data[RUNS_KEY].append(run)
        event = _audit(data, "run_created", info, rule_id=rule["id"],
                       run_id=run["id"], decision=decision["decision"],
                       details={"status": status,
                                "estimatedCost": run["estimatedCost"]}, now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "decision": decision,
                "duplicate": False, "auditEvent": event,
                "message": {"queued": "التشغيل في الطابور داخل القاعدة",
                            "awaiting_approval": "التشغيل واقف لموافقة/إصلاح",
                            "blocked": "التشغيل محظور بالسياسة"}[status]}


start_run = create_run
propose_item = create_run


# ---------------------------------------------------------------------------
# انتقالات التشغيل والفشل وإعادة المحاولة
# ---------------------------------------------------------------------------
def _stage(run, stage_id):
    return next((s for s in run.get("stages") or [] if s.get("id") == stage_id),
                None)


def _recompute_actual(run):
    total = 0.0
    for stage in run.get("stages") or []:
        total += _num(stage.get("actualCost"), 0) or 0
    run["actualCost"] = round(total, 6)


def transition_run(payload=None, actor=None, now=None):
    """المنسّق يبلّغ نتيجة مرحلة. لا تنفيذ هنا، لكن الحواجز تطبق:
    لا نشر لقاعدة مقتولة/موقوفة، لا verify_live من غير رابط، ونتيجة
    نشر غير مؤكدة تقفل الإعادة التلقائية فوراً."""
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    stage_id = str(_field(payload, "stageId", "stage", default="") or "")
    stage_status = str(_field(payload, "status", "stageStatus", default="")
                       or "").strip().lower()
    if stage_id not in STAGE_IDS:
        return _err("invalid_stage", "مرحلة غير معروفة: %s" % stage_id)
    if stage_status not in ("pending", "running", "completed", "failed",
                            "skipped", "awaiting_approval",
                            "unknown_outcome", "blocked"):
        return _err("invalid_stage_status", "حالة مرحلة غير معروفة")
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        rule = _find_rule(data, run.get("ruleId")) or {}
        if run.get("status") in TERMINAL_RUN_STATUSES:
            return _err("run_terminal", "التشغيل منتهي (%s)" % run["status"])
        if run.get("status") == "published" and stage_id not in (
                "story_companion", "verify_live", "comments_analytics",
                "report"):
            return _err("already_published",
                        "التشغيل منشور أصلاً؛ المسموح التحقق/القصة/التعليقات/التقرير فقط")
        if run.get("status") == "unknown_outcome" and not _bool(
                payload.get("readback"), False):
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ لازم قراءة رجوعية/قرار يدوي قبل أي خطوة")
        if run.get("status") in ("awaiting_approval", "blocked", "paused") \
                and stage_status in ("running", "completed"):
            return _err("run_not_approved",
                        "التشغيل واقف (%s)؛ لا تنفيذ قبل موافقة/استئناف"
                        % run["status"])
        if stage_id in ("schedule_publish", "story_companion") \
                and stage_status in ("running", "completed") and (
                rule.get("status") != "approved" or not rule.get("enabled")
                or rule.get("killSwitch")):
            return _err("rule_not_active",
                        "القاعدة ليست معتمدة ومفعّلة الآن؛ النشر ممنوع")
        stage = _stage(run, stage_id)
        if stage is None:
            return _err("stage_not_found", "المرحلة غير موجودة في التشغيل")
        outputs = _sanitize(payload.get("outputs") or {})
        links = _sanitize(payload.get("links") or {})
        for key in ("postId", "permalink", "storyId", "storyLink", "mediaPath"):
            if payload.get(key):
                outputs[key] = _sanitize(payload[key])
        if payload.get("permalink"):
            links["permalink"] = _clean_url(payload["permalink"])
        if stage_id == "verify_live" and stage_status == "completed" and not (
                links.get("permalink") or outputs.get("permalink")
                or outputs.get("postId") or run.get("permalink")
                or run.get("postId")):
            return _err("readback_missing",
                        "التحقق الحي يحتاج رابطاً/معرّف منشور من القراءة الرجوعية")
        ts = _now_ts(now or payload.get("now"))
        unknown = stage_status == "unknown_outcome" or _bool(
            _field(payload, "outcomeUnknown", "unknownOutcome"), False)
        stage.update({
            "status": "unknown_outcome" if unknown else stage_status,
            "provider": str(payload.get("provider") or stage.get("provider") or "")[:100],
            "tool": str(_field(payload, "tool", "toolId", default="")
                        or stage.get("tool") or "")[:120],
            "plugin": str(payload.get("plugin") or stage.get("plugin") or "")[:120],
            "model": str(payload.get("model") or stage.get("model") or "")[:120],
            "error": _sanitize(str(payload.get("error") or ""))[:500],
        })
        if payload.get("actualCost") is not None:
            stage["actualCost"] = _num(payload.get("actualCost"), 0)
        if outputs:
            stage["outputs"].update(outputs)
            run["outputs"].update(outputs)
        if links:
            stage["links"].update(links)
            run["links"].update(links)
        if outputs.get("postId"):
            run["postId"] = str(outputs["postId"])[:200]
        if links.get("permalink") or outputs.get("permalink"):
            run["permalink"] = _clean_url(links.get("permalink")
                                          or outputs.get("permalink"))
        if stage_status == "running":
            stage["startedAt"] = ts
            stage["attempts"] = int(stage.get("attempts") or 0) + 1
            run["status"] = "running"
        if stage_status in ("completed", "failed", "skipped", "blocked") or unknown:
            stage["finishedAt"] = ts
        _recompute_actual(run)
        if unknown:
            run["status"] = "unknown_outcome"
            run["failure"] = {
                "kind": "unknown_outcome", "stageId": stage_id,
                "reason": stage["error"] or "نتيجة النشر غير مؤكدة",
                "retryable": False, "retryAllowed": False, "skipAllowed": False,
                "nextStep": "قراءة رجوعية من المنصة أو قرار يدوي؛ ممنوع الإعادة التلقائية",
                "at": ts}
            run["failureQueue"] = [dict(run["failure"])]
        elif stage_status == "failed":
            return _fail_locked(data, run, rule, info, payload, stage_id, ts)
        elif stage_id == "schedule_publish" and stage_status == "completed":
            run["status"] = "published"
            run["publishedAt"] = ts
        elif stage_id == "report" and stage_status == "completed":
            run["status"] = "completed"
        elif stage_status == "completed" and run.get("status") == "queued":
            run["status"] = "running"
        run["updatedAt"] = ts
        event = _audit(data, "run_stage_%s" % stage["status"], info,
                       rule_id=run["ruleId"], run_id=run["id"],
                       details={"stageId": stage_id,
                                "provider": stage.get("provider"),
                                "tool": stage.get("tool"),
                                "actualCost": stage.get("actualCost")}, now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "auditEvent": event,
                "message": "حالة المرحلة اتسجلت: %s" % stage["status"]}


record_stage_result = transition_run


def _fail_locked(data, run, rule, info, payload, stage_id, ts):
    kind = str(_field(payload, "failureKind", "errorKind", "kind",
                      default="permanent") or "permanent").strip().lower()
    reason = _sanitize(str(_field(payload, "error", "reason", default="")
                           or "فشل غير موصوف"))[:500]
    publish_stage = stage_id in ("schedule_publish", "story_companion")
    confirmed_not_sent = _bool(payload.get("confirmedNotSent"), False)
    unknown = kind in UNKNOWN_FAILURES or _bool(
        _field(payload, "outcomeUnknown", "unknownOutcome"), False) or (
        publish_stage and kind in ("timeout", "network") and not confirmed_not_sent)
    stage = _stage(run, stage_id)
    if stage:
        stage["status"] = "unknown_outcome" if unknown else "failed"
        stage["error"] = reason
        stage["finishedAt"] = ts
    retryable = (not unknown and kind in TRANSIENT_FAILURES
                 and int(run.get("retryCount") or 0)
                 < int(rule.get("retryLimit") or run.get("retryLimit") or 0)
                 and rule.get("status") == "approved"
                 and rule.get("enabled") and not rule.get("killSwitch"))
    if unknown:
        run["status"] = "unknown_outcome"
    elif run.get("status") != "published":
        run["status"] = "failed"
    run["failure"] = {
        "kind": "unknown_outcome" if unknown else kind, "stageId": stage_id,
        "reason": reason, "retryable": retryable, "retryAllowed": retryable,
        "skipAllowed": not unknown,
        "retryCount": int(run.get("retryCount") or 0),
        "retryLimit": int(rule.get("retryLimit") or run.get("retryLimit") or 0),
        "nextStep": ("قراءة رجوعية/قرار يدوي؛ ممنوع الإعادة التلقائية"
                     if unknown else
                     "إعادة محاولة داخل حد القاعدة" if retryable else
                     "تخطي/إصلاح يدوي؛ لا إعادة تلقائية"),
        "at": ts}
    run["failureQueue"] = [dict(run["failure"])]
    run["updatedAt"] = ts
    event = _audit(data, "run_failed", info, rule_id=run["ruleId"],
                   run_id=run["id"], details={"stageId": stage_id,
                                              "kind": run["failure"]["kind"],
                                              "retryable": retryable})
    _save(data)
    return {"ok": True, "item": copy.deepcopy(run), "failure": run["failure"],
            "auditEvent": event,
            "message": "الفشل اتسجل في طابور الفشل"}


def mark_failure(payload=None, actor=None, now=None):
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    stage_id = str(_field(payload, "stageId", "stage",
                          default="schedule_publish") or "schedule_publish")
    if stage_id not in STAGE_IDS:
        return _err("invalid_stage", "مرحلة غير معروفة")
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        if run.get("status") in TERMINAL_RUN_STATUSES:
            return _err("run_terminal", "التشغيل منتهي")
        if run.get("status") == "published" and stage_id == "schedule_publish":
            return _err("already_published", "التشغيل منشور أصلاً")
        rule = _find_rule(data, run.get("ruleId")) or {}
        return _fail_locked(data, run, rule, info, payload, stage_id,
                            _now_ts(now or payload.get("now")))


def retry_run(payload=None, actor=None, registry=None, now=None):
    """إعادة فقط لفشل عابر معروف، داخل retryLimit وسياسة حالية.
    unknown_outcome لا يُعاد أبداً من هنا."""
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        rule = _find_rule(data, run.get("ruleId"))
        if not rule:
            return _err("rule_not_found", "قاعدة التشغيل مش موجودة")
        if run.get("status") == "unknown_outcome" or (
                run.get("failure") or {}).get("kind") == "unknown_outcome":
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ الإعادة ممنوعة حتى قراءة رجوعية/قرار يدوي")
        if run.get("status") != "failed":
            return _err("not_failed", "الإعادة للتشغيلات الفاشلة فقط")
        failure = run.get("failure") or {}
        if failure.get("kind") not in TRANSIENT_FAILURES:
            return _err("not_retryable", "الفشل ليس عابراً معروفاً؛ لا إعادة تلقائية")
        if int(run.get("retryCount") or 0) >= int(rule.get("retryLimit") or 0):
            return _err("retry_limit_reached",
                        "وصل حد إعادة المحاولة في القاعدة (%d)"
                        % int(rule.get("retryLimit") or 0))
        decision = _evaluate(data, rule, run.get("item") or {}, actor=info,
                             registry=registry, now=now or payload.get("now"),
                             exclude_run_id=run["id"])
        # التكرار مع نفسه مستبعد؛ أي حاجب آخر يمنع الإعادة.
        if decision["decision"] == "blocked":
            return _err("policy_blocked", "السياسة الحالية تحظر الإعادة",
                        decision=decision)
        if decision["decision"] == "needs_approval" and not _is_admin(info):
            run["status"] = "awaiting_approval"
            run["decision"] = decision
            run["updatedAt"] = _now_ts(now)
            _save(data)
            return {"ok": True, "item": copy.deepcopy(run),
                    "decision": decision,
                    "message": "الإعادة واقفة لموافقة أدمن/مالك حسب السياسة الحالية"}
        run["retryCount"] = int(run.get("retryCount") or 0) + 1
        run["attempt"] = int(run.get("attempt") or 1) + 1
        failed_stage = _stage(run, failure.get("stageId") or "")
        if failed_stage:
            failed_stage.update({"status": "pending", "error": ""})
        run.update({"status": "queued", "failure": None, "failureQueue": [],
                    "decision": decision, "updatedAt": _now_ts(now)})
        event = _audit(data, "run_retried", info, rule_id=rule["id"],
                       run_id=run["id"],
                       details={"retryCount": run["retryCount"]}, now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "decision": decision,
                "auditEvent": event, "message": "التشغيل رجع للطابور لإعادة المحاولة"}


def approve_run(payload=None, actor=None, registry=None, now=None):
    """موافقة تصعيد خارج القاعدة: أدمن/مالك فقط، ولا تتجاوز الحواجب
    الصلبة (قتل/تكرار/ملصق AI/مصدر مطلوب/إعداد ناقص/حذف/أمن)."""
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        rule = _find_rule(data, run.get("ruleId"))
        if not rule:
            return _err("rule_not_found", "قاعدة التشغيل مش موجودة")
        if run.get("status") == "queued":
            return {"ok": True, "item": copy.deepcopy(run),
                    "message": "التشغيل داخل القاعدة المعتمدة أصلاً"}
        if run.get("status") != "awaiting_approval":
            return _err("not_awaiting_approval",
                        "التشغيل ليس واقفاً لموافقة (%s)" % run.get("status"))
        decision = _evaluate(data, rule, run.get("item") or {}, actor=info,
                             registry=registry, now=now or payload.get("now"),
                             exclude_run_id=run["id"])
        hard = [r for r in decision["reasons"]
                if r["severity"] == "blocked" or not r["overridableByAdmin"]]
        if hard:
            return _err("cannot_override",
                        "فيه أسباب لا تتجاوزها الموافقة: "
                        + " · ".join(r["messageAr"] for r in hard),
                        decision=decision)
        run.update({"status": "queued", "decision": decision,
                    "approvedBy": info["id"], "approvedAt": _now_ts(now),
                    "approvalOverrideCodes": [r["code"] for r in decision["reasons"]],
                    "approvalReason": _sanitize(str(payload.get("reason") or ""))[:500],
                    "failure": None, "failureQueue": [],
                    "updatedAt": _now_ts(now)})
        event = _audit(data, "run_approved_escalation", info,
                       rule_id=rule["id"], run_id=run["id"],
                       decision=decision["decision"],
                       details={"overrideCodes": run["approvalOverrideCodes"],
                                "reason": run["approvalReason"]}, now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "decision": decision,
                "auditEvent": event,
                "message": "التصعيد اتوافق عليه ورجع التشغيل للطابور"}


def reject_run(payload=None, actor=None, now=None):
    """رفض تصعيد: أدمن/مالك. المحرر يقدر يلغي/يتخطى تشغيله بـ cancel/skip."""
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        if run.get("status") in TERMINAL_RUN_STATUSES or run.get("status") == "published":
            return _err("run_terminal", "التشغيل منتهي/منشور")
        run.update({"status": "rejected", "updatedAt": _now_ts(now),
                    "cancelReason": _sanitize(str(payload.get("reason")
                                                  or "rejected"))[:500]})
        event = _audit(data, "run_rejected", info, rule_id=run["ruleId"],
                       run_id=run["id"], details={"reason": run["cancelReason"]},
                       now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "auditEvent": event,
                "message": "التشغيل اترفض"}


def _stop_run(payload, actor, now, terminal_status, action, minimum="editor"):
    info, problem = _require_actor(actor, minimum)
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        if not _is_admin(info) and info["role"] != "system" \
                and run.get("createdBy") not in ("", info["id"]) \
                and terminal_status == "skipped":
            return _err("forbidden", "التخطي لصاحب التشغيل أو أدمن/مالك")
        if run.get("status") in TERMINAL_RUN_STATUSES or run.get("status") == "published":
            return _err("run_terminal", "التشغيل منتهي/منشور")
        if run.get("status") == "unknown_outcome" and not _is_admin(info):
            return _err("unknown_outcome",
                        "النتيجة غير مؤكدة؛ القرار لأدمن/مالك بعد قراءة رجوعية")
        publish_running = any(
            s.get("id") in ("schedule_publish", "story_companion")
            and s.get("status") == "running" for s in run.get("stages") or [])
        if run.get("status") == "running" and publish_running:
            run["status"] = "unknown_outcome"
            run["stopRequested"] = True
            run["failure"] = {
                "kind": "unknown_outcome", "stageId": "schedule_publish",
                "reason": "اتطلب الإيقاف أثناء النشر؛ النتيجة غير مؤكدة",
                "retryable": False, "retryAllowed": False, "skipAllowed": False,
                "nextStep": "قراءة رجوعية من المنصة قبل أي قرار",
                "at": _now_ts(now)}
            run["failureQueue"] = [dict(run["failure"])]
            message = "الإيقاف أثناء النشر حوّل التشغيل لنتيجة غير مؤكدة"
        elif run.get("status") == "running":
            run["stopRequested"] = True
            message = "اتطلب إيقاف التشغيل الجاري؛ المنسّق يوقفه عند حد آمن"
        else:
            run["status"] = terminal_status
            run["cancelReason"] = _sanitize(
                str(payload.get("reason") or action))[:500]
            message = "التشغيل اتوقف"
        run["updatedAt"] = _now_ts(now)
        event = _audit(data, action, info, rule_id=run["ruleId"],
                       run_id=run["id"], details={"status": run["status"]},
                       now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "auditEvent": event,
                "message": message}


def pause_run(payload=None, actor=None, now=None):
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        if run.get("status") not in ("queued", "awaiting_approval"):
            return _err("cannot_pause", "الإيقاف المؤقت للمنتظر فقط")
        run.update({"status": "paused", "pauseReason": "manual",
                    "updatedAt": _now_ts(now)})
        event = _audit(data, "run_paused", info, rule_id=run["ruleId"],
                       run_id=run["id"], now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "auditEvent": event,
                "message": "التشغيل موقوف مؤقتاً"}


def resume_run(payload=None, actor=None, registry=None, now=None):
    info, problem = _require_actor(actor, "editor")
    if problem:
        return problem
    payload = payload or {}
    if registry is None:
        registry = payload.get("registry")
    with _LOCK:
        data = _load()
        run = _find_run(data, _field(payload, "runId", "id"))
        if not run:
            return _err("run_not_found", "التشغيل مش موجود")
        rule = _find_rule(data, run.get("ruleId"))
        if not rule:
            return _err("rule_not_found", "قاعدة التشغيل مش موجودة")
        if run.get("status") != "paused":
            return _err("not_paused", "التشغيل ليس موقوفاً")
        decision = _evaluate(data, rule, run.get("item") or {}, actor=info,
                             registry=registry, now=now or payload.get("now"),
                             exclude_run_id=run["id"])
        run["decision"] = decision
        run["status"] = "queued" if decision["decision"] == "auto_allowed" \
            else "awaiting_approval" if decision["decision"] == "needs_approval" \
            else "blocked"
        run["pauseReason"] = ""
        run["updatedAt"] = _now_ts(now)
        event = _audit(data, "run_resumed", info, rule_id=rule["id"],
                       run_id=run["id"], decision=decision["decision"], now=now)
        _save(data)
        return {"ok": True, "item": copy.deepcopy(run), "decision": decision,
                "auditEvent": event, "message": "التشغيل اتقيّم من جديد: %s"
                % run["status"]}


def stop_run(payload=None, actor=None, now=None):
    return _stop_run(payload, actor, now, "cancelled", "run_stopped")


def cancel_run(payload=None, actor=None, now=None):
    return _stop_run(payload, actor, now, "cancelled", "run_cancelled")


def skip_run(payload=None, actor=None, now=None):
    return _stop_run(payload, actor, now, "skipped", "run_skipped")


def kill_run(payload=None, actor=None, now=None):
    return _stop_run(payload, actor, now, "cancelled", "run_killed",
                     minimum="admin")


# ---------------------------------------------------------------------------
# طابور/تاريخ/حالة/ميزانية/تدقيق
# ---------------------------------------------------------------------------
def _visible_runs(data, info, payload):
    rule_id = str(_field(payload or {}, "ruleId", default="") or "")
    rows = []
    for run in data[RUNS_KEY]:
        if not isinstance(run, dict):
            continue
        if rule_id and run.get("ruleId") != rule_id:
            continue
        rule = _find_rule(data, run.get("ruleId")) or {}
        if _scope_problem(info, rule):
            continue
        rows.append(run)
    rows.sort(key=lambda r: int(r.get("createdAt") or 0), reverse=True)
    limit = max(1, min(_int((payload or {}).get("limit"), 100), 500))
    return rows[:limit]


def list_runs(payload=None, actor=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        items = [copy.deepcopy(r) for r in _visible_runs(_load(), info, payload)]
    return {"ok": True, "items": items, "count": len(items)}


def queue(payload=None, actor=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        rows = _visible_runs(_load(), info, payload)
    groups = {
        "queued": [r for r in rows if r.get("status") == "queued"],
        "running": [r for r in rows if r.get("status") == "running"],
        "awaitingApproval": [r for r in rows
                             if r.get("status") == "awaiting_approval"],
        "paused": [r for r in rows if r.get("status") == "paused"],
        "failureQueue": [r for r in rows
                         if r.get("status") in ("failed", "blocked",
                                                "unknown_outcome")],
        "unknownOutcome": [r for r in rows
                           if r.get("status") == "unknown_outcome"],
    }
    return {"ok": True,
            **{k: copy.deepcopy(v) for k, v in groups.items()},
            "counts": {k: len(v) for k, v in groups.items()}}


def history(payload=None, actor=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        rows = _visible_runs(_load(), info, payload)
    items = [copy.deepcopy(r) for r in rows
             if r.get("status") in TERMINAL_RUN_STATUSES
             or r.get("status") in ("published", "failed", "blocked",
                                    "unknown_outcome")]
    return {"ok": True, "items": items, "count": len(items)}


def budget_usage(payload=None, actor=None, now=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    payload = payload or {}
    with _LOCK:
        data = _load()
        rules = [r for r in data[RULES_KEY] if isinstance(r, dict)
                 and not _scope_problem(info, r)
                 and (not payload.get("ruleId")
                      or r.get("id") == payload.get("ruleId"))]
        rows = []
        for rule in rules:
            moment = _parse_time(now or payload.get("now")) \
                or datetime.now(timezone.utc)
            local = moment.astimezone(_tz(rule.get("timezone")))
            start = local.replace(hour=0, minute=0, second=0, microsecond=0)
            usage = _budget_usage(data, rule, int(start.timestamp()),
                                  int((start + timedelta(days=1)).timestamp()))
            rows.append({"ruleId": rule["id"], "ruleName": rule.get("name"),
                         "date": local.strftime("%Y-%m-%d"),
                         "timezone": rule.get("timezone"), **usage,
                         "capPerRun": rule.get("budgetCapPerRun"),
                         "capPerDay": rule.get("budgetCapPerDay"),
                         "remainingToday": round(
                             float(rule.get("budgetCapPerDay") or 0)
                             - usage["total"], 6),
                         "currency": rule.get("budgetCurrency")})
    return {"ok": True, "items": rows,
            "totalToday": round(sum(r["total"] for r in rows), 6)}


def status(payload=None, actor=None, now=None):
    info, problem = _require_actor(actor, "viewer")
    if problem:
        return problem
    with _LOCK:
        data = _load()
        rules = [r for r in data[RULES_KEY] if isinstance(r, dict)
                 and not _scope_problem(info, r)]
        runs = _visible_runs(data, info, {"limit": 500})
    rule_counts, run_counts = {}, {}
    for rule in rules:
        rule_counts[rule.get("status")] = rule_counts.get(rule.get("status"), 0) + 1
    for run in runs:
        run_counts[run.get("status")] = run_counts.get(run.get("status"), 0) + 1
    budgets = budget_usage(payload, actor=info, now=now)["items"]
    next_actions = []
    if run_counts.get("unknown_outcome"):
        next_actions.append("نتائج غير مؤكدة تحتاج قراءة رجوعية/قرار يدوي قبل أي إعادة")
    if run_counts.get("awaiting_approval"):
        next_actions.append("تصعيدات واقفة لموافقة أدمن/مالك أو إصلاح أسبابها")
    if run_counts.get("failed"):
        next_actions.append("فشل في الطابور: إعادة عابرة داخل الحد أو تخطي")
    if not rules:
        next_actions.append("لا قواعد بعد؛ أنشئ مسودة ثم اعتماد أدمن/مالك")
    return {"ok": True, "rules": {"count": len(rules), "byStatus": rule_counts,
                                  "items": copy.deepcopy(rules)},
            "runs": {"count": len(runs), "byStatus": run_counts},
            "queueCounts": queue(payload, actor=info)["counts"],
            "budgetToday": budgets, "nextActionsAr": next_actions,
            "storageKeys": [RULES_KEY, RUNS_KEY, AUDIT_KEY]}


def audit_log(payload=None, actor=None):
    info, problem = _require_actor(actor, "admin")
    if problem:
        return problem
    payload = payload or {}
    limit = max(1, min(_int(payload.get("limit"), 100), 500))
    with _LOCK:
        items = [copy.deepcopy(e) for e in reversed(_load()[AUDIT_KEY][-limit:])]
    return {"ok": True, "items": items, "count": len(items)}


# أسماء بديلة واضحة للمنسّق/الواجهة
get_status = status
list_queue = queue
list_history = history
get_budget_usage = budget_usage
