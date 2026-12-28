"""تليجرام من التطبيق عبر Bot API — من غير تسجيل دخول ولا متصفح.

توكن البوت بيتخزن مشفّر على الجهاز (secure) ومش بيظهر في أي رد أو لوج.
يدعم: اختبار البوت (getMe)، قايمة القنوات اللي البوت فيها، النشر (نص/صورة/فيديو)
مع كابشن، وعدد أعضاء القناة للعدّاد.
"""
import os
import time

import httpx

import app_log
import secure
from providers import store

API = "https://api.telegram.org/bot%s/%s"

ERRORS = {
    401: "توكن البوت غلط أو اتلغى — اعمل واحد جديد من BotFather",
    400: "الطلب مش مفهوم — راجع معرّف القناة أو نوع الملف",
    403: "البوت مش عضو في القناة أو مش أدمن — ضيفه أدمن الأول",
    404: "القناة مش موجودة أو المعرّف غلط",
    409: "في تعارض في الاتصال — استنى شوية وجرّب تاني",
    429: "وصلت حد تليجرام — استنى شوية",
}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _bot():
    data = _snapshot()
    saved = secure.open_account(data.get("telegram_bot") or {})
    return {"token": (saved.get("token") or "").strip(), "chat": (saved.get("chat") or "").strip()}


def _store(token=None, chat=None):
    current = _bot()
    data = _snapshot()
    data["telegram_bot"] = secure.seal_account({
        "token": current["token"] if token is None else token,
        "chat": current["chat"] if chat is None else chat,
    })
    _save(data)


def _call(method, payload=None, token=""):
    token = token or _bot()["token"]
    if not token:
        raise ValueError("مفيش توكن بوت تليجرام محفوظ — حطه من كارت تليجرام")
    try:
        response = httpx.post(API % (token, method), json=payload or {}, timeout=45)
    except Exception:  # noqa: BLE001
        raise ValueError("تعذر الاتصال بتليجرام — راجع الإنترنت")
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = {}
    if response.status_code != 200 or not body.get("ok"):
        hint = ERRORS.get(response.status_code, "")
        message = body.get("description") or hint or "تليجرام رفض الطلب"
        raise ValueError(message + ((" · " + hint) if hint and hint not in message else ""))
    return body.get("result") or {}


def save(payload):
    payload = payload or {}
    token = (payload.get("token") or "").strip()
    chat = (payload.get("chat") or "").strip()
    if not token and not chat:
        return {"ok": False, "message": "اكتب توكن البوت أو معرّف القناة"}
    _store(token or None, chat if chat else None)
    app_log.log("telegram.save", hasToken=bool(token))
    return status()


PERSONAL_URL = "https://web.telegram.org/"
PERSONAL_STATUSES = ("not_linked", "waiting_login", "linked", "expired", "disconnected")


def status(_payload=None):
    saved = _bot()
    personal = _snapshot().get("telegram_personal") or {}
    return {"ok": True, "hasToken": bool(saved["token"]), "chat": saved["chat"],
            "personal": {"kind": "personal", "label": "تليجرام شخصي",
                         "status": personal.get("status") if personal.get("status") in PERSONAL_STATUSES else "not_linked",
                         "updatedAt": personal.get("updatedAt") or 0,
                         "url": PERSONAL_URL, "browser": "internal", "automatic": False,
                         "note": "Telegram Web الرسمي في المتصفح الداخلي بجلسة معزولة؛ تأكيد QR/كود منك، والتطبيق لا يقرأ الكود أو الجلسة. الإرسال مسودة/بموافقة."},
            "bot": {"kind": "bot", "label": "قنواتي بالبوت",
                    "status": "configured" if saved["token"] else "setup_required",
                    "hasToken": bool(saved["token"]), "chat": saved["chat"],
                    "automatic": False,
                    "note": "Bot API للقنوات/المجموعات؛ نشر ورد داخل قواعد معتمدة وحدود تليجرام."}}


def set_personal_status(payload):
    value = str((payload or {}).get("status") or "").strip()
    if value not in PERSONAL_STATUSES:
        return {"ok": False, "message": "حالة تليجرام الشخصي غير معروفة"}
    data = _snapshot()
    data["telegram_personal"] = {"status": value, "updatedAt": int(time.time())}
    _save(data)
    return status()


