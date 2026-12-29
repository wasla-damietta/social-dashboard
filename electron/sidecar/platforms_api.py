"""فهرس المنصات الكامل وحالة الربط الصادقة لكل منصة.

القائمة الأساسية 93 منصة من providers.platforms، ونضيف هنا:
- Meta Ads وGoogle Workspace كقراءة فقط (بلجنات موجودة فعلاً).
- مدخل «إضافة JSON مخصصة» وأي إضافات JSON محفوظة في مساحة العمل.
- المفضلة والأخيرة وحالة واتساب الشخصي كعلامات غير سرية فقط.

لا نقرأ قيم التوكنات/كلمات المرور ولا نرجعها: نفحص وجود حقول الإعداد
في snapshot فقط. واتساب الشخصي لا يخزن رقمًا كاملًا ولا جلسة ولا كود إقران.
"""
import hashlib
import json
import re
import time

from providers import platforms, store

GROUP_LABELS = {
    "global": "منصات عالمية",
    "regional": "منصات إقليمية",
    "other": "منصات أخرى",
    "read_only": "قراءة فقط",
    "custom": "إضافات مخصصة",
}
GROUP_ORDER = ["global", "regional", "other", "read_only", "custom"]

STATUS_LABELS = {
    "connected": "مربوط",
    "configured": "مُهيأ للنشر/القراءة",
    "manual": "يدوي",
    "catalog": "في الكتالوج فقط",
    "setup_required": "محتاج إعداد",
    "read_only": "قراءة فقط",
    "disabled": "متوقف",
}

CAPABILITY_LABELS = {
    "publish": "نشر API",
    "read": "قراءة أرقام",
    "share": "فتح صفحة مشاركة",
    "manual": "يدوي",
    "live": "بث مباشر",
    "video": "فيديو",
    "image": "صور",
    "text": "نص",
}

GLOBAL_KEYS = {
    "youtube", "tiktok", "instagram", "telegram", "facebook", "x", "threads",
    "twitch", "snapchat", "linkedin", "pinterest", "reddit", "whatsapp",
    "discord", "mastodon", "bluesky",
}
REGIONAL_KEYS = {
    "weibo", "kuaishou", "naver", "zalo", "kakao talk", "line", "wechat",
    "vk", "lemon8",
}

# منصات لها قارئ أرقام مخصص في providers.stats. وجود «read» لا يعني نشرًا.
READ_KEYS = {
    "youtube", "telegram", "facebook", "instagram", "tiktok", "reddit",
    "dailymotion", "gitlab", "chess.com", "lichess", "codeforces", "threads",
    "pinterest", "github", "bluesky", "mastodon",
}

# حقول الإعداد المطلوبة لكل بلجن حقيقي. نفحص أسماء الحقول ووجود قيمة فقط،
# ولا نفك تشفير أي قيمة سرية.
PLUGIN_FIELDS = {
    "facebook": ("token", "page"),
    "instagram": ("token", "user"),
    "tiktok": ("token",),
    "telegram": ("token", "chat"),
    "discord": ("webhook",),
    "bluesky": ("handle", "password"),
    "mastodon": ("instance", "token"),
    "metaads": ("token", "account"),
    "gworkspace": ("token",),
}
API_KEYS = {"facebook", "instagram", "tiktok", "telegram", "discord",
            "bluesky", "mastodon"}
SHARE_KEYS = {"x", "threads", "reddit", "whatsapp"}
READ_ONLY_KEYS = {"metaads", "gworkspace"}

ARABIC_NAMES = {
    "snapchat": "سناب شات", "linkedin": "لينكدإن", "pinterest": "بنترست",
    "reddit": "ريديت", "whatsapp": "واتساب الشخصي", "discord": "ديسكورد",
    "wechat": "وي تشات", "line": "لاين", "viber": "فايبر", "signal": "سيجنال",
    "mastodon": "ماستودون", "bluesky": "بلوسكاي", "tumblr": "تمبلر",
    "vk": "في كي", "weibo": "ويبو", "douyin": "دوين", "likee": "لايكي",
    "bigo live": "بيجو لايف", "periscope": "بيريسكوب", "quora": "كورا",
    "clubhouse": "كلوب هاوس", "truth social": "تروث سوشيال",
    "kakao talk": "كاكاو توك", "zalo": "زالو", "naver": "نيفر",
    "kuaishou": "كوايشو", "xiaohongshu": "شياو هونغ شو", "lemon8": "ليمون 8",
    "bereal": "بي ريل", "nextdoor": "نكست دور", "hive": "هايف",
    "lemmy": "ليمي", "whatsapp business": "واتساب للأعمال",
    "metaads": "Meta Ads", "gworkspace": "Google Workspace",
    "custom_json": "إضافة JSON مخصصة",
}

