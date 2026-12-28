"""إعدادات التطبيق: مسارات، بروفايلات، نسخ احتياطي، وتشخيص.

كل المنطق الثقيل موجود في موديولات بايثون القديمة (providers/store.py،
providers/backup.py، app_log.py) — هنا بس بنعرّضه للواجهة.
"""
import os
import sys
import time

import app_log
from providers import backup, store


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save_snapshot(data):
    store.save_snapshot(data)


def _version():
    try:
        import version as version_module
        return getattr(version_module, "VERSION", "") or ""
    except Exception:  # noqa: BLE001 - الإصدار مش حرج
        return ""


def _default_downloads():
    home = os.path.expanduser("~")
    candidate = os.path.join(home, "Downloads")
    return candidate if os.path.isdir(candidate) else home


def _profiles(snapshot):
    items = snapshot.get("profiles")
    if not isinstance(items, list) or not items:
        items = [{"id": "shared", "name": "حساباتي"}]
    return items


def state():
    snapshot = _snapshot()
    return {
        "ok": True,
        "version": _version(),
        "platform": sys.platform,
        "dataDir": store.workspace_folder(),
        "downloadDir": snapshot.get("downloadDir") or _default_downloads(),
        "profile": snapshot.get("activeProfile") or "shared",
        "profiles": [p for p in _profiles(snapshot) if p.get("id") == (snapshot.get("activeProfile") or "shared")] or _profiles(snapshot)[:1],
        "logPath": app_log.path(),
        "snapshotPath": store.snapshot_path(),
    }


def set_download_dir(payload):
    target = (payload.get("path") or "").strip()
    if not target:
        return {"ok": False, "message": "اختار مجلد الأول"}
    if not os.path.isdir(target):
        return {"ok": False, "message": "المجلد مش موجود على الجهاز"}
    snapshot = _snapshot()
    snapshot["downloadDir"] = target
    _save_snapshot(snapshot)
    app_log.log("settings.downloadDir", path=target[:120])
    return {"ok": True, "downloadDir": target}


def set_profile(payload):
    wanted = (payload.get("id") or "").strip()
    snapshot = _snapshot()
    ids = [item.get("id") for item in _profiles(snapshot)]
    if wanted not in ids:
        return {"ok": False, "message": "البروفايل مش موجود"}
    snapshot["activeProfile"] = wanted
    _save_snapshot(snapshot)
    app_log.log("settings.profile", profile=wanted)
    return {"ok": True, "profile": wanted}


def add_profile(payload):
    name = (payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "message": "اكتب اسم للبروفايل"}
    snapshot = _snapshot()
    items = _profiles(snapshot)
    new_id = "p%d" % (int(time.time() * 1000) % 10 ** 9)
    items.append({"id": new_id, "name": name[:40]})
    snapshot["profiles"] = items
    snapshot["activeProfile"] = new_id
    _save_snapshot(snapshot)
    app_log.log("settings.profileAdd", profile=new_id)
    return {"ok": True, "id": new_id, "profiles": items, "profile": new_id}


def backups():
    folder = store.workspace_folder()
    items = []
    try:
        names = sorted(os.listdir(folder), reverse=True)
    except OSError:
        names = []
    for name in names:
        if not (name.startswith(backup.PREFIX) and name.endswith(backup.SUFFIX)):
            continue
        full = os.path.join(folder, name)
        try:
            meta = backup.read_meta(full) or {}
            size = os.path.getsize(full)
        except OSError:
            continue
        items.append({"name": name, "path": full, "size": size,
                      "createdAt": meta.get("created_at") or "",
                      "media": len(meta.get("media") or []),
                      "accounts": len((meta.get("snapshot") or {}).get("accounts") or {})})
    return {"ok": True, "items": items, "folder": folder}


def create_backup(_payload):
    snapshot = _snapshot()
    folder = store.workspace_folder()
    os.makedirs(folder, exist_ok=True)
    try:
        result = backup.create(snapshot=snapshot, folder=folder)
    except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
        return {"ok": False, "message": str(error) or type(error).__name__}
    app_log.log("backup.create", path=str(result[0])[:120])
    data = backups()
    data["message"] = "اتعملت نسخة احتياطية"
    return data


def restore_backup(payload):
    path = (payload.get("path") or "").strip()
    if not path or not os.path.isfile(path):
        return {"ok": False, "message": "ملف النسخة مش موجود"}
    try:
        result = backup.restore(path)
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "message": str(error) or type(error).__name__}
    app_log.log("backup.restore", path=path[:120])
    return {"ok": True, "message": "اترجع من النسخة الاحتياطية", "result": result}


def diagnostics(_payload=None):
    try:
        lines = app_log.tail(120)
    except Exception:  # noqa: BLE001
        lines = []
    text = "\n".join(lines) if isinstance(lines, list) else str(lines or "")
    try:
        report = app_log.report()
    except Exception as error:  # noqa: BLE001
        report = {"error": str(error) or type(error).__name__}
    return {"ok": True, "logPath": app_log.path(), "tail": text,
            "report": report, "state": state()}
