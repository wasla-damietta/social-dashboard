"""اختبارات مكتبة القوالب والمفضلة واقتراحات المساعدين."""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "electron", "sidecar"))
sys.path.insert(0, os.path.dirname(__file__))
if "httpx" not in sys.modules:
    _h = types.ModuleType("httpx")
    _h.HTTPError = type("HTTPError", (Exception,), {})
    sys.modules["httpx"] = _h
from providers import store  # noqa: E402
import templates_api as tpl  # noqa: E402

failures = []


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(name)


with tempfile.TemporaryDirectory() as tmp:
    store.workspace_folder = lambda: tmp
    listing = tpl.listing()
    check("seed 40+", listing["count"] >= 40)
    check("all domains covered",
          all(d["count"] >= 3 for d in listing["domains"]) and len(listing["domains"]) == 17)
    check("template fields", all(
        t["name"] and t["domain"] and t["preset"] and t["title"]
        and t["hashtags"] and t["colors"]["primary"] and t["font"]
        and "logo" in t["slots"] for t in listing["templates"]))
    agri = tpl.listing({"domain": "agriculture"})
    check("domain filter", agri["count"] == 3
          and all(t["domain"] == "agriculture" for t in agri["templates"]))

    fav = tpl.toggle_favorite({"id": "kids-baroum"})
    check("favorite on", fav["ok"] and fav["favorite"])
    favs = tpl.listing({"favoritesOnly": True})
    check("favorites filter", favs["count"] == 1
          and favs["templates"][0]["id"] == "kids-baroum")
    check("favorite first", tpl.listing()["templates"][0]["favorite"])
    check("favorite off", not tpl.toggle_favorite({"id": "kids-baroum"})["favorite"])
    check("favorite unknown rejected", not tpl.toggle_favorite({"id": "nope"})["ok"])

    before = tpl.listing()["count"]
    prop = tpl.propose({"by": "مساعد Muse", "reason": "قالب موسمي",
                        "template": {"name": "حصاد القمح", "domain": "agriculture",
                                     "preset": "reel", "title": "موسم الحصاد",
                                     "subtitle": "خير الأرض", "hashtags": "#حصاد"}})
    check("proposal queued", prop["ok"] and prop["proposal"]["status"] == "pending")
    check("not auto-added", tpl.listing()["count"] == before)
    check("proposal visible pending", len(tpl.listing()["proposals"]) == 1)
    approved = tpl.decide_proposal({"id": prop["proposal"]["id"], "approve": True})
    check("approve adds", approved["ok"] and tpl.listing()["count"] == before + 1)
    check("decide twice rejected",
          not tpl.decide_proposal({"id": prop["proposal"]["id"], "approve": True})["ok"])

    imp = tpl.propose({"improveOf": approved["template"]["id"], "reason": "عنوان أقوى",
                       "template": {"name": "حصاد القمح الذهبي", "domain": "agriculture",
                                    "preset": "reel", "title": "الذهب الأصفر",
                                    "subtitle": "موسم الحصاد", "hashtags": "#حصاد"}})
    improved = tpl.decide_proposal({"id": imp["proposal"]["id"], "approve": True})
    check("improvement versions", improved["ok"]
          and improved["template"]["version"] == 2
          and len(improved["template"]["changelog"]) == 2)

    rej = tpl.propose({"template": {"name": "قالب مرفوض", "domain": "news"}})
    check("reject proposal", tpl.decide_proposal(
        {"id": rej["proposal"]["id"], "approve": False})["status"] == "rejected")
    check("bad domain rejected", not tpl.propose(
        {"template": {"name": "x", "domain": "nope"}})["ok"])

    sugg = tpl.generate_suggestions({"limit": 5})
    check("assistant suggestions queued", sugg["ok"] and sugg["created"] >= 1)
    check("suggestions not auto-added",
          tpl.listing()["count"] == before + 1 and len(tpl.listing()["proposals"]) >= 1)
print("FAILURES:", failures)
sys.exit(1 if failures else 0)
