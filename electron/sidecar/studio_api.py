"""استوديو التوليد: صور وفيديو من نفس محرّك المزوّدين، والمخرج بيتحفظ في المكتبة فورًا."""
import os
import time

import app_log
import gallery_api
from providers import AUDIO, IMAGE, VIDEO, PROVIDERS, store
from providers.router import Router

SIZES = [
    ("square", "مربع 1080×1080", 1080, 1080),
    ("story", "ستوري 1080×1920", 1080, 1920),
    ("wide", "عريض 1920×1080", 1920, 1080),
]


def keys():
    return store.load()


def media_folder():
    folder = os.path.join(store.workspace_folder(), "media")
    os.makedirs(folder, exist_ok=True)
    return folder


def capabilities(_payload=None):
    """نفس مفاتيح شاشة المزوّدين بالظبط: المتصل هو المتاح في الاستوديو."""
    saved = keys()
    rows = []
    for key, provider in PROVIDERS.items():
        entries = saved.get(key) or []
        connected = bool([entry for entry in entries if (entry.get("key") or "").strip()])
        free = provider.ready([])
        rows.append({"key": key, "name": provider.name,
                     "connected": connected, "free": free, "ready": connected or free,
                     "image": [model.id for model in provider.models_of(IMAGE)],
                     "video": [model.id for model in provider.models_of(VIDEO)],
                     "imageDefault": provider.default_model(IMAGE),
                     "videoDefault": provider.default_model(VIDEO),
                     "audio": [model.id for model in provider.models_of(AUDIO)],
                     "audioDefault": provider.default_model(AUDIO)})
    image = [row["name"] for row in rows if row["image"] and row["ready"]]
    video = [row["name"] for row in rows if row["video"] and row["ready"]]
    last = None
    try:
        items = store.load_media() or []
        if items:
            newest = sorted(items, key=lambda item: str(item.get("title") or ""))[-1]
            last = {"title": newest.get("title"), "path": newest.get("path"),
                    "kind": newest.get("kind") or "image",
                    "provider": newest.get("provider") or "",
                    "model": newest.get("model") or "",
                    "prompt": newest.get("prompt") or ""}
    except Exception:  # noqa: BLE001 - آخر مخرج مش حرج
        last = None
    audio = [row["name"] for row in rows if row["audio"] and row["ready"]]
    # مزوّدين عندهم القدرة بس مفيش مفتاح — الواجهة تقول «محتاج مفتاح» بدل فشل صامت
    needs = {}
    for kind_key in ("image", "video", "audio"):
        capable = [(key, provider) for key, provider in PROVIDERS.items()
                   if provider.models_of({"image": IMAGE, "video": VIDEO, "audio": AUDIO}[kind_key])
                   and not any((e.get("key") or "").strip() for e in (saved.get(key) or []))]
        capable.sort(key=lambda pair: -int(getattr(pair[1], "priority", 0) or 0))
        needs[kind_key] = [provider.name for _key, provider in capable]
    try:
        import providers.quota as gemini_quota
        quota_state = gemini_quota.summary()
    except Exception:  # noqa: BLE001
        quota_state = {}
    return {"ok": True, "image": image, "video": video, "audio": audio, "last": last,
            "needsKey": needs, "quota": quota_state,
            "providers": rows,
            "sizes": [{"key": key, "label": label, "width": w, "height": h}
                      for key, label, w, h in SIZES],
            "note": "الصوت مش متاح: مفيش مزوّد صوت متوصّل في المحرك دلوقتي."}


_CACHE = {}


def _text_router():
    return Router(PROVIDERS, keys(), free_text=True)


def translate(payload):
    """نسختين للوصف: عربي وإنجليزي — مساعد بيكتبهم من نفس السطر اللي المستخدم كتبه.

    بنستخدم نفس محرك المزوّدين، والرد مطلوب JSON صريح. لو الموديل مش متاح
    أو رد مش JSON، بنرجع النص الأصلي في لغته ونسخة إنجليزية مبدئية.
    """
    text = (payload.get("text") or "").strip()
    if not text:
        return {"ok": False, "message": "اكتب الوصف الأول"}
    if len(text) > 600:
        text = text[:600]
    cached = _CACHE.get(text)
    if cached:
        return {"ok": True, **cached, "cached": True}
    system = ("أنت مساعد ترجمة. ردّك JSON فقط بالشكل "
              '{"ar": "...", "en": "..."} — نفس الوصف بالعربي وبالإنجليزي، '
              "بدون شرح ولا علامات كود، وخلي الوصف مناسب لتوليد صورة أو فيديو.")
    try:
        result = _text_router().text(system, [("user", text)])
        raw = (result.value or "").strip()
        body = raw[raw.find("{"): raw.rfind("}") + 1] if "{" in raw else ""
        import json as _json
        parsed = _json.loads(body) if body else {}
        arabic = (parsed.get("ar") or "").strip()
        english = (parsed.get("en") or "").strip()
        if not arabic and not english:
            raise ValueError("رد مش JSON")
        out = {"ar": arabic or text, "en": english or text,
               "provider": result.provider.name, "model": result.model}
        _CACHE[text] = out
        return {"ok": True, **out}
    except Exception as error:  # noqa: BLE001 - الترجمة مش حرجة للتوليد
        app_log.log("studio.translate.error", error=str(error)[:120])
        guess_ar = text if any("\u0600" <= ch <= "\u06FF" for ch in text) else ""
        return {"ok": True, "ar": guess_ar or text, "en": text if not guess_ar else "",
                "provider": "", "model": "", "fallback": True,
                "note": "المساعد مش متاح دلوقتي — بنى النسخة الإنجليزية مطلوبة"}


