"""تسجيل الدخول بفيسبوك: OAuth رسمي لتطبيق سطح مكتب عن طريق loopback ثابت.

المستخدم بيحط Meta App ID و App Secret من developers.facebook.com، ولازم يضيف
رابط الرجوع ده بالحرف في إعدادات Facebook Login بتاعة التطبيق:
    http://127.0.0.1:53682/facebook/callback

التدفق: start() بيفتح مستمع على 127.0.0.1:53682 بس ويرجّع رابط موافقة فيسبوك،
والكول باك بيبدّل الكود بتوكن مستخدم (وبيحاول يطوّله)، ويجيب المستخدم والصلاحيات
والصفحات. توكنات الصفحات بتفضل في الذاكرة بس لحد ما المستخدم يختار صفحة
(select_page)، وساعتها بس بتتخزن مشفّرة في الـsnapshot. مفيش أي سرّ أو توكن أو
كود بيظهر في الردود أو اللوج.
"""
import html
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

import app_log
import secure
from providers import store

REDIRECT_URI = "http://127.0.0.1:53682/facebook/callback"
CALLBACK_HOST = "127.0.0.1"
CALLBACK_PORT = 53682
CALLBACK_PATH = "/facebook/callback"
AUTH_URL = "https://www.facebook.com/v21.0/dialog/oauth"
TOKEN_URL = "https://graph.facebook.com/v21.0/oauth/access_token"
GRAPH_URL = "https://graph.facebook.com/v21.0"
SCOPES = ["public_profile", "pages_show_list", "pages_read_engagement",
          "pages_manage_posts", "pages_manage_engagement",
          "pages_read_user_content", "read_insights", "pages_messaging"]
SCOPE = ",".join(SCOPES)
# مهلة انتظار موافقة المستخدم على صفحة فيسبوك، ومهلة اختيار الصفحة بعدها.
AUTH_TIMEOUT_SECONDS = 300
PENDING_TTL_SECONDS = 600

_state = {"server": None, "thread": None, "timer": None, "state": "",
          "started": 0, "error": "", "pending": None, "workspace": None}
_lock = threading.Lock()


class _LinkError(Exception):
    """خطأ برسالة عربية آمنة للعرض (من غير أي سرّ أو توكن)."""


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _text(value):
    return str(value or "").strip()


def _app(data=None):
    data = _snapshot() if data is None else data
    saved = secure.open_account(data.get("facebook_oauth_app") or {})
    return {"id": _text(saved.get("id")), "secret": _text(saved.get("secret"))}


def _app_view(data=None):
    app = _app(data)
    return {"id": app["id"], "hasSecret": bool(app["secret"])}


def _scopes_list(value):
    if isinstance(value, (list, tuple)):
        return [_text(item) for item in value if _text(item)]
    return [item.strip() for item in _text(value).split(",") if item.strip()]


def _connection_view(data):
    saved = secure.open_account(data.get("facebook_oauth") or {})
    if not saved.get("token") and not saved.get("page_id"):
        return None
    return {"userId": _text(saved.get("user_id")),
            "userName": _text(saved.get("user_name")),
            "pageId": _text(saved.get("page_id")),
            "pageName": _text(saved.get("page_name")),
            "scopes": _scopes_list(saved.get("scopes")),
            "connectedAt": _text(saved.get("connected_at")),
            "source": _text(saved.get("source")) or "oauth"}


def _publisher_view(data):
    saved = secure.open_account((data.get("publishers") or {}).get("facebook") or {})
    source = _text(saved.get("source"))
    if not source and saved.get("token"):
        source = "manual"
    return {"configured": bool(saved.get("token")), "source": source,
            "pageId": _text(saved.get("page")),
            "pageName": _text(saved.get("page_name"))}


def save_app(payload):
    """يحفظ Meta App ID و App Secret مشفّرين. سرّ فاضي = الاحتفاظ بالمحفوظ."""
    payload = payload or {}
    app_id = _text(payload.get("appId") or payload.get("app_id")
                   or payload.get("id") or payload.get("client_id"))
    secret = _text(payload.get("appSecret") or payload.get("app_secret")
                   or payload.get("secret") or payload.get("client_secret"))
    data = _snapshot()
    existing = _app(data)
    if not app_id:
        return {"ok": False, "message": "اكتب Meta App ID الأول"}
    if not secret:
        secret = existing["secret"] if existing["id"] == app_id else ""
    if not secret:
        return {"ok": False, "message": "اكتب Meta App Secret الأول"}
    data["facebook_oauth_app"] = secure.seal_account({"id": app_id, "secret": secret})
    _save(data)
    app_log.log("facebook.app", saved=True)
    return {"ok": True, "app": _app_view(data), "redirectUri": REDIRECT_URI,
            "scopes": list(SCOPES)}


