"""إنستجرام: منشور بصورة عبر Instagram Graph API (خطوتان: حاوية ثم نشر)."""
import time

from .base import Plugin, PublishError, get_json, post_json

GRAPH = "https://graph.facebook.com/v21.0"


class Instagram(Plugin):
    key, name, kind, limit = "instagram", "إنستجرام", "api", 2200
    icon, auth = "◎", "token"
    media = "image"
    fields = [("token", "رمز وصول الحساب", True),
              ("user", "معرّف حساب إنستجرام التجاري", False)]
    help = ("يحتاج حساباً تجارياً مربوطاً بصفحة فيسبوك وتطبيقاً بصلاحية "
            "instagram_content_publish. إنستجرام لا ينشر نصاً وحده: اكتب رابط صورة عامة.")

    def probe(self, creds):
        body = get_json(f"{GRAPH}/me", {"fields": "id,username",
                                       "access_token": (creds or {}).get("token")})
        return True, "التوكن شغال على الحساب: " + str(body.get("username") or body.get("id") or "")

    def publish(self, creds, text, media=""):
        self.check(text)
        if not media:
            raise PublishError("إنستجرام يحتاج رابط صورة عامة (https) مع المنشور")
        token, user = creds["token"], (creds.get("user") or "").strip()
        created = post_json(f"{GRAPH}/{user}/media",
                            {"image_url": media, "caption": text, "access_token": token})
        try:
            container = created.json()["id"]
        except (KeyError, TypeError, ValueError):
            raise PublishError("رد غير متوقع من إنستجرام")
        for _ in range(8):
            status = get_json(f"{GRAPH}/{container}",
                              {"fields": "status_code", "access_token": token})
            if status.get("status_code") == "FINISHED":
                body = post_json(f"{GRAPH}/{user}/media_publish",
                          {"creation_id": container, "access_token": token}).json()
                return {"message": "نُشرت الصورة على إنستجرام",
                        "postId": str(body.get("id") or ""), "permalink": ""}
            if status.get("status_code") == "ERROR":
                raise PublishError("رفض إنستجرام الصورة، جرّب صورة أخرى")
            time.sleep(3)
        raise PublishError("إنستجرام لم يجهّز الصورة في الوقت المتوقع، حاول مرة أخرى")
