"""الأدوات: كتالوج أدوات الذكاء الاصطناعي + حالة مزوّدي الذكاء.

الكتالوج من providers/ai_tools.py (بيانات التطبيق القديم نفسها)، وحالة المزوّدين
من providers/catalog.py + المفاتيح المحفوظة في providers/store.py.
"""
from providers import PROVIDERS, ai_tools, catalog, store


def _keys():
    try:
        return store.load() or {}
    except Exception:  # noqa: BLE001 - قراءة المفاتيح مش حرجة للعرض
        return {}


def tools(_payload=None):
    saved = _keys()
    groups = []
    for title, items in ai_tools.GROUPS:
        rows = []
        for item in items:
            name, url, line = item[0], item[1], item[2]
            badge = item[3] if len(item) > 3 else ai_tools.FREE
            note = item[4] if len(item) > 4 else ""
            rows.append({"name": name, "url": url, "line": line, "badge": badge, "note": note})
        groups.append({"title": title, "items": rows})
    ready = [entry[0] for entry in catalog.CATALOG if (saved.get(entry[0]) or [])]
    providers = [{"key": key, "name": name, "kind": kind, "badge": badge, "line": line,
                  "site": site, "hasKeys": bool(saved.get(key) or []),
                  "live": key in PROVIDERS}
                 for key, name, kind, badge, line, site in catalog.CATALOG]
    return {"ok": True, "groups": groups, "count": ai_tools.COUNT,
            "badges": {"free": ai_tools.FREE, "mixed": ai_tools.MIXED, "paid": ai_tools.PAID},
            "providers": providers, "providersReady": len(ready),
            "providersNeed": len(providers) - len(ready)}
