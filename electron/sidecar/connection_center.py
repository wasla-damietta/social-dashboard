"""مركز الربط والاكتشاف في Social Counter — باك إند فقط، من غير واجهة.

المنسّق (server/UI/chat) يوجّه الطلبات هنا. الموديول ده بيخطّط وبيتحقق،
ومش بيخترع اتصالات: كل عنصر له ``route`` صادق يفرّق بين اللي منفّذ فعلاً
داخل التطبيق واللي مجرد كتالوج/إعداد ناقص.

سياسة المتصفح (اختيار محمد): الدخول والموافقة وكلمة السر و2FA والباسكي
في المتصفح **الخارجي**؛ الإدارة والتوثيق واللوحات بعد الربط في المتصفح
**الداخلي**؛ المفاتيح والأسرار في **نموذج آمن** داخل التطبيق. مفيش كلمة
سر أو توكن أو كود تحقق بيُطلب أو بيظهر في الشات أو في أي رد من هنا.

الواجهة العامة (كل الردود JSON-able ومن غير أي قيمة سرية):

- ``catalog(actor=None, snapshot=None, keys=None, query="", category=None,
  include_internal=False, include_discovery=False)``
  -> ``{ok, actor, profileId, counts, routes, browserPolicy, items, note}``
  كل item فيه: id/key/name/category/status/route/connected/configured/
  verification/usable/usableWithApproval/missing/fields(present فقط)/
  requiredRole/approvalRequired/browserMode/loginBrowser/managementBrowser/
  officialUrl/managementUrl/health/actions[]/nextStep/metadata.
- ``get_item(item_id, actor=None, snapshot=None, keys=None)`` -> item أو None
  (يقبل معرّفاً كاملاً ``plugin:facebook`` أو مفتاحاً/اسماً مستعاراً).
- ``parse_intent(text, actor=None, snapshot=None, keys=None,
  check_status=False)`` -> نية ربط عربي/إنجليزي: action/targetId/route/
  browserMode/requiredRole/approvalRequired/safeToAutoRun/nextStep.
  أي سرّ شكله باين في النص بيرفض النية ويتحذف من ``redactedText``.
- ``plan_connection(item_id, action="connect", actor=None, snapshot=None,
  keys=None, approved=False, context=None)`` -> خطوة تالية دقيقة +
  descriptor يقدر المنسّق/الواجهة ينفّذه (endpoint/payload template من
  غير أسرار، أو فتح خارجي/داخلي، أو نموذج آمن) + بوابات الدور والموافقة.
- ``validate_external_url(url, item_id=None, purpose="login",
  allow_unknown=False)`` و``validate_public_url(url)`` (SSRF) و
  ``internal_management(item_id, actor=None, ...)``.
- ``discovery_catalog(query="", actor=None)`` -> كتالوج رسمي منتقى،
  اكتشاف فقط، من غير ادعاء أي تكامل.
- ``inspect_discovery_input(value, actor=None)`` -> فحص رابط/مواصفة
  المستخدم (حجم/SSRF/أسرار) ومسودة Custom JSON تصريحية لو أمكن.
- ``draft_custom_plugin(spec, actor=None)`` /
  ``install_custom_plugin(spec, actor=None, approved=False, snapshot=None,
  persist=None)`` (يثبّت **موقوفاً** وبموافقة admin/owner فقط) /
  ``set_custom_plugin_enabled(key, enabled, actor=None, approved=False,
  snapshot=None, persist=None)`` (التفعيل موافقة منفصلة).
- ``probe_descriptor(url, actor=None)`` / ``probe_public_url(url,
  actor=None, approved=False, fetcher=None)`` — GET فقط، بموافقة،
  وإعادة تحقق SSRF؛ من غير موافقة مفيش أي نداء شبكة.
- ``audit_event(action, actor, target_id, result, details=None)`` و
  ``scan_secrets(text)`` / ``redact_secrets(text)`` و
  ``normalize_actor(actor)`` / ``role_allowed(actor, minimum)``.

``snapshot``/``keys`` اختياريان للاختبار ولعزل مساحات العمل: لو اتمرّروا
مش بنقرا مخزن الجهاز؛ ولو ``snapshot`` اتمرّر لـ install/enable بيتم
تعديله في مكانه (ومش بيترجع في الرد عشان ممكن يحتوي أسراراً مشفّرة)،
والحفظ على القرص بيحصل بس لو ``persist=True`` أو لو مفيش snapshot أصلاً.
"""
import copy
import hashlib
import ipaddress
import json
import re
import time
import unicodedata
import urllib.parse

# ------------------------------------------------------------------ ثوابت

ROLES = ("viewer", "editor", "admin", "owner")
ROLE_RANK = {role: index for index, role in enumerate(ROLES)}

ROUTES = ("oauth_external", "secure_key", "browser_session_manual",
          "share_only", "catalog_only", "setup_required", "custom_json",
          "internal")
ROUTE_LABELS = {
    "oauth_external": "موافقة OAuth رسمية في المتصفح الخارجي",
    "secure_key": "مفتاح/بيانات ربط في نموذج آمن داخل التطبيق",
    "browser_session_manual": "جلسة متصفح يدوية — علامة تأكيد فقط، مش اتصال API موثّق",
    "share_only": "مشاركة يدوية فقط — المستخدم يضغط نشر بنفسه",
    "catalog_only": "كتالوج/اكتشاف فقط — مفيش محوّل تنفيذ داخل التطبيق",
    "setup_required": "يحتاج إعداداً/محوّلاً داخل التطبيق قبل أي استخدام",
    "custom_json": "بلجن JSON تصريحي — من غير تنفيذ كود",
    "internal": "قدرة داخلية في التطبيق",
}

BROWSER_POLICY = {
    "login": "external",
    "consent": "external",
    "password2faPasskey": "external",
    "management": "internal",
    "docsDashboards": "internal",
    "credentials": "secure_form",
    "note": ("الدخول والموافقة وكلمة السر و2FA والباسكي في المتصفح الخارجي؛ "
             "الإدارة والتوثيق واللوحات بعد الربط في الداخلي؛ المفاتيح في "
             "نموذج آمن داخل التطبيق، ومش في الشات أبداً."),
}

# روابط رسمية معروفة: (توثيق/مطوّرين، إدارة/لوحة، دخول)
OFFICIAL = {
    "facebook": ("https://developers.facebook.com/docs/facebook-login/",
                 "https://business.facebook.com/", "https://www.facebook.com/login"),
    "instagram": ("https://developers.facebook.com/docs/instagram-platform/",
                  "https://www.instagram.com/", "https://www.instagram.com/accounts/login/"),
    "tiktok": ("https://developers.tiktok.com/", "https://www.tiktok.com/",
               "https://www.tiktok.com/login"),
    "youtube": ("https://developers.google.com/youtube/v3",
                "https://studio.youtube.com/", "https://accounts.google.com/"),
    "google": ("https://developers.google.com/workspace",
               "https://myaccount.google.com/permissions", "https://accounts.google.com/"),
    "gworkspace": ("https://developers.google.com/workspace",
                   "https://drive.google.com/", "https://accounts.google.com/"),
    "telegram": ("https://core.telegram.org/bots", "https://web.telegram.org/",
                 "https://web.telegram.org/"),
    "discord": ("https://discord.com/developers/docs/intro",
                "https://discord.com/channels/@me", "https://discord.com/login"),
    "bluesky": ("https://docs.bsky.app/", "https://bsky.app/", "https://bsky.app/"),
    "mastodon": ("https://docs.joinmastodon.org/", "https://mastodon.social/",
                 "https://mastodon.social/auth/sign_in"),
    "metaads": ("https://developers.facebook.com/docs/marketing-api/",
                "https://business.facebook.com/adsmanager", "https://www.facebook.com/login"),
    "x": ("https://developer.x.com/", "https://x.com/", "https://x.com/i/flow/login"),
    "threads": ("https://developers.facebook.com/docs/threads/",
                "https://www.threads.net/", "https://www.threads.net/login"),
    "whatsapp": ("https://developers.facebook.com/docs/whatsapp/",
                 "https://web.whatsapp.com/", ""),
    "reddit": ("https://www.reddit.com/dev/api/", "https://www.reddit.com/",
               "https://www.reddit.com/login"),
    "github": ("https://docs.github.com/en/rest", "https://github.com/",
               "https://github.com/login"),
    "runway": ("https://docs.dev.runwayml.com/", "https://runwayml.com/",
               "https://runwayml.com/"),
    "canva": ("https://www.canva.dev/docs/connect/", "https://www.canva.com/",
              "https://www.canva.com/"),
    "vidiq": ("https://vidiq.com/", "https://vidiq.com/", "https://vidiq.com/"),
    "meta_ai": ("https://www.meta.ai/", "https://www.meta.ai/", "https://www.meta.ai/"),
}

# نطاقات رسمية مسموحة للفتح الخارجي لكل مفتاح معروف (النطاق نفسه أو فرع منه)
ALLOWLIST = {
    "facebook": ("facebook.com", "developers.facebook.com", "business.facebook.com"),
    "instagram": ("instagram.com", "developers.facebook.com"),
    "tiktok": ("tiktok.com", "developers.tiktok.com", "open.tiktokapis.com"),
    "youtube": ("youtube.com", "google.com", "googleapis.com", "developers.google.com"),
    "google": ("google.com", "googleapis.com", "developers.google.com"),
    "gworkspace": ("google.com", "googleapis.com", "developers.google.com"),
    "telegram": ("telegram.org", "core.telegram.org", "t.me"),
    "discord": ("discord.com", "discord.gg"),
    "bluesky": ("bsky.app", "bsky.social", "docs.bsky.app"),
    "mastodon": ("joinmastodon.org", "mastodon.social"),
    "metaads": ("facebook.com", "developers.facebook.com", "business.facebook.com"),
    "x": ("x.com", "twitter.com", "developer.x.com"),
    "threads": ("threads.net", "threads.com", "developers.facebook.com"),
    "whatsapp": ("whatsapp.com", "developers.facebook.com"),
    "reddit": ("reddit.com",),
    "github": ("github.com", "docs.github.com", "api.github.com"),
    "runway": ("runwayml.com", "dev.runwayml.com", "docs.dev.runwayml.com"),
    "canva": ("canva.com", "canva.dev", "canva.link"),
    "vidiq": ("vidiq.com",),
    "meta_ai": ("meta.ai", "facebook.com"),
}

FACEBOOK_REDIRECT_URI = "http://127.0.0.1:53682/facebook/callback"
MAX_URL_CHARS = 2048
MAX_INPUT_CHARS = 65536
PROBE_TIMEOUT_SECONDS = 5
PROBE_MAX_BYTES = 65536

_SECRET_WARNING = ("وقف — شكله فيه سرّ (كلمة سر/توكن/مفتاح/كود تحقق) في "
                   "الرسالة، فمحذوف ومش هيتستخدم. متبعتش أسرار في الشات: "
                   "الدخول والموافقة في المتصفح الخارجي، والمفاتيح في "
                   "النموذج الآمن داخل التطبيق. لو السرّ ده حقيقي واتنشر "
                   "بره الجهاز، غيّره/ألغه من المنصة.")


# ------------------------------------------------------------- أدوار/actor

def normalize_actor(actor=None):
    """{id,name,role,profileId} من أشكال actor المختلفة، من غير أسرار."""
    source = {}
    if isinstance(actor, dict):
        source.update(actor)
        nested = actor.get("actor") or actor.get("user")
        if isinstance(nested, dict):
            merged = dict(nested)
            merged.update({k: v for k, v in actor.items()
                           if k not in ("actor", "user")})
            source = merged
    elif actor:
        source["id"] = actor
    role = str(source.get("role") or source.get("userRole")
               or source.get("user_role") or "").strip().lower()
    if role not in ROLES:
        role = ""
    return {
        "id": str(source.get("id") or source.get("userId")
                  or source.get("username") or "").strip(),
        "name": str(source.get("name") or source.get("displayName") or "").strip(),
        "role": role,
        "profileId": str(source.get("profileId") or source.get("profile_id")
                         or source.get("profile") or "").strip(),
    }


def role_allowed(actor, minimum="viewer"):
    """دور معروف لازم يعدّي الحد؛ غياب الدور = مسار قديم من غير مستخدمين.

    ملحوظة للمنسّق: بعد تفعيل المستخدمين المحليين لازم يمرّر actor دايماً؛
    غياب الدور هنا توافق خلفي بس، مش صلاحية.
    """
    role = normalize_actor(actor)["role"]
    if not role:
        return True
    return ROLE_RANK[role] >= ROLE_RANK.get(minimum, 0)


def _role_known(actor):
    return bool(normalize_actor(actor)["role"])


# ----------------------------------------------------------- فحص الأسرار

_SHAPE_PATTERNS = [
    ("private_key", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
        re.S)),
    ("discord_webhook", re.compile(
        r"https://(?:discord(?:app)?\.com)/api/webhooks/\S+", re.I)),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{12,}", re.I)),
    ("api_key_shape", re.compile(
        r"\b(?:sk-ant-|sk-|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|xox[baprs]-|"
        r"AIza|EAAB|AKIA|glpat-|hf_|r8_)[A-Za-z0-9._\-]{8,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\."
                       r"[A-Za-z0-9_\-]{4,}")),
    ("long_hex", re.compile(r"\b[0-9a-fA-F]{40,}\b")),
    ("long_token", re.compile(
        r"\b(?=[A-Za-z0-9_\-]{48,}\b)(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9_\-]{48,}\b")),
]
_LABEL_RE = re.compile(
    r"(?i)(password|passwd|pwd|passphrase|client[_ ]?secret|app[_ ]?secret|"
    r"access[_ ]?token|refresh[_ ]?token|api[_ ]?key|secret|token|otp|2fa|"
    r"verification code|كلمة السر|كلمة المرور|الباسورد|باسورد|التوكن|توكن|"
    r"رمز التحقق|كود التحقق|المفتاح السري|السر)\b")
_LABEL_SKIP = {"هي", "هو", "is", "the", "بتاعي", "بتاعتي", "بتاع", "من", "في",
               "على", "لازم", "مش", "لا", "ده", "دي", "ايه", "إيه", "؟", "?"}
_PLACEHOLDER_RE = re.compile(r"^\{[a-z][a-z0-9_]*\}$")


