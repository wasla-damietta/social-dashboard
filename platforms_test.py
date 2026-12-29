"""اختبارات كتالوج المنصات وواتساب الشخصي — HOME مؤقت، من غير شبكة."""
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
TMP_HOME = tempfile.mkdtemp(prefix="sc-platforms-home-")
os.environ["HOME"] = TMP_HOME
os.environ["APPDATA"] = TMP_HOME
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

if "httpx" not in sys.modules:
    try:
        import httpx  # noqa: F401
    except ModuleNotFoundError:
        httpx = types.ModuleType("httpx")

        class HTTPError(Exception):
            pass

        httpx.HTTPError = HTTPError
        httpx.request = httpx.get = httpx.post = \
            lambda *a, **k: (_ for _ in ()).throw(HTTPError("offline"))
        sys.modules["httpx"] = httpx

import platforms_api  # noqa: E402
from providers import store  # noqa: E402


class PlatformsTest(unittest.TestCase):
    def setUp(self):
        store.clear_workspace()
        store.save_snapshot({
            "activeProfile": "shared",
            "profiles": [{"id": "shared", "name": "حساباتي"}],
            "accounts": {},
            "publishers": {},
            "plugin_off": [],
            "custom_plugins": [],
        })

    def listing_by_key(self):
        data = platforms_api.listing()
        self.assertTrue(data["ok"])
        return data, {item["key"]: item for item in data["items"]}

    def test_full_catalog_includes_named_groups_and_custom(self):
        data, by_key = self.listing_by_key()
        self.assertGreaterEqual(data["count"], 96)
        for key in (
            "linkedin", "snapchat", "pinterest", "twitch",
            "weibo", "kuaishou", "naver", "zalo", "kakao talk", "line",
            "wechat", "vk", "lemon8",
            "tumblr", "bereal", "clubhouse", "quora", "truth social",
            "nextdoor", "hive", "lemmy", "douyin", "likee", "bigo live",
            "periscope", "xiaohongshu", "whatsapp business",
            "metaads", "gworkspace", "custom_json",
        ):
            self.assertIn(key, by_key, key)
        self.assertEqual([group["key"] for group in data["groups"]],
                         ["global", "regional", "other", "read_only", "custom"])
        self.assertTrue(all(group["keys"] for group in data["groups"]))
        for item in data["items"]:
            for field in ("group", "capabilities", "capabilityBadges", "authMethod",
                          "cost", "approval", "limits", "nextStep", "status",
                          "automaticPublish", "favorite", "recent"):
                self.assertIn(field, item, (item["key"], field))
            self.assertTrue(item["capabilities"], item["key"])
            self.assertTrue(item["nextStep"], item["key"])

    def test_honest_statuses_catalog_manual_read_only_and_youtube(self):
        _data, by_key = self.listing_by_key()
        for key in ("linkedin", "snapchat", "pinterest", "twitch", "weibo",
                    "tumblr", "xiaohongshu", "douyin"):
            self.assertEqual(by_key[key]["status"], "catalog", key)
            self.assertFalse(by_key[key]["automaticPublish"], key)
            self.assertNotIn("publish", by_key[key]["capabilities"], key)
        for key in ("x", "threads", "reddit", "whatsapp"):
            self.assertEqual(by_key[key]["status"], "manual", key)
            self.assertFalse(by_key[key]["automaticPublish"], key)
            self.assertIn("manual", by_key[key]["capabilities"], key)
        for key in ("metaads", "gworkspace"):
            self.assertEqual(by_key[key]["group"], "read_only", key)
            self.assertEqual(by_key[key]["status"], "setup_required", key)
            self.assertIn("read", by_key[key]["capabilities"], key)
            self.assertNotIn("publish", by_key[key]["capabilities"], key)
            self.assertFalse(by_key[key]["automaticPublish"], key)
        youtube = by_key["youtube"]
        self.assertEqual(youtube["status"], "setup_required")
        self.assertIn("publish", youtube["capabilities"])
        self.assertIn("share", youtube["capabilities"])
        self.assertFalse(youtube["automaticPublish"])
        self.assertEqual(by_key["whatsapp business"]["status"], "setup_required")
        self.assertFalse(by_key["whatsapp business"]["automaticPublish"])
        self.assertEqual(by_key["custom_json"]["status"], "setup_required")
        self.assertFalse(by_key["custom_json"]["automaticPublish"])

    def test_configured_disabled_and_catalog_account_do_not_overclaim(self):
        snapshot = store.load_snapshot()
        snapshot["accounts"] = {
            "linkedin": {"handle": "@me", "profile": "shared"},
            "telegram": {"handle": "@chan", "profile": "shared"},
        }
        snapshot["publishers"] = {
            "telegram": {"token": "SECRET_TG_TOKEN", "chat": "@chan"},
            "discord": {"webhook": "SECRET_WEBHOOK"},
            "metaads": {"token": "SECRET_META", "account": "act_1"},
        }
        snapshot["plugin_off"] = ["discord"]
        snapshot["youtube_upload_token"] = {"access": "SECRET_YT"}
        store.save_snapshot(snapshot)

        data, by_key = self.listing_by_key()
        self.assertTrue(by_key["linkedin"]["linked"])
        self.assertEqual(by_key["linkedin"]["status"], "catalog")
        self.assertFalse(by_key["linkedin"]["automaticPublish"])
        self.assertEqual(by_key["telegram"]["status"], "connected")
        self.assertTrue(by_key["telegram"]["automaticPublish"])
        self.assertEqual(by_key["discord"]["status"], "disabled")
        self.assertFalse(by_key["discord"]["automaticPublish"])
        self.assertEqual(by_key["metaads"]["status"], "read_only")
        self.assertFalse(by_key["metaads"]["automaticPublish"])
        self.assertEqual(by_key["youtube"]["status"], "configured")
        self.assertTrue(by_key["youtube"]["automaticPublish"])
        blob = json.dumps(data, ensure_ascii=False)
        for secret in ("SECRET_TG", "SECRET_WEBHOOK", "SECRET_META", "SECRET_YT"):
            self.assertNotIn(secret, blob)

    def test_favorites_and_recent_persist_and_validate(self):
        result = platforms_api.toggle_favorite({"key": "linkedin", "favorite": True})
        self.assertTrue(result["ok"])
        self.assertEqual(result["favorites"], ["linkedin"])
        result = platforms_api.mark_recent({"key": "whatsapp"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["recent"], ["whatsapp"])
        result = platforms_api.mark_recent({"key": "youtube"})
        self.assertEqual(result["recent"], ["youtube", "whatsapp"])

        data, by_key = self.listing_by_key()
        self.assertEqual(data["favorites"], ["linkedin"])
        self.assertEqual(data["recent"], ["youtube", "whatsapp"])
        self.assertTrue(by_key["linkedin"]["favorite"])
        self.assertTrue(by_key["youtube"]["recent"])

        result = platforms_api.toggle_favorite({"key": "linkedin"})
        self.assertTrue(result["ok"])
        self.assertFalse(result["favorite"])
        self.assertFalse(platforms_api.toggle_favorite({"key": "nope"})["ok"])
        self.assertFalse(platforms_api.toggle_favorite(
            {"key": "x", "favorite": "yes"})["ok"])
        self.assertFalse(platforms_api.mark_recent({"key": ""})["ok"])
        self.assertFalse(platforms_api.mark_recent("x")["ok"])

    def test_whatsapp_status_transitions_masking_and_clear(self):
        full_phone = "+201012345678"
        result = platforms_api.set_whatsapp_status(
            {"status": "waiting_pairing", "phone": full_phone})
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "waiting_pairing")
        self.assertEqual(result["phoneHint"], "•••78")
        self.assertNotIn(full_phone, json.dumps(result, ensure_ascii=False))
        with open(store.snapshot_path(), encoding="utf-8") as handle:
            saved = handle.read()
        self.assertNotIn(full_phone, saved)
        self.assertNotIn("201012345678", saved)

        for status in ("linked", "expired", "disconnected"):
            result = platforms_api.set_whatsapp_status({"status": status})
            self.assertTrue(result["ok"], status)
            self.assertEqual(platforms_api.whatsapp_status()["status"], status)
        self.assertEqual(platforms_api.whatsapp_status()["phoneHint"], "")

        result = platforms_api.set_whatsapp_status(
            {"status": "linked", "phoneHint": full_phone})
        self.assertEqual(result["phoneHint"], "•••78")
        data, by_key = self.listing_by_key()
        self.assertEqual(data["whatsappPersonal"]["status"], "linked")
        self.assertEqual(by_key["whatsapp"]["status"], "manual")
        self.assertFalse(by_key["whatsapp"]["automaticPublish"])

        result = platforms_api.clear_whatsapp_session({})
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "not_linked")
        self.assertEqual(result["phoneHint"], "")
        self.assertEqual(store.load_snapshot()["whatsapp_personal"]["status"],
                         "not_linked")

    def test_whatsapp_rejects_secrets_and_bad_input(self):
        for payload in (
            {"status": "linked", "code": "123456"},
            {"status": "linked", "cookies": "session=value"},
            {"status": "linked", "password": "secret"},
            {"status": "linked", "session": "abc"},
            {"status": "bogus"},
            {"status": "linked", "phone": "123"},
            "linked",
        ):
            self.assertFalse(platforms_api.set_whatsapp_status(payload)["ok"], payload)
        self.assertFalse(platforms_api.clear_whatsapp_session(
            {"cookies": "x"})["ok"])
        state = platforms_api.whatsapp_status()
        for field in ("session", "cookies", "code", "password", "token", "phone"):
            self.assertNotIn(field, state)
            self.assertNotIn(field, state["whatsappPersonal"])


