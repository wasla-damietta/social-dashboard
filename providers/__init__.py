"""سجل مزوّدي الوسائط: لإضافة مزوّد أنشئ ملفاً جديداً هنا وأضف سطراً واحداً أدناه."""
from .base import Media, Provider, ProviderError
from .pollinations import Pollinations

PROVIDERS = {p.key: p for p in (Pollinations(),)}
IMAGE_PROVIDERS = {k: p for k, p in PROVIDERS.items() if p.kind == "image"}
VIDEO_PROVIDERS = {k: p for k, p in PROVIDERS.items() if p.kind == "video"}
