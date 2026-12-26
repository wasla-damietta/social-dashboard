"""أساس إضافات النشر: لكل منصة ملف مستقل يرث Plugin."""
from urllib.parse import quote

import httpx


class PublishError(ValueError):
    pass


class Plugin:
    """عقد موحّد لكل منصة: تعريف + ربط + فحص صلاحية + نشر (أو قراءة)."""
    key = ""
    name = ""
    icon = "◆"            # أيقونة نصية بسيطة (مفيش ملفات صور)
    kind = "api"          # api: نشر مباشر بإعداد منك، share: يفتح صفحة النشر، read: قراءة بس
    auth = "token"        # token: رمز/مفتاح، oauth: موافقة، share: مفيش ربط
    state = "ready"       # ready: شغال، wip: قيد التنفيذ (مفيش زرار بيدوس ومبيعملش حاجة)
    media = ""            # "" نص فقط، image يحتاج رابط صورة، video يحتاج رابط فيديو
    fields = []           # [(اسم الحقل، وصفه، سري؟)]
    limit = 0             # الحد الأقصى للحروف، 0 = غير معروف
    help = ""

    @property
    def mode_label(self):
        return {"api": "نشر مباشر", "share": "فتح صفحة النشر",
                "read": "قراءة أرقام"}.get(self.kind, self.kind)

    def probe(self, creds):
        """فحص حقيقي عند المنصة نفسها. بيرجع (تمام؟، رسالة). الافتراضي: مفيش فحص."""
        return None

    def check_permission(self, creds):
        """فحص الصلاحية: بيرجع (تمام؟، رسالة). الافتراضي: البيانات مكمّلة."""
        if self.kind == "share":
            return True, "بيفتح صفحة المنصة — مفيش بيانات مطلوبة"
        missing = [label for name, label, _secret in self.fields
                   if not str((creds or {}).get(name) or "").strip()]
        if missing:
            return False, "محتاج: " + " · ".join(missing)
        try:
            probed = self.probe(creds)
        except PublishError as error:
            return False, str(error)
        except Exception as error:  # noqa: BLE001 - الفحص مش حرج
            return False, "الفحص فشل: " + str(error)[:120]
        if probed:
            return probed
        return True, "البيانات مكمّلة"


    def ready(self, creds):
        return self.kind == "share" or all((creds or {}).get(f[0]) for f in self.fields)

    def check(self, text):
        if not text.strip():
            raise PublishError("النص فارغ")
        if self.limit and len(text) > self.limit:
            raise PublishError(f"النص أطول من الحد ({len(text)} من {self.limit} حرفاً)")

    def publish(self, creds, text, media=""):
        """ينشر ويعيد جملة نجاح؛ يرفع PublishError عند الفشل. media رابط صورة أو فيديو عام."""
        raise PublishError("غير مدعوم")

    def share_url(self, text):
        raise PublishError("غير مدعوم")


def post_json(url, payload, headers=None):
    try:
        response = httpx.post(url, json=payload, headers=headers or {}, timeout=30)
    except httpx.HTTPError:
        raise PublishError("تعذر الاتصال بالإنترنت")
    if response.status_code in (401, 403):
        raise PublishError("المفتاح أو الرمز غير صحيح أو غير مسموح له")
    if response.status_code == 429:
        raise PublishError("تجاوزت الحد، حاول لاحقاً")
    if response.status_code >= 300:
        raise PublishError(f"رفضت المنصة الطلب ({response.status_code})")
    return response


def get_json(url, params=None, headers=None):
    try:
        response = httpx.get(url, params=params or {}, headers=headers or {}, timeout=30)
    except httpx.HTTPError:
        raise PublishError("تعذر الاتصال بالإنترنت")
    if response.status_code in (401, 403):
        raise PublishError("المفتاح أو الرمز غير صحيح أو غير مسموح له")
    if response.status_code == 429:
        raise PublishError("تجاوزت الحد، حاول لاحقاً")
    if response.status_code >= 300:
        raise PublishError(f"رفضت المنصة الطلب ({response.status_code})")
    try:
        return response.json()
    except ValueError:
        raise PublishError("رد غير متوقع من المنصة")


def q(text):
    return quote(text, safe="")
