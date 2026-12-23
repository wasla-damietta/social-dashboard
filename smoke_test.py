"""فحص سريع: يبني كل الشاشات والنوافذ بصفحة وهمية وبيانات اختبار."""
import json
import json as jsonlib
import sys
from datetime import date, timedelta
import re
from unittest.mock import MagicMock

import flet as ft

import main as app

today = date.today()
store = {
    "accounts": {"youtube": {"key": "k", "channel": "@c"},
                 "youtube#2": {"key": "k", "channel": "@d", "label": "الأطفال"}},
    "stats": {"youtube#2": {"followers": 20, "views": 5}, "youtube": {"followers": 1500, "views": 2_000_000, "likes": 5, "comments": 1}},
    "posts": [
        {"id": 1, "title": "فيديو", "text": "فكرة", "platform": "youtube", "date": str(today),
         "status": "مجدول", "profile": "adham"},
        {"id": 2, "title": "قديم", "text": "x", "platform": "", "date": "2020-01-01",
         "status": "مجدول", "profile": "adham"},
        {"id": 3, "title": "منشور", "text": "y", "platform": "tiktok", "date": "",
         "status": "منشور", "profile": "adham"},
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
assert "twitch" in app.AUTO and "twitch" in app.RELIABLE and "reddit" in app.RELIABLE
assert {"steam", "discord"} <= app.RELIABLE and app.FETCHERS["steam"] is app.fetch_steam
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
                  "facebook": {"followers": None},
                  "telegram": {"followers": None}},
    "history": [{"date": str(today), "followers": {"tiktok": 32, "facebook": None}}],
}
app.find_update = lambda current: (99, "https://example.com/a.apk")
assert app.account_link("telegram", {"chat": "@abc"}, {}) == "https://t.me/abc"
assert app.daily_change(store["history"], "youtube") == 500
page = MagicMock()
page.client_storage.get.side_effect = store.get
page.client_storage.set.side_effect = store.__setitem__
page.run_thread.side_effect = lambda work: work()
_orig_find_desktop = app.find_desktop_update
app.find_desktop_update = lambda current: None
app.find_update = lambda current: None
app.main(page)
# مفيش أي بيانات قناة جاهزة: المستخدم يبدأ فاضي ويضيف حساباته بنفسه
assert not [k for k, v in (store.get("accounts") or {}).items() if (v or {}).get("shared")]
assert app.SHARED_OPTION in (True, False) and not hasattr(app, "seed_adham")
assert not hasattr(app, "merge_shared")
# والبيانات بتتحفظ في AppData عشان تعيش بعد التحديث
import providers.store as pstore
assert pstore.snapshot_path().endswith("data.json")
saved = {}
pstore.load_snapshot = lambda: {}
pstore.save_snapshot = lambda data: saved.update(data)
app.main(page)
assert "accounts" in saved and "stats" in saved and "history" in saved


def walk(control):
    yield control
    for child in control._get_children():
        yield from walk(child)


def everything():
    return [c for root in [page.add.call_args[0][0]] for c in walk(root)]


def find_nav(page_obj):
    """القائمة الجانبية على الكمبيوتر (بتتصرف زي NavigationRail)."""
    return next(c for c in walk(page_obj.add.call_args[0][0])
                if getattr(c, "data", None) == "side-nav").nav


def nav_count(page_obj):
    return len([c for c in walk(page_obj.add.call_args[0][0])
                if re.fullmatch(r"nav-\d", str(getattr(c, "data", "")))])


def side_nav_rows(page_obj):
    """عناصر القائمة بالترتيب من فوق لتحت: (رقم، نص)."""
    rows = [c for c in walk(page_obj.add.call_args[0][0])
            if re.fullmatch(r"nav-\d", str(getattr(c, "data", "")))]
    return [(c.data, next(t.value for t in walk(c) if isinstance(t, ft.Text))) for c in rows]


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
store["layout"] = "panel"  # شكل «اللوحة» على الهاتف مع حسابات
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
_pn = everything()
for control in _pn:
    control.before_update()
assert any(c.data == "panel-card-followers" for c in _pn)
next(c for c in everything() if c.data == "panel-days-7").on_click(None)
next(c for c in everything() if c.data == "panel-tile-video").on_click(None)
assert page.update.called
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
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
def _body_of(kwargs):
    """جسم الطلب بقى bytes UTF-8 صريح (مش json=) — نفكّه للاختبار."""
    if "json" in kwargs:
        return kwargs["json"]
    raw = kwargs.get("content") or b"{}"
    return json.loads(raw.decode("utf-8"))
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
app.httpx.post = lambda url, **k: (_seen.update(url=url, body=_body_of(k), auth=k["headers"]["authorization"])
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
saved.clear()  # جهاز جديد: مفيش بيانات محفوظة ولا حسابات
empty = {}
friend = MagicMock()
friend.client_storage.get.side_effect = empty.get
friend.client_storage.set.side_effect = empty.__setitem__
friend.run_thread.side_effect = lambda work: work()
app.main(friend)
page = friend
assert friend.navigation_bar.visible is False
options = [c for c in everything() if isinstance(c, ft.Container) and c.on_click]
assert len(options) == 1  # اختيار واحد بس: حساباتي أنا — مفيش قناة جاهزة
options[0].on_click(None)
assert empty["mode"] == "own"
# التطبيق يبدأ بلا مفاتيح ولا أسرار — بس حسابات ADHAM العامة (طلب محمد)
assert all("key" not in v and "token" not in v for v in (empty.get("accounts") or {}).values())
if not app.SHARED_OPTION:
    assert {v.get("profile") for v in empty["accounts"].values()} == {"adham"}
    assert empty["profiles"][-1]["name"] == "ADHAM"
else:
    assert not (empty.get("accounts") or {})  # وضع عجائب البحر: مفيش حسابات ADHAM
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
# نسخة الكمبيوتر: مستخدم عنده حساب واحد بالفعل (مفيش أي قناة جاهزة)
app.SHARED_OPTION = False
desk_store = {"accounts": {"youtube": {"channel": "@mine"}}}
desk = MagicMock()
desk.client_storage.get.side_effect = desk_store.get
desk.client_storage.set.side_effect = desk_store.__setitem__
desk.run_thread.side_effect = lambda work: work()
desk.platform = ft.PagePlatform.WINDOWS
app.main(desk)
assert find_nav(desk).visible is True \
    and all("key" not in v and "token" not in v
            for v in (desk_store.get("accounts") or {}).values())
page = desk
nav = find_nav(desk)
assert desk.navigation_bar is not nav  # كمبيوتر: قائمة جانبية بدل الشريط السفلي
assert nav_count(desk) == 10 and desk.window.width > 900
# ترتيب القائمة الجانبية: من فوق لتحت زي ما اتطلب
assert side_nav_rows(desk) == [
    ("nav-0", "الرئيسية"), ("nav-1", "المساعدين"), ("nav-2", "المحتوى"),
    ("nav-3", "التقارير"), ("nav-4", "الفهرس"), ("nav-5", "الألعاب والبث"),
    ("nav-6", "بلجنات النشر"), ("nav-7", "الذكاء"), ("nav-8", "المتصفح"),
    ("nav-9", "الإعدادات")]
# عناوين الأقسام ظاهرة، وزر «منشور جديد» بارز
_heads = [c for c in walk(desk.add.call_args[0][0])
          if str(getattr(c, "data", "")).startswith("nav-head-")]
assert [h.data for h in _heads] == ["nav-head-المحتوى والتقارير", "nav-head-المنصات",
                                    "nav-head-الأدوات"]
assert all(h.visible for h in _heads)
assert any(c.data == "rail-publish" for c in walk(desk.add.call_args[0][0]))
assert any(c.data == "rail-publish-icon" for c in walk(desk.add.call_args[0][0]))
# زر الطيّ: القائمة بتتصغر لأيقونات والنصوص بتختفي
_side = next(c for c in walk(desk.add.call_args[0][0])
             if getattr(c, "data", None) == "side-nav")
_toggle = next(c for c in walk(desk.add.call_args[0][0])
               if getattr(c, "data", None) == "nav-collapse")
_toggle.on_click(None)
assert _side.width == 72 and not any(h.visible for h in _heads)
assert not any(isinstance(c, ft.Text) and c.value == "الإعدادات" and c.visible
               for c in walk(desk.add.call_args[0][0]))
_toggle.on_click(None)
assert _side.width == 216 and all(h.visible for h in _heads)
# عناصر مش شغالة أو مكررة اتشالت من القائمة
assert not any("النمو" in label for _, label in side_nav_rows(desk))  # بند مكرر اتشال
assert any("الفهرس" in label for _, label in side_nav_rows(desk))  # رجع عنصر مستقل
for _tab in range(nav_count(desk)):  # كل تبويبات الكمبيوتر تُرسم دون أخطاء
    nav.selected_index = _tab
    nav.on_change(MagicMock(control=nav))
    assert desk.update.called and everything()
nav.selected_index = 4  # الفهرس
nav.on_change(MagicMock(control=nav))
assert everything()
nav.selected_index = 5  # الألعاب والبث
nav.on_change(MagicMock(control=nav))
assert any(c.data == "games-link" for c in everything())
nav.selected_index = 1  # المساعدين
nav.on_change(MagicMock(control=nav))
assert next(c for c in everything() if c.data == "agent-tab-ai")  # المساعدين + أدوات الذكاء
nav.selected_index = 7  # الذكاء (عنصر مستقل)
nav.on_change(MagicMock(control=nav))
assert next(c for c in everything() if c.data == "ai-tab-tools")
next(c for c in everything() if c.data == "ai-tab-assistant").on_click(None)
nav.selected_index = 9  # الإعدادات (آخر عنصر في القائمة)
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
nav.selected_index = 9
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "layout-hub").on_click(None)
assert desk_store["layout"] == "hub"
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
_dh = everything()
for control in _dh:
    control.before_update()
assert any(c.data == "hub-new" for c in _dh)  # بلا حسابات: رسالة ربط بدل المركز
nav.selected_index = 9
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "layout-panel").on_click(None)
assert desk_store["layout"] == "panel"
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
_dp = everything()
for control in _dp:
    control.before_update()
assert any(c.data == "panel-card-income" for c in _dp) and any(c.data == "panel-new" for c in _dp)
for _n in (90, 30):
    next(c for c in everything() if c.data == f"panel-days-{_n}").on_click(None)
next(c for c in everything() if c.data == "panel-ai-start").on_click(None)
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "panel-tile-publish").on_click(None)
assert any(c.data == "pub-go" for c in everything())
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "rail-publish").on_click(None)  # زر «منشور جديد» في القائمة الجانبية
assert any(c.data == "pub-go" for c in everything())
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
# القائمة الجانبية موجودة في كل شكل
for _layout in ("classic", "hub", "panel"):
    desk_store["layout"] = _layout
    for _tab in range(nav_count(desk)):
        nav.selected_index = _tab
        nav.on_change(MagicMock(control=nav))
        assert everything()
desk_store["layout"] = "hub"
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
# إضافات النشر: كل منصة ملف مستقل
import plugins as _pl
_sent = []
def _fake_post(url, **k):
    _sent.append((url, k.get("json"), k.get("headers")))
    if "createSession" in url:
        return _R(200, {"accessJwt": "tok", "did": "did:plc:x"})
    if url.endswith("/media"):
        return _R(200, {"id": "cid"})
    if url.endswith("/video/init/"):
        return _R(200, {"data": {"publish_id": "pid"}})
    return _R(200, {})
