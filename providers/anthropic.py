"""Anthropic Claude: نصوص. التكلفة تقريبية وتتغير، راجع موقع المزوّد."""
from .base import TEXT, Model, Provider, ProviderError, api_key, check, http

API = "https://api.anthropic.com/v1/messages"
VERSION = "2023-06-01"


class Anthropic(Provider):
    key, name = "anthropic", "Anthropic Claude"
    site = "console.anthropic.com/settings/keys"
    models = [Model("claude-haiku-5-5", "Claude Haiku", TEXT, 0.004),
              Model("claude-sonnet-5", "Claude Sonnet", TEXT, 0.02)]
    help = "مفتاح من console.anthropic.com مع رصيد صغير. كل طلب يخصم من رصيدك."

    def chat(self, creds, system, turns, model=None):
        response = check(http("POST", API, headers={
            "x-api-key": api_key(creds.get("key")), "anthropic-version": VERSION,
            "content-type": "application/json"},
            json={"model": model or self.default_model(TEXT), "max_tokens": 1200,
                  "system": system,
                  "messages": [{"role": role, "content": text} for role, text in turns]}),
            "Claude")
        try:
            text = "".join(part.get("text", "") for part in response.json().get("content", [])
                           if part.get("type") == "text").strip()
        except (KeyError, TypeError, ValueError):
            text = ""
        if not text:
            raise ProviderError("رد فارغ من Claude")
        return text