def status(_payload=None):
    data = _snapshot()
    connection = _connection_view(data)
    return {"ok": True, "app": _app_view(data), "redirectUri": REDIRECT_URI,
            "scopes": list(SCOPES), "linked": bool(connection),
            "connection": connection, "publisher": _publisher_view(data),
            "pending": bool(_live_pending())}


# ---------------------------------------------------------------- HTTP / Graph

def _graph_error(body):
    error = (body or {}).get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return None
    code = error.get("code")
    return code if isinstance(code, int) else 0


def _check(body, message):
    code = _graph_error(body)
    if code is not None:
        raise _LinkError(message + (" (كود فيسبوك %d)" % code if code else ""))
    return body


def _post_json(url, data, message):
    try:
        response = httpx.post(url, data=data, timeout=30)
        body = response.json()
    except httpx.HTTPError:
        raise _LinkError("تعذّر الوصول لفيسبوك — راجع الاتصال وجرّب تاني")
    except ValueError:
        raise _LinkError("رد غير متوقع من فيسبوك")
    if not isinstance(body, dict):
        raise _LinkError("رد غير متوقع من فيسبوك")
    return _check(body, message)


def _get_json(url, params, message):
    try:
        response = httpx.get(url, params=params, timeout=30)
        body = response.json()
    except httpx.HTTPError:
        raise _LinkError("تعذّر الوصول لفيسبوك — راجع الاتصال وجرّب تاني")
    except ValueError:
        raise _LinkError("رد غير متوقع من فيسبوك")
    if not isinstance(body, dict):
        raise _LinkError("رد غير متوقع من فيسبوك")
    return _check(body, message)


def _exchange_code(code):
    workspace = _state.get("workspace")
    if workspace and workspace[0]:
        store.set_workspace(workspace[0], legacy=workspace[1])
    """يبدّل الكود بتوكن مستخدم، ويجيب المستخدم والصلاحيات والصفحات (ذاكرة بس)."""
    app = _app()
    if not app["id"] or not app["secret"]:
        raise _LinkError("محتاج Meta App ID و App Secret الأول")
    body = _post_json(TOKEN_URL,
                      {"client_id": app["id"], "client_secret": app["secret"],
                       "redirect_uri": REDIRECT_URI, "code": code},
                      "فيسبوك رفض كود الموافقة — جرّب تسجيل الدخول من الأول")
    user_token = _text(body.get("access_token"))
    if not user_token:
        raise _LinkError("فيسبوك مرجّعش توكن — جرّب تسجيل الدخول من الأول")

    warning = ""
    try:
        long_body = _get_json(TOKEN_URL,
                              {"grant_type": "fb_exchange_token",
                               "client_id": app["id"],
                               "client_secret": app["secret"],
                               "fb_exchange_token": user_token},
                              "تعذّر تطويل التوكن")
        long_token = _text(long_body.get("access_token"))
        if long_token:
            user_token = long_token
        else:
            warning = "مقدرناش نطوّل توكن المستخدم، فهنستخدم التوكن القصير — ممكن تحتاج تسجّل دخول تاني قريب."
    except _LinkError:
        warning = "مقدرناش نطوّل توكن المستخدم، فهنستخدم التوكن القصير — ممكن تحتاج تسجّل دخول تاني قريب."

    me = _get_json(GRAPH_URL + "/me",
                   {"fields": "id,name", "access_token": user_token},
                   "مقدرناش نجيب بيانات حساب فيسبوك")
    user_id = _text(me.get("id"))
    user_name = _text(me.get("name"))
    if not user_id:
        raise _LinkError("مقدرناش نجيب بيانات حساب فيسبوك")

    granted, declined = [], []
    try:
        perms = _get_json(GRAPH_URL + "/me/permissions",
                          {"access_token": user_token},
                          "مقدرناش نجيب الصلاحيات")
        for item in perms.get("data") or []:
            if not isinstance(item, dict):
                continue
            name = _text(item.get("permission"))
            if not name:
                continue
            if _text(item.get("status")) == "granted":
                granted.append(name)
            else:
                declined.append(name)
    except _LinkError:
        warning = (warning + " " if warning else "") + \
            "مقدرناش نتأكد من الصلاحيات الممنوحة."

    accounts = _get_json(GRAPH_URL + "/me/accounts",
                         {"fields": "id,name,access_token,tasks", "limit": 100,
                          "access_token": user_token},
                         "مقدرناش نجيب صفحات فيسبوك بتاعتك")
    pages = []
    for item in accounts.get("data") or []:
        if not isinstance(item, dict):
            continue
        page_id = _text(item.get("id"))
        page_token = _text(item.get("access_token"))
        if not page_id or not page_token:
            continue
        tasks = item.get("tasks") if isinstance(item.get("tasks"), list) else []
        pages.append({"id": page_id, "name": _text(item.get("name")),
                      "access_token": page_token,
                      "tasks": [_text(task) for task in tasks if _text(task)]})

    if declined:
        warning = (warning + " " if warning else "") + \
            "في صلاحيات اترفضت: " + "، ".join(declined) + \
            " — بعض المزايا ممكن متشتغلش."
    if not pages:
        warning = (warning + " " if warning else "") + \
            "مفيش صفحات فيسبوك مرتبطة بالحساب ده، أو صلاحية عرض الصفحات اترفضت."
    return {"user_id": user_id, "user_name": user_name, "user_token": user_token,
            "granted": granted, "declined": declined, "pages": pages,
            "warning": warning.strip(), "created": time.time()}


