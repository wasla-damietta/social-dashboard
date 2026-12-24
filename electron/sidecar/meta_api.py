"""تنفيذ أدوات ميتا جوّه التطبيق على Graph API الحقيقي.

الرمز والمعرّفات بتتخزن على الجهاز (الرمز مشفّر) وبتُستخدم هنا في نفس العملية.
مفيش فتح متصفح برّه: أي لوحة ويب بتتفتح في المتصفح الداخلي بتاع التطبيق.
"""
import time

import httpx

import app_log
import secure
from providers import meta_tools, store

GRAPH = meta_tools.GRAPH
PLUGIN_FOR_GROUP = {"facebook": "facebook", "instagram": "instagram",
                    "threads": "threads", "messenger": "facebook"}

# حقول المعرّفات (مش أسرار) — بتتحفظ زي ما هي في data.json
ID_FIELDS = ["page_id", "ig_user_id", "threads_user_id", "wa_phone_id",
             "wa_business_id", "ad_account_id", "pixel_id"]

ID_LABELS = {"page_id": "معرّف صفحة فيسبوك", "ig_user_id": "معرّف حساب إنستجرام التجاري",
             "threads_user_id": "معرّف حساب ثريدز", "wa_phone_id": "معرّف رقم واتساب (Phone Number ID)",
             "wa_business_id": "معرّف حساب واتساب للأعمال (WABA ID)",
             "ad_account_id": "معرّف حساب الإعلانات (من غير act_)",
             "pixel_id": "معرّف البيكسل"}

ERROR_HINTS = {
    190: "رمز الوصول انتهى أو مش صالح — جدّده من Graph API Explorer والصقه تاني",
    200: "الصلاحية ناقصة — الأداة دي محتاجة صلاحية معتمدة (App Review)",
    10: "الصلاحية ناقصة أو التطبيق مش معتمد للأصول دي — محتاج App Review / Advanced Access",
    100: "معرّف غلط أو حقل ناقص — راجع المعرّفات فوق",
    4: "وصلت حد الاستخدام (Rate limit) — استنى شوية وجرّب تاني",
    80004: "وصلت حد واتساب للرسائل — استنى وجرّب تاني",
    131030: "رقم المستلم مش في قائمة المسموح بيه في حساب واتساب التجريبي",
}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def creds():
    """الرمز من إضافات النشر (نفس مسار النشر) + المعرّفات من data.json."""
    data = _snapshot()
    publishers = data.get("publishers") or {}
    tokens = {}
    for key in ("facebook", "instagram", "threads", "whatsapp"):
        saved = secure.open_account(publishers.get(key) or {})
        if saved.get("token"):
            tokens[key] = saved["token"]
    ids = data.get("meta_ids") or {}
    return {"tokens": tokens, "ids": {k: (ids.get(k) or "").strip() for k in ID_FIELDS},
            "pages": secure.open_account(publishers.get("facebook") or {})}


def save_creds(payload):
    """حفظ الرمز (مشفّر) والمعرّفات. الرمز بيتبعت من الواجهة جوه التطبيق بس."""
    data = _snapshot()
    token = (payload.get("token") or "").strip()
    platform = (payload.get("platform") or "facebook").strip()
    if platform not in ("facebook", "instagram", "threads", "whatsapp"):
        return {"ok": False, "message": "المنصة مش معروفة"}
    publishers = data.get("publishers") or {}
    if token:
        publishers[platform] = secure.seal_account({"token": token,
                                                    "page": (payload.get("page_id") or "").strip(),
                                                    "user": (payload.get("ig_user_id") or "").strip()})
        data["publishers"] = publishers
    ids = data.get("meta_ids") if isinstance(data.get("meta_ids"), dict) else {}
    for field in ID_FIELDS:
        if field in payload:
            ids[field] = (payload.get(field) or "").strip()
    data["meta_ids"] = ids
    _save(data)
    app_log.log("meta.creds", platform=platform, token=bool(token))
    return {"ok": True, "status": status()}


def status():
    current = creds()
    ids = current["ids"]
    return {"tokens": {key: bool(value) for key, value in current["tokens"].items()},
            "ids": ids,
            "idLabels": ID_LABELS,
            "missingIds": [ID_LABELS[field] for field in ID_FIELDS if not ids.get(field)],
            "ready": bool(current["tokens"])}