def _secret_spans(text):
    """[(start,end,type)] لمواضع شكلها سرّ. القيم نفسها مش بتطلع بره."""
    text = str(text or "")
    spans = []
    for kind, pattern in _SHAPE_PATTERNS:
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end(), kind))
    for match in _LABEL_RE.finditer(text):
        tail = text[match.end():match.end() + 80]
        # قيمة بعد الليبل: فاصل اختياري (: = هي is) ثم أول كلمة
        value_match = re.match(r"\s*(?:[:=]\s*|هي\s+|هو\s+|is\s+)?"
                               r"[\"']?([^\s\"',،؛]{4,})", tail)
        if not value_match:
            continue
        value = value_match.group(1).strip()
        if value.lower() in _LABEL_SKIP or _PLACEHOLDER_RE.match(value):
            continue
        if value.startswith("{") or value.startswith("http"):
            continue
        # الليبل لوحده في جملة عادية (مثلاً «التوكن انتهى») مش سرّ: لازم
        # فاصل صريح أو قيمة شكلها قيمة (أرقام/رموز/طول) مش كلمة عربية عادية.
        between = tail[:value_match.start(1)]
        explicit = any(mark in between for mark in (":", "=", "هي", "هو", "is"))
        strong_label = match.group(0).lower() in (
            "password", "passwd", "pwd", "passphrase", "otp", "2fa",
            "كلمة السر", "كلمة المرور", "الباسورد", "باسورد",
            "رمز التحقق", "كود التحقق")
        common_word = value.lower() in (
            "expired", "wrong", "reset", "change", "forgot", "انتهى",
            "انتهت", "غلط", "غير", "نسيت", "تغيير")
        value_like = bool(re.search(r"\d", value)) or len(value) >= 12 or \
            bool(re.search(r"[_\-.]", value)) or \
            (strong_label and not common_word)
        if explicit or value_like:
            start = match.end() + value_match.start(1)
            spans.append((start, start + len(value), "labeled_secret"))
    # كود تحقق رقمي جنب ليبل التحقق
    for match in re.finditer(r"(?i)(otp|2fa|verification code|رمز التحقق|"
                             r"كود التحقق)[^\d]{0,20}(\d{4,8})\b", text):
        spans.append((match.start(2), match.end(2), "otp_code"))
    spans.sort()
    merged = []
    for start, end, kind in spans:
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end), merged[-1][2])
        else:
            merged.append((start, end, kind))
    return merged


def scan_secrets(text):
    """[{type,count}] فقط — من غير أي قيمة."""
    counts = {}
    for _start, _end, kind in _secret_spans(text):
        counts[kind] = counts.get(kind, 0) + 1
    return [{"type": kind, "count": count} for kind, count in sorted(counts.items())]


def redact_secrets(text):
    """(نص محذوف منه الأسرار، findings)."""
    text = str(text or "")
    spans = _secret_spans(text)
    out, cursor = [], 0
    for start, end, _kind in spans:
        out.append(text[cursor:start])
        out.append("[محذوف]")
        cursor = end
    out.append(text[cursor:])
    return "".join(out), scan_secrets(text)


def _sanitize(value, depth=0):
    """نسخة آمنة للتدقيق/الردود: مفاتيح سرية تتشال وقيمها تتحذف."""
    if depth > 4:
        return "[…]"
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            name = str(key)
            if re.search(r"(?i)(password|secret|token|api[_-]?key|otp|2fa|"
                         r"credential|authorization|cookie)", name) and \
                    not name.endswith(("Present", "Configured", "Required")):
                out[name] = "[محذوف]"
            else:
                out[name] = _sanitize(item, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, depth + 1) for item in list(value)[:20]]
    if isinstance(value, str):
        return redact_secrets(value)[0][:300]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:120]


def audit_event(action, actor=None, target_id="", result="", details=None):
    """حدث جاهز للحفظ عند المنسّق/local_auth — من غير أي سرّ."""
    info = normalize_actor(actor)
    return {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "actorId": info["id"], "actorName": info["name"], "role": info["role"],
        "profileId": info["profileId"], "action": str(action or "")[:80],
        "target": str(target_id or "")[:120], "result": str(result or "")[:40],
        "details": _sanitize(details or {}),
    }


# ------------------------------------------------------------- تحقق الروابط

_PRIVATE_SUFFIXES = (".local", ".internal", ".lan", ".home", ".corp",
                     ".intranet", ".invalid", ".test", ".example", ".onion")
_METADATA_HOSTS = {"metadata.google.internal", "metadata", "instance-data"}
_SECRET_QUERY_PARAMS = {"access_token", "refresh_token", "id_token", "token",
                        "api_key", "apikey", "password", "passwd", "secret",
                        "client_secret", "app_secret", "otp", "code_verifier"}


def _host_problem(host):
    """سبب رفض المضيف كعنوان عام، أو '' لو سليم شكلياً."""
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return "مفيش مضيف في الرابط"
    if host in _METADATA_HOSTS or host == "localhost" or \
            host.endswith(".localhost"):
        return "مضيف محلي/ميتاداتا غير مسموح"
    if "_" in host or " " in host:
        return "اسم المضيف غير صالح"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        if not address.is_global:
            return "عنوان IP غير عام (خاص/محلي/محجوز) غير مسموح"
        return "عناوين IP الرقمية غير مسموحة هنا — استخدم اسم موقع رسمي"
    if "." not in host:
        return "اسم مضيف غير عام (من غير نطاق)"
    if host.endswith(_PRIVATE_SUFFIXES):
        return "نطاق داخلي/غير عام غير مسموح"
    labels = host.split(".")
    if any(not label or len(label) > 63 for label in labels) or \
            not re.fullmatch(r"[a-z0-9.\-]+", host):
        return "اسم المضيف غير صالح"
    return ""


def _parse_url(url):
    raw = str(url or "").strip()
    if not raw or len(raw) > MAX_URL_CHARS:
        return None, "الرابط فاضي أو طويل زيادة"
    if any(ord(ch) < 0x20 for ch in raw):
        return None, "الرابط فيه حروف تحكم"
    try:
        parts = urllib.parse.urlparse(raw)
        _port = parts.port  # يرفع ValueError لو البورت غلط
    except ValueError:
        return None, "الرابط مش صالح"
    return parts, ""


def _is_app_loopback(parts):
    """روابط loopback اللي التطبيق نفسه بيولّدها بس (callback/نموذج آمن)."""
    if parts.scheme != "http" or (parts.hostname or "") != "127.0.0.1":
        return ""
    if parts.username or parts.password:
        return ""
    raw = urllib.parse.urlunparse(parts)
    if raw == FACEBOOK_REDIRECT_URI:
        return "facebook_callback"
    if parts.path in ("", "/") and parts.port:
        query = urllib.parse.parse_qs(parts.query)
        if set(query) <= {"t"}:
            return "app_loopback"
    return ""


def validate_public_url(url):
    """تحقق SSRF شكلي لرابط عام: HTTPS، مضيف عام، من غير بيانات دخول.

    مفيش حلّ DNS هنا (ده شبكة)؛ الـ probe بيعيد التحقق وبيفحص العناوين
    المحلولة قبل أي نداء. الرد من غير قيمة أي باراميتر سرّي.
    """
    parts, problem = _parse_url(url)
    if problem:
        return {"ok": False, "message": problem, "url": "", "host": ""}
    if parts.scheme != "https":
        return {"ok": False, "message": "لازم الرابط يبدأ بـ https://",
                "url": "", "host": parts.hostname or ""}
    if parts.username or parts.password or "@" in parts.netloc:
        return {"ok": False, "message": "بيانات دخول جوّه الرابط غير مسموحة",
                "url": "", "host": parts.hostname or ""}
    if parts.port not in (None, 443):
        return {"ok": False, "message": "بورت غير قياسي غير مسموح",
                "url": "", "host": parts.hostname or ""}
    problem = _host_problem(parts.hostname or "")
    if problem:
        return {"ok": False, "message": problem, "url": "",
                "host": parts.hostname or ""}
    query = urllib.parse.parse_qs(parts.query)
    bad = sorted(set(name.lower() for name in query) & _SECRET_QUERY_PARAMS)
    if bad:
        return {"ok": False, "host": parts.hostname or "", "url": "",
                "message": "الرابط فيه باراميتر سرّي (" + "، ".join(bad) +
                           ") — شيله ومتشاركش الرابط ده"}
    return {"ok": True, "message": "", "host": (parts.hostname or "").lower(),
            "url": urllib.parse.urlunparse(parts._replace(fragment=""))}


def _allowlisted(host, domains):
    host = (host or "").lower().rstrip(".")
    return any(host == domain or host.endswith("." + domain)
               for domain in domains or ())


def _domains_for(item_id, item=None):
    key = ""
    if item:
        key = str(item.get("key") or "")
    if not key and item_id:
        key = str(item_id).split(":")[-1].strip().lower()
    domains = list(ALLOWLIST.get(key) or ())
    for field in ("officialUrl", "managementUrl", "url"):
        value = (item or {}).get(field) or ""
        host = urllib.parse.urlparse(value).hostname if value else ""
        if host and not _host_problem(host):
            domains.append(host.lower())
    if key in ("youtube_oauth", "google_youtube"):
        domains.extend(ALLOWLIST["youtube"])
    return key, tuple(dict.fromkeys(domains))


def validate_external_url(url, item_id=None, purpose="login",
                          allow_unknown=False, item=None):
    """هل الرابط ده يتفتح في المتصفح الخارجي بأمان؟

    HTTPS بس، إلا روابط loopback اللي التطبيق ولّدها بالحرف. لو العنصر
    معروف، المضيف لازم يكون في قائمة نطاقاته الرسمية. ``allow_unknown``
    يسمح بمضيف عام غير معروف مع تحذير صريح (للاكتشاف بعد موافقة).
    """
    parts, problem = _parse_url(url)
    if problem:
        return {"ok": False, "message": problem, "url": "", "host": "",
                "browserMode": "external", "allowlisted": False}
    loopback = _is_app_loopback(parts)
    if loopback:
        return {"ok": True, "message": "رابط loopback مولّد من التطبيق",
                "url": urllib.parse.urlunparse(parts), "host": "127.0.0.1",
                "browserMode": "secure_form" if purpose == "secure_form"
                else "external",
                "allowlisted": True, "loopback": loopback}
    if parts.scheme != "https":
        return {"ok": False, "url": "", "host": parts.hostname or "",
                "browserMode": "external", "allowlisted": False,
                "message": "مخطط رابط غير مسموح — HTTPS بس للفتح الخارجي"}
    public = validate_public_url(url)
    if not public["ok"]:
        public.update({"browserMode": "external", "allowlisted": False})
        return public
    # redirect_uri جوّه رابط موافقة لازم يكون loopback التطبيق بالحرف
    query = urllib.parse.parse_qs(parts.query)
    for value in query.get("redirect_uri") or []:
        redirect_parts, redirect_problem = _parse_url(value)
        if redirect_problem or not _is_app_loopback(redirect_parts):
            return {"ok": False, "url": "", "host": public["host"],
                    "browserMode": "external", "allowlisted": False,
                    "message": "redirect_uri مش رابط loopback بتاع التطبيق"}
    key, domains = _domains_for(item_id, item)
    listed = _allowlisted(public["host"], domains)
    if domains and not listed:
        return {"ok": False, "url": "", "host": public["host"],
                "browserMode": "external", "allowlisted": False,
                "message": "المضيف ده مش من النطاقات الرسمية المعروفة لـ "
                           + (key or "العنصر ده") + " — مش هنفتحه كرابط دخول"}
    if not domains and not allow_unknown:
        return {"ok": False, "url": "", "host": public["host"],
                "browserMode": "external", "allowlisted": False,
                "message": "مضيف غير معروف — محتاج تأكيد/موافقة قبل الفتح الخارجي"}
    return {"ok": True, "url": public["url"], "host": public["host"],
            "browserMode": "external", "allowlisted": listed,
            "message": "" if listed else
                       "مضيف عام غير مدرج رسمياً — اتأكد إنه الموقع الصح قبل الدخول"}


# ------------------------------------------------------------- مخزن/حالة

def _load_snapshot(snapshot):
    if isinstance(snapshot, dict):
        return snapshot
    try:
        from providers import store  # noqa: PLC0415
        data = store.load_snapshot()
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 - حالة ناقصة بدل ما نقع
        return {}


def _load_keys(keys):
    """مفاتيح المزوّدين للوجود فقط؛ القيم عمرها ما بتطلع في رد."""
    if isinstance(keys, dict):
        return keys
    try:
        from providers import store  # noqa: PLC0415
        data = store.load()
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _open(value):
    try:
        import secure  # noqa: PLC0415
        opened = secure.open_account(value or {})
    except Exception:  # noqa: BLE001
        return {}
    return opened if isinstance(opened, dict) else {}


def _present(record, *names):
    return any(str((record or {}).get(name) or "").strip() for name in names)


def _facebook_detail(snapshot):
    app = _open(snapshot.get("facebook_oauth_app") or {})
    oauth = _open(snapshot.get("facebook_oauth") or {})
    publisher = _open((snapshot.get("publishers") or {}).get("facebook") or {})
    return {
        "appConfigured": _present(app, "id") and _present(app, "secret"),
        "appIdPresent": _present(app, "id"),
        "oauthConnected": _present(oauth, "token") and _present(oauth, "page_id"),
        "pageName": str(oauth.get("page_name") or publisher.get("page_name") or ""),
        "userName": str(oauth.get("user_name") or ""),
        "scopes": oauth.get("scopes") if isinstance(oauth.get("scopes"), list) else [],
        "connectedAt": str(oauth.get("connected_at") or ""),
        "manualTokenConfigured": _present(publisher, "token")
        and str(publisher.get("source") or "") != "oauth",
        "redirectUri": FACEBOOK_REDIRECT_URI,
    }


def _google_detail(snapshot):
    client = _open(snapshot.get("google_client") or {})
    tokens = _open(snapshot.get("google_tokens") or {})
    upload = _open(snapshot.get("youtube_upload_token") or {})
    account = (snapshot.get("accounts") or {}).get("youtube") or {}
    if not isinstance(account, dict):
        account = {}
    now = time.time()

    def expiry(record, *names):
        for name in names:
            try:
                value = float(record.get(name) or 0)
            except (TypeError, ValueError):
                value = 0
            if value:
                return value
        return 0.0

    read_expiry = expiry(tokens, "expires_at", "expires")
    upload_expiry = expiry(upload, "expires", "expires_at")
    return {
        "clientConfigured": _present(client, "id") and _present(client, "secret"),
        "clientIdPresent": _present(client, "id"),
        "readLinked": _present(tokens, "refresh_token", "access_token"),
        "readScopes": str(tokens.get("scope") or ""),
        "readExpiresAt": read_expiry or None,
        "readExpired": bool(read_expiry and read_expiry <= now
                            and not _present(tokens, "refresh_token")),
        "uploadLinked": _present(upload, "refresh", "access"),
        "uploadExpiresAt": upload_expiry or None,
        "uploadExpired": bool(upload_expiry and upload_expiry <= now
                              and not _present(upload, "refresh")),
        "channel": str(account.get("name") or account.get("handle") or ""),
    }


