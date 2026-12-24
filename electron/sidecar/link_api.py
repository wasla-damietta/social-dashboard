"""حالة ربط المنصات بجلسة المتصفح الداخلي.

الربط هنا مش مفتاح API: المستخدم بيسجّل دخوله بنفسه في المتصفح الداخلي،
وإحنا بنسجّل إن المنصة بقت مربوطة بجلسة (وقت + الصفحة اللي وقف عليها).
كلمات السر وأكواد التحقق مش بتتحفظ ولا بتتقرا.
"""
import time

from providers import store

KEY = "links"


def _load():
    data = store.load_snapshot()
    links = data.get(KEY)
    return links if isinstance(links, dict) else {}


def _save(links):
    data = store.load_snapshot()
    data[KEY] = links
    store.save_snapshot(data)


def listing(_payload=None):
    links = _load()
    return {"ok": True, "links": links, "count": len(links)}


def mark(payload):
    platform = ((payload or {}).get("platform") or "").strip().lower()
    if not platform:
        return {"ok": False, "message": "مفيش منصة محددة"}
    links = _load()
    links[platform] = {
        "at": time.strftime("%Y-%m-%d %H:%M"),
        "url": ((payload or {}).get("url") or "").strip(),
        "handle": ((payload or {}).get("handle") or "").strip(),
        "how": "جلسة المتصفح الداخلي",
    }
    _save(links)
    return {"ok": True, "links": links}


def clear(payload):
    platform = ((payload or {}).get("platform") or "").strip().lower()
    links = _load()
    if platform in links:
        links.pop(platform)
        _save(links)
    return {"ok": True, "links": links}
