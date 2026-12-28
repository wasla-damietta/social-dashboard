"""اختبارات مدير Muse والسجل الموحّد — من غير شبكة أو مفاتيح حقيقية."""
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
    httpx.request = httpx.get = httpx.post = lambda *a, **k: (_ for _ in ()).throw(HTTPError("offline"))
    sys.modules["httpx"] = httpx

import manager_registry  # noqa: E402
import orchestrator  # noqa: E402


class FakeResult:
    def __init__(self, value, provider="muse", model="muse-spark-1.3", cost=0.001):
        self.value = value
        self.provider = types.SimpleNamespace(key=provider, name=provider.title())
        self.model = model
        self.cost = cost
        self.tried = []


class FakeRouter:
    plan_json = '{"steps":[]}'
    provider = "muse"
    model = "muse-spark-1.3"
    fail_plan = False
    made = []

    def __init__(self, pinned=None, preferred=None):
        self.pinned = pinned
        self.preferred = preferred or []
        FakeRouter.made.append((pinned, list(self.preferred)))

    def text(self, system, turns):
        prompt = turns[-1][1]
        if "JSON فقط" in system:
            if FakeRouter.fail_plan:
                raise RuntimeError("provider down")
            return FakeResult(FakeRouter.plan_json, FakeRouter.provider, FakeRouter.model, 0.002)
        if "جمّع نتيجة نهائية" in prompt:
            return FakeResult("ملخص Muse النهائي", FakeRouter.provider, FakeRouter.model, 0.003)
        return FakeResult("نتيجة خطوة منفذة", FakeRouter.provider, FakeRouter.model, 0.001)