def _session_marks(snapshot):
    links = snapshot.get("links")
    marks = {}
    if isinstance(links, dict):
        for platform, mark in links.items():
            if isinstance(mark, dict):
                marks[str(platform).strip().lower()] = {
                    "marked": True, "at": str(mark.get("at") or ""),
                    "handle": str(mark.get("handle") or "")[:80],
                    "how": str(mark.get("how") or "")[:80],
                    "verified": False,
                }
    return marks


# ------------------------------------------------------- وصف الإجراءات

def _descriptor(action_id, label, kind="endpoint", method="", endpoint="",
                payload=None, payload_fields=None, browser_mode="internal",
                required_role="editor", approval=False, approval_reason="",
                safe_auto=False, enabled=True, confirm=False, url="",
                open_url_field="", note=""):
    return {
        "id": action_id, "label": label, "kind": kind, "method": method,
        "endpoint": endpoint, "payload": payload or {},
        "payloadFields": payload_fields or [], "browserMode": browser_mode,
        "requiredRole": required_role, "approvalRequired": bool(approval),
        "approvalReason": approval_reason, "safeToAutoRun": bool(safe_auto),
        "enabled": bool(enabled), "confirm": bool(confirm), "url": url,
        "openUrlField": open_url_field, "note": note,
    }


def _route_for(item):
    category, key = item.get("category") or "", item.get("key") or ""
    metadata = item.get("metadata") or {}
    if category == "internal":
        return "internal"
    if category == "external":
        return "setup_required"
    if category in ("ai_tools_catalog",):
        return "catalog_only"
    if category == "platforms_catalog":
        return "browser_session_manual" if item.get("url") else "catalog_only"
    if category == "meta_tools":
        return "browser_session_manual" if metadata.get("console") else "secure_key"
    if category == "ai_providers":
        return "secure_key" if metadata.get("executable") else "catalog_only"
    if category == "plugins":
        if metadata.get("custom") or key.startswith("custom_"):
            return "custom_json"
        if key == "facebook":
            return "oauth_external"
        if metadata.get("kind") == "share":
            return "share_only"
        return "secure_key"
    return "catalog_only"


def _browser_modes(route):
    if route == "oauth_external":
        return "external", "external", "internal"
    if route == "secure_key":
        return "secure_form", "external", "internal"
    if route == "browser_session_manual":
        return "external", "external", "internal"
    if route == "custom_json":
        return "secure_form", "external", "internal"
    return "internal", "external", "internal"


def _actions_for(item, route, snapshot, facebook, google):
    key, category = item.get("key") or "", item.get("category") or ""
    status = item.get("status") or ""
    configured = bool(item.get("configured"))
    official = OFFICIAL.get(key) or ("", "", "")
    docs_url = item.get("url") if category in ("ai_providers", "meta_tools",
                                               "ai_tools_catalog") else official[0]
    management_url = official[1] or item.get("url") or ""
    actions = []

    def open_docs():
        if docs_url and validate_public_url(docs_url)["ok"]:
            actions.append(_descriptor(
                "open_docs", "فتح التوثيق الرسمي", kind="open_internal",
                browser_mode="internal", required_role="viewer",
                safe_auto=True, url=docs_url))

    def open_management():
        if management_url and validate_public_url(management_url)["ok"]:
            actions.append(_descriptor(
                "open_management", "فتح الإدارة/اللوحة", kind="open_internal",
                browser_mode="internal", required_role="editor",
                safe_auto=True, url=management_url,
                note="الإدارة في المتصفح الداخلي بعد الربط"))

    if item["id"] == "oauth:youtube":
        if not google["clientConfigured"]:
            actions.append(_descriptor(
                "connect", "حفظ Google Client ID/Secret", kind="secure_form",
                method="POST", endpoint="/google/client",
                payload_fields=[{"name": "id", "label": "Client ID", "secret": False},
                                {"name": "secret", "label": "Client secret",
                                 "secret": True}],
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="حفظ بيانات اعتماد OAuth",
                note="من Google Cloud Console بنوع Desktop app؛ السر في النموذج الآمن بس"))
        else:
            actions.append(_descriptor(
                "connect", "ربط يوتيوب (قراءة القناة)", kind="endpoint_then_open_external",
                method="POST", endpoint="/google/link/start", browser_mode="external",
                required_role="admin", approval=True,
                approval_reason="موافقة OAuth وصلاحيات Google",
                open_url_field="authUrl",
                note="افتح authUrl في الخارجي بعد validate_external_url، ثم "
                     "POST /google/link/finish"))
            actions.append(_descriptor(
                "status", "حالة ربط جوجل", method="GET", endpoint="/google/status",
                required_role="viewer", safe_auto=True))
        actions.append(_descriptor(
            "enable_write", "تفعيل رفع فيديو يوتيوب", kind="endpoint_then_open_external",
            method="POST", endpoint="/youtube/upload/start", browser_mode="external",
            required_role="admin", approval=True,
            approval_reason="صلاحية كتابة/رفع منفصلة (youtube.upload)",
            open_url_field="authUrl", enabled=google["clientConfigured"],
            note="موافقة منفصلة عن قراءة القناة؛ بعدها POST /youtube/upload/finish"))
        actions.append(_descriptor(
            "test", "فحص حالة يوتيوب", method="POST",
            endpoint="/youtube/upload/status", required_role="editor",
            safe_auto=True))
        open_docs(); open_management()
        return actions

    if category == "plugins" and key == "facebook":
        if not facebook["appConfigured"]:
            actions.append(_descriptor(
                "connect", "حفظ Meta App ID/Secret", kind="secure_form",
                method="POST", endpoint="/facebook/app",
                payload_fields=[{"name": "appId", "label": "Meta App ID",
                                 "secret": False},
                                {"name": "appSecret", "label": "Meta App Secret",
                                 "secret": True}],
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="حفظ بيانات اعتماد تطبيق Meta",
                note="ضيف redirect URI بالحرف في Facebook Login: "
                     + FACEBOOK_REDIRECT_URI))
        else:
            actions.append(_descriptor(
                "connect", "الدخول بفيسبوك واختيار صفحة",
                kind="endpoint_then_open_external", method="POST",
                endpoint="/facebook/start", browser_mode="external",
                required_role="admin", approval=True,
                approval_reason="موافقة OAuth وصلاحيات الصفحات",
                open_url_field="authUrl",
                note="افتح authUrl خارجياً، تابع POST /facebook/pending، ثم "
                     "POST /facebook/select-page بـ pageId المختار"))
        actions.append(_descriptor(
            "status", "حالة فيسبوك", method="POST", endpoint="/facebook/status",
            required_role="viewer", safe_auto=True))
        actions.append(_descriptor(
            "pending", "الصفحات المعلّقة بعد الموافقة", method="POST",
            endpoint="/facebook/pending", required_role="admin"))
        actions.append(_descriptor(
            "test", "اختبار اتصال الصفحة", method="POST",
            endpoint="/plugins/check", payload={"key": "facebook"},
            required_role="editor", safe_auto=configured, enabled=configured))
        actions.append(_descriptor(
            "connect_manual", "ربط يدوي بتوكن صفحة", kind="secure_form",
            method="POST", endpoint="/publishers/creds",
            payload={"key": "facebook"},
            payload_fields=item.get("fields") or [],
            browser_mode="secure_form", required_role="admin", approval=True,
            approval_reason="حفظ توكن صفحة"))
        actions.append(_descriptor(
            "disconnect", "فصل دخول فيسبوك", method="POST",
            endpoint="/facebook/disconnect", required_role="admin",
            approval=True, approval_reason="فصل اتصال", confirm=True,
            enabled=facebook["oauthConnected"]))
        open_docs(); open_management()
        return actions

    if category == "plugins":
        kind = (item.get("metadata") or {}).get("kind")
        if route == "share_only":
            actions.append(_descriptor(
                "connect", "مشاركة يدوية", kind="manual_confirm",
                browser_mode="internal", required_role="editor", approval=True,
                approval_reason="النشر نفسه يحتاج ضغطة المستخدم وموافقة",
                note="مفيش ربط API هنا؛ Muse يجهّز النص والمستخدم ينشر بنفسه"))
        elif route == "custom_json":
            actions.append(_descriptor(
                "connect", "بيانات البلجن المخصص", kind="secure_form",
                method="POST", endpoint="/publishers/creds", payload={"key": key},
                payload_fields=item.get("fields") or [],
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="حفظ بيانات اعتماد بلجن مخصص"))
            actions.append(_descriptor(
                "delete", "حذف البلجن المخصص", method="POST",
                endpoint="/plugins/delete", payload={"key": key},
                required_role="admin", approval=True,
                approval_reason="حذف بلجن مثبّت", confirm=True))
        else:
            endpoint = "/telegram/save" if key == "telegram" else "/publishers/creds"
            payload = {} if key == "telegram" else {"key": key}
            actions.append(_descriptor(
                "connect", "ربط/تعديل البيانات", kind="secure_form",
                method="POST", endpoint=endpoint, payload=payload,
                payload_fields=item.get("fields") or [],
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="حفظ بيانات اعتماد/توكن",
                note="البديل: POST /secure-link/start بـ platform لفتح نموذج "
                     "loopback لمرة واحدة في secure_form"))
            actions.append(_descriptor(
                "secure_link", "رابط نموذج آمن لمرة واحدة", method="POST",
                endpoint="/secure-link/start", payload={"platform": key},
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="فتح نموذج حفظ بيانات اعتماد",
                open_url_field="url",
                note="الرابط loopback مولّد من التطبيق؛ متشاركهوش ولا تسجّله"))
        actions.append(_descriptor(
            "test", "اختبار الاتصال", method="POST", endpoint="/plugins/check",
            payload={"key": key}, required_role="editor",
            safe_auto=bool(configured and route != "share_only"),
            enabled=bool(item.get("metadata", {}).get("enabled", True))))
        enabled_now = bool((item.get("metadata") or {}).get("enabled", True))
        actions.append(_descriptor(
            "disable" if enabled_now else "enable",
            "إيقاف البلجن" if enabled_now else "تفعيل البلجن",
            method="POST", endpoint="/plugins/toggle",
            payload={"key": key, "enabled": not enabled_now},
            required_role="admin", approval=True,
            approval_reason="تفعيل كتابة/نشر" if not enabled_now else "إيقاف بلجن",
            confirm=enabled_now))
        if route != "share_only":
            actions.append(_descriptor(
                "disconnect", "فصل بيانات الربط", method="POST",
                endpoint="/plugins/disconnect", payload={"key": key},
                required_role="admin", approval=True,
                approval_reason="فصل اتصال وحذف بياناته", confirm=True,
                enabled=configured))
        open_docs(); open_management()
        return actions

    if category == "ai_providers":
        executable = bool((item.get("metadata") or {}).get("executable"))
        actions.append(_descriptor(
            "connect", "إضافة/تعديل مفتاح API",
            kind="secure_form" if executable else "none",
            method="POST", endpoint="/keys", payload={"provider": key},
            payload_fields=[{"name": "key", "label": "مفتاح API", "secret": True},
                            {"name": "label", "label": "اسم المفتاح",
                             "secret": False}],
            browser_mode="secure_form", required_role="admin", approval=True,
            approval_reason="حفظ مفتاح API واحتمال صرف رصيد",
            enabled=executable,
            note="" if executable else "مفيش محوّل تنفيذ لهذا المزوّد داخل التطبيق"))
        actions.append(_descriptor(
            "test", "اختبار المفتاح", method="POST", endpoint="/test",
            payload={"provider": key}, required_role="editor",
            safe_auto=bool(item.get("usable")), enabled=bool(item.get("usable"))))
        actions.append(_descriptor(
            "disconnect", "حذف المفتاح", method="POST", endpoint="/keys/delete",
            payload={"provider": key}, required_role="admin", approval=True,
            approval_reason="حذف مفتاح محفوظ", confirm=True,
            enabled=bool((item.get("metadata") or {}).get("hasKey"))))
        open_docs()
        return actions

    if category == "meta_tools":
        console = bool((item.get("metadata") or {}).get("console"))
        if console:
            actions.append(_descriptor(
                "open_management", "فتح اللوحة داخلياً", kind="open_internal",
                browser_mode="internal", required_role="editor", safe_auto=True,
                url=management_url or docs_url,
                note="لوحة ويب يدوية، مش API"))
        else:
            actions.append(_descriptor(
                "connect", "إعداد بيانات Meta", kind="secure_form", method="POST",
                endpoint="/meta/creds", payload_fields=item.get("fields") or [],
                browser_mode="secure_form", required_role="admin", approval=True,
                approval_reason="حفظ توكن Meta/صلاحيات",
                note="أو اربط فيسبوك بـ OAuth الخارجي لو الصلاحيات تكفي"))
            actions.append(_descriptor(
                "test", "اختبار Meta", method="GET", endpoint="/meta/test",
                required_role="editor", safe_auto=configured, enabled=configured))
        open_docs()
        return actions

    if category == "platforms_catalog":
        login_url = item.get("url") or ""
        if login_url and validate_public_url(login_url)["ok"]:
            actions.append(_descriptor(
                "connect", "تسجيل دخول يدوي", kind="open_external",
                browser_mode="external", required_role="admin", approval=True,
                approval_reason="دخول/موافقة على حساب منصة", url=login_url,
                note="الدخول وكلمة السر و2FA في الخارجي بنفسك؛ بعدها أكّد "
                     "يدوياً عشان تتسجل علامة جلسة غير موثّقة"))
            actions.append(_descriptor(
                "mark_session", "تأكيد جلسة يدوية", kind="manual_confirm",
                method="POST", endpoint="/link/session",
                payload={"platform": key},
                payload_fields=[{"name": "handle", "label": "اسم الحساب",
                                 "secret": False}],
                browser_mode="internal", required_role="admin", approval=True,
                approval_reason="تسجيل علامة جلسة يدوية",
                note="علامة تأكيد من المستخدم فقط — مش تحقق API ومش نقل كوكيز"))
            actions.append(_descriptor(
                "disconnect", "مسح علامة الجلسة", method="POST",
                endpoint="/link/session/clear", payload={"platform": key},
                required_role="admin", approval=True,
                approval_reason="مسح علامة جلسة", confirm=True))
        open_management()
        return actions

    if category == "external":
        actions.append(_descriptor(
            "connect", "إعداد داخل التطبيق", kind="none", browser_mode="internal",
            required_role="admin", approval=True, enabled=False,
            approval_reason="تثبيت/ربط أداة خارجية",
            note="اتصال Muse خارج التطبيق لا ينتقل هنا؛ محتاج محوّل وربط "
                 "داخل التطبيق قبل أي استخدام"))
        open_docs(); open_management()
        return actions

    # كتالوج/داخلي/غيره
    if route in ("catalog_only", "setup_required"):
        actions.append(_descriptor(
            "connect", "إعداد داخل التطبيق", kind="none",
            browser_mode="internal", required_role="admin", approval=True,
            approval_reason="تثبيت/ربط أداة جديدة", enabled=False,
            note="مفيش محوّل تنفيذ داخل التطبيق لحد دلوقتي"))
    actions.append(_descriptor(
        "status", "عرض الحالة", kind="none", browser_mode="internal",
        required_role="viewer", safe_auto=True,
        note=item.get("setupStep") or ""))
    open_docs(); open_management()
    return actions


