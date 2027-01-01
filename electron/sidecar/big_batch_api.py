"""الدفعة الكبيرة v0.1.49: مساعد صوتي/أفاتار، اشتغل لوحدك، بحث صوتي،
استوديو بث وبودكاست وميكسر وبث متعدد — لأي مستخدم، بمساحة معزولة لكل مستخدم.

البث الفعلي للمنصات (RTMP) شغال من v0.1.54: الواجهة تبعت ستريم البرنامج
لعملية Electron الرئيسية، وهي تشغّل ffmpeg وتبعت H.264/AAC لكل المنصات
المفعّلة. مفاتيح البث بتتحفظ في ملف المستخدم (0600)، ومش بترجع للواجهة
إلا مقنّعة؛ النسخة الكاملة بتتسلم للعملية الرئيسية بس عبر
broadcast_targets() ومن خلال الـ sidecar المصادَق عليه. ضيوف WebRTC
والتسجيل السحابي لسه محتاجين خوادم/حسابات من المستخدم.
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
STREAM_PLATFORMS = [
    {"id": "kick", "name": "كيك", "nameEn": "Kick", "color": "#53fc18",
     "rtmpUrl": "rtmps://fa723fc1b171.global-contribute.live-video.net",
     "keyHint": "من Kick ← Creator Dashboard ← Stream ← Stream Key",
     "steps": ["افتح Kick وسجّل دخولك", "روح Creator Dashboard ثم Stream",
               "انسخ Stream Key وحطه هنا (مش هيظهر بعد الحفظ)",
               "فعّل المنصة وجرّب اختبار الاتصال قبل البث"]},
    {"id": "twitch", "name": "تويتش", "nameEn": "Twitch", "color": "#9146ff",
     "rtmpUrl": "rtmp://live.twitch.tv/app",
     "keyHint": "من Twitch ← Creator Dashboard ← Settings ← Stream ← Primary Stream Key",
     "steps": ["افتح Twitch وسجّل دخولك", "Creator Dashboard ثم Settings ثم Stream",
               "انسخ Primary Stream Key وحطه هنا", "فعّل المنصة واختبر الاتصال"]},
    {"id": "youtube", "name": "يوتيوب", "nameEn": "YouTube Live", "color": "#ff0033",
     "rtmpUrl": "rtmp://a.rtmp.youtube.com/live2",
     "keyHint": "من YouTube Studio ← Go Live ← Stream settings ← Stream key",
     "steps": ["افتح YouTube Studio واضغط Go Live", "اختار Stream وانسخ Stream key",
               "حط المفتاح هنا وفعّل المنصة", "اختبر الاتصال ثم ابدأ من يوتيوب عند الجاهزية"]},
    {"id": "facebook", "name": "فيسبوك لايف", "nameEn": "Facebook Live", "color": "#1877f2",
     "rtmpUrl": "rtmps://live-api-s.facebook.com:443/rtmp/",
     "keyHint": "من Meta Business Suite ← Live ← Use stream key",
     "steps": ["افتح صفحتك واختار Live video", "اختار Use stream key وانسخ المفتاح",
               "حطه هنا وفعّل المنصة", "المفتاح بيتغير كل بث غالبًا — حدّثه قبل كل مرة"]},
    {"id": "tiktok", "name": "تيك توك لايف", "nameEn": "TikTok Live", "color": "#fe2c55",
     "rtmpUrl": "",
     "keyHint": "رابط ومفتاح RTMP بيظهروا من TikTok Live Center للحسابات المؤهلة",
     "steps": ["افتح TikTok Live Center من الكمبيوتر", "لو حسابك مؤهل هتلاقي Server URL وStream Key",
               "انسخ الاتنين هنا وفعّل المنصة", "لو مش ظاهرين فالحساب لسه مش مؤهل للبث الخارجي"]},
    {"id": "instagram", "name": "إنستجرام لايف", "nameEn": "Instagram Live", "color": "#e1306c",
     "rtmpUrl": "rtmps://live-upload.instagram.com:443/rtmp/",
     "keyHint": "من إنستجرام ← Live ← الإعدادات المتقدمة ← مفتاح البث (للحسابات المؤهلة)",
     "steps": ["افتح إنستجرام وابدأ تجهيز Live", "الإعدادات المتقدمة ثم انسخ مفتاح البث",
               "حطه هنا وفعّل المنصة", "المفتاح صالح لبث واحد غالبًا"]},
    {"id": "x", "name": "إكس لايف", "nameEn": "X Live", "color": "#e7e9ea",
     "rtmpUrl": "rtmp://va.pscp.tv:80/x",
     "keyHint": "من X ← Media Studio ← Producer ← مفتاح البث",
     "steps": ["افتح X Media Studio ثم Producer", "انسخ RTMP URL وStream Key",
               "حطهم هنا وفعّل المنصة", "اختبر الاتصال قبل البث"]},
    {"id": "rumble", "name": "رامبل", "nameEn": "Rumble", "color": "#85c742",
     "rtmpUrl": "rtmp://live.rumble.com/broadcast",
     "keyHint": "من Rumble ← Go Live ← RTMP Stream Key",
     "steps": ["افتح Rumble واضغط Go Live", "انسخ RTMP URL وStream Key",
               "حطهم هنا وفعّل المنصة", "اختبر الاتصال"]},
    {"id": "trovo", "name": "تروفو", "nameEn": "Trovo", "color": "#21b36c",
     "rtmpUrl": "rtmp://livepush.trovo.live/live/",
     "keyHint": "من Trovo ← Creator Dashboard ← Stream Key",
     "steps": ["افتح Trovo Creator Dashboard", "انسخ Stream Key وحطه هنا",
               "فعّل المنصة واختبر الاتصال"]},
    {"id": "custom", "name": "منصة أخرى (RTMP)", "nameEn": "Custom RTMP", "color": "#94a3b8",
     "rtmpUrl": "", "keyHint": "أي خدمة بث تدعم RTMP: انسخ رابط الخادم والمفتاح منها",
     "steps": ["انسخ RTMP Server URL من الخدمة", "انسخ Stream Key وحطه هنا",
               "فعّل واختبر الاتصال"]},
]
PLATFORMS = [p["id"] for p in STREAM_PLATFORMS]
EFFECTS = ["echo", "reverb", "robot", "deep", "chipmunk", "radio", "none"]
# أوضاع كارت الصوت (واجهة الميكسر): بوب/مذيع/كاريوكي/الصوت الأصلي
SOUND_MODES = ["", "pop", "mc", "ktv", "primal"]
MIXER_PRESETS = {
    "podcast": {"name": "بودكاست", "gains": {"mic": 0.95, "guest": 0.85, "music": 0.25, "game": 0.4, "system": 0.4, "fx": 0.5}, "effect": "none"},
    "live-game": {"name": "بث ألعاب", "gains": {"mic": 1.0, "guest": 0.8, "music": 0.3, "game": 0.85, "system": 0.5, "fx": 0.8}, "effect": "none"},
    "music-show": {"name": "برنامج موسيقي", "gains": {"mic": 0.8, "guest": 0.7, "music": 0.9, "game": 0.3, "system": 0.4, "fx": 0.6}, "effect": "reverb"},
    "radio": {"name": "راديو", "gains": {"mic": 1.0, "guest": 0.9, "music": 0.5, "game": 0.3, "system": 0.4, "fx": 0.7}, "effect": "radio"},
}


def _path():
    return os.path.join(store.workspace_folder(), STATE)


def _default():
    return {
        "assistant": {"enabled": True, "periodic": True, "intervalMin": 20,
                      "voiceId": "eg-male", "muted": False, "name": "مساعدك"},
        "autopilot": {"enabled": False, "rules": [], "reportTime": "09:00",
                      "activity": []},
        "mixer": {"channels": [
            {"id": "mic", "name": "المقدم", "gain": 0.9, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
            {"id": "guest", "name": "الضيف", "gain": 0.8, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
            {"id": "music", "name": "الموسيقى", "gain": 0.4, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
            {"id": "game", "name": "اللعبة", "gain": 0.7, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
            {"id": "system", "name": "صوت النظام", "gain": 0.6, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
            {"id": "fx", "name": "المؤثرات", "gain": 0.7, "muted": False, "solo": False,
             "pan": 0, "eq": {"bass": 0, "mid": 0, "treble": 0}},
        ], "effect": "none", "voiceChanger": "none", "master": 0.9, "preset": "",
         "noiseRemoval": True, "echoAmount": 0.35,
         "power": True, "mode": "", "ducking": False,
         "monitor": 0.9, "reverbAmount": 0.4},
        "live": {"title": "", "scene": "camera", "greenScreen": False,
                 "captions": True, "translate": False, "overlay": "",
                 "poll": {"question": "", "options": []},
                 "targets": [], "guests": [], "clips": [], "recordings": [],
                 "chat": [], "reactions": 0},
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
    have = {c.get("id") for c in data["mixer"].get("channels", []) if isinstance(c, dict)}
    for ch in _default()["mixer"]["channels"]:
        if ch["id"] not in have:
            data["mixer"]["channels"].append(ch)
    order = [c["id"] for c in _default()["mixer"]["channels"]]
    data["mixer"]["channels"].sort(key=lambda c: order.index(c.get("id")) if c.get("id") in order else 99)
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
    out["streamPlatforms"] = STREAM_PLATFORMS
    out["mixerPresets"] = MIXER_PRESETS
    out["effects"] = EFFECTS
    out["limits"] = {
        "multistream": "البث الفعلي RTMP شغال: فعّل منصة وحط مفتاحها وشغّل مصدر صورة، وزر بدء البث يبعت فعليًا عبر ffmpeg. التعليقات/المشاهدون جوه الاستوديو لسه محتاجين ربط حساب المنصة.",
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
            old_same = old.get(tid) or next(
                (t for t in data["live"].get("targets", []) if t.get("platform") == platform), {})
            key = _clean(item.get("streamKey"), 300) or old_same.get("streamKey", "")
            targets = [t for t in targets if t["platform"] != platform]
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
                try:
                    ch["pan"] = max(-1.0, min(1.0, float(ch.get("pan", 0))))
                except (TypeError, ValueError):
                    ch["pan"] = 0
                eq = ch.get("eq") if isinstance(ch.get("eq"), dict) else {}
                clean_eq = {}
                for band in ("bass", "mid", "treble"):
                    try:
                        clean_eq[band] = max(-12.0, min(12.0, float(eq.get(band, 0))))
                    except (TypeError, ValueError):
                        clean_eq[band] = 0
                ch["eq"] = clean_eq
        try:
            values["master"] = max(0.0, min(1.5, float(values.get("master", 0.9))))
        except (TypeError, ValueError):
            values["master"] = 0.9
        if values.get("preset") not in MIXER_PRESETS:
            values["preset"] = ""
        if values.get("effect") not in EFFECTS:
            values["effect"] = "none"
        if values.get("voiceChanger") not in EFFECTS:
            values["voiceChanger"] = "none"
        values["noiseRemoval"] = bool(values.get("noiseRemoval", True))
        try:
            values["echoAmount"] = max(0.0, min(1.0, float(values.get("echoAmount", 0.35))))
        except (TypeError, ValueError):
            values["echoAmount"] = 0.35
        values["power"] = bool(values.get("power", True))
        values["ducking"] = bool(values.get("ducking", False))
        if values.get("mode") not in SOUND_MODES:
            values["mode"] = ""
        try:
            values["monitor"] = max(0.0, min(1.5, float(values.get("monitor", 0.9))))
        except (TypeError, ValueError):
            values["monitor"] = 0.9
        try:
            values["reverbAmount"] = max(0.0, min(1.0, float(values.get("reverbAmount", 0.4))))
        except (TypeError, ValueError):
            values["reverbAmount"] = 0.4
    if section == "live" and isinstance(values.get("chat"), list):
        chat = []
        for item in values["chat"][-100:]:
            if isinstance(item, dict) and _clean(item.get("text"), 200):
                chat.append({"name": _clean(item.get("name"), 40) or "مشاهد",
                             "text": _clean(item.get("text"), 200),
                             "platform": _clean(item.get("platform"), 30),
                             "at": int(item.get("at") or time.time())})
        values = dict(values, chat=chat)
    if section == "live" and "reactions" in values:
        try:
            values["reactions"] = max(0, int(values.get("reactions") or 0))
        except (TypeError, ValueError):
            values["reactions"] = 0
    data[section].update(values)
    _save(data)
    return {"ok": True, "state": _public(data)}


def test_target(payload=None):
    """اختبار وصول لخادم RTMP (DNS + منفذ) — مش تحقق من صحة مفتاح البث."""
    import socket
    from urllib.parse import urlparse
    payload = payload or {}
    platform = _clean(payload.get("platform"), 30).lower()
    data = _load()
    saved = next((t for t in data["live"].get("targets", [])
                  if t.get("platform") == platform), {})
    url = _clean(payload.get("rtmpUrl"), 300) or saved.get("rtmpUrl", "")
    has_key = bool(_clean(payload.get("streamKey"), 300) or saved.get("streamKey"))
    if platform not in PLATFORMS:
        return {"ok": False, "status": "setup-required", "message": "منصة غير معروفة"}
    if not url or not re.match(r"^rtmps?://", url):
        return {"ok": False, "status": "setup-required",
                "message": "محتاج رابط خادم RTMP صحيح الأول (rtmp:// أو rtmps://)"}
    if not has_key:
        return {"ok": False, "status": "setup-required",
                "message": "الخادم موجود لكن مفتاح البث ناقص — حطه من إعدادات المنصة"}
    parsed = urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme == "rtmps" else 1935)
    try:
        with socket.create_connection((host, port), timeout=4):
            pass
    except OSError as exc:
        return {"ok": False, "status": "unreachable",
                "message": "مش قادر أوصل لخادم البث %s:%d (%s). راجع الرابط والنت." % (host, port, exc.__class__.__name__)}
    return {"ok": True, "status": "ready-to-connect",
            "message": "خادم البث بيرد على %s:%d والمفتاح محفوظ. صحة المفتاح نفسها بتتأكد عند بدء البث من المنصة." % (host, port)}


def broadcast_targets(payload=None):
    """أهداف البث المفعّلة بمفاتيحها الكاملة — للعملية الرئيسية بس.

    المسار ده مش متاح للواجهة: main بيمنع تمريره عبر sidecar:call العام،
    والطلب نفسه لازم يعدّي بتوكن الـ sidecar وجلسة المستخدم المحلية.
    المفاتيح هنا بتروح لذاكرة العملية الرئيسية عشان ffmpeg، ومش بتتكتب
    في لوج ولا بترجع للواجهة."""
    data = _load()
    targets = []
    for target in data["live"].get("targets", []):
        if not isinstance(target, dict) or not target.get("enabled"):
            continue
        targets.append({
            "platform": _clean(target.get("platform"), 30).lower(),
            "rtmpUrl": _clean(target.get("rtmpUrl"), 300),
            "streamKey": _clean(target.get("streamKey"), 300),
            "enabled": True,
        })
    return {"ok": True, "targets": targets,
            "configured": len(data["live"].get("targets", []))}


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
