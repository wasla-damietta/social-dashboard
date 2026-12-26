"""الشات التنفيذي: يفهم طلب عربي وينفّذه على القطع الموجودة فعلًا.

مش بيعيد بناء حاجة: بينادي publish_assistant (فيسبوك) وtelegram_bot وyoutube_upload
وcontent_api. كل منصة بترجّع نتيجتها لوحدها، والتقرير بيقول فين نجح وفين محتاج ربط.
وفيه كمان: الجدولة من نص الرسالة («انشر الساعة ٨»، «كل يوم ١١»، «بعد ساعة»)،
وإلغاء الجدولة، والإنذارات اللي بتظهر جوه الشات.
"""
import re
import time

import app_log
import content_api
import publish_assistant
import telegram_bot
import youtube_upload

PLATFORM_WORDS = {
    "facebook": ["فيسبوك", "فيس بوك", "facebook", "عجائب"],
    "telegram": ["تليجرام", "تلجرام", "telegram"],
    "youtube": ["يوتيوب", "youtube"],
    "instagram": ["انستجرام", "إنستجرام", "instagram"],
    "tiktok": ["تيك توك", "tiktok"],
    "x": ["إكس", "تويتر", "twitter", "x "],
}

PUBLISH_WORDS = ["انشر", "نشر", "بوست", "ارفع", "upload", "post"]
NUMBERS_WORDS = ["حدّث", "حدث", "أرقام", "ارقام", "متابعين", "الإحصائيات", "الاحصائيات", "numbers"]
CAPTION_WORDS = ["كابشن", "وصف", "caption", "اكتب"]
SCHEDULE_WORDS = ["جدول", "اجدول", "أجدول", "أجل", "اجل", "أجّل", "موعد", "بكرة", "بكره", "غدا", "غدًا"]
CANCEL_WORDS = ["الغي", "ألغي", "الغاء", "إلغاء", "امسح", "شيل"]

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
PM_WORDS = ["مساء", "مساءً", "بالليل", "الليل", "بعد الضهر", "بعد الظهر", "العصر", "pm"]
AM_WORDS = ["صباح", "صباحًا", "الصبح", "صبح", "am"]


def _label(ts):
    """وقت بالعربي: «٢٥ ديسمبر ٨:٠٠ م»."""
    lt = time.localtime(ts)
    hour12 = lt.tm_hour % 12 or 12
    suffix = "م" if lt.tm_hour >= 12 else "ص"
    return "%d %s %d:%02d %s" % (lt.tm_mday, AR_MONTHS[lt.tm_mon - 1], hour12, lt.tm_min, suffix)


def _today_at(hour, minute, now):
    lt = time.localtime(now)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hour, minute, 0, 0, 0, -1))


def _nearest_hour(hour, minute, now):
    """ساعة مبهمة (٨): أقرب وقت جاي بين صباحًا ومساءً."""
    if hour == 12:
        candidates = [12, 0]
    else:
        candidates = [hour, hour + 12]
    best = None
    for value in candidates:
        stamp = _today_at(value, minute, now)
        if stamp > now + 30 and (best is None or stamp < best[1]):
            best = (value, stamp)
    return best[0] if best else candidates[0]


