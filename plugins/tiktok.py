"""تيك توك: نشر فيديو برابط عام عبر Content Posting API."""
from .base import Plugin, PublishError, post_json

API = "https://open.tiktokapis.com/v2"


class TikTok(Plugin):
    key, name, kind, limit = "tiktok", "تيك توك", "api", 2200
    icon, auth = "♪", "token"
    media = "video"
    fields = [("token", "رمز وصول TikTok (OAuth)", True)]
    help = ("تيك توك ينشر فيديو فقط: ضع رابط فيديو عاماً (mp4) في خانة الوسائط. "
            "يحتاج تطبيقاً معتمداً من TikTok، وغير المعتمد يُنشر له كمسودة خاصة.")

    def publish(self, creds, text, media=""):
        self.check(text)
        if not media:
            raise PublishError("تيك توك يحتاج رابط فيديو عاماً (mp4)")
        sent = post_json(f"{API}/post/publish/video/init/",
                         {"post_info": {"title": text, "privacy_level": "SELF_ONLY"},
                          "source_info": {"source": "PULL_FROM_URL", "video_url": media}},
                         {"authorization": f"Bearer {creds['token']}"})
        try:
            publish_id = sent.json()["data"]["publish_id"]
        except (KeyError, TypeError, ValueError):
            raise PublishError("رد غير متوقع من تيك توك")
        return f"أُرسل الفيديو إلى تيك توك ({publish_id})، وقد يظهر بعد المراجعة"
