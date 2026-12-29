"""اختبارات مركز الربط والاكتشاف — من غير شبكة أو بيانات اعتماد حقيقية."""
import copy
import json
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

if "httpx" not in sys.modules:
    httpx = types.ModuleType("httpx")

    class HTTPError(Exception):
        pass

    httpx.HTTPError = HTTPError
    httpx.request = httpx.get = httpx.post = \
        lambda *a, **k: (_ for _ in ()).throw(HTTPError("offline"))
    sys.modules["httpx"] = httpx

import connection_center as cc  # noqa: E402
import secure  # noqa: E402

ADMIN = {"id": "u1", "role": "admin", "profileId": "p1"}
OWNER = {"id": "u0", "role": "owner", "profileId": "p1"}
EDITOR = {"id": "u2", "role": "editor", "profileId": "p1"}
VIEWER = {"id": "u3", "role": "viewer", "profileId": "p1"}

CUSTOM_SPEC = {
    "name": "موقعي", "kind": "api", "limit": 500,
    "fields": [{"name": "token", "label": "رمز الوصول", "secret": True}],
    "request": {"url": "https://api.example.com/posts",
                "headers": {"authorization": "Bearer {token}"},
                "body": {"content": "{text}"}},
}


def snapshot():
    return {
        "activeProfile": "p1",
        "publishers": {
            "telegram": {"token": "SECRET_TG_TOKEN", "chat": "@chan"},
            "discord": {"webhook": "https://discord.com/api/webhooks/SECRET"},
        },
        "plugin_off": ["discord"],
        "accounts": {},
        "custom_plugins": [copy.deepcopy(CUSTOM_SPEC)],
        "links": {"tiktok": {"at": "2026-12-28 10:00", "handle": "@me",
                             "how": "تأكيد يدوي"}},
        "facebook_oauth_app": secure.seal_account(
            {"id": "12345", "secret": "SECRET_APP_SECRET"}),
        "google_client": secure.seal_account(
            {"id": "client-id", "secret": "SECRET_GOOGLE_SECRET"}),
    }


