"""Pollinations: صور من نص. يعمل بمفتاح sk_ وبغيره."""
import random
from urllib.parse import quote

from .base import IMAGE, VIDEO, Media, Model, Provider, ProviderError, api_key, check, http, measure

KEYED = "https://gen.pollinations.ai/image/{}"
VIDEO_URL = "https://gen.pollinations.ai/video/{}"
FREE = "https://image.pollinations.ai/prompt/{}"
FREE_AREA = 768 * 768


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
    key, name = "pollinations", "Pollinations"
    site = "enter.pollinations.ai"
    models = [Model("tongyi-mai/z-image-turbo", "Z-Image Turbo", IMAGE, 0.0,
                    "مجاني بدون مفتاح بحد 768 بكسل ومع شعار"),
              Model("black-forest-labs/flux.1-schnell", "FLUX schnell", IMAGE, 0.0,
                    "سريع، ينزل بالمقاس تلقائياً"),
              Model("google/veo-3.1-fast", "Veo 3.1 Fast", VIDEO, None,
                    "فيديو قصير — يحتاج مفتاح ورصيد"),
              Model("bytedance/seedance-2.0-fast", "Seedance 2 Fast", VIDEO, None,
                    "فيديو قصير — يحتاج مفتاح ورصيد"),
              Model("alibaba/wan-2.2-fast", "Wan 2.2 Fast", VIDEO, None,
                    "فيديو قصير — يحتاج مفتاح ورصيد")]
    sizes = [("ستوري 1080×1920", 1080, 1920), ("مربع 1080×1080", 1080, 1080),
             ("أفقي 1920×1080", 1920, 1080)]
    help = ("مفتاح مجاني من enter.pollinations.ai يفتح كل المقاسات وبلا شعار. "
            "بدون مفتاح يولّد أيضاً لكن بحد 768 بكسل ومع شعار Pollinations.")

    def ready(self, keys):
        return True  # المفتاح اختياري

    def video(self, creds, prompt, size, model, duration=4):
        """فيديو من نص. Pollinations بيطلب مفتاح sk_ للفيديو (بخلاف الصور)."""
        prompt = (prompt or "").strip()
        if not prompt:
            raise ProviderError("وصف الفيديو فارغ")
        api_key_value = api_key((creds or {}).get("key"))
        if not api_key_value:
            raise ProviderError("توليد الفيديو محتاج مفتاح Pollinations — الصور بتشتغل من غير "
                                "مفتاح، الفيديو لأ", "auth")
        width, height = int(size[0]), int(size[1])
        params = {"model": model, "width": width, "height": height,
                  "duration": max(1, int(duration or 4)), "nologo": "true"}
        headers = {"authorization": f"Bearer {api_key_value}"}
        url = VIDEO_URL.format(quote(prompt, safe=""))
        response = check(http("GET", url, params=params, headers=headers), "Pollinations")
        kind = (response.headers.get("content-type") or "").split(";")[0].strip()
        if not kind.startswith("video/") or not response.content:
            raise ProviderError("رد غير متوقع من Pollinations للفيديو، جرّب موديل تاني")
        return Media(response.content, kind, url=str(response.request.url),
                     width=width, height=height)

    def generate(self, creds, prompt, size, seed=None, model=None, duration=None):
        model = model or self.default_model(IMAGE)
        if self.model_kind(model) == VIDEO:
            return self.video(creds, prompt, size, model, duration)
        prompt = (prompt or "").strip()
        if not prompt:
            raise ProviderError("وصف الصورة فارغ")
        width, height = int(size[0]), int(size[1])
        seed = seed or random.randrange(1, 1_000_000)
        params = {"seed": seed, "nologo": "true", "private": "true"}
        headers = {}
        api_key_value = api_key((creds or {}).get("key"))
        if api_key_value:
            url = KEYED.format(quote(prompt, safe=""))
            params.update({"model": model or self.default_model(IMAGE),
                           "width": width, "height": height})
            headers["authorization"] = f"Bearer {api_key_value}"
        else:
            url = FREE.format(quote(prompt, safe=""))
            scale = min(1.0, (FREE_AREA / (width * height)) ** 0.5)
            params.update({"width": max(64, int(width * scale)),
                           "height": max(64, int(height * scale))})
        response = check(http("GET", url, params=params, headers=headers), "Pollinations")
        kind = (response.headers.get("content-type") or "").split(";")[0].strip()
        if not kind.startswith("image/") or not response.content:
            raise ProviderError("رد غير متوقع من Pollinations، حاول مرة أخرى")
        made_w, made_h = dimensions(response.content, response, width, height)
        media = Media(response.content, kind, url=str(response.request.url),
                      width=made_w, height=made_h)
        if not api_key_value:
            media.capped = f"بدون مفتاح: النسخة المجانية بحد 768 بكسل، فالمقاس الحقيقي {made_w}×{made_h}"
        return media
