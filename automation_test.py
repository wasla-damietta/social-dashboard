"""اختبارات سياسة/خط الأتمتة — مساحة مؤقتة، من غير شبكة أو نشر أو صرف."""
import copy
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

# بيئة الاختبار قد لا تحتوي httpx؛ الاستيراد فقط يحتاجه، ولا توجد نداءات شبكة.
if "httpx" not in sys.modules:
    httpx = types.ModuleType("httpx")

    class HTTPError(Exception):
        pass

    httpx.HTTPError = HTTPError
    httpx.request = httpx.get = httpx.post = lambda *a, **k: (
        _ for _ in ()).throw(HTTPError("offline"))
    sys.modules["httpx"] = httpx

import automation  # noqa: E402
from providers import store  # noqa: E402

OWNER = {"id": "u-owner", "username": "mohamed", "role": "owner",
         "profileId": "p1"}
ADMIN = {"id": "u-admin", "username": "admin", "role": "admin",
         "profileId": "p1"}
EDITOR = {"id": "u-editor", "username": "editor", "role": "editor",
          "profileId": "p1"}
VIEWER = {"id": "u-viewer", "username": "viewer", "role": "viewer",
          "profileId": "p1"}
OTHER_EDITOR = {"id": "u-other", "username": "other", "role": "editor",
                "profileId": "p2"}

REGISTRY = {"items": [
    {"id": "provider:muse", "key": "muse", "category": "ai_providers",
     "usable": True, "status": "connected"},
    {"id": "plugin:facebook", "key": "facebook", "category": "plugins",
     "usableWithApproval": True, "status": "connected",
     "metadata": {"aiLabelCapable": True}},
    {"id": "internal:chat", "key": "chat", "category": "internal",
     "usable": True, "status": "ready"},
]}


def rule_payload(**overrides):
    payload = {
        "name": "زراعة يومية داخل الحدود",
        "topics": ["زراعة"],
        "sources": ["example.com"],
        "platforms": ["facebook"],
        "pages": ["123"],
        "contentTypes": ["post", "photo", "reel", "news"],
        "scheduleWindows": [{"days": list(range(7)), "start": "08:00",
                             "end": "22:00"}],
        "timezone": "Africa/Cairo",
        "maxPostsPerDay": 3,
        "minSpacingMinutes": 60,
        "language": "ar",
        "dialect": "ar-EG",
        "requireSourceLink": True,
        "hashtags": ["#أوكسجين"],
        "minHashtags": 1,
        "storyCompanion": False,
        "requireAiLabel": True,
        "duplicateCheck": True,
        "budgetCapPerRun": 0.5,
        "budgetCapPerDay": 2.0,
        "allowedProviders": ["muse"],
        "allowedTools": ["internal:chat"],
        "allowedPlugins": ["facebook"],
        "retryLimit": 2,
        "commentReplyPolicy": {"mode": "draft_only", "requireApproval": True},
    }
    payload.update(overrides)
    return payload


def item_payload(rule_id, **overrides):
    item = {
        "title": "زراعة الطماطم في الشتا",
        "topic": "زراعة الطماطم",
        "caption": "زراعة الطماطم في الشتا محتاجة شمس وري منتظم من غير إغراق. #أوكسجين",
        "hashtags": ["#أوكسجين"],
        "sourceName": "example",
        "sourceUrl": "https://example.com/tomato",
        "platform": "facebook",
        "pageId": "123",
        "contentType": "photo",
        "language": "ar",
        "dialect": "ar-EG",
        "aiGenerated": True,
        "aiLabelPlanned": True,
        "provider": "muse",
        "plugin": "facebook",
        "estimatedCost": 0.1,
        "scheduledAt": "2026-12-29T10:00:00+02:00",
    }
    item.update(overrides)
    return {"ruleId": rule_id, "item": item}


def codes(decision):
    return {reason["code"] for reason in decision["reasons"]}


class AutomationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_folder = store.folder
        store.folder = lambda: self.tmp.name
        store.clear_workspace()
        store.save_snapshot({"activeProfile": "p1", "keepMe": {"x": 1}})

    def tearDown(self):
        store.clear_workspace()
        store.folder = self.old_folder
        self.tmp.cleanup()

    def approved_rule(self, **overrides):
        created = automation.create_rule(rule_payload(**overrides), actor=EDITOR)
        self.assertTrue(created["ok"], created)
        rule_id = created["item"]["id"]
        approved = automation.approve_rule({"id": rule_id}, actor=OWNER)
        self.assertTrue(approved["ok"], approved)
        return approved["item"]

    def test_defaults_validation_and_readiness(self):
        result = automation.validate_rule({}, actor=VIEWER)
        self.assertFalse(result["ok"])
        self.assertEqual(result["rule"]["status"], "draft")
        self.assertFalse(result["rule"]["enabled"])
        self.assertTrue(result["rule"]["requireSourceLink"])
        self.assertTrue(result["rule"]["requireAiLabel"])
        self.assertLessEqual(result["rule"]["budgetCapPerRun"], 0.5)
        self.assertFalse(result["approvalReady"])
        bad = automation.validate_rule(
            rule_payload(timezone="Nowhere/Nope", contentTypes=["hologram"],
                         maxPostsPerDay=0, retryLimit=99), actor=EDITOR)
        self.assertFalse(bad["ok"])
        self.assertGreaterEqual(len(bad["errors"]), 4)
        incomplete = automation.create_rule({"name": "ناقصة"}, actor=EDITOR)
        self.assertTrue(incomplete["ok"], incomplete)
        denied = automation.approve_rule(
            {"id": incomplete["item"]["id"]}, actor=OWNER)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["code"], "not_ready")

    def test_roles_and_rule_lifecycle(self):
        self.assertFalse(automation.create_rule(rule_payload(), actor=VIEWER)["ok"])
        self.assertFalse(automation.create_rule(rule_payload(), actor=None)["ok"])
        created = automation.create_rule(
            dict(rule_payload(), status="approved", enabled=True), actor=EDITOR)
        self.assertTrue(created["ok"], created)
        self.assertEqual(created["item"]["status"], "draft")
        self.assertFalse(created["item"]["enabled"])
        rule_id = created["item"]["id"]
        self.assertFalse(automation.approve_rule({"id": rule_id}, actor=EDITOR)["ok"])
        self.assertFalse(automation.update_rule(
            {"id": rule_id, "budgetCapPerRun": 99}, actor=EDITOR)["ok"])
        approved = automation.approve_rule({"id": rule_id}, actor=ADMIN)
        self.assertTrue(approved["ok"], approved)
        self.assertEqual(approved["item"]["approvedBy"], ADMIN["id"])
        self.assertTrue(approved["item"]["enabled"])
        # تعديل جوهري من أدمن يرجّعها مسودة إلا باعتماد صريح بعد التعديل.
        changed = automation.update_rule(
            dict(rule_payload(topics=["زراعة", "ورد"]), id=rule_id), actor=ADMIN)
        self.assertTrue(changed["ok"], changed)
        self.assertTrue(changed["resetToDraft"])
        self.assertEqual(changed["item"]["status"], "draft")
        self.assertGreater(changed["item"]["version"], 1)
        reapproved = automation.update_rule(
            dict(rule_payload(topics=["زراعة", "ورد", "شجر"]), id=rule_id,
                 approveAfterEdit=True), actor=OWNER)
        self.assertTrue(reapproved["ok"], reapproved)
        self.assertEqual(reapproved["item"]["status"], "approved")
        # بروفايل آخر لا يرى/يشغّل القاعدة كمحرر.
        self.assertEqual(automation.list_rules(actor=OTHER_EDITOR)["count"], 0)
        self.assertFalse(automation.dry_run(
            item_payload(rule_id), actor=OTHER_EDITOR, registry=REGISTRY)["ok"])

    def test_auto_allowed_and_dry_run_no_publish_no_storage(self):
        rule = self.approved_rule()
        payload = item_payload(rule["id"])
        decision = automation.evaluate_policy(payload, actor=VIEWER,
                                              registry=REGISTRY)
        self.assertTrue(decision["ok"], decision)
        self.assertEqual(decision["decision"], "auto_allowed", decision)
        self.assertFalse(automation.dry_run(payload, actor=VIEWER,
                                            registry=REGISTRY)["ok"])
        dry = automation.dry_run(payload, actor=EDITOR, registry=REGISTRY)
        self.assertTrue(dry["ok"], dry)
        self.assertFalse(dry["wouldPublish"])
        self.assertFalse(dry["wouldSpend"])
        self.assertEqual(len(dry["plan"]), 11)
        self.assertEqual(dry["estimatedCost"], 0.1)
        snapshot = store.load_snapshot()
        self.assertEqual(snapshot.get("automation_runs"), [])
        self.assertEqual(snapshot["keepMe"], {"x": 1})
        stages = automation.pipeline_stages(actor=VIEWER)
        self.assertTrue(stages["ok"])
        self.assertTrue(all(not s["executesHere"] for s in stages["items"]))
        self.assertEqual(stages["items"][6]["id"], "schedule_publish")

    def test_policy_gates_source_ai_scope_sensitive_and_never_auto(self):
        rule = self.approved_rule()
        cases = [
            ({"sourceUrl": ""}, "source_link_missing", "needs_approval"),
            ({"aiLabelPlanned": False}, "ai_label_not_planned", "needs_approval"),
            ({"aiLabelCapable": False}, "ai_label_unavailable", "blocked"),
            ({"topic": "كرة قدم", "title": "كرة قدم",
              "caption": "كرة قدم ومباراة كبيرة النهاردة في الملعب. #أوكسجين"},
             "topic_not_allowed", "needs_approval"),
            ({"platform": "tiktok"}, "platform_not_allowed", "needs_approval"),
            ({"pageId": "999"}, "page_not_allowed", "needs_approval"),
            ({"contentType": "carousel"}, "content_type_not_allowed",
             "needs_approval"),
            ({"language": "en"}, "language_mismatch", "needs_approval"),
            ({"hashtags": ["#زراعة"],
              "caption": "زراعة الطماطم في الشتا محتاجة شمس وري منتظم. #زراعة"},
             "hashtags_missing", "needs_approval"),
            ({"uncertainClaim": True}, "uncertain_claim", "needs_approval"),
            ({"sensitiveClaim": True}, "sensitive_claim", "needs_approval"),
            ({"action": "delete"}, "never_auto_action", "blocked"),
            ({"action": "security"}, "never_auto_action", "blocked"),
            ({"provider": "runway"}, "provider_not_allowed", "needs_approval"),
            ({"scheduledAt": "2026-12-29T23:30:00+02:00"},
             "outside_schedule_window", "needs_approval"),
        ]
        for overrides, code, expected in cases:
            with self.subTest(code=code):
                decision = automation.evaluate_policy(
                    item_payload(rule["id"], **overrides), actor=EDITOR,
                    registry=REGISTRY)
                self.assertEqual(decision["decision"], expected, decision)
                self.assertIn(code, codes(decision), decision)
                self.assertTrue(decision["reasonsAr"])
        news = automation.evaluate_policy(
            item_payload(rule["id"], contentType="news"), actor=EDITOR,
            registry=REGISTRY)
        self.assertIn("news_unverified", codes(news))

    def test_budget_registry_story_and_comment_policy(self):
        rule = self.approved_rule(storyCompanion=True)
        over = automation.evaluate_policy(
            item_payload(rule["id"], estimatedCost=0.6, storyPlanned=True),
            actor=EDITOR, registry=REGISTRY)
        self.assertIn("budget_per_run_exceeded", codes(over))
        self.assertIn("story_tool_not_connected", codes(over))
        unknown = automation.evaluate_policy(
            item_payload(rule["id"], estimatedCost=None, storyPlanned=True),
            actor=EDITOR, registry=REGISTRY)
        self.assertIn("cost_unknown", codes(unknown))
        disconnected = copy.deepcopy(REGISTRY)
        disconnected["items"][1].update({
            "usableWithApproval": False, "status": "missing_credentials",
            "setupStep": "اربط فيسبوك داخل التطبيق"})
        decision = automation.evaluate_policy(
            item_payload(rule["id"], storyPlanned=True), actor=EDITOR,
            registry=disconnected)
        self.assertIn("plugin_not_connected", codes(decision))
        self.assertTrue(any(r["setupStep"] for r in decision["reasons"]))
        comment = automation.evaluate_policy(
            item_payload(rule["id"], contentType="comment_reply",
                         action="comment_reply", storyPlanned=True),
            actor=EDITOR, registry=REGISTRY)
        # نوع التعليق خارج contentTypes وسياسته مسودة فقط.
        self.assertIn("comment_reply_needs_approval", codes(comment))

    def test_daily_spacing_budget_usage_and_dedupe_idempotency(self):
        rule = self.approved_rule(maxPostsPerDay=1, minSpacingMinutes=180)
        first = automation.create_run(
            item_payload(rule["id"], idempotencyKey="same-key"),
            actor=EDITOR, registry=REGISTRY)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["item"]["status"], "queued")
        again = automation.create_run(
            item_payload(rule["id"], idempotencyKey="same-key"),
            actor=EDITOR, registry=REGISTRY)
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["item"]["id"], first["item"]["id"])
        self.assertEqual(len(store.load_snapshot()["automation_runs"]), 1)
        duplicate = automation.evaluate_policy(
            item_payload(rule["id"], idempotencyKey="other-key",
                         scheduledAt="2026-12-30T10:00:00+02:00"),
            actor=EDITOR, registry=REGISTRY)
        self.assertEqual(duplicate["decision"], "blocked")
        self.assertIn("duplicate", codes(duplicate))
        close = automation.evaluate_policy(
            item_payload(rule["id"], title="زراعة الخيار",
                         topic="زراعة الخيار",
                         caption="زراعة الخيار محتاجة تربة خفيفة وري منتظم. #أوكسجين",
                         scheduledAt="2026-12-29T11:00:00+02:00"),
            actor=EDITOR, registry=REGISTRY)
        self.assertIn("spacing_too_close", codes(close))
        self.assertIn("daily_limit_reached", codes(close))
        usage = automation.budget_usage(
            {"ruleId": rule["id"], "now": "2026-12-29T12:00:00+02:00"},
            actor=VIEWER)
        self.assertTrue(usage["ok"], usage)
        self.assertEqual(usage["items"][0]["reserved"], 0.1)
        self.assertEqual(usage["items"][0]["remainingToday"], 1.9)

    def test_escalation_approval_admin_only_and_hard_gates(self):
        rule = self.approved_rule()
        outside = automation.create_run(
            item_payload(rule["id"], topic="كرة قدم", title="كرة قدم",
                         caption="كرة قدم ومباراة كبيرة النهاردة في الملعب. #أوكسجين"),
            actor=EDITOR, registry=REGISTRY)
        self.assertEqual(outside["item"]["status"], "awaiting_approval")
        self.assertFalse(automation.approve_run(
            {"runId": outside["item"]["id"]}, actor=EDITOR,
            registry=REGISTRY)["ok"])
        approved = automation.approve_run(
            {"runId": outside["item"]["id"], "reason": "استثناء مرة واحدة"},
            actor=OWNER, registry=REGISTRY)
        self.assertTrue(approved["ok"], approved)
        self.assertEqual(approved["item"]["status"], "queued")
        self.assertIn("topic_not_allowed",
                      approved["item"]["approvalOverrideCodes"])
        missing_source = automation.create_run(
            item_payload(rule["id"], sourceUrl="",
                         scheduledAt="2026-12-29T14:00:00+02:00",
                         title="زراعة الفلفل", topic="زراعة الفلفل",
                         caption="زراعة الفلفل محتاجة دفا وشمس وري خفيف. #أوكسجين"),
            actor=EDITOR, registry=REGISTRY)
        denied = automation.approve_run(
            {"runId": missing_source["item"]["id"]}, actor=OWNER,
            registry=REGISTRY)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["code"], "cannot_override")
        rejected = automation.reject_run(
            {"runId": missing_source["item"]["id"]}, actor=ADMIN)
        self.assertEqual(rejected["item"]["status"], "rejected")

    def test_unknown_outcome_no_retry(self):
        rule = self.approved_rule()
        run = automation.create_run(item_payload(rule["id"]), actor=EDITOR,
                                    registry=REGISTRY)["item"]
        started = automation.transition_run(
            {"runId": run["id"], "stageId": "schedule_publish",
             "status": "running"}, actor=EDITOR)
        self.assertTrue(started["ok"], started)
        failed = automation.mark_failure(
            {"runId": run["id"], "stageId": "schedule_publish",
             "failureKind": "timeout", "error": "انقطع الاتصال أثناء النشر"},
            actor=EDITOR)
        self.assertTrue(failed["ok"], failed)
        self.assertEqual(failed["item"]["status"], "unknown_outcome")
        self.assertFalse(failed["failure"]["retryAllowed"])
        self.assertFalse(automation.retry_run(
            {"runId": run["id"]}, actor=OWNER, registry=REGISTRY)["ok"])
        self.assertFalse(automation.transition_run(
            {"runId": run["id"], "stageId": "schedule_publish",
             "status": "running"}, actor=EDITOR)["ok"])
        queue = automation.queue(actor=VIEWER)
        self.assertEqual(queue["counts"]["unknownOutcome"], 1)

    def test_transient_failure_retry_limit_and_skip(self):
        rule = self.approved_rule(retryLimit=1)
        run = automation.create_run(item_payload(rule["id"]), actor=EDITOR,
                                    registry=REGISTRY)["item"]
        automation.transition_run(
            {"runId": run["id"], "stageId": "research_verify",
             "status": "running"}, actor=EDITOR)
        failed = automation.mark_failure(
            {"runId": run["id"], "stageId": "research_verify",
             "failureKind": "provider_5xx", "error": "المزوّد واقع مؤقتاً"},
            actor=EDITOR)
        self.assertTrue(failed["failure"]["retryable"], failed)
        retried = automation.retry_run({"runId": run["id"]}, actor=EDITOR,
                                       registry=REGISTRY)
        self.assertTrue(retried["ok"], retried)
        self.assertEqual(retried["item"]["status"], "queued")
        self.assertEqual(retried["item"]["retryCount"], 1)
        automation.mark_failure(
            {"runId": run["id"], "stageId": "research_verify",
             "failureKind": "provider_5xx", "error": "واقع تاني"},
            actor=EDITOR)
        denied = automation.retry_run({"runId": run["id"]}, actor=EDITOR,
                                      registry=REGISTRY)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["code"], "retry_limit_reached")
        skipped = automation.skip_run({"runId": run["id"]}, actor=EDITOR)
        self.assertTrue(skipped["ok"], skipped)
        self.assertEqual(skipped["item"]["status"], "skipped")

    def test_pause_resume_kill_switch(self):
        rule = self.approved_rule()
        run = automation.create_run(item_payload(rule["id"]), actor=EDITOR,
                                    registry=REGISTRY)["item"]
        paused = automation.pause_rule({"id": rule["id"]}, actor=EDITOR)
        self.assertTrue(paused["ok"], paused)
        self.assertEqual(paused["pausedRuns"], 1)
        self.assertFalse(automation.resume_rule(
            {"id": rule["id"]}, actor=EDITOR)["ok"])
        resumed = automation.resume_rule({"id": rule["id"]}, actor=ADMIN)
        self.assertTrue(resumed["ok"], resumed)
        self.assertEqual(resumed["resumedRuns"], 1)
        self.assertFalse(automation.kill_rule(
            {"id": rule["id"]}, actor=EDITOR)["ok"])
        killed = automation.kill_rule({"id": rule["id"]}, actor=OWNER)
        self.assertTrue(killed["ok"], killed)
        self.assertEqual(killed["cancelledRuns"], 1)
        decision = automation.evaluate_policy(item_payload(rule["id"]),
                                              actor=EDITOR, registry=REGISTRY)
        self.assertEqual(decision["decision"], "blocked")
        self.assertIn("rule_killed", codes(decision))
        self.assertFalse(automation.transition_run(
            {"runId": run["id"], "stageId": "schedule_publish",
             "status": "completed"}, actor=EDITOR)["ok"])

    def test_stage_completion_readback_status_and_audit(self):
        rule = self.approved_rule()
        run = automation.create_run(item_payload(rule["id"]), actor=EDITOR,
                                    registry=REGISTRY)["item"]
        published = automation.transition_run(
            {"runId": run["id"], "stageId": "schedule_publish",
             "status": "completed", "provider": "muse", "plugin": "facebook",
             "model": "test-model", "actualCost": 0.08,
             "outputs": {"postId": "123_456"},
             "links": {"permalink": "https://facebook.com/123/posts/456"}},
            actor=EDITOR)
        self.assertTrue(published["ok"], published)
        self.assertEqual(published["item"]["status"], "published")
        self.assertEqual(published["item"]["actualCost"], 0.08)
        verified = automation.transition_run(
            {"runId": run["id"], "stageId": "verify_live",
             "status": "completed"}, actor=EDITOR)
        self.assertTrue(verified["ok"], verified)
        reported = automation.transition_run(
            {"runId": run["id"], "stageId": "report", "status": "completed"},
            actor=EDITOR)
        self.assertEqual(reported["item"]["status"], "completed")
        status = automation.status(actor=VIEWER)
        self.assertTrue(status["ok"], status)
        self.assertEqual(status["runs"]["byStatus"]["completed"], 1)
        self.assertIn("automation_rules", status["storageKeys"])
        self.assertFalse(automation.audit_log(actor=EDITOR)["ok"])
        audit = automation.audit_log(actor=ADMIN)
        self.assertTrue(audit["ok"])
        self.assertTrue(any(e["action"] == "rule_approved"
                            for e in audit["items"]))

    def test_no_secrets_stored(self):
        payload = rule_payload()
        payload["token"] = "SECRET_RULE_TOKEN"
        payload["api_key"] = "sk-secretsecretsecret"
        created = automation.create_rule(payload, actor=EDITOR)
        self.assertTrue(created["ok"], created)
        automation.approve_rule({"id": created["item"]["id"]}, actor=OWNER)
        run = automation.create_run(
            item_payload(
                created["item"]["id"],
                sourceUrl="https://example.com/a?access_token=SECRET_URL_TOKEN",
                caption="زراعة الطماطم Bearer SECRET_BEARER_TOKEN في الشتا. #أوكسجين",
                password="SECRET_PASSWORD"),
            actor=EDITOR, registry=REGISTRY)
        self.assertTrue(run["ok"], run)
        with open(store.snapshot_path(), encoding="utf-8") as handle:
            text = handle.read()
        for secret in ("SECRET_RULE_TOKEN", "sk-secretsecretsecret",
                       "SECRET_URL_TOKEN", "SECRET_BEARER_TOKEN",
                       "SECRET_PASSWORD"):
            self.assertNotIn(secret, text)
        self.assertEqual(json.loads(text)["keepMe"], {"x": 1})


if __name__ == "__main__":
    unittest.main()
