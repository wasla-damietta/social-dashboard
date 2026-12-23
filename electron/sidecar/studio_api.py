"""استوديو التوليد: صور وفيديو من نفس محرّك المزوّدين، والمخرج بيتحفظ في المكتبة فورًا."""
import os
import time

import app_log
from providers import IMAGE, VIDEO, PROVIDERS, store
from providers.router import Router

SIZES = [
    ("square", "مربع 1080×1080", 1080, 1080),
    ("story", "ستوري 1080×1920", 1080, 1920),
    ("wide", "عريض 1920×1080", 1920, 1080),
]


def keys():
    return store.load()


def media_folder():
    folder = os.path.join(store.folder(), "media")
    os.makedirs(folder, exist_ok=True)
    return folder


def capabilities(_payload=None):
    image = [name for name, provider in PROVIDERS.items() if provider.default_model(IMAGE)]
    video = [name for name, provider in PROVIDERS.items() if provider.default_model(VIDEO)]
    return {"ok": True, "image": image, "video": video, "audio": [],
            "sizes": [{"key": key, "label": label, "width": w, "height": h}
                      for key, label, w, h in SIZES],
            "note": "الصوت مش متاح: مفيش مزوّد صوت متوصّل في المحرك دلوقتي."}


def generate(payload):
    kind = (payload.get("kind") or "image").strip()
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "message": "اكتب وصف الأول"}
    if kind not in ("image", "video"):
        return {"ok": False, "message": "النوع ده مش متاح في المحرك"}
    size_key = (payload.get("size") or "square").strip()
    chosen = next((item for item in SIZES if item[0] == size_key), SIZES[0])
    provider = (payload.get("provider") or "").strip()
    router = Router(PROVIDERS, keys(), pinned=({"*": provider} if provider else None),
                    free_text=True)
    started = time.time()
    try:
        if kind == "video":
            result = router.video(prompt, (chosen[2], chosen[3]))
        else:
            result = router.image(prompt, (chosen[2], chosen[3]))
    except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
        message = str(error) or type(error).__name__
        app_log.log("studio.error", kind=kind, error=message[:160])
        return {"ok": False, "message": message}
    media = getattr(result, "value", result)
    payload_bytes = getattr(media, "data", b"") or b""
    extension = getattr(media, "extension", "png") or "png"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = "%s-%s.%s" % (kind, stamp, extension)
    path = os.path.join(media_folder(), name)
    with open(path, "wb") as handle:
        handle.write(payload_bytes)
    entry = {"title": name, "kind": kind, "path": path, "provider": result.provider.name,
             "model": result.model, "prompt": prompt[:400], "size": chosen[1]}
    store.add_media(entry)
    app_log.log("studio.save", kind=kind, provider=result.provider.name,
                seconds=round(time.time() - started, 1))
    return {"ok": True, "path": path, "title": name, "kind": kind,
            "provider": result.provider.name, "model": result.model,
            "bytes": len(payload_bytes),
            "seconds": round(time.time() - started, 1),
            "capped": getattr(media, "capped", "") or ""}