# تجاوزات صادقة لطريقة الربط والتكلفة/الموافقة والخطوة التالية.
# أي منصة غير مذكورة هنا تظل «كتالوج فقط» ولا تُسمى مربوطة أو تلقائية.
META = {
    "facebook": {
        "capabilities": ["publish", "read", "text", "image"],
        "authMethod": "oauth_or_page_token", "authLabel": "دخول فيسبوك / توكن صفحة",
        "cost": "مجاني عادةً من Meta",
        "approval": "قد يحتاج App Review لصلاحيات النشر خارج حسابك/صفحاتك",
        "limits": "النشر للصفحات التي تديرها وبصلاحيات pages_manage_posts",
        "nextStep": "اربط فيسبوك من مركز الربط أو ضع توكن الصفحة ومعرّفها، ثم اختبر الصلاحية",
    },
    "instagram": {
        "capabilities": ["publish", "read", "image", "video"],
        "authMethod": "meta_token", "authLabel": "توكن Meta لحساب أعمال/صانع محتوى",
        "cost": "مجاني عادةً من Meta",
        "approval": "قد يحتاج App Review وصلاحية instagram_content_publish",
        "limits": "حساب أعمال/صانع محتوى مربوط بصفحة؛ الصورة/الفيديو برابط عام في البلجن الحالي",
        "nextStep": "اربط حساب أعمال بصفحة فيسبوك ثم ضع التوكن ومعرّف الحساب واختبره",
    },
    "tiktok": {
        "capabilities": ["publish", "read", "video"],
        "authMethod": "oauth_token", "authLabel": "OAuth / توكن TikTok",
        "cost": "مجاني عادةً ضمن حدود TikTok",
        "approval": "يحتاج تطبيق TikTok معتمدًا للنشر العام؛ غير المعتمد قد ينشر كمسودة خاصة",
        "limits": "فيديو فقط في البلجن الحالي وبرابط فيديو عام",
        "nextStep": "أكمل إعداد تطبيق TikTok وضع توكن OAuth ثم اختبره",
    },
    "telegram": {
        "capabilities": ["publish", "read", "text", "image"],
        "authMethod": "bot_token", "authLabel": "توكن بوت من BotFather",
        "cost": "مجاني",
        "approval": "لا App Review؛ البوت يجب أن يكون مشرفًا في القناة/المجموعة",
        "limits": "ينشر في القناة/المجموعة المحددة فقط",
        "nextStep": "أنشئ بوتًا من BotFather، أضفه مشرفًا، ثم ضع التوكن ومعرّف القناة",
    },
    "discord": {
        "capabilities": ["publish", "text", "image"],
        "authMethod": "webhook", "authLabel": "رابط Webhook للقناة",
        "cost": "مجاني",
        "approval": "لا App Review؛ تحتاج صلاحية إدارة التكاملات في السيرفر",
        "limits": "ينشر في قناة الويب هوك فقط، وليس حساب مستخدم كاملًا",
        "nextStep": "انسخ Webhook القناة من إعدادات التكاملات وضعه في إعداد المنصة",
    },
    "bluesky": {
        "capabilities": ["publish", "read", "text"],
        "authMethod": "app_password", "authLabel": "App Password",
        "cost": "مجاني",
        "approval": "لا App Review",
        "limits": "النص حتى 300 حرف في البلجن الحالي",
        "nextStep": "أنشئ App Password من إعدادات الخصوصية والأمان وضعه مع اسم الحساب",
    },
    "mastodon": {
        "capabilities": ["publish", "read", "text"],
        "authMethod": "access_token", "authLabel": "توكن وصول من السيرفر",
        "cost": "مجاني عادةً حسب السيرفر",
        "approval": "حسب قواعد السيرفر؛ يحتاج صلاحية write:statuses",
        "limits": "الحدود تختلف حسب السيرفر",
        "nextStep": "أنشئ تطبيقًا في إعدادات التطوير بحسابك وضع السيرفر والتوكن",
    },
    "youtube": {
        "capabilities": ["publish", "read", "share", "manual", "video"],
        "authMethod": "google_oauth", "authLabel": "Google OAuth لرفع الفيديو",
        "cost": "مجاني ضمن حصص YouTube Data API",
        "approval": "يحتاج Google Cloud OAuth client وتفعيل YouTube Data API v3؛ قد تطلب جوجل تحققًا حسب الاستخدام",
        "limits": "الرفع التلقائي متاح بعد إكمال OAuth في مركز الربط؛ قبل ذلك الفتح اليدوي لاستوديو يوتيوب فقط",
        "nextStep": "من مركز الربط أكمل Google OAuth بصلاحية youtube.upload ثم جرّب رفعًا غير مدرج",
    },
    "x": {
        "capabilities": ["share", "manual", "text", "image", "video"],
        "authMethod": "manual_share", "authLabel": "فتح صفحة النشر يدويًا",
        "cost": "النشر اليدوي مجاني؛ X API قد يكون مدفوعًا حسب الخطة والوصول",
        "approval": "API يحتاج حساب مطور وموافقة/خطة مناسبة؛ غير مُفعّل هنا",
        "limits": "لا نشر تلقائي حاليًا؛ التطبيق يجهز النص وتضغط أنت نشر",
        "nextStep": "استخدم المشاركة اليدوية الآن، أو جهّز وصول X API مدفوعًا/معتمدًا قبل أي أتمتة",
    },
    "threads": {
        "capabilities": ["share", "read", "manual", "text", "image", "video"],
        "authMethod": "manual_share", "authLabel": "فتح صفحة النشر يدويًا",
        "cost": "النشر اليدوي مجاني؛ Threads API من Meta ضمن شروطه",
        "approval": "Threads API الرسمي غير منفذ هنا بعد وقد يحتاج App Review",
        "limits": "لا نشر تلقائي حاليًا؛ التطبيق يجهز النص وتضغط أنت نشر",
        "nextStep": "استخدم المشاركة اليدوية الآن؛ الخطوة التالية تنفيذ Threads API الرسمي ومراجعة Meta",
    },
    "reddit": {
        "capabilities": ["share", "read", "manual", "text", "image"],
        "authMethod": "manual_share", "authLabel": "فتح صفحة النشر يدويًا",
        "cost": "النشر اليدوي مجاني؛ Reddit API ضمن شروط وحدود Reddit",
        "approval": "Reddit API الرسمي غير منفذ هنا بعد ويحتاج تطبيقًا وOAuth ومراعاة قواعد كل مجتمع",
        "limits": "لا نشر تلقائي حاليًا؛ التطبيق يجهز النص وتضغط أنت نشر",
        "nextStep": "استخدم المشاركة اليدوية الآن؛ الخطوة التالية تنفيذ Reddit OAuth API الرسمي",
    },
    "whatsapp": {
        "capabilities": ["share", "manual", "text", "image", "video"],
        "authMethod": "whatsapp_web_linked_device",
        "authLabel": "WhatsApp Web الرسمي كجهاز مرتبط",
        "cost": "مجاني لحسابك الشخصي",
        "approval": "رقم الهاتف وحده لا يكفي؛ لازم تأكيد QR أو كود إقران من هاتفك",
        "limits": "إرسال يدوي فقط بعد معاينة وموافقة صريحة؛ لا إرسال جماعي ولا أتمتة غير رسمية",
        "nextStep": "افتح WhatsApp Web الرسمي داخل التطبيق وأكّد الربط من هاتفك عبر QR أو كود الإقران",
    },
    "whatsapp business": {
        "capabilities": ["manual", "text", "image", "video"],
        "authMethod": "whatsapp_business_cloud_api",
        "authLabel": "WhatsApp Business Cloud API",
        "cost": "قد توجد رسوم محادثات/قوالب من Meta حسب الدولة ونوع الرسالة",
        "approval": "يحتاج Meta Business ورقم أعمال مخصصًا وتحققًا وقوالب معتمدة لبدء المحادثات",
        "limits": "منفصل تمامًا عن واتساب الشخصي؛ غير مُهيأ في التطبيق بعد",
        "nextStep": "جهّز Meta Business ورقم WhatsApp Business وCloud API ثم اربطه كإعداد أعمال مستقل",
    },
    "metaads": {
        "capabilities": ["read", "text"],
        "authMethod": "meta_token", "authLabel": "توكن Meta بصلاحية ads_read",
        "cost": "مجاني عادةً من Meta",
        "approval": "قد يحتاج App Review لصلاحية ads_read خارج حساباتك",
        "limits": "قراءة الحملات والنتائج فقط؛ لا نشر ولا تعديل إعلانات",
        "nextStep": "ضع توكن ads_read ومعرّف الحساب الإعلاني ثم اختبر القراءة",
    },
    "gworkspace": {
        "capabilities": ["read", "text"],
        "authMethod": "google_oauth_readonly", "authLabel": "Google OAuth قراءة فقط",
        "cost": "مجاني ضمن حصص جوجل",
        "approval": "يحتاج OAuth client وصلاحيات قراءة مثل drive.readonly/calendar.readonly",
        "limits": "قراءة الملفات/الأحداث فقط؛ لا كتابة ولا رفع",
        "nextStep": "ضع توكن Google OAuth للقراءة فقط ثم اختبر القراءة",
    },
    "custom_json": {
        "capabilities": ["publish", "share", "manual", "text"],
        "authMethod": "custom_json", "authLabel": "وصفة JSON مخصصة",
        "cost": "حسب الخدمة الخارجية التي تصلها",
        "approval": "حسب الخدمة الخارجية؛ الوصفة تُتحقق منها ولا تنفذ كودًا",
        "limits": "طلب نشر واحد معرف بـJSON؛ لا تعتبر مربوطة قبل حفظ وصفة وبياناتها واختبارها",
        "nextStep": "من البلجينات أضف وصفة JSON لخدمتك، ثم ضع بياناتها واختبرها",
    },
    "periscope": {
        "capabilities": ["manual", "live", "video"],
        "authMethod": "catalog_manual", "authLabel": "كتالوج تاريخي فقط",
        "cost": "غير متاح كخدمة نشر حالية عادةً",
        "approval": "لا يوجد ربط API منفذ هنا",
        "limits": "خدمة تاريخية قد لا تكون متاحة؛ لا نشر تلقائي أو يدوي مضمون من التطبيق",
        "nextStep": "استخدم منصة بث حالية مثل Twitch أو YouTube بدلًا منها",
    },
    "linkedin": {
        "capabilities": ["manual", "text", "image", "video"],
        "authMethod": "catalog_manual", "authLabel": "فتح الموقع يدويًا",
        "cost": "الاستخدام اليدوي مجاني/حسب خطة LinkedIn؛ API له منتجات وموافقات",
        "approval": "LinkedIn API يحتاج تطبيقًا وموافقة على منتج النشر المناسب؛ غير منفذ هنا",
        "limits": "كتالوج فقط حاليًا؛ لا نشر تلقائي من التطبيق",
        "nextStep": "افتح LinkedIn يدويًا الآن، أو اطلب تنفيذ LinkedIn API بعد موافقة المنتج",
    },
    "snapchat": {
        "capabilities": ["manual", "image", "video"],
        "authMethod": "catalog_manual", "authLabel": "فتح الموقع/التطبيق يدويًا",
        "cost": "الاستخدام اليدوي حسب حسابك؛ أدوات الأعمال/API لها شروط",
        "approval": "Snap Kit/أدوات النشر تحتاج تطبيقًا وموافقة؛ غير منفذة هنا",
        "limits": "كتالوج فقط حاليًا؛ لا نشر تلقائي من التطبيق",
        "nextStep": "انشر يدويًا من Snapchat الآن، أو جهّز تطبيق Snap معتمدًا قبل أي ربط",
    },
    "pinterest": {
        "capabilities": ["read", "manual", "image", "video", "text"],
        "authMethod": "catalog_manual", "authLabel": "فتح الموقع يدويًا",
        "cost": "الاستخدام اليدوي مجاني عادةً؛ API ضمن شروط Pinterest",
        "approval": "Pinterest API يحتاج تطبيقًا وOAuth ومراجعة للوصول الكامل؛ غير منفذ هنا",
        "limits": "قراءة أرقام عامة/يدوي فقط حاليًا؛ لا نشر تلقائي",
        "nextStep": "انشر يدويًا الآن، أو جهّز Pinterest API app وOAuth قبل الأتمتة",
    },
    "twitch": {
        "capabilities": ["manual", "live", "video", "text"],
        "authMethod": "catalog_manual", "authLabel": "فتح الموقع يدويًا",
        "cost": "مجاني عادةً للبث من حسابك",
        "approval": "Twitch API يحتاج تطبيقًا وOAuth لبعض الإجراءات؛ غير منفذ هنا",
        "limits": "كتالوج فقط حاليًا؛ البث وإدارة القناة يدويًا",
        "nextStep": "افتح Twitch يدويًا للبث الآن، أو جهّز Twitch API app قبل أي إدارة تلقائية",
    },
}

