"""فحص سريع: يبني كل الشاشات والنوافذ بصفحة وهمية وبيانات اختبار."""
from datetime import date, timedelta
from unittest.mock import MagicMock

import flet as ft

import main as app

today = date.today()
store = {
    "accounts": {"youtube": {"key": "k", "channel": "@c"},
                 "youtube#2": {"key": "k", "channel": "@d", "label": "الأطفال"}},
    "stats": {"youtube#2": {"followers": 20, "views": 5}, "youtube": {"followers": 1500, "views": 2_000_000, "likes": 5, "comments": 1}},
    "posts": [
        {"id": 1, "title": "فيديو", "text": "فكرة", "platform": "youtube", "date": str(today), "status": "مجدول"},
        {"id": 2, "title": "قديم", "text": "x", "platform": "", "date": "2020-01-01", "status": "مجدول"},
        {"id": 3, "title": "منشور", "text": "y", "platform": "tiktok", "date": "", "status": "منشور"},
    ],
    "history": {str(today - timedelta(days=1)): {"youtube": 1000}, str(today): {"youtube": 1500}},
}
assert app.next_key({"a": 1}, "a") == "a#2" and app.next_key({}, "a") == "a"
assert app.next_key({"a": 1, "a#2": 1}, "a") == "a#3" and app.base("a#3") == "a"
assert app.order_keys({"youtube#2": 1, "tiktok": 1, "youtube": 1}) == ["youtube", "youtube#2", "tiktok"]
assert app.account_name("youtube#2", {"label": "الأطفال"}) == "YouTube · الأطفال"
assert app.account_name("youtube#3", {}) == "YouTube 3"
assert app.shade("#000000", "youtube#2") == "#3F3F3F" and app.shade("#102030", "youtube") == "#102030"
assert app.short(1500) == "1.5K" and app.short(None) == "—"
assert app.growth(store["history"], today) == 50

assert app.parse_telegram('<div class="tgme_page_extra">11 234 subscribers</div>') == 11234
assert app.parse_telegram('<div class="tgme_page_extra">56 members, 3 online</div>') == 56
assert app.last_part("https://youtube.com/@abc?si=1") == "@abc"

assert len(app.ALL) == 93 and app.AUTO <= set(app.FETCHERS)
app.get_page = lambda url: '<meta content="1.2K Followers • 5 Threads">'
assert app.fetch_threads({"user": "@a"}) == {"followers": 1200}
assert "twitch" in app.AUTO and "twitch" not in app.RELIABLE and "reddit" in app.RELIABLE
assert app.generic_count('<meta content="12.5K Followers">') == 12500
assert app.generic_count('{"followerCount":4321}') == 4321
assert app.generic_count("... Followers and 7 Followers") == 7
assert app.generic_count("nothing here") is None
app.get_page = lambda url: "<html>no numbers</html>"
assert app.fetch_generic({"url": "https://x.example/a", "manual": "1,500"}) == {"followers": 1500}
try:
    app.fetch_generic({"url": "https://x.example/a", "manual": ""})
    raise AssertionError("should fail")
except ValueError as error:
    assert "تسجيل دخول" in str(error)
app.get_page = lambda url: '<span>3.4M Subscribers</span>'
assert app.fetch_generic({"url": "https://x.example/a"}) == {"followers": 3_400_000}
assert app.account_link("twitch", {"url": "https://twitch.tv/me"}, {}) == "https://twitch.tv/me"
app.get_json = lambda url, params=None: {"followers_total": 7, "videos_total": 3, "views_total": 90}
assert app.fetch_dailymotion({"user": "a"}) == {"followers": 7, "posts": 3, "views": 90}
app.get_json_ua = lambda url: {"data": {"subreddit": {"subscribers": 12}}}
assert app.fetch_reddit({"user": "u/x"}) == {"followers": 12}
app.get_json_ua = lambda url: {"followers": 5}
assert app.fetch_chess({"user": "Magnus"}) == {"followers": 5}
assert {"reddit", "gitlab", "lichess", "codeforces", "chess.com", "dailymotion"} <= app.AUTO