class MuseManagerTest(unittest.TestCase):
    def setUp(self):
        self.data = {
            "tasks": [], "activeProfile": "p1", "model_picks": {"muse": "muse-spark-1.3"},
            "publishers": {
                "facebook": {"token": "SECRET_FB_TOKEN", "page": "123"},
                "telegram": {"token": "SECRET_TG_TOKEN"},
                "discord": {"webhook": "https://discord.com/api/webhooks/SECRET"},
            },
            "plugin_off": ["discord"],
            "accounts": {
                "github": {"name": "GH", "handle": "octo", "profile": "p1"},
                "facebook#2": {"name": "Other", "handle": "999", "profile": "p2",
                               "token": "SECRET_OTHER", "page": "999"},
            },
            "meta_ids": {"page_id": "123"},
            "custom_plugins": [{
                "name": "موقعي", "kind": "api", "limit": 500,
                "fields": [{"name": "token", "label": "رمز", "secret": True}],
                "request": {"url": "https://example.com/api/posts",
                            "headers": {"authorization": "Bearer {token}"},
                            "body": {"content": "{text}"}}}],
            "custom_providers": [{"key": "custom_demo", "name": "Demo", "base": "https://example.com"}],
        }
        self.keys = {"muse": [{"label": "k", "key": "SECRET_MUSE_KEY"}],
                     "runway": [{"label": "k", "key": "SECRET_RUNWAY_KEY"}],
                     "groq": [{"label": "k", "key": "SECRET_GROQ_KEY"}]}
        self.enqueued = []
        self.temp = tempfile.TemporaryDirectory()
        FakeRouter.plan_json = '{"steps":[]}'
        FakeRouter.provider = "muse"
        FakeRouter.model = "muse-spark-1.3"
        FakeRouter.fail_plan = False
        FakeRouter.made = []

        orchestrator._snapshot = lambda: copy.deepcopy(self.data)
        orchestrator._save = lambda data: self.data.clear() or self.data.update(copy.deepcopy(data))
        orchestrator._enqueue = lambda task_id, actor=None: self.enqueued.append(task_id)
        orchestrator._media_dir = lambda: self.temp.name
        orchestrator._keys = lambda: copy.deepcopy(self.keys)
        orchestrator._make_router = lambda pinned=None, preferred=None: FakeRouter(pinned, preferred)
        orchestrator._assistant_for = lambda role: {"role": role, "tools": list(orchestrator.TOOLS),
                                                   "system": ""}
        orchestrator.memory_store = types.SimpleNamespace(
            add_memory=lambda payload: {"ok": True, "id": 1},
            link_file=lambda payload: {"ok": True},
            search=lambda payload: {"ok": True, "items": []},
            perms=lambda: {"ok": True, "items": []})
        manager_registry._snapshot = lambda: copy.deepcopy(self.data)
        manager_registry._keys = lambda: copy.deepcopy(self.keys)

    def tearDown(self):
        self.temp.cleanup()

    def task(self):
        return self.data["tasks"][0]

    def start_and_run(self, command="اعمل خطة", actor=None):
        result = orchestrator.start({"command": command}, actor=actor or
                                    {"id": "u1", "role": "editor", "profileId": "p1"})
        self.assertTrue(result["ok"], result)
        orchestrator.run(result["task"]["id"])
        return result["task"]["id"]

    def test_registry_honest_statuses_and_no_secrets(self):
        status = manager_registry.status({"id": "u1", "role": "editor", "profileId": "p1"})
        by_id = {item["id"]: item for item in status["items"]}
        self.assertTrue(status["muse"]["configured"])
        self.assertTrue(status["facebook"]["connected"])
        self.assertEqual(by_id["plugin:facebook"]["status"], "connected")
        self.assertTrue(by_id["plugin:facebook"]["usableWithApproval"])
        self.assertEqual(by_id["plugin:telegram"]["status"], "missing_credentials")
        self.assertEqual(by_id["plugin:discord"]["status"], "disabled")
        self.assertEqual(by_id["plugin:x"]["status"], "share_only")
        self.assertTrue(any(item["source"] == "custom_json" for item in status["plugins"]))
        self.assertEqual(by_id["provider:muse"]["status"], "connected")
        self.assertEqual(by_id["provider:groq"]["status"], "adapter_missing")
        self.assertFalse(by_id["provider:groq"]["usable"])
        self.assertEqual(by_id["external:runway"]["status"], "extension_missing")
        self.assertFalse(by_id["external:runway"]["usable"])
        self.assertEqual(by_id["external:canva"]["status"], "not_connected_inside_app")
        self.assertEqual(by_id["platform:github"]["status"], "linked_manual")
        self.assertFalse(by_id["external:github"]["connected"])
        self.assertTrue(all(item["status"] == "catalog_only"
                            for item in status["items"] if item["category"] == "ai_tools_catalog"))
        self.assertTrue(by_id["meta:fb_insights"]["usable"])
        self.assertTrue(by_id["meta:fb_publish"]["usableWithApproval"])
        blob = json.dumps(status, ensure_ascii=False)
        for secret in ("SECRET_FB_TOKEN", "SECRET_TG_TOKEN", "SECRET_MUSE_KEY",
                       "SECRET_RUNWAY_KEY", "SECRET_GROQ_KEY", "SECRET_OTHER"):
            self.assertNotIn(secret, blob)

    def test_registry_permission_and_profile_filtering(self):
        viewer = manager_registry.status({"role": "viewer", "profileId": "p1"})
        facebook = next(item for item in viewer["items"] if item["id"] == "plugin:facebook")
        self.assertFalse(facebook["usableWithApproval"])
        self.assertEqual(facebook["status"], "permission_denied")
        other = manager_registry.status({"role": "editor", "profileId": "p2"})
        facebook = next(item for item in other["items"] if item["id"] == "plugin:facebook")
        self.assertFalse(facebook["usableWithApproval"])
        self.assertEqual(facebook["status"], "permission_denied")

    def test_linking_plan_and_discovery_are_honest(self):
        self.data["publishers"].pop("facebook")
        plan = manager_registry.linking_plan("plugin:facebook",
                                             {"role": "admin", "profileId": "p1"})
        self.assertTrue(plan["ok"])
        self.assertTrue(plan["linking"]["requiresOAuth"])
        self.assertTrue(plan["requiresUserAction"])
        self.assertFalse(plan["canManagerAutoLink"])
        share = manager_registry.linking_plan("plugin:x", {"role": "editor", "profileId": "p1"})
        self.assertTrue(share["canManagerAutoLink"])
        found = manager_registry.discover("runway", {"role": "editor", "profileId": "p1"})
        self.assertFalse(found["liveInternetSearch"])
        self.assertTrue(any(item["id"] == "external:runway" for item in found["items"]))

    def test_viewer_cannot_start_and_actor_is_stored(self):
        denied = orchestrator.start({"command": "اعمل حاجة"},
                                    actor={"id": "v", "role": "viewer", "profileId": "p1"})
        self.assertFalse(denied["ok"])
        allowed = orchestrator.start({"command": "اعمل حاجة"},
                                     actor={"id": "u1", "role": "editor", "profileId": "p1"})
        self.assertTrue(allowed["ok"])
        self.assertEqual(allowed["task"]["managerName"], "Muse")
        self.assertEqual(allowed["task"]["createdBy"], "u1")
        self.assertEqual(allowed["task"]["role"], "editor")
        self.assertEqual(allowed["task"]["profileId"], "p1")

    def test_muse_pinned_planning_dependency_order_and_result(self):
        FakeRouter.plan_json = json.dumps({"steps": [
            {"role": "writer", "task": "اكتب", "tool": "chat", "dependsOn": [1]},
            {"role": "researcher", "task": "ابحث", "tool": "chat", "dependsOn": []},
        ]}, ensure_ascii=False)
        self.start_and_run()
        task = self.task()
        self.assertIn(("muse", ["muse"]), FakeRouter.made)
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["planProvider"], "muse")
        self.assertEqual(task["planModel"], "muse-spark-1.3")
        self.assertEqual(task["planCost"], 0.002)
        self.assertEqual([step["role"] for step in task["steps"]], ["researcher", "writer"])
        self.assertEqual(task["steps"][1]["dependsOn"], [0])
        self.assertEqual(task["steps"][0]["actualProvider"], "muse")
        self.assertEqual(task["steps"][0]["model"], "muse-spark-1.3")
        self.assertEqual(task["finalSummary"], "ملخص Muse النهائي")
        with open(task["resultPath"], encoding="utf-8") as handle:
            body = handle.read()
        self.assertIn("Muse", body)
        self.assertNotIn("Instinct", body)

    def test_planning_fallback_without_muse_key_is_transparent(self):
        self.keys = {}
        FakeRouter.provider = "pollinations"
        FakeRouter.model = "openai"
        FakeRouter.plan_json = json.dumps({"steps": [
            {"role": "researcher", "task": "ابحث", "tool": "chat"},
            {"role": "writer", "task": "اكتب", "tool": "chat", "dependsOn": [0]}]},
            ensure_ascii=False)
        self.start_and_run()
        task = self.task()
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["planProvider"], "pollinations")
        self.assertIn("Muse", task["planFallbackReason"])
        self.assertNotIn(("muse", ["muse"]), FakeRouter.made)

    def test_schema_normalization_forces_approval_and_blocks_unavailable(self):
        steps = orchestrator._normalize_steps([
            {"role": "publisher", "task": "انشر", "tool": "publish", "approvalRequired": False},
            {"role": "designer", "task": "صورة", "tool": "image", "approvalRequired": False},
            {"role": "manager", "task": "احذف", "tool": "delete", "approvalRequired": False},
            {"role": "publisher", "task": "ابعت تيليجرام", "tool": "publish",
             "plugin": "telegram", "approvalRequired": False},
            {"role": "video_producer", "task": "فيديو Runway", "tool": "video",
             "toolId": "external:runway", "approvalRequired": False},
        ], actor={"role": "editor", "profileId": "p1"})
        self.assertTrue(steps[0]["approvalRequired"])
        self.assertTrue(steps[1]["approvalRequired"])
        self.assertTrue(steps[2]["approvalRequired"])
        self.assertEqual(steps[3]["status"], "pending")
        self.assertEqual(steps[3]["actionType"], "connect")
        self.assertEqual(steps[3]["tool"], "account")
        self.assertTrue(steps[3]["approvalRequired"])
        self.assertEqual(steps[4]["actionType"], "connect")
        self.assertTrue(steps[4]["approvalRequired"])

    def test_publish_waits_for_approval_then_only_drafts(self):
        FakeRouter.plan_json = json.dumps({"steps": [
            {"role": "writer", "task": "اكتب المنشور", "tool": "chat"},
            {"role": "publisher", "task": "انشر على فيسبوك", "tool": "publish",
             "plugin": "facebook", "dependsOn": [0], "approvalRequired": False}]},
            ensure_ascii=False)
        task_id = self.start_and_run("اكتب وانشر")
        task = self.task()
        self.assertEqual(task["status"], "awaiting_approval")
        self.assertEqual(task["pendingStep"], 1)
        denied = orchestrator.approve_step({"id": task_id},
                                           actor={"role": "viewer", "profileId": "p1"})
        self.assertFalse(denied["ok"])
        approved = orchestrator.approve_step({"id": task_id},
                                             actor={"id": "u1", "role": "editor", "profileId": "p1"})
        self.assertTrue(approved["ok"], approved)
        orchestrator.run(task_id)
        task = self.task()
        self.assertEqual(task["status"], "done")
        self.assertTrue(task["steps"][1]["draftReady"])
        self.assertFalse(task["steps"][1]["executed"])
        self.assertIn("لم يتم النشر", task["steps"][1]["output"])

    def test_reject_step_skips_and_continues(self):
        FakeRouter.plan_json = json.dumps({"steps": [
            {"role": "designer", "task": "اعمل صورة", "tool": "image"},
            {"role": "writer", "task": "اكتب البديل", "tool": "chat", "dependsOn": [0]}]},
            ensure_ascii=False)
        task_id = self.start_and_run("صورة ونص")
        self.assertEqual(self.task()["status"], "awaiting_approval")
        rejected = orchestrator.reject_step({"id": task_id},
                                            actor={"id": "u1", "role": "editor", "profileId": "p1"})
        self.assertTrue(rejected["ok"], rejected)
        orchestrator.run(task_id)
        task = self.task()
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["steps"][0]["status"], "skipped")
        self.assertEqual(task["steps"][0]["approvalStatus"], "rejected")
        self.assertEqual(task["steps"][1]["status"], "done")

    def test_unavailable_plugin_becomes_connect_step_not_faked(self):
        FakeRouter.plan_json = json.dumps({"steps": [
            {"role": "publisher", "task": "ابعت تيليجرام", "tool": "publish", "plugin": "telegram"},
            {"role": "writer", "task": "اشرح البديل", "tool": "chat", "dependsOn": [0]}]},
            ensure_ascii=False)
        task_id = self.start_and_run("ابعت تيليجرام")
        task = self.task()
        self.assertEqual(task["status"], "awaiting_approval")
        self.assertEqual(task["steps"][0]["actionType"], "connect")
        self.assertTrue(task["steps"][0]["approvalRequired"])
        orchestrator.approve_step({"id": task_id}, actor={"id": "u1", "role": "editor", "profileId": "p1"})
        orchestrator.run(task_id)
        task = self.task()
        self.assertEqual(task["status"], "done")
        self.assertIn("خطة ربط Muse", task["steps"][0]["output"])
        self.assertNotIn("نُشر", task["steps"][0]["output"])

    def test_linking_intent_youtube_external_login_internal_management(self):
        task_id = self.start_and_run("اربط يوتيوب")
        task = self.task()
        self.assertEqual(task["planSource"], "linking_plan")
        self.assertEqual([step["actionType"] for step in task["steps"]],
                         ["check_status", "connect", "verify"])
        self.assertEqual(task["status"], "awaiting_approval")
        self.assertEqual(task["pendingStep"], 1)
        connect = task["steps"][1]
        self.assertEqual(connect["registryId"], "platform:youtube")
        self.assertEqual(connect["browserMode"], "external_for_login_internal_for_management")
        self.assertTrue(connect["approvalRequired"])
        self.assertTrue(connect["route"])
        self.assertTrue(connect["nextStep"])
        orchestrator.approve_step({"id": task_id, "step": 1},
                                  actor={"id": "u1", "role": "editor", "profileId": "p1"})
        orchestrator.run(task_id)
        task = self.task()
        self.assertEqual(task["status"], "done")
        self.assertIn("خارجي للدخول", task["steps"][1]["output"])
        self.assertIn("لسه مش متصل", task["steps"][2]["output"])

    def test_linking_intent_facebook_and_tiktok_routes(self):
        self.data["publishers"].pop("facebook")
        steps, source, _meta = orchestrator._plan(
            "اربط فيسبوك", actor={"role": "editor", "profileId": "p1"})
        self.assertEqual(source, "linking_plan")
        self.assertEqual(steps[1]["registryId"], "plugin:facebook")
        self.assertEqual(steps[1]["route"], "facebook_oauth")
        self.assertEqual(steps[1]["browserMode"], "external_for_login_internal_for_management")
        steps, _source, _meta = orchestrator._plan(
            "اربط تيك توك", actor={"role": "editor", "profileId": "p1"})
        self.assertEqual(steps[1]["registryId"], "plugin:tiktok")
        self.assertTrue(steps[1]["approvalRequired"])

    def test_discovery_plan_is_curated_and_install_draft_gated(self):
        task_id = self.start_and_run("ابحث عن أدوات جديدة للنشر")
        task = self.task()
        self.assertEqual(task["planSource"], "discovery_plan")
        self.assertEqual([step["actionType"] for step in task["steps"]],
                         ["discover", "install_draft"])
        self.assertEqual(task["status"], "awaiting_approval")
        self.assertIn("الكتالوج المنسق", task["steps"][0]["output"])
        orchestrator.approve_step({"id": task_id},
                                  actor={"id": "u1", "role": "editor", "profileId": "p1"})
        orchestrator.run(task_id)
        self.assertIn("Declarative JsonPlugin", self.task()["steps"][1]["output"])
        self.assertIn("لم يتم تثبيت", self.task()["steps"][1]["output"])

    def test_linking_plan_role_filtering(self):
        plan = manager_registry.linking_plan("platform:youtube",
                                             {"role": "viewer", "profileId": "p1"})
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["actionType"], "connect")
        self.assertEqual(plan["browserMode"], "external_for_login_internal_for_management")
        connect = next(action for action in plan["actions"] if action["id"] == "connect")
        self.assertFalse(connect["enabled"])

    def test_old_task_remains_readable(self):
        self.data["tasks"] = [{
            "id": "task-old", "command": "مهمة قديمة", "status": "done",
            "createdAt": "2026-12-01 10:00", "resultPath": "/tmp/old.md",
            "steps": [{"role": "writer", "task": "اكتب", "status": "done",
                       "output": "نتيجة قديمة", "provider": "Pollinations"}]}]
        item = orchestrator.list_tasks()["items"][0]
        self.assertEqual(item["steps"][0]["output"], "نتيجة قديمة")
        self.assertEqual(item["steps"][0]["tool"], "chat")
        self.assertEqual(item["pendingStep"], None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
