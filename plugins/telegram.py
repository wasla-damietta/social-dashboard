from .base import Plugin, get_json, post_json


class Telegram(Plugin):
    key, name, kind, limit = "telegram", "تيليجرام", "api", 4096
    icon, auth = "✈", "token"
    fields = [("token", "رمز البوت (من @BotFather)", True),
              ("chat", "القناة أو المجموعة مثل @channel", False)]
    help = "أنشئ بوتاً من @BotFather وأضفه مشرفاً في قناتك."

    def probe(self, creds):
        body = get_json(f"https://api.telegram.org/bot{(creds or {}).get('token')}/getMe")
        user = (body.get("result") or {}).get("username") or ""
        return True, "البوت شغال: @" + str(user)

    def publish(self, creds, text, media=""):
        body = post_json(f"https://api.telegram.org/bot{creds['token']}/sendMessage",
                  {"chat_id": creds["chat"], "text": text}).json()
        msg = body.get("result") or {}
        chat = str(creds.get("chat") or "").lstrip("@")
        mid = msg.get("message_id") or ""
        link = f"https://t.me/{chat}/{mid}" if chat and mid and not chat.lstrip("-").isdigit() else ""
        return {"message": "نُشر على تيليجرام", "postId": str(mid), "permalink": link}
