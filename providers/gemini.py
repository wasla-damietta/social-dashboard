"""Google Gemini: نصوص. التكلفة تقريبية وتتغير، راجع موقع المزوّد."""
import base64

import io as _io
import wave

from . import quota
from .base import AUDIO, IMAGE, TEXT, Media, Model, Provider, ProviderError, api_key, check, http

API = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"

# المقاسات المطلوبة → نسبة الصورة اللي Gemini بيقبلها
RATIOS = [(1, 1, "1:1"), (3, 4, "3:4"), (4, 3, "4:3"), (9, 16, "9:16"), (16, 9, "16:9")]


def ratio_for(width, height):
    """أقرب نسبة مقبولة للمقاس المطلوب."""
    if not width or not height:
        return "1:1"
    wanted = width / float(height)
    best = min(RATIOS, key=lambda item: abs(item[0] / float(item[1]) - wanted))
    return best[2]


def _checked(kind, response):
    """check() + عدّاد الحصة: نجاح يزوّد العدّاد، و429 يتسجّل كحد مقيس."""
    try:
        result = check(response, "Gemini")
    except ProviderError as error:
        if error.cause == "quota":
            quota.record_quota_hit(kind)
        raise
    quota.record(kind)
    return result


class Gemini(Provider):
    key, name = "gemini", "Google Gemini"
    site = "aistudio.google.com/apikey"
    priority = 1   # الافتراضي للنص والصور لما المفتاح موجود (وبديله Pollinations)
    models = [Model("gemini-flash-latest", "Gemini Flash (أحدث إصدار)", TEXT, 0.0,
                    "خطة مجانية محدودة"),
              Model("gemini-2.0-flash", "Gemini 2.0 Flash", TEXT, 0.001),
              Model("gemini-2.5-flash-image", "Gemini 2.5 Flash Image", IMAGE, 0.0,
                    "صور من نفس مفتاح Gemini — بيفهم الوصف العربي"),
              Model("gemini-2.5-flash-preview-tts", "Gemini 2.5 Flash TTS", AUDIO, 0.0,
                    "كلام منطوق من نفس مفتاح Gemini — أصوات متعددة")]
    help = "مفتاح مجاني من Google AI Studio. في الخطة المجانية قد تستخدم Google المحتوى لتحسين خدماتها."

    def chat(self, creds, system, turns, model=None):
        response = _checked("text", http("POST", API.format(model or self.default_model(TEXT)),
                              headers={"x-goog-api-key": api_key(creds.get("key")),
                                       "content-type": "application/json"},
                              json={"systemInstruction": {"parts": [{"text": system}]},
                                    "contents": [
                                        {"role": "model" if role == "assistant" else "user",
                                         "parts": [{"text": text}]} for role, text in turns],
                                    "generationConfig": {"maxOutputTokens": 1200}}))
        try:
            parts = (response.json()["candidates"][0]["content"]["parts"]) or []
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError, ValueError):
            text = ""
        if not text:
            raise ProviderError("رد فارغ أو محجوب من Gemini. جرّب صياغة أخرى")
        return text

    def generate(self, creds, prompt, size, seed=None, model=None, duration=None):
        """توليد صورة من نفس مفتاح Gemini (gemini-2.5-flash-image)."""
        width, height = (size or (0, 0))[0], (size or (0, 0))[1]
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseModalities": ["IMAGE"],
                                     "imageConfig": {"aspectRatio": ratio_for(width, height)}}}
        response = _checked("image", http("POST", API.format(model or "gemini-2.5-flash-image"),
                                          headers={"x-goog-api-key": api_key(creds.get("key")),
                                                   "content-type": "application/json"},
                                          json=body))
        try:
            parts = (response.json()["candidates"][0]["content"]["parts"]) or []
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("Gemini رجّع رد غير مفهوم للصورة — جرّب وصف تاني")
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = inline.get("data") or ""
            if not data:
                continue
            try:
                raw = base64.b64decode(data)
            except (ValueError, TypeError):
                continue
            if raw:
                return Media(raw, inline.get("mimeType") or inline.get("mime_type") or "image/png")
        blocked = (response.json().get("promptFeedback") or {}).get("blockReason") or ""
        if blocked:
            raise ProviderError("Gemini رفض الوصف (%s) — جرّب وصف أقل حدة" % blocked)
        raise ProviderError("Gemini مجابش صورة في الرد — جرّب وصف تاني أو Pollinations")

    def speak(self, creds, text, voice=None, model=None):
        """كلام منطوق من نفس مفتاح Gemini — بيرجع WAV جاهز."""
        body = {"contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {
                                         "prebuiltVoiceConfig": {"voiceName": voice or "Kore"}}}}}
        response = _checked("audio", http("POST", API.format(model or "gemini-2.5-flash-preview-tts"),
                                          headers={"x-goog-api-key": api_key(creds.get("key")),
                                                   "content-type": "application/json"},
                                          json=body))
        try:
            parts = (response.json()["candidates"][0]["content"]["parts"]) or []
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("Gemini رجّع رد غير مفهوم للصوت — جرّب نص أقصر")
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = inline.get("data") or ""
            if not data:
                continue
            try:
                pcm = base64.b64decode(data)
            except (ValueError, TypeError):
                continue
            if not pcm:
                continue
            rate = 24000
            mime = inline.get("mimeType") or inline.get("mime_type") or ""
            for piece in str(mime).split(";"):
                piece = piece.strip()
                if piece.startswith("rate="):
                    try:
                        rate = int(piece.split("=")[1])
                    except ValueError:
                        pass
            buffer = _io.BytesIO()
            with wave.open(buffer, "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(pcm)
            return Media(buffer.getvalue(), "audio/wav")
        blocked = (response.json().get("promptFeedback") or {}).get("blockReason") or ""
        if blocked:
            raise ProviderError("Gemini رفض النص (%s) — جرّب نص تاني" % blocked)
        raise ProviderError("Gemini مجابش صوت في الرد — جرّب نص أقصر")