def parse_when(text):
    """يقرأ الوقت من الرسالة. بيرجع {when, label, repeat} أو None."""
    raw = (text or "").translate(AR_DIGITS)
    low = raw.lower()
    now = time.time()
    repeat = "daily" if ("كل يوم" in raw or "يوميًا" in raw or "يوميا" in raw) else ""

    minutes = re.search(r"بعد\s*(\d{1,3})\s*(?:دقيقة|دقايق|دقائق|دقيقه|min)", low)
    if minutes:
        stamp = now + int(minutes.group(1)) * 60
        return {"when": int(stamp), "label": _label(stamp), "repeat": ""}
    if re.search(r"بعد\s*(?:نص|نصف)\s*ساعة", low):
        stamp = now + 30 * 60
        return {"when": int(stamp), "label": _label(stamp), "repeat": ""}
    if re.search(r"بعد\s*ساعتين", low):
        stamp = now + 2 * 3600
        return {"when": int(stamp), "label": _label(stamp), "repeat": ""}
    if re.search(r"بعد\s*ساعة", low):
        stamp = now + 3600
        return {"when": int(stamp), "label": _label(stamp), "repeat": ""}
    hours = re.search(r"بعد\s*(\d{1,2})\s*(?:ساعة|ساعات|ساعه|hour)", low)
    if hours:
        stamp = now + int(hours.group(1)) * 3600
        return {"when": int(stamp), "label": _label(stamp), "repeat": ""}

    hour = minute = None
    match = re.search(r"(\d{1,2}):(\d{2})", low)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
    else:
        match = re.search(r"(?:الساعة|الساعه)\s*(\d{1,2})", low)
        if match:
            hour, minute = int(match.group(1)), 0
        else:
            match = re.search(r"(\d{1,2})\s*(?:ص|م)(?:\s|$)", low)
            if match:
                hour, minute = int(match.group(1)), 0
            else:
                match = re.search(r"(\d{1,2})\s*(?:مساء|مساءً|صباح|صباحًا|بالليل|العصر|الظهر)(?:\s|$)", low)
                if match:
                    hour, minute = int(match.group(1)), 0
                elif repeat or re.search(r"(?:الساعة|الساعه|جدول|موعد)", low):
                    match = re.search(r"(?<![\d:٫.])(\d{1,2})(?![\d:٫.])", low)
                    if match:
                        hour, minute = int(match.group(1)), 0
    if hour is None or hour > 23 or (minute or 0) > 59:
        return None
    minute = minute or 0

    pm = any(word in low for word in PM_WORDS)
    am = any(word in low for word in AM_WORDS)
    if pm and not am:
        if hour < 12:
            hour += 12
    elif am and not pm:
        if hour == 12:
            hour = 0
    elif hour <= 12:
        hour = _nearest_hour(hour, minute, now)

    tomorrow = any(word in raw for word in ("بكرة", "بكره", "غدا", "غدًا"))
    lt = time.localtime(now)
    offset = 1 if tomorrow else 0
    target = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + offset,
                          hour, minute, 0, 0, 0, -1))
    if not offset and target <= now + 30:
        target += 86400
    label = _label(target) + (" (بكرة)" if offset else "")
    return {"when": int(target), "label": label, "repeat": repeat}


def _quoted(text):
    """الكابشن لو المستخدم كتبه بين «...» جوه الرسالة."""
    for pattern in (r"«([^»]{1,2000})»", r"\"([^\"]{1,2000})\""):
        match = re.search(pattern, text or "")
        if match:
            return match.group(1).strip()
    return ""


def _platforms(text):
    low = " " + text.lower() + " "
    found = []
    for key, words in PLATFORM_WORDS.items():
        if any(word.lower() in low for word in words):
            found.append(key)
    return found


def _linked_platforms():
    data = publish_assistant._snapshot()
    import secure
    accounts = secure.open_all(data.get("accounts") or {}) or {}
    linked = set()
    for key in accounts:
        linked.add((key or "").split("#")[0].strip().lower())
    if telegram_bot.status().get("hasToken"):
        linked.add("telegram")
    return linked


def _facebook_ready():
    creds = publish_assistant._creds()
    return bool(creds.get("token") and creds.get("page"))