HEALTH_LABELS = {
    "oauth_completed_unverified_live": ("موافقة مكتملة — اختبرها حيًا", "ok", "test"),
    "configured_unverified": ("مُعدّ — لم يُختبر حيًا بعد", "warn", "test"),
    "manual_mark_unverified": ("جلسة يدوية مؤكدة منك — مش API", "warn", "relink"),
    "setup_incomplete": ("الإعداد ناقص", "warn", "connect"),
    "not_connected": ("مش مربوط داخل التطبيق", "muted", "connect"),
    "expired": ("انتهت الصلاحية — أعد الربط", "danger", "relink"),
    "error": ("فيه خطأ — أعد الاختبار أو الربط", "danger", "relink"),
    "share_only": ("مشاركة يدوية فقط", "muted", ""),
    "disabled": ("موقوف", "muted", ""),
    "unknown": ("الحالة غير مؤكدة", "muted", "test"),
}


def _finish_health(health):
    label, severity, action = HEALTH_LABELS.get(
        health.get("state") or "unknown", HEALTH_LABELS["unknown"])
    health["label"] = label
    health["severity"] = severity
    health["action"] = action
    health["needsAttention"] = bool(
        health.get("reconnectRequired") or
        health.get("state") in ("expired", "error"))
    return health


def _link_guide(item, route, health):
    """دليل ربط عربي خطوة بخطوة حسب نوع الطريق — من غير أي سر."""
    name = item.get("name") or item.get("key") or "العنصر"
    key = item.get("key") or ""
    warn = "متبعتش كلمة سر/توكن/كود تحقق في الشات أبدًا."
    if key == "whatsapp" or "whatsapp" in key:
        return {"type": "qr", "title": "ربط واتساب كجهاز مرتبط (QR/كود إقران)",
                "steps": ["افتح WhatsApp Web الرسمي داخل التطبيق.",
                          "من هاتفك: الإعدادات ← الأجهزة المرتبطة ← ربط جهاز.",
                          "امسح QR أو اكتب كود الإقران في هاتفك نفسه.",
                          "ارجع هنا وعلّم الحالة «مربوط» بعد ظهور المحادثات."],
                "warning": "رقم الهاتف وحده لا يكفي، و" + warn}
    if route == "oauth_external":
        steps = ["اضغط «ربط/إعداد» فيفتح الدخول الرسمي في متصفحك الخارجي.",
                 "سجّل دخولك ووافق على الصلاحيات بنفسك (كلمة السر و2FA برّه التطبيق).",
                 "اختار الحساب/الصفحة/القناة المطلوبة لو اتطلب اختيار.",
                 "ارجع هنا واضغط «اختبر» للتأكد الحي قبل الاعتماد على الربط."]
        if key == "facebook":
            steps.insert(0, "جهّز تطبيق Meta وحط redirect URI بالحرف، واحفظ "
                            "App ID/Secret في النموذج الآمن داخل التطبيق.")
        return {"type": "oauth", "title": "موافقة OAuth رسمية — دخول خارجي",
                "steps": steps, "warning": warn}
    if route == "secure_key":
        return {"type": "token", "title": "توكن/مفتاح في نموذج آمن داخل التطبيق",
                "steps": ["افتح صفحة المطوّرين/الإعدادات الرسمية لـ" + name + " من زر التوثيق.",
                          "أنشئ التوكن/المفتاح بأقل صلاحيات لازمة بس.",
                          "الصقه في النموذج الآمن داخل التطبيق (مش في الشات).",
                          "اضغط «اختبر»؛ لو فشل راجع الصلاحيات وتاريخ الانتهاء."],
                "warning": warn + " التوكن زي كلمة السر: ما تشاركهوش مع حد."}
    if route == "browser_session_manual":
        return {"type": "manual", "title": "جلسة متصفح يدوية",
                "steps": ["افتح الدخول الرسمي في متصفحك الخارجي وسجّل بنفسك.",
                          "ارجع هنا وأكّد يدويًا؛ العلامة دي مش تحقق API.",
                          "الإدارة بعد كده من المتصفح الداخلي."],
                "warning": warn}
    if route == "share_only":
        return {"type": "manual", "title": "مشاركة يدوية — مفيش ربط API",
                "steps": ["جهّز النص/المحتوى داخل التطبيق.",
                          "افتح صفحة المشاركة الرسمية لـ" + name + ".",
                          "راجع واضغط نشر بنفسك."],
                "warning": "ده مش نشر تلقائي ومش اتصال API."}
    if route == "custom_json":
        return {"type": "token", "title": "وصفة JSON تصريحية — من غير تنفيذ كود",
                "steps": ["راجع الوصفة والرابط الرسمي قبل التثبيت.",
                          "ثبّتها موقوفة بموافقة admin/owner، وبعدين فعّلها بموافقة منفصلة.",
                          "حط بياناتها في النموذج الآمن واختبرها."],
                "warning": warn}
    if route == "internal":
        return {"type": "manual", "title": "قدرة داخلية في التطبيق",
                "steps": ["مفيش ربط خارجي مطلوب؛ افتح قسمها من التنقّل."],
                "warning": ""}
    return {"type": "catalog", "title": "كتالوج/اكتشاف فقط — لسه مش مربوط",
            "steps": ["ده ظهور في الكتالوج بس، مش تكامل شغال داخل التطبيق.",
                      "استخدم الموقع/التطبيق الرسمي يدويًا دلوقتي.",
                      "الربط الحقيقي محتاج محوّل تنفيذ وموافقتك أولًا."],
            "warning": "متعتبرهوش مربوط ولا تلقائي لحد ما يتنفذ محوّل ويتختبر."}


def _health_for(item, route, facebook, google, mark):
    health = {
        "state": "unknown", "lastVerifiedAt": item.get("lastVerifiedAt") or "",
        "expiresAt": None, "expiryKnown": False, "reconnectRequired": None,
        "lastError": redact_secrets(item.get("lastError") or "")[0][:200],
    }
    if item["id"] == "oauth:youtube":
        health["expiresAt"] = google["readExpiresAt"]
        health["expiryKnown"] = bool(google["readExpiresAt"])
        if google["readExpired"]:
            health.update({"state": "expired", "reconnectRequired": True})
        elif google["readLinked"]:
            health.update({"state": "oauth_completed_unverified_live",
                           "reconnectRequired": False})
        elif google["clientConfigured"]:
            health["state"] = "setup_incomplete"
        else:
            health["state"] = "not_connected"
        return _finish_health(health)
    if item.get("category") == "plugins" and item.get("key") == "facebook":
        health["lastVerifiedAt"] = facebook["connectedAt"]
        if facebook["oauthConnected"]:
            health.update({"state": "oauth_completed_unverified_live",
                           "reconnectRequired": False})
        elif item.get("configured"):
            health.update({"state": "configured_unverified",
                           "reconnectRequired": None})
        elif facebook["appConfigured"]:
            health["state"] = "setup_incomplete"
        else:
            health["state"] = "not_connected"
        return _finish_health(health)
    if mark and mark.get("marked"):
        health.update({"state": "manual_mark_unverified",
                       "lastVerifiedAt": mark.get("at") or "",
                       "reconnectRequired": None})
        return _finish_health(health)
    status = item.get("status") or ""
    if status in ("connected", "configured", "ready", "free_ready"):
        health["state"] = "configured_unverified"
    elif status == "share_only":
        health.update({"state": "share_only", "reconnectRequired": False})
    elif status == "disabled":
        health["state"] = "disabled"
    elif status in ("missing_credentials", "setup_required",
                    "not_connected_inside_app", "extension_missing",
                    "adapter_missing", "catalog_only"):
        health["state"] = "not_connected"
    elif status == "error":
        health.update({"state": "error", "reconnectRequired": True})
    return _finish_health(health)


def _next_step(item, route, facebook, google, mark):
    name = item.get("name") or item.get("key") or "العنصر"
    if item["id"] == "oauth:youtube":
        if google["readExpired"]:
            return "انتهت صلاحية ربط يوتيوب — أعد الموافقة في المتصفح الخارجي."
        if google["readLinked"]:
            return ("يوتيوب مربوط لقراءة القناة. رفع الفيديو صلاحية منفصلة "
                    "محتاجة موافقة خارجية لوحده.")
        if not google["clientConfigured"]:
            return ("جهّز Google Client ID/Secret (Desktop app) واحفظهم في "
                    "النموذج الآمن، وبعدها وافق في المتصفح الخارجي.")
        return "اضغط ربط يوتيوب ووافق على صلاحيات Google في المتصفح الخارجي."
    if item.get("category") == "plugins" and item.get("key") == "facebook":
        if facebook["oauthConnected"]:
            return "فيسبوك مربوط بصفحة " + (facebook["pageName"] or "") + \
                   " — الإدارة من المتصفح الداخلي، وإعادة الربط عند الحاجة بس."
        if not facebook["appConfigured"]:
            return ("جهّز تطبيق Meta وحط redirect URI بالحرف، واحفظ App "
                    "ID/Secret في النموذج الآمن — مش في الشات.")
        return "ابدأ دخول فيسبوك، وافق في المتصفح الخارجي، واختار الصفحة."
    if route == "share_only":
        return "مفيش ربط API لـ " + name + "؛ Muse يجهّز النص وأنت تضغط نشر."
    if route in ("catalog_only", "setup_required"):
        return (name + " مش متصل داخل التطبيق. ده كتالوج/اكتشاف بس لحد ما "
                "يتعمل محوّل تنفيذ وربط داخل التطبيق بموافقتك.")
    if route == "browser_session_manual":
        if mark and mark.get("marked"):
            return ("في علامة جلسة يدوية لـ " + name + " من تأكيدك، لكنها مش "
                    "اتصال API موثّق ومفيش كوكيز اتنقلت.")
        return ("سجّل دخول " + name + " بنفسك في المتصفح الخارجي، وبعدها "
                "أكّد يدوياً — العلامة مش تحقق API.")
    if item.get("status") == "disabled":
        return name + " موقوف — التفعيل محتاج admin/owner وموافقة."
    if item.get("configured") or item.get("connected"):
        return name + " مُعدّ داخل التطبيق — اختبره قبل الاعتماد عليه."
    return item.get("setupStep") or ("كمّل ربط " + name + " من النموذج الآمن داخل التطبيق.")


def _transform(item, snapshot, facebook, google, marks, actor):
    item = copy.deepcopy(item)
    route = _route_for(item)
    browser_mode, login_browser, management_browser = _browser_modes(route)
    category = item.get("category") or ""
    key = item.get("key") or ""
    official = OFFICIAL.get(key) or ("", "", "")
    mark = marks.get(key) if item.get("category") == "platforms_catalog" else None
    verification = "none"
    if item.get("category") == "plugins" and key == "facebook" and \
            facebook["oauthConnected"]:
        verification = "oauth_completed"
    elif route == "share_only":
        verification = "share_only"
    elif route in ("catalog_only", "setup_required"):
        verification = "catalog_only"
    elif mark and mark.get("marked"):
        verification = "manual_mark_unverified"
    elif item.get("configured") or item.get("connected"):
        verification = "configured_unverified"

    actions = _actions_for(item, route, snapshot, facebook, google)
    role = normalize_actor(actor)["role"]
    for action in actions:
        if role and ROLE_RANK[role] < ROLE_RANK.get(action["requiredRole"], 0):
            action["enabled"] = False
            action["safeToAutoRun"] = False

    metadata = dict(item.get("metadata") or {})
    metadata.pop("importError", None)
    if item.get("category") == "platforms_catalog":
        metadata["duplicateOf"] = "plugin:" + key if key in (
            "facebook", "instagram", "tiktok", "telegram", "discord",
            "bluesky", "mastodon", "youtube", "x", "threads", "whatsapp",
            "reddit") else ""
        metadata["sessionMarkVerified"] = False
    if key in ("instagram", "tiktok"):
        metadata["upstreamAuth"] = "oauth_app_review_then_token_paste"
    if key == "gworkspace":
        metadata["upstreamAuth"] = "oauth_token_paste_no_implemented_flow"
    if item.get("category") == "external":
        metadata["outsideAppConnectionTransfers"] = False

    connect_action = next((a for a in actions if a["id"] == "connect"), None)
    health = _health_for(item, route, facebook, google, mark)
    return {
        "id": item.get("id") or "", "key": key, "name": item.get("name") or key,
        "category": item.get("category") or "", "source": item.get("source") or "",
        "status": item.get("status") or "", "statusLabel": item.get("statusLabel") or "",
        "description": item.get("description") or "",
        "route": route, "routeLabel": ROUTE_LABELS[route],
        "connected": bool(item.get("connected")) and route not in (
            "catalog_only", "setup_required", "browser_session_manual",
            "share_only"),
        "configured": bool(item.get("configured")),
        "verification": verification,
        "usable": bool(item.get("usable")),
        "usableWithApproval": bool(item.get("usableWithApproval")),
        "manualOnly": bool(item.get("manualOnly")) or route in (
            "share_only", "browser_session_manual"),
        "readOnly": bool(item.get("readOnly")),
        "capabilities": list(item.get("capabilities") or []),
        "missing": list(item.get("missing") or []),
        "fields": [{"name": f.get("name") or "", "label": f.get("label") or "",
                    "secret": bool(f.get("secret")),
                    "present": bool(f.get("present"))}
                   for f in item.get("fields") or []],
        "requiredRole": (connect_action or {}).get("requiredRole") or
                        item.get("requiredRole") or "editor",
        "approvalRequired": bool((connect_action or {}).get("approvalRequired")),
        "approvalReason": (connect_action or {}).get("approvalReason") or "",
        "browserMode": browser_mode, "loginBrowser": login_browser,
        "managementBrowser": management_browser,
        "officialUrl": official[0] or (item.get("url") or ""),
        "managementUrl": official[1] or "",
        "loginUrl": official[2] or (item.get("url") or ""
                                    if route == "browser_session_manual" else ""),
        "health": health,
        "linkGuide": _link_guide(item, route, health),
        "sessionMark": mark,
        "actions": actions,
        "nextStep": _next_step(item, route, facebook, google, mark),
        "setupStep": item.get("setupStep") or "",
        "accountCount": item.get("accountCount") or 0,
        "profileId": item.get("profileId") or "",
        "detail": ({k: facebook[k] for k in
                    ("appConfigured", "oauthConnected", "pageName", "userName",
                     "connectedAt", "manualTokenConfigured", "redirectUri")}
                   if category == "plugins" and key == "facebook" else
                   {k: google[k] for k in
                    ("clientConfigured", "readLinked", "readExpired",
                     "uploadLinked", "uploadExpired", "channel")}
                   if item.get("id") == "oauth:youtube" else {}),
        "metadata": _sanitize(metadata),
    }


