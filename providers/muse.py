"""Meta Model API (Muse): متوافق مع OpenAI SDK — https://api.meta.ai/v1

المفتاح Bearer من لوحة Model API (متغير البيئة MODEL_API_KEY عند ميتا).
الأسعار لكل مليون توكن زي ما ميتا ناشرها، وبتتحسب من usage اللي الرد بيرجّعه
فالتكلفة اللي بتظهر في اللوحة رقم حقيقي مش تقدير.
"""
from .base import (IMAGE, TEXT, Media, Model, Provider, ProviderError, api_key, check,
                   http, measure)

API = "https://api.meta.ai/v1"

# (المعرّف، الاسم، سعر الدخل، سعر الكاش، سعر الخرج) لكل مليون توكن
TEXT_MODELS = [
    ("muse-wonder-1.0", "Muse Wonder 1.0 (معاينة، سياق 1M)", 4.00, 0.20, 20.00),
    ("muse-spark-1.3", "Muse Spark 1.3 (سياق 1M)", 1.25, 0.15, 4.25),
    ("muse-spark-1.2", "Muse Spark 1.2 (سياق 1M)", 1.25, 0.15, 4.25),
    ("muse-spark-1.1", "Muse Spark 1.1 (سياق 1M)", 1.25, 0.15, 4.25),
    ("muse-ember-1.1", "Muse Ember 1.1 (سياق 1M)", 0.07, 0.002, 0.35),
    ("muse-ember-1.0", "Muse Ember 1.0 (تحت 200k: 0.10/0.004/0.50 — فوقها 0.30/0.012/1.50)",
     0.10, 0.004, 0.50),
]

MEDIA_MODELS = [
    ("muse-image-2.0", "Muse Image 2.0", IMAGE, 0.01, "0.01 دولار للصورة"),
    ("muse-image-1.0", "Muse Image 1.0", IMAGE, 0.01, "0.01 دولار للصورة"),
]


class Muse(Provider):
    key, name = "muse", "Meta Model API (Muse)"
    site = "dev.meta.ai/products/meta-model-api"
    help = ("مفتاح من لوحة Model API في dev.meta.ai (متغير البيئة عند ميتا: MODEL_API_KEY). "
            "الخدمة متوافقة مع OpenAI SDK: https://api.meta.ai/v1")
    sizes = [("مربع 1024×1024", 1024, 1024), ("أفقي 1344×768", 1344, 768),
             ("ستوري 768×1344", 768, 1344)]

    models = ([Model(mid, label, TEXT, cost=inp, prices={"input": inp, "cached": cached,
                                                         "output": out},
                     note="لكل مليون توكن: دخل %.2f · كاش %.3f · خرج %.2f" % (inp, cached, out))
               for mid, label, inp, cached, out in TEXT_MODELS] +
              [Model(mid, label, IMAGE, cost=cost, note=note)
               for mid, label, _kind, cost, note in MEDIA_MODELS] +
              # باقي قدرات Muse: مسعّرة ومسجّلة، والتنفيذ ليها نقطة تانية عند ميتا
              [Model("muse-video-2.0", "Muse Video 2.0", "video", 0.08,
                     note="0.08 دولار لكل ثانية دخل وخرج — التنفيذ عبر نقطة الفيديو"),
               Model("muse-voice-transcribe-1.0", "Muse Voice Transcribe 1.0", "audio", 0.18,
                     note="3.00 دولار لكل 1000 دقيقة (0.18 للساعة)"),
               Model("muse-realtime-voice-1.0", "Muse Realtime Voice 1.0", "audio", 0.02,
                     note="0.02 دولار للدقيقة"),
               Model("sam-3-1", "SAM 3.1 (تقسيم)", "image", 0.0025,
                     note="2.50 دولار لكل 1000 صورة · 0.20 لكل 1000 فريم")])

    def _headers(self, creds):
        return {"authorization": "Bearer " + api_key(creds.get("key")),
                "content-type": "application/json"}

    def chat(self, creds, system, turns, model=None):
        chosen = model or self.default_model(TEXT)
        payload = {"model": chosen,
                   "messages": [{"role": "system", "content": system}] + [
                       {"role": role, "content": text} for role, text in turns],
                   "max_tokens": 1200}
        response = check(http("POST", f"{API}/chat/completions",
                              headers=self._headers(creds), json=payload), "Muse")
        try:
            body = response.json()
            text = (body["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("رد غير متوقع من Muse")
        if not text:
            raise ProviderError("رد فارغ من Muse")
        self.last = self._cost(chosen, body.get("usage") or {})
        return text

    def generate(self, creds, prompt, size, seed=None, model=None):
        chosen = model or self.default_model(IMAGE)
        payload = {"model": chosen, "prompt": prompt, "n": 1,
                   "size": f"{size[0]}x{size[1]}"}
        response = check(http("POST", f"{API}/images/generations",
                              headers=self._headers(creds), json=payload), "Muse")
        try:
            item = response.json()["data"][0]
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("رد غير متوقع من Muse")
        if item.get("b64_json"):
            import base64
            data = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            data = check(http("GET", item["url"]), "Muse").content
        else:
            raise ProviderError("رد غير متوقع من Muse")
        width, height = measure(data)
        per_image = self.cost_of(chosen) or 0.01
        self.last = {"cost": per_image, "model": chosen, "usage": {"images": 1}}
        return Media(data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg",
                     url=item.get("url", ""), width=width or size[0], height=height or size[1])

    def _cost(self, model_id, usage):
        """التكلفة الحقيقية من usage الرد. muse-ember-1.0 بيسعّر حسب حجم السياق."""
        prices = None
        for item in self.models:
            if item.id == model_id:
                prices = getattr(item, "prices", None)
                break
        prompt = int(usage.get("prompt_tokens") or 0)
        cached = int(usage.get("prompt_tokens_details", {}).get("cached_tokens") or 0) \
            if isinstance(usage.get("prompt_tokens_details"), dict) else 0
        out = int(usage.get("completion_tokens") or 0)
        if not prices:
            return {"cost": None, "model": model_id, "usage": usage}
        if model_id == "muse-ember-1.0" and prompt > 200000:
            prices = {"input": 0.30, "cached": 0.012, "output": 1.50}
        fresh = max(prompt - cached, 0)
        cost = (fresh / 1e6) * prices["input"] + (cached / 1e6) * prices["cached"] \
            + (out / 1e6) * prices["output"]
        return {"cost": round(cost, 6), "model": model_id, "usage": usage}