KEYS = {"muse": [{"label": "k", "key": "SECRET_MUSE_KEY"}],
        "runway": [{"label": "k", "key": "SECRET_RUNWAY_KEY"}]}


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.snap = snapshot()
        self.cat = cc.catalog(ADMIN, snapshot=self.snap, keys=copy.deepcopy(KEYS))
        self.by_id = {item["id"]: item for item in self.cat["items"]}

    def test_routes_distinguish_real_from_catalog(self):
        self.assertEqual(self.by_id["plugin:facebook"]["route"], "oauth_external")
        self.assertEqual(self.by_id["oauth:youtube"]["route"], "oauth_external")
        self.assertEqual(self.by_id["plugin:tiktok"]["route"], "secure_key")
        self.assertEqual(self.by_id["plugin:instagram"]["route"], "secure_key")
        self.assertEqual(self.by_id["plugin:gworkspace"]["route"], "secure_key")
        self.assertEqual(self.by_id["plugin:x"]["route"], "share_only")
        self.assertEqual(self.by_id["platform:tiktok"]["route"],
                         "browser_session_manual")
        self.assertEqual(self.by_id["provider:muse"]["route"], "secure_key")
        self.assertEqual(self.by_id["provider:groq"]["route"], "catalog_only")
        for key in ("runway", "canva", "vidiq", "meta_ai", "github"):
            item = self.by_id["external:" + key]
            self.assertEqual(item["route"], "setup_required", key)
            self.assertFalse(item["connected"], key)
            self.assertFalse(item["metadata"]["outsideAppConnectionTransfers"])

    def test_browser_policy_external_login_internal_management(self):
        facebook = self.by_id["plugin:facebook"]
        self.assertEqual(facebook["browserMode"], "external")
        self.assertEqual(facebook["loginBrowser"], "external")
        self.assertEqual(facebook["managementBrowser"], "internal")
        tiktok = self.by_id["plugin:tiktok"]
        self.assertEqual(tiktok["browserMode"], "secure_form")
        self.assertEqual(tiktok["loginBrowser"], "external")
        self.assertEqual(self.cat["browserPolicy"]["login"], "external")
        self.assertEqual(self.cat["browserPolicy"]["management"], "internal")

    def test_status_detection_and_honest_verification(self):
        telegram = self.by_id["plugin:telegram"]
        self.assertTrue(telegram["configured"])
        self.assertEqual(telegram["verification"], "configured_unverified")
        self.assertEqual(telegram["health"]["state"], "configured_unverified")
        self.assertIsNone(telegram["health"]["reconnectRequired"])
        mark = self.by_id["platform:tiktok"]
        self.assertFalse(mark["connected"])  # علامة يدوية مش اتصال API
        self.assertEqual(mark["verification"], "manual_mark_unverified")
        self.assertTrue(mark["sessionMark"]["marked"])
        self.assertFalse(mark["sessionMark"]["verified"])
        facebook = self.by_id["plugin:facebook"]
        self.assertTrue(facebook["detail"]["appConfigured"])
        self.assertFalse(facebook["detail"]["oauthConnected"])
        youtube = self.by_id["oauth:youtube"]
        self.assertTrue(youtube["detail"]["clientConfigured"])
        self.assertFalse(youtube["connected"])
        custom = [i for i in self.cat["items"] if i["route"] == "custom_json"]
        self.assertTrue(custom)

    def test_no_secrets_anywhere_in_catalog(self):
        blob = json.dumps(self.cat, ensure_ascii=False)
        for secret in ("SECRET_TG_TOKEN", "SECRET_MUSE_KEY", "SECRET_RUNWAY_KEY",
                       "SECRET_APP_SECRET", "SECRET_GOOGLE_SECRET",
                       "webhooks/SECRET"):
            self.assertNotIn(secret, blob)

    def test_viewer_actions_disabled(self):
        viewer_cat = cc.catalog(VIEWER, snapshot=snapshot(),
                                keys=copy.deepcopy(KEYS))
        facebook = next(i for i in viewer_cat["items"]
                        if i["id"] == "plugin:facebook")
        connect = next(a for a in facebook["actions"] if a["id"] == "connect")
        self.assertFalse(connect["enabled"])
        self.assertFalse(connect["safeToAutoRun"])
        self.assertFalse(facebook["usableWithApproval"])


