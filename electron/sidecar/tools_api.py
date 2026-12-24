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
    rows = []
    for number, name, url, verified in ai_tools.TOOLS:
        rows.append({"number": number, "name": name, "url": url, "verified": bool(url),
                     "badge": "" if url else "بدون رابط", "line": ""})
    groups = [{"title": "أدوات المستخدم", "items": rows}]
    ready = [entry[0] for entry in catalog.CATALOG if (saved.get(entry[0]) or [])]
    providers = [{"key": key, "name": name, "kind": kind, "badge": badge, "line": line,
                  "site": site, "hasKeys": bool(saved.get(key) or []),
                  "live": key in PROVIDERS}
                 for key, name, kind, badge, line, site in catalog.CATALOG]
    return {"ok": True, "groups": groups, "count": ai_tools.COUNT,
            "withUrl": ai_tools.WITH_URL, "noUrl": ai_tools.NO_URL,
            "providers": providers, "providersReady": len(ready),
            "providersNeed": len(providers) - len(ready)}
