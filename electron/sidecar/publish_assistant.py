"""مساعد النشر: طابور منشورات الصفحة، نشر فوري أو مجدول، أول كومنت، سجل، وإعادة محاولة آمنة.

كل النداءات على Graph API بتوكن الصفحة اللي في «بيانات المنصة» (مشفّر على الجهاز).
مفيش توليد محتوى هنا: المنشور بييجي من المستخدم (نص/صورة/كابشن).
"""
import hashlib
import os
import time

import httpx

import app_log
import secure
from providers import store

GRAPH = "https://graph.facebook.com/v21.0"
MIN_LEAD = 10 * 60          # ميتا: أقل مدة للجدولة ١٠ دقايق
MAX_LEAD = 75 * 24 * 3600   # وأقصى مدة ٧٥ يوم


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _posts(data):
    rows = data.get("assistant_posts")
    return rows if isinstance(rows, list) else []


def _creds():
    data = _snapshot()
    saved = secure.open_account((data.get("publishers") or {}).get("facebook") or {})
    return {"token": (saved.get("token") or "").strip(),
            "page": (saved.get("page") or "").strip()}


def _error(body, fallback="ميتا رفضت الطلب"):
    error = (body or {}).get("error") or {}
    code = error.get("code")
    hint = {
        190: "التوكن انتهى أو مش صالح — اعمل واحد جديد من بيانات المنصة",
        200: "الصلاحية ناقصة — التطبيق محتاج pages_manage_posts",
        10: "الصلاحية ناقصة أو التطبيق مش معتمد",
        100: "معرّف الصفحة أو حقل غلط",
        4: "وصلت حد الاستخدام — استنى شوية",
    }.get(code, "")
    message = error.get("message") or fallback
    return message + ((" · " + hint) if hint else "")


def status(_payload=None):
    creds = _creds()
    data = _snapshot()
    rows = _posts(data)
    counts = {}
    for row in rows:
        counts[row.get("status") or "draft"] = counts.get(row.get("status") or "draft", 0) + 1
    return {"ok": True, "ready": bool(creds["token"] and creds["page"]),
            "page": creds["page"], "hasToken": bool(creds["token"]),
            "counts": counts, "count": len(rows)}


def preview(payload):
    """يبني معاينة المنشور قبل أي نشر — مفيش أي نداء لميتا هنا."""
    payload = payload or {}
    creds = _creds()
    page = (payload.get("page") or creds["page"] or "").strip()
    caption = (payload.get("caption") or "").strip()
    media = (payload.get("media") or "").strip()
    first_comment = (payload.get("firstComment") or "").strip()
    when = (payload.get("when") or "").strip()
    problems = []
    if not creds["token"]:
        problems.append("مفيش توكن صفحة محفوظ — روح «بيانات المنصة» وحطه")
    if not page:
        problems.append("مفيش معرّف صفحة (Page ID)")
    if not caption and not media:
        problems.append("محتاج كابشن أو صورة على الأقل")
    if media and not (media.startswith("http") or os.path.isfile(media)):
        problems.append("مسار الصورة مش موجود على الجهاز")
    delay = 0
    if when:
        try:
            delay = int(float(when) - time.time())
        except (TypeError, ValueError):
            problems.append("وقت الجدولة مش مفهوم")
    return {"ok": not problems, "problems": problems, "page": page,
            "caption": caption, "media": media, "firstComment": first_comment,
            "when": when, "delay": delay,
            "mode": ("جدولة عند ميتا" if delay >= MIN_LEAD else
                     ("جدولة محلية" if delay > 0 else "نشر فوري")),
            "mediaKind": "صورة" if media else "نص"}


