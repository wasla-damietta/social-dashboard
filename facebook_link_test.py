"""اختبار تسجيل الدخول بفيسبوك (OAuth) من غير شبكة: Graph API مموّهة بالكامل.

بيتحقق من: حفظ App ID/Secret مشفّرين، رابط الموافقة والـstate، تبديل الكود
وتطويل التوكن، الصلاحيات الممنوحة/المرفوضة، الصفحات من غير توكنات في الرد،
اختيار صفحة وحفظها مشفّرة، وفصل OAuth مع الحفاظ على التوكن اليدوي.
"""
import copy
import json
import os
import sys
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

try:
    import httpx  # noqa: F401
except ImportError:  # بيئة الاختبار ممكن ميكونش فيها httpx — بديل بسيط للتمويه
    stub = types.ModuleType("httpx")

    class HTTPError(Exception):
        pass

    stub.HTTPError = HTTPError
    stub.get = stub.post = None
    sys.modules["httpx"] = stub

import facebook_link as fb  # noqa: E402
import secure  # noqa: E402

APP_ID = "1234567890"
APP_SECRET = "APP-SECRET-XYZ"
CODE = "AUTH-CODE-XYZ"
SHORT_TOKEN = "SHORT-USER-TOKEN"
LONG_TOKEN = "LONG-USER-TOKEN"
PAGE_TOKEN = "PAGE-TOKEN-XYZ"
SECRETS = [APP_SECRET, CODE, SHORT_TOKEN, LONG_TOKEN, PAGE_TOKEN]

_snapshot = {}
_logs = []


def reset(snapshot=None):
    global _snapshot
    fb.stop()
    with fb._lock:
        fb._state.update({"state": "", "error": "", "pending": None, "started": 0})
    _snapshot = copy.deepcopy(snapshot or {})
    _logs.clear()


def load_snapshot():
    return copy.deepcopy(_snapshot)


def save_snapshot(data):
    global _snapshot
    _snapshot = copy.deepcopy(data)


fb.store.load_snapshot = load_snapshot
fb.store.save_snapshot = save_snapshot
fb.app_log.log = lambda *args, **kwargs: _logs.append((args, kwargs))


class Response:
    def __init__(self, body):
        self._body = body

    def json(self):
        return copy.deepcopy(self._body)


def graph(long_ok=True, pages=None, declined=("read_insights",),
          token_error=False, calls=None):
    """Graph API مموّهة: بترجع (get, post) وبتسجل النداءات للفحص."""
    if pages is None:
        pages = [{"id": "111", "name": "صفحة أوكسجين", "access_token": PAGE_TOKEN,
                  "tasks": ["CREATE_CONTENT", "MODERATE"]},
                 {"id": "222", "name": "صفحة تانية", "access_token": "PAGE-TOKEN-2",
                  "tasks": ["ANALYZE"]}]

    def post(url, data=None, timeout=None):
        if calls is not None:
            calls.append(("POST", url, dict(data or {})))
        assert url == fb.TOKEN_URL, url
        assert data["client_id"] == APP_ID
        assert data["client_secret"] == APP_SECRET
        assert data["redirect_uri"] == "http://127.0.0.1:53682/facebook/callback"
        assert data["code"] == CODE
        if token_error:
            return Response({"error": {"message": "bad code", "code": 100}})
        return Response({"access_token": SHORT_TOKEN, "token_type": "bearer"})

    def get(url, params=None, timeout=None):
        params = dict(params or {})
        if calls is not None:
            calls.append(("GET", url, params))
        if url == fb.TOKEN_URL:
            assert params["grant_type"] == "fb_exchange_token"
            assert params["fb_exchange_token"] == SHORT_TOKEN
            assert params["client_secret"] == APP_SECRET
            if not long_ok:
                return Response({"error": {"message": "nope", "code": 190}})
            return Response({"access_token": LONG_TOKEN, "token_type": "bearer"})
        expected = LONG_TOKEN if long_ok else SHORT_TOKEN
        assert params["access_token"] == expected, (url, params)
        if url.endswith("/me/permissions"):
            return Response({"data": [
                {"permission": scope,
                 "status": "declined" if scope in declined else "granted"}
                for scope in fb.SCOPES]})
        if url.endswith("/me/accounts"):
            assert params["fields"] == "id,name,access_token,tasks"
            assert params["limit"] == 100
            return Response({"data": pages})
        if url.endswith("/me"):
            assert params["fields"] == "id,name"
            return Response({"id": "999", "name": "محمد"})
        raise AssertionError("رابط غير متوقع: " + url)

    return get, post