app.httpx.post = _fake_post
assert set(_pl.PLUGINS) == {"telegram", "bluesky", "mastodon", "discord", "x", "threads",
                            "whatsapp", "reddit", "facebook", "instagram", "tiktok", "youtube"}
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

# إضافات خارجية وصفية (بلا تنفيذ كود)
import json as _json
_spec = _pl.parse_spec(_json.dumps(_pl.TEMPLATE))
_sent.clear()
_pl.JsonPlugin(_spec).publish({"token": "TK"}, "نص {token}")
assert _sent[-1][0] == "https://example.com/api/posts"
assert _sent[-1][1] == {"content": "نص {token}"}  # لا استبدال ثانٍ داخل نص المستخدم
assert _sent[-1][2] == {"authorization": "Bearer TK"}
_share = _pl.JsonPlugin(_pl.parse_spec(_json.dumps(
    {"name": "س", "kind": "share", "share_url": "https://example.org/s?t={text}"})))
assert _share.share_url("a b") == "https://example.org/s?t=a%20b" and _share.ready({})


def _mutated(change):
    spec = _json.loads(_json.dumps(_pl.TEMPLATE))
    change(spec)
    return _json.dumps(spec)


for _change in (lambda s: s["request"].update(url="http://example.com/x"),
                lambda s: s["request"].update(url="https://127.0.0.1/x"),
                lambda s: s["request"].update(url="https://localhost/x"),
                lambda s: s["request"].update(url="https://{token}.example.com/x"),
                lambda s: s["request"].update(url="https://u:p@example.com/x"),
                lambda s: s["request"].update(body={"a": "b"}),
                lambda s: s["request"]["body"].update(x="{other}"),
                lambda s: s["fields"].append({"name": "text", "label": "x"}),
                lambda s: s.update(kind="exec")):
    try:
        _pl.parse_spec(_mutated(_change))
        raise AssertionError("should be rejected")
    except _pl.PublishError:
        pass
try:
    _pl.parse_spec("{bad")
    raise AssertionError("should be rejected")
except _pl.PublishError:
    pass


def _dfind(root, data):
    stack = [root]
    while stack:
        control = stack.pop()
        if getattr(control, "data", None) == data:
            return control
        for attr in ("content", "controls", "actions", "title"):
            value = getattr(control, attr, None)
            if isinstance(value, list):
                stack += value
            elif value is not None and not isinstance(value, str):
                stack.append(value)
    raise AssertionError(data)


# ---------- بلجنات المنصات الجديدة: فيسبوك وإنستجرام وتيك توك ويوتيوب ----------


class _Reply:
    def __init__(self, code, body=b"", kind="image/jpeg", headers=None, url="https://gen/x"):
        self.status_code, self.content = code, body
        self.headers = {"content-type": kind, **(headers or {})}
        self.request = MagicMock(url=url)

    def json(self):
        return {}


class _Status:
    status_code = 200

    def json(self):
        return {"status_code": "FINISHED"}


app.httpx.get = lambda *a, **k: _Status()
_sent.clear()
app.httpx.post = _fake_post
_pl.PLUGINS["facebook"].publish({"token": "T", "page": "P"}, "مرحبا")
assert _sent[-1][0] == "https://graph.facebook.com/v21.0/P/feed"
assert _sent[-1][1] == {"message": "مرحبا", "access_token": "T"}
_pl.PLUGINS["facebook"].publish({"token": "T", "page": "P"}, "مرحبا", "https://x.example/a.jpg")
assert _sent[-1][0] == "https://graph.facebook.com/v21.0/P/photos"
assert _sent[-1][1] == {"url": "https://x.example/a.jpg", "caption": "مرحبا", "access_token": "T"}
_pl.PLUGINS["instagram"].publish({"token": "T", "user": "U"}, "وصف", "https://x.example/a.jpg")
assert _sent[-2][0] == "https://graph.facebook.com/v21.0/U/media"
assert _sent[-2][1]["image_url"] == "https://x.example/a.jpg" and _sent[-2][1]["caption"] == "وصف"
assert _sent[-1][0] == "https://graph.facebook.com/v21.0/U/media_publish"
assert _sent[-1][1]["creation_id"] == "cid"
_pl.PLUGINS["tiktok"].publish({"token": "TK"}, "مقطع", "https://x.example/v.mp4")
assert _sent[-1][0] == "https://open.tiktokapis.com/v2/post/publish/video/init/"
assert _sent[-1][1]["source_info"] == {"source": "PULL_FROM_URL",
                                       "video_url": "https://x.example/v.mp4"}
assert _sent[-1][2] == {"authorization": "Bearer TK"}
for _bad in (lambda: _pl.PLUGINS["instagram"].publish({"token": "T", "user": "U"}, "نص"),
             lambda: _pl.PLUGINS["tiktok"].publish({"token": "TK"}, "نص")):
    try:
        _bad()
        raise AssertionError("should fail")
    except _pl.PublishError as error:
        assert "رابط" in str(error), error
assert _pl.PLUGINS["youtube"].share_url("x").startswith("https://studio.youtube.com")
assert _pl.PLUGINS["facebook"].ready({"token": "T", "page": "P"})
assert not _pl.PLUGINS["facebook"].ready({"token": "T"})
assert _pl.PLUGINS["facebook"].media == "image" and _pl.PLUGINS["tiktok"].media == "video"

# ---------- مزوّدو الوسائط: Pollinations ----------
import providers as _pv
import providers.pollinations as _pol_mod
assert set(_pv.IMAGE_PROVIDERS) == {"pollinations", "openai"}
assert set(_pv.VIDEO_PROVIDERS) == {"pollinations"}
assert set(_pv.TEXT_PROVIDERS) == {"openai", "gemini", "anthropic"}
assert _pv.PROVIDERS["openai"].models_of(_pv.IMAGE) and _pv.PROVIDERS["anthropic"].models_of(_pv.TEXT)
_pol = _pv.PROVIDERS["pollinations"]
assert _pol.ready([]) and _pol.kinds() == ["image", "video"]
# الفيديو محتاج مفتاح: رسالة صريحة من غير مفتاح
try:
    _pol.video({}, "قطة", (1080, 1920), "google/veo-3.1-fast")
    raise AssertionError("should fail")
except _pv.ProviderError as error:
    assert "مفتاح" in str(error) and error.cause == "auth"
# وبمفتاح: بيرجّع MP4
class _VideoResp:
    status_code = 200
    headers = {"content-type": "video/mp4"}
    content = b"\x00\x00\x00\x18ftypmp42"
    class request:
        url = "https://gen.pollinations.ai/video/x"
_orig_http = _pol_mod.http
_pol_mod.http = lambda method, url, **k: _VideoResp()
_media = _pol.video({"key": "sk-test"}, "قطة", (1080, 1920), "google/veo-3.1-fast", 4)
assert _media.extension == ".mp4" and _media.width == 1080 and _media.height == 1920
_pol_mod.http = _orig_http
assert [(s[1], s[2]) for s in _pol.sizes] == [(1080, 1920), (1080, 1080), (1920, 1080)]


_seen = {}


def _get(url, params=None, headers=None, timeout=None):
    _seen.update(url=url, params=params, headers=headers)
    return _Reply(200, b"\xff\xd8jpeg", "image/jpeg", {"x-image-dimensions": "1024x1792"})


app.httpx.request = lambda method, url, params=None, headers=None, **k: _get(url, params, headers)
_made = _pol.generate({"key": "sk_test"}, "قطة في الفضاء", (1080, 1920), seed=7)
assert _made.data == b"\xff\xd8jpeg" and _made.extension == ".jpg"
assert (_made.width, _made.height) == (1024, 1792)
assert _seen["url"].startswith("https://gen.pollinations.ai/image/") and "قطة" not in _seen["url"]
assert _seen["headers"]["authorization"] == "Bearer sk_test"
assert _seen["params"]["width"] == 1080 and _seen["params"]["height"] == 1920
assert _seen["params"]["nologo"] == "true" and _seen["params"]["seed"] == 7
_made = _pol.generate({}, "قطة", (1080, 1920), seed=1)
assert _seen["url"].startswith("https://image.pollinations.ai/prompt/")
assert not _seen["headers"] and _seen["params"]["width"] <= 768 <= _seen["params"]["height"]
for _code, _word in ((401, "المفتاح"), (402, "الرصيد"), (429, "تجاوزت")):
    app.httpx.request = lambda *a, _c=_code, **k: _Reply(_c)
    try:
        _pol.generate({"key": "k"}, "x", (1080, 1920))
        raise AssertionError("should fail")
    except _pv.ProviderError as error:
        assert _word in str(error), error
app.httpx.request = lambda *a, **k: _Reply(200, b"{}", "application/json")
try:
    _pol.generate({"key": "k"}, "x", (1080, 1920))
    raise AssertionError("should fail")
except _pv.ProviderError as error:
    assert "غير متوقع" in str(error)
app.httpx.request = lambda *a, **k: (_ for _ in ()).throw(__import__("httpx").HTTPError("x"))
try:
    _pol.generate({"key": "k"}, "x", (1080, 1920))
    raise AssertionError("should fail")
except _pv.ProviderError as error:
    assert "الاتصال" in str(error)
try:
    _pol.generate({"key": "k"}, "  ", (1080, 1920))
    raise AssertionError("should fail")
except _pv.ProviderError:
    pass

# ---------- مزوّدو الذكاء: مخزن مفاتيح مشفّر + وكيل يبدّل عند الفشل ----------
import providers.store as _store
import providers.router as _router
from providers.base import ProviderError as _PE

assert _store.mask("sk-1234567890") == "sk-1…7890" and _store.mask("abc") == "•••"
_keys = {}
_store.add(_keys, "pollinations", "أساسي", " sk-a ")
_store.add(_keys, "pollinations", "ثاني", "sk-b")
assert [e["label"] for e in _keys["pollinations"]] == ["أساسي", "ثاني"]
assert _keys["pollinations"][0]["key"] == "sk-a"
_store.update(_keys, "pollinations", 0, "معدّل", "")
assert _keys["pollinations"][0] == {"label": "معدّل", "key": "sk-a", "added": ""}
_store.remove(_keys, "pollinations", 1)
assert len(_keys["pollinations"]) == 1
_store.remove(_keys, "pollinations", 0)
assert "pollinations" not in _keys
_round = _store.protect("secret-value")
assert "secret-value" not in _round and _store.unprotect(_round) == "secret-value"

_plan = _router.Router(_pv.PROVIDERS, {
    "anthropic": [{"label": "a", "key": "k"}],
    "pollinations": [{"label": "p1", "key": "k1"}, {"label": "p2", "key": "k2"}],
    "openai": [{"label": "o", "key": "k3"}]})
assert [e["label"] for _, _, e in _plan.plan(_pv.IMAGE)] == ["p1", "p2", "o"]
assert [p.key for p, _, _ in _plan.plan(_pv.TEXT)] == ["openai", "anthropic"]
_fixed = _router.Router(_pv.PROVIDERS, {
    "pollinations": [{"label": "p1", "key": "k1"}], "openai": [{"label": "o", "key": "k3"}]},
    pinned={"image": "openai"})
