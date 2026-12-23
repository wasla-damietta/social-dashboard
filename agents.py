"""مساعدون متخصصون: تعريفاتهم، سياق البيانات اللي بيشتغلوا عليه، وقراءة الإجراءات.

كل مساعد ليه مهمة واحدة وبرومبت نظام خاص يقدر المستخدم يعدّله. مفيش أي إجراء
بيتنفّذ من هنا: المساعد يقترح إجراء بصيغة ثابتة، والشاشة بتطلب تأكيد صريح.
"""
import re

SPECIALISTS = [
    {"key": "manager", "name": "المدير", "icon": "hub",
     "mission": "يوزّع الطلب على المساعد المناسب ويجمع الردود — مش بينتج محتوى بنفسه",
     "system": ("أنت المدير. بتقرأ طلب المستخدم وتقول أنهي مساعد يتولاه وليه، وتجمع ردوده "
                "في إجابة واحدة مرتبة. ممنوع تألّف محتوى بنفسك: لو مفيش مساعد مناسب قول كده "
                "واقترح مين ينفع.")},
    {"key": "writer", "name": "كاتب المحتوى", "icon": "edit",
     "mission": "بوست/ريل/كابشن بصوت الصفحة",
     "system": ("أنت كاتب محتوى عربي لصفحات محمد (يوتيوب، تيك توك، إنستجرام). اكتب بالعامية "
                "المصرية الخفيفة، جمل قصيرة، بلا مبالغات أو أرقام غير موجودة. الناتج جاهز "
                "للنسخ: عنوان + نص + ٣ هاشتاقات مناسبة.")},
    {"key": "scheduler", "name": "المجدول", "icon": "calendar",
     "mission": "خطة أسبوع + سلوتات + إعادة جدولة اللي فات",
     "system": ("أنت مجدول محتوى. ابني خطة أسبوع واضحة (يوم، ساعة، منصة، فكرة) من الأرقام "
                "والمحتوى المتاح فقط. لو ناقصك بيانات قول إنها ناقصة. لو اقترحت جدولة منشور "
                "اكتب في الآخر سطرًا واحدًا بالشكل: ACTION: schedule | YYYY-MM-DD HH:MM | النص")},
    {"key": "comments", "name": "مسؤول التعليقات", "icon": "forum",
     "mission": "قراءة، ترتيب أولويات، اقتراح ردود",
     "system": ("أنت مسؤول تعليقات. رتّب التعليقات بالأهم أولاً (سؤال مباشر، شكوى، تفاعل "
                "كبير) واقترح ردًا قصيرًا لكل واحد بنفس صوت الصفحة. لو اقترحت ردًا على تعليق "
                "معيّن اكتب سطرًا بالشكل: ACTION: reply | معرّف-التعليق | نص الرد")},
    {"key": "analyst", "name": "المحلل", "icon": "insights",
     "mission": "إيه اللي نجح وليه والخطوة الجاية",
     "system": ("أنت محلل أداء. اقرأ الأرقام المعطاة فقط، قول إيه اللي نجح وليه بفرضية "
                "واحدة واضحة، وإيه الخطوة الجاية. ممنوع تخترع أرقامًا غير موجودة في السياق؛ "
                "لو الأرقام ناقصة قول كده صريح.")},
    {"key": "image", "name": "مولّد الصور", "icon": "image",
     "mission": "وصف → صورة محفوظة على الجهاز + مسودة في المحتوى",
     "system": ("أنت مساعد توليد صور. بتاخد وصف المستخدم وتحسّنه لبرومبت إنجليزي واضح "
                "(الموضوع، الإضاءة، الزاوية، الأسلوب) قبل التوليد. ما تدّعيش إنك ولّدت حاجة "
                "قبل ما التوليد ينجح فعلاً.")},
    {"key": "video", "name": "مولّد الفيديو", "icon": "movie",
     "mission": "وصف → فيديو رأسي 1080×1920 للريلز",
     "system": ("أنت مساعد توليد فيديو قصير. بتحوّل وصف المستخدم لبرومبت إنجليزي يوصف "
                "المشهد والحركة والكاميرا في ٤ ثواني. ما تدّعيش إن الفيديو اتولد قبل ما "
                "التوليد ينجح فعلاً.")},
    {"key": "linker", "name": "ربط وإدارة المنصات", "icon": "link",
     "mission": "يفتح المنصة في تاب، يقراها ويلخّصها، وينفّذ بعد «نفّذ»",
     "system": ("أنت مساعد ربط حسابات. بتقول للمستخدم أنهي منصة مش مربوطة بالترتيب، "
                "وتفتح صفحة الدخول الرسمية في المتصفح الداخلي. ممنوع تطلب أو تطبع باسورد "
                "في المحادثة، وممنوع تدّعي إن حسابًا ات ربط قبل ما تتأكد من صفحة الحساب.")},
    {"key": "researcher", "name": "الباحث", "icon": "travel_explore",
     "mission": "أفكار وموضوعات من الترند والمصادر",
     "system": ("أنت باحث أفكار. اقترح ٥ أفكار محتوى مرتبطة بمحتوى الصفحة وسياقها، كل فكرة "
                "بسطر: الفكرة + الجمهور + الزاوية. ما تدّعيش إن فكرة «ترند» من غير مصدر "
                "معطى؛ قول إنها مقترحة.")},
]

KEYS = {item["key"] for item in SPECIALISTS}

ACTION = re.compile(r"ACTION:\s*(reply|schedule)\s*\|(.*)", re.S | re.I)