REGIONAL_META = {
    "authMethod": "catalog_manual", "authLabel": "فتح الموقع/التطبيق يدويًا",
    "cost": "حسب المنصة والدولة وخطة الحساب",
    "approval": "قد يحتاج حسابًا محليًا/رقمًا محليًا أو موافقة API خاصة؛ غير منفذ هنا",
    "limits": "كتالوج إقليمي فقط حاليًا؛ لا نشر تلقائي من التطبيق",
    "nextStep": "افتح المنصة يدويًا الآن؛ أي أتمتة تحتاج API رسميًا وموافقة المنصة أولًا",
}

EXTRA_ROWS = [
    ("metaads", "Meta Ads", "Meta Ads", "قراءة الحملات والنتائج فقط", "#1877F2",
     "MA", "قراءة فقط", "business.facebook.com", "https://business.facebook.com/"),
    ("gworkspace", "Google Workspace", "Google Workspace", "قراءة Drive والتقويم فقط",
     "#4285F4", "GW", "قراءة فقط", "workspace.google.com",
     "https://workspace.google.com/"),
    ("custom_json", "Custom JSON", "إضافة JSON مخصصة", "وصفة نشر لخدمة خارجية",
     "#64748B", "{}", "مخصص", "", ""),
]

WHATSAPP_STATUSES = {"not_linked", "waiting_pairing", "linked", "expired",
                     "disconnected"}
