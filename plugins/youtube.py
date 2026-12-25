"""يوتيوب: الرفع من داخل التطبيق يحتاج موافقة OAuth ورفع ملف فيديو كامل، ولم يُضف بعد."""
from .base import Plugin


class YouTube(Plugin):
    key, name, kind, limit = "youtube", "يوتيوب", "share", 5000
    icon, auth = "▶", "share"
    help = ("يفتح YouTube Studio لرفع الفيديو. رفع الفيديو من داخل التطبيق يحتاج "
            "موافقة OAuth كاملة ورفع الملف، وهو غير مضاف في هذا الإصدار.")

    def share_url(self, text):
        return "https://studio.youtube.com/"
