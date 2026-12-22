"""عميل HTTP صغير لباك اند سوشيالفيرس.

التطبيق يبقى فاضياً: لا حسابات ولا مفاتيح جوّاه. كل ما يعرفه هو عنوان
الباك اند (ومفتاح اختياري)، وكل حساب أو رمز يُربط ويُحفظ في الباك اند.
"""
from __future__ import annotations

import httpx

DEFAULT_URL = "http://127.0.0.1:8000"


class SocialVerseError(ValueError):
    """خطأ من الباك اند أو من الشبكة، برسالة عربية جاهزة للعرض."""

    def __init__(self, message, code=""):
        super().__init__(message)
        self.message = message
        self.code = code


class SocialVerseClient:
    def __init__(self, base_url=DEFAULT_URL, api_key="", timeout=25.0, transport=None):
        self.base_url = (base_url or DEFAULT_URL).strip().rstrip("/")
        self.api_key = (api_key or "").strip()
        self.timeout = timeout
        self._transport = transport

    def _headers(self):
        return {"X-API-Key": self.api_key} if self.api_key else {}

    def _error(self, response):
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, dict):
            return detail.get("message") or "رفض الباك اند الطلب", detail.get("code", "")
        if isinstance(detail, list) and detail:
            first = detail[0]
            if isinstance(first, dict):
                return first.get("msg") or "طلب غير صالح", "invalid_request"
        if response.status_code == 401:
            return "مفتاح الوصول غير صحيح أو ناقص", "unauthorized"
        return f"رفض الباك اند الطلب ({response.status_code})", f"http_{response.status_code}"

    def _request(self, method, path, payload=None):
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(transport=self._transport, timeout=self.timeout) as client:
                response = client.request(method, url, json=payload, headers=self._headers())
        except httpx.HTTPError:
            raise SocialVerseError(
                f"تعذر الاتصال بالباك اند على {self.base_url}. شغّله أولاً ثم أعد المحاولة.",
                "offline",
            )
        if response.status_code >= 400:
            message, code = self._error(response)
            raise SocialVerseError(message, code)
        if response.status_code == 204 or not response.content:
            return {}
        try:
            return response.json()
        except ValueError:
            raise SocialVerseError("رد غير مفهوم من الباك اند", "bad_response")

    # --- قراءة -------------------------------------------------------------
    def health(self):
        return self._request("GET", "/health")

    def plugins(self):
        return self._request("GET", "/api/v1/plugins")

    def accounts(self):
        return self._request("GET", "/api/v1/accounts")

    def posts(self, limit=20):
        return self._request("GET", f"/api/v1/posts?limit={int(limit)}")

    # --- إضافات ------------------------------------------------------------
    def set_enabled(self, plugin_id, enabled):
        return self._request(
            "PUT", f"/api/v1/plugins/{plugin_id}/enabled", {"enabled": bool(enabled)}
        )

    def connect_start(self, plugin_id):
        return self._request("POST", f"/api/v1/plugins/{plugin_id}/connect/start")

    def connect(self, plugin_id, fields):
        return self._request(
            "POST", f"/api/v1/plugins/{plugin_id}/connect", {"fields": dict(fields)}
        )

    def disconnect(self, account_id):
        return self._request("DELETE", f"/api/v1/accounts/{account_id}")

    # --- النشر -------------------------------------------------------------
    def create_post(self, body, account_ids, title=None):
        payload = {"body": body, "account_ids": list(account_ids)}
        if title:
            payload["title"] = title
        return self._request("POST", "/api/v1/posts", payload)

    def publish(self, post_id, account_ids=None):
        payload = {"account_ids": list(account_ids)} if account_ids else {}
        return self._request("POST", f"/api/v1/posts/{post_id}/publish", payload)