app.FETCHERS["youtube"] = lambda creds: {"followers": 1600}
app.load_shared = lambda: {
    "platforms": {"tiktok": {"followers": 32, "likes": 114, "views": None},
                  "facebook": {"followers": None}},
    "history": [{"date": str(today), "followers": {"tiktok": 32, "facebook": None}}],
}
app.find_update = lambda current: (99, "https://example.com/a.apk")
assert app.account_link("telegram", {"chat": "@abc"}, {}) == "https://t.me/abc"
assert app.daily_change(store["history"], "youtube") == 500
page = MagicMock()
page.client_storage.get.side_effect = store.get
page.run_thread.side_effect = lambda work: work()
_orig_find_desktop = app.find_desktop_update
app.find_desktop_update = lambda current: None
app.find_update = lambda current: None
app.main(page)
assert store["accounts"]["tiktok"] == {"shared": True}
assert "facebook" not in store["accounts"]
assert store["history"][str(today)]["tiktok"] == 32


def walk(control):
    yield control
    for child in control._get_children():
        yield from walk(child)


def everything():
    return [c for root in [page.add.call_args[0][0]] for c in walk(root)]


nav = page.navigation_bar
for tab in range(5):
    nav.selected_index = tab
    nav.on_change(MagicMock(control=nav))
    controls = everything()
    for control in controls:
        control.before_update()
    if tab == 2:
        for button in [c for c in controls if isinstance(c, ft.ElevatedButton)]:
            button.on_click(None)
store["layout"] = "hub"  # شكل «المركز» مع حسابات مربوطة
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
_hub = everything()
for control in _hub:
    control.before_update()
assert any(c.data == "hub-center" for c in _hub)
assert any(str(c.data).startswith("hub-node-") for c in _hub)
store["layout"] = "classic"
nav.selected_index = 1
nav.on_change(MagicMock(control=nav))
cards = [c for c in everything() if isinstance(c, ft.Container) and c.on_click]
cards[0].on_click(None)
for control in everything():
    control.before_update()
    if isinstance(control, ft.ElevatedButton):
        control.on_click(None)
assert app.parse_amount("12,5") == 12.5 and app.parse_amount("0") is None
assert app.parse_amount("abc") is None and app.parse_amount(None) is None
_acc = {"a": {}, "b": {}}
_hist = {str(today): {"a": 110, "b": 50}, str(today - timedelta(days=2)): {"a": 100, "b": 50}}
_lines = app.weekly_summary({"youtube": {}, "tiktok": {}}, {}, {
    str(today): {"youtube": 110, "tiktok": 50},
    str(today - timedelta(days=2)): {"youtube": 100, "tiktok": 50}})
assert len(_lines) == 4 and "+10" in _lines[0] and "بلا تغير" in _lines[2], _lines
assert app.links_text({"telegram": {"chat": "@abc"}}, {}) == "Telegram: https://t.me/abc"
nav.selected_index = 1
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "income").on_click(None)
for control in everything():
    control.before_update()
    if isinstance(control, ft.ElevatedButton):
        control.on_click(None)
assert app.ai_text({"content": [{"type": "text", "text": "مرحبا"}, {"type": "x"}]}) == "مرحبا"
assert "قهوة" in app.ai_prompt("ideas", "قهوة", "يوتيوب", "العربية", "") and "A: 1" in app.ai_prompt("report", "", "", "", "A: 1")
class _R:
    def __init__(self, code, body=None):
        self.status_code, self.body = code, body or {}
    def json(self):
        return self.body
for code, word in ((401, "المفتاح"), (429, "الطلبات"), (500, "500")):
    app.httpx.post = lambda *a, _c=code, **k: _R(_c)
    try:
        app.ai_request("k", "s", "p")
        raise AssertionError("should fail")
    except ValueError as error:
        assert word in str(error), error