# ------------------------------------------------------------- callback server

def _page(title, message):
    return ("<!doctype html><html dir=\"rtl\" lang=\"ar\"><meta charset=\"utf-8\">"
            "<style>body{font-family:system-ui;background:#070B2A;color:#E8ECFF;"
            "display:flex;align-items:center;justify-content:center;height:100vh;margin:0;"
            "text-align:center}h1{font-size:22px}</style><body><div><h1>"
            + html.escape(title) + "</h1><p>" + html.escape(message)
            + "</p></div></body></html>")


def _first(query, name):
    value = (query or {}).get(name)
    if isinstance(value, (list, tuple)):
        return _text(value[0]) if value else ""
    return _text(value)


def _handle_callback(query):
    """منطق الكول باك من غير HTTP — بيرجّع (كود HTTP, صفحة HTML عربية)."""
    state = _first(query, "state")
    code = _first(query, "code")
    error = _first(query, "error") or _first(query, "error_reason")
    with _lock:
        expected = _state.get("state") or ""
    if not expected:
        return 400, _page("حصلت مشكلة",
                          "مفيش محاولة تسجيل دخول شغالة. ارجع للتطبيق وابدأ من الأول.")
    if not state or state != expected:
        app_log.log("facebook.link.state_mismatch")
        return 400, _page("حصلت مشكلة",
                          "الطلب مش من نفس الجلسة. اقفل الصفحة وجرّب تاني من التطبيق.")
    if error or not code:
        message = "الموافقة اتلغت أو فيسبوك رفض الطلب — تقدر ترجع للتطبيق وتجرّب تاني."
        with _lock:
            _state.update({"error": message, "pending": None, "state": ""})
        _schedule_stop()
        app_log.log("facebook.link.cancelled")
        return 200, _page("الموافقة اتلغت", message)
    try:
        pending = _exchange_code(code)
    except _LinkError as failure:
        message = str(failure)
        with _lock:
            _state.update({"error": message, "pending": None, "state": ""})
        _schedule_stop()
        app_log.log("facebook.link.error")
        return 502, _page("حصلت مشكلة", message)
    with _lock:
        _state.update({"pending": pending, "error": "", "state": ""})
    _schedule_stop()
    app_log.log("facebook.link.pending", pages=len(pending["pages"]),
                declined=len(pending["declined"]))
    if pending["pages"]:
        return 200, _page("تم ✅", "ارجع لتطبيق Social Counter واختار الصفحة اللي عايز تربطها.")
    return 200, _page("تم تسجيل الدخول",
                      "بس مفيش صفحات مرتبطة بالحساب ده. ارجع للتطبيق وشوف التفاصيل.")


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, *_args):  # noqa: A003 - نخفي لوج HTTP (فيه الكود)
        return

    def do_GET(self):  # noqa: N802 - اسم لازم من http.server
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != CALLBACK_PATH:
            code, payload = 404, _page("مش موجود", "الصفحة دي مش موجودة.")
        else:
            code, payload = _handle_callback(urllib.parse.parse_qs(parsed.query))
        raw = payload.encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _close_server(expected=None):
    with _lock:
        if expected is not None and _state.get("server") is not expected:
            return  # مستمع أحدث بدأ خلاص — منقفلوش بالغلط
        server, timer = _state.get("server"), _state.get("timer")
        _state.update({"server": None, "thread": None, "timer": None})
    if timer:
        timer.cancel()
    if server:
        try:
            server.shutdown()
            server.server_close()
        except Exception:  # noqa: BLE001 - الإغلاق مش حرج
            pass


