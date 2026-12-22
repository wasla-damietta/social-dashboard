"""طبقة الاتصال بباك اند SOCIALVERSE.

العنوان (base URL) يتحفظ في إعدادات التطبيق، فاضي افتراضيًا — مفيش عنوان ولا
مفتاح مدفون في الكود. كل دالة هنا بترجع بيانات الباك اند كما هي أو ترفع ApiError
برسالة عربية قصيرة.
"""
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
            response = httpx.request(method, url, json=body, headers=headers,
                                     timeout=TIMEOUT)
    except httpx.HTTPError:
        raise ApiError("تعذر الوصول إلى الباك اند")
    if response.status_code >= 400:
        raise ApiError(f"الباك اند رفض الطلب ({response.status_code})")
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
