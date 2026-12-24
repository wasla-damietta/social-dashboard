"""الأوركستريتور المحلي — مرحلة 1.

أمر واحد من المستخدم → خطة بمساعدين (بنداء مزوّد حقيقي) → كل مساعد ينفّذ خطوته →
دمج النتائج في ملف Markdown واحد → حفظه في مكتبة الميديا. مفيش سيرفر ولا طابور خارجي.
"""
import json
import os
import threading
import time
import uuid

import app_log
from providers import PROVIDERS, store
from providers.router import Router

import settings_api

ROLES = {
    "researcher": ("AI RESEARCHER", "باحث يجمع الحقائق والنقاط المهمة بإيجاز، من غير حشو."),
    "writer": ("AI WRITER", "كاتب يصيغ النتيجة نص نهائي جاهز للنشر بلغة عربية واضحة."),
    "reviewer": ("AI REVIEWER", "مراجع يتحقق من الدقة والوضوح ويصحّح الأخطاء."),
    "programmer": ("AI PROGRAMMER", "مبرمج يكتب كود أو يصلّحه مع شرح قصير."),
}

_STOP = set()


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _tasks(data):
    rows = data.get("tasks")
    if not isinstance(rows, list):
        rows = data["tasks"] = []
    return rows


def _media_dir():
    base = os.path.join(os.path.expanduser("~"), ".socialcounter", "media", "tasks")
    os.makedirs(base, exist_ok=True)
    return base


def _router():
    from server import keys as keys_fn  # noqa: PLC0415 - تفادي دورة الاستيراد
    return Router(PROVIDERS, keys_fn(), free_text=True)


def _ask(router, system, prompt, attempts=3):
    """نداء مزوّد مع إعادة محاولة لو المزوّد المجاني طلب انتظار."""
    last = None
    for _attempt in range(attempts):
        try:
            result = router.text(system, [("user", prompt)])
            return (result.value or "").strip(), result.provider.name
        except Exception as error:  # noqa: BLE001 - بنعيد بعد الانتظار
            last = error
            message = str(error) or ""
            wait = 20
            for part in message.replace("،", " ").split():
                if part.isdigit() and len(part) <= 3:
                    wait = min(int(part) + 3, 60)
                    break
            if "استنى" in message or "كل" in message:
                time.sleep(wait)
                continue
            raise
    raise last


def _plan(router, command):
    """خطة من خطوتين على الأقل. لو الموديل مش متاح، خطة ثابتة شغالة."""
    system = ("أنت AI MANAGER. قسّم طلب المستخدم إلى خطوتين أو ثلاث خطوات تنفيذية. "
              "أرجع JSON فقط بالشكل: {\"steps\":[{\"role\":\"researcher|writer|reviewer|programmer\","
              "\"task\":\"...\"}]}. ممنوع أي كلام خارج JSON.")
    try:
        raw, _provider = _ask(router, system, command)
        start, end = raw.find("{"), raw.rfind("}")
        parsed = json.loads(raw[start:end + 1]) if start >= 0 and end > start else {}
        steps = [step for step in parsed.get("steps") or []
                 if isinstance(step, dict) and (step.get("task") or "").strip()]
        if len(steps) >= 2:
            return steps[:2], "model"
    except Exception as error:  # noqa: BLE001 - الخطة البديلة مضمونة
        app_log.log("orchestrator.planFallback", error=str(error)[:120])
    return [{"role": "researcher", "task": "اجمع أهم النقاط والمعلومات عن: " + command},
            {"role": "writer", "task": "اكتب النتيجة النهائية المنظمة عن: " + command}], "fallback"