assert [p.key for p, _, _ in _fixed.plan(_pv.IMAGE, "image")] == ["openai", "pollinations"]
# من غير أي مفتاح: الصور لسه بتشتغل من Pollinations المجاني
_free = _router.Router(_pv.PROVIDERS, {})
_free_plan = _free.plan(_pv.IMAGE)
assert [p.key for p, _, _ in _free_plan] == ["pollinations"] and _free_plan[0][2]["key"] == ""
try:
    _free.text("s", [("user", "x")])  # النص محتاج مفتاح فعلاً
    raise AssertionError("should fail")
except _PE as error:
    assert "لا يوجد مزوّد" in str(error)

_calls = []


def _flaky(creds, prompt, size, seed=None, model=None):
    _calls.append(creds["key"])
    if creds["key"] == "bad":
        raise _PE("المفتاح غير صحيح", "auth")
    return _pv.Media(b"\x89PNGok", "image/png", width=size[0], height=size[1])


_real_pollinations = _pv.PROVIDERS["pollinations"].generate
_pv.PROVIDERS["pollinations"].generate = _flaky
_result = _router.Router(_pv.PROVIDERS, {"pollinations": [
    {"label": "تالف", "key": "bad"}, {"label": "سليم", "key": "good"}]}).image("قطة", (1080, 1920))
assert _calls == ["bad", "good"] and _result.key_label == "سليم"
assert _result.note.startswith("Pollinations") and _result.tried[0][2] == "المفتاح غير صحيح"


# ---------- استوديو الذكاء: وضع توليد الصور عبر الوكيل ----------
app.httpx.request = lambda method, url, params=None, headers=None, **k: _get(url, params, headers)
app.store.load = lambda: {"pollinations": [{"label": "أساسي", "key": "good"},
                                           {"label": "احتياطي", "key": "bad"}]}
app.store.save = lambda keys: "/tmp/ai_keys.dat"
nav.selected_index = 2  # تبويب المحتوى
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "توليد صورة").on_click(None)
assert any(c.data == "ai-image-go" for c in everything())
assert any(c.data == "ai-image-size" for c in everything())
assert any(c.data == "ai-providers" for c in everything())
next(c for c in everything() if c.data == "ai-image-prompt").on_change(
    MagicMock(control=MagicMock(value="قطة في الفضاء")))
_calls.clear()
next(c for c in everything() if c.data == "ai-image-go").on_click(None)
assert _calls == ["good"]
assert any(str(getattr(c, "src_base64", "")).startswith("iVBOR")
           for c in everything() if isinstance(c, ft.Image))
assert any(isinstance(c, ft.Text) and "1080×1920" in (c.value or "") for c in everything())
assert any(isinstance(c, ft.Text) and "Pollinations" in (c.value or "") and "أساسي" in (c.value or "")
           for c in everything())
next(c for c in everything() if c.data == "ai-image-save").on_click(None)
assert any(p.get("image") and os.path.exists(p["image"]) for p in desk_store["posts"])
next(c for c in everything() if c.data == "ai-image-link").on_click(None)
desk.set_clipboard.assert_called()
next(c for c in everything() if c.data == "ai-image-open").on_click(None)
desk.launch_url.assert_called()

# ---------- الوصف العربي يُترجم قبل توليد الصورة ----------
assert app.arabic_prompt("مركب شراعي") and not app.arabic_prompt("a sailboat")
_seen_prompts = []


def _capture(creds, prompt, size, seed=None, model=None):
    _seen_prompts.append(prompt)
    return _pv.Media(b"\x89PNGx", "image/png", width=size[0], height=size[1])


def _fake_text(creds, system, turns, model=None):
    assert turns[0][1] == "مركب شراعي في بحر أزرق"
    return "a sailboat on a blue sea at sunset"


_pv.PROVIDERS["pollinations"].generate = _capture
_pv.PROVIDERS["openai"].chat = _fake_text

nav.selected_index = 2
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if c.data == "ai-providers").on_click(None)
next(c for c in everything() if c.data == "key-add-openai").on_click(None)
_d = desk.open.call_args[0][0]
_dfind(_d, "key-label").value = "نص"
_dfind(_d, "key-value").value = "sk-text"
_dfind(_d, "key-save").on_click(None)
nav.selected_index = 2
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "توليد صورة").on_click(None)
next(c for c in everything() if c.data == "ai-image-prompt").on_change(
    MagicMock(control=MagicMock(value="مركب شراعي في بحر أزرق")))
_seen_prompts.clear()
next(c for c in everything() if c.data == "ai-image-go").on_click(None)
assert _seen_prompts == ["a sailboat on a blue sea at sunset"], _seen_prompts
assert any(isinstance(c, ft.Text) and "a sailboat on a blue sea" in (c.value or "")
           for c in everything())

next(c for c in everything() if c.data == "ai-providers").on_click(None)
next(c for c in everything() if str(c.data).startswith("key-edit-openai")).on_click(None)
_dfind(desk.open.call_args[0][0], "key-drop").on_click(None)
nav.selected_index = 2
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "ai").on_click(None)
next(c for c in everything() if isinstance(c, ft.ElevatedButton) and c.text == "توليد صورة").on_click(None)
_seen_prompts.clear()
next(c for c in everything() if c.data == "ai-image-go").on_click(None)
assert _seen_prompts == ["مركب شراعي في بحر أزرق"], _seen_prompts
assert any(isinstance(c, ft.Text) and "لا يفهم العربية" in (c.value or "") for c in everything())

# ---------- شاشة «مزوّدي الذكاء»: مفتاحان لمزوّدين مختلفين ----------
next(c for c in everything() if c.data == "ai-providers").on_click(None)
assert any(c.data == "key-add-openai" for c in everything())
assert any(c.data == "pin-image" for c in everything())
next(c for c in everything() if c.data == "key-add-openai").on_click(None)
_dialog = desk.open.call_args[0][0]
_dfind(_dialog, "key-label").value = "حسابي"
_dfind(_dialog, "key-value").value = "sk-openai-test"
_dfind(_dialog, "key-save").on_click(None)
assert any(isinstance(c, ft.Text) and "1 مفتاح" in (c.value or "") for c in everything())
next(c for c in everything() if str(c.data).startswith("key-edit-openai")).on_click(None)
_edit = desk.open.call_args[0][0]
assert _dfind(_edit, "key-label").value == "حسابي"
_dfind(_edit, "key-drop").on_click(None)
assert any(isinstance(c, ft.Text) and "0 مفتاح" in (c.value or "") for c in everything())
next(c for c in everything() if c.data == "pin-image").on_change(
    MagicMock(control=MagicMock(value="openai")))
assert desk_store["ai_pin"] == {"image": "openai"}
assert any(isinstance(c, ft.Text) and "OpenAI" in (c.value or "") for c in everything())
_pv.PROVIDERS["pollinations"].generate = _real_pollinations

nav.selected_index = 6  # تبويب الإضافات
nav.on_change(MagicMock(control=nav))
assert any(c.data == "plug-setup-telegram" for c in everything())
next(c for c in everything() if c.data == "plug-add").on_click(None)
_d = desk.open.call_args[0][0]
_dfind(_d, "plug-json").value = "{bad"
_opened = desk.open.call_count
_dfind(_d, "plug-check").on_click(None)
assert desk.open.call_count == _opened  # JSON خاطئ: يبقى الحوار مع رسالة
_dfind(_d, "plug-template").on_click(None)
_dfind(_d, "plug-check").on_click(None)
_confirm = desk.open.call_args[0][0]
assert "تأكيد" in _confirm.title.value
_dfind(_confirm, "plug-confirm").on_click(None)
assert len(desk_store["custom_plugins"]) == 1
_key = _pl.plugin_key(desk_store["custom_plugins"][0])
assert any(c.data == f"plug-del-{_key}" for c in everything())
nav.selected_index = 0
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == "hub-new").on_click(None)
assert any(c.data == f"pub-{_key}" for c in everything())
nav.selected_index = 6
nav.on_change(MagicMock(control=nav))
next(c for c in everything() if c.data == f"plug-del-{_key}").on_click(None)
assert desk_store["custom_plugins"] == []
# ---------- المتصفح الداخلي والمساعد ----------
import os
import tempfile

import browser.page as bp
import browser.store as bs

assert bs.clean("https://a.com/x#top") == "https://a.com/x"
assert bs.clean("javascript:alert(1)") == ""
_d = bs.empty()
bs.add_visit(_d, "https://a.com/1", "أ", "2026-01-01 10:00")
bs.add_visit(_d, "https://a.com/1", "أ", "2026-01-01 11:00")
assert len(_d["history"]) == 1 and _d["history"][0]["when"].endswith("11:00")
bs.toggle_favorite(_d, "https://a.com/1", "أ")
assert bs.is_favorite(_d, "https://a.com/1")
bs.toggle_favorite(_d, "https://a.com/1")
assert not bs.is_favorite(_d, "https://a.com/1")
bs.clear_history(_d)
assert _d["history"] == []
_orig_path = bs.path
_bdir = tempfile.mkdtemp()
bs.path = lambda: os.path.join(_bdir, "browser.json")
bs.save({"favorites": [{"url": "https://a.com", "title": "أ"}], "history": []})
assert bs.load()["favorites"][0]["url"] == "https://a.com"

assert bp.parse("hello") == ("", {})
_kind, _payload = bp.parse('WASLA_PAGE:{"title":"t","text":"x"}')
assert _kind == "page" and _payload["text"] == "x"
assert bp.parse("WASLA_ACT:filled") == ("act", {"raw": "filled"})
assert bp.parse('WASLA_ACT:{"raw":1}')[0] == "act"
_clean = bp.text_of("<html><script>bad()</script><p>نص</p></html>")
assert "bad()" not in _clean and "نص" in _clean and "<" not in _clean
assert bp.MARK_PAGE in bp.read_script() and bp.MARK_ACT in bp.fill_script(0, 'say "hi"')
assert bp.MARK_ACT in bp.click_script("إرسال")
assert '\\"hi\\"' in bp.fill_script(0, 'say "hi"')  # الاقتباس محمي داخل JS
_prompt = bp.page_prompt({"title": "عنوان", "url": "https://a.com", "text": "محتوى"}, "لخّص")
assert "عنوان" in _prompt and "محتوى" in _prompt and "لخّص" in _prompt


class _Resp:
    status_code = 200
    url = "https://a.com/"
    text = "<html><title>تيست</title><body><p>مرحبا</p></body></html>"


class _Denied(_Resp):
    status_code = 403


_orig_get = bp.httpx.get
bp.httpx.get = lambda *a, **k: _Resp()
_page = bp.fetch_page("https://a.com")
assert _page["title"] == "تيست" and "مرحبا" in _page["text"]
bp.httpx.get = lambda *a, **k: _Denied()
for _bad in ("https://a.com", "ftp://a.com"):
    try:
        bp.fetch_page(_bad)
        raise AssertionError("كان لازم يرفض: " + _bad)
    except bp.PageError:
        pass
bp.httpx.get = _orig_get

