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


def _strip_value(name, value):
    if isinstance(value, dict):
        kept, had = {}, False
        for key, item in value.items():
            clean, secret = _strip_value(key, item)
            had = had or secret
            if not secret or isinstance(item, (dict, list)):
                kept[key] = clean
        return kept, had
    if _is_secret(name, value) and not isinstance(value, list):
        return None, True
    if isinstance(value, list):
        kept, had = [], False
        for item in value:
            clean, secret = _strip_value(name, item)
            had = had or secret
            if not secret or isinstance(item, (dict, list)):
                kept.append(clean)
        return kept, had
    return value, False


def strip_snapshot(snapshot):
    data = dict(snapshot or {})
    accounts, relink = strip_accounts(data.get("accounts"))
    cleaned = {}
    for key, value in data.items():
        if key == "accounts":
            continue
        clean, _secret = _strip_value(key, value)
        # Drop whole credential containers if every meaningful field was secret;
        # keep harmless metadata such as selected Page name/id for relink guidance.
        cleaned[key] = clean
    cleaned["accounts"] = accounts
    return cleaned, relink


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


# ── نسخة مشفرة بكلمة سر المستخدم (encrypt-then-MAC, stdlib only) ──
# scrypt KDF + HMAC-SHA256 counter keystream + HMAC tag. كلمة السر لا تُحفظ
# ولا تُسجل. المحتوى نفسه نسخة backup.create العادية (الأسرار مجردة أصلاً).
import hashlib
import hmac
import secrets as _secrets
import tempfile

ENC_MAGIC = b"SCENC1\n"


def _derive(password, salt):
    master = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=1,
                            dklen=64, maxmem=128 * 1024 * 1024)
    enc_key = hmac.new(master, b"socialcounter-enc", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"socialcounter-mac", hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(key, nonce, length):
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(key, nonce + counter.to_bytes(8, "big"),
                            hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def encrypt_bytes(data, password):
    salt, nonce = _secrets.token_bytes(16), _secrets.token_bytes(16)
    enc_key, mac_key = _derive(password, salt)
    stream = _keystream(enc_key, nonce, len(data))
    cipher = bytes(a ^ b for a, b in zip(data, stream))
    header = ENC_MAGIC + salt + nonce
    tag = hmac.new(mac_key, header + cipher, hashlib.sha256).digest()
    return header + tag + cipher


def decrypt_bytes(blob, password):
    if not blob.startswith(ENC_MAGIC) or len(blob) < len(ENC_MAGIC) + 64:
        raise ValueError("الملف مش نسخة Social Counter مشفرة")
    offset = len(ENC_MAGIC)
    salt, nonce = blob[offset:offset + 16], blob[offset + 16:offset + 32]
    tag, cipher = blob[offset + 32:offset + 64], blob[offset + 64:]
    enc_key, mac_key = _derive(password, salt)
    expected = hmac.new(mac_key, blob[:offset + 32] + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("كلمة سر النسخة غلط أو الملف اتعدل")
    stream = _keystream(enc_key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream))


def create_encrypted(password, confirm_sensitive=False, folder=None):
    """نسخة مشفرة لمساحة المستخدم الحالية. الأسرار مجردة قبل التشفير."""
    if not confirm_sensitive:
        return {"ok": False, "needsConfirmation": True,
                "message": "أكد إنك فاهم: النسخة فيها بياناتك، وكلمة السر لو ضاعت مفيش استرجاع"}
    if len(password or "") < 10:
        return {"ok": False, "message": "كلمة سر النسخة لازم 10 حروف على الأقل"}
    folder = folder or store.workspace_folder()
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        zip_path, relink, missing = create(folder=tmp)
        with open(zip_path, "rb") as handle:
            raw = handle.read()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(folder, f"{PREFIX}encrypted-{stamp}.scbackup")
    with open(dest, "wb") as handle:
        handle.write(encrypt_bytes(raw, password))
    return {"ok": True, "path": dest, "relink": relink, "missing": missing,
            "secretsIncluded": False,
            "message": "اتعملت نسخة مشفرة؛ مفاتيح/توكنز/باسوردات مش جواها"}


def restore_encrypted(path, password, confirm_sensitive=False):
    if not confirm_sensitive:
        return {"ok": False, "needsConfirmation": True,
                "message": "الاستعادة هتستبدل بيانات مساحتك الحالية؛ أكد الأول"}
    try:
        with open(path, "rb") as handle:
            raw = decrypt_bytes(handle.read(), password or "")
    except (OSError, ValueError) as error:
        return {"ok": False, "message": str(error)}
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "restore.zip")
        with open(zip_path, "wb") as handle:
            handle.write(raw)
        report = restore(zip_path, folder=store.workspace_folder())
    return {"ok": True, **report}
