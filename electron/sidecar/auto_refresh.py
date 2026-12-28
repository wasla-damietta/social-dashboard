"""التحديث الدوري للأرقام: كل كام ساعة يقرا أرقام المنصات ويقول إيه اللي اتغيّر.

التنبيه مش بيتبعت من هنا — بيتحفظ في data.json وchat_actions.alerts() بيطلّعه
كفقاعة في الشات مرة واحدة، عشان المستخدم يشوف «الرقم زاد» من غير ما يفتح التقارير.
"""
import threading
import time

import app_log
import content_api
import local_auth
from providers import store

DEFAULT_HOURS = 6
FIELDS = [("followers", "متابع"), ("views", "مشاهدة"), ("posts", "بوست"),
          ("likes", "لايك"), ("comments", "كومنت")]
_state = {"thread": None, "stop": False}


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _settings(data):
    saved = data.get("auto_refresh") if isinstance(data.get("auto_refresh"), dict) else {}
    return {"enabled": bool(saved.get("enabled", True)),
            "hours": float(saved.get("hours") or DEFAULT_HOURS),
            "last_run": float(saved.get("last_run") or 0)}


def status(_payload=None):
    data = _snapshot()
    conf = _settings(data)
    last = conf["last_run"]
    nxt = (last + conf["hours"] * 3600) if last else 0
    return {"ok": True, "enabled": conf["enabled"], "hours": conf["hours"],
            "lastRun": time.strftime("%Y-%m-%d %H:%M", time.localtime(last)) if last else "",
            "nextRun": time.strftime("%Y-%m-%d %H:%M", time.localtime(nxt)) if nxt else "بعد أول تشغيل",
            "due": bool(conf["enabled"] and (not last or time.time() >= nxt)),
            "changes": len((data.get("stat_changes") or {}).get("items") or [])}


def set_settings(payload):
    payload = payload or {}
    data = _snapshot()
    saved = data.get("auto_refresh") if isinstance(data.get("auto_refresh"), dict) else {}
    if "enabled" in payload:
        saved["enabled"] = bool(payload.get("enabled"))
    if payload.get("hours"):
        try:
            hours = float(payload["hours"])
        except (TypeError, ValueError):
            return {"ok": False, "message": "عدد الساعات مش رقم"}
        saved["hours"] = max(0.25, min(168, hours))
    data["auto_refresh"] = saved
    store.save_snapshot(data)
    app_log.log("auto_refresh.set", enabled=saved.get("enabled"), hours=saved.get("hours"))
    return status({})


def _numbers(data, key):
    row = ((data.get("stats") or {}).get(key) or {})
    return {name: row.get(name) for name, _label in FIELDS}


def run(payload=None):
    """يقرا الأرقام دلوقتي، ويسجّل الفروق اللي حصلت من آخر قراءة."""
    force = bool((payload or {}).get("force"))
    data = _snapshot()
    conf = _settings(data)
    if not force and not conf["enabled"]:
        return {"ok": False, "message": "التحديث الدوري متوقف"}
    before = {key: _numbers(data, key) for key in (data.get("stats") or {})}
    result = content_api.refresh({})
    data = _snapshot()
    changes = []
    for key, numbers in (data.get("stats") or {}).items():
        old = before.get(key) or {}
        platform = (key or "").split("#")[0]
        name = (numbers.get("handle") or platform)
        for field, label in FIELDS:
            new_value, old_value = numbers.get(field), old.get(field)
            if isinstance(new_value, (int, float)) and isinstance(old_value, (int, float)) \
                    and new_value != old_value:
                diff = new_value - old_value
                changes.append({"key": key, "platform": platform, "name": name,
                                "field": field, "label": label,
                                "from": old_value, "to": new_value, "diff": diff})
    saved = data.get("auto_refresh") if isinstance(data.get("auto_refresh"), dict) else {}
    saved["last_run"] = time.time()
    data["auto_refresh"] = saved
    if changes:
        pending = (data.get("stat_changes") or {}).get("items") or []
        data["stat_changes"] = {"ts": time.time(), "items": (pending + changes)[-40:]}
    store.save_snapshot(data)
    app_log.log("auto_refresh.run", changes=len(changes), force=force)
    return {"ok": True, "changes": changes, "count": len(changes),
            "failed": [row.get("key") for row in (result.get("results") or []) if not row.get("ok")],
            "status": status({})}


def take_changes(_payload=None):
    """بيرجّع التغييرات المعلّقة ويفضّيها (بعد ما الشات يعرضها)."""
    data = _snapshot()
    pending = (data.get("stat_changes") or {}).get("items") or []
    if pending:
        data["stat_changes"] = {"ts": time.time(), "items": []}
        store.save_snapshot(data)
    return {"ok": True, "items": pending}


def _loop():
    """خيط خفيف: كل ٥ دقايق يشوف إذا الميعاد جه."""
    while not _state["stop"]:
        try:
            # مفيش تحديث خلفي من غير مستخدم محلي داخل ومساحته مفعّلة.
            if not store.workspace_id() or not local_auth.workspace_session_active():
                raise RuntimeError("no active local user")
            conf = _settings(_snapshot())
            if conf["enabled"] and (not conf["last_run"] or
                                    time.time() >= conf["last_run"] + conf["hours"] * 3600):
                run({})
        except RuntimeError:
            pass
        except Exception as error:  # noqa: BLE001 - الخيط ميفشلش التطبيق
            app_log.log("auto_refresh.loop.error", error=str(error)[:160])
        for _ in range(60):     # ٥ دقايق على شكل ثواني عشان الإيقاف يبقى سريع
            if _state["stop"]:
                return
            time.sleep(5)


def start():
    if _state["thread"] and _state["thread"].is_alive():
        return
    _state["stop"] = False
    _state["thread"] = threading.Thread(target=_loop, daemon=True)
    _state["thread"].start()
    app_log.log("auto_refresh.start")