FORBIDDEN_WHATSAPP_FIELDS = {
    "session", "cookies", "cookie", "code", "pairingcode", "pairing_code",
    "password", "token", "secret", "qr", "qrcode", "qr_code",
}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _clean_text(value, limit=120):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if value.startswith(("dpapi1:", "plain:")):
        return ""
    return value[:limit]


def _known_keys(snapshot=None):
    keys = {row[0].lower() for row in platforms.PLATFORMS}
    keys.update(row[0] for row in EXTRA_ROWS)
    if snapshot is not None:
        keys.update(_custom_plugins(snapshot).keys())
    return keys


def _valid_key(payload, snapshot):
    if not isinstance(payload, dict):
        return "", {"ok": False, "message": "البيانات لازم تكون كائن JSON"}
    key = payload.get("key") or payload.get("platform") or ""
    if not isinstance(key, str):
        return "", {"ok": False, "message": "اختار منصة صحيحة"}
    key = key.strip().lower()
    if not key or len(key) > 80 or key not in _known_keys(snapshot):
        return "", {"ok": False, "message": "المنصة مش موجودة في الكتالوج"}
    return key, None


def _clean_key_list(value, snapshot, limit=100):
    out = []
    if not isinstance(value, list):
        return out
    known = _known_keys(snapshot)
    for item in value:
        key = item.get("key") if isinstance(item, dict) else item
        if not isinstance(key, str):
            continue
        key = key.strip().lower()
        if key in known and key not in out:
            out.append(key)
        if len(out) >= limit:
            break
    return out