def assert_no_secrets(*payloads):
    text = json.dumps(payloads, ensure_ascii=False, default=str)
    for secret in SECRETS + ["PAGE-TOKEN-2"]:
        assert secret not in text, "سرّ اتسرب: " + secret


def begin(state="STATE-123"):
    with fb._lock:
        fb._state.update({"state": state, "started": time.time(),
                          "error": "", "pending": None})
    return state


def approve(**kwargs):
    calls = kwargs.pop("calls", None)
    get, post = graph(calls=calls, **kwargs)
    state = begin()
    with mock.patch.object(fb.httpx, "get", get), \
            mock.patch.object(fb.httpx, "post", post):
        return fb._handle_callback({"state": [state], "code": [CODE]})


def main():
    assert fb.REDIRECT_URI == "http://127.0.0.1:53682/facebook/callback"
    assert fb.SCOPES == ["public_profile", "pages_show_list",
                         "pages_read_engagement", "pages_manage_posts",
                         "pages_manage_engagement", "pages_read_user_content", "read_insights", "pages_messaging"]

    # ---------- حفظ التطبيق: السر مشفّر ومبيظهرش في أي رد ----------
    reset({"activeProfile": "p1"})
    assert fb.save_app({"appId": APP_ID})["ok"] is False  # من غير سرّ
    saved = fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    assert saved["ok"] and saved["app"] == {"id": APP_ID, "hasSecret": True}
    assert saved["redirectUri"] == fb.REDIRECT_URI
    raw = json.dumps(_snapshot)
    assert APP_SECRET not in raw
    assert _snapshot["facebook_oauth_app"]["secret"].startswith(("plain:", "dpapi1:"))
    status = fb.status()
    assert status["linked"] is False and status["connection"] is None
    assert status["app"]["hasSecret"] is True
    assert_no_secrets(saved, status, _logs)
    # سرّ فاضي مع نفس الـID بيحتفظ بالمحفوظ
    assert fb.save_app({"appId": APP_ID, "appSecret": ""})["app"]["hasSecret"]

    # ---------- start/stop الحقيقي على المنفذ الثابت (لو فاضي) ----------
    started = fb.start()
    if started["ok"]:
        parsed = urllib.parse.urlparse(started["authUrl"])
        params = urllib.parse.parse_qs(parsed.query)
        assert parsed.netloc == "www.facebook.com"
        assert parsed.path == "/v21.0/dialog/oauth"
        assert params["client_id"] == [APP_ID]
        assert params["redirect_uri"] == [fb.REDIRECT_URI]
        assert params["response_type"] == ["code"]
        assert params["scope"] == [",".join(fb.SCOPES)]
        assert params["state"] and params["state"][0]
        assert_no_secrets(started)
        # state غلط على المستمع الحقيقي = رفض 400
        try:
            urllib.request.urlopen(
                fb.REDIRECT_URI + "?state=wrong&code=" + CODE, timeout=5)
            raise AssertionError("كان لازم يرفض الـstate الغلط")
        except urllib.error.HTTPError as error:
            assert error.code == 400
            assert CODE not in error.read().decode("utf-8")
        fb.stop()
        print("start/stop: ok")
    else:
        print("start/stop: اتخطى (المنفذ مشغول):", started["message"])

    # ---------- state غلط / إلغاء / مهلة: مفيش تبديل ولا تسريب ----------
    reset({"activeProfile": "p1"})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    begin()
    code, page = fb._handle_callback({"state": ["غلط"], "code": [CODE]})
    assert code == 400 and CODE not in page
    assert fb.pending_status()["pending"] is False
    begin()
    code, page = fb._handle_callback(
        {"state": ["STATE-123"], "error": ["access_denied"]})
    assert code == 200 and "اتلغت" in page
    assert fb.finish()["ok"] is False
    assert "اتلغت" in fb.finish()["message"]
    begin()
    fb._expire("STATE-123")
    assert "مهلة" in fb.pending_status()["message"]
    assert_no_secrets(_logs)

    # ---------- التدفق الكامل: كود → توكن طويل → مستخدم/صلاحيات/صفحات ----------
    reset({"activeProfile": "p1",
           "publishers": {"instagram": secure.seal_account({"token": "IG-TOKEN"})},
           "accounts": {"facebook": {"name": "حساب يدوي", "handle": "manual",
                                     "profile": "p1"},
                        "youtube": {"name": "قناة", "handle": "yt", "profile": "p1"}}})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    calls = []
    code, page = approve(calls=calls)
    assert code == 200 and "اختار الصفحة" in page
    assert [call[0] for call in calls] == ["POST", "GET", "GET", "GET", "GET"]
    pending = fb.pending_status()
    assert pending["ok"] and pending["pending"] is True
    assert pending["user"] == {"id": "999", "name": "محمد"}
    assert pending["declinedScopes"] == ["read_insights"]
    assert "pages_show_list" in pending["grantedScopes"]
    assert pending["pages"] == [
        {"id": "111", "name": "صفحة أوكسجين", "tasks": ["CREATE_CONTENT", "MODERATE"]},
        {"id": "222", "name": "صفحة تانية", "tasks": ["ANALYZE"]}]
    assert "read_insights" in pending["warning"]
    assert fb.finish()["pending"] is True
    # التوكنات في الذاكرة بس: لا في الرد ولا اللوج ولا الـsnapshot
    assert_no_secrets(pending, page, _logs, _snapshot)
    assert "facebook_oauth" not in _snapshot

    # ---------- اختيار صفحة: حفظ مشفّر + الحفاظ على الباقي ----------
    assert fb.select_page({"pageId": "404"})["ok"] is False
    chosen = fb.select_page({"pageId": "111"})
    assert chosen["ok"] and chosen["accountKey"] == "facebook#111"  # اليدوي محفوظ
    assert chosen["connection"]["pageName"] == "صفحة أوكسجين"
    assert chosen["connection"]["source"] == "oauth"
    assert_no_secrets(chosen, _logs, _snapshot)
    oauth = secure.open_account(_snapshot["facebook_oauth"])
    assert oauth["user_id"] == "999" and oauth["page_id"] == "111"
    assert oauth["token"] == PAGE_TOKEN and oauth["user_token"] == LONG_TOKEN
    assert oauth["source"] == "oauth" and oauth["connected_at"]
    assert "pages_show_list" in oauth["scopes"]
    assert _snapshot["facebook_oauth"]["token"].startswith(("plain:", "dpapi1:"))
    assert _snapshot["facebook_oauth"]["user_token"].startswith(("plain:", "dpapi1:"))
    publisher = secure.open_account(_snapshot["publishers"]["facebook"])
    assert publisher == {"token": PAGE_TOKEN, "page": "111",
                         "page_name": "صفحة أوكسجين", "source": "oauth"}
    assert secure.open_account(_snapshot["publishers"]["instagram"])["token"] == "IG-TOKEN"
    marker = _snapshot["accounts"]["facebook#111"]
    assert marker["name"] == "صفحة أوكسجين" and marker["handle"] == "111"
    assert marker["profile"] == "p1" and marker["source"] == "oauth"
    assert "token" not in marker and "user_token" not in marker
    assert _snapshot["accounts"]["facebook"]["handle"] == "manual"
    assert _snapshot["accounts"]["youtube"]["handle"] == "yt"
    assert fb.pending_status()["pending"] is False  # المعلّق اتمسح
    status = fb.status()
    assert status["linked"] is True
    assert status["connection"]["pageId"] == "111"
    assert status["publisher"] == {"configured": True, "source": "oauth",
                                   "pageId": "111", "pageName": "صفحة أوكسجين"}
    assert_no_secrets(status)

    # ---------- فصل OAuth: اليدوي والباقي بيفضلوا ----------
    gone = fb.disconnect()
    assert gone["ok"] and gone["disconnected"] is True
    assert gone["manualPreserved"] is False  # مفيش يدوي أصلًا في الناشر
    assert "facebook_oauth" not in _snapshot
    assert "facebook" not in _snapshot["publishers"]
    assert "instagram" in _snapshot["publishers"]
    assert "facebook#111" not in _snapshot["accounts"]
    assert _snapshot["accounts"]["facebook"]["handle"] == "manual"
    assert fb.status()["linked"] is False

    # توكن يدوي في الناشر + OAuth محفوظ: الفصل بيحافظ على اليدوي
    reset({"activeProfile": "p1",
           "facebook_oauth": secure.seal_account(
               {"page_id": "111", "token": PAGE_TOKEN, "source": "oauth"}),
           "publishers": {"facebook": secure.seal_account(
               {"token": "MANUAL-TOKEN", "page": "555"})},
           "accounts": {"facebook": {"name": "صفحة", "handle": "111",
                                     "profile": "p1", "source": "oauth"}}})
    gone = fb.disconnect()
    assert gone["disconnected"] is True and gone["manualPreserved"] is True
    assert secure.open_account(_snapshot["publishers"]["facebook"]) == {
        "token": "MANUAL-TOKEN", "page": "555"}
    assert "facebook" not in _snapshot["accounts"]  # علامة OAuth بس اللي اتشالت
    assert "MANUAL-TOKEN" not in json.dumps(gone, ensure_ascii=False)

    # ---------- تطويل التوكن فشل: رجوع للقصير مع تحذير ----------
    reset({"activeProfile": "shared"})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    code, _page = approve(long_ok=False, declined=())
    assert code == 200
    pending = fb.pending_status()
    assert "التوكن القصير" in pending["warning"]
    assert pending["declinedScopes"] == []
    chosen = fb.select_page({"page_id": "222"})
    assert chosen["ok"] and chosen["accountKey"] == "facebook"
    oauth = secure.open_account(_snapshot["facebook_oauth"])
    assert oauth["user_token"] == SHORT_TOKEN and oauth["page_id"] == "222"
    assert _snapshot["accounts"]["facebook"]["profile"] == "shared"

    # ---------- مفيش صفحات: رسالة واضحة والاختيار بيفشل ----------
    reset({"activeProfile": "p1"})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    code, page = approve(pages=[])
    assert code == 200 and "مفيش صفحات" in page
    pending = fb.pending_status()
    assert pending["pending"] is True and pending["pages"] == []
    assert "مفيش صفحات" in pending["message"]
    assert fb.select_page({"pageId": "111"})["ok"] is False
    assert_no_secrets(pending, _snapshot)

    # ---------- خطأ تبديل الكود: عربي، من غير كود/سرّ ----------
    reset({"activeProfile": "p1"})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    code, page = approve(token_error=True)
    assert code == 502 and "رفض كود الموافقة" in page
    result = fb.finish()
    assert result["ok"] is False and "رفض كود الموافقة" in result["message"]
    assert_no_secrets(result, page, _logs, _snapshot)

    # ---------- اختيار معلّق منتهي ----------
    reset({"activeProfile": "p1"})
    fb.save_app({"appId": APP_ID, "appSecret": APP_SECRET})
    approve(declined=())
    with fb._lock:
        fb._state["pending"]["created"] = time.time() - fb.PENDING_TTL_SECONDS - 1
    assert fb.pending_status()["pending"] is False
    assert "مهلة اختيار الصفحة" in fb.pending_status()["message"]
    assert fb.select_page({"pageId": "111"})["ok"] is False

    fb.stop()
    print("facebook_link_test: كل الاختبارات عدّت ✅")


if __name__ == "__main__":
    main()
