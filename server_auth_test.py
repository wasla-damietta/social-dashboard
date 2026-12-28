"""تكامل السيرفر: دخول محلي، أدوار، عزل مساحات، ومسارات Muse/فيسبوك."""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HOME = tempfile.mkdtemp(prefix="sc-server-auth-")
os.environ["HOME"] = HOME
os.environ["SIDECAR_TOKEN"] = "test-sidecar-token"
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

import server  # noqa: E402
from providers import store  # noqa: E402


def call(base, path, method="GET", payload=None, session=""):
    data = json.dumps(payload or {}).encode() if method == "POST" else None
    request = urllib.request.Request(base + path, data=data, method=method)
    request.add_header("x-sidecar-token", "test-sidecar-token")
    request.add_header("content-type", "application/json")
    if session:
        request.add_header("x-local-session", session)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode())


def main():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    try:
        code, health = call(base, "/health")
        assert code == 200 and health["setupRequired"] and "keys" not in health, health
        code, denied = call(base, "/accounts")
        assert code == 401 and not denied["ok"], denied

        code, owner = call(base, "/auth/setup", "POST", {
            "username": "owner", "displayName": "المالك",
            "email": "owner@example.com", "password": "owner-password-123"})
        assert code == 200 and owner["ok"] and owner["user"]["role"] == "owner", owner
        owner_token = owner["sessionToken"]
        assert "password" not in json.dumps(owner).lower().replace("password-123", "")

        code, made = call(base, "/auth/users/create", "POST", {
            "username": "viewer", "displayName": "مشاهد", "role": "viewer",
            "password": "viewer-password-123"}, owner_token)
        assert made["ok"], made
        code, account = call(base, "/accounts/add", "POST", {
            "platform": "facebook", "handle": "owner-page", "name": "صفحة المالك",
            "profile": "*"}, owner_token)
        assert account["ok"] and account["items"][0]["profile"] == owner["user"]["profileId"], account

        code, viewer = call(base, "/auth/login", "POST", {
            "username": "viewer", "password": "viewer-password-123"})
        assert viewer["ok"], viewer
        viewer_token = viewer["sessionToken"]
        code, isolated = call(base, "/accounts", session=viewer_token)
        assert code == 200 and isolated["items"] == [], isolated
        for path, payload in (("/keys", {"provider": "muse", "value": "x"}),
                              ("/publish", {"text": "x"}),
                              ("/facebook/app", {"appId": "1", "appSecret": "x"}),
                              ("/orchestrate", {"command": "اعمل مهمة"})):
            code, result = call(base, path, "POST", payload, viewer_token)
            assert code == 403 and not result["ok"], (path, code, result)

        code, registry = call(base, "/manager/registry", session=viewer_token)
        assert registry["ok"] and registry["items"], registry.keys()
        external = [x for x in registry["items"] if x.get("key") in ("runway", "canva", "github")]
        assert external and all(not x.get("connected") for x in external), external
        code, facebook = call(base, "/facebook/status", session=owner_token)
        assert facebook["redirectUri"] == "http://127.0.0.1:53682/facebook/callback", facebook
        code, locked = call(base, "/settings/profile", "POST", {"id": "*"}, owner_token)
        assert not locked["ok"], locked
        code, audit = call(base, "/auth/audit", "POST", {}, owner_token)
        assert audit["ok"] and audit["items"], audit
        assert "owner-password" not in json.dumps(audit)
        print("server_auth_test: PASS")
    finally:
        httpd.shutdown()
        httpd.server_close()
        store.clear_workspace()


if __name__ == "__main__":
    main()
