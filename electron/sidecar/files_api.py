"""فتح الملفات والمجلدات جوّه التطبيق — مفيش فتح بمتصفح أو برنامج برّه.

كل المسارات محصورة في مجلد بيانات التطبيق، وأي مسار برّاه بيترفض برسالة واضحة.
"""
import base64
import mimetypes
import os

from providers import store

TEXT_EXT = {".md", ".txt", ".json", ".log", ".csv", ".py", ".js", ".html", ".css", ".xml",
            ".yml", ".yaml", ".ini", ".cfg"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
AUDIO_EXT = {".wav", ".mp3", ".ogg", ".m4a", ".aac", ".flac"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv"}
MAX_BYTES = 6 * 1024 * 1024
MAX_MEDIA_BYTES = 40 * 1024 * 1024   # الصوت والفيديو أكبر بطبيعتها


def root():
    return os.path.abspath(store.workspace_folder())


SENSITIVE_NAMES = {"local_users.json", "ai_keys.dat", "data.json",
                   "media_index.json", "socialverse.db"}


def _safe(path):
    target = os.path.abspath(os.path.expanduser(path or root()))
    base = root()
    if target == base or target.startswith(base + os.sep):
        return target
    raise ValueError("المسار ده برّه مجلد التطبيق — مش مسموح فتحه من هنا")


def listing(payload=None):
    """قائمة ملفات مجلد جوّه التطبيق (بدل ما نفتحه في مستكشف الملفات)."""
    wanted = (payload or {}).get("path") or root()
    try:
        folder = _safe(wanted)
    except ValueError as error:
        return {"ok": False, "message": str(error)}
    if not os.path.isdir(folder):
        return {"ok": False, "message": "المجلد مش موجود"}
    items = []
    try:
        names = sorted(os.listdir(folder))
    except OSError as error:
        return {"ok": False, "message": "مش قادر أقرا المجلد: " + error.strerror}
    for name in names:
        if name.lower() in SENSITIVE_NAMES or name.lower().endswith((".dat", ".db")):
            continue
        full = os.path.join(folder, name)
        try:
            is_dir = os.path.isdir(full)
            size = 0 if is_dir else os.path.getsize(full)
        except OSError:
            continue
        items.append({"name": name, "path": full, "dir": is_dir, "size": size})
    items.sort(key=lambda item: (not item["dir"], item["name"]))
    return {"ok": True, "path": folder, "root": root(), "parent": os.path.dirname(folder) if folder != root() else root(),
            "items": items}


def read(payload):
    """محتوى ملف للعرض جوّه التطبيق: نص، أو صورة base64."""
    try:
        target = _safe((payload or {}).get("path") or "")
    except ValueError as error:
        return {"ok": False, "message": str(error)}
    if os.path.basename(target).lower() in SENSITIVE_NAMES or target.lower().endswith((".dat", ".db")):
        return {"ok": False, "message": "الملف ده بيانات داخلية حساسة ومش بيُعرض من عارض الملفات"}
    if not os.path.isfile(target):
        return {"ok": False, "message": "الملف مش موجود"}
    ext = os.path.splitext(target)[1].lower()
    size = os.path.getsize(target)
    name = os.path.basename(target)
    if ext in IMAGE_EXT or ext in AUDIO_EXT or ext in VIDEO_EXT:
        kind = "image" if ext in IMAGE_EXT else ("audio" if ext in AUDIO_EXT else "video")
        limit = MAX_BYTES if kind == "image" else MAX_MEDIA_BYTES
        if size > limit:
            return {"ok": False,
                    "message": "الملف كبير للعرض هنا (%d كيلوبايت) — افتحه من مجلده" % (size // 1024)}
        with open(target, "rb") as handle:
            blob = base64.b64encode(handle.read()).decode("ascii")
        mime = mimetypes.guess_type(target)[0] or {"image": "image/png", "audio": "audio/wav",
                                                   "video": "video/mp4"}[kind]
        return {"ok": True, "kind": kind, "name": name, "size": size,
                "dataUrl": "data:" + mime + ";base64," + blob}
    try:
        with open(target, "r", encoding="utf-8", errors="replace") as handle:
            body = handle.read(400000)
    except OSError as error:
        return {"ok": False, "message": "مش قادر أقرا الملف: " + error.strerror}
    return {"ok": True, "kind": "text", "name": name, "size": size,
            "body": body, "truncated": size > 400000}