def _schedule(payload, message, when_info):
    """يحفظ منشور مجدول (مسودة) من نص الشات."""
    caption = _quoted(message) or ((payload or {}).get("caption") or "").strip()
    media = ((payload or {}).get("media") or "").strip()
    if not caption and not media:
        return {"ok": True, "handled": True, "kind": "schedule", "steps": [],
                "report": "محتاج كابشن أو صورة مع الجدولة — اكتب الكابشن بين «...» في الرسالة نفسها، "
                          "أو ارفق صورة من «مساعد النشر» وبعدين اطلب الجدولة."}
    created = publish_assistant.create({"caption": caption, "media": media, "draft": True,
                                        "when": str(when_info["when"]),
                                        "repeat": when_info["repeat"],
                                        "captionSource": "chat"})
    if not created.get("ok"):
        return {"ok": True, "handled": True, "kind": "schedule", "steps": [],
                "report": "مش قادر أجدول: " + (created.get("message") or "سبب غير معروف")}
    row = created.get("item") or {}
    lines = ["⏰ اتجدول — " + when_info["label"] + (" · كل يوم" if when_info["repeat"] else "")]
    if not _facebook_ready():
        lines.append("⚠️ فيسبوك مش مربوط بتوكن صفحة — الجدولة محفوظة كمسودة، ولازم تربطه قبل الميعاد "
                     "وإلا مش هينشر (هيظهرلك إنذار).")
    lines.append("تلاقيه في «مساعد النشر ← الجدول»، وتقدر تلغيه من هناك أو بطلب «الغي الجدولة».")
    app_log.log("chat.schedule", post=row.get("id"), when=row.get("scheduled_at"))
    return {"ok": True, "handled": True, "kind": "schedule", "steps": [],
            "postId": row.get("id"), "scheduledAt": row.get("scheduled_at") or "",
            "report": "\n".join(lines)}


def _cancel():
    """يشيل كل اللي لسه متجدول ومتنشرش."""
    data = publish_assistant._snapshot()
    rows = publish_assistant._posts(data)
    keep, dropped = [], 0
    for row in rows:
        if row.get("status") in ("queued", "scheduled") and not row.get("post_id"):
            dropped += 1
            continue
        keep.append(row)
    if dropped:
        data["assistant_posts"] = keep
        publish_assistant._save(data)
    app_log.log("chat.schedule.cancel", dropped=dropped)
    if not dropped:
        return {"ok": True, "handled": True, "kind": "cancel", "steps": [],
                "report": "مفيش جدولة شغالة أشيلها."}
    return {"ok": True, "handled": True, "kind": "cancel", "steps": [],
            "report": "🗑️ شلت %d من الجدول. المنشور فعلًا مش بيتأثر." % dropped}


def _publish(targets, payload):
    caption = (payload.get("caption") or "").strip()
    media = (payload.get("media") or "").strip()
    linked = _linked_platforms()
    steps = []
    for platform in targets:
        if platform == "facebook":
            creds = publish_assistant._creds()
            if not creds["token"] or not creds["page"]:
                steps.append({"platform": "facebook", "status": "needCreds",
                              "message": "محتاج توكن صفحة ومعرّف صفحة — اربط فيسبوك من «الحسابات والمنصات»."})
                continue
            result = publish_assistant.publish({"caption": caption, "media": media, "confirm": True})
            steps.append({"platform": "facebook",
                          "status": "ok" if result.get("ok") else "failed",
                          "message": result.get("message") or "",
                          "url": (result.get("item") or {}).get("permalink") or ""})
        elif platform == "telegram":
            result = telegram_bot.post({"caption": caption, "media": media})
            steps.append({"platform": "telegram",
                          "status": "ok" if result.get("ok") else ("needCreds" if "توكن" in str(result.get("message")) or "قناة" in str(result.get("message")) else "failed"),
                          "message": result.get("message") or "", "url": result.get("url") or ""})
        elif platform == "youtube":
            if not youtube_upload.status().get("linked"):
                steps.append({"platform": "youtube", "status": "needCreds",
                              "message": "يوتيوب مش مربوط للرفع — من مساعد النشر اضغط «اربط يوتيوب للرفع»."})
                continue
            result = youtube_upload.upload({"media": media, "caption": caption, "privacy": "unlisted"})
            steps.append({"platform": "youtube",
                          "status": "ok" if result.get("ok") else "failed",
                          "message": result.get("message") or "", "url": result.get("url") or ""})
        else:
            steps.append({"platform": platform,
                          "status": "unsupported" if platform not in linked else "failed",
                          "message": "مفيش مسار نشر للمنصة دي من التطبيق لسه."})
    return steps


