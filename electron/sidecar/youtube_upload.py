"""رفع فيديو على يوتيوب من التطبيق: OAuth بصلاحية youtube.upload + رفع resumable.

الافتراضي Unlisted عشان التجربة تبقى آمنة. التوكن بيتخزن مشفّر على الجهاز،
ومفيش أي سرّ بيتكتب في اللوج أو بيرجع للواجهة.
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
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CHUNK = 4 * 1024 * 1024          # ٤ ميجا للمقطع — يوتيوب بيطلب مضاعفات ٢٥٦ كيلو

_state = {"server": None, "thread": None, "code": "", "error": "", "state": "",
          "verifier": "", "redirect": "", "started": 0, "workspace": None}
_progress = {"id": "", "percent": 0, "state": "idle", "message": "", "videoId": ""}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _client():
    data = _snapshot()
    saved = secure.open_account(data.get("google_client") or {})
    return {"id": (saved.get("id") or "").strip(), "secret": (saved.get("secret") or "").strip()}


def _tokens():
    data = _snapshot()
    saved = secure.open_account(data.get("youtube_upload_token") or {})
    return {"access": (saved.get("access") or "").strip(),
            "refresh": (saved.get("refresh") or "").strip(),
            "expires": float(saved.get("expires") or 0)}


def _save_tokens(access, refresh, expires_in):
    data = _snapshot()
    data["youtube_upload_token"] = secure.seal_account({
        "access": access, "refresh": refresh, "expires": time.time() + float(expires_in or 0) - 60,
    })
    _save(data)


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, *_args):  # noqa: D401 - نمنع لوج HTTP
        return

    def do_GET(self):  # noqa: N802
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        _state["code"] = (query.get("code") or [""])[0]
        _state["error"] = (query.get("error") or [""])[0]
        body = ("<html dir='rtl'><meta charset='utf-8'><body style='font-family:sans-serif;background:#0b1020;"
                "color:#eaf0ff;padding:40px'><h2>" +
                ("تم ربط يوتيوب — ارجع للتطبيق" if _state["code"] else "الموافقة اتلغت") +
                "</h2><p>تقدر تقفل الصفحة.</p></body></html>")
        raw = body.encode("utf-8")
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def start(_payload=None):
    """يفتح صفحة موافقة جوجل (loopback) بصلاحية الرفع بس — المستخدم هو اللي يوافق."""
    client = _client()
    if not client["id"] or not client["secret"]:
        return {"ok": False, "message": "محتاج Client ID و Client secret من Google Cloud Console الأول"}
    stop()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Callback)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    redirect = "http://127.0.0.1:%d/" % port
    params = {"client_id": client["id"], "redirect_uri": redirect, "response_type": "code",
              "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent",
              "code_challenge": challenge, "code_challenge_method": "S256", "state": state}
    _state.update({"server": server, "thread": thread, "code": "", "error": "", "state": state,
                   "verifier": verifier, "redirect": redirect, "started": time.time(),
                   "workspace": (store.workspace_id(), store.is_legacy_workspace())})
    app_log.log("youtube.upload.start")
    return {"ok": True, "authUrl": AUTH_URL + "?" + urllib.parse.urlencode(params)}


def finish(_payload=None):
    """يستبدل الكود بتوكن ويخزنه مشفّر."""
    if not _state.get("started"):
        return {"ok": False, "message": "مفيش عملية ربط شغالة"}
    if _state.get("workspace") and _state["workspace"] != (store.workspace_id(), store.is_legacy_workspace()):
        return {"ok": False, "message": "ربط يوتيوب ده بدأ لمستخدم محلي تاني — ابدأه من حسابك الحالي"}
    for _ in range(120):
        if _state.get("code") or _state.get("error"):
            break
        time.sleep(0.5)
    code = _state.get("code") or ""
    stop()
    if not code:
        return {"ok": False, "message": "الموافقة ما وصلتش — جرّب تاني"}
    client = _client()
    try:
        response = httpx.post(TOKEN_URL, data={
            "client_id": client["id"], "client_secret": client["secret"],
            "code": code, "code_verifier": _state.get("verifier", ""),
            "grant_type": "authorization_code", "redirect_uri": _state.get("redirect", ""),
        }, timeout=30)
        body = response.json()
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "message": str(error)[:200]}
    if not body.get("access_token"):
        return {"ok": False, "message": body.get("error_description") or "جوجل رفضت الكود"}
    _save_tokens(body["access_token"], body.get("refresh_token") or _tokens()["refresh"],
                 body.get("expires_in") or 3600)
    app_log.log("youtube.upload.linked")
    return {"ok": True, "linked": True}


def stop(_payload=None):
    server = _state.get("server")
    if server:
        try:
            server.shutdown()
        except Exception:  # noqa: BLE001
            pass
    _state.update({"server": None, "thread": None, "started": 0})
    return {"ok": True}


def _access_token():
    tokens = _tokens()
    if tokens["access"] and tokens["expires"] > time.time():
        return tokens["access"]
    if not tokens["refresh"]:
        return ""
    client = _client()
    try:
        response = httpx.post(TOKEN_URL, data={
            "client_id": client["id"], "client_secret": client["secret"],
            "refresh_token": tokens["refresh"], "grant_type": "refresh_token"}, timeout=30)
        body = response.json()
    except Exception:  # noqa: BLE001
        return ""
    if body.get("access_token"):
        _save_tokens(body["access_token"], tokens["refresh"], body.get("expires_in") or 3600)
        return body["access_token"]
    return ""


def status(_payload=None):
    tokens = _tokens()
    return {"ok": True, "linked": bool(tokens["refresh"]), "hasClient": bool(_client()["id"]),
            "progress": dict(_progress)}


def upload(payload):
    """رفع resumable: init → مقاطع ٤ ميجا → إعادة المحاولة مرتين عند الانقطاع."""
    payload = payload or {}
    path = (payload.get("media") or "").strip()
    title = (payload.get("title") or "").strip() or "فيديو"
    description = (payload.get("caption") or "").strip()
    privacy = (payload.get("privacy") or "unlisted").strip()
    if not path or not os.path.isfile(path):
        return {"ok": False, "message": "اختار فيديو موجود على الجهاز الأول"}
    token = _access_token()
    if not token:
        return {"ok": False, "needAuth": True,
                "message": "يوتيوب مش مربوط للرفع — اعمل الموافقة مرة واحدة من زرار «اربط يوتيوب للرفع»"}
    size = os.path.getsize(path)
    meta = {"snippet": {"title": title[:100], "description": description[:5000]},
            "status": {"privacyStatus": privacy if privacy in ("public", "unlisted", "private") else "unlisted"}}
    _progress.update({"id": os.path.basename(path), "percent": 0, "state": "starting",
                      "message": "بنبدأ الرفع", "videoId": ""})
    try:
        init = httpx.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                          headers={"Authorization": "Bearer " + token,
                                   "X-Upload-Content-Type": "video/*",
                                   "X-Upload-Content-Length": str(size)},
                          json=meta, timeout=60)
    except Exception as error:  # noqa: BLE001
        _progress.update({"state": "failed", "message": str(error)[:160]})
        return {"ok": False, "message": "تعذر الاتصال بيوتيوب"}
    if init.status_code >= 400:
        body = init.json() if init.content else {}
        message = ((body.get("error") or {}).get("message") or "يوتيوب رفض بدء الرفع")[:200]
        _progress.update({"state": "failed", "message": message})
        return {"ok": False, "message": message}
    session = init.headers.get("location") or ""
    if not session:
        return {"ok": False, "message": "يوتيوب مرجّعش جلسة رفع"}
    offset = 0
    with open(path, "rb") as handle:
        while offset < size:
            handle.seek(offset)
            chunk = handle.read(CHUNK)
            end = offset + len(chunk) - 1
            attempts = 0
            while True:
                try:
                    response = httpx.put(session, content=chunk, timeout=120, headers={
                        "Content-Length": str(len(chunk)),
                        "Content-Range": "bytes %d-%d/%d" % (offset, end, size)})
                    break
                except Exception:  # noqa: BLE001
                    attempts += 1
                    if attempts >= 3:
                        _progress.update({"state": "failed", "message": "الرفع اتقطع"})
                        return {"ok": False, "message": "الرفع اتقطع — جرّب تاني"}
                    time.sleep(2 * attempts)
            if response.status_code in (200, 201):
                body = response.json()
                _progress.update({"state": "done", "percent": 100, "videoId": body.get("id") or "",
                                  "message": "اتنشر"})
                app_log.log("youtube.upload.done", privacy=privacy)
                return {"ok": True, "videoId": body.get("id") or "",
                        "url": "https://www.youtube.com/watch?v=" + (body.get("id") or ""),
                        "privacy": privacy}
            if response.status_code not in (308, 503):
                _progress.update({"state": "failed", "message": "يوتيوب رفض المقطع (%d)" % response.status_code})
                return {"ok": False, "message": "يوتيوب رفض المقطع (%d)" % response.status_code}
            offset = end + 1
            _progress.update({"percent": int(offset * 100 / max(size, 1)),
                              "state": "uploading", "message": "بنرفع…"})
    return {"ok": False, "message": "الرفع خلص من غير رد من يوتيوب"}
