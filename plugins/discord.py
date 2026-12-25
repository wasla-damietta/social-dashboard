from .base import Plugin, PublishError, post_json


class Discord(Plugin):
    key, name, kind, limit = "discord", "Discord", "api", 2000
    icon, auth = "🎮", "token"
    fields = [("webhook", "رابط الويب هوك للقناة", True)]
    help = "إعدادات القناة > التكاملات > ويب هوك > نسخ الرابط."

    def publish(self, creds, text, media=""):
        if not creds["webhook"].startswith("https://discord.com/api/webhooks/"):
            raise PublishError("رابط الويب هوك غير صحيح")
        post_json(creds["webhook"], {"content": text})
        return "نُشر على Discord"
