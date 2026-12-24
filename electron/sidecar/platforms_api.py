"""فهرس المنصات: كل منصات التطبيق القديم (93) وحالة ربطها في البروفايل النشط."""
from providers import platforms

import accounts_api


def _accounts_by_platform():
    data = accounts_api.list_accounts()
    grouped = {}
    for item in data.get("items") or []:
        grouped.setdefault((item.get("platform") or "").lower(), []).append(item)
    return grouped, data.get("profile") or "shared", data.get("profiles") or []


def listing(_payload=None):
    grouped, profile, profiles = _accounts_by_platform()
    items = []
    for row in platforms.PLATFORMS:
        key, en, ar, about, color, letters, category, site, login = row
        mine = grouped.get(key, [])
        items.append({
            "key": key, "name": en, "arabic": ar, "about": about,
            "color": color, "letters": letters, "category": category,
            "site": site, "login": login, "popular": key in platforms.POPULAR,
            "linked": bool(mine), "count": len(mine),
            "handles": [item.get("handle") or item.get("name") or "" for item in mine],
            "keys": [item.get("key") for item in mine],
        })
    categories = [{"title": title, "keys": keys} for title, keys in platforms.CATEGORIES]
    return {"ok": True, "items": items, "count": len(items), "categories": categories,
            "popular": platforms.POPULAR, "profile": profile, "profiles": profiles,
            "linked": sum(1 for item in items if item["linked"])}
