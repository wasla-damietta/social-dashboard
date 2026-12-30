"""الاستوديو الاحترافي: ملفات خارجية من الحاسوب + مرفقات الشات.

الملفات بتتنسخ لمساحة المستخدم المحلي المعزولة (providers.store.workspace_folder)
تحت pro_studio/، والفهرس JSON ذرّي. مفيش تنفيذ لأي ملف، ومفيش مسارات من
الواجهة بتتفتح على القرص: الاسم بيتولّد من بصمة المحتوى + امتداد مسموح.
"""
import base64
import hashlib
import json
import mimetypes
import os
import secrets
import time

from providers import store

INDEX = "pro_studio_index.json"
FOLDER = "pro_studio"

# امتداد -> (نوع, mime متوقع أو None لقبول أي mime من نفس العيلة)
ALLOWED = {
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
    ".gif": "image", ".bmp": "image",
    ".mp4": "video", ".webm": "video", ".mov": "video", ".m4v": "video",
    ".mp3": "audio", ".wav": "audio", ".ogg": "audio", ".m4a": "audio",
    ".aac": "audio", ".flac": "audio",
    ".pdf": "document", ".txt": "document", ".md": "document",
    ".csv": "document", ".json": "document", ".docx": "document",
    ".xlsx": "document", ".pptx": "document",
}
MAX_BYTES = {"image": 25 * 1024 * 1024, "video": 200 * 1024 * 1024,
             "audio": 50 * 1024 * 1024, "document": 25 * 1024 * 1024}
PRESETS = [
    {"id": "reel", "label": "ريلز / قصة 1080×1920", "width": 1080, "height": 1920},
    {"id": "post", "label": "منشور مربع 1080×1080", "width": 1080, "height": 1080},
    {"id": "portrait", "label": "منشور طولي 1080×1350", "width": 1080, "height": 1350},
    {"id": "wide", "label": "غلاف / يوتيوب 1920×1080", "width": 1920, "height": 1080},
]


def _base():
    return store.workspace_folder()


def _folder():
    path = os.path.join(_base(), FOLDER)
    os.makedirs(path, exist_ok=True)
    return path


def _index_path():
    return os.path.join(_base(), INDEX)


def _load():
    try:
        with open(_index_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) and isinstance(data.get("items"), list) else {"items": []}
    except (OSError, ValueError):
        return {"items": []}


def _save(data):
    target = _index_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = "%s.tmp-%d-%s" % (target, os.getpid(), secrets.token_hex(4))
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, target)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass


def _now():
    return time.strftime("%Y-%m-%d %H:%M")


def _clean(value, limit=120):
    return str(value or "").strip()[:limit]


def _public(item):
    return {key: item.get(key) for key in (
        "id", "name", "kind", "mime", "size", "createdAt", "page", "project",
        "rights", "aiGenerated", "aiLabel", "source", "hash", "path",
        "trimStart", "trimEnd", "derivedFrom", "preset")}


FONTS = [
    {"id": "Cairo", "label": "Cairo — عربي عصري", "family": "Cairo, Almarai, sans-serif"},
    {"id": "Almarai", "label": "Almarai — عربي واضح", "family": "Almarai, Cairo, sans-serif"},
    {"id": "Tahoma", "label": "Tahoma — نظامي", "family": "Tahoma, Arial, sans-serif"},
    {"id": "Arial", "label": "Arial — نظامي", "family": "Arial, Tahoma, sans-serif"},
    {"id": "Georgia", "label": "Georgia — كلاسيكي", "family": "Georgia, serif"},
]
LOGO_POSITIONS = ("top-right", "top-left", "bottom-right", "bottom-left", "center")