def _schedule_stop():
    # الإغلاق من خيط منفصل عشان منعلّقش خيط الكول باك نفسه.
    with _lock:
        server = _state.get("server")
    if server:
        threading.Thread(target=_close_server, args=(server,), daemon=True).start()


def _expire(expected_state):
    with _lock:
        if _state.get("state") != expected_state or _state.get("pending"):
            return
        _state.update({"state": "",
                       "error": "انتهت مهلة تسجيل الدخول — ابدأ من الأول من التطبيق."})
    _close_server()
    app_log.log("facebook.link.timeout")


def start(_payload=None):
    """يفتح مستمع loopback ثابت ويبني رابط موافقة فيسبوك."""
    app = _app()
    if not app["id"] or not app["secret"]:
        return {"ok": False,
                "message": "محتاج Meta App ID و App Secret الأول من developers.facebook.com"}
    stop(None)
    with _lock:
        _state.update({"pending": None, "error": ""})
    try:
        server = ThreadingHTTPServer((CALLBACK_HOST, CALLBACK_PORT), _Callback)
    except OSError:
        return {"ok": False,
                "message": "المنفذ المحلي %d مشغول — اقفل أي محاولة تسجيل دخول تانية وجرّب تاني"
                           % CALLBACK_PORT}
    server.daemon_threads = True
    state = secrets.token_urlsafe(24)
    timer = threading.Timer(AUTH_TIMEOUT_SECONDS, _expire, args=(state,))
    timer.daemon = True
    with _lock:
        _state.update({"server": server, "state": state, "started": time.time(),
                       "timer": timer,
                       "workspace": (store.workspace_id(), store.is_legacy_workspace())})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    timer.start()
    with _lock:
        _state["thread"] = thread
    params = {"client_id": app["id"], "redirect_uri": REDIRECT_URI,
              "state": state, "scope": SCOPE, "response_type": "code"}
    app_log.log("facebook.link.start", port=CALLBACK_PORT)
    return {"ok": True, "authUrl": AUTH_URL + "?" + urllib.parse.urlencode(params),
            "redirectUri": REDIRECT_URI, "scopes": list(SCOPES),
            "expiresIn": AUTH_TIMEOUT_SECONDS}


def stop(_payload=None):
    """يقفل مستمع الكول باك. الاختيار المعلّق (pending) بيفضل لحد ما يخلص أو يتلغي."""
    _close_server()
    with _lock:
        _state["state"] = ""
    return {"ok": True}


def _live_pending():
    with _lock:
        pending = _state.get("pending")
        if pending and time.time() - pending.get("created", 0) > PENDING_TTL_SECONDS:
            _state["pending"] = None
            _state["error"] = "انتهت مهلة اختيار الصفحة — سجّل دخول فيسبوك من الأول."
            return None
        return pending


def pending_status(_payload=None):
    pending = _live_pending()
    if not pending:
        with _lock:
            error = _state.get("error") or ""
        return {"ok": True, "pending": False, "user": None, "grantedScopes": [],
                "declinedScopes": [], "pages": [], "warning": "",
                "message": error}
    return {"ok": True, "pending": True,
            "user": {"id": pending["user_id"], "name": pending["user_name"]},
            "grantedScopes": list(pending["granted"]),
            "declinedScopes": list(pending["declined"]),
            "pages": [{"id": page["id"], "name": page["name"],
                       "tasks": list(page["tasks"])} for page in pending["pages"]],
            "warning": pending["warning"],
            "message": "" if pending["pages"] else
                       "مفيش صفحات فيسبوك مرتبطة بالحساب ده — اتأكد إنك أدمن على صفحة ووافقت على صلاحية عرض الصفحات."}


def finish(_payload=None):
    """زي pending_status بس ok=False لو لسه مفيش موافقة أو حصل خطأ."""
    result = pending_status()
    if result["pending"]:
        return result
    return {"ok": False, "pending": False, "user": None, "grantedScopes": [],
            "declinedScopes": [], "pages": [], "warning": "",
            "message": result["message"] or
                       "لسه مفيش موافقة — افتح صفحة تسجيل دخول فيسبوك ووافق الأول"}


def _seal_with_user_token(record, user_token):
    # secure.SECRET_FIELDS فيها "token" بس مش "user_token"، فبنشفّر توكن المستخدم
    # بنفس الطريق ونحطه في مكانه؛ open_account بيفك أي قيمة مشفّرة مهما كان اسمها.
    sealed = secure.seal_account(record)
    if user_token:
        sealed["user_token"] = secure.seal_account({"token": user_token})["token"]
    return sealed


