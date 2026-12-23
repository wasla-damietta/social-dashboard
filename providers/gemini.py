"""Google Gemini: نصوص. التكلفة تقريبية وتتغير، راجع موقع المزوّد."""
from .base import TEXT, Model, Provider, ProviderError, api_key, check, http

API = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


class Gemini(Provider):
    key, name = "gemini", "Google Gemini"
    site = "aistudio.google.com/apikey"
    models = [Model("gemini-flash-latest", "Gemini Flash (أحدث إصدار)", TEXT, 0.0,
                    "خطة مجانية محدودة"),
              Model("gemini-2.0-flash", "Gemini 2.0 Flash", TEXT, 0.001)]
    help = "مفتاح مجاني من Google AI Studio. في الخطة المجانية قد تستخدم Google المحتوى لتحسين خدماتها."

    def chat(self, creds, system, turns, model=None):
        response = check(http("POST", API.format(model or self.default_model(TEXT)),
                              headers={"x-goog-api-key": api_key(creds.get("key")),
                                       "content-type": "application/json"},
                              json={"systemInstruction": {"parts": [{"text": system}]},
                                    "contents": [
                                        {"role": "model" if role == "assistant" else "user",
                                         "parts": [{"text": text}]} for role, text in turns],
                                    "generationConfig": {"maxOutputTokens": 1200}}), "Gemini")
        try:
            parts = (response.json()["candidates"][0]["content"]["parts"]) or []
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError, ValueError):
            text = ""
        if not text:
            raise ProviderError("رد فارغ أو محجوب من Gemini. جرّب صياغة أخرى")
        return text