class IntentTest(unittest.TestCase):
    def test_arabic_connect_intents(self):
        cases = [
            ("اربط يوتيوب", "oauth:youtube", "oauth_external", "external"),
            ("اربط فيسبوك", "plugin:facebook", "oauth_external", "external"),
            ("وصّل تيك توك", "plugin:tiktok", "secure_key", "secure_form"),
            ("اربط انستجرام", "plugin:instagram", "secure_key", "secure_form"),
            ("connect telegram", "plugin:telegram", "secure_key", "secure_form"),
            ("اربط كانفا", "external:canva", "setup_required", "internal"),
        ]
        for text, target, route, browser in cases:
            intent = cc.parse_intent(text, ADMIN)
            self.assertEqual(intent["action"], "connect", text)
            self.assertEqual(intent["targetId"], target, text)
            self.assertEqual(intent["route"], route, text)
            self.assertEqual(intent["browserMode"], browser, text)
            self.assertEqual(intent["requiredRole"], "admin", text)
            self.assertTrue(intent["approvalRequired"], text)
            self.assertFalse(intent["safeToAutoRun"], text)
            self.assertTrue(intent["nextStep"], text)

    def test_reconnect_test_disconnect_status_discover(self):
        self.assertEqual(cc.parse_intent("عيد الربط لفيسبوك", ADMIN)["action"],
                         "reconnect")
        test = cc.parse_intent("اختبر تيك توك", EDITOR)
        self.assertEqual(test["action"], "test")
        self.assertEqual(test["requiredRole"], "editor")
        self.assertTrue(test["safeToAutoRun"])
        viewer_test = cc.parse_intent("اختبر تيك توك", VIEWER)
        self.assertFalse(viewer_test["roleAllowed"])
        self.assertFalse(viewer_test["safeToAutoRun"])
        disconnect = cc.parse_intent("افصل فيسبوك", ADMIN)
        self.assertEqual(disconnect["action"], "disconnect")
        self.assertTrue(disconnect["approvalRequired"])
        self.assertFalse(disconnect["safeToAutoRun"])
        status = cc.parse_intent("حالة يوتيوب ايه؟", VIEWER)
        self.assertEqual(status["action"], "status")
        self.assertTrue(status["safeToAutoRun"])
        discover = cc.parse_intent("اكتشف أدوات جديدة", VIEWER)
        self.assertEqual(discover["action"], "discover")
        self.assertTrue(discover["safeToAutoRun"])
        manage = cc.parse_intent("افتح إدارة فيسبوك", EDITOR)
        self.assertEqual(manage["action"], "open_management")
        self.assertEqual(manage["browserMode"], "internal")

    def test_google_ambiguous_candidates(self):
        intent = cc.parse_intent("اربط جوجل", ADMIN)
        self.assertFalse(intent["ok"])
        self.assertEqual({c["id"] for c in intent["candidates"]},
                         {"oauth:youtube", "plugin:gworkspace"})

    def test_secret_in_chat_rejected_and_redacted(self):
        for text in ("اربط فيسبوك كلمة السر هي hunter2secret",
                     "token: abcdefgh12345678",
                     "ده المفتاح sk-abcdefghijklmnopqrstuvwxyz1234",
                     "كود التحقق 123456"):
            intent = cc.parse_intent(text, ADMIN)
            self.assertFalse(intent["ok"], text)
            self.assertEqual(intent["action"], "rejected_secret", text)
            self.assertTrue(intent["secretDetected"], text)
            self.assertIn("[محذوف]", intent["redactedText"], text)
            blob = json.dumps(intent, ensure_ascii=False)
            for secret in ("hunter2secret", "abcdefgh12345678",
                           "sk-abcdefghijklmnopqrstuvwxyz1234", "123456"):
                self.assertNotIn(secret, blob, text)

    def test_plain_words_not_secret(self):
        self.assertEqual(cc.scan_secrets("التوكن انتهى ولازم أعيد الربط"), [])
        self.assertEqual(cc.scan_secrets("اربط فيسبوك بالتوكن"), [])


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.snap = snapshot()

    def plan(self, item, action, actor=ADMIN, **kwargs):
        return cc.plan_connection(item, action, actor,
                                  snapshot=copy.deepcopy(self.snap),
                                  keys=copy.deepcopy(KEYS), **kwargs)

    def test_facebook_start_external_then_select_page(self):
        plan = self.plan("plugin:facebook", "connect")
        self.assertEqual(plan["descriptor"]["endpoint"], "/facebook/start")
        self.assertEqual(plan["browserMode"], "external")
        self.assertTrue(plan["approvalRequired"])
        self.assertFalse(plan["safeToAutoRun"])
        self.assertIn("موافقة", plan["blockedReason"])
        approved = self.plan("plugin:facebook", "connect", approved=True)
        self.assertEqual(approved["blockedReason"], "")
        self.assertFalse(approved["safeToAutoRun"])  # موافقة المستخدم لسه
        pending = self.plan("plugin:facebook", "connect",
                            context={"facebookPending": True})
        self.assertEqual(pending["descriptor"]["endpoint"],
                         "/facebook/select-page")
        self.assertEqual(pending["browserMode"], "internal")

    def test_facebook_without_app_asks_secure_form_first(self):
        snap = snapshot()
        snap.pop("facebook_oauth_app")
        plan = cc.plan_connection("plugin:facebook", "connect", ADMIN,
                                  snapshot=snap, keys={})
        self.assertEqual(plan["descriptor"]["endpoint"], "/facebook/app")
        self.assertEqual(plan["browserMode"], "secure_form")
        fields = {f["name"] for f in plan["descriptor"]["payloadFields"]}
        self.assertEqual(fields, {"appId", "appSecret"})

    def test_youtube_oauth_and_separate_upload_approval(self):
        plan = self.plan("oauth:youtube", "connect")
        self.assertEqual(plan["descriptor"]["endpoint"], "/google/link/start")
        self.assertEqual(plan["browserMode"], "external")
        upload = self.plan("oauth:youtube", "enable_write", actor=EDITOR)
        self.assertEqual(upload["descriptor"]["endpoint"],
                         "/youtube/upload/start")
        self.assertFalse(upload["roleAllowed"])
        self.assertIn("admin", upload["blockedReason"])

    def test_secure_key_and_role_gates(self):
        plan = self.plan("plugin:tiktok", "connect")
        self.assertEqual(plan["descriptor"]["endpoint"], "/publishers/creds")
        self.assertEqual(plan["descriptor"]["kind"], "secure_form")
        self.assertEqual(plan["browserMode"], "secure_form")
        viewer = self.plan("plugin:tiktok", "connect", actor=VIEWER,
                           approved=True)
        self.assertFalse(viewer["roleAllowed"])
        self.assertIn("admin", viewer["blockedReason"])
        editor = self.plan("plugin:tiktok", "connect", actor=EDITOR,
                           approved=True)
        self.assertFalse(editor["roleAllowed"])

    def test_test_and_status_safe_for_allowed_roles(self):
        test = self.plan("plugin:telegram", "test", actor=EDITOR)
        self.assertTrue(test["safeToAutoRun"])
        self.assertFalse(test["approvalRequired"])
        status = self.plan("plugin:facebook", "status", actor=VIEWER)
        self.assertTrue(status["safeToAutoRun"])

    def test_catalog_only_plan_is_honest(self):
        plan = self.plan("external:runway", "connect", approved=True)
        self.assertEqual(plan["route"], "setup_required")
        self.assertFalse(plan["descriptor"]["enabled"])
        self.assertFalse(plan["safeToAutoRun"])
        self.assertIn("غير متاح", plan["blockedReason"])

    def test_internal_management_descriptor(self):
        result = cc.internal_management("plugin:facebook", EDITOR,
                                        snapshot=snapshot(), keys={})
        self.assertTrue(result["ok"])
        self.assertEqual(result["browserMode"], "internal")
        self.assertIn("business.facebook.com", result["url"])