class LinkGuideTest(unittest.TestCase):
    def setUp(self):
        store.clear_workspace()
        store.save_snapshot({
            "activeProfile": "shared",
            "profiles": [{"id": "shared", "name": "حساباتي"}],
            "accounts": {}, "publishers": {}, "plugin_off": [],
            "custom_plugins": [],
        })

    def test_guides_by_auth_type(self):
        data = platforms_api.listing()
        by_key = {item["key"]: item for item in data["items"]}
        for item in data["items"]:
            self.assertTrue(item["linkGuide"]["steps"], item["key"])
        self.assertEqual(by_key["whatsapp"]["linkGuide"]["type"], "qr")
        self.assertEqual(by_key["facebook"]["linkGuide"]["type"], "oauth")
        self.assertEqual(by_key["telegram"]["linkGuide"]["type"], "token")
        self.assertEqual(by_key["x"]["linkGuide"]["type"], "manual")
        self.assertEqual(data["alerts"], [])

    def test_whatsapp_expired_alert(self):
        platforms_api.set_whatsapp_status({"status": "expired"})
        data = platforms_api.listing()
        self.assertEqual(len(data["alerts"]), 1)
        self.assertEqual(data["alerts"][0]["action"], "relink")


if __name__ == "__main__":
    unittest.main()
