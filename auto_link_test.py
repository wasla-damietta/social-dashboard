"""انحدار الربط الآلي: الشات وبحث الأوامر لازم يفتحوا خطوة الربط فعلاً.

السبب الجذري اللي اتصلح: الخادم بيحط externalUrl/section على كائن
``linking``، والواجهة كانت بتقراهم من الرد/descriptor فما بيحصلش حاجة؛
وبحث الأوامر «اربط يوتيوب» كان بيعبّي حقل مهمة المدير من غير تنفيذ.
"""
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


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class RendererAutoLinkTest(unittest.TestCase):
    def test_chat_reads_linking_level_fields(self):
        app = read("electron", "renderer", "app.js")
        self.assertIn("linking.externalUrl", app)
        self.assertIn("linking.section", app)
        self.assertIn("linking.internalUrl", app)

    def test_command_search_executes_link_intent(self):
        app = read("electron", "renderer", "app.js")
        hub = read("electron", "renderer", "hub.js")
        self.assertIn("connection-intent-input", hub)
        self.assertIn("connection-intent-btn", hub)
        self.assertIn(".connection-intent-input", app)
        self.assertIn("linkBtn.click()", app)

    def test_hub_opens_internal_url(self):
        hub = read("electron", "renderer", "hub.js")
        self.assertIn("result.internalUrl", hub)


class ServerPlanResultTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server  # noqa: PLC0415
        cls.server = server
        cls.user = {"id": "u0", "role": "owner", "profileId": "p1"}

    def test_failed_plan_reply_is_honest_not_a_promise(self):
        intent = {"targetId": "plugin:does-not-exist", "action": "connect",
                  "nextStep": "هجهّز تدفق الربط"}
        result = self.server._connection_plan_result(
            intent, self.user, approved=True)
        self.assertFalse(result["plan"]["ok"])
        self.assertIn("مش موجود", result["reply"])
        self.assertNotIn("externalUrl", result)
        self.assertNotIn("section", result)

    def test_secure_form_plan_carries_section_for_ui(self):
        intent = {"targetId": "plugin:tiktok", "action": "connect",
                  "nextStep": ""}
        result = self.server._connection_plan_result(
            intent, self.user, approved=True)
        self.assertTrue(result["plan"]["ok"])
        self.assertEqual(result["descriptor"]["kind"], "secure_form")
        self.assertEqual(result["section"], "plugins")


if __name__ == "__main__":
    unittest.main()