assert app.gemini_text({"candidates": [{"content": {"parts": [{"text": "أ"}, {"text": "ب"}]}}]}) == "أب"
for bad in ({}, {"candidates": [{}]}, {"candidates": [{"finishReason": "SAFETY"}]}):
    try:
        app.gemini_text(bad)
        raise AssertionError("should fail")
    except ValueError:
        pass
for code, word in ((403, "المفتاح"), (429, "المجانية"), (500, "500")):
    app.httpx.post = lambda *a, _c=code, **k: _R(_c)
    try:
        app.ai_request("k", "s", "p", "gemini")
        raise AssertionError("should fail")
    except ValueError as error:
        assert word in str(error), error
app.httpx.post = lambda *a, **k: _R(200, {"candidates": [{"content": {"parts": [{"text": "g"}]}}]})
assert app.ai_request("k", "s", "p", "gemini") == "g"
app.httpx.post = lambda *a, **k: _R(200, {"content": [{"type": "text", "text": "ok"}]})
assert app.ai_request("k", "s", "p") == "ok"
_seen = {}
app.httpx.post = lambda url, **k: (_seen.update(url=url, body=k["json"], auth=k["headers"]["authorization"])
                                   or _R(200, {"choices": [{"message": {"content": "رد"}}]}))
for _p in app.COMPAT:
    assert app.ai_request("sk-1", "s", "p", _p, [("user", "a"), ("assistant", "b")], "m1") == "رد"
    assert _seen["body"]["model"] == "m1" and _seen["auth"] == "Bearer sk-1"
    assert [m["role"] for m in _seen["body"]["messages"]] == ["system", "user", "assistant", "user"]
    assert _p in app.KEY_NAME and app.KEY_NAME[_p] == f"ai_key_{_p}"
app.ai_request("sk-1", "s", "p", "deepseek")
assert _seen["body"]["model"] == "deepseek-chat" and "deepseek" in _seen["url"]
for _code, _word in ((401, "المفتاح"), (429, "الرصيد"), (404, "404")):
    app.httpx.post = lambda *a, _c=_code, **k: _R(_c)
    try:
        app.ai_request("k", "s", "p", "openai")
        raise AssertionError("should fail")
    except ValueError as error:
        assert _word in str(error), error
app.httpx.post = lambda *a, **k: _R(200, {"choices": []})
try:
    app.ai_request("k", "s", "p", "openai")
    raise AssertionError("should fail")
except ValueError:
    pass
_names = [n for tools in app.AI_TOOLS.values() for n, *_ in tools]
assert len(_names) == len(set(_names)) == len(app.TOOL_URL) and len(_names) > 100
assert all(u.startswith("https://") for u in app.TOOL_URL.values())
assert all(t[3] in app.PRICE_COLOR for tools in app.AI_TOOLS.values() for t in tools)
assert "Midjourney" in app.ai_prompt("prompt", "قطة", "", "", "", "صورة", "Midjourney")
assert app.valid_date("") == "" and app.valid_date("2026-12-31") == "2026-12-31"
assert app.valid_date("31-12-2026") is None and app.valid_date("2026-13-01") is None
assert [p["id"] for p in app.sort_posts(store["posts"])] == [2, 1, 3]
assert app.number("1.2K subscribers") == 1200
assert set(sum(app.CATEGORIES.values(), [])) == set(app.ALL)
app.get_page = lambda url: '"subscriberCountText":"44 subscribers","viewCountText":"34,733 views"'
assert app.youtube_public("@abc") == {"followers": 44, "views": 34733}

