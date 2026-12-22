from .base import Plugin, q


class Reddit(Plugin):
    key, name, kind, limit = "reddit", "ريديت", "share", 0
    help = "يفتح صفحة النشر والنص جاهز، وتضغط أنت «نشر»."

    def share_url(self, text):
        return "https://www.reddit.com/submit?selftext=true&text={}".format(q(text))