def _youtube_item(snapshot, google, actor):
    linked = google["readLinked"] and not google["readExpired"]
    base = {
        "id": "oauth:youtube", "key": "youtube_oauth", "name": "يوتيوب (Google OAuth)",
        "category": "oauth", "source": "google_link",
        "status": "connected" if linked else
                  ("error" if google["readExpired"] else "setup_required"),
        "statusLabel": "متصل بموافقة Google" if linked else "يحتاج ربط Google",
        "description": ("قراءة القناة بصلاحية youtube.readonly؛ رفع الفيديو "
                        "صلاحية youtube.upload منفصلة. بلجن يوتيوب نفسه "
                        "مشاركة يدوية بس."),
        "configured": linked, "connected": linked, "usable": linked,
        "usableWithApproval": False, "manualOnly": False, "readOnly": True,
        "capabilities": ["read_channel"] + (["upload"] if google["uploadLinked"]
                                            and not google["uploadExpired"] else []),
        "missing": [] if linked else
                   (["Google Client ID/Secret"] if not google["clientConfigured"]
                    else ["موافقة Google OAuth"]),
        "fields": [{"name": "client_id", "label": "Google Client ID",
                    "secret": False, "present": google["clientIdPresent"]},
                   {"name": "client_secret", "label": "Google Client secret",
                    "secret": True, "present": google["clientConfigured"]}],
        "requiredRole": "admin", "url": OFFICIAL["youtube"][0],
        "metadata": {"channel": google["channel"],
                     "uploadLinked": google["uploadLinked"],
                     "uploadExpired": google["uploadExpired"],
                     "readScopes": google["readScopes"]},
        "lastVerifiedAt": "", "lastError": "", "setupStep": "",
        "accountCount": 1 if google["channel"] else 0, "profileId": "",
    }
    # _route_for مش هيعرف category oauth، فبنظبط route بعد التحويل
    item = _transform(base, snapshot, _facebook_detail(snapshot), google, {}, actor)
    item["route"] = "oauth_external"
    item["routeLabel"] = ROUTE_LABELS["oauth_external"]
    item["browserMode"] = item["loginBrowser"] = "external"
    item["managementBrowser"] = "internal"
    item["officialUrl"] = OFFICIAL["youtube"][0]
    item["managementUrl"] = OFFICIAL["youtube"][1]
    item["loginUrl"] = OFFICIAL["youtube"][2]
    item["verification"] = "oauth_completed" if linked else "none"
    item["connected"] = linked
    item["linkGuide"] = _link_guide(base, "oauth_external", item["health"])
    return item


def _registry_items(snapshot, keys, actor):
    """عناصر manager_registry لنفس snapshot/keys، أو None لو مش متاح."""
    try:
        import manager_registry  # noqa: PLC0415 - كسول عشان مفيش دورة استيراد
    except Exception:  # noqa: BLE001
        return None
    try:
        info = manager_registry.normalize_actor(actor)
        active_profile = str(snapshot.get("activeProfile") or "shared")
        profile = info["profileId"] or active_profile
        info["profileId"] = profile
        accounts = manager_registry._accounts(snapshot, profile)
        facebook = manager_registry._facebook_state(snapshot, accounts, profile)
        items = []
        items.extend(manager_registry._internal_items(snapshot, keys, facebook))
        items.extend(manager_registry._plugin_items(
            snapshot, accounts, active_profile, profile))
        items.extend(manager_registry._provider_items(
            snapshot, keys, manager_registry._picks(snapshot)))
        items.extend(manager_registry._meta_items(snapshot, active_profile))
        items.extend(manager_registry._catalog_items(snapshot, accounts))
        items.extend(manager_registry._external_items(keys, accounts))
        for item in items:
            item["linking"] = manager_registry._linking_for(item)
        return [manager_registry._apply_actor(item, info, active_profile)
                for item in items]
    except Exception:  # noqa: BLE001 - نرجع للاحتياطي بدل ما نقع
        return None


def _fallback_items(snapshot, keys):
    """حد أدنى صادق لو manager_registry مش متاح."""
    items = []
    for key, name in (("runway", "Runway"), ("canva", "Canva"),
                      ("vidiq", "vidIQ"), ("meta_ai", "Meta AI"),
                      ("github", "GitHub")):
        items.append({
            "id": "external:" + key, "key": key, "name": name,
            "category": "external", "source": "external_extension",
            "status": "not_connected_inside_app", "statusLabel": "غير متصل داخل التطبيق",
            "description": "اتصال خارج التطبيق لا ينتقل هنا",
            "configured": False, "connected": False, "usable": False,
            "usableWithApproval": False, "manualOnly": True, "readOnly": False,
            "capabilities": [], "missing": ["محوّل تنفيذ داخل التطبيق"],
            "fields": [], "requiredRole": "admin", "url": OFFICIAL[key][0],
            "metadata": {}, "setupStep": "يحتاج محوّلاً وربطاً داخل التطبيق",
            "lastVerifiedAt": "", "lastError": "", "accountCount": 0,
            "profileId": ""})
    return items


def catalog(actor=None, snapshot=None, keys=None, query="", category=None,
            include_internal=False, include_discovery=False):
    """كتالوج مركز الربط كاملاً لهذا actor/مساحة العمل، من غير أسرار."""
    snapshot = _load_snapshot(snapshot)
    keys = _load_keys(keys)
    info = normalize_actor(actor)
    profile = info["profileId"] or str(snapshot.get("activeProfile") or "shared")
    info["profileId"] = profile
    facebook = _facebook_detail(snapshot)
    google = _google_detail(snapshot)
    marks = _session_marks(snapshot)

    raw_items = _registry_items(snapshot, keys, info)
    source = "manager_registry"
    if raw_items is None:
        raw_items = _fallback_items(snapshot, keys)
        source = "fallback"
    items = [_youtube_item(snapshot, google, info)]
    for raw in raw_items:
        if raw.get("category") == "internal" and not include_internal:
            continue
        items.append(_transform(raw, snapshot, facebook, google, marks, info))
    if include_discovery:
        items.extend(discovery_catalog(actor=info)["items"])

    wanted = str(query or "").strip().lower()
    if wanted:
        items = [item for item in items if wanted in " ".join(
            str(item.get(field) or "") for field in
            ("id", "key", "name", "category", "status", "route",
             "description")).lower()]
    if category:
        items = [item for item in items if item["category"] == category]

    routes = {}
    for item in items:
        routes[item["route"]] = routes.get(item["route"], 0) + 1
    alerts = [{
        "id": item["id"], "key": item["key"], "name": item["name"],
        "state": item["health"]["state"], "label": item["health"]["label"],
        "severity": item["health"]["severity"],
        "action": item["health"]["action"], "nextStep": item["nextStep"],
    } for item in items if item.get("health", {}).get("needsAttention")]
    return {
        "ok": True, "source": source, "actor": info, "profileId": profile,
        "browserPolicy": dict(BROWSER_POLICY), "routes": routes,
        "counts": {
            "total": len(items),
            "connected": sum(1 for i in items if i["connected"]),
            "configured": sum(1 for i in items if i["configured"]),
            "usable": sum(1 for i in items if i["usable"]),
            "usableWithApproval": sum(1 for i in items if i["usableWithApproval"]),
            "catalogOnly": sum(1 for i in items
                               if i["route"] in ("catalog_only", "setup_required")),
            "manualMarks": sum(1 for i in items if i.get("sessionMark")),
            "needsAttention": len(alerts),
            "expired": sum(1 for i in items
                           if i["health"]["state"] == "expired"),
            "unverified": sum(1 for i in items if i["health"]["state"] in
                              ("configured_unverified",
                               "oauth_completed_unverified_live",
                               "manual_mark_unverified")),
        },
        "alerts": alerts,
        "facebook": {k: v for k, v in facebook.items() if k != "scopes"},
        "google": {k: google[k] for k in
                   ("clientConfigured", "readLinked", "readExpired",
                    "uploadLinked", "uploadExpired", "channel")},
        "items": items,
        "note": ("«متصل» هنا يعني مُعدّ/موافقة OAuth اكتملت داخل التطبيق؛ "
                 "التحقق الحي بيتم باختبار الاتصال. علامة الجلسة اليدوية "
                 "والكتالوج مش اتصال API."),
    }


# أسماء مستعارة للبحث عن عنصر
_ALIASES = {
    "facebook": "plugin:facebook", "fb": "plugin:facebook",
    "فيسبوك": "plugin:facebook", "الفيس": "plugin:facebook",
    "youtube": "oauth:youtube", "يوتيوب": "oauth:youtube",
    "google_youtube": "oauth:youtube",
    "instagram": "plugin:instagram", "انستجرام": "plugin:instagram",
    "إنستجرام": "plugin:instagram", "tiktok": "plugin:tiktok",
    "تيك توك": "plugin:tiktok", "telegram": "plugin:telegram",
    "تيليجرام": "plugin:telegram", "discord": "plugin:discord",
    "ديسكورد": "plugin:discord", "bluesky": "plugin:bluesky",
    "mastodon": "plugin:mastodon", "metaads": "plugin:metaads",
    "meta ads": "plugin:metaads", "gworkspace": "plugin:gworkspace",
    "google workspace": "plugin:gworkspace", "x": "plugin:x",
    "threads": "plugin:threads", "ثريدز": "plugin:threads",
    "whatsapp": "plugin:whatsapp", "واتساب": "plugin:whatsapp",
    "reddit": "plugin:reddit", "ريديت": "plugin:reddit",
    "runway": "external:runway", "canva": "external:canva",
    "vidiq": "external:vidiq", "meta_ai": "external:meta_ai",
    "meta ai": "external:meta_ai", "github": "external:github",
    "جيت هب": "external:github", "كانفا": "external:canva",
}


def get_item(item_id, actor=None, snapshot=None, keys=None):
    """عنصر واحد بالمعرّف أو الاسم المستعار، أو None."""
    wanted = str(item_id or "").strip()
    if not wanted:
        return None
    items = catalog(actor=actor, snapshot=snapshot, keys=keys,
                    include_internal=True, include_discovery=True)["items"]
    exact = next((i for i in items if i["id"] == wanted), None)
    if exact:
        return exact
    alias = _ALIASES.get(wanted.lower()) or _ALIASES.get(wanted)
    if alias:
        found = next((i for i in items if i["id"] == alias), None)
        if found:
            return found
    matches = [i for i in items if i["key"] == wanted]
    order = {"oauth": 0, "plugins": 1, "ai_providers": 2, "external": 3,
             "meta_tools": 4, "platforms_catalog": 5, "discovery": 6,
             "ai_tools_catalog": 7, "internal": 8}
    matches.sort(key=lambda i: order.get(i["category"], 9))
    if matches:
        return matches[0]
    lowered = wanted.lower()
    return next((i for i in items if i["name"].lower() == lowered), None)


find_item = get_item


def internal_management(item_id, actor=None, snapshot=None, keys=None):
    """وصف فتح الإدارة/التوثيق في المتصفح الداخلي — منفصل عن الدخول."""
    item = get_item(item_id, actor=actor, snapshot=snapshot, keys=keys)
    if not item:
        return {"ok": False, "message": "العنصر مش موجود في مركز الربط"}
    url = item.get("managementUrl") or item.get("officialUrl") or ""
    valid = validate_public_url(url) if url else {"ok": False}
    allowed = role_allowed(actor, "editor")
    return {
        "ok": bool(valid.get("ok")), "itemId": item["id"], "name": item["name"],
        "browserMode": "internal", "kind": "open_internal",
        "url": valid.get("url") or "", "requiredRole": "editor",
        "roleAllowed": allowed, "approvalRequired": False,
        "safeToAutoRun": bool(valid.get("ok") and allowed),
        "note": ("الإدارة والتوثيق واللوحات في المتصفح الداخلي؛ أي دخول أو "
                 "موافقة أو كلمة سر تظهر هناك تتحول للمتصفح الخارجي."),
        "audit": audit_event("connection.open_management", actor, item["id"],
                             "planned"),
    }


# ------------------------------------------------------------- نية الشات

def _normalize_text(text):
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = re.sub(r"[ً-ٰٟـ]", "", text)
    text = text.translate(str.maketrans({
        "إ": "ا", "أ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"}))
    return re.sub(r"\s+", " ", text.lower()).strip()


