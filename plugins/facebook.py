"""فيسبوك: نشر نص أو صورة على صفحة عبر Graph API."""
from .base import Plugin, get_json, post_json

GRAPH = "https://graph.facebook.com/v21.0"


class Facebook(Plugin):
    key, name, kind, limit = "facebook", "فيسبوك (صفحة)", "api", 63206
    icon, auth = "f", "token"
    media = "image"
    fields = [("token", "رمز وصول الصفحة", True),
              ("page", "معرّف الصفحة (Page ID)", False)]
    help = ("من developers.facebook.com أنشئ تطبيقاً، ثم خُذ رمز وصول الصفحة بصلاحية "
            "pages_manage_posts وضع معرّف الصفحة هنا.")

    def probe(self, creds):
        body = get_json(f"{GRAPH}/me", {"fields": "id,name",
                                       "access_token": (creds or {}).get("token")})
        name = body.get("name") or body.get("id") or ""
        return True, "التوكن شغال على الصفحة: " + str(name)

    def publish(self, creds, text, media=""):
        self.check(text)
        token, page = creds["token"], (creds.get("page") or "").strip()
        if media:
            body = post_json(f"{GRAPH}/{page}/photos",
                      {"url": media, "caption": text, "access_token": token}).json()
            post_id = str(body.get("post_id") or body.get("id") or "")
            return {"message": "نُشرت الصورة على صفحة فيسبوك", "postId": post_id,
                    "permalink": ("https://www.facebook.com/" + post_id) if post_id else ""}
        body = post_json(f"{GRAPH}/{page}/feed", {"message": text, "access_token": token}).json()
        post_id = str(body.get("id") or "")
        return {"message": "نُشر على صفحة فيسبوك", "postId": post_id,
                "permalink": ("https://www.facebook.com/" + post_id) if post_id else ""}
