from .base import Plugin, post_json


class Telegram(Plugin):
    key, name, kind, limit = "telegram", "تيليجرام", "api", 4096
    icon, auth = "✈", "token"
    fields = [("token", "رمز البوت (من @BotFather)", True),
              ("chat", "القناة أو المجموعة مثل @channel", False)]
    help = "أنشئ بوتاً من @BotFather وأضفه مشرفاً في قناتك."

    def publish(self, creds, text, media=""):
        post_json(f"https://api.telegram.org/bot{creds['token']}/sendMessage",
                  {"chat_id": creds["chat"], "text": text})
        return "نُشر على تيليجرام"