# شاشة المتصفح على الكمبيوتر
_bdir2 = tempfile.mkdtemp()
bs.path = lambda: os.path.join(_bdir2, "browser.json")
desk2 = MagicMock()
desk2.client_storage.get.side_effect = desk_store.get
desk2.client_storage.set.side_effect = desk_store.__setitem__
desk2.run_thread.side_effect = lambda work: work()
desk2.platform = ft.PagePlatform.WINDOWS
app.main(desk2)
_nav2 = find_nav(desk2)
assert nav_count(desk2) == 10
_nav2.selected_index = 8
_nav2.on_change(MagicMock(control=_nav2))
_controls = [c for root in [desk2.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "browser-address" for c in _controls)
# شريط كل المنصات تحت سطر العنوان، مقسّم على تصنيفاته
assert any(getattr(c, "data", None) == "plat-strip" for c in _controls)
for _name in ("tiktok", "instagram", "facebook", "x", "threads"):
    assert any(getattr(c, "data", None) == f"plat-strip-{_name}" for c in _controls), _name
assert not any(getattr(c, "data", None) == "plat-strip-youtube" for c in _controls)
next(c for c in _controls if getattr(c, "data", None) == "plat-cat-فيديو").on_click(None)
_cat = [c for root in [desk2.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "plat-strip-youtube" for c in _cat)
assert any(getattr(c, "data", None) == "plat-more" for c in _cat)
# المفضلة/السجل وأدوات المساعد مخفيين افتراضيًا ويفتحوا من أزرارهم
assert not any(getattr(c, "data", None) == "browser-side" for c in _controls)
next(c for c in _controls if getattr(c, "data", None) == "browser-side-toggle").on_click(None)
_c2 = [c for root in [desk2.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "browser-side" for c in _c2)
next(c for c in _c2 if getattr(c, "data", None) == "browser-assist-toggle").on_click(None)
_c3 = [c for root in [desk2.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "agent-summary" for c in _c3)
assert any(getattr(c, "data", None) == "agent-fill" for c in _c3)
assert any(getattr(c, "data", None) in ("browser-open", "browser-outside") for c in _controls)
assert any(isinstance(c, ft.Text) and "المحرك" in (c.value or "") for c in _controls)
_nav2.selected_index = 9  # الإعدادات: عنوان الباك اند + سطر الجلسات
_nav2.on_change(MagicMock(control=_nav2))
_settings = [c for root in [desk2.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "api-base" for c in _settings)
assert any("WebView2" in (c.value or "") for c in _settings if isinstance(c, ft.Text))
for _c in _controls:
    _c.before_update()
bs.path = _orig_path
print("browser ok")
# ---------- طبقة الباك اند ----------
import api.client as ac

assert ac.clean_base("  example.com/ ") == "https://example.com"
assert ac.clean_base("") == ""
assert ac.status_label({"status": "needs_approval"}) == "محتاج موافقة المنصة"
assert ac.status_label({"status": "paid"}) == "مدفوع"
assert ac.status_label({}) == "غير معروف"

try:
    ac.plugins("")
    raise AssertionError("كان لازم يرفض بلا عنوان")
except ac.ApiError as _e:
    assert "غير مضبوط" in str(_e)


class _Api:
    status_code = 200
    def __init__(self, body):
        self._body = body
    def json(self):
        return self._body


_calls = []


def _fake_get(url, params=None, headers=None, timeout=None):
    _calls.append(("GET", url, params, headers))
    if url.endswith("/api/v1/plugins"):
        return _Api({"plugins": [{"platform": "tiktok", "status": "needs_approval",
                                  "status_note": "محتاج موافقة المنصة", "text_limit": 2200,
                                  "hashtag_limit": 5, "max_media": 10,
                                  "media_required": False}]})
    if url.endswith("/api/v1/posts"):
        return _Api({"posts": [{"id": "p1", "status": "scheduled"}]})
    if url.endswith("/api/v1/calendar"):
        return _Api({"days": [{"date": "2026-12-23", "posts": [{"id": "p1"}]}]})
    return _Api({})


def _fake_request(method, url, json=None, headers=None, timeout=None, content=None):
    if content is not None:
        json = jsonlib.loads(content.decode("utf-8"))
    _calls.append((method, url, json, headers))
    if url.endswith("/cancel"):
        return _Api({"id": "p1", "status": "draft"})
    return _Api({"id": "p2", "status": "scheduled"})


_orig_ac_get, _orig_ac_req = ac.httpx.get, ac.httpx.request
ac.httpx.get, ac.httpx.request = _fake_get, _fake_request

_pl = ac.plugins("https://api.example.com/")
assert _pl[0]["platform"] == "tiktok" and ac.status_label(_pl[0]) == "محتاج موافقة المنصة"
assert _calls[-1][1] == "https://api.example.com/api/v1/plugins"
_ps = ac.posts("https://api.example.com", status="scheduled", platform="tiktok",
               date_from="2026-12-01", date_to="2026-12-31")
assert _ps[0]["id"] == "p1"
assert _calls[-1][2] == {"status": "scheduled", "platform": "tiktok",
                         "from": "2026-12-01", "to": "2026-12-31"}
_new = ac.create_post("https://api.example.com", "نص", media=["https://x/a.jpg"],
                      scheduled_for="2026-12-23T18:00:00")
assert _new["status"] == "scheduled"
assert _calls[-1][2] == {"text": "نص", "media": ["https://x/a.jpg"],
                         "scheduled_for": "2026-12-23T18:00:00"}
_cancel = ac.cancel_post("https://api.example.com", "p1")
assert _calls[-1][1].endswith("/api/v1/posts/p1/cancel") and _cancel["status"] == "draft"
_cal = ac.calendar("https://api.example.com", "2026-12-01", "2026-12-31")
assert _cal[0]["date"] == "2026-12-23"
assert ac.adaptation_of({"results": [{"platform": "telegram",
                                      "adaptation": "Telegram allows 4096 characters"}]}) \
    == [("telegram", "Telegram allows 4096 characters")]


class _Bad(_Api):
    status_code = 500


ac.httpx.get = lambda *a, **k: _Bad({})
try:
    ac.plugins("https://api.example.com")
    raise AssertionError("كان لازم يرفض 500")
except ac.ApiError as _e:
    assert "500" in str(_e)
ac.httpx.get, ac.httpx.request = _orig_ac_get, _orig_ac_req
print("api ok")
# ---------- شاشات الباك اند ----------
ac.load_session = lambda: {"base": "https://api.example.com", "token": "t0k",
                           "email": "m@example.com"}
ac.save_session = lambda base, token, email="": "/tmp/session"
ac.clear_session = lambda: None
ac.plugins = lambda base, token="": [
    {"platform": "tiktok", "status": "needs_approval",
     "status_note": "محتاج موافقة المنصة", "text_limit": 2200, "hashtag_limit": 5,
     "max_media": 10, "media_required": False},
    {"platform": "x", "status": "paid", "status_note": "مدفوع", "text_limit": 280}]
ac.posts = lambda base, status="", platform="", date_from="", date_to="", token="": [
    {"id": "p1", "title": "منشور مجدول", "status": "scheduled", "at": "2026-12-23T18:00"}]
ac.calendar = lambda base, date_from, date_to, token="": [
    {"date": "2026-12-23", "posts": [{"id": "p1", "title": "منشور مجدول",
                                      "status": "scheduled", "at": "18:00",
                                      "platforms": ["telegram"]}]}]
_cancelled = []
ac.cancel_post = lambda base, post_id, token="": (_cancelled.append(post_id),
                                                 {"id": post_id, "status": "draft"})[1]
_sent_posts = []
ac.create_post = lambda base, text, media=None, scheduled_for="", platforms=None, token="": (
    _sent_posts.append({"text": text, "media": media, "when": scheduled_for,
                        "platforms": platforms}),
    {"id": "p9", "status": "scheduled",
     "results": [{"platform": "telegram", "status": "scheduled",
                  "adaptation": "Telegram allows 4096 characters"}]})[1]

desk_store["api_base"] = "https://api.example.com"
desk3 = MagicMock()
desk3.client_storage.get.side_effect = desk_store.get
desk3.client_storage.set.side_effect = desk_store.__setitem__
desk3.run_thread.side_effect = lambda work: work()
desk3.platform = ft.PagePlatform.WINDOWS
app.main(desk3)
_nav3 = find_nav(desk3)
_nav3.selected_index = 2  # المحتوى
_nav3.on_change(MagicMock(control=_nav3))
_cont = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "api-status" for c in _cont)  # فلتر الحالة
if not any(getattr(c, "data", None) == "api-cancel-p1" for c in _cont):
    next(c for c in _cont if getattr(c, "data", None) == "api-load-posts").on_click(None)
    _cont = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "api-platform" for c in _cont)
assert any(getattr(c, "data", None) == "api-load-posts" for c in _cont)
assert any(getattr(c, "data", None) == "api-cancel-p1" for c in _cont)  # زر إلغاء الجدولة

next(c for c in _cont if getattr(c, "data", None) == "api-cancel-p1").on_click(None)
assert _cancelled == ["p1"]

next(c for c in _cont if getattr(c, "data", None) == "api-calendar").on_click(None)
_cal = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "cal-cancel-p1" for c in _cal)
assert any(isinstance(c, ft.Text) and c.value == "2026-12-23" for c in _cal)

# حالة البلجنات من السيرفر
ac.plugins = lambda base, token="": ac.plugins.__wrapped__(base, token) \
    if hasattr(ac.plugins, "__wrapped__") else [
        {"platform": "tiktok", "status": "needs_approval", "status_note": "محتاج موافقة المنصة",
         "text_limit": 2200, "hashtag_limit": 5, "max_media": 10}]
_nav3.selected_index = 6  # الإضافات
_nav3.on_change(MagicMock(control=_nav3))
_plug = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
next(c for c in _plug if getattr(c, "data", None) == "plug-api").on_click(None)
_plug = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and c.value == "محتاج موافقة المنصة" for c in _plug)
assert any(isinstance(c, ft.Text) and "2200 حرف" in (c.value or "") for c in _plug)

# النشر عبر الباك اند + سطر adaptation
_nav3.selected_index = 0
_nav3.on_change(MagicMock(control=_nav3))
next(c for c in walk(desk3.add.call_args[0][0]) if getattr(c, "data", None) == "rail-publish").on_click(None)  # «منشور جديد»
_pub = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
next(c for c in _pub if getattr(c, "data", None) == "pub-text").on_change(
    MagicMock(control=MagicMock(value="نص تجريبي")))
_box = next(c for c in _pub if str(getattr(c, "data", "")).startswith("pub-")
            and c.__class__ is ft.Checkbox)
_box.on_change(MagicMock(control=MagicMock(value=True)))
_pub = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
next(c for c in _pub if getattr(c, "data", None) == "pub-when").on_change(
    MagicMock(control=MagicMock(value="2026-12-23 18:00")))
next(c for c in _pub if getattr(c, "data", None) == "pub-go").on_click(None)
_dialog = desk3.open.call_args[0][0]
_dconf = [c for c in walk(_dialog) if getattr(c, "data", None) == "pub-confirm"]
assert _dconf
_dconf[0].on_click(None)
assert _sent_posts and _sent_posts[0]["text"] == "نص تجريبي"
assert _sent_posts[0]["when"] == "2026-12-23 18:00"
_after = [c for root in [desk3.add.call_args[0][0]] for c in walk(root)]
assert any("Telegram allows 4096 characters" in (getattr(c, "value", "") or "")
           for c in _after if isinstance(c, ft.Text))
print("backend screens ok")
# ---------- تسجيل الدخول والتوكن ----------
_saved = []
ac.load_session = lambda: {}
ac.login = lambda base, email, password, register=False: "tok-1"
ac.save_session = lambda base, token, email="": _saved.append((base, token, email))
desk4 = MagicMock()
desk4.client_storage.get.side_effect = desk_store.get
desk4.client_storage.set.side_effect = desk_store.__setitem__
desk4.run_thread.side_effect = lambda work: work()
desk4.platform = ft.PagePlatform.WINDOWS
app.main(desk4)
_nav4 = find_nav(desk4)

_nav4.selected_index = 2  # المحتوى قبل الدخول: بوابة «سجّل دخول»
_nav4.on_change(MagicMock(control=_nav4))
_gate = [c for root in [desk4.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "سجّل دخول" in (c.value or "") for c in _gate)
assert not any(getattr(c, "data", None) == "api-cancel-p1" for c in _gate)

_nav4.selected_index = 9  # الإعدادات: الإيميل والباسورد
_nav4.on_change(MagicMock(control=_nav4))
_form = [c for root in [desk4.add.call_args[0][0]] for c in walk(root)]
next(c for c in _form if getattr(c, "data", None) == "api-mail").on_change(
    MagicMock(control=MagicMock(value="m@example.com")))
next(c for c in _form if getattr(c, "data", None) == "api-password").on_change(
    MagicMock(control=MagicMock(value="secret")))
next(c for c in _form if getattr(c, "data", None) == "api-login").on_click(None)
assert _saved == [("https://api.example.com", "tok-1", "m@example.com")]
_after_login = [c for root in [desk4.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "مسجّل دخول" in (c.value or "") for c in _after_login)
assert any(getattr(c, "data", None) == "api-signout" for c in _after_login)
print("auth ok")
# ---------- الوارد والإحصائيات والميديا ----------
ac.load_session = lambda: {"base": "https://api.example.com", "token": "t0k",
                           "email": "m@example.com"}
ac.inbox = lambda base, unread=False, kind="", account_id="", token="": [
    {"id": "c1", "author": "سارة", "platform": "tiktok", "text": "فيديو جميل",
     "kind": "comment", "unread": True}]
_replies = []
ac.inbox_reply = lambda base, item_id, text, token="": (
    _replies.append((item_id, text)), {"id": item_id, "status": "sent"})[1]
ac.inbox_suggest = lambda base, item_id, token="": {"id": item_id, "text": "شكراً ليك!"}
ac.inbox_read = lambda base, item_id, token="": {"id": item_id}
ac.inbox_classify = lambda base, item_id, token="": {"id": item_id}
ac.inbox_sync = lambda base, token="": {"synced": 3}
ac.stats_health = lambda base, token="": {"has_data": False}
ac.stats_sync = lambda base, token="": {"ok": True}
ac.stats_summary = lambda base, days=30, token="": {"followers": 452134, "views": 15500000,
                                                   "engagement": 96142, "posts": 68}
ac.stats_platforms = lambda base, token="": [{"platform": "tiktok", "followers": 96800,
                                              "engagement": 1240}]
ac.stats_posts = lambda base, token="": [{"title": "مقطع قصير", "likes": 120, "comments": 8}]
ac.stats_best_times = lambda base, token="": [{"day": "الأحد", "hour": "20:00", "score": 91}]
ac.stats_report = lambda base, token="", period="weekly": {"text": "التقرير الأسبوعي: نمو 4%"}
ac.media_list = lambda base, token="": [{"id": "m1", "filename": "shot.png", "kind": "image",
                                        "size": 1024, "url": "https://api.example.com/m1.png"}]
ac.media_delete = lambda base, media_id, token="": {"deleted": True}

desk5 = MagicMock()
desk5.client_storage.get.side_effect = desk_store.get
desk5.client_storage.set.side_effect = desk_store.__setitem__
desk5.run_thread.side_effect = lambda work: work()
desk5.platform = ft.PagePlatform.WINDOWS
app.main(desk5)
_nav5 = find_nav(desk5)
_nav5.selected_index = 2  # المحتوى
_nav5.on_change(MagicMock(control=_nav5))
_c5 = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
next(c for c in _c5 if getattr(c, "data", None) == "open-inbox").on_click(None)
_inb = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "فيديو جميل" in (c.value or "") for c in _inb)
next(c for c in _inb if getattr(c, "data", None) == "inbox-suggest-c1").on_click(None)
_inb = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.TextField) and c.value == "شكراً ليك!" for c in _inb)
next(c for c in _inb if getattr(c, "data", None) == "inbox-send-c1").on_click(None)
assert _replies == [("c1", "شكراً ليك!")]
next(c for c in _inb if getattr(c, "data", None) == "inbox-read-c1").on_click(None)
next(c for c in _inb if getattr(c, "data", None) == "inbox-sync").on_click(None)

