"""اختبارات v0.1.50: بث ميديا/كاميرا/لعبة + استخدام شخصي بلا دخول."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))
try:
    import httpx  # noqa: F401
except ImportError:
    import types
    sys.modules["httpx"] = types.ModuleType("httpx")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_camera_game_fix_in_main():
    main = read("electron", "main.js")
    assert "setDisplayMediaRequestHandler" in main
    assert "desktopCapturer.getSources" in main
    assert "setPermissionRequestHandler" in main
    assert "useSystemPicker" in main
    assert "capture:sources" in main and "capture:select" in main
    preload = read("electron", "preload.js")
    assert "captureSources" in preload and "remoteStart" in preload


def test_media_broadcast_features():
    js = read("electron", "renderer", "media_broadcast.js")
    for needle in ["قائمة التشغيل", "مفضلة", "webkitdirectory", "playIndex",
                   "Ducking", "scene", "break", "countdownUntil", "pushAlert",
                   "MediaRecorder", "remotePoll", "vertical", "فحص قبل البث",
                   "sc-assistant-toggle", "Ctrl+Shift+A", "localStorage"]:
        assert needle in js, needle
    index = read("electron", "renderer", "index.html")
    assert "media_broadcast.js" in index


def test_no_login_window_personal_mode():
    index = read("electron", "renderer", "index.html")
    assert "auth-gate" not in index
    assert "lock-app" not in index and "logout-app" not in index
    app = read("electron", "renderer", "app.js")
    assert "/auth/personal" in app
    assert "استخدام شخصي" in app
    server = read("electron", "sidecar", "server.py")
    assert '"/auth/personal"' in server


def test_personal_session_creates_owner(tmp_path=None):
    import tempfile
    from providers import store
    import local_auth
    original = store.folder
    with tempfile.TemporaryDirectory() as tmp:
        store.folder = lambda: tmp
        try:
            first = local_auth.personal_session()
            assert first["ok"] and first["personal"] and first["sessionToken"]
            assert first["user"]["role"] == "owner"
            second = local_auth.personal_session()
            assert second["ok"] and second["user"]["id"] == first["user"]["id"]
            assert local_auth.me(second["sessionToken"])["ok"]
        finally:
            store.folder = original


def test_pro_live_features():
    js = read("electron", "renderer", "pro_live.js")
    for needle in ["مخرج ذكي", "ترجمة صوتية", "قص ريلز", "رد بالصوت",
                   "تتبّع الوش", "إضاءة ذكية", "جودة متكيفة", "ضيف برابط",
                   "تحليل الجمهور", "أرشيف يبحث بالكلام", "RTCPeerConnection",
                   "FaceDetector", "sc-live-transcript"]:
        assert needle in js, needle
    assert "pro_live.js" in read("electron", "renderer", "index.html")


def test_voice_templates_updates():
    voice = read("electron", "renderer", "voice_commands.js")
    for needle in ["أمر صوتي", "ar-EG", "افتح", "مشهد", "قالب", "Ctrl+Shift+V"]:
        assert needle in voice, needle
    tpl = read("electron", "renderer", "platform_templates.js")
    for needle in ["1280, 720", "1080, 1920", "لوجو ثابت", "كل مقاسات المنصات",
                   "SCPlatformTemplate"]:
        assert needle in tpl, needle
    main = read("electron", "main.js")
    assert "desktop-stable" in read("electron", "updater.js")
    assert "فحص عند الفتح" in main and "فحص في الخلفية" in main
    assert "Notification" in main
    banner = read("electron", "renderer", "update_banner.js")
    assert "desktop-stable" in banner and "updateInstall" in banner
    index = read("electron", "renderer", "index.html")
    for name in ["voice_commands.js", "platform_templates.js", "update_banner.js"]:
        assert name in index, name


if __name__ == "__main__":
    test_camera_game_fix_in_main()
    test_media_broadcast_features()
    test_no_login_window_personal_mode()
    test_personal_session_creates_owner()
    test_pro_live_features()
    test_voice_templates_updates()
    print("media_broadcast_test: 6/6 passed")
