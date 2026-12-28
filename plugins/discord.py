from .base import Plugin, PublishError, get_json, post_json


class Discord(Plugin):
    key, name, kind, limit = "discord", "Discord", "api", 2000
    icon, auth = "🎮", "token"
    fields = [("webhook", "رابط الويب هوك للقناة", True)]
    help = "إعدادات القناة > التكاملات > ويب هوك > نسخ الرابط."

    def probe(self, creds):
        url = str((creds or {}).get("webhook") or "")
        if not url.startswith("https://discord.com/api/webhooks/"):
            raise PublishError("رابط الويب هوك غير صحيح")
        body = get_json(url)
        return True, "الويب هوك شغال: " + str(body.get("name") or "قناة")

    def publish(self, creds, text, media=""):
        if not creds["webhook"].startswith("https://discord.com/api/webhooks/"):
            raise PublishError("رابط الويب هوك غير صحيح")
        sep = "&" if "?" in creds["webhook"] else "?"
        resp = post_json(creds["webhook"] + sep + "wait=true", {"content": text})
        try: body = resp.json()
        except ValueError: body = {}
        return {"message": "نُشر على Discord", "postId": str(body.get("id") or ""),
                "permalink": ""}
