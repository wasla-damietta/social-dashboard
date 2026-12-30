"""الدفعة الكبيرة v0.1.49: مساعد صوتي/أفاتار، اشتغل لوحدك، بحث صوتي،
استوديو بث وبودكاست وميكسر وبث متعدد — لأي مستخدم، بمساحة معزولة لكل مستخدم.

الصدق في الحدود: البث الفعلي للمنصات (RTMP) وضيوف WebRTC والتسجيل السحابي
محتاجين مفاتيح/خوادم من المستخدم؛ هنا بنحفظ الإعدادات ونعلّمها setup-required
ومش بندّعي إنها شغالة. مفاتيح البث بتتحفظ في ملف المستخدم (0600) ومش بترجع
للواجهة إلا مقنّعة.
"""
import json
import os
import re
import secrets
import time

from providers import store

STATE = "big_batch_state.json"

VOICES = [
    {"id": "eg-male", "name": "مصري — رجل", "dialect": "مصري", "lang": "ar-EG", "kind": "tts"},
    {"id": "eg-female", "name": "مصري — سيدة", "dialect": "مصري", "lang": "ar-EG", "kind": "tts"},
    {"id": "sa-male", "name": "خليجي — رجل", "dialect": "خليجي", "lang": "ar-SA", "kind": "tts"},
    {"id": "levant", "name": "شامي", "dialect": "شامي", "lang": "ar-LB", "kind": "tts"},
    {"id": "fusha", "name": "فصحى", "dialect": "فصحى", "lang": "ar", "kind": "tts"},
    {"id": "en", "name": "English", "dialect": "English", "lang": "en-US", "kind": "tts"},
]
MUSIC = [
    {"id": "calm-piano", "name": "بيانو هادي", "mood": "هادي", "license": "استيراد ملفك المرخّص", "kind": "import"},
    {"id": "birds", "name": "صوت عصافير وطبيعة", "mood": "طبيعة", "license": "استيراد ملفك المرخّص", "kind": "import"},
    {"id": "upbeat", "name": "إيقاع حماسي للريلز", "mood": "حماسي", "license": "استيراد ملفك المرخّص", "kind": "import"},
    {"id": "oud", "name": "عود شرقي", "mood": "شرقي", "license": "استيراد ملفك المرخّص", "kind": "import"},
]
PLATFORMS = ["facebook", "youtube", "tiktok", "twitch", "instagram", "x", "custom"]
EFFECTS = ["echo", "reverb", "robot", "deep", "chipmunk", "radio", "none"]


def _path():
    return os.path.join(store.workspace_folder(), STATE)


def _default():
    return {
        "assistant": {"enabled": True, "periodic": True, "intervalMin": 20,
                      "voiceId": "eg-male", "muted": False, "name": "مساعدك"},
        "autopilot": {"enabled": False, "rules": [], "reportTime": "09:00",
                      "activity": []},
        "mixer": {"channels": [
            {"id": "mic", "name": "المقدم", "gain": 0.9, "muted": False, "solo": False},
            {"id": "guest", "name": "الضيف", "gain": 0.8, "muted": False, "solo": False},
            {"id": "music", "name": "الموسيقى", "gain": 0.4, "muted": False, "solo": False},
            {"id": "fx", "name": "المؤثرات", "gain": 0.7, "muted": False, "solo": False},
        ], "effect": "none", "voiceChanger": "none"},
        "live": {"title": "", "scene": "camera", "greenScreen": False,
                 "captions": True, "translate": False, "overlay": "",
                 "poll": {"question": "", "options": []},
                 "targets": [], "guests": [], "clips": [], "recordings": []},
        "podcast": {"episodes": []},
        "cloud": {"provider": "", "status": "setup-required"},
    }


def _load():
    data = _default()
    try:
        with open(_path(), encoding="utf-8") as handle:
            saved = json.load(handle)
        if isinstance(saved, dict):
            for key, value in saved.items():
                if isinstance(value, dict) and isinstance(data.get(key), dict):
                    data[key].update(value)
                else:
                    data[key] = value
    except (OSError, ValueError):
        pass
    return data


def _save(data):
    target = _path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = "%s.tmp-%d-%s" % (target, os.getpid(), secrets.token_hex(4))
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, target)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass


def _clean(value, limit=200):
    return str(value or "").strip()[:limit]