def test(_payload=None):
    """اتصال حقيقي بـ Graph API من جوه التطبيق: بيرجّع رد ميتا نفسه بالحرف.

    من غير رمز، ميتا بترفض الطلب بكود 190 — ده إثبات إن النداء بيخرج فعلاً
    من العملية دي، مش رابط ولا محاكاة.
    """
    current = creds()
    token = next((value for value in current["tokens"].values() if value), "")
    params = {"access_token": token} if token else {}
    try:
        response = httpx.get(GRAPH + "/me", params=params, timeout=30)
        body = response.json()
    except httpx.HTTPError as error:
        return {"ok": False, "message": "تعذّر الوصول لـ Graph API: " + str(error)[:120]}
    except ValueError:
        return {"ok": False, "message": "رد غير متوقع من Graph API"}
    error = (body or {}).get("error") or {}
    return {"ok": response.status_code < 400, "http": response.status_code,
            "withToken": bool(token), "body": body,
            "message": error.get("message") or "الاتصال سليم",
            "code": error.get("code"), "type": error.get("type") or "",
            "graph": GRAPH}


def catalog(_payload=None):
    return {"ok": True, "groups": meta_tools.groups(), "status": status(),
            "graph": GRAPH}


def _graph(method, path, params, token):
    url = GRAPH + path
    query = dict(params or {})
    query["access_token"] = token
    try:
        if method == "GET":
            response = httpx.get(url, params=query, timeout=45)
        else:
            response = httpx.post(url, data=query, timeout=45)
    except httpx.HTTPError as error:
        return {"ok": False, "message": "تعذّر الوصول لـ Graph API: " + str(error)[:120]}
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text[:400]}
    if response.status_code >= 400 or (isinstance(body, dict) and body.get("error")):
        error = (body or {}).get("error") or {}
        code = error.get("code")
        message = error.get("message") or ("HTTP " + str(response.status_code))
        hint = ERROR_HINTS.get(code) or ERROR_HINTS.get(error.get("error_subcode"))
        return {"ok": False, "code": code, "message": message, "hint": hint,
                "type": error.get("type") or "", "fbtrace": error.get("fbtrace_id") or ""}
    return {"ok": True, "data": body}


def _need(kind, label):
    return {"ok": False, "message": "ناقص " + label,
            "hint": "املأ بيانات ميتا من زرار «بيانات ميتا» فوق الأول"}