# صديق يفتح التطبيق لأول مرة ويختار حساباته
empty = {}
friend = MagicMock()
friend.client_storage.get.side_effect = empty.get
friend.client_storage.set.side_effect = empty.__setitem__
friend.run_thread.side_effect = lambda work: work()
app.main(friend)
page = friend
assert friend.navigation_bar.visible is False
options = [c for c in everything() if isinstance(c, ft.Container) and c.on_click]
assert len(options) == 2
options[0].on_click(None)
assert empty["mode"] == "own" and not empty["accounts"]
nav = friend.navigation_bar
for tab in range(5):
    nav.selected_index = tab
    nav.on_change(MagicMock(control=nav))
    for control in everything():
        control.before_update()
    if tab == 2:
        next(c for c in everything() if c.data == "all").on_click(None)
        rows = [c for c in everything() if c.data == "card"]
        assert len(rows) == len(app.ALL)
        for row in rows:
            row.on_click(None)
# استوديو الذكاء الاصطناعي: بلا مفتاح ثم بمفتاح
nav = friend.navigation_bar
nav.selected_index = 3
nav.on_change(MagicMock(control=nav))
empty.pop("ai_key", None)
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai-tools").on_click(None)
assert len([c for c in everything() if c.data == "tool"]) == len(app.TOOL_URL)
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "أفكار").on_click(None)
key_button = next(c for c in everything() if c.data == "ai-key")
key_button.on_click(None)
assert "ai_key" not in empty
empty["ai_key"] = "sk-test-1234567890"
app.ai_request = lambda key, system, prompt, provider="claude", history=None, model=None: "عنوان الفكرة\nتفاصيل"
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if c.data == "ai-input").on_change(MagicMock(control=MagicMock(value="قهوة")))
next(c for c in everything() if c.data == "ai-go").on_click(None)
next(c for c in everything() if c.data == "ai-save").on_click(None)
def mode_button(label):
    return next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == label)

mode_button("أدوات AI").on_click(None)
assert len([c for c in everything() if c.data == "tool"]) == len(app.TOOL_URL)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == app.PAID).on_click(None)
_paid = [c for c in everything() if c.data == "tool"]
assert 0 < len(_paid) < len(app.TOOL_URL)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "الكل").on_click(None)
mode_button("برومبت صورة/فيديو").on_click(None)
next(c for c in everything() if c.data == "ai-input").on_change(MagicMock(control=MagicMock(value="قطة")))
next(c for c in everything() if isinstance(c, ft.Dropdown) and c.label == "الأداة").on_change(MagicMock(control=MagicMock(value="Midjourney")))
next(c for c in everything() if c.data == "ai-go").on_click(None)
next(c for c in everything() if c.data == "ai-open").on_click(None)
mode_button("أفكار").on_click(None)
next(c for c in everything() if c.data == "ai-input").on_change(MagicMock(control=MagicMock(value="قهوة")))
next(c for c in everything() if c.data == "ai-go").on_click(None)
next(c for c in everything() if c.data == "ai-save").on_click(None)
assert empty["posts"][0]["title"] == "عنوان الفكرة" and empty["posts"][0]["status"] == "فكرة"
# Gemini: مفتاح منفصل عن Claude
next(c for c in everything() if c.data == "provider" and "Gemini" in c.text).on_click(None)
assert empty["ai_provider"] == "gemini"
next(c for c in everything() if c.data == "ai-key").on_click(None)
assert "ai_key_gemini" not in empty
empty["ai_key_gemini"] = "AIza-test-key-123456"
next(c for c in everything() if c.data == "provider" and "Gemini" in c.text).on_click(None)
next(c for c in everything() if c.data == "ai-input").on_change(MagicMock(control=MagicMock(value="شاي")))
next(c for c in everything() if c.data == "ai-go").on_click(None)
assert next(c for c in everything() if c.data == "ai-save")
# الشاشة الرئيسية: بطاقات المنصات + المساعد الشخصي
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
assert next(c for c in everything() if c.data == "home-add")
assert next(c for c in everything() if c.data == "home-tools")
next(c for c in everything() if c.data == "home-assistant").on_click(None)
next(c for c in everything() if c.data == "chat-chip").on_click(None)
assert any(isinstance(c, ft.Text) and c.value == "عنوان الفكرة\nتفاصيل" for c in everything())
next(c for c in everything() if c.data == "chat-clear").on_click(None)
from datetime import date as _d, timedelta as _td
_h = {str(_d.today() - _td(days=3)): {"a": 100}, str(_d.today()): {"a": 130}}
assert app.follower_delta(_h, "a", 7) == 30 and app.follower_delta(_h, "a", 1) is None
assert app.follower_delta(_h, "zz", 7) is None
# نسخة الكمبيوتر: تبدأ فارغة ولا تعرض خيار عجائب البحر
app.SHARED_OPTION = False
desk_store = {}
desk = MagicMock()
desk.client_storage.get.side_effect = desk_store.get
desk.client_storage.set.side_effect = desk_store.__setitem__
desk.run_thread.side_effect = lambda work: work()
desk.platform = ft.PagePlatform.WINDOWS
app.main(desk)
assert desk.navigation_bar.visible is True and not desk_store.get("accounts")
page = desk
nav = desk.navigation_bar
assert len(nav.destinations) == 8 and desk.window.width > 900
for _tab in range(len(nav.destinations)):  # كل تبويبات الكمبيوتر تُرسم دون أخطاء
    nav.selected_index = _tab
    nav.on_change(MagicMock(control=nav))
    assert desk.update.called and everything()