def run(task_id):
    data = _snapshot()
    tasks = _tasks(data)
    task = next((item for item in tasks if item.get("id") == task_id), None)
    if not task:
        return
    router = _router()
    task["status"] = "running"
    _save(data)
    try:
        plan, source = _plan(router, task["command"])
        task["planSource"] = source
        task["steps"] = [{"role": step.get("role") or "writer",
                          "task": step.get("task") or "",
                          "status": "pending", "output": ""} for step in plan]
        _save(data)
        context = ""
        for index, step in enumerate(task["steps"]):
            if task_id in _STOP:
                task["status"] = "stopped"
                _save(data)
                return
            name, persona = ROLES.get(step["role"], ROLES["writer"])
            step["status"] = "running"
            _save(data)
            prompt = step["task"]
            if context:
                prompt += "\n\nنتائج الخطوات السابقة:\n" + context[:4000]
            try:
                text, provider = _ask(router, f"أنت {name}. {persona}", prompt)
                step["output"] = text
                step["provider"] = provider
                step["status"] = "done"
                context += f"\n[{name}] {text}\n"
            except Exception as error:  # noqa: BLE001 - الخطوة تفشل وتكمل
                step["status"] = "failed"
                step["output"] = str(error) or type(error).__name__
                app_log.log("orchestrator.step", step=index, ok=False, error=step["output"][:120])
                _save(data)
                task["status"] = "failed"
                task["error"] = step["output"]
                _save(data)
                return
            _save(data)

        lines = ["# " + task["command"], "",
                 "> نفّذها المدير العام عبر " + str(len(task["steps"])) + " خطوات · " + time.strftime("%Y-%m-%d %H:%M"), ""]
        for step in task["steps"]:
            name = ROLES.get(step["role"], ROLES["writer"])[0]
            lines += [f"## {name}", "", step["output"] or "—", ""]
        path = os.path.join(_media_dir(), task_id + ".md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
        task["resultPath"] = path
        task["status"] = "done"
        task["finishedAt"] = time.strftime("%Y-%m-%d %H:%M")
        _save(data)
        app_log.log("orchestrator.done", task=task_id, steps=len(task["steps"]))
    except Exception as error:  # noqa: BLE001 - الخطأ بيرجع للمهمة
        task["status"] = "failed"
        task["error"] = str(error) or type(error).__name__
        _save(data)
        app_log.log("orchestrator.error", task=task_id, error=task["error"][:160])


def start(payload):
    command = (payload.get("command") or "").strip()
    if not command:
        return {"ok": False, "message": "اكتب الأمر الأول"}
    data = _snapshot()
    task = {"id": "task-" + uuid.uuid4().hex[:10], "command": command[:500],
            "status": "queued", "createdAt": time.strftime("%Y-%m-%d %H:%M"),
            "steps": [], "resultPath": "", "error": ""}
    _tasks(data).insert(0, task)
    _save(data)
    threading.Thread(target=run, args=(task["id"],), daemon=True).start()
    return {"ok": True, "task": task, "tasks": list_tasks()["items"]}


def list_tasks(_payload=None):
    data = _snapshot()
    rows = sorted(_tasks(data), key=lambda item: item.get("createdAt") or "", reverse=True)
    return {"ok": True, "items": rows[:20]}


def stop(payload):
    task_id = (payload.get("id") or "").strip()
    if not task_id:
        return {"ok": False, "message": "مفيش مهمة"}
    _STOP.add(task_id)
    data = _snapshot()
    for task in _tasks(data):
        if task.get("id") == task_id and task.get("status") in ("queued", "running"):
            task["status"] = "stopping"
    _save(data)
    app_log.log("orchestrator.stop", task=task_id)
    return {"ok": True, "tasks": list_tasks()["items"]}


def recover():
    """أي مهمة كانت شغالة والسايدكار اتقفل في نصها تتعلّم «اتقطعت» بدل ما تفضل شغالة للأبد."""
    data = _snapshot()
    changed = False
    for task in _tasks(data):
        if task.get("status") in ("running", "queued", "stopping"):
            task["status"] = "interrupted"
            task["error"] = "اتقطعت لأن المحرك اتقفل في نص التنفيذ"
            changed = True
    if changed:
        _save(data)
