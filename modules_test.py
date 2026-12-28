"""اختبارات أساس الوحدات المقترحة — HOME مؤقت، من غير شبكة أو تكاملات."""
import hashlib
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

import modules_api as ma  # noqa: E402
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

# الاثنين 2026-12-28 10:00 UTC.
NOW = "2026-12-28T10:00:00Z"


class ModulesTest(unittest.TestCase):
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
        for key, old in (("HOME", self.old_home),
                         ("APPDATA", self.old_appdata)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self.tmp.cleanup()

    def ingest(self, actor=EDITOR, **overrides):
        payload = {"type": "comment", "platform": "facebook",
                   "accountId": "page-1", "source": {"pageId": "page-1"},
                   "author": {"id": "a1", "name": "زائر"},
                   "text": "شكراً على المعلومة", "externalId": "c-1",
                   "tags": ["شكر"]}
        payload.update(overrides)
        result = ma.ingest_item(payload, actor=actor, now=NOW)
        self.assertTrue(result["ok"], result)
        return result

    # -- عزل وأدوار -------------------------------------------------------
    def test_workspace_isolation_and_mismatch(self):
        self.ingest()
        store.set_workspace("p2")
        store.save_snapshot({"activeProfile": "p2"})
        self.assertEqual(
            ma.list_inbox({}, actor=OTHER, now=NOW)["total"], 0)
        self.assertEqual(
            ma.status({}, actor=OTHER, now=NOW)["counts"]["inbox"]["total"],
            0)
        # Actor من مساحة تانية لا يقرأ المساحة المفعّلة.
        mismatch = ma.list_inbox({}, actor=OWNER, now=NOW)
        self.assertFalse(mismatch["ok"])
        self.assertEqual(mismatch["code"], "workspace_mismatch")
        store.set_workspace("p1")
        self.assertEqual(
            ma.list_inbox({}, actor=OWNER, now=NOW)["total"], 1)
        # بيانات قديمة في snapshot لا تُمس.
        self.assertEqual(store.load_snapshot()["keepMe"], {"x": 1})

    def test_roles_viewer_editor_admin(self):
        self.assertTrue(ma.status({}, actor=VIEWER, now=NOW)["ok"])
        denied = ma.ingest_item(
            {"type": "comment", "platform": "facebook", "text": "x",
             "actor": OWNER}, actor=VIEWER, now=NOW)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["code"], "forbidden")
        self.assertEqual(ma.status({}, actor=None, now=NOW)["code"],
                         "unauthorized")
        item = self.ingest()["item"]
        self.assertEqual(
            ma.delete_item({"kind": "inbox", "id": item["id"]},
                           actor=EDITOR, now=NOW)["code"], "forbidden")
        deleted = ma.delete_item({"kind": "inbox", "id": item["id"]},
                                 actor=ADMIN, now=NOW)
        self.assertTrue(deleted["ok"], deleted)
        self.assertEqual(ma.list_inbox({}, actor=VIEWER)["total"], 0)

    def test_status_capability_labels_honest(self):
        result = ma.status({}, actor=VIEWER, now=NOW)
        caps = result["capabilities"]
        self.assertEqual(caps["inbox"]["integration"], "setup_required")
        self.assertEqual(caps["experiments"]["integration"], "api_limited")
        self.assertEqual(caps["media"]["integration"], "roadmap")
        self.assertEqual(caps["queue"]["integration"], "setup_required")
        self.assertEqual(result["queueControl"]["paused"], False)

    # -- الصندوق ----------------------------------------------------------
    def test_inbox_dedupe_escalation_filters_update(self):
        first = self.ingest()
        again = self.ingest(text="نص مختلف بنفس المعرّف")
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["item"]["id"], first["item"]["id"])
        angry = self.ingest(externalId="c-2", type="message",
                            text="دي شكوى وهكلم محامي، ده نصب",
                            tags=["شكوى"])
        self.assertTrue(angry["item"]["escalated"])
        self.assertIn("complaint", angry["item"]["escalationReasons"])
        self.assertEqual(angry["item"]["status"], "escalated")
        self.assertEqual(ma.list_inbox({"tag": "شكوى"}, actor=VIEWER)
                         ["total"], 1)
        self.assertEqual(ma.list_inbox({"platform": "facebook",
                                        "type": "comment"}, actor=VIEWER)
                         ["total"], 1)
        self.assertEqual(ma.list_inbox({"q": "شكراً"}, actor=VIEWER)
                         ["total"], 1)
        updated = ma.update_item(
            {"id": first["item"]["id"], "assignedTo": "editor",
             "addTags": ["متابعة"], "replyQueueId": "rq-9",
             "status": "in_progress"}, actor=EDITOR, now=NOW)
        self.assertTrue(updated["ok"], updated)
        self.assertEqual(updated["item"]["replyQueueId"], "rq-9")
        self.assertIn("متابعة", updated["item"]["tags"])
        # المحرر لا يغلق مُصعّداً، والأدمن يقدر.
        blocked = ma.update_item({"id": angry["item"]["id"],
                                  "status": "resolved"},
                                 actor=EDITOR, now=NOW)
        self.assertEqual(blocked["code"], "forbidden")
        closed = ma.update_item({"id": angry["item"]["id"],
                                 "status": "resolved"},
                                actor=ADMIN, now=NOW)
        self.assertTrue(closed["ok"], closed)

    def test_inbox_secrets_redacted(self):
        result = self.ingest(
            externalId="c-secret",
            text="توكني Bearer abcdef123456 ورابط https://x.test/?token=zzz",
            source={"pageId": "p", "accessToken": "should-not-store"})
        stored = result["item"]
        self.assertNotIn("abcdef123456", stored["text"])
        self.assertNotIn("zzz", stored["text"])
        self.assertNotIn("accessToken", stored["source"])

    # -- تقويم وحملات -----------------------------------------------------
    def test_calendar_weekly_and_best_time_unknown_then_known(self):
        campaign = ma.save_campaign(
            {"name": "زراعة شتوية", "goal": "نمو", "series": "ازرع",
             "weeklyTarget": 3}, actor=EDITOR, now=NOW)["campaign"]
        for title, when, status_value in (
                ("ريلز ثوم", "2026-12-28T18:00:00Z", "done"),
                ("ريلز بصل", "2026-12-30T18:00:00Z", "scheduled"),
                ("مسودة", None, "draft")):
            saved = ma.save_calendar_item(
                {"title": title, "platform": "facebook",
                 "accountId": "page-1", "scheduledAt": when,
                 "campaignId": campaign["id"], "status": status_value,
                 "contentType": "reel"}, actor=EDITOR, now=NOW)
            self.assertTrue(saved["ok"], saved)
        listed = ma.list_calendar({}, actor=VIEWER, now=NOW)
        self.assertEqual([i["title"] for i in listed["items"]],
                         ["ريلز ثوم", "ريلز بصل", "مسودة"])
        weekly = ma.weekly_tasks({}, actor=VIEWER, now=NOW)
        self.assertEqual(weekly["total"], 2)
        self.assertEqual(weekly["campaigns"][0]["remaining"], 1)
        self.assertEqual(weekly["campaigns"][0]["shortfall"], 1)
        unknown = ma.best_time_suggestions({}, actor=VIEWER, now=NOW)
        self.assertEqual(unknown["status"], "unknown")
        self.assertEqual(unknown["capability"], "setup_required")
        self.assertEqual(unknown["suggestions"], [])
        for index, (when, views) in enumerate((
                ("2026-12-14T18:00:00Z", 900), ("2026-12-21T18:00:00Z", 700),
                ("2026-12-23T09:00:00Z", 100))):
            ma.ingest_metric({"platform": "facebook", "postId": "p%d" % index,
                              "views": views, "likes": 10,
                              "recordedAt": when, "postedAt": when},
                             actor=EDITOR, now=NOW)
        known = ma.best_time_suggestions({"platform": "facebook"},
                                         actor=VIEWER, now=NOW)
        self.assertEqual(known["status"], "known")
        self.assertEqual(known["suggestions"][0]["hour"], 18)
        self.assertEqual(known["suggestions"][0]["sampleSize"], 2)

    # -- تحليلات ----------------------------------------------------------
    def test_analytics_grounded_and_experiment_api_limited(self):
        for post_id, title, views, likes in (
                ("a", "زراعة الثوم", 1000, 100), ("b", "زراعة البصل", 500, 20),
                ("c", "منشور ضعيف", 50, 1)):
            ma.ingest_metric({"platform": "facebook", "postId": post_id,
                              "title": title, "views": views,
                              "likes": likes, "comments": 5, "shares": 2,
                              "recordedAt": NOW}, actor=EDITOR, now=NOW)
        summary = ma.analytics_summary({}, actor=VIEWER, now=NOW)
        self.assertEqual(summary["top"]["postId"], "a")
        self.assertEqual(summary["bottom"]["postId"], "c")
        self.assertEqual(summary["causeStatus"], "unknown")
        self.assertTrue(any(e["code"] == "top_vs_median"
                            for e in summary["explanations"]))
        self.assertIsNone(summary["byPlatform"]["facebook"]["roi"])
        self.assertEqual(summary["byPlatform"]["facebook"]["roiStatus"],
                         "unknown")
        experiment = ma.save_experiment(
            {"hypothesis": "عنوان سؤال يرفع النقر", "variant": "سؤال",
             "metric": "views", "platform": "facebook",
             "platformPermits": False}, actor=EDITOR, now=NOW)["item"]
        self.assertEqual(experiment["status"], "blocked")
        self.assertEqual(experiment["capability"], "api_limited")
        denied = ma.approve_experiment({"id": experiment["id"]},
                                       actor=ADMIN, now=NOW)
        self.assertEqual(denied["code"], "api_limited")
        hooks = ma.hook_title_suggestions({"topic": "زراعة الثوم"},
                                          actor=VIEWER, now=NOW)
        self.assertEqual(hooks["basis"], "topic_plus_top_titles")
        self.assertEqual(hooks["sourceTitles"][0]["title"], "زراعة الثوم")
        self.assertTrue(all("زراعة الثوم" in s
                            for s in hooks["suggestions"]))

    # -- علامة ------------------------------------------------------------
    def test_brand_banned_price_link_and_approval(self):
        brand = ma.save_brand(
            {"platform": "facebook", "pageId": "page-1", "name": "أوكسجين",
             "tone": "ودود", "products": [{"name": "كراسة", "price": 45,
                                           "currency": "EGP"}],
             "faq": [{"question": "المواعيد؟", "answer": "٩ صباحاً"}],
             "approvedSources": ["example.com"],
             "bannedWords": ["ممنوع"], "bannedClaims": ["يعالج كل شيء"],
             "approved": True}, actor=EDITOR, now=NOW)["brand"]
        # المحرر لا يعتمد علامته بنفسه.
        self.assertNotEqual(brand["approvalStatus"], "approved")
        bad = ma.check_text(
            {"brandId": brand["id"],
             "text": "ده ممنوع ويعالج كل شيء بسعر 99 جنيه "
                     "https://evil.test/x"}, actor=VIEWER, now=NOW)
        codes = {f["code"] for f in bad["findings"]}
        self.assertFalse(bad["allowed"])
        self.assertTrue({"banned_word", "banned_claim", "unapproved_price",
                         "unapproved_link"} <= codes)
        approved = ma.approve_brand({"id": brand["id"]}, actor=ADMIN,
                                    now=NOW)
        self.assertTrue(approved["ok"], approved)
        good = ma.check_text(
            {"brandId": brand["id"],
             "text": "كراسة بسعر 45 جنيه https://example.com/shop"},
            actor=VIEWER, now=NOW)
        self.assertTrue(good["allowed"], good)
        missing = ma.check_text({"platform": "tiktok", "accountId": "nope",
                                 "text": "أهلاً"}, actor=VIEWER, now=NOW)
        self.assertEqual(missing["capability"], "setup_required")

    # -- ميديا ------------------------------------------------------------
    def test_media_duplicate_hash_and_labels(self):
        folder = os.path.join(store.workspace_folder(), "media")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "rose.jpg")
        with open(path, "wb") as handle:
            handle.write(b"fake-jpeg-bytes")
        expected = hashlib.sha256(b"fake-jpeg-bytes").hexdigest()
        first = ma.register_media(
            {"path": "media/rose.jpg", "name": "وردة", "owner": "محمد",
             "rights": "تصويري", "aiGenerated": True, "aiLabel": False,
             "tags": ["ورد"], "caption": "وردة حمراء"},
            actor=EDITOR, now=NOW)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["item"]["hash"], expected)
        self.assertEqual(first["item"]["hashStatus"], "computed")
        self.assertTrue(first["item"]["aiLabelRequired"])
        self.assertEqual(first["item"]["aiLabelStatus"], "setup_required")
        duplicate = ma.register_media(
            {"path": "media/rose.jpg", "name": "نسخة"}, actor=EDITOR,
            now=NOW)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(duplicate["duplicateOf"], first["item"]["id"])
        self.assertEqual(ma.list_media({"tag": "ورد"}, actor=VIEWER)
                         ["total"], 1)
        outside_path = os.path.join(self.tmp.name, "outside.jpg")
        with open(outside_path, "wb") as handle:
            handle.write(b"outside")
        outside = ma.register_media({"path": outside_path, "name": "خارجي"},
                                    actor=EDITOR, now=NOW)
        self.assertEqual(outside["item"]["hash"], "")
        self.assertEqual(outside["item"]["hashStatus"], "outside_workspace")
        presets = ma.crop_presets("facebook", actor=VIEWER)
        self.assertTrue(any(p["aspect"] == "9:16"
                            for p in presets["presets"]))
        self.assertEqual(presets["capability"], "roadmap")
        watermark = ma.save_watermark_options(
            {"id": first["item"]["id"],
             "watermark": {"enabled": True, "text": "أوكسجين",
                           "position": "bottom_left", "opacity": 0.5}},
            actor=EDITOR, now=NOW)
        self.assertTrue(watermark["item"]["watermark"]["enabled"])

    # -- تنبيهات ----------------------------------------------------------
    def test_alerts_all_kinds_dedupe_and_ack(self):
        self.ingest(externalId="angry-1", text="شكوى ونصب، هكلم محامي")
        campaign = ma.save_campaign({"name": "أسبوعي", "weeklyTarget": 2},
                                    actor=EDITOR, now=NOW)["campaign"]
        self.assertTrue(campaign["id"])
        ma.ingest_metric({"platform": "facebook", "postId": "viral",
                          "views": 50000, "likes": 900,
                          "recordedAt": NOW}, actor=EDITOR, now=NOW)
        job = ma.enqueue_job({"kind": "publish", "payload": {"x": 1},
                              "idempotencyKey": "job-fail"},
                             actor=EDITOR, now=NOW)["job"]
        ma.claim_job({"id": job["id"]}, actor=SYSTEM, now=NOW)
        ma.fail_job({"id": job["id"], "failureKind": "permanent",
                     "error": "رفض"}, actor=SYSTEM, now=NOW)
        payload = {"budget": {"provider": "runway", "currency": "USD",
                              "limit": 100, "spent": 95},
                   "tokenExpiries": [{"platform": "facebook",
                                      "accountId": "page-1",
                                      "expiresAt": "2026-12-30T10:00:00Z"}],
                   "viralViewsThreshold": 10000}
        result = ma.evaluate_alerts(payload, actor=EDITOR, now=NOW)
        self.assertTrue(result["ok"], result)
        kinds = {a["kind"] for a in result["alerts"]}
        self.assertTrue({"failed_jobs", "budget", "token_expiry",
                         "sensitive_inbox", "viral_spike",
                         "weekly_shortfall"} <= kinds, kinds)
        again = ma.evaluate_alerts(payload, actor=EDITOR, now=NOW)
        self.assertEqual(again["createdCount"], 0)
        self.assertEqual(again["openCount"], result["openCount"])
        alert = result["alerts"][0]
        acked = ma.ack_alert({"id": alert["id"]}, actor=EDITOR, now=NOW)
        self.assertEqual(acked["item"]["status"], "acknowledged")
        self.assertEqual(ma.list_alerts({"status": "open"}, actor=VIEWER)
                         ["total"], result["openCount"] - 1)

    # -- CRM وتكاليف ------------------------------------------------------
    def test_crm_status_and_no_invented_price(self):
        lead = ma.save_lead(
            {"customer": "عميل أول", "source": "facebook",
             "request": "كراسة رسم", "status": "new",
             "followUpAt": "2026-12-29T09:00:00Z", "price": 45,
             "priceApproved": True, "currency": "EGP"},
            actor=EDITOR, now=NOW)["lead"]
        # سعر المحرر لا يظهر معتمداً قبل الأدمن.
        self.assertIsNone(lead["price"])
        self.assertEqual(lead["priceStatus"], "pending_admin_approval")
        updated = ma.update_lead({"id": lead["id"], "status": "contacted"},
                                 actor=EDITOR, now=NOW)
        self.assertEqual(updated["lead"]["status"], "contacted")
        self.assertEqual(ma.list_leads({"status": "contacted"},
                                       actor=VIEWER)["total"], 1)
        approved = ma.approve_lead_price({"id": lead["id"]}, actor=ADMIN,
                                         now=NOW)
        self.assertEqual(approved["lead"]["price"], 45)
        no_price = ma.save_lead({"customer": "عميل تاني"},
                                actor=EDITOR, now=NOW)["lead"]
        self.assertIsNone(no_price["price"])
        self.assertEqual(no_price["priceStatus"], "unknown")
        denied = ma.approve_lead_price({"id": no_price["id"]}, actor=ADMIN,
                                       now=NOW)
        self.assertEqual(denied["code"], "price_unknown")

    def test_costs_roi_unknown_then_known(self):
        ma.record_cost({"provider": "runway", "tool": "video", "amount": 20,
                        "currency": "USD", "credits": 100,
                        "source": "manual"}, actor=EDITOR, now=NOW)
        summary = ma.costs_summary({}, actor=VIEWER, now=NOW)
        self.assertIsNone(summary["roi"])
        self.assertEqual(summary["roiStatus"], "unknown")
        self.assertEqual(summary["byProvider"]["runway"]["amounts"]["USD"],
                         20)
        self.assertEqual(summary["creditsTotal"], 100)
        ma.record_earning({"source": "facebook", "amount": 50,
                           "currency": "USD"}, actor=EDITOR, now=NOW)
        summary = ma.costs_summary({}, actor=VIEWER, now=NOW)
        self.assertEqual(summary["roi"], 1.5)
        self.assertEqual(summary["byCurrency"]["USD"]["net"], 30)

    # -- طابور ------------------------------------------------------------
    def test_queue_dedupe_retry_unknown_pause_kill(self):
        first = ma.enqueue_job(
            {"kind": "publish", "idempotencyKey": "k-1",
             "payload": {"title": "ريلز", "apiKey": "secret-value"}},
            actor=EDITOR, now=NOW)
        self.assertNotIn("apiKey", first["job"]["payload"])
        again = ma.enqueue_job({"kind": "publish", "idempotencyKey": "k-1"},
                               actor=EDITOR, now=NOW)
        self.assertTrue(again["duplicate"])
        job_id = first["job"]["id"]
        claimed = ma.claim_job({}, actor=SYSTEM, now=NOW)
        self.assertEqual(claimed["job"]["id"], job_id)
        failed = ma.fail_job({"id": job_id, "failureKind": "network",
                              "error": "انقطع"}, actor=SYSTEM, now=NOW)
        self.assertEqual(failed["job"]["status"], "queued")
        self.assertEqual(failed["job"]["backoffSeconds"], 30)
        early = ma.claim_job({"id": job_id}, actor=SYSTEM, now=NOW)
        self.assertEqual(early["code"], "not_ready")
        later = "2026-12-28T10:01:00Z"
        ma.claim_job({"id": job_id}, actor=SYSTEM, now=later)
        unknown = ma.fail_job({"id": job_id, "outcomeUnknown": True,
                               "error": "انقطع بعد الإرسال"},
                              actor=SYSTEM, now=later)
        self.assertEqual(unknown["job"]["status"], "unknown_outcome")
        self.assertFalse(unknown["job"]["retryable"])
        self.assertIsNone(ma.claim_job({}, actor=SYSTEM, now=later)["job"])
        self.assertEqual(
            ma.resolve_unknown_job({"id": job_id, "resolution": "requeue"},
                                   actor=EDITOR, now=later)["code"],
            "forbidden")
        resolved = ma.resolve_unknown_job(
            {"id": job_id, "resolution": "completed",
             "result": {"verified": True}}, actor=ADMIN, now=later)
        self.assertEqual(resolved["job"]["status"], "completed")
        # إيقاف/استئناف/قتل للأدمن فقط ويمنع السحب والإضافة.
        second = ma.enqueue_job({"kind": "sync", "idempotencyKey": "k-2"},
                                actor=EDITOR, now=NOW)["job"]
        self.assertEqual(ma.pause_queue({}, actor=EDITOR, now=NOW)["code"],
                         "forbidden")
        self.assertTrue(ma.pause_queue({}, actor=ADMIN, now=NOW)["ok"])
        self.assertEqual(ma.claim_job({}, actor=SYSTEM, now=NOW)["code"],
                         "queue_paused")
        self.assertTrue(ma.resume_queue({}, actor=ADMIN, now=NOW)["ok"])
        self.assertTrue(ma.set_kill_switch({"enabled": True}, actor=ADMIN,
                                           now=NOW)["ok"])
        self.assertEqual(
            ma.enqueue_job({"kind": "sync"}, actor=EDITOR, now=NOW)["code"],
            "kill_switch_active")
        self.assertEqual(ma.claim_job({"id": second["id"]}, actor=SYSTEM,
                                      now=NOW)["code"], "kill_switch_active")
        self.assertTrue(ma.set_kill_switch({"enabled": False}, actor=ADMIN,
                                           now=NOW)["ok"])
        claimed = ma.claim_job({"id": second["id"]}, actor=SYSTEM, now=NOW)
        done = ma.complete_job({"id": second["id"],
                                "result": {"ok": True}},
                               actor=SYSTEM, now=NOW)
        self.assertEqual(done["job"]["status"], "completed")
        self.assertTrue(ma.complete_job({"id": second["id"]}, actor=SYSTEM,
                                        now=NOW)["duplicate"])
        self.assertEqual(claimed["job"]["attempts"], 1)

    def test_dispatch_whitelist(self):
        self.assertTrue(ma.dispatch("status", {}, actor=VIEWER,
                                    now=NOW)["ok"])
        unknown = ma.dispatch("drop_everything", {}, actor=OWNER, now=NOW)
        self.assertFalse(unknown["ok"])
        self.assertIn("status", unknown["functions"])


if __name__ == "__main__":
    unittest.main()