# (أسماء مستعارة, targetId, route, الاسم)
_TARGETS = [
    (("فيسبوك", "الفيس", "facebook", "fb"), "plugin:facebook",
     "oauth_external", "فيسبوك"),
    (("يوتيوب", "youtube"), "oauth:youtube", "oauth_external", "يوتيوب"),
    (("جوجل ورك سبيس", "google workspace", "gworkspace", "جوجل درايف",
      "google drive"), "plugin:gworkspace", "secure_key", "Google Workspace"),
    (("انستجرام", "انستا", "instagram", "ig"), "plugin:instagram",
     "secure_key", "إنستجرام"),
    (("تيك توك", "تيكتوك", "tiktok"), "plugin:tiktok", "secure_key", "تيك توك"),
    (("تيليجرام", "تليجرام", "telegram"), "plugin:telegram", "secure_key",
     "تيليجرام"),
    (("ديسكورد", "discord"), "plugin:discord", "secure_key", "Discord"),
    (("بلو سكاي", "bluesky"), "plugin:bluesky", "secure_key", "Bluesky"),
    (("ماستودون", "mastodon"), "plugin:mastodon", "secure_key", "Mastodon"),
    (("اعلانات ميتا", "ميتا ادز", "meta ads", "metaads"), "plugin:metaads",
     "secure_key", "Meta Ads"),
    (("واتساب", "whatsapp"), "plugin:whatsapp", "share_only", "واتساب"),
    (("ثريدز", "threads"), "plugin:threads", "share_only", "ثريدز"),
    (("ريديت", "reddit"), "plugin:reddit", "share_only", "ريديت"),
    (("تويتر", "twitter", "اكس", "x"), "plugin:x", "share_only", "X"),
    (("ران واي", "runway"), "external:runway", "setup_required", "Runway"),
    (("كانفا", "canva"), "external:canva", "setup_required", "Canva"),
    (("فيد اي كيو", "vidiq", "vid iq"), "external:vidiq", "setup_required",
     "vidIQ"),
    (("ميتا ايه اي", "meta ai"), "external:meta_ai", "setup_required", "Meta AI"),
    (("جيت هب", "جيتهب", "github"), "external:github", "setup_required",
     "GitHub"),
    (("اوبن ايه اي", "openai", "chatgpt"), "provider:openai", "secure_key",
     "OpenAI"),
    (("جيميناي", "gemini"), "provider:gemini", "secure_key", "Gemini"),
    (("كلود", "anthropic", "claude"), "provider:anthropic", "secure_key",
     "Claude"),
    (("بولينيشنز", "pollinations"), "provider:pollinations", "secure_key",
     "Pollinations"),
    (("ميوز", "muse"), "provider:muse", "secure_key", "Muse"),
    (("groq", "openrouter", "mistral", "deepseek", "elevenlabs"),
     None, "catalog_only", ""),
]
_ACTION_PATTERNS = [
    ("disconnect", ("افصل", "فصل", "الغي الربط", "إلغاء الربط", "شيل الربط",
                    "احذف الربط", "disconnect", "unlink", "remove connection")),
    ("reconnect", ("اعاده ربط", "عيد الربط", "اربط تاني", "اربط من جديد",
                   "reconnect", "re-link", "relink")),
    ("discover", ("اكتشف", "ادوات جديده", "ابحث عن ادوات", "دور علي ادوات",
                  "دور على ادوات", "discover", "find new tools",
                  "search for tools", "اداه جديده")),
    ("install", ("ثبت", "نصب", "install")),
    ("enable", ("فعل", "شغل البلجن", "enable")),
    ("disable", ("عطل", "اوقف", "وقف البلجن", "disable")),
    ("test", ("اختبر", "افحص", "فحص", "test", "check connection")),
    ("open_management", ("افتح الاداره", "افتح اداره", "افتح اللوحه", "افتح لوحه",
                         "الاداره", "اداره", "dashboard",
                         "manage", "open management")),
    ("status", ("حاله", "مربوط", "متصل", "status", "connected")),
    ("connect", ("اربط", "ربط", "وصل", "وصّل", "سجل دخول", "دخول", "connect",
                 "link", "login", "sign in")),
]


def _required_role(action, route):
    if action in ("status", "discover"):
        return "viewer"
    if action in ("test", "open_management"):
        return "editor"
    return "admin"  # connect/reconnect/disconnect/install/enable/disable


def _approval_for(action, route):
    if action in ("status", "discover", "test", "open_management"):
        return False, ""
    reasons = {
        "connect": "موافقة صلاحيات/حفظ بيانات اعتماد",
        "reconnect": "إعادة موافقة صلاحيات/بيانات اعتماد",
        "disconnect": "فصل اتصال",
        "install": "تثبيت أداة/بلجن جديد",
        "enable": "تفعيل كتابة/نشر",
        "disable": "إيقاف بلجن",
    }
    return True, reasons.get(action, "إجراء حساس")


def parse_intent(text, actor=None, snapshot=None, keys=None, check_status=False):
    """نية ربط من كلام المستخدم. مفيش تنفيذ هنا ومفيش سرّ بيعدّي."""
    raw = str(text or "")
    redacted, findings = redact_secrets(raw)
    info = normalize_actor(actor)
    if findings:
        return {
            "ok": False, "action": "rejected_secret", "targetId": "",
            "targetKey": "", "targetName": "", "route": "", "browserMode": "",
            "requiredRole": "admin", "approvalRequired": True,
            "approvalReason": "سرّ في رسالة الشات", "safeToAutoRun": False,
            "secretDetected": True, "secretFindings": findings,
            "redactedText": redacted, "warning": _SECRET_WARNING,
            "nextStep": _SECRET_WARNING, "candidates": [],
            "audit": audit_event("connection.intent", actor, "", "rejected_secret",
                                 {"findings": findings}),
        }
    normalized = _normalize_text(raw)
    action = "unknown"
    for candidate, phrases in _ACTION_PATTERNS:
        if any(_normalize_text(phrase) in normalized for phrase in phrases):
            action = candidate
            break

    target_id, route, target_name, candidates = "", "", "", []
    best = None
    for aliases, tid, troute, tname in _TARGETS:
        for alias in aliases:
            needle = _normalize_text(alias)
            if re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", normalized):
                if best is None or len(needle) > best[0]:
                    best = (len(needle), tid, troute, tname, alias)
    if best:
        _length, target_id, route, target_name, matched = best
        if target_id is None:  # مزوّد كتالوج بالاسم
            target_id = "provider:" + matched.lower()
            target_name = matched
    if not target_id and re.search(r"(?<!\w)(جوجل|google)(?!\w)", normalized):
        candidates = [
            {"id": "oauth:youtube", "name": "يوتيوب (Google OAuth)",
             "route": "oauth_external"},
            {"id": "plugin:gworkspace", "name": "Google Workspace (توكن قراءة)",
             "route": "secure_key"},
        ]
        target_name = "جوجل"
    if action == "unknown" and target_id:
        action = "status"
    if action == "discover" and not target_id:
        route = "catalog_only"
    if not route:
        route = "catalog_only" if action in ("discover", "install") else ""

    browser_mode, _login, _mgmt = _browser_modes(route) if route else \
        ("internal", "external", "internal")
    if action == "open_management":
        browser_mode = "internal"
    required = _required_role(action, route)
    approval, reason = _approval_for(action, route)
    role_ok = role_allowed(actor, required)
    safe_auto = bool(role_ok and not approval and (
        (action in ("status", "test", "open_management") and target_id)
        or action == "discover"))
    if action in ("connect", "reconnect", "disconnect", "install", "enable",
                  "disable"):
        safe_auto = False

    if candidates:
        next_step = ("تقصد يوتيوب بـ Google OAuth ولا Google Workspace؟ "
                     "حدّد واحدة وأنا أجهّز الربط.")
        safe_auto = False
    elif action == "discover" and not target_id:
        next_step = ("هعرض أدوات/واجهات رسمية من كتالوج الاكتشاف مع طريقة "
                     "الربط والصلاحيات — من غير ادعاء إنها متصلة.")
    elif not target_id:
        next_step = "حدّد المنصة أو الأداة اللي عايز تربطها/تفحصها."
        safe_auto = False
    elif route == "oauth_external":
        next_step = ("هجهّز تدفق OAuth الرسمي لـ " + target_name + "؛ الموافقة "
                     "والدخول و2FA في المتصفح الخارجي بنفسك، وبعدها الإدارة "
                     "من الداخلي.")
    elif route == "secure_key":
        next_step = ("هفتح نموذج آمن داخل التطبيق لبيانات ربط " + target_name +
                     " — متبعتش المفتاح/التوكن في الشات.")
    elif route == "share_only":
        next_step = target_name + " مشاركة يدوية بس؛ أجهّز النص وأنت تضغط نشر."
    elif route in ("setup_required", "catalog_only"):
        next_step = (target_name + " مش متصل داخل التطبيق واتصاله بره التطبيق "
                     "لا ينتقل هنا؛ محتاج محوّل وربط داخل التطبيق بموافقتك.")
    else:
        next_step = "هجهّز خطوة " + action + " لـ " + target_name + "."

    result = {
        "ok": bool(target_id or action == "discover") and not candidates,
        "action": action, "targetId": target_id or "",
        "targetKey": (target_id or "").split(":")[-1],
        "targetName": target_name, "route": route, "browserMode": browser_mode,
        "loginBrowser": "external", "managementBrowser": "internal",
        "requiredRole": required, "roleAllowed": role_ok,
        "approvalRequired": approval, "approvalReason": reason,
        "safeToAutoRun": safe_auto, "secretDetected": False,
        "secretFindings": [], "redactedText": redacted, "warning": "",
        "nextStep": next_step, "candidates": candidates,
        "audit": audit_event("connection.intent", actor, target_id, action,
                             {"route": route}),
    }
    if check_status and target_id:
        item = get_item(target_id, actor=actor, snapshot=snapshot, keys=keys)
        if item:
            result["status"] = item["status"]
            result["connected"] = item["connected"]
            result["health"] = item["health"]
            result["itemNextStep"] = item["nextStep"]
    return result


parse_linking_intent = parse_intent


# ------------------------------------------------------------- مخطّط الإجراء

def plan_connection(item_id, action="connect", actor=None, snapshot=None,
                    keys=None, approved=False, context=None):
    """الخطوة التالية الدقيقة لعنصر/إجراء، ببوابات دور وموافقة صريحة.

    ``context`` اختياري لحالة حية يعرفها المنسّق، مثل
    ``{"facebookPending": True}`` بعد موافقة فيسبوك وقبل اختيار الصفحة.
    من غير snapshot صريح بنقرا حالة الوحدات الحية (pending) بحذر.
    """
    action = str(action or "connect").strip().lower()
    if action in ("link", "login"):
        action = "connect"
    if action in ("check",):
        action = "test"
    if action in ("manage", "dashboard", "open"):
        action = "open_management"
    item = get_item(item_id, actor=actor, snapshot=snapshot, keys=keys)
    if not item:
        return {"ok": False, "message": "العنصر مش موجود في مركز الربط",
                "audit": audit_event("connection.plan", actor, item_id,
                                     "not_found", {"action": action})}
    context = context or {}
    descriptor = next((a for a in item["actions"] if a["id"] == action), None)
    if descriptor is None and action == "reconnect":
        descriptor = next((a for a in item["actions"] if a["id"] == "connect"),
                          None)
    if descriptor is None and action == "status":
        descriptor = _descriptor("status", "عرض الحالة", kind="none",
                                 required_role="viewer", safe_auto=True)
    if descriptor is None and action == "open_management":
        management = internal_management(item["id"], actor=actor,
                                         snapshot=snapshot, keys=keys)
        descriptor = _descriptor(
            "open_management", "فتح الإدارة داخلياً", kind="open_internal",
            browser_mode="internal", required_role="editor",
            safe_auto=management["safeToAutoRun"], url=management["url"],
            enabled=management["ok"], note=management["note"])
    if descriptor is None:
        return {"ok": False, "item": item, "action": action,
                "message": "الإجراء ده مش متاح للعنصر ده",
                "availableActions": [a["id"] for a in item["actions"]],
                "audit": audit_event("connection.plan", actor, item["id"],
                                     "unavailable", {"action": action})}

    # حالة معلّقة لفيسبوك: اختيار الصفحة هو الخطوة التالية فعلياً
    pending = context.get("facebookPending")
    if pending is None and snapshot is None and item["id"] == "plugin:facebook":
        try:
            import facebook_link  # noqa: PLC0415
            pending = bool(facebook_link.pending_status().get("pending"))
        except Exception:  # noqa: BLE001
            pending = False
    steps = []
    if item["id"] == "plugin:facebook" and action in ("connect", "reconnect"):
        if pending:
            descriptor = _descriptor(
                "select_page", "اختيار صفحة فيسبوك", method="POST",
                endpoint="/facebook/select-page",
                payload_fields=[{"name": "pageId", "label": "الصفحة",
                                 "secret": False}],
                browser_mode="internal", required_role="admin", approval=True,
                approval_reason="ربط صفحة مختارة بصلاحياتها",
                note="الصفحات من POST /facebook/pending من غير توكنات")
            steps = ["الموافقة وصلت — اختار الصفحة من القائمة داخل التطبيق",
                     "بعد الاختيار اختبر الاتصال"]
        elif descriptor["endpoint"] == "/facebook/app":
            steps = ["اعمل تطبيق Meta وفعّل Facebook Login",
                     "ضيف redirect URI بالحرف: " + FACEBOOK_REDIRECT_URI,
                     "احفظ App ID/Secret في النموذج الآمن",
                     "ابدأ الدخول ووافق في المتصفح الخارجي واختار الصفحة"]
        else:
            steps = ["POST /facebook/start للحصول على authUrl",
                     "تحقق من الرابط بـ validate_external_url وافتحه خارجياً",
                     "وافق وسجّل دخولك و2FA في الخارجي بنفسك",
                     "تابع /facebook/pending واختار الصفحة داخل التطبيق",
                     "اختبر الاتصال قبل أي نشر"]
    elif item["id"] == "oauth:youtube" and action in ("connect", "reconnect"):
        if descriptor["endpoint"] == "/google/client":
            steps = ["اعمل OAuth Client نوع Desktop app في Google Cloud Console",
                     "فعّل YouTube Data API v3",
                     "احفظ Client ID/Secret في النموذج الآمن",
                     "ابدأ الموافقة في المتصفح الخارجي"]
        else:
            steps = ["POST /google/link/start للحصول على authUrl",
                     "افتحه في المتصفح الخارجي ووافق بنفسك",
                     "POST /google/link/finish لإتمام الربط",
                     "الرفع صلاحية منفصلة: /youtube/upload/start بموافقة لوحدها"]
    elif item["route"] == "secure_key" and action in ("connect", "reconnect"):
        steps = ["افتح التوثيق الرسمي داخلياً واعرف الصلاحيات المطلوبة",
                 "أنشئ المفتاح/التوكن من حسابك بنفسك (الدخول خارجي)",
                 "الصقه في النموذج الآمن داخل التطبيق — مش في الشات",
                 "اختبر الاتصال"]
    elif item["route"] == "browser_session_manual" and action in (
            "connect", "reconnect"):
        steps = ["افتح صفحة الدخول الرسمية في المتصفح الخارجي",
                 "سجّل دخولك و2FA بنفسك — مفيش كوكيز بتتقرا أو تتنقل",
                 "ارجع وأكّد يدوياً عشان تتسجل علامة جلسة غير موثّقة"]
    elif item["route"] in ("catalog_only", "setup_required"):
        steps = ["راجع التوثيق الرسمي والصلاحيات والتسعير من المصدر",
                 "لو فيه API رسمي مناسب، اعمل مسودة Custom JSON تصريحية أو محوّل",
                 "التثبيت موقوف أولاً، والتفعيل موافقة منفصلة من admin/owner"]
    elif action == "test":
        steps = ["نفّذ فحص الاتصال القرائي", "لو فشل، أعد الربط بدل تخمين السبب"]
    elif action == "disconnect":
        steps = ["أكّد الفصل", "البيانات المحلية للربط هتتمسح من مساحة العمل دي"]
    else:
        steps = [item["nextStep"]]

    required = descriptor["requiredRole"]
    role_ok = role_allowed(actor, required)
    approval_required = bool(descriptor["approvalRequired"])
    approval_satisfied = bool(approved) or not approval_required
    safe_auto = bool(descriptor["safeToAutoRun"] and role_ok
                     and approval_satisfied and descriptor["enabled"])
    if action in ("connect", "reconnect", "disconnect", "install", "enable",
                  "disable", "enable_write", "select_page", "mark_session"):
        safe_auto = False
    blocked = ""
    if not role_ok:
        blocked = "دورك لا يسمح بالإجراء ده — محتاج " + required
    elif not descriptor["enabled"]:
        blocked = "الإجراء غير متاح في الحالة الحالية"
    elif not approval_satisfied:
        blocked = "محتاج موافقة صريحة: " + (descriptor["approvalReason"] or action)

    return {
        "ok": True, "item": item, "action": action, "route": item["route"],
        "browserMode": descriptor["browserMode"],
        "loginBrowser": item["loginBrowser"],
        "managementBrowser": item["managementBrowser"],
        "requiredRole": required, "roleAllowed": role_ok,
        "approvalRequired": approval_required,
        "approvalReason": descriptor["approvalReason"],
        "approvalSatisfied": approval_satisfied,
        "safeToAutoRun": safe_auto, "blockedReason": blocked,
        "descriptor": descriptor, "steps": steps,
        "nextStep": blocked or steps[0], "health": item["health"],
        "audit": audit_event("connection.plan", actor, item["id"],
                             "blocked" if blocked else "planned",
                             {"action": action, "route": item["route"]}),
    }