# الإحصائيات: مفيش بيانات
_nav5.selected_index = 2
_nav5.on_change(MagicMock(control=_nav5))
_c5 = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
next(c for c in _c5 if getattr(c, "data", None) == "open-stats").on_click(None)
_st = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and c.value == "لسه مفيش بيانات" for c in _st)

# الإحصائيات: فيه بيانات
ac.stats_health = lambda base, token="": {"has_data": True}
next(c for c in _st if getattr(c, "data", None) == "stats-load").on_click(None)
_st = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and c.value == "452134" for c in _st)
assert any(isinstance(c, ft.Text) and "التقرير الأسبوعي" in (c.value or "") for c in _st)

# مكتبة الميديا
_nav5.selected_index = 2
_nav5.on_change(MagicMock(control=_nav5))
_c5 = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
next(c for c in _c5 if getattr(c, "data", None) == "open-media").on_click(None)
_md = [c for root in [desk5.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and c.value == "shot.png" for c in _md)
next(c for c in _md if getattr(c, "data", None) == "media-del-m1").on_click(None)
print("inbox/stats/media ok")
# ---------- المساعدون المتخصصون ----------
import agents as ag

assert len(ag.defaults()) == 19 and {a["key"] for a in ag.defaults()} == ag.KEYS
assert {"image", "video", "linker"} <= ag.KEYS  # المساعدين الجدد
assert {"caption", "designer", "reelscript", "reviewer", "hashtags", "replier",
        "translator", "videoeditor", "rivals", "timing"} <= ag.KEYS
assert ag.choose("ترجم البوست") == "translator"
assert ag.choose("هاشتاجات للبوست") == "hashtags"
assert ag.choose("مين المنافس الأقوى") == "rivals"
assert ag.choose("أفضل وقت للنشر") == "timing"
assert ag.choose("راجع المنشور قبل النشر") == "reviewer"
assert ag.choose("اكتب كابشن") == "caption"
assert all(a.get("need") is not None for a in ag.defaults())  # كل مساعد بيعلن احتياجه
assert ag.choose("اعمل صورة للقطة") == "image"
assert ag.choose("عايز فيديو ريلز") == "video"
assert ag.choose("اربط حساب تيك توك") == "linker"
assert ag.choose("رتّب تعليقات النهاردة") == "comments"
assert ag.choose("اعمل خطة أسبوع") == "scheduler"
assert ag.choose("الأرقام دي معناها إيه") == "analyst"
assert ag.choose("عايز أفكار جديدة") == "researcher"
assert ag.choose("اكتب بوست") == "writer"
assert ag.choose("كلام عام") == "writer"
_merged = ag.merge([{"key": "writer", "system": "برومبتي", "provider": "openai",
                     "chat": [{"role": "user", "text": "قديم"}]}])
_writer = ag.find(_merged, "writer")
assert _writer["system"] == "برومبتي" and _writer["provider"] == "openai"
assert _writer["chat"][0]["text"] == "قديم"
assert ag.find(_merged, "scheduler")["system"] != "برومبتي"  # الباقي على الافتراضي
_act = ag.parse_action("كلام\nACTION: reply | c1 | شكراً ليك")
assert _act == ("reply", "c1", "شكراً ليك")
assert ag.parse_action("ACTION: schedule | 2026-12-23 18:00 | نص") == (
    "schedule", "2026-12-23 18:00", "نص")
assert ag.parse_action("مفيش إجراء") is None
assert "ACTION" not in ag.strip_action("كلام\nACTION: reply | c1 | شكراً")
_ctx = ag.context(False, local_posts=3)
assert "غير متصل" in _ctx and "3 منشور" in _ctx

class _FakeResult:
    value = "اقتراح رد\nACTION: reply | c1 | شكراً ليك!"
    note = "fake · model · key"


class _FakeRouter:
    def __init__(self, *a, **k):
        self.kwargs = k

    def text(self, system, turns):
        assert "سياق البيانات" in system and turns
        return _FakeResult()


_orig_router = app.Router
app.Router = _FakeRouter
_replies2 = []
ac.inbox_reply = lambda base, item_id, text, token="": (
    _replies2.append((item_id, text)), {"id": item_id})[1]

desk6 = MagicMock()
desk6.client_storage.get.side_effect = desk_store.get
desk6.client_storage.set.side_effect = desk_store.__setitem__
desk6.run_thread.side_effect = lambda work: work()
desk6.platform = ft.PagePlatform.WINDOWS
app.main(desk6)
_nav6 = find_nav(desk6)
_nav6.selected_index = 2
_nav6.on_change(MagicMock(control=_nav6))
_c6 = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
next(c for c in _c6 if getattr(c, "data", None) == "open-agents").on_click(None)
_ag = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
assert sum(1 for c in _ag if str(getattr(c, "data", "")).startswith("agent-card-")) == 19
assert any(getattr(c, "data", None) == "agent-command" for c in _ag)
assert sum(1 for c in _ag if str(getattr(c, "data", "")).startswith("lib-need-")) == 19
assert any(getattr(c, "data", None) == "agent-system" for c in _ag)
_banner = [c for c in _ag if getattr(c, "data", None) == "agents-context"]
assert _banner and ("بالباك اند" in _banner[0].value)

next(c for c in _ag if getattr(c, "data", None) == "agent-input").on_change(
    MagicMock(control=MagicMock(value="رتّب التعليقات")))
ac.assistant_run = lambda base, assistant_id, message, context=None, provider="", model="", history=None, token="": {
    "assistant_id": assistant_id, "reply": "اقتراح رد", "provider": "openai", "model": "gpt-4o-mini",
    "missing": ["مفيش تاريخ نشر لسه"],
    "actions": [{"type": "reply", "inbox_id": "c1", "text": "شكراً ليك!",
                 "confirmed": False},
                {"type": "reply", "inbox_id": "c9", "text": "جاهز", "confirmed": True}]}
ac.assistants = lambda base, token="": [
    {"id": "writer", "system": "برومبت السيرفر", "is_customized": True}]
ac.set_assistant_prompt = lambda base, assistant_id, system, token="": {"ok": True}

next(c for c in _ag if getattr(c, "data", None) == "agent-run").on_click(None)
_ag = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "اقتراح رد" in (c.value or "") for c in _ag)
assert any(getattr(c, "data", None) == "agent-action-0" for c in _ag)  # إجراء مقترح
assert not any(getattr(c, "data", None) == "agent-action-1" for c in _ag)  # confirmed:true مرفوض
assert any(isinstance(c, ft.Text) and "مفيش تاريخ نشر" in (c.value or "") for c in _ag)

