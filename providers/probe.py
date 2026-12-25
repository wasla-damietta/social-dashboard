"""اختبار مفتاح مزوّد بنداء حقيقي مجاني — من غير ما نصرف رصيد.

كل مزوّد هنا ليه نقطة نهاية مجانية بترجّع قائمة موديلات أو 401 لو المفتاح غلط.
اللي مش موجود هنا، شاشته بتقول بصراحة إن الاختبار لسه مش متاح له.
"""
from .base import ProviderError, http

ANTHROPIC_VERSION = "2023-06-01"


def _get(url, headers):
    return http("GET", url, headers=headers)


GEMINI_NEEDED = ["gemini-3.1-flash-lite-image", "gemini-3.8-flash-lite-tts",
                 "gemini-flash-latest"]


def gemini(creds):
    """بيرجّع عدد الموديلات، وبعدها بيتأكد إن موديلات الصور والصوت اللي الكود بيستخدمها موجودة."""
    response = _get("https://generativelanguage.googleapis.com/v1beta/models",
                    {"x-goog-api-key": creds.get("key") or ""})
    ok, message = _count(response, "موديل", "Gemini")
    if not ok:
        return ok, message
    try:
        names = {item.get("name", "").split("/")[-1] for item in (response.json().get("models") or [])}
    except (ValueError, AttributeError):
        return ok, message
    found = [name for name in GEMINI_NEEDED if name in names]
    missing = [name for name in GEMINI_NEEDED if name not in names]
    extra = " · موديلات الكود موجودة: " + str(len(found)) + "/" + str(len(GEMINI_NEEDED))
    if missing:
        extra += " (الناقص: " + " · ".join(missing) + ")"
    return ok, message + extra


def openai(creds):
    response = _get("https://api.openai.com/v1/models",
                    {"authorization": "Bearer " + (creds.get("key") or "")})
    return _count(response, "موديل", "OpenAI")


def anthropic(creds):
    response = _get("https://api.anthropic.com/v1/models",
                    {"x-api-key": creds.get("key") or "",
                     "anthropic-version": ANTHROPIC_VERSION})
    return _count(response, "موديل", "Anthropic")


def pollinations(creds):
    headers = {}
    if (creds.get("key") or "").strip():
        headers["authorization"] = "Bearer " + creds["key"].strip()
    response = _get("https://image.pollinations.ai/models", headers)
    if response.status_code >= 300:
        return (False, "Pollinations ردّت %s — المفتاح مرفوض" % response.status_code)
    return (True, "الاتصال شغال" + (" والمفتاح مقبول" if headers else " — بلا مفتاح"))


def _openai_compatible(url, who):
    """مزوّد متوافق مع OpenAI: قائمة الموديلات بترجّع 200 لو المفتاح سليم، 401 لو غلط."""
    def test(creds):
        response = _get(url, {"authorization": "Bearer " + (creds.get("key") or "")})
        return _count(response, "موديل", who)
    return test


def _count(response, word, who):
    code = response.status_code
    if code in (401, 403):
        return (False, "المفتاح غلط أو مرفوض (%s)" % code)
    if code == 429:
        return (False, "المفتاح شغال بس الحد اليومي اتعدّى (429)")
    if code >= 300:
        return (False, "%s ردّت %s" % (who, code))
    try:
        items = response.json().get("data") or response.json().get("models") or []
        count = len(items)
    except (ValueError, AttributeError):
        count = 0
    if count:
        return (True, "المفتاح شغال — %s %s متاح" % (count, word))
    return (True, "المفتاح شغال")


LAST = {}

TESTS = {"gemini": gemini, "openai": openai, "anthropic": anthropic,
         "pollinations": pollinations,
         "groq": _openai_compatible("https://api.groq.com/openai/v1/models", "Groq"),
         "mistral": _openai_compatible("https://api.mistral.ai/v1/models", "Mistral"),
         "deepseek": _openai_compatible("https://api.deepseek.com/models", "DeepSeek"),
         "openrouter": _openai_compatible("https://openrouter.ai/api/v1/models", "OpenRouter")}


def run(provider_key, creds):
    """(نجح؟، رسالة عربية) — ما بترميش استثناء أبداً."""
    test = TESTS.get(provider_key)
    if not test:
        return (False, "الاختبار الآلي لسه مش متاح للمزوّد ده")
    try:
        result = test(creds)
    except ProviderError as error:
        result = (False, str(error))
    except Exception as error:  # noqa: BLE001 - أي عطل بيتقال بالحرف
        result = (False, str(error) or type(error).__name__)
    LAST[provider_key] = result
    return result


def supported(provider_key):
    return provider_key in TESTS
