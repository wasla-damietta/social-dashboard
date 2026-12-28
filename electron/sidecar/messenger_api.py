"""ماسنجر بشقّين منفصلين تماماً:

1) شخصي: messenger.com في المتصفح الداخلي بجلسة معزولة لكل مستخدم محلي.
   هنا نحفظ علامة حالة فقط — لا كلمة مرور ولا كود ولا كوكيز ولا جلسة.
2) صفحات: Messenger Platform/Graph بتوكن الصفحة المحفوظ مشفراً من
   Facebook Login أو الإدخال اليدوي. الإرسال يحتاج موافقة صريحة.
"""
import time

import httpx

import secure
from providers import store

GRAPH = "https://graph.facebook.com/v21.0"
PERSONAL_URL = "https://www.messenger.com/"
PERSONAL_STATUSES = ("not_linked", "waiting_login", "linked", "expired", "disconnected")
ALLOWED_TAGS = ("CONFIRMED_EVENT_UPDATE", "POST_PURCHASE_UPDATE", "ACCOUNT_UPDATE",
                "HUMAN_AGENT")


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _page_creds(data):
    publishers = data.get("publishers") or {}
    saved = secure.open_account(publishers.get("facebook") or {})
    oauth = secure.open_account(data.get("facebook_oauth") or {})
    page_id = str(saved.get("page") or oauth.get("page_id") or
                  (data.get("meta_ids") or {}).get("page_id") or "")
    page_name = str(saved.get("page_name") or oauth.get("page_name") or "")
    token = saved.get("token") or oauth.get("page_token") or ""
    scopes = oauth.get("scopes") or []
    return page_id, page_name, token, scopes


def status(_payload=None):
    data = _snapshot()
    personal = data.get("messenger_personal") or {}
    page_id, page_name, token, scopes = _page_creds(data)
    return {
        "ok": True,
        "personal": {
            "kind": "personal", "label": "ماسنجر شخصي",
            "status": personal.get("status") if personal.get("status") in PERSONAL_STATUSES
                      else "not_linked",
            "updatedAt": personal.get("updatedAt") or 0,
            "url": PERSONAL_URL, "browser": "internal",
            "automatic": False, "manualAssisted": True,
            "note": ("الدخول على صفحة ميتا الرسمية جوه المتصفح الداخلي بجلسة معزولة "
                     "لمستخدمك المحلي. التطبيق لا يقرأ ولا يحفظ كلمة المرور أو أكواد 2FA "
                     "أو الجلسة. لو ميتا منعت الدخول المضمّن، استخدم المتصفح الخارجي "
                     "للإدارة — دخول OAuth الخارجي لا ينقل جلسة ماسنجر الشخصية."),
        },
        "page": {
            "kind": "page", "label": "ماسنجر صفحاتي",
            "status": "configured" if token and page_id else "setup_required",
            "pageId": page_id, "pageName": page_name,
            "hasToken": bool(token), "scopes": scopes,
            "messagingScope": "pages_messaging" in scopes,
            "automatic": False,
            "note": ("قراءة/رد محادثات الصفحة عبر Graph بتوكن الصفحة، داخل قواعد "
                     "ونوافذ مراسلة ميتا وApp Review. الإرسال بموافقة صريحة أو قاعدة معتمدة."),
            "nextStep": ("" if token and page_id else
                         "اربط فيسبوك من الإعدادات واختر الصفحة، أو حط توكن صفحة يدوياً."),
        },
    }


def set_personal_status(payload):
    payload = payload or {}
    value = str(payload.get("status") or "").strip()
    if value not in PERSONAL_STATUSES:
        return {"ok": False, "message": "حالة ماسنجر الشخصي غير معروفة"}
    data = _snapshot()
    data["messenger_personal"] = {"status": value, "updatedAt": int(time.time())}
    _save(data)
    return status()


def clear_personal(_payload=None):
    data = _snapshot()
    data["messenger_personal"] = {"status": "disconnected", "updatedAt": int(time.time())}
    _save(data)
    result = status()
    result["clearBrowserSession"] = True
    result["message"] = "اتمسحت علامة الحالة؛ امسح جلسة المتصفح الداخلي من الواجهة لإنهاء الربط"
    return result


