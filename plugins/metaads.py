"""Meta Ads: قراءة الحملات والأرقام بس — مفيش أي كتابة أو تعديل إعلان."""
from .base import Plugin, PublishError, get_json

GRAPH = "https://graph.facebook.com/v21.0"


class MetaAds(Plugin):
    key, name = "metaads", "Meta Ads (قراءة)"
    icon, auth, kind, state = "Ⓜ", "token", "read", "ready"
    fields = [("token", "توكن وصول فيه ads_read", True),
              ("account", "معرّف الحساب الإعلاني (act_...)", False)]
    help = ("من developers.facebook.com خُد توكن فيه ads_read، وحط معرّف الحساب "
            "الإعلاني. البلجن ده بيقرا الحملات والنتائج بس — مش بينشر ولا بيعدّل.")

    def publish(self, creds, text, media=""):
        raise PublishError("Meta Ads بلجن قراءة — مفيش نشر منه")

    def read(self, creds):
        """آخر الحملات وأرقامها: الصرف، الوصول، النقرات."""
        account = str((creds or {}).get("account") or "").strip()
        if not account.startswith("act_"):
            account = "act_" + account if account else ""
        if not account:
            raise PublishError("محتاج معرّف الحساب الإعلاني (act_...)")
        body = get_json(f"{GRAPH}/{account}/campaigns",
                        {"fields": "name,status,objective,insights{spend,reach,clicks,impressions}",
                         "limit": 10, "access_token": (creds or {}).get("token")})
        rows = []
        for item in (body.get("data") or []):
            stats = ((item.get("insights") or {}).get("data") or [{}])[0]
            rows.append({"name": item.get("name") or "", "status": item.get("status") or "",
                         "objective": item.get("objective") or "",
                         "spend": stats.get("spend") or "0", "reach": stats.get("reach") or "0",
                         "clicks": stats.get("clicks") or "0"})
        return {"ok": True, "rows": rows, "count": len(rows)}