class UrlValidationTest(unittest.TestCase):
    def test_official_oauth_url_allowed(self):
        url = ("https://www.facebook.com/v21.0/dialog/oauth?client_id=1"
               "&state=xyz&redirect_uri="
               "http%3A%2F%2F127.0.0.1%3A53682%2Ffacebook%2Fcallback")
        result = cc.validate_external_url(url, "facebook")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["allowlisted"])

    def test_rejects_phishing_and_bad_schemes(self):
        for url, item in [
                ("https://facebook.com.evil.com/login", "facebook"),
                ("https://evilfacebook.com/login", "facebook"),
                ("javascript:alert(1)", "facebook"),
                ("data:text/html;base64,SGVsbG8=", None),
                ("file:///etc/passwd", None),
                ("https://user:pass@facebook.com/", "facebook"),
                ("http://www.facebook.com/login", "facebook")]:
            self.assertFalse(cc.validate_external_url(url, item)["ok"], url)

    def test_loopback_only_exact_app_urls(self):
        self.assertTrue(cc.validate_external_url(
            "http://127.0.0.1:53682/facebook/callback")["ok"])
        self.assertTrue(cc.validate_external_url(
            "http://127.0.0.1:49152/?t=abc", purpose="secure_form")["ok"])
        self.assertFalse(cc.validate_external_url(
            "http://127.0.0.1:9999/admin")["ok"])
        self.assertFalse(cc.validate_external_url(
            "http://localhost:53682/facebook/callback")["ok"])

    def test_ssrf_public_url(self):
        for url in ("https://127.0.0.1/admin", "https://10.0.0.5/",
                    "https://192.168.1.1/", "https://169.254.169.254/latest/",
                    "https://[::1]/", "https://metadata.google.internal/",
                    "https://service.local/", "https://intranet/",
                    "https://example.com:8443/", "https://example.com/?token=x"):
            self.assertFalse(cc.validate_public_url(url)["ok"], url)
        self.assertTrue(cc.validate_public_url(
            "https://developers.facebook.com/docs/")["ok"])


