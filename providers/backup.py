"""نسخة احتياطية كاملة في ملف zip واحد: البيانات + ملفات الميديا نفسها.

قواعد ثابتة:
- مفيش أي سر في الملف: مفاتيح الـAPI والتوكنز والباسوردات والـPIN مش بتتكتب خالص.
- أي حساب كان ليه سر بيتحول لـ"محتاج إعادة ربط" (relink) عشان صاحبه يعرف يربطه تاني.
- الاستعادة بترجع ملفات الميديا لفولدر الميديا وبتظبط مسارات الفهرس عليه.
"""
import json
import os
import zipfile
from datetime import datetime

from providers import store

META = "backup.json"
MEDIA = "media"
PREFIX = "backup-"
SUFFIX = ".zip"

# حقول سرية مهما كان اسم المزوّد
SECRETS = {"key", "api_key", "apikey", "token", "access_token", "refresh_token",
           "client_secret", "client_id_secret", "secret", "password", "pass", "pin",
           "bot", "webhook", "cookie", "cookies", "session", "sessionid", "auth",
           "bearer", "private_key", "ssh_key"}

# إعدادات الواجهة المسموح تتحفظ (مش أسرار)
SETTINGS = ("layout", "ai_order")


def _is_secret(name, value):
    if str(name).lower() in SECRETS:
        return True
    if isinstance(value, str):
        if value.startswith(("dpapi1:", "plain:")):
            return True
        if len(value) > 24 and value.isascii() and " " not in value:
            # نص طويل لاتيني ملزوق: شكله توكن — بنشيله احتياطاً
            return True
    if isinstance(value, dict):
        return any(_is_secret(k, v) for k, v in value.items())
    if isinstance(value, list):
        return any(_is_secret(name, v) for v in value)
    return False


def strip_accounts(accounts):
    """يرجّع (حسابات من غير أسرار، أسماء الحسابات اللي محتاجة إعادة ربط)."""
    safe, relink = {}, []
    for key, creds in (accounts or {}).items():
        if not isinstance(creds, dict):
            continue
        kept, had_secret = {}, False
        for name, value in creds.items():
            if _is_secret(name, value):
                had_secret = True
                continue
            kept[name] = value
        if had_secret:
            kept["relink"] = True
            relink.append(creds.get("name") or creds.get("username") or key)
        safe[key] = kept
    return safe, relink


def strip_snapshot(snapshot):
    data = dict(snapshot or {})
    accounts, relink = strip_accounts(data.get("accounts"))
    data["accounts"] = accounts
    return data, relink


def latest(folder=None):
    """آخر نسخة احتياطية في مجلد البيانات، أو None."""
    folder = folder or store.folder()
    if not os.path.isdir(folder):
        return None
    names = sorted(name for name in os.listdir(folder)
                   if name.startswith(PREFIX) and name.endswith(SUFFIX))
    return os.path.join(folder, names[-1]) if names else None


def create(dest=None, snapshot=None, media=None, settings=None, folder=None):
    """يعمل zip واحد ويرجّع (المسار، الأسماء اللي محتاجة ربط، ملفات ناقصة)."""
    folder = folder or store.folder()
    os.makedirs(folder, exist_ok=True)
    snapshot = store.load_snapshot() if snapshot is None else snapshot
    media = store.load_media() if media is None else media
    settings = settings or {}

    data, relink = strip_snapshot(snapshot)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = dest or os.path.join(folder, f"{PREFIX}{stamp}{SUFFIX}")

    index, missing, used = [], [], set()
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as bundle:
        for item in media:
            path = item.get("path") or ""
            if not path or not os.path.isfile(path):
                missing.append(os.path.basename(path) or item.get("id") or "ملف")
                entry = dict(item)
                entry["file"] = ""
                index.append(entry)
                continue
            name = os.path.basename(path)
            if name in used:  # نفس الاسم مرتين: نميّزه بالـid
                stem, ext = os.path.splitext(name)
                name = f"{stem}-{item.get('id') or len(used)}{ext}"
            used.add(name)
            bundle.write(path, f"{MEDIA}/{name}")
            entry = dict(item)
            entry["file"] = name
            entry["bytes"] = os.path.getsize(path)
            index.append(entry)
        meta = {
            "app": "SocialCounter",
            "format": 2,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "snapshot": data,
            "media": index,
            "settings": {name: settings.get(name) for name in SETTINGS
                         if settings.get(name) is not None},
            "relink": relink,
            "missing_media": missing,
            "excluded": ["مفاتيح الـAPI", "توكنز الجلسات", "الباسوردات", "الـPIN"],
        }
        bundle.writestr(META, json.dumps(meta, ensure_ascii=False, indent=1))
    return dest, relink, missing


def read_meta(path):
    with zipfile.ZipFile(path) as bundle:
        return json.loads(bundle.read(META).decode("utf-8"))


def restore(path, folder=None):
    """يستعيد نسخة في البروفايل الحالي ويرجّع تقرير باللي حصل."""
    folder = folder or store.folder()
    meta = read_meta(path)
    target = store.media_folder()
    restored_files, skipped = 0, []
    with zipfile.ZipFile(path) as bundle:
        for info in bundle.infolist():
            if not info.filename.startswith(MEDIA + "/") or info.is_dir():
                continue
            name = os.path.basename(info.filename)  # مش بنصدّق المسارات جوه الـzip
            if not name or name.startswith("."):
                skipped.append(info.filename)
                continue
            with bundle.open(info) as source, open(os.path.join(target, name), "wb") as out:
                out.write(source.read())
            restored_files += 1

    index = []
    for item in meta.get("media") or []:
        entry = dict(item)
        name = entry.pop("file", "")
        entry.pop("bytes", None)
        if name:
            entry["path"] = os.path.join(target, name)
        index.append(entry)
    store.save_media(index)

    snapshot = meta.get("snapshot") or {}
    snapshot["accounts"] = snapshot.get("accounts") or {}
    store.save_snapshot(snapshot)

    relink = [name for name in (meta.get("relink") or [])]
    for creds in snapshot["accounts"].values():
        if isinstance(creds, dict) and creds.get("relink"):
            name = creds.get("name") or creds.get("username")
            if name and name not in relink:
                relink.append(name)

    return {"created_at": meta.get("created_at") or "", "media": restored_files,
            "media_index": len(index), "missing": meta.get("missing_media") or [],
            "relink": relink, "skipped": skipped,
            "settings": meta.get("settings") or {}}