def test_media(_payload=None):
    """اختبار حقيقي بنفس مسار التوليد: صورة صغيرة + مقطع صوت قصير.

    بيستهلك نداء واحد لكل نوع من حصة المزوّد — الواجهة بتقول كده قبل ما تدوس.
    """
    out = {}
    started = time.time()
    for kind, prompt in (("image", "دائرة زرقاء بسيطة على خلفية بيضاء"),
                         ("audio", "اختبار الصوت")):
        try:
            result = generate({"kind": kind, "prompt": prompt})
        except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
            result = {"ok": False, "message": str(error)[:200]}
        out[kind] = {"ok": bool(result.get("ok")),
                     "provider": result.get("provider") or "",
                     "model": result.get("model") or "",
                     "bytes": result.get("bytes") or 0,
                     "path": result.get("path") or "",
                     "message": result.get("message") or ""}
    ok = all(item.get("ok") for item in out.values())
    app_log.log("studio.test", image=out["image"]["ok"], audio=out["audio"]["ok"])
    return {"ok": ok, "results": out, "seconds": round(time.time() - started, 1)}


def generate(payload):
    kind = (payload.get("kind") or "image").strip()
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "message": "اكتب وصف الأول"}
    if kind not in ("image", "video", "audio"):
        return {"ok": False, "message": "النوع ده مش متاح في المحرك"}
    prompt_ar = (payload.get("promptAr") or "").strip()
    prompt_en = (payload.get("promptEn") or "").strip()
    size_key = (payload.get("size") or "square").strip()
    chosen = next((item for item in SIZES if item[0] == size_key), SIZES[0])
    provider = (payload.get("provider") or "").strip()
    from server import picks as picks_fn  # noqa: PLC0415 - تفادي دورة الاستيراد
    router = Router(PROVIDERS, keys(), pinned=({"*": provider} if provider else None),
                    free_text=True, picks=picks_fn())
    # مزوّد بيفهم عربي؟ ياخد العربي. غير كده ياخد الإنجليزي (ولو مفيش، العربي زي ما هو).
    planned = router.plan(VIDEO if kind == "video" else IMAGE)
    target = planned[0][0] if planned else None
    arabic_ok = bool(getattr(target, "accepts_arabic", False))
    if arabic_ok and prompt_ar:
        sent_prompt = prompt_ar
    else:
        sent_prompt = prompt_en or prompt_ar or prompt
    prompt = sent_prompt
    started = time.time()
    try:
        if kind == "video":
            result = router.video(prompt, (chosen[2], chosen[3]))
        elif kind == "audio":
            result = router.audio(prompt, voice=(payload.get("voice") or "").strip() or None)
        else:
            result = router.image(prompt, (chosen[2], chosen[3]))
    except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
        message = str(error) or type(error).__name__
        hint = ""
        try:
            caps = capabilities({})
            names = (caps.get("needsKey") or {}).get(kind) or []
            if names:
                hint = " — حط مفتاح " + names[0] + " من «المزوّدين» عشان توليد بلا حدود"
        except Exception:  # noqa: BLE001
            hint = ""
        app_log.log("studio.error", kind=kind, error=message[:160])
        return {"ok": False, "message": message + hint, "needsKey": True}
    media = getattr(result, "value", result)
    payload_bytes = getattr(media, "data", b"") or b""
    extension = (getattr(media, "extension", "png") or "png").lstrip(".") or "png"
    # فحص قبل الحفظ: المزوّد أحيانًا بيرجّع جسم فاضي أو مقطوع، والملف التالف
    # كان بيتحفظ في المكتبة ويظهر في المعرض كصورة مكسورة.
    if kind == "audio":   # الصوت مالوش توقيع صورة — بنتأكد إنه WAV سليم
        ok, reason = (True, "") if payload_bytes[:4] == b"RIFF" else (False, "مش ملف WAV سليم")
    else:
        ok, reason = gallery_api.check_bytes(payload_bytes)
    if not ok:
        app_log.log("studio.save.rejected", kind=kind, bytes=len(payload_bytes),
                    provider=result.provider.name, reason=reason)
        return {"ok": False,
                "message": "المزوّد رجّع ملف ناقص أو فاضي (%s) — مش اتحفظ في المكتبة. جرّب تاني."
                           % reason}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    label = gallery_api.slug(sent_prompt, fallback={"image": "صورة", "video": "فيديو"}.get(kind, "صوت"))
    name = "%s-%s.%s" % (label, stamp, extension)
    path = os.path.join(media_folder(), name)
    with open(path, "wb") as handle:
        handle.write(payload_bytes)
    entry = {"title": name, "label": label, "kind": kind, "path": path,
             "provider": result.provider.name,
             "model": result.model, "prompt": sent_prompt[:400], "size": chosen[1],
             "arabicOk": arabic_ok}
    store.add_media(entry)
    app_log.log("studio.save", kind=kind, provider=result.provider.name,
                seconds=round(time.time() - started, 1))
    return {"ok": True, "path": path, "title": name, "kind": kind,
            "provider": result.provider.name, "model": result.model,
            "sentPrompt": sent_prompt, "arabicOk": arabic_ok,
            "bytes": len(payload_bytes),
            "seconds": round(time.time() - started, 1),
            "capped": getattr(media, "capped", "") or ""}
