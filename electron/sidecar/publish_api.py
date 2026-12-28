"""بنشات النشر: مسودات + إضافات المنصات + النشر الفعلي.

منطق النشر نفسه هو نفس إضافات البايثون القديمة (plugins/): كل منصة إضافة،
وفيها نوعين: نشر مباشر بالـAPI بعد ما تحط بياناتها، أو فتح صفحة النشر لتضغط أنت.
"""
import time

import app_log
import secure
from plugins import PLUGINS
from plugins.base import PublishError
from providers import store


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _posts(data):
    items = data.get("posts")
    return items if isinstance(items, list) else []


def list_posts(_payload=None):
    data = _snapshot()
    items = _posts(data)
    rows = [{"id": item.get("id"), "title": item.get("title") or "",
             "text": item.get("text") or "", "platform": item.get("platform") or "",
             "status": item.get("status") or "مسودة",
             "createdAt": item.get("created_at") or ""} for item in items]
    rows.reverse()
    return {"ok": True, "items": rows, "count": len(rows)}


def save_post(payload):
    data = _snapshot()
    items = _posts(data)
    text = (payload.get("text") or "").strip()
    title = (payload.get("title") or "").strip()
    if not text and not title:
        return {"ok": False, "message": "اكتب عنوان أو نص الأول"}
    post_id = (payload.get("id") or "").strip()
    if post_id:
        for item in items:
            if item.get("id") == post_id:
                item.update({"title": title, "text": text,
                             "platform": payload.get("platform") or "",
                             "media": payload.get("media") or item.get("media") or ""})
                data["posts"] = items
                _save(data)
                return {"ok": True, "id": post_id}
        return {"ok": False, "message": "المنشور مش موجود"}
    new_id = "p%d" % (int(time.time() * 1000) % 10 ** 12)
    items.append({"id": new_id, "title": title or text[:40], "text": text,
                  "platform": payload.get("platform") or "",
                  "media": payload.get("media") or "",
                  "status": "مسودة", "created_at": time.strftime("%Y-%m-%d %H:%M")})
    data["posts"] = items
    _save(data)
    app_log.log("post.save", id=new_id)
    return {"ok": True, "id": new_id}


def delete_post(payload):
    data = _snapshot()
    wanted = (payload.get("id") or "").strip()
    items = [item for item in _posts(data) if item.get("id") != wanted]
    data["posts"] = items
    _save(data)
    return list_posts()


def _creds(data, key):
    saved = (data.get("publishers") or {}).get(key) or {}
    return secure.open_account(saved)


def publishers(_payload=None):
    data = _snapshot()
    rows = []
    for key, plugin in PLUGINS.items():
        creds = _creds(data, key)
        missing = [label for name, label, _secret in plugin.fields if not (creds or {}).get(name)]
        rows.append({
            "key": key, "name": plugin.name, "kind": plugin.kind, "media": plugin.media,
            "limit": plugin.limit, "help": plugin.help,
            "fields": [{"name": name, "label": label, "secret": secret}
                       for name, label, secret in plugin.fields],
            "configured": plugin.ready(creds), "missing": missing,
        })
    rows.sort(key=lambda row: row["name"])
    return {"ok": True, "items": rows}


def save_creds(payload):
    key = (payload.get("key") or "").strip()
    if key not in PLUGINS:
        return {"ok": False, "message": "المنصة مش موجودة"}
    values = payload.get("values") or {}
    data = _snapshot()
    saved = data.get("publishers") or {}
    saved[key] = secure.seal_account({name: (values.get(name) or "").strip()
                                      for name in values})
    data["publishers"] = saved
    _save(data)
    app_log.log("publish.creds", platform=key)
    return publishers()