def create(payload):
    """يحفظ المنشور في الطابور (مسودة/مجدول) — النشر نفسه بحاجة تأكيد."""
    payload = payload or {}
    check = preview(payload)
    if not check["ok"]:
        return {"ok": False, "message": " · ".join(check["problems"]), "preview": check}
    data = _snapshot()
    rows = _posts(data)
    post_id = "ap%d" % int(time.time() * 1000)
    row = {"id": post_id, "page": check["page"], "caption": check["caption"],
           "media": check["media"], "firstComment": check["firstComment"],
           "when": check["when"], "status": "queued" if check["delay"] <= 0 else "scheduled",
           "created_at": time.strftime("%Y-%m-%d %H:%M"),
           "scheduled_at": (time.strftime("%Y-%m-%d %H:%M",
                                          time.localtime(float(check["when"])))
                            if check["when"] else ""),
           "post_id": "", "permalink": "", "comment_id": "",
           "attempts": 0, "last_error": ""}
    rows.append(row)
    data["assistant_posts"] = rows[-300:]
    _save(data)
    app_log.log("assistant.create", post=post_id, scheduled=bool(check["when"]))
    return {"ok": True, "item": row, "preview": check}


def _fingerprint(caption):
    return hashlib.sha256((caption or "").strip().encode("utf-8")).hexdigest()[:16]


def _already_published(page, caption, token, window_minutes=60):
    """بنسأل صفحتنا نفسها: هل البوست ده موجود فعلًا؟ (منع الدبل بوست)"""
    try:
        response = httpx.get(GRAPH + "/%s/posts" % page,
                             params={"fields": "id,message,created_time,permalink_url",
                                     "limit": 25, "access_token": token}, timeout=30)
        body = response.json()
    except (httpx.HTTPError, ValueError):
        return None, "مش قادر أقرا بوستات الصفحة للتأكد"
    if isinstance(body, dict) and body.get("error"):
        return None, _error(body)
    wanted = _fingerprint(caption)
    for item in body.get("data") or []:
        if _fingerprint(item.get("message") or "") == wanted:
            return item, ""
    return None, ""