def select_page(payload):
    """يحفظ الصفحة المختارة مشفّرة ويمسح الاختيار المعلّق من الذاكرة."""
    payload = payload or {}
    page_id = _text(payload.get("pageId") or payload.get("page_id")
                    or payload.get("id"))
    pending = _live_pending()
    if not pending:
        with _lock:
            error = _state.get("error") or ""
        return {"ok": False,
                "message": error or "مفيش تسجيل دخول فيسبوك معلّق — سجّل دخول الأول"}
    if _state.get("workspace") and _state["workspace"] != (store.workspace_id(), store.is_legacy_workspace()):
        return {"ok": False, "message": "تسجيل الدخول ده بدأ لمستخدم محلي تاني — ابدأه من حسابك الحالي"}
    if not page_id:
        return {"ok": False, "message": "اختار صفحة الأول"}
    page = next((item for item in pending["pages"] if item["id"] == page_id), None)
    if not page:
        return {"ok": False, "message": "الصفحة دي مش من صفحات الحساب اللي سجّل دخوله"}

    data = _snapshot()
    connected_at = time.strftime("%Y-%m-%d %H:%M")
    data["facebook_oauth"] = _seal_with_user_token({
        "user_id": pending["user_id"], "user_name": pending["user_name"],
        "page_id": page["id"], "page_name": page["name"],
        "token": page["access_token"], "scopes": list(pending["granted"]),
        "connected_at": connected_at, "source": "oauth",
    }, pending["user_token"])

    publishers = data.get("publishers")
    if not isinstance(publishers, dict):
        publishers = data["publishers"] = {}
    publishers["facebook"] = secure.seal_account({
        "token": page["access_token"], "page": page["id"],
        "page_name": page["name"], "source": "oauth"})

    accounts = data.get("accounts")
    if not isinstance(accounts, dict):
        accounts = data["accounts"] = {}
    # علامة حساب من غير توكن: "facebook" لو فاضية أو بتاعة OAuth، وإلا مفتاح بالصفحة
    # عشان منبوّظش حساب فيسبوك يدوي موجود.
    existing = secure.open_account(accounts.get("facebook") or {})
    if "facebook" not in accounts or _text(existing.get("source")) == "oauth":
        key = "facebook"
    else:
        key = "facebook#" + page["id"]
    for other in list(accounts):
        if other == key:
            continue
        entry = secure.open_account(accounts.get(other) or {})
        if other.split("#")[0] == "facebook" and _text(entry.get("source")) == "oauth":
            del accounts[other]
    accounts[key] = secure.seal_account({
        "name": page["name"] or pending["user_name"], "handle": page["id"],
        "profile": _text(data.get("activeProfile")) or "shared",
        "source": "oauth", "page_id": page["id"],
        "user_id": pending["user_id"], "linked_at": connected_at})

    _save(data)
    with _lock:
        _state.update({"pending": None, "error": "", "state": ""})
    _close_server()
    app_log.log("facebook.link.done", pages=len(pending["pages"]))
    return {"ok": True, "accountKey": key,
            "connection": {"userId": pending["user_id"],
                           "userName": pending["user_name"],
                           "pageId": page["id"], "pageName": page["name"],
                           "scopes": list(pending["granted"]),
                           "connectedAt": connected_at, "source": "oauth"},
            "warning": pending["warning"]}


def disconnect(_payload=None):
    """يفصل OAuth بس: التوكن اليدوي والحسابات اليدوية بيفضلوا زي ما هما."""
    with _lock:
        _state.update({"pending": None, "error": "", "state": ""})
    _close_server()
    data = _snapshot()
    removed = bool(data.pop("facebook_oauth", None))
    publishers = data.get("publishers")
    if isinstance(publishers, dict) and "facebook" in publishers:
        saved = secure.open_account(publishers.get("facebook") or {})
        if _text(saved.get("source")) == "oauth":
            del publishers["facebook"]
            removed = True
    accounts = data.get("accounts")
    if isinstance(accounts, dict):
        for key in list(accounts):
            entry = secure.open_account(accounts.get(key) or {})
            if key.split("#")[0] == "facebook" and _text(entry.get("source")) == "oauth":
                del accounts[key]
                removed = True
    _save(data)
    manual = _publisher_view(data)
    app_log.log("facebook.link.disconnect", removed=removed,
                manual=manual["configured"])
    return {"ok": True, "disconnected": removed,
            "manualPreserved": bool(manual["configured"]
                                    and manual["source"] != "oauth"),
            "status": status()}