def _public(data):
    out = json.loads(json.dumps(data, ensure_ascii=False))
    for target in out["live"].get("targets", []):
        key = target.pop("streamKey", "")
        target["streamKeyMasked"] = ("••••" + key[-4:]) if len(key) > 4 else ("••••" if key else "")
        target["status"] = "setup-required" if not (target.get("rtmpUrl") and key) else "ready-to-connect"
    out["voices"] = VOICES
    out["music"] = MUSIC
    out["platforms"] = PLATFORMS
    out["effects"] = EFFECTS
    out["limits"] = {
        "multistream": "البث الفعلي RTMP محتاج مفتاح بث من كل منصة وموصّل بث؛ الإعدادات بتتحفظ هنا والحالة معلنة بصراحة.",
        "guests": "ضيف عن بُعد محتاج خادم إشارات WebRTC؛ الرابط هنا كود دعوة، والضيف المحلي بكاميرا تانية شغال.",
        "cloud": "التسجيل السحابي محتاج ربط حساب تخزين؛ النسخ الاحتياطي المحلي شغال تصدير/استيراد.",
        "speech": "التعرف على الصوت حسب دعم الجهاز/المتصفح؛ الكتابة بديل دائم.",
    }
    return out


def state(payload=None):
    return {"ok": True, "state": _public(_load())}


def save_section(payload=None):
    payload = payload or {}
    section = _clean(payload.get("section"), 40)
    values = payload.get("values")
    if section not in _default() or not isinstance(values, dict):
        return {"ok": False, "message": "قسم غير معروف"}
    data = _load()
    if section == "live" and isinstance(values.get("targets"), list):
        old = {t.get("id"): t for t in data["live"].get("targets", [])}
        targets = []
        for item in values["targets"][:12]:
            if not isinstance(item, dict):
                continue
            platform = _clean(item.get("platform"), 30).lower()
            url = _clean(item.get("rtmpUrl"), 300)
            if platform not in PLATFORMS:
                continue
            if url and not re.match(r"^rtmps?://", url):
                return {"ok": False, "message": "رابط RTMP لازم يبدأ بـ rtmp:// أو rtmps://"}
            tid = _clean(item.get("id"), 40) or secrets.token_hex(6)
            key = _clean(item.get("streamKey"), 300) or (old.get(tid) or {}).get("streamKey", "")
            targets.append({"id": tid, "platform": platform, "rtmpUrl": url,
                            "streamKey": key, "enabled": bool(item.get("enabled", True))})
        values = dict(values, targets=targets)
    if section == "mixer" and isinstance(values.get("channels"), list):
        for ch in values["channels"]:
            if isinstance(ch, dict):
                try:
                    ch["gain"] = max(0.0, min(1.5, float(ch.get("gain", 0.8))))
                except (TypeError, ValueError):
                    ch["gain"] = 0.8
    data[section].update(values)
    _save(data)
    return {"ok": True, "state": _public(data)}


def autopilot_activity(payload=None):
    payload = payload or {}
    data = _load()
    entry = {"at": int(time.time()), "text": _clean(payload.get("text"), 300),
             "kind": _clean(payload.get("kind"), 40) or "info"}
    if not entry["text"]:
        return {"ok": False, "message": "نص فاضي"}
    data["autopilot"]["activity"] = ([entry] + data["autopilot"].get("activity", []))[:200]
    _save(data)
    return {"ok": True, "entry": entry}


def autopilot_report(payload=None):
    data = _load()
    auto = data["autopilot"]
    lines = ["تقرير «اشتغل لوحدك» — " + time.strftime("%Y-%m-%d %H:%M"),
             "الحالة: " + ("مفعّل" if auto.get("enabled") else "متوقف"),
             "القواعد المعتمدة: %d" % len(auto.get("rules") or [])]
    for rule in (auto.get("rules") or [])[:20]:
        lines.append("- قاعدة: " + _clean(rule.get("text") if isinstance(rule, dict) else rule, 200))
    lines.append("آخر نشاط:")
    for entry in (auto.get("activity") or [])[:20]:
        lines.append("- " + time.strftime("%H:%M", time.localtime(entry.get("at", 0)))
                     + " " + _clean(entry.get("text"), 200))
    if not auto.get("activity"):
        lines.append("- مفيش نشاط مسجل لسه.")
    return {"ok": True, "report": "\n".join(lines)}


def guest_invite(payload=None):
    payload = payload or {}
    data = _load()
    guest = {"id": secrets.token_hex(6), "name": _clean(payload.get("name"), 80) or "ضيف",
             "code": secrets.token_urlsafe(9), "createdAt": int(time.time()),
             "status": "setup-required"}
    data["live"]["guests"] = ([guest] + data["live"].get("guests", []))[:20]
    _save(data)
    return {"ok": True, "guest": guest,
            "message": "كود الدعوة جاهز؛ دخول الضيف عن بُعد محتاج خادم إشارات WebRTC يتربط."}


