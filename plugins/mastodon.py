from .base import Plugin, PublishError, get_json, post_json


class Mastodon(Plugin):
    key, name, kind, limit = "mastodon", "Mastodon", "api", 500
    icon, auth = "🐘", "token"
    fields = [("instance", "السيرفر مثل mastodon.social", False),
              ("token", "رمز الوصول (من الإعدادات > التطوير)", True)]
    help = "أنشئ تطبيقاً من إعدادات التطوير في حسابك بصلاحية write:statuses."

    def probe(self, creds):
        host = str((creds or {}).get("instance") or "").replace("https://", "").replace("http://", "").strip("/")
        if not host or "/" in host:
            raise PublishError("اسم السيرفر غير صحيح")
        body = get_json(f"https://{host}/api/v1/accounts/verify_credentials",
                        {"access_token": (creds or {}).get("token")})
        return True, "الحساب شغال: @" + str(body.get("username") or "")

    def publish(self, creds, text, media=""):
        host = creds["instance"].replace("https://", "").replace("http://", "").strip("/")
        if not host or "/" in host:
            raise PublishError("اسم السيرفر غير صحيح")
        body = post_json(f"https://{host}/api/v1/statuses", {"status": text},
                  {"authorization": f"Bearer {creds['token']}"}).json()
        return {"message": "نُشر على Mastodon", "postId": str(body.get("id") or ""),
                "permalink": str(body.get("url") or "")}
