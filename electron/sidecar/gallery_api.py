"""معرض الميديا: أسماء من البرومبت، فحص سلامة الملفات، وتنظيف التالف.

قاعدة الحجم: أي ملف أصغر من MIN_BYTES أو توقيعه مش صورة/فيديو معروف بيتمسح
من الفهرس ومن القرص — ده اللي كان بيخلّي المعرض فيه صور مكسورة.
"""
import os
import re

from providers import store

MIN_BYTES = 512
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v"}
FORBIDDEN = set('\\/:*?"<>|\t\r\n')

_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
    (b"GIF8", "gif"),
    (b"BM", "bmp"),
)


def kind_of(path):
    ext = os.path.splitext(path or "")[1].lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    return "file"


def check_bytes(data):
    """يفحص محتوى الملف قبل ما يتكتب على القرص."""
    size = len(data or b"")
    if size < MIN_BYTES:
        return False, "حجم البيانات %d بايت بس" % size
    head = bytes(data[:16])
    for signature, _ext in _SIGNATURES:
        if head.startswith(signature):
            return True, ""
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return True, ""
    if head[4:8] == b"ftyp":
        return True, ""
    return False, "توقيع الملف مش معروف"


def looks_valid(path):
    """يفحص ملف على القرص: موجود + حجمه معقول + توقيعه سليم."""
    if not path:
        return False, "مفيش مسار"
    if not os.path.isfile(path):
        return False, "الملف مش موجود على الجهاز"
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as handle:
            head = handle.read(16)
    except OSError as error:
        return False, "مش قادر أقرا الملف: " + (error.strerror or "")
    if size < MIN_BYTES:
        return False, "الملف تالف (%d بايت)" % size
    for signature, _ext in _SIGNATURES:
        if head.startswith(signature):
            return True, ""
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return True, ""
    if head[4:8] == b"ftyp":
        return True, ""
    return False, "توقيع الملف مش معروف"


def slug(prompt, fallback="صورة", limit=48):
    """اسم وصفي من البرومبت: العربي بيفضل عربي، والمسافات بتبقى شرطات."""
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", prompt or "")
    words = [word for word in re.split(r"\s+", text.strip()) if word]
    joined = "-".join(words)
    clean = "".join(ch for ch in joined if ch not in FORBIDDEN and ch.isprintable())
    clean = re.sub(r"-{2,}", "-", clean).strip("-. ")
    if len(clean) > limit:
        cut = clean[:limit]
        if "-" in cut[limit // 2:]:
            cut = cut[:cut.rindex("-")]
        clean = cut.strip("-. ")
    return clean or fallback


def _adopt_orphans():
    """صور سليمة موجودة في المجلد ومش مسجّلة في الفهرس — تتضاف للمعرض."""
    items = store.load_media()
    known = {os.path.abspath(item.get("path") or "") for item in items}
    folder = os.path.join(store.workspace_folder(), "media")
    added = 0
    if not os.path.isdir(folder):
        return 0
    for name in sorted(os.listdir(folder)):
        full = os.path.join(folder, name)
        if not os.path.isfile(full) or os.path.abspath(full) in known:
            continue
        kind = kind_of(full)
        if kind not in ("image", "video"):
            continue
        ok, _reason = looks_valid(full)
        if not ok:
            continue
        store.add_media({"title": name, "label": os.path.splitext(name)[0],
                         "kind": kind, "path": full})
        added += 1
    return added


def _rows():
    _adopt_orphans()
    items = store.load_media()
    rows = []
    for item in reversed(items[-400:]):
        path = item.get("path") or ""
        ok, reason = looks_valid(path)
        size = os.path.getsize(path) if path and os.path.isfile(path) else 0
        rows.append({
            "id": item.get("id") or "",
            "title": item.get("label") or item.get("title") or os.path.basename(path) or "ملف",
            "file": os.path.basename(path),
            "kind": item.get("kind") or kind_of(path),
            "path": path,
            "size": size,
            "exists": bool(path) and os.path.isfile(path),
            "valid": ok,
            "reason": reason,
            "createdAt": item.get("created_at") or "",
            "prompt": item.get("prompt") or "",
            "provider": item.get("provider") or "",
            "model": item.get("model") or "",
        })
    return rows


def gallery(_payload=None):
    rows = _rows()
    broken = [row for row in rows if not row["valid"]]
    return {"ok": True, "items": rows, "count": len(rows),
            "broken": len(broken),
            "usable": len(rows) - len(broken)}


def clean(_payload=None):
    """يمسح الملفات التالفة من القرص ومن الفهرس، ويرجّع العدد اللي اتشال."""
    items = store.load_media()
    kept = []
    removed_files = 0
    removed_entries = 0
    for item in items:
        path = item.get("path") or ""
        ok, _reason = looks_valid(path)
        if ok:
            kept.append(item)
            continue
        removed_entries += 1
        if path and os.path.isfile(path):
            try:
                os.remove(path)
                removed_files += 1
            except OSError:
                pass
    if removed_entries:
        store.save_media(kept)
    # ملفات تالفة على القرص مش مسجّلة في الفهرس أصلًا (بقايا كتابة قديمة).
    known = {os.path.abspath(item.get("path") or "") for item in kept}
    folder = os.path.join(store.workspace_folder(), "media")
    removed_orphans = 0
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if not os.path.isfile(full) or os.path.abspath(full) in known:
                continue
            ok, _reason = looks_valid(full)
            if ok:
                continue
            try:
                os.remove(full)
                removed_orphans += 1
            except OSError:
                pass
    removed_files += removed_orphans
    data = gallery()
    data["removedFiles"] = removed_files
    data["removedEntries"] = removed_entries
    data["removedOrphans"] = removed_orphans
    return data