def _recent_entries(snapshot):
    raw = snapshot.get("platform_recent")
    entries = []
    known = _known_keys(snapshot)
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                key = str(item.get("key") or "").strip().lower()
                at = _clean_text(item.get("at") or item.get("updatedAt") or "", 40)
            else:
                key = str(item or "").strip().lower()
                at = ""
            if key in known and all(row["key"] != key for row in entries):
                entries.append({"key": key, "at": at})
            if len(entries) >= 12:
                break
    return entries


def _mask_phone(value):
    """يرجع تلميحًا مقنعًا فقط؛ لا يحتفظ بالرقم الكامل أبدًا."""
    if not isinstance(value, str):
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7 or len(digits) > 15:
        return ""
    return "•••" + digits[-2:]


def _safe_phone_hint(value):
    if not isinstance(value, str):
        return ""
    hint = value.strip()[:24]
    digits = re.sub(r"\D", "", hint)
    if not hint:
        return ""
    # لو اتخزن رقم كامل بالغلط في نسخة قديمة، نقنّعه قبل أي إرجاع.
    if len(digits) > 4:
        return _mask_phone(hint)
    if "•" in hint or "*" in hint:
        return hint
    return _mask_phone(hint)


def _whatsapp_personal(snapshot):
    raw = snapshot.get("whatsapp_personal")
    raw = raw if isinstance(raw, dict) else {}
    status = raw.get("status")
    if status not in WHATSAPP_STATUSES:
        status = "not_linked"
    return {
        "status": status,
        "updatedAt": _clean_text(raw.get("updatedAt") or "", 40),
        "phoneHint": _safe_phone_hint(raw.get("phoneHint") or ""),
        "automaticPublish": False,
        "manualOnly": True,
        "requiresPhoneConfirmation": True,
    }


def whatsapp_status(payload=None):
    if payload is not None and not isinstance(payload, dict):
        return {"ok": False, "message": "البيانات لازم تكون كائن JSON"}
    state = _whatsapp_personal(_snapshot())
    return {"ok": True, "whatsappPersonal": state, **state}


def set_whatsapp_status(payload):
    if not isinstance(payload, dict):
        return {"ok": False, "message": "البيانات لازم تكون كائن JSON"}
    lowered = {str(key).strip().lower() for key in payload.keys()}
    if lowered & FORBIDDEN_WHATSAPP_FIELDS:
        return {"ok": False,
                "message": "لا ترسل جلسة أو كوكيز أو كود إقران أو كلمة مرور للتطبيق"}
    status = payload.get("status")
    if status not in WHATSAPP_STATUSES:
        return {"ok": False, "message": "حالة واتساب غير صحيحة"}
    phone = payload.get("phone")
    hint = ""
    if phone not in (None, ""):
        if not isinstance(phone, str):
            return {"ok": False, "message": "رقم الهاتف لازم يكون نصًا"}
        hint = _mask_phone(phone)
        if not hint:
            return {"ok": False, "message": "اكتب رقمًا دوليًا صحيحًا للتلميح فقط"}
    elif payload.get("phoneHint") not in (None, ""):
        if not isinstance(payload.get("phoneHint"), str):
            return {"ok": False, "message": "تلميح الرقم لازم يكون نصًا"}
        hint = _safe_phone_hint(payload.get("phoneHint"))
    data = _snapshot()
    previous = _whatsapp_personal(data)
    if status in ("not_linked", "disconnected"):
        hint = ""
    elif not hint:
        hint = previous.get("phoneHint") or ""
    state = {"status": status, "updatedAt": _now(), "phoneHint": hint}
    data["whatsapp_personal"] = state
    _save(data)
    public = _whatsapp_personal(data)
    return {"ok": True, "whatsappPersonal": public, **public}


def clear_whatsapp_session(payload=None):
    """يمسح علامة الحالة داخل التطبيق فقط؛ المنسق يمسح قسم متصفح واتساب."""
    if payload is not None and not isinstance(payload, dict):
        return {"ok": False, "message": "البيانات لازم تكون كائن JSON"}
    if isinstance(payload, dict):
        lowered = {str(key).strip().lower() for key in payload.keys()}
        if lowered & FORBIDDEN_WHATSAPP_FIELDS:
            return {"ok": False,
                    "message": "لا ترسل جلسة أو كوكيز أو كود إقران أو كلمة مرور للتطبيق"}
    data = _snapshot()
    data["whatsapp_personal"] = {"status": "not_linked", "updatedAt": _now(),
                                 "phoneHint": ""}
    _save(data)
    public = _whatsapp_personal(data)
    return {"ok": True, "cleared": True, "whatsappPersonal": public, **public}