def presets(_payload=None):
    return {"ok": True, "presets": PRESETS, "fonts": FONTS,
            "limits": {kind: size // (1024 * 1024) for kind, size in MAX_BYTES.items()},
            "note": "قص/تغيير مقاس/نص/علامة مائية للصور بيتنفذ فعليًا في الواجهة؛ "
                    "الفيديو: معاينة وحفظ نقاط قص بس، من غير إعادة ترميز."}


def listing(payload=None):
    payload = payload if isinstance(payload, dict) else {}
    items = _load()["items"]
    kind = _clean(payload.get("kind"), 20)
    page = _clean(payload.get("page"))
    project = _clean(payload.get("project"))
    query = _clean(payload.get("q"), 200).lower()
    out = []
    for item in items:
        if kind and item.get("kind") != kind:
            continue
        if page and item.get("page") != page:
            continue
        if project and item.get("project") != project:
            continue
        if query and query not in (item.get("name") or "").lower():
            continue
        out.append(_public(item))
    out.sort(key=lambda row: row.get("createdAt") or "", reverse=True)
    return {"ok": True, "items": out, "count": len(out),
            "logos": _load().get("logos") or {},
            "pages": sorted({i.get("page") for i in items if i.get("page")}),
            "projects": sorted({i.get("project") for i in items if i.get("project")})}


def import_file(payload):
    """يستقبل ملف base64 من منتقي الملفات/السحب/اللصق وينسخه لمساحة المستخدم."""
    payload = payload if isinstance(payload, dict) else {}
    name = os.path.basename(_clean(payload.get("name"), 200)) or "ملف"
    ext = os.path.splitext(name)[1].lower()
    kind = ALLOWED.get(ext)
    if not kind:
        return {"ok": False, "message": "نوع الملف ده مش مسموح في الاستوديو: " + (ext or "بدون امتداد")}
    data_url = str(payload.get("dataUrl") or "")
    if "," not in data_url or not data_url.startswith("data:"):
        return {"ok": False, "message": "بيانات الملف مش واصلة صح"}
    header, encoded = data_url.split(",", 1)
    mime = header[5:].split(";")[0].strip().lower()
    expected_family = {"image": "image/", "video": "video/", "audio": "audio/"}.get(kind)
    if expected_family and mime and not mime.startswith(expected_family):
        return {"ok": False, "message": "محتوى الملف مش مطابق لامتداده — اترفض للأمان"}
    try:
        blob = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        return {"ok": False, "message": "بيانات الملف تالفة"}
    if not blob:
        return {"ok": False, "message": "الملف فاضي"}
    if len(blob) > MAX_BYTES[kind]:
        return {"ok": False, "message": "الملف أكبر من الحد المسموح (%d ميجا للنوع ده)"
                % (MAX_BYTES[kind] // (1024 * 1024))}
    digest = hashlib.sha256(blob).hexdigest()
    data = _load()
    for item in data["items"]:
        if item.get("hash") == digest:
            return {"ok": True, "duplicate": True, "item": _public(item),
                    "message": "الملف ده موجود أصلًا في الاستوديو — ما اتكررش"}
    stored_name = digest[:24] + ext
    target = os.path.join(_folder(), stored_name)
    # الاسم مولّد من البصمة، فالمسار دايمًا جوّه مجلد الاستوديو.
    if os.path.dirname(os.path.abspath(target)) != os.path.abspath(_folder()):
        return {"ok": False, "message": "مسار غير آمن"}
    temp = target + ".tmp-" + secrets.token_hex(4)
    with open(temp, "wb") as handle:
        handle.write(blob)
    os.replace(temp, target)
    item = {
        "id": "ps" + secrets.token_hex(6), "name": name, "kind": kind,
        "mime": mime or mimetypes.guess_type(name)[0] or "application/octet-stream",
        "size": len(blob), "createdAt": _now(), "hash": digest, "path": target,
        "page": _clean(payload.get("page")), "project": _clean(payload.get("project")),
        "rights": _clean(payload.get("rights"), 200),
        "aiGenerated": bool(payload.get("aiGenerated")),
        "aiLabel": bool(payload.get("aiLabel")),
        "source": _clean(payload.get("source"), 20) or "studio",
        "trimStart": payload.get("trimStart"), "trimEnd": payload.get("trimEnd"),
        "derivedFrom": _clean(payload.get("derivedFrom"), 40),
        "preset": _clean(payload.get("preset"), 20),
    }
    data["items"].append(item)
    _save(data)
    return {"ok": True, "duplicate": False, "item": _public(item)}


def update(payload):
    payload = payload if isinstance(payload, dict) else {}
    data = _load()
    for item in data["items"]:
        if item.get("id") != payload.get("id"):
            continue
        for field, limit in (("page", 120), ("project", 120), ("rights", 200), ("name", 200)):
            if payload.get(field) is not None:
                item[field] = _clean(payload.get(field), limit)
        for field in ("aiGenerated", "aiLabel"):
            if payload.get(field) is not None:
                item[field] = bool(payload.get(field))
        for field in ("trimStart", "trimEnd"):
            if payload.get(field) is not None:
                try:
                    item[field] = max(0.0, float(payload[field]))
                except (TypeError, ValueError):
                    return {"ok": False, "message": "نقطة القص لازم تكون رقم ثواني"}
        _save(data)
        return {"ok": True, "item": _public(item)}
    return {"ok": False, "message": "الملف مش موجود في الاستوديو"}


def delete(payload):
    payload = payload if isinstance(payload, dict) else {}
    data = _load()
    kept, removed = [], None
    for item in data["items"]:
        if item.get("id") == payload.get("id"):
            removed = item
        else:
            kept.append(item)
    if not removed:
        return {"ok": False, "message": "الملف مش موجود في الاستوديو"}
    data["items"] = kept
    _save(data)
    # نمسح النسخة من القرص بس لو جوّه مجلد الاستوديو فعلًا.
    path = os.path.abspath(removed.get("path") or "")
    if os.path.dirname(path) == os.path.abspath(_folder()):
        try:
            os.remove(path)
        except OSError:
            pass
    return {"ok": True}


def attachment_context(ids):
    """ملخص مرفقات لسياق المدير: أسماء/أنواع + مقتطف نصي للمستندات النصية."""
    wanted = [str(i) for i in (ids or [])][:10]
    if not wanted:
        return [], ""
    by_id = {item.get("id"): item for item in _load()["items"]}
    items, lines = [], []
    for item_id in wanted:
        item = by_id.get(item_id)
        if not item:
            continue
        items.append(_public(item))
        line = "- %s (%s، %d كيلوبايت)" % (item["name"], item["kind"], max(1, item["size"] // 1024))
        ext = os.path.splitext(item["name"])[1].lower()
        if ext in (".txt", ".md", ".csv", ".json"):
            try:
                with open(item["path"], encoding="utf-8", errors="replace") as handle:
                    excerpt = handle.read(4000).strip()
                if excerpt:
                    line += "\n  مقتطف: " + excerpt
            except OSError:
                pass
        elif item["kind"] in ("image", "video", "audio"):
            line += " — الملف محفوظ في الاستوديو؛ لو الموديل مش شايف محتواه قول كده بصراحة وما تخمنش"
        lines.append(line)
    return items, ("\n\nمرفقات من المستخدم:\n" + "\n".join(lines)) if lines else ""


def save_logo(payload):
    """لوجو كل مستخدم/صفحة: اسم نصي أو صورة مرفوعة من الاستوديو + موضع/حجم/شفافية/خط."""
    payload = payload if isinstance(payload, dict) else {}
    position = _clean(payload.get("position"), 20) or "top-right"
    if position not in LOGO_POSITIONS:
        return {"ok": False, "message": "موضع اللوجو غير معروف"}
    font = _clean(payload.get("font"), 40) or "Cairo"
    if font not in [f["id"] for f in FONTS]:
        return {"ok": False, "message": "الخط ده مش في مكتبة الخطوط"}
    try:
        size = min(240, max(16, int(payload.get("size") or 48)))
        opacity = min(1.0, max(0.1, float(payload.get("opacity") or 0.9)))
    except (TypeError, ValueError):
        return {"ok": False, "message": "حجم/شفافية اللوجو لازم أرقام"}
    image_id = _clean(payload.get("imageId"), 40)
    data = _load()
    if image_id and image_id not in [i.get("id") for i in data["items"]]:
        return {"ok": False, "message": "صورة اللوجو مش موجودة في الاستوديو"}
    page = _clean(payload.get("page")) or "default"
    logo = {"page": page, "text": _clean(payload.get("text"), 80), "imageId": image_id,
            "position": position, "size": size, "opacity": opacity, "font": font,
            "color": _clean(payload.get("color"), 20) or "#ffffff"}
    data.setdefault("logos", {})[page] = logo
    _save(data)
    return {"ok": True, "logo": logo, "logos": data["logos"]}
