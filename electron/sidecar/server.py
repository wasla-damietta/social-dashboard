"""المحرك المحلي (sidecar): HTTP على 127.0.0.1 ببورت عشوائي + توكن.

كل منطق بايثون هنا: المزوّدون، المفاتيح، الاختبار، والشات. واجهة الإلكترون
بتكلّمه عبر البورت والتوكن بس — مفيش منطق مكرر في الواجهة.
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

if getattr(sys, "frozen", False):  # نسخة PyInstaller: الموديولات متضمنة جواها
    ROOT = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from providers import PROVIDERS, TEXT  # noqa: E402
from providers import catalog, probe, provider_groups, store  # noqa: E402
from providers.base import clean_key, key_shape  # noqa: E402
import app_log  # noqa: E402
import files_api
import settings_api  # noqa: E402
import chats  # noqa: E402
import content_api  # noqa: E402
import publish_api  # noqa: E402
import studio_api  # noqa: E402
import gallery_api  # noqa: E402
import pro_studio_api  # noqa: E402
import templates_api  # noqa: E402
import big_batch_api  # noqa: E402
import link_api  # noqa: E402
import google_link  # noqa: E402
import publish_assistant  # noqa: E402
import chat_actions  # noqa: E402
import auto_refresh  # noqa: E402
import telegram_bot  # noqa: E402
import secure_link  # noqa: E402
import youtube_upload  # noqa: E402
import accounts_api  # noqa: E402
import tools_api  # noqa: E402
import plugins_api  # noqa: E402
import platforms_api  # noqa: E402
import orchestrator  # noqa: E402
import linking_api
import memory
import meta_api  # noqa: E402
import control_api  # noqa: E402
import local_auth  # noqa: E402
import facebook_link  # noqa: E402
import manager_registry  # noqa: E402
try:
    import connection_center  # noqa: E402
except Exception:  # noqa: BLE001 - coordinator integration fallback
    connection_center = None
import automation  # noqa: E402
import automation_runner  # noqa: E402
import messenger_api  # noqa: E402
import reply_automation  # noqa: E402
import modules_api  # noqa: E402
from providers import backup as backup_module  # noqa: E402

TOKEN = os.environ.get("SIDECAR_TOKEN") or ""
PORT = int(os.environ.get("SIDECAR_PORT") or 0)
NEED_KEY = "محتاج مفتاح — من «المزوّدين» اختار مزوّد وحط مفتاحه، أو اسألني عادي والشات هيجاوب مجاناً من Pollinations."


def keys():
    return store.load()


def save(keys_map):
    store.save(keys_map)


def picks():
    """الموديل المختار لكل مزوّد من شاشة المزوّدين (data.json → model_picks)."""
    data = store.load_snapshot()
    rows = data.get("model_picks") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in (rows or {}).items() if k and v}


def set_pick(payload):
    key = (payload.get("provider") or "").strip()
    model = (payload.get("model") or "").strip()
    provider = PROVIDERS.get(key)
    if not provider:
        return {"ok": False, "message": "المزوّد ده مش بيتنفّذ من هنا لسه"}
    ids = [item.id for item in provider.models]
    if model and model not in ids:
        return {"ok": False, "message": "الموديل مش موجود عند المزوّد ده"}
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    rows = data.get("model_picks") if isinstance(data.get("model_picks"), dict) else {}
    if model:
        rows[key] = model
    else:
        rows.pop(key, None)
    data["model_picks"] = rows
    store.save_snapshot(data)
    app_log.log("provider.model", provider=key, model=model)
    return {"ok": True, "picks": rows}


def provider_models(_payload=None):
    """موديلات كل مزوّد بيتنفّذ فعلاً، بأسعارها، والمختار منها."""
    chosen = picks()
    out = []
    for key, provider in PROVIDERS.items():
        rows = []
        for model in provider.models:
            rows.append({"id": model.id, "label": model.label, "kind": model.kind,
                         "cost": model.cost, "note": model.note,
                         "prices": getattr(model, "prices", None)})
        out.append({"key": key, "name": provider.name, "site": getattr(provider, "site", ""),
                    "picked": chosen.get(key) or "", "models": rows})
    return {"ok": True, "items": out}


def _catalog_map():
    return {row[0]: {"name": row[1], "kind": row[2], "badge": row[3],
                     "line": row[4], "site": row[5]} for row in catalog.CATALOG}


def _custom_providers():
    data = store.load_snapshot()
    rows = data.get("custom_providers") if isinstance(data, dict) else None
    return [row for row in (rows or []) if isinstance(row, dict) and row.get("key")]


def provider_payload():
    saved = keys()
    known = _catalog_map()
    out = []
    seen = set()
    for key, name, mark, color, site, kind, group in provider_groups.entries():
        info = known.get(key) or {}
        entries = saved.get(key) or []
        last = probe.LAST.get(key)
        out.append({
            "key": key, "name": name, "mark": mark, "color": color,
            "kind": info.get("kind") or "نص", "badge": info.get("badge") or "مفتاح",
            "line": info.get("line") or "", "site": info.get("site") or site,
            "group": group, "auth": kind,
            "ready": key in PROVIDERS, "testable": probe.supported(key),
            "keys": [{"label": e.get("label") or "مفتاح",
                      "shape": key_shape(key, e.get("key"))} for e in entries],
            "lastTest": ({"ok": last[0], "message": last[1]} if last else None),
        })
        seen.add(key)
    for row in _custom_providers():
        key = row.get("key")
        if key in seen:
            continue
        entries = saved.get(key) or []
        out.append({
            "key": key, "name": row.get("name") or key, "mark": (row.get("name") or key)[:2].upper(),
            "color": row.get("color") or "#2E7BFF", "kind": "نص", "badge": "متوافق",
            "line": row.get("base") or "", "site": row.get("base") or "",
            "group": provider_groups.GROUP_TITLES[provider_groups.COMPATIBLE],
            "auth": provider_groups.COMPATIBLE,
            "ready": key in PROVIDERS, "testable": probe.supported(key),
            "keys": [{"label": e.get("label") or "مفتاح",
                      "shape": key_shape(key, e.get("key"))} for e in entries],
            "lastTest": None,
        })
    return out


def add_compatible(payload):
    name = (payload.get("name") or "").strip()
    base = (payload.get("base") or "").strip()
    key_value = (payload.get("key") or "").strip()
    if not name or not base.startswith("https://"):
        return {"ok": False, "message": "اكتب اسم المزوّد ورابط https للـ API"}
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    rows = [row for row in (data.get("custom_providers") or []) if isinstance(row, dict)]
    key = "custom_" + "".join(ch for ch in name.lower() if ch.isalnum())[:20]
    rows = [row for row in rows if row.get("key") != key]
    kind = (payload.get("kind") or "text").strip() or "text"
    model = (payload.get("model") or "").strip()
    rows.append({"key": key, "name": name[:40], "base": base[:200],
                 "kind": kind, "model": model[:80]})
    data["custom_providers"] = rows
    store.save_snapshot(data)
    if key_value:
        saved = keys()
        saved.setdefault(key, []).append({"label": "مفتاح", "key": clean_key(key_value, key)[0]})
        save(saved)
    app_log.log("provider.addCompatible", provider=key)
    return {"ok": True, "key": key, "items": provider_payload()}


def drop_compatible(payload):
    key = (payload.get("key") or "").strip()
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    data["custom_providers"] = [row for row in (data.get("custom_providers") or [])
                                if isinstance(row, dict) and row.get("key") != key]
    store.save_snapshot(data)
    return {"ok": True, "items": provider_payload()}


def chat(payload):
    from providers.router import Router
    text = (payload.get("message") or "").strip()
    attachments, attach_context = pro_studio_api.attachment_context(payload.get("attachments"))
    chat_id = payload.get("chatId") or ""
    provider = (payload.get("provider") or "").strip()
    assistant_id = payload.get("assistantId") or ""
    system = (payload.get("system") or "").strip()
    history = []
    if chat_id:
        found = chats.get_chat({"id": chat_id})
        if found.get("ok"):
            stored = found["chat"]
            history = [(m.get("role", "user"), m.get("content", ""))
                       for m in stored.get("messages") or []]
            if not assistant_id:
                assistant_id = stored.get("assistant") or ""
    if not system:
        for item in chats.assistants()["items"]:
            if item.get("id") == assistant_id:
                system = item.get("system") or ""
                break
    if not system:
        system = "أنت مساعد مصري موجز وواضح."
    if not text and not attachments and not history:
        return {"ok": False, "message": "اكتب رسالة الأول"}
    display = text or "📎 مرفقات"
    turns = history + ([("user", display + attach_context)] if (text or attachments) else [])
    if chat_id and (text or attachments):
        chats.append(chat_id, "user", display,
                     {"attachments": attachments} if attachments else None)
    try:
        router = Router(PROVIDERS, keys(),
                        pinned=({"*": provider} if provider else None),
                        preferred=["gemini", "openai"],
                        free_text=True, picks=picks())
        result = router.text(system, turns)
        app_log.log("chat.reply", provider=result.provider.name, chars=len(result.value or ""))
        answer = {"ok": True, "reply": result.value, "provider": result.provider.name,
                  "model": result.model, "note": result.note, "cost": result.cost}
        if chat_id:
            answer["chat"] = chats.append(chat_id, "assistant", result.value,
                                          {"provider": result.provider.name, "model": result.model})
        return answer
    except Exception as error:  # noqa: BLE001 - السبب بيرجع للواجهة بالحرف
        message = str(error) or type(error).__name__
        app_log.log("chat.error", error=message[:160])
        return {"ok": False, "needKey": True, "message": message}


def models(_payload=None):
    items = []
    for provider in provider_payload():
        if not provider.get("ready"):
            continue
        has_key = bool(provider.get("keys"))
        items.append({"key": provider["key"], "name": provider["name"],
                      "hasKey": has_key, "free": provider.get("badge") == "مجاني"})
    return {"ok": True, "items": items, "auto": "تلقائي"}


def add_key(payload):
    provider = payload.get("provider") or ""
    value, problem = clean_key(payload.get("value") or "", provider)
    if problem:
        return {"ok": False, "message": problem}
    if not value:
        return {"ok": False, "message": "الصق المفتاح أولاً"}
    saved = keys()
    store.add(saved, provider, (payload.get("label") or "مفتاح").strip() or "مفتاح", value)
    save(saved)
    app_log.log("key.add", provider=provider, length=len(value))
    return {"ok": True, "shape": key_shape(provider, value)}


def drop_key(payload):
    saved = keys()
    store.remove(saved, payload.get("provider") or "", int(payload.get("index") or 0))
    save(saved)
    return {"ok": True}


def test_key(payload):
    provider = payload.get("provider") or ""
    entries = keys().get(provider) or []
    if not entries:
        return {"ok": False, "message": "مفيش مفتاح محفوظ للمزوّد ده"}
    creds = {"key": entries[-1].get("key") or ""}
    ok, message = probe.run(provider, creds)
    app_log.log("provider.test", provider=provider, ok=ok)
    return {"ok": ok, "message": message}



ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}
_REQUEST_LOCK = threading.RLock()
_RECOVERED_WORKSPACES = set()

# Minimum local role per route. Anything not listed defaults to editor for
# POST and viewer for GET, except explicitly sensitive prefixes below.
GET_ROLES = {
    "/settings": "editor", "/backups": "admin", "/diagnostics": "admin",
    "/providers": "editor", "/providers/models": "viewer", "/quota": "editor",
    "/google/status": "admin", "/facebook/status": "editor",
    "/facebook/pending": "admin", "/link/sessions": "editor",
    "/control": "editor", "/perms": "admin", "/files/list": "editor",
    "/files/read": "editor", "/meta/test": "admin",
    "/reports/changes": "editor", "/chat/alerts": "editor",
    "/automation": "viewer", "/automation/runs": "viewer",
    "/connections": "viewer", "/connections/discovery": "viewer",
}
POST_ROLES = {
    "/big-batch/broadcast-targets": "admin",
    "/keys": "admin", "/keys/delete": "admin", "/test": "admin",
    "/settings/downloadDir": "admin", "/backup/create": "admin",
    "/backup/restore": "admin", "/publishers/creds": "admin",
    "/publish/facebook/pages": "admin", "/gallery/clean": "admin",
    "/secure-link/start": "admin", "/secure-link/status": "admin",
    "/google/link/start": "admin", "/google/link/finish": "admin",
    "/google/link/stop": "admin", "/google/client": "admin",
    "/accounts/add": "admin", "/accounts/fields": "admin",
    "/accounts/delete": "admin", "/plugins/toggle": "admin",
    "/plugins/add": "admin", "/plugins/delete": "admin",
    "/plugins/disconnect": "admin", "/telegram/save": "admin",
    "/providers/add-compatible": "admin",
    "/providers/drop-compatible": "admin", "/linking-guide/export": "admin",
    "/meta/run": "admin", "/meta/creds": "admin", "/perms/set": "admin",
    "/facebook/app": "admin", "/facebook/start": "admin",
    "/facebook/pending": "admin", "/facebook/select-page": "admin",
    "/facebook/disconnect": "admin", "/facebook/stop": "admin",
    "/auth/users": "admin", "/auth/users/create": "admin",
    "/auth/users/update": "admin", "/auth/users/delete": "admin",
    "/auth/users/reset-password": "admin", "/auth/audit": "admin",
    "/connections/action": "admin", "/connections/discovery/validate": "editor",
    "/connections/discovery/install": "admin",
    "/connections/discovery/enable": "admin",
    "/automation/rules/save": "editor", "/automation/rules/approve": "admin",
    "/automation/rules/pause": "editor", "/automation/rules/resume": "admin",
    "/automation/rules/kill": "admin", "/automation/dry-run": "editor",
    "/automation/run": "editor", "/automation/approve": "admin",
    "/automation/reject": "admin", "/automation/retry": "editor",
    "/automation/skip": "editor",
    "/platforms/favorite": "viewer", "/platforms/recent": "viewer",
    "/platforms/whatsapp/status": "editor", "/platforms/whatsapp/clear": "editor",
    "/messenger/personal/status": "editor", "/messenger/personal/clear": "editor",
    "/messenger/page/conversations": "editor", "/messenger/page/messages": "editor",
    "/messenger/page/send": "editor",
    "/telegram/personal/status": "editor", "/telegram/personal/clear": "editor",
    "/backup/encrypted/create": "admin", "/backup/encrypted/restore": "admin",
}
PUBLIC_GET = {"/health", "/auth/status"}
PUBLIC_POST = {"/auth/status", "/auth/setup", "/auth/login", "/auth/personal"}


def _actor(user):
    return {"id": user.get("id") or "", "username": user.get("username") or "",
            "name": user.get("displayName") or "", "role": user.get("role") or "viewer",
            "profileId": user.get("profileId") or "shared",
            "legacyWorkspace": bool(user.get("legacyWorkspace"))}


def _forbidden(message="الدور الحالي ما يسمحش بالعملية دي"):
    return {"ok": False, "code": "forbidden", "message": message}


def _profile_locked(_payload=None):
    return _forbidden("البروفايل مربوط بالمستخدم المحلي الحالي؛ تبديل البروفايلات مقفول لحماية العزل")


def _stop_pending_links():
    for module in (facebook_link, google_link, youtube_upload, secure_link):
        try:
            module.stop({})
        except Exception:  # noqa: BLE001
            pass



def _connection_plan_result(intent, user, approved=False):
    result = dict(intent)
    result["isLinkingIntent"] = bool(intent.get("targetId") or intent.get("action") == "discover")
    result["reply"] = intent.get("warning") or intent.get("nextStep") or "جهّزت خطوة الربط."
    if intent.get("secretDetected"):
        result["isLinkingIntent"] = True
        return result
    if intent.get("action") == "discover" and not intent.get("targetId"):
        result["discovery"] = connection_center.discovery_catalog(actor=_actor(user))
        result["section"] = "hub"
        return result
    if not intent.get("targetId"):
        return result
    plan = connection_center.plan_connection(
        intent["targetId"], intent.get("action") or "connect",
        actor=_actor(user), approved=approved)
    result["plan"] = plan
    descriptor = plan.get("descriptor") or {}
    result["descriptor"] = descriptor
    if not plan.get("ok"):
        # ما نوعدش بتجهيز ربط ما اتجهزش: نقول السبب والخطوة اليدوية.
        result["reply"] = ((plan.get("message") or "مش قادر أجهّز الربط ده دلوقتي")
                           + " — جرّب من قسم «ربط المنصات» أو أعد تشغيل التطبيق، "
                             "ولو استمرت ابعتلي اسم المنصة بالظبط.")
        return result
    result["reply"] = plan.get("nextStep") or result["reply"]
    if plan.get("blockedReason") and not approved:
        result["reply"] = plan["blockedReason"] + " — " + (plan.get("steps") or [""])[0]
    # Explicit chat request by admin/owner is approval to open official consent,
    # not approval to save credentials/write/publish.
    if approved and descriptor.get("kind") == "endpoint_then_open_external" \
            and descriptor.get("endpoint") in ("/facebook/start", "/google/link/start",
                                               "/youtube/upload/start"):
        fn = {"/facebook/start": facebook_link.start,
              "/google/link/start": google_link.start,
              "/youtube/upload/start": youtube_upload.start}[descriptor["endpoint"]]
        started = fn({})
        result["started"] = {k: v for k, v in started.items() if k != "authUrl"}
        if started.get("ok") and started.get("authUrl"):
            valid = connection_center.validate_external_url(
                started["authUrl"], item_id=intent["targetId"], purpose="login")
            if valid.get("ok"):
                result["externalUrl"] = valid.get("url") or started["authUrl"]
                result["reply"] = ("هفتح الدخول/الموافقة في متصفحك الخارجي. كمّل بنفسك وارجع هنا؛ "
                                   "Muse هيتحقق ويكمل اختيار الحساب/الصفحة قبل ما يقول متصل.")
            else:
                result["reply"] = "رابط الدخول ما عدّاش تحقق الأمان، فما فتحتوش."
        elif started.get("message"):
            result["reply"] = started["message"]
    elif descriptor.get("kind") == "open_external" and descriptor.get("url"):
        valid = connection_center.validate_external_url(
            descriptor["url"], item_id=intent["targetId"], purpose="login")
        if valid.get("ok") and approved:
            result["externalUrl"] = valid.get("url") or descriptor["url"]
    elif descriptor.get("kind") == "secure_form":
        endpoint = descriptor.get("endpoint") or ""
        result["section"] = ("settings" if endpoint.startswith("/facebook") else
                             "providers" if endpoint == "/keys" else
                             "meta" if endpoint.startswith("/meta") else "plugins")
        result["reply"] = ("هفتح نموذج الربط الآمن جوه التطبيق. حط المفتاح/التوكن هناك بس، "
                           "مش في الشات، وبعدها Muse يختبر الاتصال.")
    elif descriptor.get("kind") == "open_internal" and descriptor.get("url"):
        result["internalUrl"] = descriptor["url"]
        result["section"] = "browser"
    return result


def _chat_with_actor(payload, user):
    text = str((payload or {}).get("message") or "")
    lowered = text.lower()
    special = None
    if ("واتساب" in text or "whatsapp" in lowered) and "business" not in lowered \
            and "أعمال" not in text and "اعمال" not in text:
        special = {"isLinkingIntent": True, "targetId": "whatsapp-personal",
                   "internalUrl": "https://web.whatsapp.com/", "section": "browser",
                   "reply": ("واتساب الشخصي بيتربط من WhatsApp Web الرسمي جوه المتصفح الداخلي "
                             "بجلسة معزولة لمستخدمك. رقم التليفون لوحده مش كفاية: هتأكد مرة "
                             "من موبايلك بـ QR أو كود ربط. ما تبعتش الكود في الشات. "
                             "الإرسال يدوي/بموافقتك، مش نشر تلقائي.")}
    elif ("تليجرام" in text or "telegram" in lowered) and "قنوات" not in text and "بوت" not in text:
        special = {"isLinkingIntent": True, "targetId": "telegram-personal",
                   "internalUrl": "https://web.telegram.org/", "section": "browser",
                   "reply": ("تليجرام الشخصي هيفتح على Telegram Web الرسمي جوه المتصفح الداخلي "
                             "بجلسة معزولة لمستخدمك. أكد QR/الكود بنفسك وما تبعتوش في الشات. "
                             "قنواتك بالبوت منفصلة وبتشتغل Bot API داخل قواعد معتمدة.")}
    elif "ماسنجر" in text or "messenger" in lowered:
        if "صفح" in text or "page" in lowered:
            st = messenger_api.status()
            special = {"isLinkingIntent": True, "targetId": "messenger-page",
                       "section": "meta", "status": st.get("page"),
                       "reply": ("ماسنجر الصفحات منفصل عن الشخصي وبيشتغل بتوكن الصفحة عبر Graph. "
                                 + ((st.get("page") or {}).get("nextStep") or
                                    "الصفحة مهيأة؛ القراءة والرد داخل قواعد ميتا وبموافقة للإرسال."))}
        else:
            special = {"isLinkingIntent": True, "targetId": "messenger-personal",
                       "internalUrl": "https://www.messenger.com/", "section": "browser",
                       "reply": ("ماسنجر الشخصي هيفتح على messenger.com الرسمي جوه المتصفح الداخلي "
                                 "بجلسة معزولة لمستخدمك. الدخول/2FA على صفحة ميتا بس، ومش بيتبعتوا "
                                 "في الشات. لو ميتا منعت الدخول المضمّن هنقولك ونعرض الخارجي للإدارة "
                                 "من غير تجاوز. الإرسال بموافقتك بعد المعاينة.")}
    if special:
        answer = {"ok": True, "reply": special["reply"], "provider": "Muse",
                  "model": "connection-center", "cost": None, "linking": special}
        chat_id = (payload or {}).get("chatId") or ""
        if chat_id:
            _att, _ctx = pro_studio_api.attachment_context((payload or {}).get("attachments"))
            chats.append(chat_id, "user", text or "📎 مرفقات",
                         {"attachments": _att} if _att else None)
            answer["chat"] = chats.append(chat_id, "assistant", special["reply"],
                                          {"provider": "Muse", "model": "connection-center"})
        return answer
    if connection_center is not None:
        try:
            intent = connection_center.parse_intent(text, _actor(user), check_status=True)
        except Exception:  # noqa: BLE001
            intent = None
        if intent and (intent.get("targetId") or intent.get("action") == "discover"
                       or intent.get("secretDetected")):
            approved = user.get("role") in ("admin", "owner") and                 intent.get("action") in ("connect", "reconnect")
            intent = _connection_plan_result(intent, user, approved=approved)
            reply = intent.get("reply") or intent.get("nextStep") or "جهّزت خطوة الربط."
            answer = {"ok": True, "reply": reply, "provider": "Muse",
                      "model": "connection-center", "cost": None,
                      "linking": intent}
            chat_id = (payload or {}).get("chatId") or ""
            if chat_id:
                _att, _ctx = pro_studio_api.attachment_context((payload or {}).get("attachments"))
                chats.append(chat_id, "user", text or "📎 مرفقات",
                             {"attachments": _att} if _att else None)
                answer["chat"] = chats.append(chat_id, "assistant", reply,
                                              {"provider": "Muse", "model": "connection-center"})
            return answer
    return chat(payload)



def _reply_send(payload, actor, token, system_auto=False):
    item_id = str((payload or {}).get("id") or "")
    queue = reply_automation.list_queue({"limit": 500}, actor=actor)
    item = next((row for row in queue.get("items") or []
                 if row.get("id") == item_id), None)
    if not item:
        return {"ok": False, "message": "عنصر الرد مش موجود"}
    if item.get("status") == "pending" and payload.get("approved"):
        approved = reply_automation.approve_item(
            {"id": item_id, "finalReply": payload.get("finalReply") or ""},
            actor=actor)
        if not approved.get("ok"):
            return approved
        item = approved.get("item") or item
    if item.get("status") != "approved":
        return {"ok": False, "message": "الرد مش معتمد للإرسال",
                "status": item.get("status")}
    if item.get("manualOnly"):
        return {"ok": False, "manualOnly": True,
                "message": "حساب شخصي: انسخ الرد وابعت يدوياً بعد المعاينة",
                "draft": item.get("finalReply") or item.get("proposedReply") or ""}
    text = item.get("finalReply") or item.get("proposedReply") or ""
    platform = (item.get("platform") or "").lower()
    try:
        if platform in ("facebook", "messenger", "messenger_page") and item.get("type") == "message":
            result = messenger_api.send(
                {"recipientId": item.get("accountId") or item.get("originalId"),
                 "message": text, "approved": True})
        elif platform in ("facebook", "facebook_page") and item.get("type") == "comment":
            result = meta_api.run({"tool": "fb_reply", "values": {
                "comment_id": item.get("originalId"), "message": text}})
        elif platform in ("telegram", "telegram_bot"):
            result = telegram_bot.post(
                {"chat": item.get("accountId") or item.get("pageId"),
                 "caption": text})
        else:
            return {"ok": False, "manualOnly": True,
                    "message": "مفيش محوّل إرسال آمن للمنصة دي؛ الرد مسودة يدوية",
                    "draft": text}
    except Exception as error:
        reply_automation.mark_failed(
            {"id": item_id, "unknownOutcome": True,
             "failure": str(error)[:160]}, actor=actor)
        return {"ok": False, "unknownOutcome": True,
                "message": "نتيجة الإرسال مش مؤكدة؛ اقرأ المنصة قبل أي إعادة"}
    if isinstance(result, dict) and result.get("ok"):
        external = str(result.get("id") or result.get("messageId") or
                       result.get("postId") or "")
        marked = reply_automation.mark_sent(
            {"id": item_id, "externalReplyId": external}, actor=actor)
        local_auth.record_audit(token, "reply_sent",
                                {"platform": platform, "auto": system_auto})
        return {"ok": True, "item": marked.get("item") or item,
                "externalReplyId": external}
    reply_automation.mark_failed(
        {"id": item_id, "failure": str((result or {}).get("message") or "")[:160]},
        actor=actor)
    return result if isinstance(result, dict) else {"ok": False, "message": "فشل الإرسال"}

class Handler(BaseHTTPRequestHandler):
    server_version = "SocialCounterSidecar/1.0"

    def log_message(self, *_args):  # noqa: A003 - نخفي لوج HTTP الافتراضي
        return

    def _send(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self):
        return bool(TOKEN) and self.headers.get("x-sidecar-token") == TOKEN

    def _session(self):
        return self.headers.get("x-local-session") or ""

    def _authenticate(self, path, method):
        """يرجع (user, error_response, status). يفعّل مساحة المستخدم."""
        public = path in (PUBLIC_GET if method == "GET" else PUBLIC_POST)
        token = self._session()
        user = local_auth.authenticate(token) if token else None
        if public:
            if user:
                local_auth.activate_workspace(user)
            elif path != "/health":
                # setup/login/status لا يرثوا مساحة مستخدم سابق.
                store.clear_workspace()
            return user, None, 200
        if not user:
            store.clear_workspace()
            return None, {"ok": False, "code": "unauthorized",
                          "message": "سجّل دخولك بحساب محلي الأول"}, 401
        local_auth.activate_workspace(user)
        if user["profileId"] not in _RECOVERED_WORKSPACES:
            _RECOVERED_WORKSPACES.add(user["profileId"])
            try:
                orchestrator.recover()
            except Exception as error:  # noqa: BLE001
                app_log.log("orchestrator.recover.error", error=str(error)[:120])
        roles = GET_ROLES if method == "GET" else POST_ROLES
        minimum = roles.get(path, "viewer" if method == "GET" else "editor")
        if method == "POST" and (path.startswith("/reply/") or path.startswith("/modules/")):
            fn = path.rsplit("/", 1)[-1]
            read_fns = {"status", "list_rules", "list_knowledge", "list_queue",
                        "list_inbox", "list_campaigns", "list_calendar",
                        "weekly_tasks", "best_time_suggestions",
                        "analytics_summary", "list_experiments",
                        "hook_title_suggestions", "list_brands", "check_text",
                        "list_media", "crop_presets", "list_alerts",
                        "list_leads", "costs_summary", "queue_status",
                        "list_jobs"}
            admin_fns = {"approve_rule", "delete_rule", "delete_knowledge",
                         "approve_item", "audit_log", "approve_brand",
                         "approve_experiment", "approve_lead_price",
                         "resolve_alert", "resolve_unknown_job",
                         "pause_queue", "resume_queue", "set_kill_switch",
                         "delete_item", "send"}
            minimum = ("viewer" if fn in read_fns else
                       "admin" if fn in admin_fns else "editor")
        if ROLE_RANK.get(user.get("role"), 0) < ROLE_RANK[minimum]:
            return user, _forbidden(), 403
        return user, None, 200

    def do_GET(self):  # noqa: N802
        if not self._allowed():
            return self._send({"ok": False, "message": "توكن غلط"}, 401)
        path = urlparse(self.path).path
        with _REQUEST_LOCK:
            user, error, code = self._authenticate(path, "GET")
            if error:
                return self._send(error, code)
            return self._send(self._get(path, user))

    def _get(self, path, user):
        if path == "/health":
            result = {"ok": True, "providers": len(PROVIDERS),
                      "authenticated": bool(user),
                      "setupRequired": local_auth.status(self._session()).get("setupRequired", False)}
            if user:
                result["keys"] = sum(len(v or []) for v in keys().values())
                result["user"] = user
            return result
        if path == "/auth/status":
            return local_auth.status(self._session())
        if path == "/auth/me":
            return local_auth.me(self._session())
        if path == "/auth/users":
            return local_auth.list_users(self._session())
        if path == "/auth/audit":
            query = parse_qs(urlparse(self.path).query)
            return local_auth.audit_log(self._session(), (query.get("limit") or [100])[0])
        if path == "/manager/registry":
            return manager_registry.status(_actor(user))
        if path == "/reply/status":
            return reply_automation.status({}, actor=_actor(user))
        if path == "/modules/status":
            return modules_api.status({}, actor=_actor(user))
        if path == "/facebook/status":
            return facebook_link.status({})
        if path == "/facebook/pending":
            return facebook_link.pending_status({})
        if path in ("/connections", "/connections/discovery"):
            if connection_center is None:
                return {"ok": True, "items": manager_registry.status(_actor(user)).get("items") or [],
                        "message": "مركز الربط المتقدم لسه بيتركب؛ السجل الحالي ظاهر"}
            if path.endswith("discovery"):
                return connection_center.discovery_catalog(actor=_actor(user))
            return connection_center.catalog(actor=_actor(user), include_internal=True)
        if path in ("/automation", "/automation/runs"):
            if automation is None:
                return {"ok": True, "rules": [], "runs": [], "message": "الأتمتة لسه بتتركب"}
            if path.endswith("runs"):
                return automation.list_runs({}, actor=_actor(user))
            result = automation.status({}, actor=_actor(user))
            result["rulesList"] = automation.list_rules({}, actor=_actor(user)).get("items") or []
            result["runsList"] = automation.list_runs({"limit": 50}, actor=_actor(user)).get("items") or []
            return result
        routes = {
            "/providers/models": provider_models,
            "/providers": lambda: {"ok": True, "items": provider_payload()},
            "/settings": settings_api.state,
            "/backups": settings_api.backups,
            "/diagnostics": settings_api.diagnostics,
            "/chats": chats.list_chats,
            "/assistants": chats.assistants,
            "/models": models,
            "/reports": content_api.reports,
            "/content": content_api.content,
            "/posts": publish_api.list_posts,
            "/publishers": publish_api.publishers,
            "/assistant/publish/status": publish_assistant.status,
            "/assistant/publish/history": publish_assistant.history,
            "/chat/alerts": chat_actions.alerts,
            "/telegram/status": telegram_bot.status,
            "/reports/auto": auto_refresh.status,
            "/reports/changes": auto_refresh.take_changes,
            "/google/status": google_link.status,
            "/link/sessions": link_api.listing,
            "/gallery": gallery_api.gallery,
            "/pro-studio": pro_studio_api.listing,
            "/pro-studio/presets": pro_studio_api.presets,
            "/pro-studio/templates": templates_api.listing,
            "/big-batch": big_batch_api.state,
            "/studio": studio_api.capabilities,
            "/accounts": lambda: accounts_api.list_accounts({"profile": user["profileId"]}),
            "/control": control_api.panel,
            "/memory": lambda: memory.search({"q": ""}),
            "/projects": memory.projects,
            "/perms": memory.perms,
            "/tasks": orchestrator.list_tasks,
            "/meta/test": meta_api.test,
            "/linking-guide": linking_api.listing,
            "/meta": meta_api.catalog,
            "/platforms": platforms_api.listing,
            "/messenger/status": messenger_api.status,
            "/tools": tools_api.tools,
            "/plugins": plugins_api.plugins,
        }
        if path == "/quota":
            try:
                import providers.quota as gemini_quota
                return dict(gemini_quota.summary(), ok=True)
            except Exception as error:  # noqa: BLE001
                return {"ok": False, "message": str(error)[:120]}
        if path in ("/files/list", "/files/read"):
            query = parse_qs(urlparse(self.path).query)
            fn = files_api.listing if path.endswith("list") else files_api.read
            return fn({"path": (query.get("path") or [""])[0]})
        handler = routes.get(path)
        if handler:
            return handler()
        return {"ok": False, "message": "مش موجود"}

    def do_POST(self):  # noqa: N802
        if not self._allowed():
            return self._send({"ok": False, "message": "توكن غلط"}, 401)
        length = int(self.headers.get("content-length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._send({"ok": False, "message": "JSON غلط"}, 400)
        if not isinstance(payload, dict):
            payload = {}
        path = urlparse(self.path).path
        with _REQUEST_LOCK:
            user, error, code = self._authenticate(path, "POST")
            if error:
                return self._send(error, code)
            result = self._post(path, payload, user)
            status = 404 if result.get("message") == "مش موجود" and not result.get("ok") else 200
            return self._send(result, status)

    def _post(self, path, payload, user):
        token = self._session()
        actor = _actor(user) if user else {}
        # Auth / local users
        if path == "/auth/status":
            return local_auth.status(token)
        if path == "/auth/setup":
            return local_auth.setup_owner(payload)
        if path == "/auth/login":
            return local_auth.login(payload)
        if path == "/auth/personal":
            return local_auth.personal_session()
        if path == "/auth/me":
            return local_auth.me(token)
        if path in ("/auth/logout", "/auth/lock"):
            _stop_pending_links()
            return local_auth.logout(token) if path.endswith("logout") else local_auth.lock(token)
        if path == "/auth/users":
            return local_auth.list_users(token)
        if path == "/auth/users/create":
            return local_auth.create_user(token, payload)
        if path == "/auth/users/update":
            return local_auth.update_user(token, payload)
        if path == "/auth/users/delete":
            return local_auth.delete_user(token, payload)
        if path == "/auth/users/reset-password":
            return local_auth.reset_password(token, payload)
        if path == "/auth/audit":
            return local_auth.audit_log(token, payload.get("limit") or 100)
        # Facebook Login (external browser consent; callback loopback)
        if path == "/facebook/status":
            return facebook_link.status(payload)
        if path == "/facebook/app":
            result = facebook_link.save_app(payload)
            if result.get("ok"):
                local_auth.record_audit(token, "facebook_app_saved", {})
            return result
        if path == "/facebook/start":
            result = facebook_link.start(payload)
            if result.get("ok"):
                result.update({"browserMode": "external_for_login",
                               "message": "هيتفتح دخول فيسبوك في متصفحك الخارجي للموافقة، وارجع هنا لاختيار الصفحة والتحقق."})
                local_auth.record_audit(token, "facebook_link_started", {})
            return result
        if path == "/facebook/pending":
            return facebook_link.pending_status(payload)
        if path == "/facebook/select-page":
            result = facebook_link.select_page(payload)
            if result.get("ok"):
                local_auth.record_audit(token, "facebook_page_connected",
                                        {"pageId": (result.get("connection") or {}).get("pageId") or ""})
            return result
        if path == "/facebook/disconnect":
            result = facebook_link.disconnect(payload)
            local_auth.record_audit(token, "facebook_disconnected", {})
            return result
        if path == "/facebook/stop":
            return facebook_link.stop(payload)
        if path == "/manager/registry":
            return manager_registry.status(actor)
        # Connection center / discovery
        if path.startswith("/connections"):
            if connection_center is None:
                return {"ok": False, "message": "مركز الربط المتقدم لسه بيتركب"}
            if path == "/connections":
                return connection_center.catalog(actor=actor, include_internal=True)
            if path == "/connections/discovery":
                return connection_center.discovery_catalog(
                    query=payload.get("query") or "", actor=actor)
            if path == "/connections/intent":
                intent = connection_center.parse_intent(
                    payload.get("message") or payload.get("text") or "", actor,
                    check_status=True)
                approved = bool(payload.get("approved")) and user.get("role") in ("admin", "owner")
                return _connection_plan_result(intent, user, approved=approved)
            if path == "/connections/plan":
                return connection_center.plan_connection(
                    payload.get("id") or payload.get("targetId") or "",
                    payload.get("action") or "connect", actor=actor,
                    approved=bool(payload.get("approved")))
            if path == "/connections/action":
                # Execute only the descriptor's existing endpoint after explicit
                # approval; credential payloads are never accepted here.
                plan = connection_center.plan_connection(
                    payload.get("id") or payload.get("targetId") or "",
                    payload.get("action") or "connect", actor=actor,
                    approved=bool(payload.get("approved")))
                descriptor = plan.get("descriptor") or {}
                if not plan.get("ok") or not payload.get("approved"):
                    return plan
                if descriptor.get("kind") == "endpoint_then_open_external":
                    intent = {"targetId": payload.get("id") or payload.get("targetId"),
                              "action": payload.get("action") or "connect",
                              "nextStep": plan.get("nextStep") or ""}
                    return _connection_plan_result(intent, user, approved=True)
                return plan
            if path == "/connections/discovery/validate":
                return connection_center.inspect_discovery_input(
                    payload.get("input") or payload.get("spec") or payload.get("url") or "",
                    actor=actor)
            if path == "/connections/discovery/install":
                result = connection_center.install_custom_plugin(
                    payload.get("spec") or payload.get("draft") or payload,
                    actor=actor, approved=bool(payload.get("approved")))
                if result.get("ok"):
                    local_auth.record_audit(token, "connection_install",
                                            {"target": result.get("pluginKey") or ""})
                return result
            if path == "/connections/discovery/enable":
                result = connection_center.set_custom_plugin_enabled(
                    payload.get("key") or payload.get("pluginKey") or "",
                    bool(payload.get("enabled", True)), actor=actor,
                    approved=bool(payload.get("approved")))
                if result.get("ok"):
                    local_auth.record_audit(token, "connection_enable",
                                            {"target": result.get("pluginKey") or ""})
                return result
            return {"ok": False, "message": "مش موجود"}
        # Automation policy/pipeline
        if path.startswith("/automation"):
            if automation is None:
                return {"ok": False, "message": "الأتمتة لسه بتتركب"}
            registry = manager_registry.status(actor)
            if path == "/automation":
                result = automation.status(payload, actor=actor)
                result["rulesList"] = automation.list_rules({}, actor=actor).get("items") or []
                result["runsList"] = automation.list_runs({"limit": 50}, actor=actor).get("items") or []
                return result
            if path == "/automation/runs":
                return automation.list_runs(payload, actor=actor)
            if path == "/automation/rules/save":
                # UI sends {rule:{...}}; existing id => update, else create draft
                raw = payload.get("rule") if isinstance(payload.get("rule"), dict) else payload
                if raw.get("id"):
                    result = automation.update_rule(payload, actor=actor)
                else:
                    result = automation.create_rule(payload, actor=actor)
            elif path == "/automation/rules/approve":
                result = automation.approve_rule(payload, actor=actor)
            elif path == "/automation/rules/pause":
                result = automation.pause_rule(payload, actor=actor)
            elif path == "/automation/rules/resume":
                result = automation.resume_rule(payload, actor=actor)
            elif path == "/automation/rules/kill":
                result = automation.kill_rule(payload, actor=actor)
            elif path == "/automation/evaluate":
                result = automation.evaluate_policy(payload, actor=actor, registry=registry)
            elif path == "/automation/dry-run":
                result = automation.dry_run(payload, actor=actor, registry=registry)
            elif path == "/automation/run":
                result = automation.create_run(payload, actor=actor, registry=registry)
                run = result.get("item") or {}
                if result.get("ok") and run.get("status") == "queued" and not payload.get("queueOnly"):
                    executed = automation_runner.execute_run(run.get("id"), actor)
                    result = {**result, "execution": executed,
                              "item": executed.get("item") or run,
                              "message": executed.get("message") or result.get("message")}
            elif path == "/automation/approve":
                result = automation.approve_run(payload, actor=actor, registry=registry)
                run = result.get("item") or {}
                if result.get("ok") and run.get("status") == "queued":
                    executed = automation_runner.execute_run(run.get("id"), actor)
                    result = {**result, "execution": executed,
                              "item": executed.get("item") or run,
                              "message": executed.get("message") or result.get("message")}
            elif path == "/automation/reject":
                result = automation.reject_run(payload, actor=actor)
            elif path == "/automation/retry":
                result = automation.retry_run(payload, actor=actor, registry=registry)
                run = result.get("item") or {}
                if result.get("ok") and run.get("status") == "queued":
                    executed = automation_runner.execute_run(run.get("id"), actor)
                    result = {**result, "execution": executed,
                              "item": executed.get("item") or run}
            elif path == "/automation/skip":
                result = automation.skip_run(payload, actor=actor)
            else:
                return {"ok": False, "message": "مش موجود"}
            if isinstance(result, dict) and result.get("ok"):
                local_auth.record_audit(token, "automation_" + path.rsplit("/", 1)[-1],
                                        {"ruleId": str(payload.get("ruleId") or payload.get("id") or "")[:80]})
            return result
        # Manager tasks with actor + audit
        if path == "/orchestrate":
            return orchestrator.start(payload, actor=actor)
        if path == "/tasks/approve":
            result = orchestrator.approve_step(payload, actor=actor)
            if result.get("ok"):
                local_auth.record_audit(token, "task_step_approved",
                                        {"taskId": str(payload.get("id") or payload.get("taskId") or "")})
            return result
        if path == "/tasks/reject":
            result = orchestrator.reject_step(payload, actor=actor)
            if result.get("ok"):
                local_auth.record_audit(token, "task_step_rejected",
                                        {"taskId": str(payload.get("id") or payload.get("taskId") or "")})
            return result
        if path == "/tasks/stop":
            return orchestrator.stop(payload, actor=actor)
        if path == "/tasks/resume":
            return orchestrator.resume(payload, actor=actor)
        if path == "/chat":
            return _chat_with_actor(payload, user)
        # Force current local profile on account routes.
        if path in ("/accounts/list", "/accounts/add"):
            payload = dict(payload)
            payload["profile"] = user["profileId"]
        if path.startswith("/reply/") or path.startswith("/modules/"):
            fn = path.rsplit("/", 1)[-1]
            if path == "/reply/send":
                return _reply_send(payload, actor, token)
            if path.startswith("/reply/"):
                handler = getattr(reply_automation, fn, None)
                if handler is None or fn.startswith("_"):
                    return {"ok": False, "message": "مش موجود"}
                result = handler(payload, actor=actor)
                if fn == "propose" and result.get("ok") and \
                        (result.get("item") or {}).get("decision") == "auto_allowed":
                    sent = _reply_send({"id": result["item"]["id"]}, actor, token,
                                       system_auto=True)
                    result = {**result, "execution": sent}
            else:
                result = modules_api.dispatch(fn, payload, actor=actor)
            if isinstance(result, dict) and result.get("ok"):
                local_auth.record_audit(
                    token, path.strip("/").replace("/", "_"),
                    {"id": str(payload.get("id") or "")[:80]})
            return result
        if path == "/backup/encrypted/create":
            result = backup_module.create_encrypted(
                payload.get("password") or "",
                confirm_sensitive=bool(payload.get("confirmSensitive")))
            if result.get("ok"):
                local_auth.record_audit(token, "backup_encrypted_create", {})
            return result
        if path == "/backup/encrypted/restore":
            result = backup_module.restore_encrypted(
                payload.get("path") or "", payload.get("password") or "",
                confirm_sensitive=bool(payload.get("confirmSensitive")))
            if result.get("ok"):
                local_auth.record_audit(token, "backup_encrypted_restore", {})
            return result
        routes = {"/keys": add_key, "/keys/delete": drop_key,
                  "/test": test_key,
                  "/settings/downloadDir": settings_api.set_download_dir,
                  "/settings/profile": _profile_locked,
                  "/settings/profile/add": _profile_locked,
                  "/backup/create": settings_api.create_backup,
                  "/backup/restore": settings_api.restore_backup,
                  "/chats/new": chats.new_chat,
                  "/chats/get": chats.get_chat,
                  "/chats/delete": chats.delete_chat,
                  "/chats/rename": chats.rename_chat,
                  "/assistants/set": chats.set_assistant,
                  "/assistants/add": chats.add_assistant,
                  "/assistants/delete": chats.drop_assistant,
                  "/assistants/update": chats.update_assistant,
                  "/reports/refresh": content_api.refresh,
                  "/content/delete": content_api.delete_item,
                  "/reports/income": content_api.set_income,
                  "/posts/save": publish_api.save_post,
                  "/posts/delete": publish_api.delete_post,
                  "/publishers/creds": publish_api.save_creds,
                  "/publish": publish_api.publish,
                  "/publish/facebook/pages": publish_api.facebook_pages,
                  "/gallery/clean": gallery_api.clean,
                  "/pro-studio/import": pro_studio_api.import_file,
                  "/pro-studio/update": pro_studio_api.update,
                  "/pro-studio/delete": pro_studio_api.delete,
                  "/pro-studio/logo": pro_studio_api.save_logo,
                  "/pro-studio/templates/favorite": templates_api.toggle_favorite,
                  "/pro-studio/templates/propose": templates_api.propose,
                  "/pro-studio/templates/decide": templates_api.decide_proposal,
                  "/pro-studio/templates/suggest": templates_api.generate_suggestions,
                  "/big-batch/save": big_batch_api.save_section,
                  "/big-batch/search": big_batch_api.voice_search,
                  "/big-batch/command": big_batch_api.parse_command,
                  "/big-batch/autopilot/activity": big_batch_api.autopilot_activity,
                  "/big-batch/autopilot/report": big_batch_api.autopilot_report,
                  "/big-batch/guest": big_batch_api.guest_invite,
                  "/big-batch/clip": big_batch_api.add_clip,
                  "/big-batch/episode": big_batch_api.add_episode,
                  "/big-batch/test-target": big_batch_api.test_target,
                  # مفاتيح كاملة للعملية الرئيسية بس (main بيمنع الواجهة من المسار ده)
                  "/big-batch/broadcast-targets": big_batch_api.broadcast_targets,
                  "/assistant/publish/caption": publish_assistant.caption,
                  "/assistant/publish/token": publish_assistant.token_info,
                  "/chat/execute": chat_actions.execute,
                  "/chat/alerts": chat_actions.alerts,
                  "/secure-link/start": secure_link.start,
                  "/secure-link/status": secure_link.status,
                  "/youtube/upload/start": youtube_upload.start,
                  "/youtube/upload/finish": youtube_upload.finish,
                  "/youtube/upload/status": youtube_upload.status,
                  "/youtube/upload/go": youtube_upload.upload,
                  "/assistant/publish/preview": publish_assistant.preview,
                  "/assistant/publish/create": publish_assistant.create,
                  "/assistant/publish/go": publish_assistant.publish,
                  "/assistant/publish/retry": publish_assistant.retry,
                  "/assistant/publish/remove": publish_assistant.remove,
                  "/assistant/publish/run-due": publish_assistant.run_due,
                  "/google/link/start": google_link.start,
                  "/google/link/finish": google_link.finish,
                  "/google/link/stop": google_link.stop,
                  "/google/client": google_link.save_client,
                  "/link/session": link_api.mark,
                  "/link/session/clear": link_api.clear,
                  "/studio/generate": studio_api.generate,
                  "/studio/test": studio_api.test_media,
                  "/reports/auto": auto_refresh.set_settings,
                  "/reports/auto/run": auto_refresh.run,
                  "/studio/translate": studio_api.translate,
                  "/accounts/list": accounts_api.list_accounts,
                  "/accounts/add": accounts_api.add_account,
                  "/accounts/fields": accounts_api.save_fields,
                  "/accounts/delete": accounts_api.delete_account,
                  "/profiles/ensure": _profile_locked,
                  "/plugins/toggle": plugins_api.toggle,
                  "/plugins/add": plugins_api.add,
                  "/plugins/delete": plugins_api.delete,
                  "/plugins/check": plugins_api.check,
                  "/plugins/disconnect": plugins_api.disconnect,
                  "/telegram/save": telegram_bot.save,
                  "/telegram/test": telegram_bot.test,
                  "/telegram/chats": telegram_bot.chats,
                  "/telegram/post": telegram_bot.post,
                  "/telegram/status": telegram_bot.status,
                  "/telegram/personal/status": telegram_bot.set_personal_status,
                  "/telegram/personal/clear": telegram_bot.clear_personal,
                  "/providers/model": set_pick,
                  "/providers/add-compatible": add_compatible,
                  "/providers/drop-compatible": drop_compatible,
                  "/linking-guide/export": linking_api.export,
                  "/meta/run": meta_api.run,
                  "/platforms/favorite": lambda payload: platforms_api.toggle_favorite(payload),
                  "/platforms/recent": lambda payload: platforms_api.mark_recent(payload),
                  "/platforms/whatsapp/status": lambda payload: platforms_api.set_whatsapp_status(payload),
                  "/platforms/whatsapp/clear": lambda payload: platforms_api.clear_whatsapp_session(payload),
                  "/messenger/status": messenger_api.status,
                  "/messenger/personal/status": messenger_api.set_personal_status,
                  "/messenger/personal/clear": messenger_api.clear_personal,
                  "/messenger/page/conversations": messenger_api.conversations,
                  "/messenger/page/messages": messenger_api.messages,
                  "/messenger/page/send": messenger_api.send,
                  "/meta/creds": meta_api.save_creds,
                  "/memory/add": memory.add_memory,
                  "/memory/search": memory.search,
                  "/projects/add": memory.add_project,
                  "/projects/link": memory.link_file,
                  "/perms/set": memory.set_perm}
        handler = routes.get(path)
        if not handler:
            return {"ok": False, "message": "مش موجود"}
        result = handler(payload)
        if path in ("/keys", "/keys/delete", "/publishers/creds", "/meta/creds",
                    "/plugins/add", "/plugins/delete", "/plugins/disconnect",
                    "/backup/restore") and isinstance(result, dict) and result.get("ok"):
            local_auth.record_audit(token, "admin_" + path.strip("/").replace("/", "_"),
                                    {"target": str(payload.get("provider") or payload.get("key") or "")[:80]})
        return result

def main():
    global PORT
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    PORT = server.server_address[1]
    print(json.dumps({"port": PORT}), flush=True)  # الإلكترون بيقرا البورت من هنا
    app_log.log("sidecar.start", port=PORT)
    # مفيش شغل خلفي/استعادة مهام قبل دخول مستخدم محلي وتفعيل مساحته.
    # auto_refresh نفسه بيتحقق من جلسة نشطة، وrecover بيحصل داخل مساحة
    # المستخدم عند أول طلب مهام/دخول بدل legacy الافتراضية.
    store.clear_workspace()
    try:
        auto_refresh.start()
    except Exception as error:  # noqa: BLE001 - مش حرج
        app_log.log("auto_refresh.start.error", error=str(error)[:120])
    server.serve_forever()


if __name__ == "__main__":
    main()