def run(payload):
    tool_id = (payload.get("tool") or "").strip()
    tool = meta_tools.by_id(tool_id)
    if not tool:
        return {"ok": False, "message": "الأداة مش موجودة"}
    if tool["console"]:
        return {"ok": False, "message": "الأداة دي لوحة ويب — بتتفتح في المتصفح الداخلي",
                "open": "https://business.facebook.com/" if tool_id == "business_suite"
                        else tool["url"]}
    values = payload.get("values") or {}
    current = creds()
    group_plugin = PLUGIN_FOR_GROUP.get(tool["group"])
    token = current["tokens"].get(group_plugin or "") or current["tokens"].get("facebook")
    if not token:
        return _need("token", "رمز وصول ميتا")
    ids = current["ids"]

    def field(name, default=""):
        return (values.get(name) or default or "").strip()

    def fill_id(name):
        return ids.get(name) or ""

    try:
        if tool_id == "fb_publish":
            page = fill_id("page_id")
            if not page:
                return _need("id", ID_LABELS["page_id"])
            message = field("message")
            if not message:
                return {"ok": False, "message": "اكتب نص المنشور"}
            image = field("image_url")
            if image:
                result = _graph("POST", f"/{page}/photos",
                                {"url": image, "caption": message}, token)
            else:
                result = _graph("POST", f"/{page}/feed", {"message": message}, token)
            if result["ok"]:
                result["summary"] = "نُشر على الصفحة · id " + str(result["data"].get("id", ""))
            return result

        if tool_id == "fb_insights":
            page = fill_id("page_id")
            if not page:
                return _need("id", ID_LABELS["page_id"])
            result = _graph("GET", f"/{page}/insights",
                            {"metric": field("metric", meta_tools.DEFAULTS["metric"]),
                             "period": field("period", meta_tools.DEFAULTS["period"])}, token)
            if result["ok"]:
                rows = result["data"].get("data") or []
                result["summary"] = "%d مترية رجعت من الصفحة" % len(rows)
            return result

        if tool_id == "fb_comments":
            post = field("post_id")
            if not post:
                return {"ok": False, "message": "اكتب معرّف المنشور"}
            result = _graph("GET", f"/{post}/comments",
                            {"limit": field("limit", meta_tools.DEFAULTS["limit"])}, token)
            if result["ok"]:
                result["summary"] = "%d تعليق" % len(result["data"].get("data") or [])
            return result

        if tool_id == "fb_reply":
            comment = field("comment_id")
            message = field("message")
            if not comment or not message:
                return {"ok": False, "message": "اكتب معرّف التعليق والرد"}
            result = _graph("POST", f"/{comment}/comments", {"message": message}, token)
            if result["ok"]:
                result["summary"] = "اتكتب الرد · id " + str(result["data"].get("id", ""))
            return result

        if tool_id == "ig_publish":
            user = fill_id("ig_user_id")
            if not user:
                return _need("id", ID_LABELS["ig_user_id"])
            image = field("image_url")
            if not image:
                return {"ok": False, "message": "إنستجرام ينشر صورة: حط رابط صورة عام (https)"}
            created = _graph("POST", f"/{user}/media",
                             {"image_url": image, "caption": field("caption")}, token)
            if not created["ok"]:
                return created
            container = str((created["data"] or {}).get("id") or "")
            for _ in range(8):
                status = _graph("GET", "/" + container, {"fields": "status_code"}, token)
                code = str(((status.get("data") or {}).get("status_code") or "")).upper()
                if code == "FINISHED":
                    published = _graph("POST", f"/{user}/media_publish",
                                       {"creation_id": container}, token)
                    if published["ok"]:
                        published["summary"] = "نُشرت الصورة على إنستجرام · id " + \
                            str((published["data"] or {}).get("id", ""))
                    return published
                if code == "ERROR":
                    return {"ok": False, "message": "إنستجرام رفض الصورة (status_code=ERROR)",
                            "hint": "جرّب رابط صورة تاني أو مقاس مختلف"}
                time.sleep(3)
            return {"ok": False, "message": "إنستجرام لسه بيجهّز الصورة — جرّب تاني بعد شوية"}

        if tool_id == "ig_insights":
            user = fill_id("ig_user_id")
            if not user:
                return _need("id", ID_LABELS["ig_user_id"])
            result = _graph("GET", f"/{user}/insights",
                            {"metric": field("metric", "reach"), "period": field("period", "day")}, token)
            if result["ok"]:
                result["summary"] = "%d مترية من إنستجرام" % len(result["data"].get("data") or [])
            return result

        if tool_id == "ig_comments":
            media = field("ig_media_id")
            if not media:
                return {"ok": False, "message": "اكتب معرّف منشور إنستجرام"}
            result = _graph("GET", f"/{media}/comments",
                            {"limit": field("limit", meta_tools.DEFAULTS["limit"])}, token)
            if result["ok"]:
                result["summary"] = "%d تعليق" % len(result["data"].get("data") or [])
            return result

        if tool_id == "ig_reply":
            comment = field("ig_comment_id")
            message = field("message")
            if not comment or not message:
                return {"ok": False, "message": "اكتب معرّف التعليق والرد"}
            result = _graph("POST", f"/{comment}/replies", {"message": message}, token)
            if result["ok"]:
                result["summary"] = "اتكتب الرد · id " + str(result["data"].get("id", ""))
            return result

        if tool_id == "threads_publish":
            user = fill_id("threads_user_id")
            if not user:
                return _need("id", ID_LABELS["threads_user_id"])
            text = field("text")
            if not text:
                return {"ok": False, "message": "اكتب نص المنشور"}
            created = _graph("POST", f"/{user}/threads",
                             {"media_type": "TEXT", "text": text}, token)
            if not created["ok"]:
                return created
            container = str((created["data"] or {}).get("id") or "")
            published = _graph("POST", f"/{user}/threads_publish",
                               {"creation_id": container}, token)
            if published["ok"]:
                published["summary"] = "نُشر على ثريدز · id " + str((published["data"] or {}).get("id", ""))
            return published

        if tool_id == "threads_insights":
            media = field("threads_media_id")
            if not media:
                return {"ok": False, "message": "اكتب معرّف منشور ثريدز"}
            result = _graph("GET", f"/{media}/insights",
                            {"metric": field("metric", "views")}, token)
            if result["ok"]:
                result["summary"] = "%d مترية من ثريدز" % len(result["data"].get("data") or [])
            return result

        if tool_id in ("messenger_send", "messenger_reply"):
            page = fill_id("page_id")
            if not page:
                return _need("id", ID_LABELS["page_id"])
            recipient = field("recipient_id")
            message = field("message")
            if not recipient or not message:
                return {"ok": False, "message": "اكتب معرّف المستلم والرسالة"}
            params = {"recipient": '{"id":"' + recipient + '"}',
                      "messaging_type": "RESPONSE",
                      "message": '{"text":' + _json_str(message) + "}"}
            if tool_id == "messenger_reply":
                mid = field("reply_to")
                if not mid:
                    return {"ok": False, "message": "اكتب معرّف الرسالة اللي بترد عليها (MID)"}
                params["reply_to"] = '{"mid":"' + mid + '"}'
            result = _graph("POST", f"/{page}/messages", params, token)
            if result["ok"]:
                result["summary"] = "اتبعتت الرسالة · id " + str((result["data"] or {}).get("message_id", ""))
            return result

        if tool_id == "wa_send":
            phone = fill_id("wa_phone_id")
            if not phone:
                return _need("id", ID_LABELS["wa_phone_id"])
            to = field("to")
            message = field("message")
            if not to or not message:
                return {"ok": False, "message": "اكتب رقم المستلم والرسالة"}
            result = _graph("POST", f"/{phone}/messages",
                            {"messaging_product": "whatsapp", "to": to,
                             "type": "text", "text": '{"body":' + _json_str(message) + "}"}, token)
            if result["ok"]:
                ids = (result["data"] or {}).get("messages") or [{}]
                result["summary"] = "اتبعتت على واتساب · id " + str(ids[0].get("id", ""))
            return result

        if tool_id == "wa_templates":
            waba = fill_id("wa_business_id")
            if not waba:
                return _need("id", ID_LABELS["wa_business_id"])
            result = _graph("GET", f"/{waba}/message_templates",
                            {"limit": field("limit", meta_tools.DEFAULTS["limit"])}, token)
            if result["ok"]:
                result["summary"] = "%d قالب" % len(result["data"].get("data") or [])
            return result

        if tool_id in ("ads_campaigns", "ads_insights"):
            account = fill_id("ad_account_id")
            if not account:
                return _need("id", ID_LABELS["ad_account_id"])
            if tool_id == "ads_campaigns":
                result = _graph("GET", f"/act_{account}/campaigns",
                                {"fields": field("fields", meta_tools.DEFAULTS["fields"]),
                                 "limit": field("limit", meta_tools.DEFAULTS["limit"])}, token)
                if result["ok"]:
                    result["summary"] = "%d حملة" % len(result["data"].get("data") or [])
                return result
            result = _graph("GET", f"/act_{account}/insights",
                            {"date_preset": field("date_preset", meta_tools.DEFAULTS["date_preset"]),
                             "fields": "spend,impressions,clicks,ctr,actions"}, token)
            if result["ok"]:
                rows = result["data"].get("data") or []
                spend = sum(float(row.get("spend") or 0) for row in rows)
                result["summary"] = "المصروف %.2f · %d صف" % (spend, len(rows))
            return result

        if tool_id == "capi_send":
            pixel = fill_id("pixel_id")
            if not pixel:
                return _need("id", ID_LABELS["pixel_id"])
            event = {"event_name": field("event_name", "Purchase"),
                     "event_time": int(field("event_time") or time.time()),
                     "action_source": "website",
                     "custom_data": {"value": float(field("value") or 0),
                                     "currency": field("currency", "EGP")}}
            result = _graph("POST", f"/{pixel}/events",
                            {"data": "[" + _json_obj(event) + "]"}, token)
            if result["ok"]:
                result["summary"] = "اتبعت الحدث · %s" % str((result["data"] or {}).get("events_received", ""))
            return result

        return {"ok": False, "message": "الأداة دي مش متنفذة"}
    except Exception as error:  # noqa: BLE001 - الخطأ بيرجع للواجهة بالحرف
        app_log.log("meta.run.error", tool=tool_id, error=str(error)[:160])
        return {"ok": False, "message": str(error)[:200]}


def _json_str(text):
    import json
    return json.dumps(text, ensure_ascii=False)


def _json_obj(data):
    import json
    return json.dumps(data, ensure_ascii=False)
