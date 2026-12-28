"""البلجينات: كل إضافات النشر الحقيقية من plugins/ + الإضافات الوصفية المحفوظة.

مفيش تنفيذ كود جديد هنا: القايمة من plugins.PLUGINS، والإضافة الوصفية بتتحقق
بـ plugins.custom.parse_spec/JsonPlugin، والتشغيل/الإيقاف والمفاتيح في data.json.
"""
import json

import app_log
from providers import store
from plugins import PLUGINS
from plugins.base import Plugin
from plugins.custom import TEMPLATE, JsonPlugin, parse_spec

import publish_api


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _custom(data):
    found = {}
    for spec in data.get("custom_plugins") or []:
        try:
            plugin = JsonPlugin(parse_spec(json.dumps(spec)))
        except Exception:  # noqa: BLE001 - مواصفة قديمة/غلط تتخطى
            continue
        found[plugin.key] = plugin
    return found


def _row(key, plugin, data, off, custom):
    creds = publish_api._creds(data, key)
    missing = [label for name, label, _secret in plugin.fields if not (creds or {}).get(name)]
    ok, message = plugin.check_permission(creds) if hasattr(plugin, "check_permission") else (True, "")
    return {
        "key": key, "name": plugin.name, "icon": getattr(plugin, "icon", "◆"),
        "auth": getattr(plugin, "auth", "token"), "state": getattr(plugin, "state", "ready"),
        "mode": getattr(plugin, "mode_label", ""), "canRead": bool(getattr(plugin, "read", None)),
        "canProbe": plugin.probe.__func__ is not Plugin.probe if hasattr(plugin, "probe") else False,
        "permission": {"ok": ok, "message": message},
        "kind": getattr(plugin, "kind", ""),
        "media": bool(getattr(plugin, "media", False)),
        "limit": getattr(plugin, "limit", 0), "help": getattr(plugin, "help", ""),
        "fields": [{"name": name, "label": label, "secret": secret}
                   for name, label, secret in plugin.fields],
        "configured": plugin.ready(creds), "missing": missing,
        "enabled": key not in off, "custom": custom,
    }


def check(payload):
    """فحص صلاحية بلجن واحد + قراءة أرقامه لو بلجن قراءة."""
    key = ((payload or {}).get("key") or "").strip()
    plugin = PLUGINS.get(key) or _custom(_snapshot()).get(key)
    if plugin is None:
        return {"ok": False, "message": "البلجن مش موجود"}
    data = _snapshot()
    creds = publish_api._creds(data, key)
    ok, message = plugin.check_permission(creds)
    out = {"ok": ok, "key": key, "name": plugin.name, "message": message}
    if ok and (payload or {}).get("read") and hasattr(plugin, "read"):
        try:
            out["data"] = plugin.read(creds)
        except Exception as error:  # noqa: BLE001 - السبب بيرجع بالحرف
            out["ok"] = False
            out["message"] = str(error)[:200]
    app_log.log("plugins.check", key=key, ok=out["ok"])
    return out


def plugins(_payload=None):
    data = _snapshot()
    off = set(data.get("plugin_off") or [])
    rows = [_row(key, plugin, data, off, False) for key, plugin in PLUGINS.items()]
    for key, plugin in _custom(data).items():
        rows.append(_row(key, plugin, data, off, True))
    rows.sort(key=lambda row: (row["custom"], row["name"]))
    return {"ok": True, "items": rows, "count": len(rows),
            "enabled": sum(1 for row in rows if row["enabled"]),
            "configured": sum(1 for row in rows if row["configured"]),
            "template": TEMPLATE}


def toggle(payload):
    key = (payload.get("key") or "").strip()
    if not key:
        return {"ok": False, "message": "مفيش بلجين"}
    data = _snapshot()
    off = [item for item in (data.get("plugin_off") or []) if item != key]
    if not payload.get("enabled", True):
        off.append(key)
    data["plugin_off"] = off
    _save(data)
    app_log.log("plugins.toggle", plugin=key, enabled=bool(payload.get("enabled", True)))
    return plugins()


def add(payload):
    spec = payload.get("spec")
    if isinstance(spec, str):
        raw = spec
    else:
        raw = json.dumps(spec or {}, ensure_ascii=False)
    try:
        plugin = JsonPlugin(parse_spec(raw))
    except Exception as error:  # noqa: BLE001 - رسالة التحقق بترجع للمستخدم
        return {"ok": False, "message": str(error) or "المواصفة مش مظبوطة"}
    data = _snapshot()
    kept = []
    for item in data.get("custom_plugins") or []:
        try:
            if JsonPlugin(parse_spec(json.dumps(item))).key == plugin.key:
                continue
        except Exception:  # noqa: BLE001
            pass
        kept.append(item)
    kept.append(json.loads(raw))
    data["custom_plugins"] = kept
    _save(data)
    app_log.log("plugins.add", plugin=plugin.key)
    result = plugins()
    result["key"] = plugin.key
    return result


def delete(payload):
    key = (payload.get("key") or "").strip()
    data = _snapshot()
    kept = []
    for item in data.get("custom_plugins") or []:
        try:
            if JsonPlugin(parse_spec(json.dumps(item))).key == key:
                continue
        except Exception:  # noqa: BLE001
            pass
        kept.append(item)
    data["custom_plugins"] = kept
    _save(data)
    app_log.log("plugins.delete", plugin=key)
    return plugins()


def disconnect(payload):
    """فصل بيانات ربط بلجن من مساحة المستخدم الحالي من غير حذف البلجن نفسه."""
    key = ((payload or {}).get("key") or "").strip()
    if not key:
        return {"ok": False, "message": "مفيش بلجين"}
    data = _snapshot()
    publishers = data.get("publishers") if isinstance(data.get("publishers"), dict) else {}
    existed = key in publishers
    publishers.pop(key, None)
    data["publishers"] = publishers
    _save(data)
    app_log.log("plugins.disconnect", plugin=key, existed=existed)
    result = plugins()
    result["disconnected"] = key
    return result
