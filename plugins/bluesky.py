from datetime import datetime, timezone

from .base import Plugin, PublishError, post_json

HOST = "https://bsky.social/xrpc"


class Bluesky(Plugin):
    key, name, kind, limit = "bluesky", "Bluesky", "api", 300
    icon, auth = "✈", "token"
    fields = [("handle", "اسم الحساب مثل name.bsky.social", False),
              ("password", "كلمة مرور تطبيق (App Password) وليست كلمة مرورك", True)]
    help = "أنشئ App Password من إعدادات الحساب > الخصوصية والأمان."

    def probe(self, creds):
        session = post_json(f"{HOST}/com.atproto.server.createSession",
                            {"identifier": (creds or {}).get("handle"),
                             "password": (creds or {}).get("password")}).json()
        return True, "الحساب شغال: " + str(session.get("handle") or session.get("did") or "")

    def publish(self, creds, text, media=""):
        session = post_json(f"{HOST}/com.atproto.server.createSession",
                            {"identifier": creds["handle"], "password": creds["password"]}).json()
        token, did = session.get("accessJwt"), session.get("did")
        if not token or not did:
            raise PublishError("رد غير متوقع من Bluesky")
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        created = post_json(f"{HOST}/com.atproto.repo.createRecord", {
            "repo": did, "collection": "app.bsky.feed.post",
            "record": {"$type": "app.bsky.feed.post", "text": text, "createdAt": now}},
            {"authorization": f"Bearer {token}"}).json()
        uri = str(created.get("uri") or "")
        rkey = uri.rsplit("/", 1)[-1] if uri else ""
        link = f"https://bsky.app/profile/{creds['handle']}/post/{rkey}" if rkey else ""
        return {"message": "نُشر على Bluesky", "postId": uri, "permalink": link}