def toggle_favorite(payload):
    data = _snapshot()
    key, error = _valid_key(payload, data)
    if error:
        return error
    favorites = _clean_key_list(data.get("platform_favorites"), data)
    wanted = payload.get("favorite")
    if wanted is not None and not isinstance(wanted, bool):
        return {"ok": False, "message": "favorite لازم تكون true أو false"}
    is_favorite = (key not in favorites) if wanted is None else wanted
    if is_favorite and key not in favorites:
        favorites.insert(0, key)
    if not is_favorite:
        favorites = [item for item in favorites if item != key]
    data["platform_favorites"] = favorites[:100]
    _save(data)
    return {"ok": True, "key": key, "favorite": is_favorite,
            "favorites": data["platform_favorites"],
            "recent": [row["key"] for row in _recent_entries(data)]}


def mark_recent(payload):
    data = _snapshot()
    key, error = _valid_key(payload, data)
    if error:
        return error
    entries = [{"key": key, "at": _now()}] + [
        row for row in _recent_entries(data) if row["key"] != key]
    data["platform_recent"] = entries[:12]
    _save(data)
    return {"ok": True, "key": key,
            "recent": [row["key"] for row in data["platform_recent"]],
            "recentEntries": data["platform_recent"],
            "favorites": _clean_key_list(data.get("platform_favorites"), data)}


def _accounts_by_platform(snapshot, profile=None):
    active = profile or snapshot.get("activeProfile") or "shared"
    grouped = {}
    accounts = snapshot.get("accounts")
    if not isinstance(accounts, dict):
        return grouped, active
    for account_key, creds in accounts.items():
        if not isinstance(account_key, str) or not isinstance(creds, dict):
            continue
        owner = _clean_text(creds.get("profile") or "shared", 80) or "shared"
        if active != "*" and owner != active:
            continue
        platform = account_key.split("#")[0].strip().lower()
        if not platform:
            continue
        handle = ""
        for field in ("handle", "name", "label", "channel", "user"):
            handle = _clean_text(creds.get(field) or "", 120)
            if handle:
                break
        grouped.setdefault(platform, []).append(
            {"key": account_key, "handle": handle, "profile": owner})
    return grouped, active


def _publisher_configured(snapshot, key, fields=None):
    publishers = snapshot.get("publishers")
    saved = publishers.get(key) if isinstance(publishers, dict) else None
    if not isinstance(saved, dict) or not saved:
        return False
    required = fields or PLUGIN_FIELDS.get(key) or ()
    if not required:
        return any(value not in (None, "", [], {}) for value in saved.values())
    return all(saved.get(field) not in (None, "", [], {}) for field in required)


def _custom_key(spec):
    raw = json.dumps(spec, sort_keys=True, ensure_ascii=False)
    return "custom_" + hashlib.sha1(raw.encode()).hexdigest()[:8]


def _custom_plugins(snapshot):
    found = {}
    raw_items = snapshot.get("custom_plugins")
    if not isinstance(raw_items, list):
        return found
    for spec in raw_items:
        if not isinstance(spec, dict):
            continue
        name = spec.get("name")
        kind = spec.get("kind", "api")
        if not isinstance(name, str) or not name.strip() or kind not in ("api", "share"):
            continue
        fields = []
        for field in spec.get("fields") or []:
            if isinstance(field, dict) and isinstance(field.get("name"), str):
                fields.append(field["name"])
        key = _custom_key(spec)
        found[key] = {"name": name.strip()[:40], "kind": kind,
                      "fields": tuple(fields[:6]),
                      "help": _clean_text(spec.get("help") or "", 300)}
    return found


def _group_for(key):
    if key in READ_ONLY_KEYS:
        return "read_only"
    if key == "custom_json" or key.startswith("custom_"):
        return "custom"
    if key in REGIONAL_KEYS:
        return "regional"
    if key in GLOBAL_KEYS:
        return "global"
    return "other"


def _default_capabilities(key, category):
    caps = ["manual"]
    if key in READ_KEYS:
        caps.insert(0, "read")
    if category == "فيديو":
        caps.extend(["video", "text"])
    elif category == "محتوى":
        caps.extend(["image", "text"])
    elif category == "تواصل":
        caps.extend(["text", "image"])
    elif category == "تخزين":
        caps.extend(["image", "video", "text"])
    else:
        caps.append("text")
    if key in {"twitch", "kick", "bigo live", "periscope", "clubhouse"}:
        caps.append("live")
    # إزالة التكرار مع الحفاظ على الترتيب.
    return list(dict.fromkeys(caps))


