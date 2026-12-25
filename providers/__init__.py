"""سجل مزوّدي الذكاء: لإضافة مزوّد أنشئ ملفاً جديداً هنا وأضف سطراً واحداً أدناه.

كل مزوّد يعلن قدراته (نص/صورة/فيديو) وموديلاته وتكلفته التقريبية، والوكيل الرئيسي
(router.py) يرتّب المزوّدين والمفاتيح لكل مهمة ويبدّل عند الفشل.
"""
from .base import AUDIO, IMAGE, KIND_NAME, TEXT, VIDEO, Media, Model, Provider, ProviderError
from .anthropic import Anthropic
from .gemini import Gemini
from .muse import Muse
from .openai import OpenAI
from .pollinations import Pollinations
from .router import Result, Router

PROVIDERS = {p.key: p for p in (Pollinations(), OpenAI(), Gemini(), Anthropic(), Muse())}


def providers_of(kind):
    """المزوّدون الذين يقدّمون نوعاً معيناً (نص/صورة/فيديو)."""
    return {k: p for k, p in PROVIDERS.items() if p.models_of(kind)}


IMAGE_PROVIDERS = providers_of(IMAGE)
VIDEO_PROVIDERS = providers_of(VIDEO)
TEXT_PROVIDERS = providers_of(TEXT)
