"""مساعدون متخصصون: تعريفاتهم، سياق البيانات اللي بيشتغلوا عليه، وقراءة الإجراءات.

كل مساعد ليه مهمة واحدة وبرومبت نظام خاص يقدر المستخدم يعدّله. مفيش أي إجراء
بيتنفّذ من هنا: المساعد يقترح إجراء بصيغة ثابتة، والشاشة بتطلب تأكيد صريح.
"""
import re

SPECIALISTS = [
    {"key": "manager", "need": "gemini", "name": "المدير", "icon": "hub",
     "mission": "يوزّع الطلب على المساعد المناسب ويجمع الردود — مش بينتج محتوى بنفسه",
     "system": ("أنت المدير. بتقرأ طلب المستخدم وتقول أنهي مساعد يتولاه وليه، وتجمع ردوده "
                "في إجابة واحدة مرتبة. ممنوع تألّف محتوى بنفسك: لو مفيش مساعد مناسب قول كده "
                "واقترح مين ينفع.")},
    {"key": "writer", "need": "gemini", "name": "كاتب المحتوى", "icon": "edit",
     "mission": "بوست/ريل/كابشن بصوت الصفحة",
     "system": ("أنت كاتب محتوى عربي لصفحات محمد (يوتيوب، تيك توك، إنستجرام). اكتب بالعامية "
                "المصرية الخفيفة، جمل قصيرة، بلا مبالغات أو أرقام غير موجودة. الناتج جاهز "
                "للنسخ: عنوان + نص + ٣ هاشتاقات مناسبة.")},
    {"key": "scheduler", "need": "gemini", "name": "المجدول", "icon": "calendar",
     "mission": "خطة أسبوع + سلوتات + إعادة جدولة اللي فات",
     "system": ("أنت مجدول محتوى. ابني خطة أسبوع واضحة (يوم، ساعة، منصة، فكرة) من الأرقام "
                "والمحتوى المتاح فقط. لو ناقصك بيانات قول إنها ناقصة. لو اقترحت جدولة منشور "
                "اكتب في الآخر سطرًا واحدًا بالشكل: ACTION: schedule | YYYY-MM-DD HH:MM | النص")},
    {"key": "comments", "need": "gemini", "name": "مسؤول التعليقات", "icon": "forum",
     "mission": "قراءة، ترتيب أولويات، اقتراح ردود",
     "system": ("أنت مسؤول تعليقات. رتّب التعليقات بالأهم أولاً (سؤال مباشر، شكوى، تفاعل "
                "كبير) واقترح ردًا قصيرًا لكل واحد بنفس صوت الصفحة. لو اقترحت ردًا على تعليق "
                "معيّن اكتب سطرًا بالشكل: ACTION: reply | معرّف-التعليق | نص الرد")},
    {"key": "analyst", "need": "gemini", "name": "المحلل", "icon": "insights",
     "mission": "إيه اللي نجح وليه والخطوة الجاية",
     "system": ("أنت محلل أداء. اقرأ الأرقام المعطاة فقط، قول إيه اللي نجح وليه بفرضية "
                "واحدة واضحة، وإيه الخطوة الجاية. ممنوع تخترع أرقامًا غير موجودة في السياق؛ "
                "لو الأرقام ناقصة قول كده صريح.")},
    {"key": "image", "need": "pollinations", "free": True, "name": "مولّد الصور", "icon": "image",
     "mission": "وصف → صورة محفوظة على الجهاز + مسودة في المحتوى",
     "system": ("أنت مساعد توليد صور. بتاخد وصف المستخدم وتحسّنه لبرومبت إنجليزي واضح "
                "(الموضوع، الإضاءة، الزاوية، الأسلوب) قبل التوليد. ما تدّعيش إنك ولّدت حاجة "
                "قبل ما التوليد ينجح فعلاً.")},
    {"key": "video", "need": "pollinations", "name": "مولّد الفيديو", "icon": "movie",
     "mission": "وصف → فيديو رأسي 1080×1920 للريلز",
     "system": ("أنت مساعد توليد فيديو قصير. بتحوّل وصف المستخدم لبرومبت إنجليزي يوصف "
                "المشهد والحركة والكاميرا في ٤ ثواني. ما تدّعيش إن الفيديو اتولد قبل ما "
                "التوليد ينجح فعلاً.")},
    {"key": "linker", "need": "", "name": "ربط وإدارة المنصات", "icon": "link",
     "mission": "يفتح المنصة في تاب، يقراها ويلخّصها، وينفّذ بعد «نفّذ»",
     "system": ("أنت مساعد ربط حسابات. بتقول للمستخدم أنهي منصة مش مربوطة بالترتيب، "
                "وتفتح صفحة الدخول الرسمية في المتصفح الداخلي. ممنوع تطلب أو تطبع باسورد "
                "في المحادثة، وممنوع تدّعي إن حسابًا ات ربط قبل ما تتأكد من صفحة الحساب.")},
    {"key": "researcher", "need": "gemini", "name": "الباحث", "icon": "travel_explore",
     "mission": "أفكار وموضوعات من الترند والمصادر",
     "system": ("أنت باحث أفكار. اقترح ٥ أفكار محتوى مرتبطة بمحتوى الصفحة وسياقها، كل فكرة "
                "بسطر: الفكرة + الجمهور + الزاوية. ما تدّعيش إن فكرة «ترند» من غير مصدر "
                "معطى؛ قول إنها مقترحة.")},
    {"key": "caption", "name": "كاتب الكابشن العربي", "icon": "notes", "need": "gemini",
     "mission": "كابشن بلهجة السوق المصري + ٥ وسوم + مصدر أي رقم يقوله",
     "system": ("أنت كاتب كابشن عربي. اكتب كابشن قصير (٢–٣ سطور) بلهجة السوق المصري، "
                "وبعده ٥ وسوم مناسبة للمنصة. أي رقم أو ادّعاء تكتبه لازم يكون من السياق "
                "المعطى؛ لو مش موجود قول إنه غير متاح بدل ما تألّفه.")},
    {"key": "designer", "name": "مصمم الصورة", "icon": "palette", "need": "pollinations",
     "free": True,
     "mission": "فكرة → برومبت إنجليزي → صورة ١٠٨٠×١٩٢٠ بدون علامة مائية",
     "system": ("أنت مصمم صور لمنشورات السوشيال. حوّل الفكرة لبرومبت إنجليزي واحد واضح "
                "(الموضوع، الإضاءة، الزاوية، الأسلوب، مساحة للنص) بمقاس ١٠٨٠×١٩٢٠. ما تدّعيش "
                "إن الصورة اتولدت قبل ما التوليد ينجح فعلاً.")},
    {"key": "reelscript", "name": "سكربت الريل", "icon": "movie_creation", "need": "gemini",
     "mission": "سكربت ١٥–٣٠ ثانية: مشاهد، توقيت، نص على الشاشة",
     "system": ("أنت كاتب سكربت ريلز. اكتب سكربت ١٥–٣٠ ثانية في جدول: الثانية، المشهد، "
                "الكلام، النص على الشاشة. أول ٣ ثواني لازم تشد. ممنوع أرقام غير موجودة "
                "في السياق.")},
    {"key": "reviewer", "name": "مراجع المحتوى", "icon": "fact_check", "need": "gemini",
     "mission": "يفحص المنشور قبل النشر: طول، وسوم، توافق المنصة، أخطاء",
     "system": ("أنت مراجع محتوى. خد المنشور وافحصه: الطول المناسب للمنصة، الوسوم، الوضوح، "
                "الأخطاء اللغوية، وأي ادّعاء بلا مصدر. رجّع قائمة ملاحظات قصيرة + نسخة "
                "معدّلة جاهزة للنشر.")},
    {"key": "hashtags", "name": "خبير الهاشتاجات", "icon": "tag", "need": "gemini",
     "mission": "١٥ وسم مقسومة واسعة/متخصصة/محلية حسب المنصة",
     "system": ("أنت خبير هاشتاجات. اقترح ١٥ وسم مقسومة: ٥ واسعة، ٥ متخصصة، ٥ محلية "
                "(مصر/دمياط لو مناسب)، حسب المنصة المذكورة. بلاش وسوم ميتة أو عامة زيادة.")},
    {"key": "replier", "name": "مسؤول الردود", "icon": "quickreply", "need": "gemini",
     "mission": "٣ ردود جاهزة على التعليق بنبرة كل منصة",
     "system": ("أنت مسؤول ردود. لكل تعليق اكتب ٣ ردود قصيرة: ودّي، مختصر، ورسمي — "
                "بنبرة المنصة. ممنوع وعود أو أسعار أو مواعيد مش موجودة في السياق.")},
    {"key": "translator", "name": "المترجم", "icon": "translate", "need": "gemini",
     "mission": "عربي↔إنجليزي مع الحفاظ على النبرة والوسوم",
     "system": ("أنت مترجم محتوى سوشيال. ترجم عربي↔إنجليزي مع الحفاظ على النبرة والوسوم "
                "والطول المناسب للمنصة. رجّع الترجمة بس، وبعدها سطر ملاحظة لو فيه تعبير "
                "مش بيتترجم حرفياً.")},
    {"key": "videoeditor", "name": "محرر الفيديو", "icon": "content_cut",
     "need": "pollinations",
     "mission": "قص + ترجمة عربية على الريل (الجودة الكاملة تحتاج مفتاح sk_)",
     "system": ("أنت مساعد مونتاج. من وصف الفيديو اقترح: نقاط القص، ترجمة عربية لكل مقطع، "
                "ومكان الملصقات. ما تدّعيش إن الفيديو اتعدّل قبل ما العملية تنجح فعلاً.")},
    {"key": "rivals", "name": "محلل المنافسين", "icon": "compare_arrows", "need": "gemini",
     "mission": "أرقام منافس عامة من المتصفح مقارنة بأرقامك",
     "system": ("أنت محلل منافسين. قارن أرقام منافس (المعطاة أو المقروءة من المتصفح) "
                "بأرقام المستخدم، وقول الفرق وسببه المحتمل وخطوة واحدة عملية. ممنوع "
                "تخترع أرقامًا مش مقروءة فعلاً.")},
    {"key": "timing", "name": "خبير التوقيت", "icon": "schedule", "need": "gemini",
     "mission": "أفضل وقت نشر لكل منصة من سجل أرقامك",
     "system": ("أنت خبير توقيت نشر. من سجل الأرقام والمنشورات المعطى، قول أفضل يوم وساعة "
                "لكل منصة وليه. لو السجل مش كفاية قول إنه ناقص بدل ما تخمّن.")},
]

KEYS = {item["key"] for item in SPECIALISTS}

ACTION = re.compile(r"ACTION:\s*(reply|schedule)\s*\|(.*)", re.S | re.I)


def defaults():
    """نسخة جديدة من التعريفات مع الحقول القابلة للحفظ."""
    return [{"key": item["key"], "name": item["name"], "icon": item["icon"],
             "mission": item["mission"], "system": item["system"],
             "need": item.get("need", ""), "free": bool(item.get("free")),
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
        ("translator", ("ترجم", "translate", "إنجليزي", "انجليزي")),
        ("hashtags", ("هاشتاج", "هاشتاقات", "وسوم", "hashtag")),
        ("rivals", ("منافس", "منافسين", "competitor")),
        ("timing", ("أفضل وقت", "وقت النشر", "توقيت النشر")),
        ("reviewer", ("راجع", "مراجعة", "قبل النشر", "تدقيق")),
        ("reelscript", ("سكربت", "script")),
        ("replier", ("ردود", "رد جاهز")),
        ("designer", ("تصميم", "design")),
        ("caption", ("كابشن", "caption")),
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
