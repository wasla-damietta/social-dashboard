"""أساس مزوّدي الوسائط: توليد الصور والفيديو داخل التطبيق."""
import httpx


class ProviderError(ValueError):
    pass


class Media:
    """نتيجة التوليد: البايتات ونوعها، ورابطها العام إن كان للمزوّد رابط."""

    def __init__(self, data, content_type, url="", width=0, height=0):
        self.data = data
        self.content_type = (content_type or "").split(";")[0].strip()
        self.url = url
        self.width = width
        self.height = height

    @property
    def extension(self):
        return {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
                "image/gif": ".gif", "video/mp4": ".mp4"}.get(self.content_type, ".bin")


class Provider:
    key = ""
    name = ""
    kind = "image"        # image أو video
    fields = []           # [(اسم الحقل، وصفه، سري؟)] — كلها اختيارية إلا ما يفرضه المزوّد
    sizes = []            # [(الاسم، العرض، الارتفاع)]
    help = ""

    def ready(self, creds):
        return all((creds or {}).get(f[0]) for f in self.fields)

    def generate(self, creds, prompt, size, seed=None):
        """يولّد ويعيد Media؛ يرفع ProviderError عند الفشل."""
        raise ProviderError("غير مدعوم")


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


def http_get(url, params=None, headers=None, timeout=180):
    try:
        return httpx.get(url, params=params or {}, headers=headers or {}, timeout=timeout)
    except httpx.HTTPError:
        raise ProviderError("تعذر الاتصال بالإنترنت")


def check(response, who="الخدمة"):
    if response.status_code in (401, 403):
        raise ProviderError("المفتاح غير صحيح أو غير مسموح له")
    if response.status_code == 402:
        raise ProviderError("نفد الرصيد أو تجاوزت الحد المجاني، حاول لاحقاً")
    if response.status_code == 429:
        raise ProviderError("تجاوزت الحد، حاول بعد قليل")
    if response.status_code >= 300:
        raise ProviderError(f"رفضت {who} الطلب ({response.status_code})")
    return response
