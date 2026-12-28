"""لينك آمن لمرة واحدة (محلي بالكامل): المستخدم يكتب بيانات الربط في صفحة على 127.0.0.1.

التوكن عشوائي ومربوط بجلسة واحدة، والصفحة بتتقفل بعد الحفظ أو بعد ٥ دقايق.
القيم بتتخزن مشفّرة في نفس مخزن الحسابات، وعمرها ما بترجع في أي رد أو لوج.
"""
import html
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import accounts_api
import app_log
import telegram_bot
from providers import store

SESSION_TTL = 300
_state = {"server": None, "thread": None, "token": "", "platform": "", "fields": [],
          "used": False, "started": 0, "message": "", "workspace": None}

FIELD_LABELS = {
    "facebook": [("token", "Page Access Token"), ("page", "Page ID")],
    "youtube": [("client_id", "Client ID"), ("client_secret", "Client secret")],
    "telegram": [("token", "توكن البوت من BotFather"), ("chat", "معرّف القناة مثل @channel")],
}


def _plugin_fields(platform):
    """حقول الربط من تعريف البلجن نفسه — عشان كل بلجن يبقى له نفس اللينك الآمن."""
    try:
        from plugins import PLUGINS
        plugin = PLUGINS.get((platform or "").strip().lower())
        if plugin and plugin.fields:
            return [(name, label) for name, label, _secret in plugin.fields]
    except Exception:  # noqa: BLE001 - نرجع للحقول المعروفة
        pass
    return FIELD_LABELS.get((platform or "").strip().lower(), [])


def _page(platform, fields, token, message=""):
    rows = []
    for name, label in fields:
        rows.append(
            '<label style="display:block;margin:12px 0 4px">%s</label>'
            '<input name="%s" type="%s" autocomplete="off" '
            'style="width:100%%;padding:10px;border-radius:8px;border:1px solid #2b3560;'
            'background:#0e1430;color:#eaf0ff">'
            % (html.escape(label), html.escape(name), "password" if "secret" in name or name == "token" else "text"))
    note = '<p style="color:#ffd479">%s</p>' % html.escape(message) if message else ""
    return ("""<!doctype html><html dir="rtl"><meta charset="utf-8">
<body style="font-family:system-ui,sans-serif;background:#070b1f;color:#eaf0ff;padding:32px;max-width:560px;margin:auto">
<h2 style="margin:0 0 6px">ربط %s</h2>
<p style="color:#9aa6c8;margin:0 0 16px">اكتب البيانات هنا مرة واحدة. الصفحة دي بتتقفل بعد الحفظ،
والقيمة بتتخزن مشفّرة على جهازك — مش بتظهر في الشات ولا في اللوج.</p>
%s
<form method="POST" action="/save">
<input type="hidden" name="t" value="%s">
%s
<button style="margin-top:18px;padding:12px 20px;border-radius:10px;border:0;background:#2e7bff;
color:#fff;font-size:15px;cursor:pointer">احفظ واقفل الصفحة</button>
</form></body></html>""" % (html.escape(platform), note, html.escape(token), "".join(rows)))


def _store(platform, values):
    """بيخزن في مساحة المستخدم اللي بدأ اللينك، حتى لو الكول باك في خيط تاني."""
    workspace = _state.get("workspace")
    previous = (store.workspace_id(), store.is_legacy_workspace())
    if workspace and workspace[0]:
        store.set_workspace(workspace[0], legacy=workspace[1])
    try:
        return _store_inner(platform, values)
    finally:
        if previous[0]:
            store.set_workspace(previous[0], legacy=previous[1])
        elif workspace and workspace[0]:
            store.clear_workspace()


def _store_inner(platform, values):
    platform = (platform or "").strip().lower()
    if platform == "telegram":
        return telegram_bot.save({"token": values.get("token", ""), "chat": values.get("chat", "")})
    clean = {k: v for k, v in values.items() if str(v or "").strip()}
    if not clean:
        return {"ok": False, "message": "مفيش قيم"}
    key = platform
    data = accounts_api._snapshot()
    accounts = data.get("accounts") or {}
    if key not in accounts:
        made = accounts_api.add_account({"platform": platform,
                                        "handle": clean.get("handle") or platform,
                                        "name": clean.get("name") or platform})
        key = made.get("key") or platform
    return accounts_api.save_fields({"key": key, "fields": clean})


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        return

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        token = (query.get("t") or [""])[0]
        expired = (time.time() - _state["started"]) > SESSION_TTL
        if _state["used"] or expired or not token or token != _state["token"]:
            self._send(410, "<html dir='rtl'><meta charset='utf-8'><body style='font-family:sans-serif;"
                            "background:#070b1f;color:#eaf0ff;padding:40px'><h2>اللينك ده انتهى أو اتستخدم"
                            "</h2><p>اقفل الصفحة واطلب لينك جديد من التطبيق.</p></body></html>")
            return
        self._send(200, _page(_state["platform"], _state["fields"], _state["token"]))

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "ignore")
        form = urllib.parse.parse_qs(raw)
        token = (form.get("t") or [""])[0]
        if _state["used"] or token != _state["token"]:
            self._send(410, "<html dir='rtl'><meta charset='utf-8'><body style='font-family:sans-serif;"
                            "background:#070b1f;color:#eaf0ff;padding:40px'><h2>اللينك انتهى</h2></body></html>")
            return
        values = {name: (form.get(name) or [""])[0] for name, _label in _state["fields"]}
        result = _store(_state["platform"], values)
        _state["used"] = True
        _state["message"] = result.get("message") or ""
        app_log.log("secure_link.save", platform=_state["platform"],
                    fields=",".join(k for k, v in values.items() if v), ok=bool(result.get("ok")))
        _close()
        ok = bool(result.get("ok"))
        self._send(200, "<html dir='rtl'><meta charset='utf-8'><body style='font-family:sans-serif;"
                        "background:#070b1f;color:%s;padding:40px'><h2>%s</h2>"
                        "<p>اقفل الصفحة وارجع للتطبيق.</p></body></html>"
                   % ("#7dffb0" if ok else "#ff9a9a",
                      "اتحفظت ✓" if ok else "مش قادر أحفظ: " + html.escape(result.get("message") or "")))


def _close():
    server = _state.get("server")
    if server:
        threading.Thread(target=server.shutdown, daemon=True).start()
    _state.update({"server": None, "thread": None, "token": "", "used": True})


def start(payload):
    """يفتح لينك جديد لمرة واحدة لمنصة معينة."""
    payload = payload or {}
    platform = (payload.get("platform") or "").strip().lower()
    fields = payload.get("fields") or _plugin_fields(platform) or [("token", "التوكن")]
    fields = [(str(f[0]), str(f[1])) for f in fields if f]
    _close()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    token = secrets.token_urlsafe(24)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _state.update({"server": server, "thread": thread, "token": token, "platform": platform,
                   "fields": fields, "used": False, "started": time.time(), "message": "",
                   "workspace": (store.workspace_id(), store.is_legacy_workspace())})
    app_log.log("secure_link.start", platform=platform, fields=",".join(f[0] for f in fields))
    return {"ok": True, "url": "http://127.0.0.1:%d/?t=%s" % (port, token),
            "platform": platform, "expiresIn": SESSION_TTL,
            "fields": [{"name": f[0], "label": f[1]} for f in fields]}


def stop(_payload=None):
    _close()
    return {"ok": True}


def status(_payload=None):
    return {"ok": True, "active": bool(_state.get("server")),
            "used": _state["used"], "platform": _state["platform"]}