def add_clip(payload=None):
    payload = payload or {}
    data = _load()
    clip = {"id": secrets.token_hex(6), "title": _clean(payload.get("title"), 120) or "مقطع من البث",
            "atSec": max(0, int(payload.get("atSec") or 0)),
            "durationSec": max(5, min(180, int(payload.get("durationSec") or 30))),
            "createdAt": int(time.time()), "source": _clean(payload.get("source"), 40) or "manual"}
    data["live"]["clips"] = ([clip] + data["live"].get("clips", []))[:100]
    _save(data)
    return {"ok": True, "clip": clip}


def add_episode(payload=None):
    payload = payload or {}
    data = _load()
    episode = {"id": secrets.token_hex(6), "title": _clean(payload.get("title"), 160) or "حلقة بودكاست",
               "fileId": _clean(payload.get("fileId"), 80), "durationSec": int(payload.get("durationSec") or 0),
               "trimStart": int(payload.get("trimStart") or 0), "trimEnd": int(payload.get("trimEnd") or 0),
               "caption": _clean(payload.get("caption"), 500), "createdAt": int(time.time()),
               "status": "ready"}
    data["podcast"]["episodes"] = ([episode] + data["podcast"].get("episodes", []))[:100]
    _save(data)
    return {"ok": True, "episode": episode}


def voice_search(payload=None):
    payload = payload or {}
    query = _clean(payload.get("q"), 120).lower()
    if not query:
        return {"ok": False, "message": "قول أو اكتب بتدور على إيه"}
    results = []
    try:
        import templates_api
        for item in templates_api.listing().get("items", []):
            hay = (item.get("name", "") + " " + item.get("title", "") + " " + item.get("domain", "")).lower()
            if query in hay:
                results.append({"kind": "قالب", "title": item.get("name"), "section": "proStudio"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import pro_studio_api
        for item in pro_studio_api.listing().get("items", []):
            if query in str(item.get("name", "")).lower():
                results.append({"kind": "ملف استوديو", "title": item.get("name"), "section": "proStudio"})
    except Exception:  # noqa: BLE001
        pass
    data = _load()
    for episode in data["podcast"].get("episodes", []):
        if query in episode.get("title", "").lower():
            results.append({"kind": "حلقة بودكاست", "title": episode["title"], "section": "podcast"})
    for clip in data["live"].get("clips", []):
        if query in clip.get("title", "").lower():
            results.append({"kind": "مقطع بث", "title": clip["title"], "section": "liveStudio"})
    sections = [("بث", "liveStudio", "استوديو البث والميكسر"), ("ميكسر", "liveStudio", "الميكسر"),
                ("بودكاست", "podcast", "البودكاست والأصوات"), ("موسيقى", "podcast", "مكتبة الأصوات والموسيقى"),
                ("قالب", "proStudio", "الاستوديو والقوالب"), ("منصات", "linking", "ربط المنصات"),
                ("إعدادات", "settings", "الإعدادات"), ("رئيسية", "home", "الرئيسية")]
    for word, section, label in sections:
        if word in query:
            results.append({"kind": "قسم", "title": label, "section": section})
    return {"ok": True, "query": query, "items": results[:30],
            "message": "" if results else "مفيش نتائج مطابقة في قوالبك وملفاتك وحلقاتك."}


def parse_command(payload=None):
    """تحويل أمر صوتي/مكتوب بالمصري لفعل داخل التطبيق (من غير تنفيذ نشر حساس)."""
    text = _clean((payload or {}).get("text"), 300)
    low = text.lower()
    rules = [
        (("ابحث", "دوّر", "دور على", "فين"), "search"),
        (("بث", "لايف", "ميكسر", "العاب", "ألعاب"), "open-live"),
        (("بودكاست", "حلقة صوتية"), "open-podcast"),
        (("اشتغل لوحدك", "تقرير"), "autopilot"),
        (("انشر", "ريلز", "منشور"), "draft-post"),
        (("رد على التعليقات", "التعليقات"), "draft-replies"),
        (("اخبار", "أخبار", "جهز"), "draft-news"),
        (("قالب", "قوالب"), "open-templates"),
        (("اربط", "ربط"), "open-linking"),
    ]
    for words, action in rules:
        if any(word in low for word in words):
            return {"ok": True, "action": action, "text": text,
                    "reply": "حاضر، هجهزها لك دلوقتي."}
    return {"ok": True, "action": "chat", "text": text,
            "reply": "سمعتك، هبعتها لمدير Muse يشتغل عليها."}