def _numbers():
    data = content_api.refresh({})
    steps = []
    for row in (data.get("results") or []):
        steps.append({"platform": (row.get("key") or "").split("#")[0],
                      "status": "ok" if row.get("ok") else "failed",
                      "message": row.get("message") or "",
                      "url": ""})
    return steps


def alerts(_payload=None):
    """إنذارات تظهر جوه الشات: فشل نشر، جدولة فاتت، أو منصة رافضة/توكن بايظ."""
    items = []
    rows = publish_assistant._posts(publish_assistant._snapshot())
    for row in reversed(rows[-60:]):
        if row.get("status") == "failed" and row.get("last_error"):
            items.append({"key": "fail:" + str(row.get("id")), "level": "bad",
                          "text": "آخر محاولة نشر فشلت: " + str(row.get("last_error")),
                          "hint": "من «مساعد النشر ← الجدول» تقدر تعيد المحاولة أو تلغي."})
            break
    now = time.time()
    for row in rows[-60:]:
        when = float(row.get("when") or 0)
        if row.get("status") == "scheduled" and when and not row.get("post_id") \
                and when < now - 15 * 60:
            items.append({"key": "miss:" + str(row.get("id")), "level": "warn",
                          "text": "جدولة فاتت (" + str(row.get("scheduled_at") or "") + ") ولسه ما اتنشرتش.",
                          "hint": "افتح «مساعد النشر ← الجدول»: شوف السبب، أعد المحاولة، أو الغيها."})
            break
    try:
        import auto_refresh
        pending = auto_refresh.take_changes({}).get("items") or []
        if pending:
            lines = []
            for item in pending[-4:]:
                sign = "+" if item["diff"] > 0 else ""
                lines.append(item["name"] + ": " + item["label"] + " " + sign + str(item["diff"])
                             + " (" + str(item["to"]) + ")")
            items.append({"key": "stats:" + str(int(pending[-1].get("to") or 0)) + ":" + str(len(pending)),
                          "level": "warn",
                          "text": "أرقام اتغيرت — " + " · ".join(lines),
                          "hint": "افتح «المحتوى والتقارير» تشوف التفاصيل."})
    except Exception:  # noqa: BLE001 - الإنذارات مش حرجة
        pass
    try:
        import providers.quota as gemini_quota
        state = gemini_quota.summary()
        last_error = state.get("lastError") or {}
        if last_error.get("kind") == "paid":
            items.append({"key": "quota:paid:" + state["day"], "level": "warn",
                          "text": "الموديل ده مدفوع — جرّب Gemini 3.1 Flash Lite Image (مجاني).",
                          "hint": "من «استوديو التوليد» اختار الموديل المجاني، أو سيبها تلقائي."})
        dead = [kind for kind in ("image", "audio") if state["exhausted"].get(kind)]
        if dead:
            items.append({"key": "quota:dead:" + state["day"], "level": "bad",
                          "text": "حصة جيمناي خلصت النهاردة (" + gemini_quota.line() + ") — "
                                  "التوليد شغال على Pollinations لحد بكرة.",
                          "hint": "لو عايز توليد بلا حدود، حط مفتاح مدفوع أو استنى تجديد الحصة."})
        else:
            for kind in ("image", "audio"):
                pct = state["percent"].get(kind)
                if pct is not None and pct >= 80:
                    items.append({"key": "quota:near:%s:%s" % (kind, state["day"]),
                                  "level": "warn",
                                  "text": "جيمناي قرب يخلص النهاردة (%s %d%%) — الباقي هيروح Pollinations."
                                          % (gemini_quota.LABELS[kind], pct),
                                  "hint": "العدّاد: " + gemini_quota.line()})
    except Exception:  # noqa: BLE001 - الإنذارات مش حرجة
        pass
    try:
        report = content_api.reports({})
        for row in report.get("rows") or []:
            if row.get("state") == "error" and row.get("error"):
                items.append({"key": "stat:" + str(row.get("key")), "level": "warn",
                              "text": (row.get("name") or row.get("platform")) + ": " + str(row.get("error")),
                              "hint": "افتح «الحسابات والمنصات» وحدّث بيانات المنصة."})
    except Exception:  # noqa: BLE001 - الإنذارات مش حرجة
        pass
    return {"ok": True, "items": items, "count": len(items)}