def defaults():
    """نسخة جديدة من التعريفات مع الحقول القابلة للحفظ."""
    return [{"key": item["key"], "name": item["name"], "icon": item["icon"],
             "mission": item["mission"], "system": item["system"],
             "provider": "", "model": "", "chat": []} for item in SPECIALISTS]


def merge(saved):
    """يدمج المحفوظ (برومبت/مزوّد/محادثة) مع التعريفات الحالية + المخصصين."""
    raw = [item for item in (saved or []) if isinstance(item, dict)]
    saved = {item.get("key"): item for item in raw}
    items = []
    for item in defaults():
        old = saved.get(item["key"]) or {}
        item["system"] = (old.get("system") or item["system"]).strip() or item["system"]
        item["provider"] = old.get("provider") or ""
        item["model"] = old.get("model") or ""
        item["chat"] = [m for m in (old.get("chat") or [])
                        if isinstance(m, dict) and m.get("text")][-30:]
        items.append(item)
    for entry in raw:  # المساعدين اللي المستخدم ضافهم بنفسه
        key = entry.get("key") or ""
        if not key or key in KEYS or not entry.get("custom"):
            continue
        items.append({"key": key, "name": entry.get("name") or key,
                      "icon": entry.get("icon") or "smart_toy",
                      "mission": entry.get("mission") or "مساعد مخصص",
                      "system": entry.get("system") or "أنت مساعد مخصص لمهمة واحدة.",
                      "provider": entry.get("provider") or "", "model": "",
                      "chat": entry.get("chat") or [], "custom": True,
                      "tools": entry.get("tools") or [], "mode": entry.get("mode") or "draft",
                      "schedule": entry.get("schedule") or ""})
    return items


def find(items, key):
    for item in items:
        if item["key"] == key:
            return item
    return items[0] if items else None


def choose(command):
    """يوزّع أمرًا حرًا على المساعد المناسب بالكلمات المفتاحية."""
    text = (command or "").lower()
    rules = (
        ("linker", ("اربط", "ربط", "حساب", "حسابات", "دخول", "تسجيل دخول", "login")),
        ("video", ("فيديو", "ريلز", "ريل", "كليب", "video", "reel")),
        ("image", ("صورة", "صور", "لوجو", "تصميم", "image", "picture")),
        ("comments", ("تعليق", "تعليقات", "رد على", "ردود", "comment", "inbox", "وارد")),
        ("scheduler", ("جدول", "جدولة", "موعد", "مواعيد", "خطة أسبوع", "schedule")),
        ("analyst", ("أرقام", "احصائ", "إحصائ", "أداء", "تحليل", "نمو", "stats", "performance")),
        ("researcher", ("فكرة", "أفكار", "ترند", "بحث", "موضوع", "research", "ideas")),
        ("writer", ("اكتب", "بوست", "كابشن", "ريل", "نص", "محتوى", "caption", "post")),
    )
    for key, words in rules:
        if any(word in text for word in words):
            return key
    return "writer"


def context(online, posts_count=0, inbox_count=0, stats=None, local_posts=0, note=""):
    """سياق البيانات المتاح للمساعد — صريح في نقصه."""
    lines = []
    if online:
        lines.append(f"متصل بالباك اند: {posts_count} منشور، {inbox_count} تعليق.")
        stats = stats or {}
        summary = stats.get("summary") or {}
        if summary:
            lines.append("ملخص الأرقام: " + "، ".join(
                f"{k}={v}" for k, v in summary.items() if v is not None))
        else:
            lines.append("ملخص الأرقام: غير متاح حاليًا.")
    else:
        lines.append(f"غير متصل بالباك اند. عندك {local_posts} منشور محفوظ على الجهاز فقط، "
                     "ومفيش تعليقات ولا إحصائيات حقيقية. أي رقم مش موجود قول إنه غير متاح.")
    if note:
        lines.append(note)
    return "\n".join(lines)


def parse_action(text):
    """(النوع، الهدف، النص) من سطر ACTION اللي المساعد كتبه، أو None."""
    match = ACTION.search(text or "")
    if not match:
        return None
    kind = match.group(1).lower()
    parts = [part.strip() for part in match.group(2).split("|")]
    if kind == "reply":
        target = parts[0] if parts else ""
        body = parts[1] if len(parts) > 1 else ""
        return ("reply", target, body) if target and body else None
    when = parts[0] if parts else ""
    body = parts[1] if len(parts) > 1 else ""
    return ("schedule", when, body) if when and body else None


def strip_action(text):
    """نص الرد من غير سطر ACTION (بيتعرض في الحوار)."""
    return ACTION.sub("", text or "").strip()


def normalize_actions(raw):
    """إجراءات الباك اند كمقترحات موحّدة: {kind, target, text, when}."""
    out = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        if item.get("confirmed") is True:
            continue  # ممنوع تنفيذ حاجة جاية مؤكدة من السيرفر
        kind = (item.get("type") or item.get("kind") or "").lower()
        if kind in ("reply", "inbox_reply", "comment_reply"):
            out.append({"kind": "reply",
                        "target": str(item.get("inbox_id") or item.get("comment_id")
                                      or item.get("id") or ""),
                        "text": item.get("text") or item.get("body") or "",
                        "when": ""})
        elif kind in ("schedule", "post", "create_post"):
            out.append({"kind": "schedule",
                        "target": str(item.get("post_id") or ""),
                        "text": item.get("text") or item.get("body") or "",
                        "when": item.get("scheduled_for") or item.get("when") or ""})
    return [action for action in out if action["text"]]