plan_action = plan_connection


# ---------------------------------------------------------------- الاكتشاف

# كتالوج منتقى: روابط توثيق رسمية معروفة فقط. التسعير/الحدود بتتغير، فمش
# بنخترع أرقام: «راجع المصدر الرسمي». مفيش أي ادعاء تكامل داخل التطبيق.
_DISCOVERY = [
    ("github_api", "GitHub REST API / MCP", "https://docs.github.com/en/rest",
     "oauth_or_token", ["repo", "issues", "pull_requests"],
     "قراءة/كتابة مستودعات وقضايا حسب الصلاحيات الممنوحة"),
    ("gitlab_api", "GitLab API", "https://docs.gitlab.com/ee/api/",
     "oauth_or_token", ["projects", "issues", "merge_requests"],
     "مشاريع وقضايا وطلبات دمج"),
    ("notion_api", "Notion API", "https://developers.notion.com/",
     "oauth_or_token", ["pages", "databases"],
     "صفحات وقواعد بيانات مساحة العمل الممنوحة"),
    ("slack_api", "Slack API", "https://api.slack.com/",
     "oauth", ["channels", "messages"],
     "رسائل وقنوات حسب scopes التطبيق"),
    ("airtable_api", "Airtable Web API",
     "https://airtable.com/developers/web/api/introduction",
     "oauth_or_token", ["bases", "records"], "قواعد وسجلات"),
    ("microsoft_graph", "Microsoft Graph",
     "https://learn.microsoft.com/en-us/graph/", "oauth",
     ["mail", "calendar", "files"], "بريد وتقويم وملفات Microsoft 365"),
    ("google_workspace_apis", "Google Workspace APIs",
     "https://developers.google.com/workspace", "oauth",
     ["drive", "sheets", "calendar", "gmail"],
     "خدمات Google حسب scopes منفصلة لكل خدمة"),
    ("wordpress_rest", "WordPress REST API",
     "https://developer.wordpress.org/rest-api/", "app_password_or_oauth",
     ["posts", "media"], "منشورات ووسائط موقع WordPress"),
    ("shopify_api", "Shopify APIs", "https://shopify.dev/docs/api",
     "oauth_or_token", ["products", "orders"], "منتجات وطلبات متجر"),
    ("stripe_api", "Stripe API", "https://docs.stripe.com/api",
     "api_key", ["payments", "customers"],
     "مدفوعات وعملاء — صرف/تحصيل محتاج موافقة ومراجعة مالية"),
    ("canva_connect", "Canva Connect APIs",
     "https://www.canva.dev/docs/connect/", "oauth",
     ["designs", "exports"], "تصاميم وتصدير حسب موافقة Canva"),
    ("runway_api", "Runway API", "https://docs.dev.runwayml.com/",
     "api_key", ["video_generation", "image_generation"],
     "توليد فيديو/صور برصيد مدفوع غالباً"),
    ("linkedin_api", "LinkedIn APIs",
     "https://learn.microsoft.com/en-us/linkedin/", "oauth",
     ["profile", "posts"], "نشر/ملف حسب برامج وصول LinkedIn"),
    ("pinterest_api", "Pinterest API",
     "https://developers.pinterest.com/docs/", "oauth",
     ["pins", "boards"], "دبابيس ولوحات"),
    ("twitch_api", "Twitch API", "https://dev.twitch.tv/docs/",
     "oauth", ["channels", "streams"], "قنوات وبث"),
    ("spotify_api", "Spotify Web API",
     "https://developer.spotify.com/documentation/web-api", "oauth",
     ["playlists", "playback"], "قوائم تشغيل وتشغيل"),
    ("snapchat_api", "Snapchat Developer APIs",
     "https://developers.snap.com/", "oauth",
     ["ads", "creative"], "إعلانات/إبداع حسب الوصول الممنوح"),
    ("mcp", "Model Context Protocol", "https://modelcontextprotocol.io/",
     "varies_by_server", ["tools", "resources", "prompts"],
     "بروتوكول أدوات؛ كل سيرفر له صلاحياته ومراجعته لوحده"),
    ("openapi", "OpenAPI Specification",
     "https://spec.openapis.org/oas/latest.html", "varies",
     ["api_description"], "وصف API تصريحي — مش أداة ولا اتصال لوحده"),
]


def discovery_catalog(query="", actor=None):
    """مرشحات اكتشاف رسمية — catalog_only دايماً، من غير تنفيذ أو ربط."""
    wanted = _normalize_text(query)
    items = []
    for key, name, docs, auth, capabilities, data in _DISCOVERY:
        if wanted and wanted not in _normalize_text(
                key + " " + name + " " + " ".join(capabilities)):
            continue
        items.append({
            "id": "discovery:" + key, "key": key, "name": name,
            "category": "discovery", "source": "curated_official_catalog",
            "status": "catalog_only", "statusLabel": "اكتشاف فقط — مش متصل",
            "description": data, "route": "catalog_only",
            "routeLabel": ROUTE_LABELS["catalog_only"],
            "connected": False, "configured": False,
            "verification": "catalog_only", "usable": False,
            "usableWithApproval": False, "manualOnly": True, "readOnly": False,
            "capabilities": list(capabilities), "missing": [
                "محوّل تنفيذ داخل التطبيق", "ربط/موافقة داخل التطبيق"],
            "fields": [], "requiredRole": "admin", "approvalRequired": True,
            "approvalReason": "تثبيت/ربط أداة جديدة",
            "browserMode": "internal", "loginBrowser": "external",
            "managementBrowser": "internal", "officialUrl": docs,
            "managementUrl": "", "loginUrl": "",
            "health": _finish_health(
                {"state": "not_connected", "lastVerifiedAt": "",
                 "expiresAt": None, "expiryKnown": False,
                 "reconnectRequired": None, "lastError": ""}),
            "linkGuide": _link_guide({"name": name, "key": key},
                                     "catalog_only", {}),
            "sessionMark": None,
            "actions": [_descriptor(
                "open_docs", "فتح التوثيق الرسمي", kind="open_internal",
                browser_mode="internal", required_role="viewer",
                safe_auto=True, url=docs)],
            "nextStep": ("راجع التوثيق والصلاحيات والتسعير من المصدر الرسمي؛ "
                         "الربط محتاج محوّل وموافقة admin/owner."),
            "setupStep": "محتاج محوّل تنفيذ وربط داخل التطبيق",
            "accountCount": 0, "profileId": normalize_actor(actor)["profileId"],
            "detail": {},
            "metadata": {
                "auth": auth, "permissions": "حسب scopes/صلاحيات المصدر الرسمي",
                "pricing": "غير مؤكد هنا — راجع صفحة التسعير الرسمية",
                "data": data,
                "security": ("OAuth/مفاتيح من المصدر الرسمي بس؛ مفيش كلمات سر "
                             "في الشات ومفيش تجاوز لمراجعة التطبيق"),
                "adapterRequired": True, "integrationClaimed": False,
            },
        })
    return {"ok": True, "source": "curated_official_catalog",
            "liveInternetSearch": False, "count": len(items), "items": items,
            "note": ("دي مرشحات اكتشاف من توثيق رسمي معروف، مش بحث إنترنت حي "
                     "ومش اتصالات. الأسعار والحدود من المصدر الرسمي وقت الربط.")}


def _spec_secret_findings(value, path=""):
    findings = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key).lower()
            if name in ("token", "password", "secret", "api_key", "apikey",
                        "access_token", "refresh_token", "client_secret",
                        "authorization") and isinstance(item, str) and \
                    item.strip() and not _PLACEHOLDER_RE.match(item.strip()) and \
                    "{token}" not in item and item.strip().lower() not in (
                        "bearer {token}",):
                # وصف حقل {name: token, label: ...} مش سرّ
                if not (name == "token" and set(value) <=
                        {"name", "label", "secret"}):
                    findings.append({"type": "spec_literal_secret",
                                     "field": (path + "." + name).strip(".")})
            findings.extend(_spec_secret_findings(item, path + "." + name))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            findings.extend(_spec_secret_findings(item, path + "[%d]" % index))
    return findings


def _custom_plugin_module():
    try:
        from plugins.custom import JsonPlugin, describe, parse_spec, plugin_key
        return JsonPlugin, describe, parse_spec, plugin_key
    except Exception:  # noqa: BLE001
        return None


def draft_custom_plugin(spec, actor=None):
    """مسودة بلجن JSON تصريحية موقوفة/بانتظار موافقة — من غير تثبيت."""
    raw = spec if isinstance(spec, str) else json.dumps(spec or {},
                                                         ensure_ascii=False)
    if len(raw) > MAX_INPUT_CHARS:
        return {"ok": False, "message": "المواصفة كبيرة زيادة",
                "audit": audit_event("connection.draft", actor, "", "too_large")}
    redacted, findings = redact_secrets(raw)
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {"ok": False, "message": "المواصفة مش JSON صحيح",
                "secretFindings": findings,
                "audit": audit_event("connection.draft", actor, "", "invalid")}
    spec_findings = _spec_secret_findings(parsed)
    if findings or spec_findings:
        return {"ok": False, "message": _SECRET_WARNING,
                "secretFindings": findings + spec_findings,
                "redactedPreview": redacted[:500],
                "audit": audit_event("connection.draft", actor, "",
                                     "rejected_secret")}
    module = _custom_plugin_module()
    if module is None:
        return {"ok": False, "message": "وحدة البلجنات المخصصة مش متاحة"}
    _JsonPlugin, describe, parse_spec, plugin_key = module
    try:
        clean = parse_spec(raw)
    except Exception as error:  # noqa: BLE001 - رسالة تحقق آمنة
        return {"ok": False, "message": redact_secrets(str(error))[0][:200],
                "audit": audit_event("connection.draft", actor, "", "invalid")}
    # تحقق SSRF إضافي على وجهة الطلب/المشاركة
    target_url = (clean.get("request") or {}).get("url") or \
        clean.get("share_url") or ""
    public = validate_public_url(target_url)
    if not public["ok"]:
        return {"ok": False, "message": public["message"],
                "audit": audit_event("connection.draft", actor, "", "ssrf_rejected")}
    return {
        "ok": True, "status": "pending_approval", "enabled": False,
        "pluginKey": plugin_key(clean), "spec": clean,
        "describe": describe(clean), "destinationHost": public["host"],
        "requiredRole": "admin", "approvalRequired": True,
        "approvalReason": "تثبيت بلجن مخصص (هيتثبت موقوفاً)",
        "nextStep": ("راجع الوجهة والحقول، وبعد موافقة admin/owner هيتثبت "
                     "موقوفاً؛ التفعيل موافقة منفصلة."),
        "audit": audit_event("connection.draft", actor, plugin_key(clean),
                             "drafted", {"host": public["host"]}),
    }


