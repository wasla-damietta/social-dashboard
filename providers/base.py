"""أساس مزوّدي الذكاء: القدرات والموديلات والتكلفة، بواجهة واحدة لكل مزوّد."""
import json
import re

import httpx

KEY_SHAPE = re.compile(r"[A-Za-z0-9_\-\.\:]{16,}")


def api_key(value):
    """مفتاح نقي للهيدر: لو المستخدم لصق نص فيه عربي أو مسافات، نستخرج المفتاح منه.

    الهيدر في HTTP لازم ASCII، فأي حرف عربي جواه بيرمي UnicodeEncodeError
    (ascii codec). هنا بنصلّح المصدر ونقول للمستخدم السبب بالعربي لو مفيش مفتاح.
    """
    value = (value or "").strip()
    if not value:
        return ""
    if value.isascii() and " " not in value:
        return value
    found = KEY_SHAPE.findall(value)
    if found:
        return max(found, key=len)
    raise ProviderError("المفتاح فيه حروف عربية أو رموز غريبة — انسخ المفتاح من موقع "
                        "المزوّد لوحده والصقه من غير أي كلام معاه", "auth")


def ascii_headers(headers):
    """كل قيمة هيدر لازم ASCII — وإلا الطلب بيفشل بخطأ ترميز غامض."""
    clean = {}
    for name, value in (headers or {}).items():
        text = str(value)
        if not text.isascii():
            raise ProviderError("قيمة غير مسموحة في طلب الشبكة (" + name + ") — "
                                "غالباً المفتاح فيه حروف عربية", "auth")
        clean[name] = text
    return clean


def json_body(payload):
    """جسم الطلب UTF-8 صريح — مش معتمد على أي ترميز افتراضي."""
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")

TEXT, IMAGE, VIDEO = "text", "image", "video"
KIND_NAME = {TEXT: "نص", IMAGE: "صورة", VIDEO: "فيديو"}


class ProviderError(ValueError):
    """فشل طلب. cause: auth مفتاح مرفوض، quota رصيد/حد، net شبكة، error غير ذلك."""

    def __init__(self, message, cause="error"):
        super().__init__(message)
        self.cause = cause

    @property
    def try_next(self):
        """هل يستحق تجربة مزوّد أو مفتاح آخر بعده؟"""
        return self.cause in ("auth", "quota", "net", "error")


class Media:
    """نتيجة توليد وسائط: البايتات ونوعها ومقاسها ورابطها إن وُجد."""

    def __init__(self, data, content_type, url="", width=0, height=0):
        self.data = data
        self.content_type = (content_type or "").split(";")[0].strip()
        self.url = url
        self.width = width
        self.height = height
        self.capped = ""   # تنبيه لو المزوّد صغّر المقاس (نسخة مجانية مثلاً)

    @property
    def extension(self):
        return {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
                "image/gif": ".gif", "video/mp4": ".mp4"}.get(self.content_type, ".bin")


class Model:
    """موديل واحد عند مزوّد: معرّفه ونوعه وتكلفته التقريبية بالدولار للطلب."""

    def __init__(self, id, label="", kind=TEXT, cost=None, note=""):
        self.id = id
        self.label = label or id
        self.kind = kind
        self.cost = cost          # None = غير معروفة
        self.note = note


class Provider:
    key = ""
    name = ""
    models = []           # [Model]
    sizes = []            # [(الاسم، العرض، الارتفاع)] لمزوّدي الصور والفيديو
    help = ""
    site = ""

    def kinds(self):
        return list(dict.fromkeys(m.kind for m in self.models))

    def models_of(self, kind):
        return [m for m in self.models if m.kind == kind]

    def default_model(self, kind):
        found = self.models_of(kind)
        return found[0].id if found else ""

    def model_kind(self, model_id):
        for model in self.models:
            if model.id == model_id:
                return model.kind
        return ""

    def cost_of(self, model_id):
        for model in self.models:
            if model.id == model_id:
                return model.cost
        return None

    def ready(self, keys):
        """keys قائمة مدخلات مفتاح لهذا المزوّد؛ الجاهزية تعني وجود مفتاح واحد سليم."""
        return bool([k for k in (keys or []) if (k.get("key") or "").strip()])

    def generate(self, creds, prompt, size, seed=None, model=None):
        raise ProviderError("توليد الوسائط غير مدعوم عند هذا المزوّد")

    def chat(self, creds, system, turns, model=None):
        raise ProviderError("المحادثة غير مدعومة عند هذا المزوّد")


def http(method, url, **kwargs):
    kwargs.setdefault("timeout", 180)
    payload = kwargs.pop("json", None)
    headers = dict(kwargs.get("headers") or {})
    if payload is not None:
        kwargs["content"] = json_body(payload)
        headers.setdefault("content-type", "application/json; charset=utf-8")
    kwargs["headers"] = ascii_headers(headers)
    try:
        return httpx.request(method, url, **kwargs)
    except httpx.HTTPError:
        raise ProviderError("تعذر الاتصال بالإنترنت", "net")
    except UnicodeError:
        raise ProviderError("الطلب فيه حروف غير مدعومة — غالباً المفتاح فيه عربي", "auth")


def check(response, who="الخدمة"):
    code = response.status_code
    if code in (401, 403):
        raise ProviderError("المفتاح غير صحيح أو غير مسموح له", "auth")
    if code == 402:
        raise ProviderError("نفد الرصيد، حاول بمزوّد آخر", "quota")
    if code == 429:
        raise ProviderError("تجاوزت الحد أو نفد الرصيد، حاول لاحقاً", "quota")
    if code >= 300:
        raise ProviderError(f"رفضت {who} الطلب ({code})", "error")
    return response


def measure(data):
    """مقاس الصورة من بايتاتها (PNG أو JPEG أو WebP)؛ (0، 0) إن لم يُعرف."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and data[12:16] == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1,
                int.from_bytes(data[27:30], "little") + 1)
    if data[:2] == b"\xff\xd8":
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                return (int.from_bytes(data[index + 7:index + 9], "big"),
                        int.from_bytes(data[index + 5:index + 7], "big"))
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                index += 2
                continue
            index += 2 + int.from_bytes(data[index + 2:index + 4], "big")
    return 0, 0