next(c for c in _ag if getattr(c, "data", None) == "agent-action-0").on_click(None)
_dlg = desk6.open.call_args[0][0]
_go = [c for c in walk(_dlg) if getattr(c, "data", None) == "agent-confirm-go"]
assert _go
_go[0].on_click(None)
assert _replies2 == [("c1", "شكراً ليك!")]

# من غير اتصال: نفس الشاشة تشتغل على مزوّد محلي وتقول إن البيانات ناقصة
ac.load_session = lambda: {}
desk7 = MagicMock()
desk7.client_storage.get.side_effect = desk_store.get
desk7.client_storage.set.side_effect = desk_store.__setitem__
desk7.run_thread.side_effect = lambda work: work()
desk7.platform = ft.PagePlatform.WINDOWS
app.main(desk7)
_nav7 = find_nav(desk7)
_nav7.selected_index = 2
_nav7.on_change(MagicMock(control=_nav7))
_c7 = [c for root in [desk7.add.call_args[0][0]] for c in walk(root)]
next(c for c in _c7 if getattr(c, "data", None) == "open-agents").on_click(None)
_ag7 = [c for root in [desk7.add.call_args[0][0]] for c in walk(root)]
_b7 = [c for c in _ag7 if getattr(c, "data", None) == "agents-context"]
assert _b7 and "غير متصل" in _b7[0].value
next(c for c in _ag7 if getattr(c, "data", None) == "agent-input").on_change(
    MagicMock(control=MagicMock(value="اكتب بوست")))
