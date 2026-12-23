"""طبقة الاتصال بباك اند SOCIALVERSE.

العنوان (base URL) يتحفظ في إعدادات التطبيق، فاضي افتراضيًا — مفيش عنوان ولا
مفتاح مدفون في الكود. كل دالة هنا بترجع بيانات الباك اند كما هي أو ترفع ApiError
برسالة عربية قصيرة.
"""
import json

import httpx

TIMEOUT = 20

STATUS_LABEL = {"ready": "جاهز", "needs_approval": "محتاج موافقة المنصة", "paid": "مدفوع"}


class ApiError(ValueError):
    pass


def clean_base(base):
    """عنوان نظيف بلا شرطة أخيرة، أو "" لو مش مضبوط."""
    base = (base or "").strip().rstrip("/")
    if not base:
        return ""
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    return base


def status_label(item):
    return STATUS_LABEL.get((item or {}).get("status", ""), "غير معروف")


def _request(base, method, path, params=None, body=None, token=""):
    base = clean_base(base)
    if not base:
        raise ApiError("عنوان الباك اند غير مضبوط في الإعدادات")
    headers = {"accept": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    url = base + path
    try:
        if method == "GET":
            response = httpx.get(url, params=params, headers=headers, timeout=TIMEOUT)
        else:
            headers["content-type"] = "application/json; charset=utf-8"
            response = httpx.request(
                method, url, headers=headers, timeout=TIMEOUT,
                content=json.dumps(body, ensure_ascii=False).encode("utf-8")
                if body is not None else b"")
    except httpx.HTTPError:
        raise ApiError("تعذر الوصول إلى الباك اند")
    if response.status_code >= 400:
        detail = ""
        try:
            body = response.json()
        except ValueError:
            body = {}
        if isinstance(body, dict):
            detail = str(body.get("detail") or body.get("error") or "")
        if "capability_not_supported" in detail:
            raise ApiError("المنصة دي مش بتدعم الخاصية دي")
        friendly = {401: "سجّل دخول الأول", 403: "مش مسموح بالعملية دي",
                    404: "العنصر مش موجود", 413: "الملف أكبر من الحد المسموح",
                    415: "نوع الملف مش مدعوم"}
        raise ApiError(friendly.get(response.status_code,
                                    f"الباك اند رفض الطلب ({response.status_code})"))
    try:
        return response.json()
    except ValueError:
        raise ApiError("رد غير مفهوم من الباك اند")


def plugins(base, token=""):
    """حالة كل منصة: status / status_note / text_limit / hashtag_limit / max_media / media_required."""
    data = _request(base, "GET", "/api/v1/plugins", token=token)
    if isinstance(data, dict):
        data = data.get("plugins", [])
    return data if isinstance(data, list) else []


def posts(base, status="", platform="", date_from="", date_to="", token=""):
    params = {}
    if status:
        params["status"] = status
    if platform:
        params["platform"] = platform
    if date_from:
        params["from"] = date_from
    if date_to:
        params["to"] = date_to
    data = _request(base, "GET", "/api/v1/posts", params=params or None, token=token)
    if isinstance(data, dict):
        data = data.get("posts", [])
    return data if isinstance(data, list) else []


def create_post(base, text, media=None, scheduled_for="", platforms=None, token=""):
    body = {"text": text}
    if media:
        body["media"] = list(media)
    if scheduled_for:
        body["scheduled_for"] = scheduled_for
    if platforms:
        body["platforms"] = list(platforms)
    return _request(base, "POST", "/api/v1/posts", body=body, token=token)


def cancel_post(base, post_id, token=""):
    return _request(base, "POST", f"/api/v1/posts/{post_id}/cancel", body={}, token=token)


def calendar(base, date_from, date_to, token=""):
    params = {}
    if date_from:
        params["from"] = date_from
    if date_to:
        params["to"] = date_to
    data = _request(base, "GET", "/api/v1/calendar", params=params or None, token=token)
    if isinstance(data, dict):
        data = data.get("days", [])
    return data if isinstance(data, list) else []


def adaptation_of(result):
    """نسخة كل منصة من نتيجة النشر، مثل «Telegram allows 4096 characters»."""
    out = []
    for item in (result or {}).get("results", []) if isinstance(result, dict) else []:
        note = item.get("adaptation") or item.get("note") or ""
        if note:
            out.append((item.get("platform", ""), note))
    return out


# ---------- جلسة المستخدم: التوكن على الجهاز مش في الكود ----------
SESSION = "api_session.dat"


def session_path():
    from providers import store as key_store
    import os
    return os.path.join(key_store.folder(), SESSION)


def save_session(base, token, email=""):
    """يحفظ التوكن مشفّرًا (DPAPI على ويندوز) مع العنوان والإيميل."""
    from providers import store as key_store
    import json
    import os
    target = session_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    blob = key_store.protect(json.dumps({"base": clean_base(base), "token": token,
                                         "email": email}, ensure_ascii=False))
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(blob)
    return target


def load_session():
    from providers import store as key_store
    import json
    try:
        with open(session_path(), encoding="utf-8") as handle:
            raw = key_store.unprotect(handle.read().strip())
        data = json.loads(raw)
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def clear_session():
    import os
    try:
        os.remove(session_path())
    except OSError:
        pass


def login(base, email, password, register=False):
    """توكن Bearer من /auth/register أو /auth/login."""
    path = "/api/v1/auth/register" if register else "/api/v1/auth/login"
    data = _request(base, "POST", path, body={"email": email, "password": password})
    token = (data or {}).get("access_token") or (data or {}).get("token") or ""
    if not token:
        raise ApiError("الباك اند لم يرجع توكن")
    return token


# ---------- صندوق الوارد ----------
def inbox(base, unread=False, kind="", account_id="", token=""):
    params = {}
    if unread:
        params["unread"] = "true"
    if kind:
        params["kind"] = kind
    if account_id:
        params["account_id"] = account_id
    data = _request(base, "GET", "/api/v1/inbox", params=params or None, token=token)
    return data.get("items", data) if isinstance(data, dict) else data


def inbox_sync(base, token=""):
    return _request(base, "POST", "/api/v1/inbox/sync", body={}, token=token)


def inbox_read(base, item_id, token=""):
    return _request(base, "POST", f"/api/v1/inbox/{item_id}/read", body={}, token=token)


def inbox_classify(base, item_id, token=""):
    return _request(base, "POST", f"/api/v1/inbox/{item_id}/classify", body={}, token=token)


def inbox_reply(base, item_id, text, token=""):
    return _request(base, "POST", f"/api/v1/inbox/{item_id}/reply", body={"text": text},
                    token=token)


def inbox_suggest(base, item_id, token=""):
    return _request(base, "POST", f"/api/v1/inbox/{item_id}/suggest-reply", body={},
                    token=token)


# ---------- الإحصائيات ----------
def stats_sync(base, token=""):
    return _request(base, "POST", "/api/v1/stats/sync", body={}, token=token)


def stats_summary(base, days=30, token=""):
    return _request(base, "GET", "/api/v1/stats/summary", params={"days": days}, token=token)


def stats_posts(base, token=""):
    return _request(base, "GET", "/api/v1/stats/posts", token=token)


def stats_platforms(base, token=""):
    return _request(base, "GET", "/api/v1/stats/platforms", token=token)


def stats_best_times(base, token=""):
    return _request(base, "GET", "/api/v1/stats/best-times", token=token)


def stats_report(base, period="weekly", token=""):
    return _request(base, "GET", "/api/v1/stats/report", params={"period": period},
                    token=token)


def stats_health(base, token=""):
    """{has_data: bool, ...} — الشاشة تقول «لسه مفيش بيانات» بدل صفر مضلل."""
    return _request(base, "GET", "/api/v1/stats/health", token=token)


# ---------- مكتبة الميديا ----------
def media_list(base, token=""):
    data = _request(base, "GET", "/api/v1/media", token=token)
    return data.get("items", data) if isinstance(data, dict) else data


def media_delete(base, media_id, token=""):
    return _request(base, "DELETE", f"/api/v1/media/{media_id}", token=token)


def media_upload(base, path, token=""):
    """يرفع ملفًا خامًا بالـContent-Type الحقيقي."""
    import mimetypes
    import os
    base = clean_base(base)
    if not base:
        raise ApiError("عنوان الباك اند غير مضبوط في الإعدادات")
    try:
        with open(path, "rb") as handle:
            blob = handle.read()
    except OSError:
        raise ApiError("مش قادر أقرا الملف ده")
    kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
    name = os.path.basename(path)
    headers = {"accept": "application/json", "content-type": kind}
    if token:
        headers["authorization"] = "Bearer " + token
    try:
        response = httpx.post(f"{base}/api/v1/media", params={"filename": name},
                              content=blob, headers=headers, timeout=180)
    except httpx.HTTPError:
        raise ApiError("تعذر الوصول إلى الباك اند")
    if response.status_code == 413:
        raise ApiError("الملف أكبر من الحد المسموح")
    if response.status_code == 415:
        raise ApiError("نوع الملف مش مدعوم")
    if response.status_code >= 400:
        raise ApiError(f"الباك اند رفض الملف ({response.status_code})")
    try:
        return response.json()
    except ValueError:
        raise ApiError("رد غير مفهوم من الباك اند")


# ---------- المساعدون ----------
def assistants(base, token=""):
    data = _request(base, "GET", "/api/v1/ai/assistants", token=token)
    return data.get("assistants", data) if isinstance(data, dict) else data


def set_assistant_prompt(base, assistant_id, system, token=""):
    return _request(base, "PUT", f"/api/v1/ai/assistants/{assistant_id}/prompt",
                    body={"system": system}, token=token)


def assistant_run(base, assistant_id, message, context=None, provider="", model="",
                  history=None, token=""):
    body = {"assistant_id": assistant_id, "message": message}
    if context:
        body["context"] = context
    if provider:
        body["provider"] = provider
    if model:
        body["model"] = model
    if history:
        body["history"] = [{"role": m.get("role", "user"), "content": m.get("text", "")}
                           for m in history[-20:] if m.get("text")]
    return _request(base, "POST", "/api/v1/ai/assistant", body=body, token=token)
