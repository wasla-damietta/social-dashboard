"""Pollinations: توليد صورة من وصف نصي. يعمل بمفتاح sk_ وبغيره."""
import random
from urllib.parse import quote

from .base import Media, Provider, ProviderError, check, http_get, measure

KEYED = "https://gen.pollinations.ai/image/{}"
FREE = "https://image.pollinations.ai/prompt/{}"
MODEL = "tongyi-mai/z-image-turbo"   # يقبل 1080×1920 كما هي
FREE_AREA = 768 * 768                # سقف النسخة المجانية بلا مفتاح


def dimensions(data, response, width, height):
    """المقاس الحقيقي من بايتات الصورة، وإلا من ترويسة Pollinations، وإلا المطلوب."""
    real_w, real_h = measure(data)
    if real_w and real_h:
        return real_w, real_h
    try:
        made = response.headers.get("x-image-dimensions", "")
        real_w, real_h = (int(x) for x in made.lower().split("x"))
        return real_w, real_h
    except (ValueError, AttributeError):
        return width, height


class Pollinations(Provider):
    key, name, kind = "pollinations", "Pollinations", "image"
    fields = [("key", "مفتاح Pollinations (sk_...)", True)]
    sizes = [("ستوري 1080×1920", 1080, 1920), ("مربع 1080×1080", 1080, 1080),
             ("أفقي 1920×1080", 1920, 1080)]
    help = ("مفتاح مجاني من enter.pollinations.ai يفتح كل المقاسات وبلا شعار. "
            "بدون مفتاح يولّد أيضاً لكن بحد 768 بكسل ومع شعار Pollinations.")

    def ready(self, creds):
        return True  # المفتاح اختياري: النسخة المجانية تعمل بدونه

    def generate(self, creds, prompt, size, seed=None):
        prompt = (prompt or "").strip()
        if not prompt:
            raise ProviderError("وصف الصورة فارغ")
        width, height = int(size[0]), int(size[1])
        seed = seed or random.randrange(1, 1_000_000)
        params = {"seed": seed, "nologo": "true", "private": "true"}
        headers = {}
        api_key = ((creds or {}).get("key") or "").strip()
        if api_key:
            url = KEYED.format(quote(prompt, safe=""))
            params.update({"model": MODEL, "width": width, "height": height})
            headers["authorization"] = f"Bearer {api_key}"
        else:
            url = FREE.format(quote(prompt, safe=""))
            scale = min(1.0, (FREE_AREA / (width * height)) ** 0.5)
            params.update({"width": max(64, int(width * scale)),
                           "height": max(64, int(height * scale))})
        response = check(http_get(url, params, headers), "Pollinations")
        kind = (response.headers.get("content-type") or "").split(";")[0].strip()
        if not kind.startswith("image/") or not response.content:
            raise ProviderError("رد غير متوقع من Pollinations، حاول مرة أخرى")
        made_w, made_h = dimensions(response.content, response, width, height)
        return Media(response.content, kind, url=str(response.request.url),
                     width=made_w, height=made_h)