def publish(payload):
    """نشر فعلي (فوري أو مجدول عند ميتا) + أول كومنت. بيرجع اللينك والمعرّف."""
    payload = payload or {}
    post_id = (payload.get("id") or "").strip()
    data = _snapshot()
    rows = _posts(data)
    row = next((item for item in rows if item.get("id") == post_id), None)
    if row is None:
        return {"ok": False, "message": "المنشور مش موجود في الطابور"}
    if row.get("status") == "published" and row.get("post_id"):
        return {"ok": False, "message": "المنشور ده اتنشر بالفعل: " + str(row.get("post_id"))}

    creds = _creds()
    if not creds["token"] or not creds["page"]:
        return {"ok": False, "message": "توكن الصفحة أو معرّفها ناقص — روح «بيانات المنصة»"}
    if not payload.get("confirm"):
        return {"ok": False, "message": "النشر محتاج تأكيد صريح", "needsConfirm": True}

    caption = row.get("caption") or ""
    media = row.get("media") or ""
    when = float(row.get("when") or 0)
    delay = int(when - time.time()) if when else 0

    # منع الدبل بوست: لو نفس الكابشن موجود على الصفحة، منعملش تاني.
    found, reason = _already_published(creds["page"], caption, creds["token"])
    if reason:
        row["last_error"] = reason
        row["status"] = "failed"
        _save(data)
        return {"ok": False, "message": reason}
    if found:
        row.update({"status": "published", "post_id": found.get("id") or "",
                    "permalink": found.get("permalink_url") or "",
                    "last_error": "كان منشور بالفعل — مفيش تكرار"})
        _save(data)
        return {"ok": True, "item": row, "recovered": True,
                "message": "المنشور كان موجود على الصفحة فعلًا، فعلّمناه منشور من غير تكرار"}

    params = {"access_token": creds["token"]}
    endpoint = GRAPH + "/%s/feed" % creds["page"]
    files = None
    if media:
        endpoint = GRAPH + "/%s/photos" % creds["page"]
        if media.startswith("http"):
            params["url"] = media
        else:
            try:
                handle = open(media, "rb")
            except OSError as error:
                return {"ok": False, "message": "مش قادر أفتح الصورة: " + str(error)[:100]}
            files = {"source": (os.path.basename(media), handle, "image/jpeg")}
        params["caption"] = caption
    else:
        params["message"] = caption

    if delay >= MIN_LEAD:
        params["published"] = "false"
        params["scheduled_publish_time"] = str(int(when))
    elif delay > MAX_LEAD:
        return {"ok": False, "message": "الجدولة أقصاها ٧٥ يوم"}

    row["attempts"] = int(row.get("attempts") or 0) + 1
    try:
        if files:
            response = httpx.post(endpoint, data=params, files=files, timeout=120)
        else:
            response = httpx.post(endpoint, data=params, timeout=60)
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        row["status"] = "failed"
        row["last_error"] = "تعذّر الوصول لميتا: " + str(error)[:120]
        _save(data)
        return {"ok": False, "message": row["last_error"]}
    finally:
        if files:
            try:
                files["source"][1].close()
            except Exception:  # noqa: BLE001 - الإغلاق مش حرج
                pass

    if isinstance(body, dict) and body.get("error"):
        row["status"] = "failed"
        row["last_error"] = _error(body)
        _save(data)
        return {"ok": False, "message": row["last_error"]}

    row["post_id"] = body.get("id") or body.get("post_id") or ""
    row["status"] = "scheduled" if delay >= MIN_LEAD else "published"
    row["last_error"] = ""
    if delay < MIN_LEAD:
        row["published_at"] = time.strftime("%Y-%m-%d %H:%M")

    # أول كومنت بعد النشر الفوري فقط (المجدول لسه مش منشور)
    comment_text = (row.get("firstComment") or "").strip()
    if comment_text and row["status"] == "published" and row["post_id"]:
        try:
            reply = httpx.post(GRAPH + "/%s/comments" % row["post_id"],
                               data={"message": comment_text,
                                     "access_token": creds["token"]}, timeout=30).json()
            row["comment_id"] = reply.get("id") or ""
            row["comment_error"] = _error(reply) if reply.get("error") else ""
        except (httpx.HTTPError, ValueError) as error:
            row["comment_error"] = str(error)[:120]

    if row["post_id"] and row["status"] == "published":
        try:
            meta = httpx.get(GRAPH + "/" + row["post_id"],
                             params={"fields": "permalink_url", "access_token": creds["token"]},
                             timeout=30).json()
            row["permalink"] = meta.get("permalink_url") or ""
        except (httpx.HTTPError, ValueError):
            pass

    _save(data)
    app_log.log("assistant.publish", post=row["id"], ok=True, scheduled=row["status"] == "scheduled")
    return {"ok": True, "item": row}


def retry(payload):
    payload = dict(payload or {})
    payload["confirm"] = True
    return publish(payload)


def history(_payload=None):
    rows = _posts(_snapshot())
    rows = list(reversed(rows))
    return {"ok": True, "items": rows, "count": len(rows),
            "upcoming": [row for row in rows if row.get("status") in ("queued", "scheduled")],
            "done": [row for row in rows if row.get("status") == "published"]}


def remove(payload):
    wanted = ((payload or {}).get("id") or "").strip()
    data = _snapshot()
    rows = [row for row in _posts(data) if row.get("id") != wanted]
    data["assistant_posts"] = rows
    _save(data)
    return {"ok": True, "count": len(rows)}


def run_due(_payload=None):
    """بينشر المنشورات المجدولة محليًا (أقل من ١٠ دقايق) اللي ميعادها جه."""
    data = _snapshot()
    due = []
    for row in _posts(data):
        if row.get("status") != "scheduled":
            continue
        when = float(row.get("when") or 0)
        if when and when <= time.time() + 5 and (when - time.time()) < MIN_LEAD:
            due.append(row.get("id"))
    results = []
    for post_id in due:
        results.append(publish({"id": post_id, "confirm": True}))
    return {"ok": True, "ran": len(results), "results": results}