def execute(payload):
    """يرجّع {handled, kind, steps, report} — handled=False يعني يروح للشات العادي."""
    payload = payload or {}
    message = (payload.get("message") or "").strip()
    if not message:
        return {"ok": False, "handled": False}
    text = message.lower()
    platforms = _platforms(message)
    wants_publish = any(word in text for word in PUBLISH_WORDS)
    wants_numbers = any(word in text for word in NUMBERS_WORDS)
    wants_caption = any(word in text for word in CAPTION_WORDS)
    wants_schedule = any(word in message for word in SCHEDULE_WORDS)
    wants_cancel = any(word in message for word in CANCEL_WORDS) and \
        any(word in message for word in ("جدول", "الجدولة", "الجدول"))

    if wants_cancel:
        return _cancel()

    when_info = parse_when(message)
    if when_info and (wants_publish or wants_schedule):
        return _schedule(payload, message, when_info)

    if wants_numbers and not wants_publish:
        steps = _numbers()
        kind = "numbers"
    elif wants_publish:
        targets = platforms or ["facebook"]
        steps = _publish(targets, payload)
        kind = "publish"
    elif wants_caption:
        result = publish_assistant.caption({"media": (payload or {}).get("media") or "",
                                            "hint": message})
        if not result.get("ok"):
            return {"ok": True, "handled": True, "kind": "caption", "steps": [],
                    "report": "مش قادر أكتب الوصف: " + (result.get("message") or "مفيش مزوّد شغال")}
        return {"ok": True, "handled": True, "kind": "caption", "steps": [],
                "report": "الكابشن المقترح:\n" + result.get("caption", ""),
                "caption": result.get("caption", "")}
    else:
        return {"ok": True, "handled": False}

    names = {"facebook": "فيسبوك", "telegram": "تليجرام", "youtube": "يوتيوب",
             "instagram": "انستجرام", "tiktok": "تيك توك", "x": "إكس"}
    # أي منصة ناقصة بيانات → لينك آمن لمرة واحدة (مش سؤال في الشات)
    link = ""
    for step in steps:
        if step["status"] != "needCreds":
            continue
        try:
            import secure_link
            made = secure_link.start({"platform": step["platform"]})
            if made.get("ok"):
                link = made["url"]
                step["message"] = step["message"] + " — افتح اللينك الآمن وحط البيانات مرة واحدة."
                break
        except Exception:  # noqa: BLE001
            pass
    lines = []
    for step in steps:
        name = names.get(step["platform"], step["platform"])
        if step["status"] == "ok":
            lines.append("✅ " + name + " — " + (step.get("url") or "اتنفّذ"))
        elif step["status"] == "needCreds":
            lines.append("⚠️ " + name + " — " + step["message"])
        else:
            lines.append("❌ " + name + " — " + (step["message"] or "فشل"))
    app_log.log("chat.execute", kind=kind, steps=len(steps))
    return {"ok": True, "handled": True, "kind": kind, "steps": steps, "secureLink": link,
            "report": "\n".join(lines) if lines else "مفيش حاجة اتنفّذت"}
