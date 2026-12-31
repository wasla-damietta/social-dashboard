"""اختبارات الدفعة الكبيرة v0.1.49."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "electron", "sidecar"))
sys.path.insert(0, os.path.dirname(__file__))
import types
if "httpx" not in sys.modules:
    _h = types.ModuleType("httpx")
    _h.HTTPError = type("HTTPError", (Exception,), {})
    sys.modules["httpx"] = _h


class BigBatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from providers import store
        store.workspace_folder = lambda: self.tmp.name
        import big_batch_api
        self.api = big_batch_api

    def tearDown(self):
        self.tmp.cleanup()

    def test_state_defaults_and_catalogs(self):
        s = self.api.state()["state"]
        self.assertTrue(s["assistant"]["periodic"])
        self.assertEqual(len(s["mixer"]["channels"]), 6)
        self.assertGreaterEqual(len(s["voices"]), 5)
        self.assertIn("multistream", s["limits"])

    def test_stream_key_never_returned(self):
        r = self.api.save_section({"section": "live", "values": {"targets": [
            {"platform": "youtube", "rtmpUrl": "rtmp://a.rtmp.youtube.com/live2",
             "streamKey": "secret-key-1234", "enabled": True}]}})
        self.assertTrue(r["ok"])
        target = r["state"]["live"]["targets"][0]
        self.assertNotIn("streamKey", target)
        self.assertTrue(target["streamKeyMasked"].endswith("1234"))
        self.assertEqual(target["status"], "ready-to-connect")

    def test_bad_rtmp_rejected(self):
        r = self.api.save_section({"section": "live", "values": {"targets": [
            {"platform": "youtube", "rtmpUrl": "https://example.com", "streamKey": "x"}]}})
        self.assertFalse(r["ok"])

    def test_mixer_gain_clamped(self):
        r = self.api.save_section({"section": "mixer", "values": {"channels": [
            {"id": "mic", "name": "المقدم", "gain": 9, "muted": False, "solo": False}]}})
        self.assertEqual(r["state"]["mixer"]["channels"][0]["gain"], 1.5)

    def test_autopilot_report(self):
        self.api.save_section({"section": "autopilot", "values": {
            "enabled": True, "rules": [{"text": "رد على الأسئلة المتكررة"}]}})
        self.api.autopilot_activity({"text": "رديت على تعليق", "kind": "reply"})
        report = self.api.autopilot_report()["report"]
        self.assertIn("اشتغل لوحدك", report)
        self.assertIn("رديت على تعليق", report)

    def test_guest_clip_episode(self):
        self.assertTrue(self.api.guest_invite({"name": "ضيف"})["guest"]["code"])
        self.assertEqual(self.api.add_clip({"atSec": 40})["clip"]["durationSec"], 30)
        self.assertEqual(self.api.add_episode({"title": "حلقة 1"})["episode"]["status"], "ready")

    def test_voice_search_and_commands(self):
        self.api.add_episode({"title": "حلقة الزعتر"})
        found = self.api.voice_search({"q": "الزعتر"})
        self.assertTrue(any(i["kind"] == "حلقة بودكاست" for i in found["items"]))
        self.assertEqual(self.api.parse_command({"text": "افتح الميكسر"})["action"], "open-live")
        self.assertEqual(self.api.parse_command({"text": "انشر ريلز عن الزعتر"})["action"], "draft-post")
        self.assertEqual(self.api.parse_command({"text": "ابحث عن قالب"})["action"], "search")

    def test_stream_platform_catalog(self):
        s = self.api.state()["state"]
        ids = [p["id"] for p in s["streamPlatforms"]]
        for pid in ("kick", "twitch", "youtube", "facebook", "tiktok",
                    "instagram", "x", "rumble", "trovo", "custom"):
            self.assertIn(pid, ids)
        kick = next(p for p in s["streamPlatforms"] if p["id"] == "kick")
        self.assertTrue(kick["rtmpUrl"].startswith("rtmps://"))
        self.assertGreaterEqual(len(kick["steps"]), 3)
        self.assertIn("podcast", s["mixerPresets"])

    def test_mixer_eq_pan_master_clamped(self):
        r = self.api.save_section({"section": "mixer", "values": {
            "master": 9, "preset": "podcast", "effect": "bogus", "channels": [
                {"id": "mic", "name": "المقدم", "gain": 1, "pan": 5,
                 "eq": {"bass": 99, "mid": -99, "treble": 3}}]}})
        m = r["state"]["mixer"]
        self.assertEqual(m["master"], 1.5)
        self.assertEqual(m["preset"], "podcast")
        self.assertEqual(m["effect"], "none")
        self.assertEqual(m["channels"][0]["pan"], 1.0)
        self.assertEqual(m["channels"][0]["eq"], {"bass": 12.0, "mid": -12.0, "treble": 3.0})

    def test_target_update_preserves_key_and_dedupes(self):
        self.api.save_section({"section": "live", "values": {"targets": [
            {"platform": "kick", "rtmpUrl": "rtmps://example.com/app",
             "streamKey": "kick-secret-7777", "enabled": True}]}})
        r = self.api.save_section({"section": "live", "values": {"targets": [
            {"platform": "kick", "rtmpUrl": "rtmps://example.com/app",
             "streamKey": "", "enabled": False}]}})
        targets = r["state"]["live"]["targets"]
        self.assertEqual(len(targets), 1)
        self.assertTrue(targets[0]["streamKeyMasked"].endswith("7777"))
        self.assertFalse(targets[0]["enabled"])

    def test_broadcast_targets_main_only_keys(self):
        # المفاتيح الكاملة للعملية الرئيسية بس؛ الحالة العامة مقنّعة دايمًا
        self.api.save_section({"section": "live", "values": {"targets": [
            {"platform": "youtube", "rtmpUrl": "rtmp://a.rtmp.youtube.com/live2",
             "streamKey": "yt-secret-1111", "enabled": True},
            {"platform": "kick", "rtmpUrl": "rtmps://example.com/app",
             "streamKey": "kick-secret-2222", "enabled": False}]}})
        public = self.api.state()["state"]["live"]["targets"]
        self.assertTrue(all("streamKey" not in t for t in public))
        result = self.api.broadcast_targets()
        self.assertTrue(result["ok"])
        self.assertEqual(result["configured"], 2)
        self.assertEqual(len(result["targets"]), 1)  # المفعّلة بس
        self.assertEqual(result["targets"][0]["platform"], "youtube")
        self.assertEqual(result["targets"][0]["streamKey"], "yt-secret-1111")

    def test_test_target_states(self):
        import socket
        missing = self.api.test_target({"platform": "tiktok", "rtmpUrl": "", "streamKey": ""})
        self.assertEqual(missing["status"], "setup-required")
        no_key = self.api.test_target(
            {"platform": "twitch", "rtmpUrl": "rtmp://live.twitch.tv/app", "streamKey": ""})
        self.assertEqual(no_key["status"], "setup-required")
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
        port = srv.getsockname()[1]
        try:
            ok = self.api.test_target({"platform": "custom",
                                       "rtmpUrl": "rtmp://127.0.0.1:%d/app" % port,
                                       "streamKey": "k"})
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["status"], "ready-to-connect")
        finally:
            srv.close()
        down = self.api.test_target({"platform": "custom",
                                     "rtmpUrl": "rtmp://127.0.0.1:9/app", "streamKey": "k"})
        self.assertEqual(down["status"], "unreachable")

    def test_live_channels_chat_noise(self):
        s = self.api.state()["state"]
        ids = [c["id"] for c in s["mixer"]["channels"]]
        self.assertEqual(ids, ["mic", "guest", "music", "game", "system", "fx"])
        self.assertTrue(s["mixer"]["noiseRemoval"])
        r = self.api.save_section({"section": "mixer", "values": {
            "noiseRemoval": False, "echoAmount": 9, "channels": s["mixer"]["channels"]}})
        self.assertFalse(r["state"]["mixer"]["noiseRemoval"])
        self.assertEqual(r["state"]["mixer"]["echoAmount"], 1.0)
        r = self.api.save_section({"section": "live", "values": {
            "reactions": 42, "chat": [{"name": "أحمد", "text": "أهلًا بالبث", "platform": "kick"},
                                      {"name": "", "text": ""}]}})
        self.assertEqual(r["state"]["live"]["reactions"], 42)
        self.assertEqual(len(r["state"]["live"]["chat"]), 1)
        self.assertEqual(r["state"]["live"]["chat"][0]["name"], "أحمد")


    def test_soundcard_power_mode_ducking_monitor(self):
        s = self.api.state()["state"]
        m = s["mixer"]
        self.assertTrue(m["power"])
        self.assertEqual(m["mode"], "")
        self.assertFalse(m["ducking"])
        self.assertEqual(m["monitor"], 0.9)
        r = self.api.save_section({"section": "mixer", "values": {
            "channels": m["channels"], "power": False, "mode": "ktv",
            "ducking": True, "monitor": 9, "reverbAmount": 5}})
        m2 = r["state"]["mixer"]
        self.assertFalse(m2["power"])
        self.assertEqual(m2["mode"], "ktv")
        self.assertTrue(m2["ducking"])
        self.assertEqual(m2["monitor"], 1.5)
        self.assertEqual(m2["reverbAmount"], 1.0)
        # وضع غير معروف يرجع فاضي، والباور يرجع يشتغل
        r = self.api.save_section({"section": "mixer", "values": {
            "channels": m["channels"], "power": True, "mode": "bogus",
            "ducking": False, "monitor": -1, "reverbAmount": -1}})
        m3 = r["state"]["mixer"]
        self.assertTrue(m3["power"])
        self.assertEqual(m3["mode"], "")
        self.assertEqual(m3["monitor"], 0.0)
        self.assertEqual(m3["reverbAmount"], 0.0)
        for mode in ("pop", "mc", "primal"):
            r = self.api.save_section({"section": "mixer", "values": {
                "channels": m["channels"], "mode": mode}})
            self.assertEqual(r["state"]["mixer"]["mode"], mode)


if __name__ == "__main__":
    unittest.main()