class DiscoveryTest(unittest.TestCase):
    def test_curated_catalog_is_discovery_only(self):
        result = cc.discovery_catalog(actor=VIEWER)
        self.assertFalse(result["liveInternetSearch"])
        self.assertGreaterEqual(result["count"], 10)
        for item in result["items"]:
            self.assertEqual(item["route"], "catalog_only")
            self.assertFalse(item["connected"])
            self.assertFalse(item["metadata"]["integrationClaimed"])
            self.assertTrue(item["officialUrl"].startswith("https://"))
            self.assertIn("pricing", item["metadata"])
            self.assertIn("security", item["metadata"])

    def test_inspect_url_no_network(self):
        ok = cc.inspect_discovery_input("https://developers.notion.com/", ADMIN)
        self.assertTrue(ok["ok"])
        self.assertFalse(ok["networkCalled"])
        bad = cc.inspect_discovery_input("https://127.0.0.1/admin", ADMIN)
        self.assertFalse(bad["ok"])
        secret = cc.inspect_discovery_input(
            "https://example.com/?access_token=supersecretvalue", ADMIN)
        self.assertFalse(secret["ok"])
        self.assertNotIn("supersecretvalue",
                         json.dumps(secret, ensure_ascii=False))

    def test_custom_spec_draft_validation(self):
        draft = cc.draft_custom_plugin(copy.deepcopy(CUSTOM_SPEC), ADMIN)
        self.assertTrue(draft["ok"], draft)
        self.assertEqual(draft["status"], "pending_approval")
        self.assertFalse(draft["enabled"])
        self.assertEqual(draft["destinationHost"], "api.example.com")
        self.assertTrue(any("api.example.com" in line
                            for line in draft["describe"]))
        bad = copy.deepcopy(CUSTOM_SPEC)
        bad["request"]["url"] = "https://127.0.0.1/posts"
        self.assertFalse(cc.draft_custom_plugin(bad, ADMIN)["ok"])
        literal = copy.deepcopy(CUSTOM_SPEC)
        literal["request"]["headers"]["authorization"] = \
            "Bearer literal-secret-value-123"
        rejected = cc.draft_custom_plugin(literal, ADMIN)
        self.assertFalse(rejected["ok"])
        self.assertNotIn("literal-secret-value-123",
                         json.dumps(rejected, ensure_ascii=False))

    def test_openapi_draft(self):
        document = {
            "openapi": "3.0.0", "info": {"title": "خدمتي"},
            "servers": [{"url": "https://api.example.com"}],
            "paths": {"/posts": {"post": {"requestBody": {"content": {
                "application/json": {"schema": {"properties": {
                    "content": {"type": "string"}}}}}}}}},
        }
        result = cc.inspect_discovery_input(json.dumps(document), ADMIN)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["kind"], "openapi")
        self.assertEqual(result["draft"]["spec"]["request"]["url"],
                         "https://api.example.com/posts")
        self.assertFalse(result["draft"]["enabled"])

    def test_install_disabled_until_separate_enable_approval(self):
        data = {"custom_plugins": [], "plugin_off": []}
        denied = cc.install_custom_plugin(
            copy.deepcopy(CUSTOM_SPEC), EDITOR, approved=True,
            snapshot=data, persist=False)
        self.assertFalse(denied["ok"])
        self.assertEqual(data["custom_plugins"], [])
        no_approval = cc.install_custom_plugin(
            copy.deepcopy(CUSTOM_SPEC), ADMIN, approved=False,
            snapshot=data, persist=False)
        self.assertFalse(no_approval["ok"])
        self.assertEqual(data["custom_plugins"], [])
        installed = cc.install_custom_plugin(
            copy.deepcopy(CUSTOM_SPEC), OWNER, approved=True,
            snapshot=data, persist=False)
        self.assertTrue(installed["ok"], installed)
        self.assertFalse(installed["enabled"])
        self.assertIn(installed["pluginKey"], data["plugin_off"])
        self.assertEqual(len(data["custom_plugins"]), 1)
        enable_no = cc.set_custom_plugin_enabled(
            installed["pluginKey"], True, ADMIN, approved=False,
            snapshot=data, persist=False)
        self.assertFalse(enable_no["ok"])
        self.assertIn(installed["pluginKey"], data["plugin_off"])
        enable_yes = cc.set_custom_plugin_enabled(
            installed["pluginKey"], True, ADMIN, approved=True,
            snapshot=data, persist=False)
        self.assertTrue(enable_yes["ok"])
        self.assertNotIn(installed["pluginKey"], data["plugin_off"])

    def test_probe_requires_approval_and_uses_mock(self):
        calls = []

        def fetcher(url, timeout, max_bytes):
            calls.append((url, timeout, max_bytes))
            return {"statusCode": 200, "body": b"hello",
                    "contentType": "text/html"}

        denied = cc.probe_public_url("https://example.com/docs", ADMIN,
                                     approved=False, fetcher=fetcher)
        self.assertFalse(denied["ok"])
        self.assertEqual(calls, [])
        viewer = cc.probe_public_url("https://example.com/docs", VIEWER,
                                     approved=True, fetcher=fetcher)
        self.assertFalse(viewer["ok"])
        self.assertEqual(calls, [])
        ok = cc.probe_public_url("https://example.com/docs", ADMIN,
                                 approved=True, fetcher=fetcher)
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["statusCode"], 200)
        self.assertEqual(len(calls), 1)
        self.assertFalse(ok["credentialsSent"])
        self.assertFalse(ok["followRedirects"])
        ssrf = cc.probe_public_url("https://169.254.169.254/", ADMIN,
                                   approved=True, fetcher=fetcher)
        self.assertFalse(ssrf["ok"])
        self.assertEqual(len(calls), 1)

    def test_audit_event_sanitizes(self):
        event = cc.audit_event("connection.connect", ADMIN, "plugin:tiktok",
                               "planned",
                               {"token": "SECRET_VALUE", "note": "ok"})
        blob = json.dumps(event, ensure_ascii=False)
        self.assertNotIn("SECRET_VALUE", blob)
        self.assertEqual(event["role"], "admin")


