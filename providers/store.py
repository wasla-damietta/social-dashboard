"""مخزن المفاتيح: عدة مفاتيح لكل مزوّد، مشفّرة على الجهاز (DPAPI على ويندوز).

مساحات العمل (workspaces): المستخدم المحلي الأول (المالك) بيطالب بالبيانات
القديمة (legacy) في مكانها الأصلي: data.json و ai_keys.dat و media/ في
folder() مباشرة. أي مستخدم تاني ليه مساحة معزولة تحت
folder()/workspaces/<profile_id>/ بنفس أسماء الملفات جواها. الافتراضي
legacy عشان التوافق مع أي كود قديم؛ السيرفر بيبدّل بـ set_workspace()
عند الدخول و clear_workspace() عند الخروج/القفل.
"""
import base64
import ctypes
import hashlib
import json
import os
import re
import secrets
import sys
import threading

FILE = "ai_keys.dat"
MAGIC = "dpapi1:"
WORKSPACES_DIR = "workspaces"

_LOCK = threading.RLock()
_workspace_id = ""        # "" = مفيش مساحة مفعّلة (الافتراضي legacy)
_workspace_legacy = True


def folder():
    """مجلد بيانات التطبيق في AppData (ويندوز) أو مجلد المستخدم."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "SocialCounter")
    return os.path.join(os.path.expanduser("~"), ".socialcounter")


def _sanitize(profile_id):
    """اسم مجلد آمن من profile_id، مع بصمة قصيرة لو التنظيف غيّر الاسم
    عشان بروفايلين مختلفين ما يتصادموش في نفس المجلد."""
    raw = str(profile_id or "").strip()
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._-")[:64].strip("._-")
    if not clean:
        clean = "profile"
    if clean != raw:
        clean = "%s-%s" % (clean, hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8])
    return clean


def set_workspace(profile_id, legacy=False):
    """تفعيل مساحة عمل مستخدم. legacy=True يعني البيانات القديمة في مكانها."""
    profile_id = str(profile_id or "").strip()
    if not profile_id:
        raise ValueError("profile_id is required")
    global _workspace_id, _workspace_legacy
    with _LOCK:
        _workspace_id = profile_id
        _workspace_legacy = bool(legacy)
    return workspace_folder()


def clear_workspace():
    """إلغاء تفعيل أي مساحة (رجوع للافتراضي legacy من غير مستخدم)."""
    global _workspace_id, _workspace_legacy
    with _LOCK:
        _workspace_id = ""
        _workspace_legacy = True


def workspace_id():
    """profile_id للمساحة المفعّلة، أو "" لو مفيش مستخدم داخل."""
    with _LOCK:
        return _workspace_id


def is_legacy_workspace():
    """هل المساحة الحالية هي البيانات القديمة المشتركة؟ (الافتراضي نعم)"""
    with _LOCK:
        return _workspace_legacy


def workspace_folder_for(profile_id, legacy=False):
    """مجلد مساحة بروفايل معيّن من غير ما نفعّلها (لتهيئة مستخدم جديد)."""
    if legacy or not str(profile_id or "").strip():
        return folder()
    return os.path.join(folder(), WORKSPACES_DIR, _sanitize(profile_id))


def workspace_folder():
    """مجلد المساحة الحالية: folder() للـ legacy، ومجلد معزول لغيره."""
    with _LOCK:
        profile_id, legacy = _workspace_id, _workspace_legacy
    return workspace_folder_for(profile_id, legacy)


def _atomic_write_json(target, data, indent=None):
    """كتابة ذرّية بصلاحيات 0600 على قد ما النظام يسمح."""
    directory = os.path.dirname(target) or "."
    os.makedirs(directory, exist_ok=True)
    temp = "%s.tmp-%d-%s" % (target, os.getpid(), secrets.token_hex(4))
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=indent)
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
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def path():
    return os.path.join(workspace_folder(), FILE)


SNAPSHOT = "data.json"


def snapshot_path():
    """نسخة بيانات المستخدم — تعيش بعد تحديث التطبيق، ومعزولة لكل مستخدم."""
    return os.path.join(workspace_folder(), SNAPSHOT)


def load_snapshot():
    try:
        with open(snapshot_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_snapshot(data):
    """كتابة ذرّية: ملف مؤقت ثم استبدال، عشان التحديث ما يضيّعش البيانات."""
    return _atomic_write_json(snapshot_path(), data)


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
    payload = {"version": 1, "encrypted": encrypted(),
               "keys": {provider: [{"label": e.get("label") or "مفتاح",
                                    "key": protect(e.get("key", "")),
                                    "added": e.get("added") or ""} for e in entries]
                        for provider, entries in keys.items() if entries}}
    return _atomic_write_json(path(), payload, indent=1)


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
    """مجلد ميديا المساحة الحالية — الصور والفيديوهات تعيش بعد التحديث."""
    path = os.path.join(workspace_folder(), MEDIA_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def media_index_path():
    return os.path.join(workspace_folder(), MEDIA_INDEX)


def load_media():
    try:
        with open(media_index_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_media(items):
    return _atomic_write_json(media_index_path(), items)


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