def clear_personal(_payload=None):
    data = _snapshot()
    data["telegram_personal"] = {"status": "disconnected", "updatedAt": int(time.time())}
    _save(data)
    result = status()
    result["clearBrowserSession"] = True
    return result


def test(_payload=None):
    """getMe — أسرع طريقة نتأكد إن التوكن سليم."""
    try:
        me = _call("getMe")
    except ValueError as error:
        return {"ok": False, "message": str(error)}
    app_log.log("telegram.test", ok=True)
    return {"ok": True, "bot": "@" + (me.get("username") or ""), "name": me.get("first_name") or ""}


def chats(_payload=None):
    """القنوات اللي البوت شافها من آخر التحديثات (تليجرام مش بيسمح بسرد القنوات)."""
    try:
        updates = _call("getUpdates", {"limit": 100, "allowed_updates": ["channel_post", "message"]})
    except ValueError as error:
        return {"ok": False, "message": str(error), "items": []}
    seen = {}
    for update in updates or []:
        for key in ("channel_post", "message"):
            chat = (update.get(key) or {}).get("chat") or {}
            if chat.get("id"):
                seen[str(chat["id"])] = chat.get("title") or chat.get("username") or str(chat["id"])
    return {"ok": True, "items": [{"id": k, "title": v} for k, v in seen.items()]}


def members(_payload=None):
    """عدد أعضاء القناة — بيتقرأ للعدّاد."""
    chat = _bot()["chat"]
    if not chat:
        return {"ok": False, "message": "مفيش قناة محددة — اختار القناة الأول"}
    try:
        count = _call("getChatMemberCount", {"chat_id": chat})
    except ValueError as error:
        return {"ok": False, "message": str(error)}
    return {"ok": True, "followers": int(count or 0), "handle": chat}


def post(payload):
    """نشر نص/صورة/فيديو على القناة المحددة."""
    payload = payload or {}
    saved = _bot()
    if not saved["token"]:
        return {"ok": False, "message": "مفيش توكن بوت تليجرام محفوظ — حطه من كارت تليجرام"}
    chat = (payload.get("chat") or saved["chat"] or "").strip()
    if not chat:
        return {"ok": False, "message": "مفيش قناة محددة — اختار القناة الأول"}
    caption = (payload.get("caption") or "").strip()[:1024]
    media = (payload.get("media") or "").strip()
    kind = (payload.get("kind") or "").strip().lower()
    if media and not os.path.isfile(media):
        return {"ok": False, "message": "الملف مش موجود على الجهاز"}
    try:
        if media and (kind == "video" or media.lower().endswith((".mp4", ".mov", ".mkv", ".webm"))):
            with open(media, "rb") as handle:
                token = _bot()["token"]
                response = httpx.post(API % (token, "sendVideo"),
                                      data={"chat_id": chat, "caption": caption},
                                      files={"video": handle}, timeout=180)
                result = response.json() if response.content else {}
            if not result.get("ok"):
                raise ValueError(result.get("description") or "تليجرام رفض الفيديو")
            sent = result.get("result") or {}
        elif media:
            with open(media, "rb") as handle:
                token = _bot()["token"]
                response = httpx.post(API % (token, "sendPhoto"),
                                      data={"chat_id": chat, "caption": caption},
                                      files={"photo": handle}, timeout=120)
                result = response.json() if response.content else {}
            if not result.get("ok"):
                raise ValueError(result.get("description") or "تليجرام رفض الصورة")
            sent = result.get("result") or {}
        else:
            sent = _call("sendMessage", {"chat_id": chat, "text": caption or "—",
                                         "disable_web_page_preview": True})
    except ValueError as error:
        return {"ok": False, "message": str(error)}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "message": str(error)[:160]}
    app_log.log("telegram.post", chat=chat)
    message_id = sent.get("message_id")
    link = ""
    if str(chat).startswith("@") and message_id:
        link = "https://t.me/%s/%s" % (str(chat).lstrip("@"), message_id)
    return {"ok": True, "messageId": message_id, "url": link}
