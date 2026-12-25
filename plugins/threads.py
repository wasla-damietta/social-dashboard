from .base import Plugin, q


class Threads(Plugin):
    key, name, kind, limit = "threads", "ثريدز", "share", 500
    icon, auth = "@", "share"
    help = "يفتح صفحة النشر والنص جاهز، وتضغط أنت «نشر»."

    def share_url(self, text):
        return "https://www.threads.net/intent/post?text={}".format(q(text))
