"""الربط بجوجل: OAuth لتطبيق سطح مكتب عن طريق loopback (127.0.0.1) — من غير دومين.

جوجل بتسمح للنوع ده لتطبيقات سطح المكتب. اللي محتاجينه من المستخدم: Client ID و
Client secret من Google Cloud Console (نوع Desktop app)، وتفعيل YouTube Data API.

التوكن بيتخزن مشفّر على الجهاز، ومفيش أي سرّ بيتكتب في اللوج.
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

import app_log
import secure
from providers import store

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CHANNEL_URL = "https://www.googleapis.com/youtube/v3/channels"
SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]

_state = {"server": None, "thread": None, "code": "", "error": "", "state": "",
          "verifier": "", "redirect": "", "started": 0, "workspace": None}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def client():
    data = _snapshot()
    saved = secure.open_account(data.get("google_client") or {})
    return {"id": (saved.get("id") or "").strip(), "secret": (saved.get("secret") or "").strip()}


def save_client(payload):
    data = _snapshot()
    data["google_client"] = secure.seal_account({
        "id": ((payload or {}).get("id") or "").strip(),
        "secret": ((payload or {}).get("secret") or "").strip(),
    })
    _save(data)
    app_log.log("google.client", saved=bool(client()["id"]))
    return {"ok": True, "client": {"id": client()["id"], "hasSecret": bool(client()["secret"])}}


def status(_payload=None):
    data = _snapshot()
    tokens = secure.open_account(data.get("google_tokens") or {})
    account = (data.get("accounts") or {}).get("youtube") or {}
    return {"ok": True,
            "client": {"id": client()["id"], "hasSecret": bool(client()["secret"])},
            "linked": bool(tokens.get("refresh_token") or tokens.get("access_token")),
            "channel": account.get("name") or account.get("handle") or "",
            "scopes": tokens.get("scope") or ""}


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, *_args):  # noqa: A003 - نخفي لوج HTTP
        return

    def do_GET(self):  # noqa: N802 - اسم لازم من http.server
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        state = (query.get("state") or [""])[0]
        code = (query.get("code") or [""])[0]
        error = (query.get("error") or [""])[0]
        if state and state != _state["state"]:
            body = "<h1>حصلت مشكلة</h1><p>الطلب مش من نفس الجلسة. اقفل الصفحة وجرّب تاني من التطبيق.</p>"
        elif error:
            _state["error"] = error
            body = "<h1>الموافقة اتلغت</h1><p>تقدر ترجع للتطبيق وتجرّب تاني.</p>"
        elif code:
            _state["code"] = code
            body = "<h1>تم ✅</h1><p>ارجع لتطبيق Social Counter واضغط «خلصت الموافقة».</p>"
        else:
            body = "<h1>مفيش كود</h1><p>افتح الربط من التطبيق تاني.</p>"
        payload = ("<!doctype html><html dir=\"rtl\" lang=\"ar\"><meta charset=\"utf-8\">"
                   "<style>body{font-family:system-ui;background:#070B2A;color:#E8ECFF;"
                   "display:flex;align-items:center;justify-content:center;height:100vh;margin:0;"
                   "text-align:center}h1{font-size:22px}</style><body><div>" + body + "</div></body></html>")
        raw = payload.encode("utf-8")
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def start(_payload=None):
    """يفتح مستمع محلي ويبني رابط موافقة جوجل (PKCE)."""
    creds = client()
    if not creds["id"]:
        return {"ok": False, "message": "محتاج Client ID من Google Cloud Console الأول (نوع Desktop app)"}
    stop(None)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Callback)
    except OSError as error:
        return {"ok": False, "message": "مش قادر أفتح مستمع محلي: " + str(error)[:120]}
    port = server.server_address[1]
    redirect = "http://127.0.0.1:%d/" % port
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)

    _state.update({"server": server, "code": "", "error": "", "state": state,
                   "verifier": verifier, "redirect": redirect, "started": time.time(),
                   "workspace": (store.workspace_id(), store.is_legacy_workspace())})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _state["thread"] = thread

    params = {"client_id": creds["id"], "redirect_uri": redirect, "response_type": "code",
              "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent",
              "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    app_log.log("google.link.start", port=port)
    return {"ok": True, "authUrl": AUTH_URL + "?" + urllib.parse.urlencode(params),
            "redirect": redirect, "port": port}


def stop(_payload=None):
    server = _state.get("server")
    if server:
        try:
            server.shutdown()
            server.server_close()
        except Exception:  # noqa: BLE001 - الإغلاق مش حرج
            pass
    _state.update({"server": None, "thread": None})
    return {"ok": True}


def finish(payload=None):
    """يبدّل الكود بتوكن، ويجيب بيانات القناة، ويحفظ الحساب."""
    if _state.get("workspace") and _state["workspace"] != (store.workspace_id(), store.is_legacy_workspace()):
        return {"ok": False, "message": "ربط جوجل ده بدأ لمستخدم محلي تاني — ابدأه من حسابك الحالي"}
    creds = client()
    if not creds["id"] or not creds["secret"]:
        return {"ok": False, "message": "محتاج Client ID و Client secret الأول"}
    code = (payload or {}).get("code") or _state.get("code")
    if not code:
        return {"ok": False, "message": "لسه مفيش موافقة — اضغط «افتح صفحة موافقة جوجل» ووافق الأول"}
    data = {"client_id": creds["id"], "client_secret": creds["secret"], "code": code,
            "code_verifier": _state.get("verifier") or "", "grant_type": "authorization_code",
            "redirect_uri": _state.get("redirect") or ""}
    try:
        response = httpx.post(TOKEN_URL, data=data, timeout=30)
        tokens = response.json()
    except httpx.HTTPError as error:
        return {"ok": False, "message": "تعذّر الوصول لجوجل: " + str(error)[:120]}
    except ValueError:
        return {"ok": False, "message": "رد غير متوقع من جوجل"}
    if not isinstance(tokens, dict) or tokens.get("error"):
        detail = (tokens or {}).get("error_description") or (tokens or {}).get("error") or "رفض"
        return {"ok": False, "message": "جوجل رفضت الكود: " + str(detail)[:160]}

    snapshot = _snapshot()
    snapshot["google_tokens"] = secure.seal_account({
        "access_token": tokens.get("access_token") or "",
        "refresh_token": tokens.get("refresh_token") or "",
        "expires_at": str(int(time.time()) + int(tokens.get("expires_in") or 0)),
        "scope": tokens.get("scope") or "",
    })

    channel = ""
    channel_id = ""
    try:
        api = httpx.get(CHANNEL_URL, params={"part": "snippet", "mine": "true"},
                        headers={"authorization": "Bearer " + (tokens.get("access_token") or "")},
                        timeout=30)
        body = api.json()
        item = (body.get("items") or [{}])[0]
        channel = ((item.get("snippet") or {}).get("title") or "").strip()
        channel_id = item.get("id") or ""
    except Exception as error:  # noqa: BLE001 - بيانات القناة مش حرجة للربط
        app_log.log("google.channel.error", error=str(error)[:120])

    accounts = snapshot.get("accounts")
    if not isinstance(accounts, dict):
        accounts = snapshot["accounts"] = {}
    accounts["youtube"] = {"name": channel or "قناة يوتيوب", "handle": channel_id,
                           "profile": store.workspace_id() or "shared", "linked_at": time.strftime("%Y-%m-%d %H:%M"),
                           "google": True}
    _save(snapshot)
    stop(None)
    app_log.log("google.link.done", channel=bool(channel))
    return {"ok": True, "channel": channel or "قناة يوتيوب", "channelId": channel_id}
