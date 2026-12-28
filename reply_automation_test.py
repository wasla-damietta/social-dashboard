"""اختبارات أتمتة ردود التعليقات/الرسائل — HOME مؤقت، من غير شبكة أو إرسال."""
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

# بيئة الاختبار قد لا تحتوي httpx؛ الاستيراد فقط يحتاجه، ولا شبكة هنا.
if "httpx" not in sys.modules:
    httpx = types.ModuleType("httpx")

    class HTTPError(Exception):
        pass

    httpx.HTTPError = HTTPError
    httpx.request = httpx.get = httpx.post = lambda *a, **k: (
        _ for _ in ()).throw(HTTPError("offline"))
    sys.modules["httpx"] = httpx

import reply_automation as ra  # noqa: E402
from providers import store  # noqa: E402

OWNER = {"id": "u-owner", "username": "mohamed", "role": "owner",
         "profileId": "p1"}
ADMIN = {"id": "u-admin", "username": "admin", "role": "admin",
         "profileId": "p1"}
EDITOR = {"id": "u-editor", "username": "editor", "role": "editor",
          "profileId": "p1"}
VIEWER = {"id": "u-viewer", "username": "viewer", "role": "viewer",
          "profileId": "p1"}
OTHER = {"id": "u-other", "username": "other", "role": "owner",
         "profileId": "p2"}
SYSTEM = {"id": "system", "username": "system", "role": "system",
          "profileId": "p1"}

# الاثنين 2026-12-28 10:00 UTC — وقت ثابت لكل الاختبارات.
NOW = "2026-12-28T10:00:00Z"
_counter = [0]


def uid(prefix="c"):
    _counter[0] += 1
    return "%s-%d" % (prefix, _counter[0])


def codes(item):
    return {reason["code"] for reason in item.get("reasons") or []}


class ReplyAutomationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("HOME")
        self.old_appdata = os.environ.get("APPDATA")
        os.environ["HOME"] = self.tmp.name
        os.environ["APPDATA"] = self.tmp.name
        store.clear_workspace()
        store.set_workspace("p1")
        store.save_snapshot({"activeProfile": "p1", "keepMe": {"x": 1}})

    def tearDown(self):
        store.clear_workspace()
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        if self.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old_appdata
        self.tmp.cleanup()

    # -- مساعدات ----------------------------------------------------------
    def knowledge(self, actor=ADMIN, **overrides):
        payload = {
            "title": "سعر كراسة الرسم", "kind": "product",
            "body": "كراسة الرسم متوفرة في المكتبة.",
            "keywords": ["كراسة الرسم", "كراسه الرسم"],
            "links": ["https://example.com/notebook"],
            "price": 45, "currency": "EGP", "approved": True,
        }
        payload.update(overrides)
        result = ra.save_knowledge(payload, actor=actor)
        self.assertTrue(result["ok"], result)
        return result["item"]

    def rule(self, actor=ADMIN, approve=True, **overrides):
        payload = {
            "name": "ردود صفحة المكتبة",
            "sources": [{"platform": "facebook", "pageId": "page1",
                         "kind": "page"}],
            "types": ["comment", "message"],
            "keywords": ["كراسة", "شكرا", "السلام"],
            "language": "ar", "tone": "friendly",
            "replyStyle": {"maxChars": 300},
            "rateLimitPerHour": 30,
        }
        payload.update(overrides)
        result = ra.save_rule(payload, actor=actor)
        self.assertTrue(result["ok"], result)
        item = result["item"]
        if approve:
            approved = ra.approve_rule({"id": item["id"]}, actor=OWNER)
            self.assertTrue(approved["ok"], approved)
            item = approved["item"]
        return item

    def propose(self, actor=EDITOR, **overrides):
        payload = {
            "type": "comment", "platform": "facebook", "pageId": "page1",
            "originalId": uid(), "text": "بكام كراسة الرسم؟",
            "authorId": "fan1", "authorName": "زائر", "postId": "post1",
            "now": NOW,
        }
        payload.update(overrides)
        return ra.propose(payload, actor=actor)

    # -- مطابقة ومسودة/auto ------------------------------------------------
    def test_matching_and_draft_vs_auto_gating(self):
        self.knowledge()
        draft_rule = self.rule(mode="draft")
        result = self.propose()
        self.assertTrue(result["ok"], result)
        item = result["item"]
        self.assertEqual(item["decision"], "draft")
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["ruleId"], draft_rule["id"])
        self.assertIn("45", item["proposedReply"])
        self.assertGreater(item["confidence"], 0.8)
        self.assertEqual(item["modeResolution"]["effectiveMode"], "draft")

        # قاعدة auto لسه مسودة: لا auto قبل اعتماد الأدمن.
        self.rule(name="auto غير معتمدة", mode="auto", approve=False,
                  sources=[{"platform": "facebook", "pageId": "page2",
                            "kind": "page"}])
        result = self.propose(pageId="page2")
        self.assertEqual(result["item"]["decision"], "draft")
        self.assertIn("rule_not_approved", codes(result["item"]))

        # بعد الاعتماد: auto_allowed وجاهز للتنفيذ عند المنسّق.
        rules = ra.list_rules({}, actor=VIEWER)["items"]
        pending = [r for r in rules if r["status"] == "draft"][0]
        ra.approve_rule({"id": pending["id"]}, actor=ADMIN)
        result = self.propose(pageId="page2")
        self.assertEqual(result["item"]["decision"], "auto_allowed")
        self.assertEqual(result["item"]["status"], "approved")
        self.assertTrue(result["item"]["autoApproved"])
        self.assertEqual(result["modeResolution"]["effectiveMode"], "auto")

        # مصدر غير مطابق: تصعيد لإنسان، من غير قاعدة.
        result = self.propose(pageId="unknown-page")
        self.assertEqual(result["item"]["decision"], "escalated")
        self.assertIn("no_matching_rule", codes(result["item"]))

        # كلمة مفتاحية غير مطابقة: القاعدة لا تنطبق.
        result = self.propose(text="إيه رأيك في الماتش؟")
        self.assertEqual(result["item"]["decision"], "escalated")

    def test_safe_defaults_by_page_and_type(self):
        """من غير وضع صريح: تعليق صفحة auto، رسالة صفحة FAQ فقط auto."""
        self.knowledge()
        rule = self.rule()  # mode غير محدد => mixed + افتراضات آمنة
        self.assertEqual(rule["mode"], "mixed")
        self.assertFalse(rule["modeExplicit"])

        comment = self.propose(type="comment")
        self.assertEqual(comment["item"]["decision"], "auto_allowed")
        self.assertEqual(comment["modeResolution"]["origin"], "safe_default")

        # رسالة صفحة بسؤال FAQ معتمد: auto.
        message_faq = self.propose(type="message")
        self.assertEqual(message_faq["item"]["decision"], "auto_allowed")
        self.assertTrue(message_faq["modeResolution"]["faqOrIntent"])

        # رسالة صفحة عامة (شكر) من غير FAQ/نية معتمدة: draft.
        message_generic = self.propose(type="message", text="شكرا ليكم")
        self.assertEqual(message_generic["item"]["decision"], "draft")
        self.assertEqual(message_generic["item"]["status"], "pending")
        self.assertFalse(message_generic["modeResolution"]["faqOrIntent"])

    def test_per_source_per_type_modes(self):
        self.knowledge()
        self.rule(
            mode="mixed",
            sources=[{"platform": "facebook", "pageId": "page1",
                      "kind": "page"},
                     {"platform": "facebook", "pageId": "page2",
                      "kind": "page"},
                     {"platform": "facebook", "pageId": "page3",
                      "kind": "page"}],
            modeByType={"comment": "auto", "message": "draft"},
            modeBySource=[
                {"platform": "facebook", "pageId": "page2",
                 "type": "message", "mode": "auto"},
                {"platform": "facebook", "pageId": "page3", "mode": "off"},
            ])
        # صفحة1: تعليق auto، رسالة draft (حسب النوع).
        self.assertEqual(self.propose(pageId="page1", type="comment")
                         ["item"]["decision"], "auto_allowed")
        self.assertEqual(self.propose(pageId="page1", type="message")
                         ["item"]["decision"], "draft")
        # صفحة2: رسالة auto صراحةً لهذا المصدر/النوع.
        result = self.propose(pageId="page2", type="message")
        self.assertEqual(result["item"]["decision"], "auto_allowed")
        self.assertEqual(result["modeResolution"]["origin"], "modeBySource")
        # صفحة3: off تماماً.
        result = self.propose(pageId="page3", type="comment")
        self.assertEqual(result["item"]["decision"], "blocked")
        self.assertIn("mode_off", codes(result["item"]))
        blocked_id = result["item"]["id"]
        self.assertFalse(ra.approve_item({"id": blocked_id},
                                         actor=ADMIN)["ok"])

    def test_personal_whatsapp_messenger_forced_draft(self):
        self.knowledge()
        self.rule(mode="auto", sources=[
            {"platform": "whatsapp", "accountId": "me", "kind": "personal"},
            {"platform": "messenger", "accountId": "me", "kind": "personal"},
            {"platform": "facebook", "pageId": "page1", "kind": "page"},
        ], keywords=["كراسة"])
        for platform in ("whatsapp", "messenger"):
            result = self.propose(platform=platform, pageId="",
                                  accountId="me", type="message",
                                  personal=True)
            item = result["item"]
            self.assertEqual(item["decision"], "draft", platform)
            self.assertTrue(item["manualOnly"])
            self.assertTrue(item["modeResolution"]["forcedDraft"])
            self.assertIn("personal_manual", codes(item))
        # رسالة واتساب من غير هوية عمل: لا نفترض auto أبداً.
        result = self.propose(platform="whatsapp", pageId="", accountId="me",
                              type="message")
        self.assertEqual(result["item"]["decision"], "draft")
        self.assertTrue(result["item"]["manualOnly"])
        # الاعتماد اليدوي من الأدمن ممكن، وبعده التنفيذ اليدوي عند المنسّق.
        item_id = result["item"]["id"]
        approved = ra.approve_item({"id": item_id}, actor=ADMIN)
        self.assertTrue(approved["ok"], approved)
        sent = ra.mark_sent({"id": item_id, "externalId": "w1"}, actor=SYSTEM)
        self.assertTrue(sent["ok"], sent)
        self.assertEqual(sent["item"]["status"], "sent")

    # -- تصعيد وحقائق مجهولة ----------------------------------------------
    def test_escalation_categories_override_auto(self):
        self.knowledge()
        self.rule(mode="auto", keywords=["كراسة", "شكوى", "محامي", "دكتور",
                                         "استرداد", "خصم", "غاضب", "سر"])
        cases = {
            "angry": "أنا غاضب جدا من كراسة الرسم دي",
            "complaint": "عندي شكوى عن كراسة الرسم",
            "legal": "هكلم محامي بخصوص كراسة الرسم",
            "medical": "الدكتور قال إيه عن كراسة الرسم؟",
            "financial": "عايز استرداد تمن كراسة الرسم",
            "price_negotiation": "ممكن خصم على كراسة الرسم؟",
            "private_data": "ابعت كلمة السر بتاعة كراسة الرسم",
        }
        for category, text in cases.items():
            with self.subTest(category=category):
                result = self.propose(text=text)
                item = result["item"]
                self.assertEqual(item["decision"], "escalated")
                self.assertEqual(item["status"], "escalated")
                self.assertIn(category, item["escalation"]["categories"])
        # موضوع ممنوع في القاعدة يصعّد حتى لو auto.
        self.rule(name="ممنوع", mode="auto",
                  sources=[{"platform": "facebook", "pageId": "page9",
                            "kind": "page"}],
                  keywords=["كراسة"], forbiddenTopics=["سياسة"])
        result = self.propose(pageId="page9",
                              text="كراسة الرسم والسياسة؟")
        self.assertEqual(result["item"]["decision"], "escalated")
        self.assertIn("forbidden_topic",
                      result["item"]["escalation"]["categories"])

    def test_unknown_price_link_and_facts_blocked(self):
        # سؤال سعر من غير معرفة معتمدة: تصعيد، لا سعر مخترع.
        self.rule(mode="auto")
        result = self.propose()
        self.assertEqual(result["item"]["decision"], "escalated")
        self.assertIn("unknown_price",
                      result["item"]["escalation"]["categories"])
        self.assertNotIn("جنيه", result["item"]["proposedReply"])

        # رد مقترح من المنسّق بسعر/رابط مخترع: محظور.
        self.knowledge()
        result = self.propose(
            proposedReply="السعر 999 جنيه من https://evil.example.com/x")
        self.assertEqual(result["item"]["decision"], "blocked")
        self.assertTrue({"unknown_price", "unknown_link"}
                        & codes(result["item"]))

        # رد مقترح بالسعر والرابط المعتمدين: يعدّي.
        result = self.propose(
            proposedReply="السعر 45 جنيه: https://example.com/notebook")
        self.assertEqual(result["item"]["decision"], "auto_allowed")

        # سؤال فعلي مجهول تماماً: تصعيد unknown_facts.
        result = self.propose(text="كراسة الرسم موجودة فين؟")
        self.assertEqual(result["item"]["decision"], "escalated")

    def test_knowledge_approved_only_and_crud(self):
        self.rule(mode="auto")
        # معرفة المحرر مسودة غير معتمدة: لا تُستخدم في الرد.
        draft = self.knowledge(actor=EDITOR, approved=True)
        self.assertFalse(draft["approved"])
        result = self.propose()
        self.assertEqual(result["item"]["decision"], "escalated")
        self.assertIn("unknown_price",
                      result["item"]["escalation"]["categories"])
        # الأدمن يعتمدها، فتُستخدم.
        saved = ra.save_knowledge(
            {"id": draft["id"], "title": draft["title"],
             "body": draft["body"], "keywords": draft["keywords"],
             "links": draft["links"], "price": 45, "approved": True},
            actor=ADMIN)
        self.assertTrue(saved["item"]["approved"])
        result = self.propose()
        self.assertEqual(result["item"]["decision"], "auto_allowed")
        self.assertIn("45", result["item"]["proposedReply"])
        # حذف معرفة معتمدة للأدمن فقط.
        self.assertFalse(ra.delete_knowledge({"id": draft["id"]},
                                             actor=EDITOR)["ok"])
        self.assertTrue(ra.delete_knowledge({"id": draft["id"]},
                                            actor=ADMIN)["ok"])
        self.assertEqual(ra.list_knowledge({}, actor=VIEWER)["total"], 0)

    # -- تكرار، نافذة، نتيجة غير مؤكدة ------------------------------------
    def test_dedupe_by_source_and_original_id(self):
        self.knowledge()
        self.rule(mode="auto")
        first = self.propose(originalId="dup-1")
        second = self.propose(originalId="dup-1")
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["item"]["id"], second["item"]["id"])
        self.assertEqual(ra.list_queue({}, actor=VIEWER)["total"], 1)
        # نفس المعرّف على مصدر تاني عنصر مختلف.
        self.rule(name="صفحة تانية", mode="auto",
                  sources=[{"platform": "facebook", "pageId": "page2",
                            "kind": "page"}])
        third = self.propose(originalId="dup-1", pageId="page2")
        self.assertFalse(third["duplicate"])

    def test_messaging_window_expired(self):
        self.knowledge()
        self.rule(mode="auto")
        result = self.propose(type="message",
                              windowExpiresAt="2026-12-28T09:00:00Z")
        self.assertEqual(result["item"]["decision"], "blocked")
        self.assertIn("messaging_window_expired", codes(result["item"]))
        self.assertFalse(ra.approve_item({"id": result["item"]["id"]},
                                         actor=ADMIN)["ok"])
        # lastInboundAt قديم (>24 ساعة) لرسالة: نافذة منتهية.
        result = self.propose(type="message",
                              lastInboundAt="2026-12-26T10:00:00Z")
        self.assertEqual(result["item"]["decision"], "blocked")
        self.assertTrue(result["item"]["windowExpiresAt"])
        # داخل النافذة: auto عادي.
        result = self.propose(type="message",
                              lastInboundAt="2026-12-28T09:30:00Z")
        self.assertEqual(result["item"]["decision"], "auto_allowed")

    def test_unknown_outcome_blocks_retry_until_readback(self):
        self.knowledge()
        self.rule(mode="auto")
        item = self.propose()["item"]
        self.assertEqual(item["status"], "approved")
        marked = ra.mark_sent({"id": item["id"], "unknownOutcome": True},
                              actor=SYSTEM)
        self.assertEqual(marked["item"]["status"], "unknown_outcome")
        self.assertFalse(marked["item"]["retryAllowed"])
        # لا إعادة إرسال ولا اعتماد ولا عنصر مكرر قبل القراءة الرجوعية.
        self.assertFalse(ra.mark_sent({"id": item["id"]}, actor=SYSTEM)["ok"])
        self.assertFalse(ra.approve_item({"id": item["id"]},
                                         actor=ADMIN)["ok"])
        duplicate = self.propose(originalId=item["originalId"])
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(duplicate["item"]["status"], "unknown_outcome")
        # قراءة رجوعية: مش موجود => إعادة آمنة.
        resolved = ra.resolve_unknown(
            {"id": item["id"], "outcome": "not_found"}, actor=SYSTEM)
        self.assertEqual(resolved["item"]["status"], "approved")
        self.assertTrue(resolved["item"]["retryAllowed"])
        sent = ra.mark_sent({"id": item["id"], "externalId": "fb-1"},
                            actor=SYSTEM)
        self.assertEqual(sent["item"]["status"], "sent")
        self.assertEqual(sent["item"]["externalReplyId"], "fb-1")

        # قراءة رجوعية: موجود => sent من غير إعادة.
        item2 = self.propose()["item"]
        ra.mark_failed({"id": item2["id"], "unknownOutcome": True,
                        "error": "timeout"}, actor=SYSTEM)
        resolved = ra.resolve_unknown(
            {"id": item2["id"], "outcome": "found", "externalId": "fb-2"},
            actor=EDITOR)
        self.assertEqual(resolved["item"]["status"], "sent")

    # -- ساعات تشغيل ومعدل --------------------------------------------------
    def test_rate_limit_and_operating_hours(self):
        self.knowledge()
        self.rule(mode="auto", rateLimitPerHour=1)
        self.assertEqual(self.propose()["item"]["decision"], "auto_allowed")
        result = self.propose()
        self.assertEqual(result["item"]["decision"], "blocked")
        self.assertIn("rate_limited", codes(result["item"]))

        self.rule(name="ساعات", mode="auto",
                  sources=[{"platform": "facebook", "pageId": "page7",
                            "kind": "page"}],
                  operatingHours={"timezone": "UTC", "windows": [
                      {"days": [0], "start": "09:00", "end": "17:00"}]})
        inside = self.propose(pageId="page7")  # الاثنين 10:00 UTC
        self.assertEqual(inside["item"]["decision"], "auto_allowed")
        outside = self.propose(pageId="page7",
                               now="2026-12-28T20:00:00Z")
        self.assertEqual(outside["item"]["decision"], "blocked")
        self.assertIn("outside_operating_hours", codes(outside["item"]))

    # -- أدوار وعزل ---------------------------------------------------------
    def test_roles(self):
        self.knowledge()
        # viewer يقرأ فقط.
        self.assertTrue(ra.status({}, actor=VIEWER)["ok"])
        self.assertTrue(ra.list_rules({}, actor=VIEWER)["ok"])
        self.assertFalse(ra.save_rule({"name": "x"}, actor=VIEWER)["ok"])
        self.assertFalse(self.propose(actor=VIEWER)["ok"])
        self.assertFalse(ra.audit_log({}, actor=VIEWER)["ok"])
        self.assertFalse(ra.status({}, actor=None)["ok"])
        # editor: مسودة draft ماشي، auto صريح واعتماد لا.
        self.assertTrue(ra.save_rule(
            {"name": "مسودة محرر", "mode": "draft",
             "sources": [{"platform": "facebook", "pageId": "page1"}]},
            actor=EDITOR)["ok"])
        self.assertFalse(ra.save_rule(
            {"name": "auto محرر", "mode": "auto",
             "sources": [{"platform": "facebook", "pageId": "page1"}]},
            actor=EDITOR)["ok"])
        rule = self.rule(mode="draft", approve=False)
        self.assertFalse(ra.approve_rule({"id": rule["id"]},
                                         actor=EDITOR)["ok"])
        self.assertTrue(ra.approve_rule({"id": rule["id"]},
                                        actor=ADMIN)["ok"])
        item = self.propose()["item"]
        self.assertEqual(item["status"], "pending")
        self.assertFalse(ra.approve_item({"id": item["id"]},
                                         actor=EDITOR)["ok"])
        # اعتماد مع تعديل من الأدمن، ورفض من المحرر لعنصر تاني.
        approved = ra.approve_item(
            {"id": item["id"], "editedReply": "أهلاً بيك، السعر 45 جنيه."},
            actor=ADMIN)
        self.assertTrue(approved["ok"], approved)
        self.assertEqual(approved["item"]["finalReply"],
                         "أهلاً بيك، السعر 45 جنيه.")
        item2 = self.propose()["item"]
        rejected = ra.reject_item({"id": item2["id"], "reason": "مش مناسب"},
                                  actor=EDITOR)
        self.assertEqual(rejected["item"]["status"], "rejected")
        self.assertTrue(any(h["action"] == "rejected"
                            for h in rejected["item"]["history"]))
        audit = ra.audit_log({}, actor=ADMIN)
        self.assertTrue(audit["ok"] and audit["total"] > 0)

    def test_workspace_isolation_temp_home(self):
        self.knowledge()
        self.rule(mode="auto")
        self.propose()
        self.assertEqual(ra.list_rules({}, actor=OWNER)["total"], 1)
        # تبديل مساحة العمل: بيانات p1 مش باينة في p2.
        store.set_workspace("p2")
        self.assertEqual(ra.list_rules({}, actor=OTHER)["total"], 0)
        self.assertEqual(ra.list_knowledge({}, actor=OTHER)["total"], 0)
        self.assertEqual(ra.list_queue({}, actor=OTHER)["total"], 0)
        # actor من مساحة تانية مرفوض على المساحة المفعّلة.
        self.assertFalse(ra.list_rules({}, actor=OWNER)["ok"])
        # الرجوع لـ p1: البيانات زي ما هي، وباقي snapshot محفوظ.
        store.set_workspace("p1")
        self.assertEqual(ra.list_queue({}, actor=OWNER)["total"], 1)
        self.assertEqual(store.load_snapshot().get("keepMe"), {"x": 1})

    def test_no_secrets_stored_or_returned(self):
        self.knowledge()
        rule = self.rule(mode="draft", token="should-not-save",
                         api_key="sk-1234567890abcdef")
        blob = json.dumps(rule, ensure_ascii=False)
        self.assertNotIn("should-not-save", blob)
        self.assertNotIn("sk-1234567890abcdef", blob)
        result = self.propose(
            text="كراسة الرسم؟ Bearer abcdefghijklmnop")
        blob = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("abcdefghijklmnop", blob)
        snapshot = json.dumps(store.load_snapshot(), ensure_ascii=False)
        self.assertNotIn("should-not-save", snapshot)
        self.assertNotIn("abcdefghijklmnop", snapshot)


if __name__ == "__main__":
    unittest.main(verbosity=2)
