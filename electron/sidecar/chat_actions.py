"""الشات التنفيذي: يفهم طلب عربي وينفّذه على القطع الموجودة فعلًا.

مش بيعيد بناء حاجة: بينادي publish_assistant (فيسبوك) وtelegram_bot وyoutube_upload
وcontent_api. كل منصة بترجّع نتيجتها لوحدها، والتقرير بيقول فين نجح وفين محتاج ربط.
"""
import re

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


def execute(payload):
    """يرجّع {handled, kind, steps, report} — handled=False يعني يروح للشات العادي."""
    message = ((payload or {}).get("message") or "").strip()
    if not message:
        return {"ok": False, "handled": False}
    text = message.lower()
    platforms = _platforms(message)
    wants_publish = any(word in text for word in PUBLISH_WORDS)
    wants_numbers = any(word in text for word in NUMBERS_WORDS)
    wants_caption = any(word in text for word in CAPTION_WORDS)

    if wants_numbers and not wants_publish:
        steps = _numbers()
        kind = "numbers"
    elif wants_publish:
        targets = platforms or ["facebook"]
        steps = _publish(targets, payload or {})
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
             "instagram": "إنستجرام", "tiktok": "تيك توك", "x": "إكس"}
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
