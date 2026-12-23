"""مخزن المفاتيح: عدة مفاتيح لكل مزوّد، مشفّرة على الجهاز (DPAPI على ويندوز)."""
import base64
import ctypes
import json
import os
import sys

FILE = "ai_keys.dat"
MAGIC = "dpapi1:"


def folder():
    """مجلد بيانات التطبيق في AppData (ويندوز) أو مجلد المستخدم."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "SocialCounter")
    return os.path.join(os.path.expanduser("~"), ".socialcounter")


def path():
    return os.path.join(folder(), FILE)


SNAPSHOT = "data.json"


def snapshot_path():
    """نسخة بيانات المستخدم في AppData — تعيش بعد تحديث التطبيق."""
    return os.path.join(folder(), SNAPSHOT)


def load_snapshot():
    try:
        with open(snapshot_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_snapshot(data):
    """كتابة ذرّية: ملف مؤقت ثم استبدال، عشان التحديث ما يضيّعش البيانات."""
    os.makedirs(folder(), exist_ok=True)
    temp = snapshot_path() + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(temp, snapshot_path())


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _wrap(data):
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _dpapi(data, unprotect):
    """تشفير/فك تشفير بحساب المستخدم الحالي على ويندوز فقط."""
    if not sys.platform.startswith("win"):
        return None
    source, keep = _wrap(data)
    result = _Blob()
    call = ctypes.windll.crypt32.CryptUnprotectData if unprotect \
        else ctypes.windll.crypt32.CryptProtectData
    extra = [None, None, None, None, None, 0x1] if unprotect else [None, None, None, None, None, 0x1, None]
    if not call(ctypes.byref(source), *extra, ctypes.byref(result)):
        return None
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(result.pbData)
        del keep


def protect(text):
    raw = text.encode("utf-8")
    sealed = _dpapi(raw, unprotect=False)
    if sealed is None:
        return "plain:" + base64.b64encode(raw).decode()
    return MAGIC + base64.b64encode(sealed).decode()


def unprotect(blob):
    if not blob:
        return ""
    if blob.startswith(MAGIC):
        raw = _dpapi(base64.b64decode(blob[len(MAGIC):]), unprotect=True)
        return raw.decode("utf-8") if raw else ""
    if blob.startswith("plain:"):
        return base64.b64decode(blob[6:]).decode("utf-8")
    return ""


def encrypted():
    """هل الحماية على مستوى النظام متاحة على هذا الجهاز؟"""
    return sys.platform.startswith("win")


def load():
    """{مفتاح المزوّد: [{"label": اسم، "key": المفتاح، "added": تاريخ}]}"""
    try:
        with open(path(), encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return {}
    found = {}
    for provider, entries in (stored.get("keys") or {}).items():
        clean = []
        for entry in entries if isinstance(entries, list) else []:
            value = unprotect(entry.get("key", ""))
            if value:
                clean.append({"label": entry.get("label") or "مفتاح", "key": value,
                              "added": entry.get("added") or ""})
        if clean:
            found[provider] = clean
    return found


def save(keys):
    target = path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    payload = {"version": 1, "encrypted": encrypted(),
               "keys": {provider: [{"label": e.get("label") or "مفتاح",
                                    "key": protect(e.get("key", "")),
                                    "added": e.get("added") or ""} for e in entries]
                        for provider, entries in keys.items() if entries}}
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def add(keys, provider, label, value):
    entries = list(keys.get(provider) or [])
    entries.append({"label": (label or "مفتاح").strip(), "key": value.strip(),
                    "added": ""})
    keys[provider] = entries
    return keys


def remove(keys, provider, index):
    entries = list(keys.get(provider) or [])
    if 0 <= index < len(entries):
        entries.pop(index)
    if entries:
        keys[provider] = entries
    else:
        keys.pop(provider, None)
    return keys


def update(keys, provider, index, label=None, value=None):
    entries = list(keys.get(provider) or [])
    if 0 <= index < len(entries):
        if label is not None:
            entries[index]["label"] = label.strip() or entries[index]["label"]
        if value is not None and value.strip():
            entries[index]["key"] = value.strip()
    keys[provider] = entries
    return keys


def mask(value):
    """عرض آمن للمفتاح في الواجهة: أوله وآخره فقط."""
    value = (value or "").strip()
    if len(value) <= 8:
        return "•" * max(3, len(value))
    return value[:4] + "…" + value[-4:]


MEDIA_DIR = "media"
MEDIA_INDEX = "media_index.json"


def media_folder():
    """مجلد الميديا في AppData — الصور والفيديوهات المولّدة تعيش بعد التحديث."""
    path = os.path.join(folder(), MEDIA_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def media_index_path():
    return os.path.join(folder(), MEDIA_INDEX)


def load_media():
    try:
        with open(media_index_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_media(items):
    os.makedirs(folder(), exist_ok=True)
    temp = media_index_path() + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(items, handle, ensure_ascii=False)
    os.replace(temp, media_index_path())


def add_media(entry):
    """يضيف عنصر لمكتبة الميديا ويرجّعه."""
    from datetime import datetime
    items = load_media()
    item = dict(entry)
    item.setdefault("created_at", datetime.now().strftime("%Y-%m-%d %H:%M"))
    item["id"] = f"m{int(datetime.now().timestamp() * 1000)}"
    items.append(item)
    save_media(items)
    return item