def _graph(method, path, params, token):
    query = dict(params or {})
    query["access_token"] = token
    try:
        response = httpx.request(method, GRAPH + path, params=query, timeout=30)
        body = response.json()
    except httpx.HTTPError:
        return {"ok": False, "message": "تعذّر الوصول لـ Graph API"}
    except ValueError:
        return {"ok": False, "message": "رد غير متوقع من Graph API"}
    if response.status_code >= 400 or (isinstance(body, dict) and body.get("error")):
        error = (body or {}).get("error") or {}
        return {"ok": False, "code": error.get("code"),
                "message": error.get("message") or "ميتا رفضت الطلب",
                "hint": "راجع صلاحية pages_messaging وApp Review ونافذة المراسلة"}
    return {"ok": True, "data": body}


def conversations(payload=None):
    payload = payload or {}
    data = _snapshot()
    page_id, _name, token, _scopes = _page_creds(data)
    if not token or not page_id:
        return {"ok": False, "message": "ماسنجر الصفحة غير مهيأ: اربط فيسبوك واختر الصفحة"}
    limit = max(1, min(int(payload.get("limit") or 20), 50))
    result = _graph("GET", f"/{page_id}/conversations",
                    {"fields": "id,updated_time,snippet,participants",
                     "limit": limit}, token)
    if not result.get("ok"):
        return result
    rows = []
    for row in (result["data"].get("data") or []):
        participants = ((row.get("participants") or {}).get("data") or [])
        rows.append({"id": row.get("id") or "",
                     "updatedTime": row.get("updated_time") or "",
                     "snippet": (row.get("snippet") or "")[:200],
                     "participants": [{"id": p.get("id") or "", "name": p.get("name") or ""}
                                      for p in participants]})
    return {"ok": True, "items": rows, "pageId": page_id}


def messages(payload=None):
    payload = payload or {}
    conversation_id = str(payload.get("conversationId") or "").strip()
    if not conversation_id:
        return {"ok": False, "message": "اختر محادثة الأول"}
    data = _snapshot()
    _page_id, _name, token, _scopes = _page_creds(data)
    if not token:
        return {"ok": False, "message": "توكن الصفحة غير محفوظ"}
    limit = max(1, min(int(payload.get("limit") or 20), 50))
    result = _graph("GET", f"/{conversation_id}/messages",
                    {"fields": "id,created_time,message,from", "limit": limit}, token)
    if not result.get("ok"):
        return result
    rows = [{"id": r.get("id") or "", "createdTime": r.get("created_time") or "",
             "message": (r.get("message") or "")[:1000],
             "from": {"id": (r.get("from") or {}).get("id") or "",
                      "name": (r.get("from") or {}).get("name") or ""}}
            for r in (result["data"].get("data") or [])]
    return {"ok": True, "items": rows}


def send(payload=None):
    """إرسال لصفحة ماسنجر فقط، وبموافقة صريحة مع معاينة المستلم/النص."""
    payload = payload or {}
    recipient = str(payload.get("recipientId") or "").strip()
    message = str(payload.get("message") or "").strip()
    if not payload.get("approved"):
        return {"ok": False, "needsApproval": True,
                "preview": {"recipientId": recipient, "message": message},
                "message": "الإرسال محتاج موافقتك الصريحة بعد معاينة المستلم والنص"}
    if not recipient or not message:
        return {"ok": False, "message": "اكتب معرّف المستلم والرسالة"}
    tag = str(payload.get("tag") or "").strip().upper()
    if tag and tag not in ALLOWED_TAGS:
        return {"ok": False, "message": "وسم المراسلة غير مسموح في التطبيق"}
    data = _snapshot()
    page_id, _name, token, _scopes = _page_creds(data)
    if not token or not page_id:
        return {"ok": False, "message": "ماسنجر الصفحة غير مهيأ"}
    import json
    params = {"recipient": json.dumps({"id": recipient}),
              "messaging_type": "MESSAGE_TAG" if tag else "RESPONSE",
              "message": json.dumps({"text": message}, ensure_ascii=False)}
    if tag:
        params["tag"] = tag
    result = _graph("POST", f"/{page_id}/messages", params, token)
    if not result.get("ok"):
        return result
    return {"ok": True, "messageId": (result["data"] or {}).get("message_id") or "",
            "message": "اتبعتت رسالة ماسنجر الصفحة"}