def _meta_for(key, category):
    if key in META:
        return dict(META[key])
    meta = {
        "capabilities": _default_capabilities(key, category),
        "authMethod": "catalog_manual",
        "authLabel": "فتح الموقع/التطبيق يدويًا",
        "cost": "حسب المنصة وخطة الحساب",
        "approval": "أي API رسمي يحتاج موافقة المنصة؛ غير منفذ هنا",
        "limits": "كتالوج فقط حاليًا؛ لا نشر تلقائي من التطبيق",
        "nextStep": "افتح المنصة يدويًا الآن؛ أي أتمتة تحتاج API رسميًا وموافقة أولًا",
    }
    if key in REGIONAL_KEYS:
        meta.update(REGIONAL_META)
        meta["capabilities"] = _default_capabilities(key, category)
    return meta


def _youtube_configured(snapshot):
    token = snapshot.get("youtube_upload_token")
    if isinstance(token, dict):
        return any(token.get(field) not in (None, "", [], {})
                   for field in ("access", "refresh"))
    return False


def _status_for(key, snapshot, account_linked, configured, enabled,
                whatsapp_state, custom_kind=""):
    if not enabled:
        return "disabled", False
    if key in READ_ONLY_KEYS:
        return ("read_only" if configured else "setup_required"), False
    if key == "custom_json":
        return "setup_required", False
    if custom_kind:
        if custom_kind == "share":
            return "manual", False
        return ("configured" if configured else "setup_required"), bool(configured)
    if key == "youtube":
        if _youtube_configured(snapshot):
            return ("connected" if account_linked else "configured"), True
        return "setup_required", False
    if key == "whatsapp":
        # حالة الجهاز المرتبط منفصلة في whatsappPersonal؛ النشر يفضل يدويًا.
        return "manual", False
    if key == "whatsapp business":
        return "setup_required", False
    if key in API_KEYS:
        if configured:
            return ("connected" if account_linked else "configured"), True
        return "setup_required", False
    if key in SHARE_KEYS:
        return "manual", False
    return "catalog", False


def _link_guide(auth_method, status, name):
    """دليل عربي خطوة بخطوة حسب نوع الربط — صادق مع حالة الكتالوج."""
    warn = "متبعتش كلمة سر/توكن/كود تحقق في الشات أبدًا."
    method = auth_method or "catalog_manual"
    if method == "whatsapp_web_linked_device":
        return {"type": "qr", "title": "جهاز مرتبط عبر WhatsApp Web الرسمي",
                "steps": ["افتح WhatsApp Web الرسمي داخل التطبيق.",
                          "من هاتفك: الأجهزة المرتبطة ← ربط جهاز.",
                          "امسح QR أو اكتب كود الإقران في هاتفك.",
                          "علّم الحالة «مربوط» بعد ظهور المحادثات."],
                "warning": "رقم الهاتف وحده لا يكفي، و" + warn}
    if "oauth" in method:
        return {"type": "oauth", "title": "موافقة OAuth رسمية — دخول خارجي",
                "steps": ["ابدأ الربط فيفتح الدخول الرسمي في متصفحك الخارجي.",
                          "سجّل ووافق بنفسك على أقل صلاحيات لازمة.",
                          "اختار الحساب/الصفحة/القناة لو اتطلب.",
                          "ارجع واضغط «اختبر» للتأكد الحي."],
                "warning": warn}
    if method in ("bot_token", "webhook", "app_password", "access_token",
                  "meta_token", "custom_json", "whatsapp_business_cloud_api"):
        return {"type": "token", "title": "بيانات ربط في نموذج آمن داخل التطبيق",
                "steps": ["جهّز البيانات من الإعدادات الرسمية لـ" + name + ".",
                          "الصقها في النموذج الآمن داخل التطبيق بس.",
                          "اضغط «اختبر» وراجع الصلاحيات لو فشل."],
                "warning": warn + " التوكن زي كلمة السر."}
    if method == "manual_share" or status == "manual":
        return {"type": "manual", "title": "مشاركة/نشر يدوي — مفيش API مربوط",
                "steps": ["جهّز المحتوى داخل التطبيق.",
                          "افتح صفحة النشر الرسمية.",
                          "راجع واضغط نشر بنفسك."],
                "warning": "ده مش نشر تلقائي."}
    return {"type": "catalog", "title": "كتالوج فقط — لسه مش مربوط",
            "steps": ["افتح الموقع/التطبيق الرسمي يدويًا دلوقتي.",
                      "أي أتمتة محتاجة API رسمي وموافقة وتنفيذ محوّل أولًا."],
            "warning": "متعتبرهاش مربوطة ولا تلقائية."}


