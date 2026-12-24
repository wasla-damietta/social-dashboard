"""لوحة التحكم التشغيلية: أرقام حقيقية من المحرك بس — وأي رقم مش معروف يظهر «—»."""
import time

import app_log
import orchestrator
import settings_api
from providers import PROVIDERS, probe


def _cost_summary(items):
    """التكلفة من أسعار المزوّدين الحقيقية: خطوة بمزوّد بيرجّع usage = رقم حقيقي،
    وغيرها بيتحسب صفر — بنقول كام خطوة اتسعرت وكام لأ بدل ما نخترع رقم."""
    total = 0.0
    priced = 0
    unknown = 0
    for task in items:
        for step in task.get("steps") or []:
            if step.get("status") != "done":
                continue
            cost = step.get("cost")
            if isinstance(cost, (int, float)):
                total += float(cost)
                priced += 1
            else:
                unknown += 1
    if not priced:
        return {"known": False, "value": None, "priced": 0, "unknown": unknown,
                "note": "مفيش خطوة اتسعرت لحد الآن — الأسعار بتتحسب لما مزوّد يرجّع استهلاك التوكنز"}
    note = "%d خطوة بسعر حقيقي" % priced
    if unknown:
        note += " · %d خطوة على مزوّد مجاني من غير تسعيرة" % unknown
    return {"known": True, "value": "$%.4f" % total, "priced": priced,
            "unknown": unknown, "note": note}


def _tasks_summary():
    items = orchestrator.list_tasks()["items"]
    counts = {"running": 0, "queued": 0, "done": 0, "failed": 0, "stopped": 0, "interrupted": 0}
    calls = 0
    steps_done = 0
    for task in items:
        status = task.get("status") or "queued"
        if status == "stopping":
            status = "running"
        counts[status] = counts.get(status, 0) + 1
        calls += int(task.get("calls") or 0)
        steps_done += int((task.get("progress") or {}).get("done") or 0)
    return {"counts": counts, "calls": calls, "stepsDone": steps_done, "total": len(items),
            "cost": _cost_summary(items)}


def _providers_summary():
    from server import provider_payload  # noqa: PLC0415 - تفادي دورة الاستيراد
    items = provider_payload()
    connected = [item for item in items if (item.get("keys") or [])]
    live = [item for item in items if item.get("ready")]
    return {"total": len(items), "connected": len(connected), "live": len(live),
            "connectedNames": [item["name"] for item in connected][:12]}


def _logs():
    try:
        lines = app_log.tail(200) or []
    except Exception:  # noqa: BLE001
        lines = []
    if not isinstance(lines, list):
        lines = str(lines).splitlines()
    errors = [line for line in lines if ("error" in line.lower() or "failed" in line.lower()
                                         or "ok=False" in line)]
    return {"activity": lines[-15:][::-1], "errors": errors[-10:][::-1],
            "path": app_log.path()}


def panel(_payload=None):
    tasks = _tasks_summary()
    providers = _providers_summary()
    logs = _logs()
    services = []
    for item in provider_payload_safe():
        services.append({"name": item.get("name"), "ready": bool(item.get("ready")),
                         "connected": bool(item.get("keys")),
                         "lastTest": item.get("lastTest")})
    return {"ok": True, "tasks": tasks, "providers": providers, "logs": logs,
            "services": services, "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "cost": tasks.get("cost") or {"known": False, "value": None,
                                          "note": "مفيش تسعيرة لسه"}}


def provider_payload_safe():
    try:
        from server import provider_payload  # noqa: PLC0415
        return provider_payload()
    except Exception:  # noqa: BLE001
        return []
