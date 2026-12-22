from .base import Plugin, q


class WhatsApp(Plugin):
    key, name, kind, limit = "whatsapp", "واتساب", "share", 0
    help = "يفتح صفحة النشر والنص جاهز، وتضغط أنت «نشر»."

    def share_url(self, text):
        return "https://wa.me/?text={}".format(q(text))