def _item(row, snapshot, grouped, favorites, recent_keys, off, whatsapp_state,
          custom=None):
    key, en, ar, about, color, letters, category, site, login = row
    key = key.lower()
    custom = custom or {}
    meta = _meta_for(key, category)
    if custom:
        kind = custom.get("kind") or "api"
        meta = {
            "capabilities": (["share", "manual", "text"] if kind == "share"
                             else ["publish", "text"]),
            "authMethod": "custom_json", "authLabel": "وصفة JSON مخصصة",
            "cost": "حسب الخدمة الخارجية",
            "approval": "حسب الخدمة الخارجية؛ الوصفة لا تنفذ كودًا",
            "limits": custom.get("help") or "طلب نشر واحد معرف بـJSON",
            "nextStep": "ضع بيانات الوصفة واختبرها قبل الاعتماد عليها",
        }
    mine = grouped.get(key, [])
    fields = custom.get("fields") if custom else PLUGIN_FIELDS.get(key)
    configured = _publisher_configured(snapshot, key, fields)
    if key == "youtube":
        configured = _youtube_configured(snapshot)
    enabled = key not in off
    status, automatic = _status_for(
        key, snapshot, bool(mine), configured, enabled, whatsapp_state,
        custom.get("kind", "") if custom else "")
    if not enabled:
        automatic = False
    group = _group_for(key)
    capabilities = list(dict.fromkeys(meta.get("capabilities") or ["manual"]))
    plugin_kind = ("read" if key in READ_ONLY_KEYS else
                   "api" if key in API_KEYS or custom.get("kind") == "api" else
                   "share" if key in SHARE_KEYS or key == "youtube" or
                   custom.get("kind") == "share" else "catalog")
    return {
        "key": key, "name": en,
        "arabic": ARABIC_NAMES.get(key) or ar or en,
        "about": about, "color": color, "letters": letters,
        "category": category, "site": site, "login": login,
        "popular": key in platforms.POPULAR,
        "linked": bool(mine), "count": len(mine),
        "handles": [item.get("handle") or "" for item in mine],
        "keys": [item.get("key") for item in mine],
        "group": group, "groupLabel": GROUP_LABELS[group],
        "capabilities": capabilities,
        "capabilityBadges": [{"key": cap, "label": CAPABILITY_LABELS.get(cap, cap)}
                             for cap in capabilities],
        "authMethod": meta.get("authMethod") or "catalog_manual",
        "authLabel": meta.get("authLabel") or "يدوي",
        "cost": meta.get("cost") or "",
        "approval": meta.get("approval") or "",
        "limits": meta.get("limits") or "",
        "nextStep": meta.get("nextStep") or "",
        "linkGuide": _link_guide(meta.get("authMethod"), status,
                                 ARABIC_NAMES.get(key) or ar or en),
        "status": status, "statusLabel": STATUS_LABELS[status],
        "automaticPublish": bool(automatic),
        "configured": bool(configured), "enabled": bool(enabled),
        "pluginKind": plugin_kind,
        "publisherKey": key if (key in PLUGIN_FIELDS or key in SHARE_KEYS or
                                key == "youtube" or custom) else "",
        "favorite": key in favorites, "recent": key in recent_keys,
    }


def listing(payload=None):
    snapshot = _snapshot()
    profile = payload.get("profile") if isinstance(payload, dict) else None
    if profile is not None and not isinstance(profile, str):
        profile = None
    grouped, active_profile = _accounts_by_platform(snapshot, profile)
    favorites = _clean_key_list(snapshot.get("platform_favorites"), snapshot)
    recent_entries = _recent_entries(snapshot)
    recent_keys = [row["key"] for row in recent_entries]
    off = {str(item).strip().lower() for item in snapshot.get("plugin_off") or []
           if isinstance(item, str)}
    whatsapp_state = _whatsapp_personal(snapshot)

    items = [_item(row, snapshot, grouped, favorites, recent_keys, off,
                   whatsapp_state) for row in platforms.PLATFORMS]
    items.extend(_item(row, snapshot, grouped, favorites, recent_keys, off,
                       whatsapp_state) for row in EXTRA_ROWS)
    for key, custom in _custom_plugins(snapshot).items():
        row = (key, custom["name"], custom["name"],
               "إضافة JSON محفوظة في مساحة العمل", "#64748B", "{}",
               "مخصص", "", "")
        items.append(_item(row, snapshot, grouped, favorites, recent_keys, off,
                           whatsapp_state, custom=custom))

    groups = []
    for group in GROUP_ORDER:
        keys = [item["key"] for item in items if item["group"] == group]
        groups.append({"key": group, "title": GROUP_LABELS[group], "keys": keys,
                       "count": len(keys)})
    categories = [{"title": title, "keys": keys}
                  for title, keys in platforms.CATEGORIES]
    profiles = snapshot.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        profiles = [{"id": "shared", "name": "حساباتي"}]
    return {
        "ok": True, "items": items, "count": len(items),
        "categories": categories, "groups": groups,
        "popular": platforms.POPULAR, "profile": active_profile,
        "profiles": profiles,
        "linked": sum(1 for item in items if item["linked"]),
        "favorites": favorites, "recent": recent_keys,
        "recentEntries": recent_entries,
        "whatsappPersonal": whatsapp_state,
        "alerts": ([{"key": "whatsapp", "name": "واتساب الشخصي",
                     "state": whatsapp_state.get("status"),
                     "label": "انتهت جلسة واتساب — أعد الربط بـQR/كود إقران",
                     "severity": "danger", "action": "relink"}]
                   if whatsapp_state.get("status") == "expired" else []),
    }
