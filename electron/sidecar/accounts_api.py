"""الحسابات داخل البروفايلات: قائمة، إضافة من صفحة الدخول، حذف.

مفيش أي تسجيل دخول بيحصل من التطبيق: هو بيفتح صفحة المنصة في المتصفح الداخلي،
والمستخدم بيسجّل بنفسه، وبعدها التطبيق بيقرا الهوية الظاهرة (إيميل/اسم) ويحفظها
كحساب في البروفايل. مفيش باسوردات بتتخزن خالص.
"""
import time

import app_log
import secure
from providers import store


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _profiles(data):
    items = data.get("profiles")
    if not isinstance(items, list) or not items:
        items = [{"id": "shared", "name": "حساباتي"}]
    return items


def _active(data):
    return data.get("activeProfile") or "shared"


def ensure_profile(payload):
    """يتأكد إن البروفايل موجود بالاسم، وينشئه لو مش موجود. بيرجّع الـid."""
    payload = payload or {}
    name = (payload.get("name") or "").strip()
    switch = payload.get("switch", True)
    if not name:
        return {"ok": False, "message": "اكتب اسم البروفايل"}
    data = _snapshot()
    items = _profiles(data)
    for item in items:
        if (item.get("name") or "").strip().lower() == name.lower():
            data["profiles"] = items
            if switch:
                data["activeProfile"] = item["id"]
            _save(data)
            return {"ok": True, "id": item["id"], "created": False,
                    "profiles": items, "active": item["id"]}
    new_id = "p%d" % (int(time.time() * 1000) % 10 ** 9)
    items.append({"id": new_id, "name": name[:40]})
    data["profiles"] = items
    if switch:
        data["activeProfile"] = new_id
    _save(data)
    app_log.log("profile.ensure", name=name, id=new_id)
    return {"ok": True, "id": new_id, "created": True, "profiles": items, "active": new_id}


def list_accounts(payload=None):
    payload = payload or {}
    data = _snapshot()
    active = payload.get("profile") or _active(data)
    accounts = secure.open_all(data.get("accounts") or {})
    rows = []
    for key, creds in accounts.items():
        creds = creds or {}
        owner = creds.get("profile") or "shared"
        if active != "*" and owner != active:
            continue
        rows.append({
            "key": key,
            "platform": key.split("#")[0],
            "profile": owner,
            "name": creds.get("name") or creds.get("label") or "",
            "handle": creds.get("handle") or creds.get("channel") or creds.get("user")
                      or creds.get("email") or "",
            "url": creds.get("url") or "",
            "linkedAt": creds.get("linked_at") or "",
            "hasSecret": bool(creds.get("key") or creds.get("token")),
        })
    rows.sort(key=lambda row: (row["platform"], row["handle"]))
    return {"ok": True, "items": rows, "profile": active, "profiles": _profiles(data)}


def add_account(payload):
    """يحفظ حسابًا اتربط بعد ما المستخدم سجّل دخوله بنفسه في المتصفح الداخلي."""
    platform = (payload.get("platform") or "").strip().lower()
    if not platform:
        return {"ok": False, "message": "اختار المنصة"}
    handle = (payload.get("handle") or "").strip()
    name = (payload.get("name") or "").strip()
    if not handle and not name:
        return {"ok": False, "message": "مفيش هوية واضحة للحساب — اقرا الحساب من الصفحة بعد الدخول"}
    data = _snapshot()
    accounts = data.get("accounts") or {}
    profile = (payload.get("profile") or _active(data)).strip()
    base_key = platform
    index = 1
    key = base_key
    while key in accounts:
        index += 1
        key = "%s#%d" % (base_key, index)
    entry = {"name": name or handle, "handle": handle, "profile": profile,
             "url": (payload.get("url") or "").strip(),
             "linked_at": time.strftime("%Y-%m-%d %H:%M")}
    for field in ("channel", "user", "email"):
        if payload.get(field):
            entry[field] = str(payload[field]).strip()
    for field in ("key", "token"):
        value = (payload.get(field) or "").strip()
        if value:
            entry[field] = value
    accounts[key] = secure.seal_account(entry)
    data["accounts"] = accounts
    _save(data)
    app_log.log("account.link", platform=platform, profile=profile)
    result = list_accounts({"profile": profile})
    result["key"] = key
    return result


def save_fields(payload):
    """يحفظ حقول قراءة الأرقام (توكن/اسم مستخدم) على حساب موجود من غير ما يعمل حساب جديد."""
    payload = payload or {}
    key = (payload.get("key") or "").strip()
    fields = payload.get("fields") or {}
    if not key:
        return {"ok": False, "message": "الحساب مش محدد"}
    data = _snapshot()
    accounts = data.get("accounts") or {}
    if key not in accounts:
        return {"ok": False, "message": "الحساب مش موجود — اربطه الأول من «ربط حساب جديد»"}
    entry = secure.open_account(accounts[key]) or {}
    allowed = {"key", "token", "user", "channel", "chat", "client_id", "client_secret",
               "bot", "guild", "steamid", "page"}
    saved = []
    for name, value in (fields or {}).items():
        if name not in allowed:
            continue
        value = str(value or "").strip()
        if value:
            entry[name] = value
            saved.append(name)
    accounts[key] = secure.seal_account(entry)
    data["accounts"] = accounts
    _save(data)
    app_log.log("account.fields", key=key, fields=",".join(saved))
    return {"ok": True, "key": key, "saved": saved,
            "items": list_accounts({"profile": entry.get("profile") or "shared"}).get("items")}


def delete_account(payload):
    key = (payload.get("key") or "").strip()
    data = _snapshot()
    accounts = data.get("accounts") or {}
    if key not in accounts:
        return {"ok": False, "message": "الحساب مش موجود"}
    removed = accounts.pop(key)
    data["accounts"] = accounts
    _save(data)
    app_log.log("account.delete", key=key)
    result = list_accounts({"profile": (removed or {}).get("profile") or _active(data)})
    return result