nav.selected_index = 1
nav.on_change(MagicMock(control=nav))
assert any(c.data == "games-link" for c in everything())
nav.selected_index = 2
nav.on_change(MagicMock(control=nav))
assert next(c for c in everything() if c.data == "ai-tab-tools")
next(c for c in everything() if c.data == "ai-tab-assistant").on_click(None)
nav.selected_index = len(nav.destinations) - 1
nav.on_change(MagicMock(control=nav))
labels = [c.text for c in everything() if isinstance(c, ft.ElevatedButton)]
assert "متابعة عجائب البحر" not in labels and "التحويل إلى حساباتي" not in labels
_rel = [{"tag_name": "v30", "assets": [{"name": "a.apk", "browser_download_url": "x"}]},
        {"tag_name": "desktop-5", "assets": [{"name": "w.zip", "browser_download_url": "u5"}]},
        {"tag_name": "desktop-9", "assets": [{"name": "w.zip", "browser_download_url": "u9"}]},
        {"tag_name": "desktop-12", "draft": True, "assets": [{"name": "w.zip", "browser_download_url": "u12"}]}]
_real_get_json = app.get_json
app.get_json = lambda url, params: _rel
assert _orig_find_desktop(4) == (9, "u9")
assert _orig_find_desktop(9) is None
app.get_json = _real_get_json
import os, tempfile
_root = tempfile.mkdtemp()
os.makedirs(os.path.join(_root, "inner", "data"))
open(os.path.join(_root, "inner", "Social Counter.exe"), "w").close()
assert app.find_payload(_root, "social counter.exe") == os.path.join(_root, "inner")
assert app.find_payload(_root, "missing.exe") is None
_script = app.update_script("C:\\src", "C:\\app", "C:\\app\\x.exe", 123)
assert "robocopy" in _script and "PID eq 123" in _script and "start" in _script
app.find_desktop_update = lambda current: None
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "تحقق من التحديثات").on_click(None)
switch = next(c for c in everything() if c.data == "auto-update")
assert switch.value is True
switch.on_change(MagicMock(control=MagicMock(value=False)))
assert desk_store["auto_update"] is False
app.find_desktop_update = lambda current: (99, "https://example.invalid/w.zip")
app.install_desktop_update = lambda url, progress=None: True
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "تحقق من التحديثات").on_click(None)
desk.open.assert_called()


# الاختيار بين الشكلين من الإعدادات (نسخة الكمبيوتر)
nav.selected_index = len(nav.destinations) - 1
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "layout-hub").on_click(None)
assert desk_store["layout"] == "hub"
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
_dh = everything()
for control in _dh:
    control.before_update()