class LinkGuideHealthTest(unittest.TestCase):
    def setUp(self):
        self.cat = cc.catalog(actor=ADMIN, snapshot=snapshot(), keys=KEYS)
        self.by_id = {item["id"]: item for item in self.cat["items"]}

    def test_every_item_has_arabic_guide_and_health_label(self):
        for item in self.cat["items"]:
            guide = item["linkGuide"]
            self.assertIn(guide["type"],
                          ("oauth", "token", "qr", "manual", "catalog"))
            self.assertTrue(guide["steps"], item["id"])
            self.assertTrue(item["health"]["label"], item["id"])
            self.assertIn(item["health"]["severity"],
                          ("ok", "warn", "danger", "muted"))

    def test_guide_types_match_route(self):
        self.assertEqual(self.by_id["plugin:facebook"]["linkGuide"]["type"],
                         "oauth")
        self.assertEqual(self.by_id["oauth:youtube"]["linkGuide"]["type"],
                         "oauth")
        self.assertEqual(self.by_id["plugin:tiktok"]["linkGuide"]["type"],
                         "token")
        self.assertEqual(self.by_id["plugin:x"]["linkGuide"]["type"],
                         "manual")
        self.assertEqual(self.by_id["provider:groq"]["linkGuide"]["type"],
                         "catalog")
        blob = json.dumps(self.cat, ensure_ascii=False)
        self.assertNotIn("SECRET_TG_TOKEN", blob)
        self.assertNotIn("SECRET_APP_SECRET", blob)

    def test_alerts_and_counts_present(self):
        self.assertIn("alerts", self.cat)
        self.assertEqual(self.cat["counts"]["needsAttention"],
                         len(self.cat["alerts"]))
        for alert in self.cat["alerts"]:
            self.assertTrue(alert["label"])
            self.assertIn(alert["action"], ("relink", "test", "connect", ""))


if __name__ == "__main__":
    unittest.main()