def _openapi_draft(document):
    """تحويل OpenAPI JSON بسيط لمسودة Custom JSON، أو (None, أسباب)."""
    reasons = []
    if not isinstance(document, dict) or not str(
            document.get("openapi") or "").startswith("3"):
        return None, ["مش مستند OpenAPI 3 JSON"]
    servers = document.get("servers") or []
    server_url = ""
    if servers and isinstance(servers[0], dict):
        server_url = str(servers[0].get("url") or "")
    if not server_url or not validate_public_url(server_url)["ok"]:
        reasons.append("مفيش servers[0].url عام بـ HTTPS")
    info = document.get("info") or {}
    title = str(info.get("title") or "خدمة مخصصة")[:40]
    chosen = None
    for path, operations in (document.get("paths") or {}).items():
        if not isinstance(operations, dict):
            continue
        operation = operations.get("post")
        if not isinstance(operation, dict):
            continue
        body = ((operation.get("requestBody") or {}).get("content") or {})
        schema = ((body.get("application/json") or {}).get("schema") or {})
        properties = schema.get("properties") or {}
        text_field = next((name for name in
                           ("text", "content", "message", "body")
                           if name in properties), "")
        if text_field:
            chosen = (path, text_field)
            break
    if not chosen:
        reasons.append("مفيش عملية POST بجسم JSON فيه text/content/message")
    if reasons:
        return None, reasons
    path, text_field = chosen
    url = server_url.rstrip("/") + "/" + str(path).lstrip("/")
    if "{" in path:
        return None, ["المسار فيه باراميترات — محتاج مراجعة يدوية"]
    spec = {
        "name": title, "kind": "api", "limit": 5000,
        "help": "مسودة من OpenAPI — راجع التوثيق الرسمي قبل التثبيت.",
        "fields": [{"name": "token", "label": "رمز الوصول", "secret": True}],
        "request": {"url": url,
                    "headers": {"authorization": "Bearer {token}"},
                    "body": {text_field: "{text}"}},
    }
    return spec, []


def inspect_discovery_input(value, actor=None):
    """فحص رابط أو مواصفة من المستخدم من غير أي نداء شبكة أو تنفيذ كود."""
    raw = value if isinstance(value, str) else json.dumps(value or {},
                                                           ensure_ascii=False)
    if len(raw) > MAX_INPUT_CHARS:
        return {"ok": False, "kind": "too_large",
                "message": "المدخل كبير زيادة (الحد %d حرف)" % MAX_INPUT_CHARS,
                "audit": audit_event("connection.discovery_inspect", actor, "",
                                     "too_large")}
    redacted, findings = redact_secrets(raw)
    stripped = raw.strip()
    if re.fullmatch(r"https?://\S+", stripped):
        public = validate_public_url(stripped)
        return {
            "ok": public["ok"] and not findings, "kind": "url",
            "url": public.get("url") or "", "host": public.get("host") or "",
            "message": _SECRET_WARNING if findings else public.get("message") or
                       ("رابط عام سليم شكلياً — ده مش إثبات إنه رسمي أو آمن؛ "
                        "راجعه واطلب موافقة قبل أي probe/ربط."),
            "secretFindings": findings, "redactedPreview": redacted[:500],
            "requiresApproval": True, "networkCalled": False,
            "probe": probe_descriptor(stripped, actor=actor),
            "audit": audit_event("connection.discovery_inspect", actor,
                                 public.get("host") or "", "url"),
        }
    try:
        document = json.loads(stripped)
    except (TypeError, ValueError):
        return {"ok": False, "kind": "unknown_text",
                "message": ("المدخل مش رابط ولا JSON. ابعت رابط توثيق رسمي "
                            "أو مواصفة Custom JSON/OpenAPI JSON — من غير أسرار."),
                "secretFindings": findings, "redactedPreview": redacted[:500],
                "requiresApproval": True, "networkCalled": False,
                "audit": audit_event("connection.discovery_inspect", actor, "",
                                     "unknown")}
    spec_findings = _spec_secret_findings(document)
    if findings or spec_findings:
        return {"ok": False, "kind": "spec", "message": _SECRET_WARNING,
                "secretFindings": findings + spec_findings,
                "redactedPreview": redacted[:500], "requiresApproval": True,
                "networkCalled": False,
                "audit": audit_event("connection.discovery_inspect", actor, "",
                                     "rejected_secret")}
    if isinstance(document, dict) and document.get("openapi"):
        spec, reasons = _openapi_draft(document)
        if spec is None:
            return {"ok": False, "kind": "openapi", "draft": None,
                    "message": "مش قادر أعمل مسودة آمنة تلقائياً: " +
                               "؛ ".join(reasons),
                    "requiresApproval": True, "networkCalled": False,
                    "audit": audit_event("connection.discovery_inspect", actor,
                                         "", "openapi_no_draft")}
        draft = draft_custom_plugin(spec, actor=actor)
        return {"ok": draft["ok"], "kind": "openapi", "draft": draft,
                "message": draft.get("nextStep") or draft.get("message") or "",
                "requiresApproval": True, "networkCalled": False,
                "audit": audit_event("connection.discovery_inspect", actor,
                                     draft.get("pluginKey") or "", "openapi_draft")}
    draft = draft_custom_plugin(document, actor=actor)
    return {"ok": draft["ok"], "kind": "custom_json", "draft": draft,
            "message": draft.get("nextStep") or draft.get("message") or "",
            "requiresApproval": True, "networkCalled": False,
            "audit": audit_event("connection.discovery_inspect", actor,
                                 draft.get("pluginKey") or "", "custom_draft")}


validate_discovery_input = inspect_discovery_input


def _persist_snapshot(snapshot, persist):
    if persist:
        from providers import store  # noqa: PLC0415
        store.save_snapshot(snapshot)


def install_custom_plugin(spec, actor=None, approved=False, snapshot=None,
                          persist=None):
    """تثبيت مسودة موقوفة — admin/owner + موافقة صريحة، ولا شيء غير كده."""
    if isinstance(spec, dict) and spec.get("spec") and \
            spec.get("status") == "pending_approval":
        spec = spec["spec"]
    draft = draft_custom_plugin(spec, actor=actor)
    if not draft["ok"]:
        return draft
    if not role_allowed(actor, "admin") or not _role_known(actor):
        return {"ok": False, "message": "التثبيت للمالك/المدير بس",
                "requiredRole": "admin", "approvalRequired": True,
                "audit": audit_event("connection.install", actor,
                                     draft["pluginKey"], "role_denied")}
    if not approved:
        return {"ok": False, "message": "محتاج موافقة صريحة على التثبيت",
                "requiredRole": "admin", "approvalRequired": True,
                "draft": draft,
                "audit": audit_event("connection.install", actor,
                                     draft["pluginKey"], "approval_required")}
    own_snapshot = snapshot is None
    data = _load_snapshot(snapshot)
    if persist is None:
        persist = own_snapshot
    module = _custom_plugin_module()
    _JsonPlugin, _describe, parse_spec, plugin_key = module
    clean = draft["spec"]
    key = draft["pluginKey"]
    kept = []
    for existing in data.get("custom_plugins") or []:
        try:
            if plugin_key(parse_spec(json.dumps(existing,
                                                ensure_ascii=False))) == key:
                continue
        except Exception:  # noqa: BLE001
            pass
        kept.append(existing)
    kept.append(clean)
    data["custom_plugins"] = kept
    off = [item for item in (data.get("plugin_off") or []) if item != key]
    off.append(key)  # بيتثبت موقوفاً دايماً
    data["plugin_off"] = off
    _persist_snapshot(data, persist)
    return {"ok": True, "pluginKey": key, "enabled": False,
            "status": "installed_disabled", "persisted": bool(persist),
            "nextStep": ("اتثبت موقوفاً. كمّل بيانات الربط في النموذج الآمن، "
                         "والتفعيل محتاج موافقة منفصلة."),
            "audit": audit_event("connection.install", actor, key,
                                 "installed_disabled",
                                 {"host": draft["destinationHost"]})}


def set_custom_plugin_enabled(key, enabled, actor=None, approved=False,
                              snapshot=None, persist=None):
    """تفعيل/إيقاف بلجن مخصص مثبّت — التفعيل موافقة منفصلة عن التثبيت."""
    key = str(key or "").strip()
    if not key.startswith("custom_"):
        return {"ok": False, "message": "ده مش بلجن مخصص"}
    if not role_allowed(actor, "admin") or not _role_known(actor):
        return {"ok": False, "message": "التفعيل/الإيقاف للمالك/المدير بس",
                "requiredRole": "admin", "approvalRequired": True,
                "audit": audit_event("connection.enable", actor, key,
                                     "role_denied")}
    if enabled and not approved:
        return {"ok": False, "message": "التفعيل محتاج موافقة منفصلة صريحة",
                "requiredRole": "admin", "approvalRequired": True,
                "audit": audit_event("connection.enable", actor, key,
                                     "approval_required")}
    own_snapshot = snapshot is None
    data = _load_snapshot(snapshot)
    if persist is None:
        persist = own_snapshot
    module = _custom_plugin_module()
    if module is None:
        return {"ok": False, "message": "وحدة البلجنات المخصصة مش متاحة"}
    _JsonPlugin, _describe, parse_spec, plugin_key = module
    installed = False
    for existing in data.get("custom_plugins") or []:
        try:
            if plugin_key(parse_spec(json.dumps(existing,
                                                ensure_ascii=False))) == key:
                installed = True
        except Exception:  # noqa: BLE001
            continue
    if not installed:
        return {"ok": False, "message": "البلجن المخصص مش مثبّت"}
    off = [item for item in (data.get("plugin_off") or []) if item != key]
    if not enabled:
        off.append(key)
    data["plugin_off"] = off
    _persist_snapshot(data, persist)
    return {"ok": True, "pluginKey": key, "enabled": bool(enabled),
            "persisted": bool(persist),
            "nextStep": "اتفعّل — اختبره قبل أي نشر." if enabled else "اتوقف.",
            "audit": audit_event("connection.enable" if enabled
                                 else "connection.disable", actor, key,
                                 "enabled" if enabled else "disabled")}


def probe_descriptor(url, actor=None):
    """وصف probe قرائي فقط — من غير تنفيذ ومن غير شبكة."""
    public = validate_public_url(url)
    return {
        "ok": public["ok"], "kind": "probe_descriptor", "method": "GET",
        "url": public.get("url") or "", "host": public.get("host") or "",
        "message": public.get("message") or "",
        "requiredRole": "admin", "approvalRequired": True,
        "approvalReason": "نداء شبكة لرابط من المستخدم",
        "safeToAutoRun": False, "credentialsSent": False,
        "followRedirects": False, "timeoutSeconds": PROBE_TIMEOUT_SECONDS,
        "maxBytes": PROBE_MAX_BYTES,
        "note": ("GET بس، من غير كوكيز/بيانات اعتماد، ومن غير متابعة "
                 "تحويلات؛ إعادة تحقق SSRF قبل التنفيذ."),
    }


def probe_public_url(url, actor=None, approved=False, fetcher=None):
    """Probe اختياري بموافقة admin/owner. الاختبارات تمرّر fetcher وهمي.

    من غير موافقة/دور مفيش نداء. التنفيذ الحقيقي بيحلّ DNS ويرفض أي
    عنوان غير عام، ومبيتبعش تحويلات، وبيقرا حد أقصى صغير. لسه فيه خطر
    DNS rebinding نظري بين الحلّ والاتصال — عشان كده probe اختياري
    ومش خطوة ربط.
    """
    descriptor = probe_descriptor(url, actor=actor)
    if not descriptor["ok"]:
        return {**descriptor, "ok": False, "networkCalled": False}
    if not role_allowed(actor, "admin") or not _role_known(actor):
        return {**descriptor, "ok": False, "networkCalled": False,
                "message": "الـ probe للمالك/المدير بس"}
    if not approved:
        return {**descriptor, "ok": False, "networkCalled": False,
                "message": "الـ probe محتاج موافقة صريحة"}
    target = descriptor["url"]
    if fetcher is not None:
        result = fetcher(target, timeout=PROBE_TIMEOUT_SECONDS,
                         max_bytes=PROBE_MAX_BYTES)
        body = result.get("body") or b"" if isinstance(result, dict) else b""
        if isinstance(body, str):
            body = body.encode("utf-8", "ignore")
        return {**descriptor, "ok": True, "networkCalled": True,
                "statusCode": (result or {}).get("statusCode")
                if isinstance(result, dict) else None,
                "bytesRead": min(len(body), PROBE_MAX_BYTES),
                "contentType": str((result or {}).get("contentType") or "")[:80]
                if isinstance(result, dict) else "",
                "audit": audit_event("connection.probe", actor,
                                     descriptor["host"], "mocked_or_injected")}
    # تنفيذ حقيقي محافظ
    import socket
    import urllib.error
    import urllib.request

    host = descriptor["host"]
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(host, 443)}
    except OSError:
        return {**descriptor, "ok": False, "networkCalled": False,
                "message": "تعذّر حلّ اسم المضيف"}
    for address in addresses:
        try:
            if not ipaddress.ip_address(address).is_global:
                return {**descriptor, "ok": False, "networkCalled": False,
                        "message": "المضيف بيحلّ لعنوان غير عام — اترفض"}
        except ValueError:
            return {**descriptor, "ok": False, "networkCalled": False,
                    "message": "عنوان مضيف غير صالح"}

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_args, **_kwargs):
            return None

    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(
        target, method="GET",
        headers={"User-Agent": "SocialCounter-ConnectionProbe/1.0",
                 "Accept": "text/html,application/json;q=0.8"})
    try:
        with opener.open(request, timeout=PROBE_TIMEOUT_SECONDS) as response:
            body = response.read(PROBE_MAX_BYTES + 1)
            return {**descriptor, "ok": True, "networkCalled": True,
                    "statusCode": response.status,
                    "bytesRead": min(len(body), PROBE_MAX_BYTES),
                    "contentType": str(response.headers.get(
                        "content-type") or "")[:80],
                    "audit": audit_event("connection.probe", actor, host, "ok")}
    except urllib.error.HTTPError as error:
        return {**descriptor, "ok": True, "networkCalled": True,
                "statusCode": error.code, "bytesRead": 0, "contentType": "",
                "message": "رد HTTP من غير متابعة تحويلات",
                "audit": audit_event("connection.probe", actor, host, "http")}
    except Exception as error:  # noqa: BLE001
        return {**descriptor, "ok": False, "networkCalled": True,
                "message": "فشل الـ probe: " + redact_secrets(str(error))[0][:120],
                "audit": audit_event("connection.probe", actor, host, "failed")}


__all__ = [
    "ROUTES", "ROUTE_LABELS", "BROWSER_POLICY", "normalize_actor",
    "role_allowed", "scan_secrets", "redact_secrets", "audit_event",
    "validate_public_url", "validate_external_url", "catalog", "get_item",
    "find_item", "internal_management", "parse_intent",
    "parse_linking_intent", "plan_connection", "plan_action",
    "discovery_catalog", "inspect_discovery_input",
    "validate_discovery_input", "draft_custom_plugin",
    "install_custom_plugin", "set_custom_plugin_enabled",
    "probe_descriptor", "probe_public_url",
]
