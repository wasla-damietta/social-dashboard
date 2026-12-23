"""OpenAI: نصوص وصور بمفتاح واحد. التكلفة تقريبية وتتغير، راجع موقع المزوّد."""
from .base import (IMAGE, TEXT, Media, Model, Provider, ProviderError, api_key, check,
                   http, measure)

API = "https://api.openai.com/v1"


class OpenAI(Provider):
    key, name = "openai", "OpenAI"
    site = "platform.openai.com"
    models = [Model("gpt-4o-mini", "GPT-4o mini", TEXT, 0.002),
              Model("gpt-4o", "GPT-4o", TEXT, 0.02),
              Model("gpt-image-1", "GPT Image 1", IMAGE, 0.04),
              Model("dall-e-3", "DALL·E 3", IMAGE, 0.04)]
    sizes = [("مربع 1024×1024", 1024, 1024), ("ستوري 1024×1792", 1024, 1792),
             ("أفقي 1792×1024", 1792, 1024)]
    help = "مفتاح من platform.openai.com مع رصيد مدفوع مسبقاً."

    def _headers(self, creds):
        return {"authorization": f"Bearer {api_key(creds.get('key'))}",
                "content-type": "application/json"}

    def chat(self, creds, system, turns, model=None):
        response = check(http("POST", f"{API}/chat/completions", headers=self._headers(creds),
                              json={"model": model or self.default_model(TEXT),
                                    "messages": [{"role": "system", "content": system}] + [
                                        {"role": role, "content": text} for role, text in turns],
                                    "max_tokens": 1200}), "OpenAI")
        try:
            text = (response.json()["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError, TypeError, ValueError):
            text = ""
        if not text:
            raise ProviderError("رد فارغ من OpenAI")
        return text

    def generate(self, creds, prompt, size, seed=None, model=None):
        chosen = model or self.default_model(IMAGE)
        payload = {"model": chosen, "prompt": prompt, "n": 1, "size": f"{size[0]}x{size[1]}"}
        response = check(http("POST", f"{API}/images/generations",
                              headers=self._headers(creds), json=payload), "OpenAI")
        try:
            item = response.json()["data"][0]
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("رد غير متوقع من OpenAI")
        if item.get("b64_json"):
            import base64
            data = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            data = check(http("GET", item["url"]), "OpenAI").content
        else:
            raise ProviderError("رد غير متوقع من OpenAI")
        width, height = measure(data)
        return Media(data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg",
                     url=item.get("url", ""), width=width or size[0], height=height or size[1])