next(c for c in _ag7 if getattr(c, "data", None) == "agent-run").on_click(None)
_ag7 = [c for root in [desk7.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "اقتراح رد" in (c.value or "") for c in _ag7)
ac.load_session = lambda: {"base": "https://api.example.com", "token": "t0k",
                           "email": "m@example.com"}

# الأمر الحر يوزّع على المساعد المناسب
_ag = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
next(c for c in _ag if getattr(c, "data", None) == "agent-command").on_change(
    MagicMock(control=MagicMock(value="اعمل خطة أسبوع")))
next(c for c in _ag if getattr(c, "data", None) == "agent-dispatch").on_click(None)
_ag = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
assert any(isinstance(c, ft.Text) and "المجدول" in (c.value or "") for c in _ag)
# المحادثة الجماعية + المطلوب منهم
_who = desk6.client_storage.get("active_user") or "shared"
_chats = desk_store.get(f"agent_chats_{_who}") or []
assert _chats and _chats[-1]["messages"], "لازم المحادثة تتحفظ على الجهاز"
assert any(m.get("by") and m["role"] == "assistant" for m in _chats[-1]["messages"])
_tasks = desk_store.get(f"agent_tasks_{_who}") or []
assert _tasks and _tasks[-1]["status"] in ("شغال", "خلص", "محتاج موافقة")
_ag = [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "chat-pick" for c in _ag)  # المحادثة الجماعية
assert any(isinstance(c, ft.Text) and "اقتراح رد" in (c.value or "") for c in _ag)
assert any(isinstance(c, ft.Text) and c.value == "المطلوب منهم" for c in _ag)
_before = len(_chats)
next(c for c in _ag if getattr(c, "data", None) == "chat-new").on_click(None)
_after = desk_store.get(f"agent_chats_{_who}") or []
assert len(_after) == _before + 1, "محادثة جديدة من غير ما تمسح القديمة"
assert _after[0]["messages"], "المحادثة القديمة لسه محفوظة"
next(c for c in [c for root in [desk6.add.call_args[0][0]] for c in walk(root)]
     if getattr(c, "data", None) == f"chat-pick-{_after[0]['id']}").on_click(None)
assert any(getattr(c, "data", None) == "chat-pick"
           for root in [desk6.add.call_args[0][0]] for c in walk(root))
app.Router = _orig_router
print("agents ok")
# ---------- مولّد الصور ومولّد الفيديو ----------
import providers as _pv2


class _MediaResult:
    def __init__(self, media):
        self.value = media
        self.note = "Pollinations · model · key"


_made = {"image": 0, "video": 0}


class _FakeMediaRouter:
    def __init__(self, *a, **k):
        pass

    def image(self, prompt, size):
        _made["image"] += 1
        return _MediaResult(_pv2.Media(b"\x89PNG\r\n\x1a\n" + b"0" * 60, "image/png",
                                       width=size[0], height=size[1]))

    def video(self, prompt, size, duration=4):
        _made["video"] += 1
        return _MediaResult(_pv2.Media(b"\x00\x00\x00\x18ftypmp42", "video/mp4",
                                       width=size[0], height=size[1]))

    def text(self, system, turns):
        raise _pv2.ProviderError("مفيش مفتاح نص", "none")


_orig_router2 = app.Router
app.Router = _FakeMediaRouter
_orig_load8 = app.store.load
app.store.load = lambda: {}  # من غير أي مفاتيح: الصور شغالة والفيديو لأ
_store8 = {"mode": "own", "layout": "classic", "posts": [],
           "accounts": {"tiktok": {"user": "@mine", "profile": "adham"}}, "profiles":
           [{"id": "adham", "name": "ADHAM"}], "active_user": "adham"}
desk8 = MagicMock()
desk8.client_storage.get.side_effect = _store8.get
desk8.client_storage.set.side_effect = _store8.__setitem__
desk8.run_thread.side_effect = lambda work: work()
desk8.platform = ft.PagePlatform.WINDOWS
app.main(desk8)
_nav8 = find_nav(desk8)
_nav8.selected_index = 1
_nav8.on_change(MagicMock(control=_nav8))
_e8 = [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]


def _panel(page_obj, data):
    return [c for root in [page_obj.add.call_args[0][0]] for c in walk(root)
            if getattr(c, "data", None) == data]


def _one(page_obj, data):
    return next(c for root in [page_obj.add.call_args[0][0]] for c in walk(root)
                if getattr(c, "data", None) == data)


next(c for c in _e8 if getattr(c, "data", None) == "agent-card-image").on_click(None)
assert _one(desk8, "media-image-prompt") and _one(desk8, "media-image-go")
_one(desk8, "media-image-prompt").on_change(MagicMock(control=MagicMock(value="قطة على سطح")))
_one(desk8, "media-image-go").on_click(None)
assert _made["image"] == 1
_image_path = _one(desk8, "media-image-path").value
assert os.path.exists(_image_path) and _image_path.endswith(".png")
assert _one(desk8, "media-image-open") and _one(desk8, "media-image-post")
_one(desk8, "media-image-post").on_click(None)
assert _store8["posts"] and _store8["posts"][0]["status"] == "مسودة"
assert _store8["posts"][0]["image"] == _image_path
assert _store8["posts"][0]["profile"] in ("adham", "shared")  # البروفايل النشط

# مولّد الفيديو: من غير مفتاح بيقول السبب بوضوح (بمزوّد Pollinations الحقيقي)
app.Router = _orig_router2
next(c for c in [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]
     if getattr(c, "data", None) == "agent-card-video").on_click(None)
assert any(isinstance(c, ft.Text) and "مفيش مفتاح Pollinations" in (c.value or "")
           for c in [c for root in [desk8.add.call_args[0][0]] for c in walk(root)])
_one(desk8, "media-video-prompt").on_change(MagicMock(control=MagicMock(value="موجة على البحر")))
_one(desk8, "media-video-go").on_click(None)
_video_error = [c.value for root in [desk8.add.call_args[0][0]] for c in walk(root)
                if isinstance(c, ft.Text) and "مفتاح" in (c.value or "")
                and c.color == "#FF6B7A"]
assert _video_error and "فيديو" in _video_error[0]
assert not [p for p in _store8["posts"] if p.get("video")]  # مفيش مسودة وهمية

# ---------- مساعد ربط الحسابات: بيكمّل الدخول بنفسه ----------
LOGIN_PAGE = {"title": "Log in", "url": "https://www.tiktok.com/login",
              "text": "Log in to TikTok", "fields": ["INPUT email #0", "INPUT password #1",
                                                     "BUTTON submit #2"]}
CODE_PAGE = {"title": "تحقق", "url": "https://www.tiktok.com/login",
             "text": "أدخل كود التحقق اللي وصلك", "fields": ["INPUT code #0", "BUTTON #1"]}
PROFILE_PAGE = {"title": "ADHAM (@a7d7hh) | TikTok", "url": "https://www.tiktok.com/@a7d7hh",
                "text": "ADHAM\n@a7d7hh\n1.2K متابع", "fields": []}


class _FakeBrowser:
    def __init__(self):
        self.pages = [LOGIN_PAGE, CODE_PAGE, PROFILE_PAGE]
        self.opened = []
        self.filled = []
        self.clicked = []

    def available(self):
        return True

    def engine_name(self):
        return "WebView2"

    def open_window(self, url, title="المتصفح"):
        self.opened.append(url)
        return object()

    def read_page(self, limit=8000):
        return self.pages.pop(0) if self.pages else PROFILE_PAGE

    def fill_field(self, index, value):
        self.filled.append((index, value))
        return True

    def click_text(self, text):
        self.clicked.append(text)
        return True


_browser = _FakeBrowser()
_orig_browser = {name: getattr(app.browser_window, name)
                 for name in ("available", "engine_name", "open_window", "read_page",
                              "fill_field", "click_text")}
for _name, _fn in (("available", _browser.available), ("engine_name", _browser.engine_name),
                   ("open_window", _browser.open_window), ("read_page", _browser.read_page),
                   ("fill_field", _browser.fill_field), ("click_text", _browser.click_text)):
    setattr(app.browser_window, _name, _fn)
_sleep, app.time.sleep = app.time.sleep, lambda seconds: None

next(c for c in [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]
     if getattr(c, "data", None) == "agent-card-linker").on_click(None)
assert _one(desk8, "linker-row-tiktok") and _one(desk8, "linker-row-youtube")
assert any(isinstance(c, ft.Text) and "محتاجة تطبيق مطوّر" in (c.value or "")
           for c in [c for root in [desk8.add.call_args[0][0]] for c in walk(root)])
_one(desk8, "linker-row-tiktok").on_click(None)
_one(desk8, "linker-user").on_change(MagicMock(control=MagicMock(value="@a7d7hh")))
# ممنوع إدخال بيانات دخول بالنيابة عنه: مفيش خانة باسورد ولا كود ولا زر ربط تلقائي
assert not [c for root in [desk8.add.call_args[0][0]] for c in walk(root)
            if getattr(c, "data", None) in ("linker-password", "linker-start",
                                            "linker-code", "linker-code-go")]
_one(desk8, "linker-open-only").on_click(None)
assert _browser.opened[0] == "https://www.tiktok.com/login"
assert _browser.filled == []  # مفيش أي ملء حقول
_browser.pages = [PROFILE_PAGE]
_one(desk8, "linker-check").on_click(None)
assert _one(desk8, "linker-done").value.startswith("مربوط: تيك توك")
_linked = _store8["accounts"]["tiktok"]
assert _linked["linked"] is True and _linked["name"].startswith("ADHAM")

# ---------- الشات: «اربط فيسبوك» يفتح صفحة الدخول ويكمّل لحد شاشة الدخول ----------
_browser.pages = [LOGIN_PAGE]
_browser.opened.clear()
_browser.filled.clear()
_one(desk8, "agent-command").on_change(MagicMock(control=MagicMock(value="اربط فيسبوك")))
_one(desk8, "agent-dispatch").on_click(None)
_link_msgs = [c.value for root in [desk8.add.call_args[0][0]] for c in walk(root)
              if isinstance(c, ft.Text) and "شاشة دخول" in (c.value or "")]
assert _link_msgs and "مش هكتب اسم مستخدم ولا باسورد" in _link_msgs[0]
assert _browser.opened[-1].startswith("https://www.facebook.com")
assert _browser.filled == []
# قبل الدخول: التحقق يقول لسه على شاشة الدخول
_one(desk8, "agent-link-check-facebook").on_click(None)
_late = [c.value for root in [desk8.add.call_args[0][0]] for c in walk(root)
         if isinstance(c, ft.Text) and "لسه على شاشة دخول" in (c.value or "")]
assert _late
# بعد ما يسجّل بنفسه: التحقق يقول الحساب ظهر متصل
_browser.pages = [{"title": "ADHAM", "url": "https://www.facebook.com/profile.php?id=1",
                   "text": "ADHAM\nالصفحة الشخصية", "fields": []}]
_one(desk8, "agent-link-check-facebook").on_click(None)
_ok = [c.value for root in [desk8.add.call_args[0][0]] for c in walk(root)
       if isinstance(c, ft.Text) and "ظهر متصل" in (c.value or "")]
assert _ok and "فيسبوك" in _ok[0]

# ---------- استوديو الصور والفيديو: سطر واحد → مزوّد تلقائي ----------
import panels as _ps
assert _ps.studio_prompt("قهوة على طاولة", "image", ("ستوري 1080x1920", 1080, 1920)) \
    .startswith("قهوة على طاولة، تصوير فوتوغرافي")
_nav8.selected_index = 11
_nav8.on_change(MagicMock(control=_nav8))
_st = [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "studio-line" for c in _st)
assert any(getattr(c, "data", None) == "studio-go" for c in _st)
assert any(str(getattr(c, "data", "")).startswith("studio-size-") for c in _st)
assert not any(getattr(c, "data", None) == "studio-provider" for c in _st)
_one(desk8, "studio-line").on_change(MagicMock(control=MagicMock(value="قهوة سادة")))
app.Router = _FakeMediaRouter  # نفس مولّد الصور الموجود، من غير شبكة
_one(desk8, "studio-go").on_click(None)
assert _made["image"] == 2
assert any(str(getattr(c, "data", "")).startswith("studio-download-")
           for c in [x for root in [desk8.add.call_args[0][0]] for x in walk(root)])
_one(desk8, "studio-kind-video").on_click(None)
_one(desk8, "studio-line").on_change(MagicMock(control=MagicMock(value="موجة على البحر")))
_one(desk8, "studio-go").on_click(None)
assert "مفتاح Pollinations" in _one(desk8, "studio-error").value
_one(desk8, "studio-advanced").on_click(None)
assert any(getattr(c, "data", None) == "studio-provider"
           for c in [x for root in [desk8.add.call_args[0][0]] for x in walk(root)])
app.Router = _orig_router2
_nav8.selected_index = 1
_nav8.on_change(MagicMock(control=_nav8))

# ---------- إدارة المنصات: تاب + قراءة + إجراء بعد «نفّذ» ----------
COMPOSER = {"title": "Facebook", "url": "https://www.facebook.com/@a7d7hh",
            "text": "أهلاً بيكم في الصفحة\nآخر منشور النهاردة",
            "fields": ["TEXTAREA #0", "BUTTON نشر #1"]}
_browser.pages = [COMPOSER, COMPOSER, COMPOSER]
assert _one(desk8, "manager-open") and _one(desk8, "manager-read")
assert _one(desk8, "manager-draft-publish") and _one(desk8, "manager-draft-delete")
_before = len(_browser.filled)
_one(desk8, "manager-draft-publish").on_click(None)
assert _one(desk8, "manager-draft-text")  # مسودة بس، مفيش تنفيذ
assert len(_browser.filled) == _before
_one(desk8, "manager-draft-text").on_change(
    MagicMock(control=MagicMock(value="منشور تجربة من المساعد")))
_one(desk8, "manager-execute").on_click(None)
assert (0, "منشور تجربة من المساعد") in _browser.filled
assert any(word in _browser.clicked for word in ("نشر", "Post", "رد", "Reply"))
assert "منشور تجربة من المساعد" not in [c.value for c in
                                        [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]
                                        if getattr(c, "data", None) == "linker-log"]
_one(desk8, "manager-read").on_click(None)
_summary = _one(desk8, "manager-summary").value
assert _summary and "ملخص محلي" in _summary  # مفيش مفتاح نص: استخراج محلي
_one(desk8, "manager-open").on_click(None)
_c9 = [c for root in [desk8.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "browser-address" for c in _c9)  # اتفتح في تاب المتصفح
app.time.sleep = _sleep
app.store.load = _orig_load8
for _name, _fn in _orig_browser.items():
    setattr(app.browser_window, _name, _fn)
print("media + linker ok")
# ---------- منصات الألعاب: تويتش/ستيم/ديسكورد ----------
class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def _game_get(url, params=None, headers=None, timeout=None):
    if url.endswith("/helix/users"):
        return _Resp(200, {"data": [{"id": "42"}]})
    if "channels/followers" in url:
        return _Resp(200, {"total": 12345})
    if url.endswith("/helix/streams"):
        return _Resp(200, {"data": [{"viewer_count": 777}]})
    if "ResolveVanityURL" in url:
        return _Resp(200, {"response": {"steamid": "76561198000000000"}})
    if "GetPlayerSummaries" in url:
        return _Resp(200, {"response": {"players": [{"personaname": "m"}]}})
    if "GetOwnedGames" in url:
        return _Resp(200, {"response": {"game_count": 12, "games": [
            {"playtime_forever": 600}, {"playtime_forever": 60}]}})
    if "/guilds/" in url:
        return _Resp(200, {"approximate_member_count": 980, "approximate_presence_count": 42})
    return _Resp(404, {})


def _game_post(url, data=None, timeout=None):
    return _Resp(200, {"access_token": "tok"})


_og, _op = app.httpx.get, app.httpx.post
app.httpx.get, app.httpx.post = _game_get, _game_post
assert app.fetch_twitch({"client_id": "i", "client_secret": "s", "user": "@c"}) == {
    "followers": 12345, "views": 777, "live": 1}
assert app.fetch_steam({"key": "k", "steamid": "https://steamcommunity.com/id/name"}) == {
    "posts": 12, "views": 11}
assert app.fetch_discord({"bot": "b", "guild": "https://discord.com/channels/555/999"}) == {
    "followers": 980, "views": 42}


def _denied(url, params=None, headers=None, timeout=None):
    return _Resp(401, {})


app.httpx.get = _denied
for call in (lambda: app.fetch_twitch({"client_id": "i", "client_secret": "s", "user": "x"}),
             lambda: app.fetch_steam({"key": "k", "steamid": "76561198000000000"}),
             lambda: app.fetch_discord({"bot": "b", "guild": "1"})):
    try:
        call()
        raise AssertionError("كان لازم يرفض 401")
    except ValueError as _e:
        assert "غير صحيح" in str(_e) or "غير مسموح" in str(_e)
app.httpx.get, app.httpx.post = _og, _op
print("game platforms ok")
# أسرار منصات الألعاب متخفية في نموذج الربط
assert "client_secret" in app.SECRET_FIELDS and "bot" in app.SECRET_FIELDS
assert app.FIELDS["twitch"][0][0] == "client_id"
assert app.FIELDS["steam"][0][0] == "key" and app.FIELDS["discord"][0][0] == "bot"
# شاشة الألعاب: صف البث المباشر من بيانات تويتش
_tw_fetch = app.FETCHERS["twitch"]
app.FETCHERS["twitch"] = lambda creds: (_ for _ in ()).throw(ValueError("skip"))
_gs_store = {"mode": "own", "layout": "hub", "active_user": "adham",
             "accounts": {"twitch": {"client_id": "i", "client_secret": "s", "user": "@c",
                                     "profile": "adham"}},
             "stats": {"twitch": {"followers": 12345, "views": 777, "live": 1}}}
_gs = MagicMock()
_gs.client_storage.get.side_effect = _gs_store.get
_gs.client_storage.set.side_effect = _gs_store.__setitem__
_gs.run_thread.side_effect = lambda work: work()
_gs.platform = ft.PagePlatform.WINDOWS
app.main(_gs)
_gnav = find_nav(_gs)
_gnav.selected_index = 5  # الألعاب والبث
_gnav.on_change(MagicMock(control=_gnav))
_g = [c for root in [_gs.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "live-twitch" for c in _g)
app.FETCHERS["twitch"] = _tw_fetch
_live = next(c for c in _g if getattr(c, "data", None) == "live-twitch")
assert "مباشر" in _live.value and "777" in _live.value
# أسماء الأرقام على مقاس منصات الألعاب
_pairs = app.metric_texts("steam", {"posts": 128, "views": 3110})
assert [t.value for t in _pairs] == ["128 لعبة", "3,110 ساعة لعب"]
_pairs = app.metric_texts("twitch", {"followers": 21400, "views": 777, "live": 1})
assert "متابع" in _pairs[0].value and "مباشر" in _pairs[1].value
_pairs = app.metric_texts("discord", {"followers": 980, "views": 42})
assert _pairs[0].value.endswith("عضو") and "موجود دلوقتي" in _pairs[1].value
# كيك وفيسبوك جيمنج
def _kick_get(url, params=None, headers=None, timeout=None):
    if "api.kick.com" in url:
        return _Resp(200, {"data": [{"followers_count": 5400,
                                     "stream": {"is_live": True, "viewer_count": 320}}]})
    if "graph.facebook.com" in url:
        return _Resp(200, {"followers_count": 7700, "name": "صفحة الألعاب"})
    return _Resp(404, {})


def _kick_post(url, data=None, timeout=None):
    return _Resp(200, {"access_token": "ktok"})


app.httpx.get, app.httpx.post = _kick_get, _kick_post
assert app.fetch_kick({"client_id": "i", "client_secret": "s", "user": "chan"}) == {
    "followers": 5400, "views": 320, "live": 1}
assert app.fetch_facebook_gaming({"page": "mygamingpage", "token": "t"}) == {
    "followers": 7700, "handle": "صفحة الألعاب"}
assert app.FETCHERS["kick"] is app.fetch_kick
assert app.FETCHERS["facebook gaming"] is app.fetch_facebook_gaming
assert "client_secret" in app.SECRET_FIELDS
app.httpx.get, app.httpx.post = _og, _op
# تشفير بيانات الحساب (DPAPI على ويندوز، plain:base64 على غيره)
import secure as sc

_sealed = sc.seal_account({"key": "secret-key", "channel": "@c"})
assert _sealed["key"].startswith(("dpapi1:", "plain:")) and _sealed["channel"] == "@c"
assert sc.open_account(_sealed)["key"] == "secret-key"
assert sc.open_account({"key": "already-plain"})["key"] == "already-plain"
_once = sc.seal_account({"key": "plain-key"})["key"]
assert sc.seal_account({"key": _once})["key"] == _once  # مش بيتشفّر مرتين
# ---------- عزل المستخدمين (ADHAM) ----------
_mu = {
    "mode": "own", "layout": "classic",
    "accounts": {"youtube": {"key": "k", "channel": "@c"},
                 "youtube#adham": {"channel": "@A7D7H", "label": "ADHAM", "profile": "adham"},
                 "tiktok#adham": {"user": "@a7d7hh", "label": "ADHAM", "profile": "adham"}},
    "stats": {"youtube": {"followers": 184500}, "youtube#adham": {"followers": 900},
              "tiktok#adham": {"followers": 100}},
    "posts": [{"id": 1, "title": "منشور عجائب", "text": "x", "platform": "youtube",
               "date": "", "status": "فكرة"},
              {"id": 2, "title": "منشور ADHAM", "text": "y", "platform": "youtube",
               "date": "", "status": "فكرة", "profile": "adham"}],
    "profiles": [{"id": "shared", "name": "عجائب البحر"}, {"id": "adham", "name": "ADHAM"}],
}
_yt_fetch, _tt_fetch = app.FETCHERS["youtube"], app.FETCHERS["tiktok"]
app.FETCHERS["youtube"] = lambda creds: (_ for _ in ()).throw(ValueError("skip"))
app.FETCHERS["tiktok"] = lambda creds: (_ for _ in ()).throw(ValueError("skip"))
_mup = MagicMock()
_mup.client_storage.get.side_effect = _mu.get
_mup.client_storage.set.side_effect = _mu.__setitem__
_mup.run_thread.side_effect = lambda work: work()
_mup.platform = ft.PagePlatform.WINDOWS
app.main(_mup)


def _texts_only_tiles(page_obj):
    """أرقام بطاقات المتابعين على الرئيسية بس."""
    return [c.value for c in walk(page_obj.add.call_args[0][0])
            if isinstance(c, ft.Text) and getattr(c, "size", None) == 22]


def _texts(page_obj):
    return [c.value for c in walk(page_obj.add.call_args[0][0]) if isinstance(c, ft.Text)]


# التحديث ما يمسحش بيانات المستخدم: كل حساباته ومنشوراته تفضل زي ما هي
_texts_now = _texts(_mup)
assert "youtube" in _mu["accounts"]
assert [p["name"] for p in _mu["profiles"]] == ["عجائب البحر", "ADHAM"]
assert "active_user" not in _mu  # التطبيق ما بيفرضش مستخدم على المستخدم
assert any(p.get("profile") == "adham" for p in _mu["posts"])
assert _mu["posts"] and any(p["title"] == "منشور ADHAM" for p in _mu["posts"])
app.FETCHERS["youtube"], app.FETCHERS["tiktok"] = _yt_fetch, _tt_fetch
# ---------- روابط المساعدين تفتح في المتصفح الداخلي ----------
assert app.links_in("شوف https://example.com/a و https://example.com/a و https://x.dev/b.") == [
    "https://example.com/a", "https://x.dev/b"]
assert app.links_in("مفيش روابط") == []

_opened = []
_orig_open = app.browser_window.open_window
app.browser_window.open_window = lambda url, title="المتصفح": _opened.append(url)

deskL = MagicMock()
deskL.client_storage.get.side_effect = desk_store.get
deskL.client_storage.set.side_effect = desk_store.__setitem__
deskL.run_thread.side_effect = lambda work: work()
deskL.platform = ft.PagePlatform.WINDOWS
app.main(deskL)
_lnav = find_nav(deskL)
_lnav.selected_index = 2
_lnav.on_change(MagicMock(control=_lnav))
_lc = [c for root in [deskL.add.call_args[0][0]] for c in walk(root)]
next(c for c in _lc if getattr(c, "data", None) == "open-agents").on_click(None)
_ag = [c for root in [deskL.add.call_args[0][0]] for c in walk(root)]
next(c for c in _ag if getattr(c, "data", None) == "agent-input").on_change(
    MagicMock(control=MagicMock(value="ابحث عن مصادر")))
ac.assistant_run = lambda base, assistant_id, message, context=None, provider="", model="", history=None, token="": {
    "assistant_id": assistant_id,
    "reply": "أفضل مصدر: https://example.com/source\nACTION: reply | c1 | تم",
    "missing": [], "actions": []}
next(c for c in _ag if getattr(c, "data", None) == "agent-run").on_click(None)
_ag = [c for root in [deskL.add.call_args[0][0]] for c in walk(root)]
_links = [c for c in _ag if str(getattr(c, "data", "")).startswith("agent-link-")]
assert _links, "لازم يظهر زر لفتح الرابط"
_links[0].on_click(None)
assert deskL.launch_url.call_args[0][0] == "https://example.com/source"  # بره المتصفح
_lnav.selected_index = 8  # تبويب المتصفح الداخلي بقى اختيار صريح
_lnav.on_change(MagicMock(control=_lnav))
_browser = [c for root in [deskL.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "browser-address" for c in _browser)  # شاشة المتصفح
assert any(getattr(c, "data", None) == "browser-engine" for c in _browser)
app.browser_window.open_window = _orig_open
# بديل «افتح في متصفح النظام» شغال (مش NameError) لما المحرك مش متاح
_launched = []
deskL.launch_url = lambda url: _launched.append(url)
_out = [c for c in walk(deskL.add.call_args[0][0]) if getattr(c, "data", None) == "browser-outside"]
if _out:
    _out[0].on_click(None)
    assert _launched == [app.HOME_PAGE]  # بديل المتصفح يفتح التاب الحالي بره
# ---------- مكتبة البلجنات في القائمة الجانبية ----------
_lnav.selected_index = 10
_lnav.on_change(MagicMock(control=_lnav))
_lib = [c for root in [deskL.add.call_args[0][0]] for c in walk(root)]
assert any(getattr(c, "data", None) == "lib-add" for c in _lib)
_switches = [c for c in _lib if str(getattr(c, "data", "")).startswith("lib-switch-")]
assert _switches, "لازم مفتاح تشغيل/إطفاء لكل بلجن"
_switches[0].on_change(MagicMock(control=MagicMock(value=False)))
assert desk_store.get("plugin_off"), "الإطفاء لازم يتحفظ على الجهاز"
_lib2 = [x for root in [deskL.add.call_args[0][0]] for x in walk(root)]
assert any(getattr(c, "data", None) == "lib-row-pub:youtube" for c in _lib2)
# تصنيفات المكتبة: مساعدين وأدوات ومزوّدات
next(c for c in _lib2 if getattr(c, "data", None) == "lib-cat-agents").on_click(None)
_lib3 = [x for root in [deskL.add.call_args[0][0]] for x in walk(root)]
assert any(str(getattr(c, "data", "")).startswith("lib-row-agent:") for c in _lib3)
assert any(str(getattr(c, "data", "")).startswith("lib-need-") for c in _lib3)
assert any(isinstance(c, ft.Text) and "محتاج مفتاح" in (c.value or "") for c in _lib3)
next(c for c in _lib3 if getattr(c, "data", None) == "lib-cat-tools").on_click(None)
_lib4 = [x for root in [deskL.add.call_args[0][0]] for x in walk(root)]
assert any(getattr(c, "data", None) == "lib-row-tool:لخّص الصفحة" for c in _lib4)
assert any(str(getattr(c, "data", "")).startswith("lib-row-tool:") for c in _lib4)
next(c for c in _lib4 if getattr(c, "data", None) == "lib-cat-ai").on_click(None)
_lib5 = [x for root in [deskL.add.call_args[0][0]] for x in walk(root)]
assert any(str(getattr(c, "data", "")).startswith("lib-row-ai:") for c in _lib5)
print("plugin library ok")

# ---------- قراءة فيسبوك/إنستجرام/رامبل من جلسة المتصفح الداخلي ----------
import time as _time
import panels as _panels

assert _panels.session_handle("instagram", {"user": "@adgaeb"}) == "adgaeb"
assert _panels.session_handle("rumble", {"url": "https://rumble.com/c/x"}) == "x"
assert _panels.session_handle("facebook", {"url": "https://facebook.com/p?id=1"}) == \
    "https://facebook.com/p?id=1"
assert _panels.session_count("1.2K") == 1200 and _panels.session_count("2,234") == 2234
assert _panels.read_error("instagram", "x").startswith("إنستجرام")
assert _panels.read_error("youtube", "الرسالة الأصلية") == "الرسالة الأصلية"

_page = {"text": "Agaeb Elbahr 223 followers 42 posts", "title": "Instagram"}
_seen = []
_fake_bw = MagicMock()
_fake_bw.available.return_value = True
_fake_bw.open_window.side_effect = lambda url, title="": _seen.append(url)
_fake_bw.read_page.side_effect = lambda: dict(_page)
_panels.build({"browser_window": _fake_bw, "plat_name": lambda name: name, "time": _time,
               "re": re, "accounts": {}, "MUTED": "#000", "CARD": "#000", "LINE": "#000",
               "BLUE": "#000", "box": lambda c: c, "base": app.base, "page": MagicMock(),
               "render": lambda: None, "notify": lambda m: None, "state": {}, "posts": []})
assert _panels.session_read("instagram", {"user": "agaeb.elbahr"}) == {"followers": 223}
assert _seen and _seen[0] == "https://www.instagram.com/agaeb.elbahr"
_page = {"text": "Log in to Instagram", "title": "Login"}
try:
    _panels.session_read("instagram", {"user": "agaeb.elbahr"})
    raise AssertionError("should fail")
except ValueError as _error:
    assert "إنستجرام" in str(_error) and "المتصفح" in str(_error)
_page = {"text": "Just a moment...", "title": ""}
try:
    _panels.session_read("rumble", {"user": "agaebalbahr"})
    raise AssertionError("should fail")
except ValueError as _error:
    assert "Cloudflare" in str(_error)
assert _panels.session_panel("youtube", {}, {}) == []
_cards = _panels.session_panel("instagram", {}, {})
assert any(getattr(c, "data", None) == "session-read-instagram" for c in walk(_cards[0]))
print("session read ok")

# ---------- تشخيص المتصفح: WebView2 / pythonnet / pywebview ----------
import browser.window as _bw

_diag = _bw.diagnose()
assert {"pywebview", "webview2", "pythonnet", "last_error", "tried"} <= set(_diag)
_title, _hint = _bw.problem()
assert isinstance(_title, str) and _title and isinstance(_hint, str) and _hint
assert isinstance(_bw.webview2_version(), str)
assert _bw.RUNTIME_URL.startswith("https://")
assert isinstance(_bw.log("smoke"), str)
assert _diag["frozen"] in (True, False) and isinstance(_diag["exe"], str)
print("browser diagnostics ok")

# ---------- تثبيت WebView2 من جوه التطبيق ----------
_ok, _message = _bw.install_runtime()
if not sys.platform.startswith("win"):
    assert _ok is False and "ويندوز" in _message
else:
    assert isinstance(_message, str) and _message
print("runtime install ok")

print("smoke test ok")
