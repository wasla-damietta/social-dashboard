"""مفضلة المتصفح وسجله: تُحفظ في AppData، بلا أي أسرار."""
import json
import os

from providers.store import folder

FILE = "browser.json"
MAX_HISTORY = 400
MAX_FAVORITES = 200


def path():
    return os.path.join(folder(), FILE)


def empty():
    return {"favorites": [], "history": []}


def load():
    try:
        with open(path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return empty()
    if not isinstance(data, dict):
        return empty()
    data.setdefault("favorites", [])
    data.setdefault("history", [])
    return data


def save(data):
    target = path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    data["favorites"] = data.get("favorites", [])[:MAX_FAVORITES]
    data["history"] = data.get("history", [])[:MAX_HISTORY]
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    return target


def clean(url):
    """يخزّن الروابط المفيدة فقط: http/https بلا شظايا."""
    url = (url or "").strip().split("#")[0]
    return url if url.startswith(("http://", "https://")) else ""


def add_visit(data, url, title="", when=""):
    url = clean(url)
    if not url:
        return data
    history = [item for item in data.get("history", []) if item.get("url") != url]
    history.insert(0, {"url": url, "title": (title or url)[:120], "when": when})
    data["history"] = history[:MAX_HISTORY]
    return data


def toggle_favorite(data, url, title=""):
    url = clean(url)
    if not url:
        return data
    favorites = data.get("favorites", [])
    if any(item.get("url") == url for item in favorites):
        data["favorites"] = [item for item in favorites if item.get("url") != url]
    else:
        favorites.insert(0, {"url": url, "title": (title or url)[:120]})
        data["favorites"] = favorites[:MAX_FAVORITES]
    return data


def is_favorite(data, url):
    return any(item.get("url") == clean(url) for item in data.get("favorites", []))


def remove_history(data, url):
    data["history"] = [item for item in data.get("history", []) if item.get("url") != url]
    return data


def clear_history(data):
    data["history"] = []
    return data