def facebook_pages(payload):
    """بنجيب صفحات المستخدم ورمز كل صفحة من Graph API بنداء واحد.

    المدخل: رمز مستخدم (User Access Token) بصلاحية pages_show_list.
    المخرج: الصفحات + رمز الصفحة جاهز، بدل ما المستخدم ينسخ اتنين بإيده.
    الرمز بيفضل على الجهاز ومش بيتبعت لأي حتة غير Graph API.
    """
    import httpx

    token = ((payload or {}).get("userToken") or "").strip()
    if not token:
        return {"ok": False, "message": "الصق رمز المستخدم من Graph API Explorer الأول"}
    try:
        response = httpx.get("https://graph.facebook.com/v21.0/me/accounts",
                             params={"fields": "id,name,access_token,tasks",
                                     "access_token": token, "limit": 100},
                             timeout=30)
        body = response.json()
    except httpx.HTTPError as error:
        return {"ok": False, "message": "تعذّر الوصول لـ Graph API: " + str(error)[:120]}
    except ValueError:
        return {"ok": False, "message": "رد غير متوقع من Graph API"}
    if isinstance(body, dict) and body.get("error"):
        error = body["error"] or {}
        code = error.get("code")
        hint = {
            190: "الرمز انتهى أو مش صالح — اعمل واحد جديد من Graph API Explorer",
            10: "الصلاحية ناقصة — ضيف pages_show_list و pages_manage_posts للتطبيق",
            200: "الصلاحية ناقصة — التطبيق محتاج App Review للصلاحية دي",
        }.get(code, "")
        return {"ok": False, "message": (error.get("message") or "ميتا رفضت الرمز")
                + ((" · " + hint) if hint else "")}
    rows = []
    for page in (body.get("data") or []):
        rows.append({"id": page.get("id") or "", "name": page.get("name") or "",
                     "token": page.get("access_token") or "",
                     "tasks": page.get("tasks") or []})
    if not rows:
        return {"ok": False,
                "message": "مفيش صفحات على الحساب ده — لازم تكون أدمن على صفحة واحدة على الأقل، "
                           "وصلاحية pages_show_list موجودة في الرمز"}
    return {"ok": True, "pages": rows}


def publish(payload):
    key = (payload.get("publisher") or "").strip()
    post_id = (payload.get("postId") or "").strip()
    if key not in PLUGINS:
        return {"ok": False, "message": "اختار المنصة الأول"}
    plugin = PLUGINS[key]
    data = _snapshot()
    items = _posts(data)
    post = next((item for item in items if item.get("id") == post_id), None)
    if not post:
        return {"ok": False, "message": "المنشور مش موجود"}
    text = (payload.get("text") or post.get("text") or "").strip()
    media = (payload.get("media") or post.get("media") or "").strip()
    creds = _creds(data, key)
    try:
        plugin.check(text)
    except PublishError as error:
        return {"ok": False, "message": str(error)}
    if plugin.kind != "api":
        try:
            url = plugin.share_url(text)
        except PublishError as error:
            return {"ok": False, "message": str(error)}
        return {"ok": True, "share": url,
                "message": "فتحت صفحة النشر في المتصفح — اكتب/الصق واضغط نشر أنت"}
    if not plugin.ready(creds):
        missing = [label for name, label, _secret in plugin.fields if not (creds or {}).get(name)]
        return {"ok": False, "message": "ناقص بيانات: " + "، ".join(missing)}
    try:
        message = plugin.publish(creds, text, media)
    except PublishError as error:
        app_log.log("publish.fail", platform=key, error=str(error)[:120])
        return {"ok": False, "message": str(error)}
    except Exception as error:  # noqa: BLE001
        app_log.log("publish.error", platform=key, error=str(error)[:120])
        return {"ok": False, "message": str(error) or type(error).__name__}
    result = message if isinstance(message, dict) else {"message": message}
    post["status"] = "منشور على " + plugin.name
    if result.get("postId"): post["post_id"] = str(result["postId"])[:200]
    if result.get("permalink"): post["permalink"] = str(result["permalink"])[:500]
    post["published_at"] = time.strftime("%Y-%m-%d %H:%M")
    data["posts"] = items
    _save(data)
    app_log.log("publish.ok", platform=key)
    return {"ok": True, "message": result.get("message") or "اتنشر", "postId": result.get("postId") or "", "permalink": result.get("permalink") or "", "posts": list_posts()["items"]}
