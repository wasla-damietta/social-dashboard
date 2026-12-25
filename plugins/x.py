from .base import Plugin, q


class X(Plugin):
    key, name, kind, limit = "x", "X", "share", 280
    icon, auth = "✕", "share"
    help = "يفتح صفحة النشر والنص جاهز، وتضغط أنت «نشر»."

    def share_url(self, text):
        return "https://twitter.com/intent/tweet?text={}".format(q(text))
