"""الوكيل الرئيسي: يختار المزوّد والموديل لكل مهمة، ويبدّل عند الفشل أو نفاد الرصيد."""
from .base import AUDIO, IMAGE, TEXT, VIDEO, ProviderError


class Result:
    def __init__(self, value, provider, model, entry, tried):
        self.value = value
        self.provider = provider
        self.model = model
        self.key_label = (entry or {}).get("label") or "مفتاح"
        self.tried = tried
        self.cost = None      # تكلفة حقيقية بالدولار لو المزوّد بيرجّع usage
        self.usage = None

    @property
    def note(self):
        return f"{self.provider.name} · {self.model} · {self.key_label}"


class Router:
    """يرتّب المرشّحين: المثبّت أولاً، ثم الأرخص، ثم تفضيل المستخدم، ثم بقية السجل."""

    def __init__(self, registry, keys, pinned=None, preferred=None, free_text=False,
                 picks=None):
        self.picks = picks or {}      # موديل مختار لكل مزوّد من شاشة المزوّدين
        self.free_text = free_text
        self.registry = registry or {}
        self.keys = keys or {}
        self.pinned = pinned or {}
        self.preferred = [k for k in (preferred or []) if k in self.registry]

    def plan(self, kind, task=""):
        fixed = self.pinned.get(task) or self.pinned.get("*")
        groups = []
        for key, provider in self.registry.items():
            model = self.picks.get(key) or provider.default_model(kind)
            if not model:
                continue
            entries = [e for e in (self.keys.get(key) or []) if (e.get("key") or "").strip()]
            if not entries:
                # مزوّد مجاني من غير مفتاح (Pollinations للصور) لازم يبقى مرشّح
                # النص المجاني بدون مفتاح للشات بس — مش لكل مهمة (تلخيص/ترجمة)
                free_ok = provider.ready([]) and (kind != TEXT or self.free_text)
                entries = [{"label": "بدون مفتاح", "key": ""}] if free_ok else []
            if not entries:
                continue
            groups.append((key, provider, model, entries))

        def rank(group):
            key, provider, model, _ = group
            cost = provider.cost_of(model)
            return (0 if key == fixed else 1,
                    -int(getattr(provider, "priority", 0) or 0),
                    cost if cost is not None else 99.0,
                    self.preferred.index(key) if key in self.preferred else len(self.preferred))

        return [(provider, model, entry)
                for _, provider, model, entries in sorted(groups, key=rank) for entry in entries]

    def run(self, kind, call, task=""):
        tried, candidates = [], self.plan(kind, task)
        if not candidates:
            raise ProviderError("لا يوجد مزوّد جاهز لهذه المهمة: أضف مفتاحاً من «مزوّدي الذكاء»",
                                "none")
        for provider, model, entry in candidates:
            provider.last = {}
            try:
                result = Result(call(provider, model, {"key": entry["key"]}, entry),
                                provider, model, entry, tried)
                last = getattr(provider, "last", {}) or {}
                result.cost = last.get("cost")
                result.usage = last.get("usage")
                return result
            except ProviderError as error:
                tried.append((provider.name, model, str(error), error.cause))
                if not error.try_next:
                    raise
        reasons = "، ".join(f"{name}: {message}" for name, _, message, _ in tried)
        raise ProviderError("فشل كل المزوّدين الجاهزين — " + reasons, "none")

    def image(self, prompt, size, seed=None, task="image"):
        return self.run(IMAGE, lambda provider, model, creds, entry: provider.generate(
            creds, prompt, size, seed=seed, model=model), task)

    def video(self, prompt, size, duration=4, task="video"):
        return self.run(VIDEO, lambda provider, model, creds, entry: provider.generate(
            creds, prompt, size, duration=duration, model=model), task)

    def audio(self, text, voice=None, task="audio"):
        return self.run(AUDIO, lambda provider, model, creds, entry: provider.speak(
            creds, text, voice=voice, model=model), task)

    def text(self, system, turns, task="text"):
        return self.run(TEXT, lambda provider, model, creds, entry: provider.chat(
            creds, system, turns, model=model), task)