assert any(c.data == "hub-new" for c in _dh)  # بلا حسابات: رسالة ربط بدل المركز
# إضافات النشر: كل منصة ملف مستقل
import plugins as _pl
_sent = []
def _fake_post(url, **k):
    _sent.append((url, k.get("json"), k.get("headers")))
    if "createSession" in url:
        return _R(200, {"accessJwt": "tok", "did": "did:plc:x"})
    return _R(200, {})
app.httpx.post = _fake_post
assert set(_pl.PLUGINS) == {"telegram", "bluesky", "mastodon", "discord", "x", "threads", "whatsapp", "reddit"}
assert _pl.PLUGINS["telegram"].publish({"token": "T", "chat": "@c"}, "مرحبا")
assert _sent[-1][0] == "https://api.telegram.org/botT/sendMessage" and _sent[-1][1] == {"chat_id": "@c", "text": "مرحبا"}
_pl.PLUGINS["bluesky"].publish({"handle": "a.bsky.social", "password": "pw"}, "نص")
assert "createSession" in _sent[-2][0] and _sent[-1][1]["record"]["text"] == "نص"
assert _sent[-1][2]["authorization"] == "Bearer tok" and _sent[-1][1]["repo"] == "did:plc:x"
_pl.PLUGINS["mastodon"].publish({"instance": "https://mastodon.social/", "token": "m"}, "x")
assert _sent[-1][0] == "https://mastodon.social/api/v1/statuses" and _sent[-1][1] == {"status": "x"}
_pl.PLUGINS["discord"].publish({"webhook": "https://discord.com/api/webhooks/1/a"}, "x")
assert _sent[-1][1] == {"content": "x"}
for _bad in (lambda: _pl.PLUGINS["discord"].publish({"webhook": "http://evil.example/x"}, "x"),
             lambda: _pl.PLUGINS["mastodon"].publish({"instance": "a/b", "token": "m"}, "x"),
             lambda: _pl.PLUGINS["x"].check("a" * 281), lambda: _pl.PLUGINS["x"].check("  ")):
    try:
        _bad()
        raise AssertionError("should fail")
    except _pl.PublishError:
        pass
assert _pl.PLUGINS["x"].share_url("a b#") == "https://twitter.com/intent/tweet?text=a%20b%23"
assert not _pl.PLUGINS["telegram"].ready({}) and _pl.PLUGINS["x"].ready({})
app.httpx.post = lambda *a, **k: _R(401)
try:
    _pl.PLUGINS["telegram"].publish({"token": "T", "chat": "@c"}, "x")
    raise AssertionError("should fail")
except _pl.PublishError as error:
    assert "غير صحيح" in str(error)
app.httpx.post = _fake_post
# واجهة النشر على نسخة الكمبيوتر
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "hub-new").on_click(None)
next(c for c in everything() if c.data == "pub-text").on_change(MagicMock(control=MagicMock(value="منشور تجريبي")))
desk_store["pub_telegram"] = {"token": "T", "chat": "@c"}
next(c for c in everything() if c.data == "pub-telegram").on_change(MagicMock(control=MagicMock(value=True)))
next(c for c in everything() if c.data == "pub-x").on_change(MagicMock(control=MagicMock(value=True)))
next(c for c in everything() if c.data == "pub-go").on_click(None)
_dialog = desk.open.call_args[0][0]
assert "تأكيد" in _dialog.title.value
_sent.clear()
_dialog.actions[-1].on_click(None)
assert _sent and _sent[-1][1]["text"] == "منشور تجريبي"
desk.launch_url.assert_called()
assert any(isinstance(c, ft.Text) and "تيليجرام" in (c.value or "") for c in everything())
assert desk_store["pub_log"][-1]["to"] == ["تيليجرام", "X"]

# ---- سوشيالفيرس: طبقة الاتصال بالباك اند من داخل التطبيق ----
class FakeBackend:
    """باك اند وهمي: يسجّل ما يطلبه التطبيق ويرد كأنه السيرفر الحقيقي."""

    def __init__(self, base_url=None, api_key=""):
        self.base_url = base_url
        self.enabled = False
        self.connected = []
        self.calls = []

    def health(self):
        return {"status": "ok", "database": "ok", "plugins": 1}

    def plugins(self):
        return {"plugins": [{"id": "telegram", "name": "Telegram", "version": "1.0.0",
                             "capabilities": ["publish"], "auth_type": "token",
                             "enabled": self.enabled, "fields": []}]}

    def accounts(self):
        return list(self.connected)

    def posts(self):
        return []

    def set_enabled(self, plugin_id, value):
        self.calls.append(("enable", plugin_id, value))
        self.enabled = bool(value)
        return {}

    def connect_start(self, plugin_id):
        return {"plugin_id": plugin_id, "auth_type": "token", "fields": [
            {"name": "bot_token", "label": "Bot token", "secret": True, "required": True,
             "help": "", "placeholder": ""},
            {"name": "chat_id", "label": "Chat", "secret": False, "required": True,
             "help": "", "placeholder": ""}]}

    def connect(self, plugin_id, fields):
        self.calls.append(("connect", plugin_id, fields))
        self.connected = [{"id": "acc-1", "plugin_id": plugin_id,
                           "display_name": "@bot → قناة"}]
        return {}

    def disconnect(self, account_id):
        self.calls.append(("disconnect", account_id))
        self.connected = []
        return {}

    def create_post(self, body, account_ids):
        self.calls.append(("create", body, tuple(account_ids)))
        return {"id": "p1"}

    def publish(self, post_id):
        self.calls.append(("publish", post_id))
        return {"post": {"targets": [{"status": "published", "url": "https://t.me/demo/42"}]}}


backend = FakeBackend()
app.SocialVerseClient = lambda *a, **k: backend
sv_store = {"mode": "own", "accounts": {}, "stats": {}, "history": {}}
sv_page = MagicMock()
sv_page.client_storage.get.side_effect = sv_store.get
sv_page.client_storage.set.side_effect = sv_store.__setitem__
sv_page.run_thread.side_effect = lambda work: work()
app.find_desktop_update = lambda current: None
app.find_update = lambda current: None
page = sv_page
app.main(page)
sv_nav = page.navigation_bar
sv_nav.selected_index = 3
sv_nav.on_change(MagicMock(control=sv_nav))
next(c for c in everything() if c.data == "open-socialverse").on_click(None)
for control in everything():
    control.before_update()
assert any(c.data == "sv-enable-telegram" for c in everything())
assert any(c.data == "sv-refresh" for c in everything())
assert any(c.data == "sv-url" for c in everything())

switch = next(c for c in everything() if c.data == "sv-enable-telegram")
switch.value = True
switch.on_change(MagicMock(control=switch))
assert ("enable", "telegram", True) in backend.calls and backend.enabled

next(c for c in everything() if c.data == "sv-connect-telegram").on_click(None)
dialog = page.open.call_args[0][0]
assert "ربط" in dialog.title.value
fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
assert [f.data for f in fields] == ["sv-field-bot_token", "sv-field-chat_id"]
fields[0].value = "123:TOKEN"
fields[1].value = "@demo"
dialog.actions[-1].on_click(None)
assert ("connect", "telegram", {"bot_token": "123:TOKEN", "chat_id": "@demo"}) in backend.calls
assert "123:TOKEN" not in str(sv_store)  # الرمز يبقى في الباك اند، لا على الجهاز

next(c for c in everything() if c.data == "sv-text").on_change(
    MagicMock(control=MagicMock(value="منشور من التطبيق")))
check = next(c for c in everything() if c.data == "sv-account-acc-1")
check.value = True
check.on_change(MagicMock(control=check))
next(c for c in everything() if c.data == "sv-send").on_click(None)
assert ("create", "منشور من التطبيق", ("acc-1",)) in backend.calls
assert ("publish", "p1") in backend.calls
assert any(isinstance(c, ft.Text) and "t.me/demo/42" in (c.value or "")
           for c in everything())
print("socialverse smoke ok")

