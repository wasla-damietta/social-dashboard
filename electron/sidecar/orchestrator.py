"""الأوركستريتور المحلي — مرحلة 1.

أمر واحد من المستخدم → خطة بمساعدين (بنداء مزوّد حقيقي) → كل مساعد ينفّذ خطوته →
دمج النتائج في ملف Markdown واحد → حفظه في مكتبة الميديا. مفيش سيرفر ولا طابور خارجي.
"""
import json
import os
import queue
import threading
import time
import uuid

import app_log
from providers import PROVIDERS, store
from providers.router import Router

import memory as memory_store
import settings_api

ROLES = {
    "researcher": ("AI RESEARCHER", "باحث يجمع الحقائق والنقاط المهمة بإيجاز، من غير حشو."),
    "writer": ("AI WRITER", "كاتب يصيغ النتيجة نص نهائي جاهز للنشر بلغة عربية واضحة."),
    "reviewer": ("AI REVIEWER", "مراجع يتحقق من الدقة والوضوح ويصحّح الأخطاء."),
    "programmer": ("AI PROGRAMMER", "مبرمج يكتب كود أو يصلّحه مع شرح قصير."),
}

_STOP = set()

# حدود صارمة لكل مهمة — أي حد بيتخطاه يوقف المهمة فورًا
LIMITS = {
    "attempts_per_step": 2,      # محاولات لكل خطوة
    "calls_per_task": 6,         # أقصى عدد نداءات للمزوّد في المهمة
    "seconds_per_task": 600,     # أقصى زمن للمهمة
}
_QUEUE = None
_WORKER = None
_LOCK = threading.Lock()


def _worker_loop(jobs):
    while True:
        task_id = jobs.get()
        try:
            run(task_id)
        except Exception as error:  # noqa: BLE001 - العامل مايقفش أبداً
            app_log.log("orchestrator.workerError", task=task_id, error=str(error)[:120])
        finally:
            jobs.task_done()


def _ensure_worker():
    """عامل واحد بياخد المهام بالترتيب — طابور محلي حقيقي بدون سيرفر."""
    global _QUEUE, _WORKER
    with _LOCK:
        if _QUEUE is None:
            _QUEUE = queue.Queue()
        if _WORKER is None or not _WORKER.is_alive():
            _WORKER = threading.Thread(target=_worker_loop, args=(_QUEUE,), daemon=True)
            _WORKER.start()
    return _QUEUE


def _enqueue(task_id):
    _ensure_worker().put(task_id)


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
    from server import keys as keys_fn, picks as picks_fn  # noqa: PLC0415
    return Router(PROVIDERS, keys_fn(), free_text=True, picks=picks_fn())


def _ask(router, system, prompt, attempts=3):
    """نداء مزوّد مع إعادة محاولة لو المزوّد المجاني طلب انتظار."""
    last = None
    for _attempt in range(attempts):
        try:
            result = router.text(system, [("user", prompt)])
            return (result.value or "").strip(), result.provider.name, result.cost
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
    system = ("أنت Instinct، المدير العام للمستخدم. تاخد طلبه في سطر، تقسّمه خطوات، "
              "تسلّم كل خطوة للمساعد المناسب، تتابع وتجمّع النتيجة النهائية. "
              "قسّم طلب المستخدم إلى خطوتين أو ثلاث خطوات تنفيذية. "
              "أرجع JSON فقط بالشكل: {\"steps\":[{\"role\":\"researcher|writer|reviewer|programmer\","
              "\"task\":\"...\"}]}. ممنوع أي كلام خارج JSON.")
    try:
        raw, _provider, _cost = _ask(router, system, command)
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


def _assistant_for(role):
    """المساعد المسجّل بالدور ده: أدواته وموديله وشخصيته."""
    try:
        import chats  # noqa: PLC0415
        for item in chats.assistants()["items"]:
            if item.get("role") == role:
                return item
    except Exception:  # noqa: BLE001
        pass
    return {"role": role, "tools": ["chat"], "model": "", "system": ""}


def _run_tool(tool, prompt):
    """تنفيذ أداة حقيقية. الصور بتروح استوديو التوليد؛ النشر مش بيتم تلقائيًا."""
    if tool == "image":
        import studio_api  # noqa: PLC0415
        result = studio_api.generate({"prompt": prompt, "kind": "image"})
        if not result.get("ok"):
            raise RuntimeError(result.get("message") or "توليد الصورة فشل")
        return "صورة اتولدت واتحفظت في المكتبة: " + str(result.get("path") or result.get("file") or "")
    if tool == "video":
        import studio_api  # noqa: PLC0415
        result = studio_api.generate({"prompt": prompt, "kind": "video"})
        if not result.get("ok"):
            raise RuntimeError(result.get("message") or "توليد الفيديو فشل")
        return "فيديو اتولد واتحفظ في المكتبة: " + str(result.get("path") or result.get("file") or "")
    if tool == "publish":
        return "مسودة نشر جاهزة — النشر الفعلي بيحتاج موافقتك من شاشة النشر"
    raise RuntimeError("الأداة دي مش مدعومة في التنفيذ التلقائي")


def _can_read(role, project_id):
    """صلاحية القراءة لكل مساعد على المشروع — الافتراضي مسموح لو مفيش سطر."""
    if not project_id:
        return True
    for row in memory_store.perms()["items"]:
        if row.get("assistant_id") == role and row.get("project_id") == project_id:
            return bool(row.get("can_read"))
    return True


def _project_context(role, project_id):
    """مقتطفات من ذاكرة المشروع — بس لو المساعد مسموح له يقرأ."""
    if not project_id or not _can_read(role, project_id):
        return ""
    found = memory_store.search({"q": ""})["items"]
    notes = [item for item in found if item.get("project_id") == project_id][:5]
    if not notes:
        return ""
    return "\n".join("[" + (item.get("title") or "ذكرى") + "] " + (item.get("body") or "")[:600]
                     for item in notes)


def _progress(task):
    steps = task.get("steps") or []
    done = sum(1 for step in steps if step.get("status") == "done")
    task["progress"] = {"done": done, "total": len(steps)}
    return task


def run(task_id):
    data = _snapshot()
    tasks = _tasks(data)
    task = next((item for item in tasks if item.get("id") == task_id), None)
    if not task:
        return
    _STOP.discard(task_id)
    router = _router()
    task["status"] = "running"
    task["startedAt"] = task.get("startedAt") or time.strftime("%Y-%m-%d %H:%M")
    task["calls"] = int(task.get("calls") or 0)
    task.setdefault("transcript", [])
    deadline = time.time() + LIMITS["seconds_per_task"]
    task["error"] = ""
    _save(data)
    try:
        if not task.get("steps"):
            plan, source = _plan(router, task["command"])
            task["planSource"] = source
            task["steps"] = [{"role": step.get("role") or "writer",
                              "task": step.get("task") or "",
                              "status": "pending", "output": "", "attempts": 0} for step in plan]
            _save(data)
        # أي خطوة كانت «شغالة» وقت التوقف ترجع تنتظر من غير ما نضيّع ناتج اللي خلص
        for step in task["steps"]:
            if step.get("status") == "running":
                step["status"] = "pending"
        _progress(task)
        _save(data)
        context = "\n".join("[%s] %s" % (ROLES.get(step.get("role"), ROLES["writer"])[0], step.get("output"))
                            for step in task["steps"] if step.get("status") == "done" and step.get("output"))
        for index, step in enumerate(task["steps"]):
            if step.get("status") == "done":
                continue
            if task_id in _STOP:
                task["status"] = "stopped"
                task["stoppedAt"] = time.strftime("%Y-%m-%d %H:%M")
                _progress(task)
                _save(data)
                app_log.log("orchestrator.stopped", task=task_id, at=index)
                return
            assistant = _assistant_for(step.get("role"))
            allowed = assistant.get("tools") or ["chat"]
            wanted_tool = step.get("tool") or "chat"
            if wanted_tool not in allowed:
                step["status"] = "failed"
                step["error"] = "الأداة «%s» مش مسموحة للمساعد %s" % (wanted_tool, step.get("role"))
                task["status"] = "failed"
                task["error"] = step["error"]
                task.setdefault("errors", []).append({
                    "step": index, "role": step.get("role"), "at": time.strftime("%Y-%m-%d %H:%M"),
                    "attempts": step.get("attempts"), "message": step["error"]})
                _progress(task)
                _save(data)
                app_log.log("orchestrator.toolDenied", role=step.get("role"), tool=wanted_tool)
                return
            name, persona = ROLES.get(step["role"], ROLES["writer"])
            if assistant.get("system"):
                persona = assistant["system"]
            step["status"] = "running"
            _save(data)
            prompt = step["task"]
            shared = _project_context(step.get("role"), task.get("project_id") or "")
            if shared:
                prompt += "\n\nذاكرة المشروع المتاحة لك:\n" + shared[:3000]
            if context:
                prompt += "\n\nنتائج الخطوات السابقة:\n" + context[:4000]
            if task["calls"] >= LIMITS["calls_per_task"] or time.time() > deadline:
                task["status"] = "stopped"
                task["error"] = "اتخطى حد المهمة (نداءات أو وقت) واتوقفت"
                task.setdefault("errors", []).append({
                    "step": index, "role": step.get("role"), "at": time.strftime("%Y-%m-%d %H:%M"),
                    "attempts": step.get("attempts"), "message": task["error"]})
                _progress(task)
                _save(data)
                app_log.log("orchestrator.limit", task=task_id, calls=task["calls"])
                return
            step["attempts"] = int(step.get("attempts") or 0) + 1
            task["calls"] += 1
            task["transcript"].append({"at": time.strftime("%H:%M:%S"), "from": "manager",
                                       "to": step.get("role"), "kind": "handoff",
                                       "text": (step.get("task") or "")[:400]})
            _save(data)
            try:
                if wanted_tool in ("image", "publish"):
                    text = _run_tool(wanted_tool, prompt)
                    provider = "tool:" + wanted_tool
                else:
                    text, provider, cost = _ask(router, f"أنت {name}. {persona}", prompt)
                step["output"] = text
                step["provider"] = provider
                if cost is not None:
                    step["cost"] = cost
                step["status"] = "done"
                step.pop("error", None)
                context += f"\n[{name}] {text}\n"
                task["transcript"].append({"at": time.strftime("%H:%M:%S"), "from": step.get("role"),
                                           "to": "manager", "kind": "result",
                                           "text": (text or "")[:400]})
            except Exception as error:  # noqa: BLE001 - الخطوة تفشل والمهمة تتحفظ
                step["status"] = "failed"
                step["error"] = str(error) or type(error).__name__
                task["status"] = "failed"
                task["error"] = step["error"]
                task.setdefault("errors", []).append({
                    "step": index, "role": step.get("role"), "at": time.strftime("%Y-%m-%d %H:%M"),
                    "attempts": step["attempts"], "message": step["error"][:300]})
                app_log.log("orchestrator.step", step=index, ok=False, error=step["error"][:120])
                _progress(task)
                _save(data)
                return
            _progress(task)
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
        try:  # ربط الناتج بالذاكرة المشتركة وبمشروع المهمة
            with open(path, encoding="utf-8") as handle:
                body = handle.read()
            memory_store.add_memory({"kind": "task", "title": task["command"][:120],
                                     "body": body[:8000], "task_id": task_id,
                                     "project_id": task.get("project_id") or ""})
            memory_store.link_file({"path": path, "task_id": task_id,
                                    "project_id": task.get("project_id") or "",
                                    "title": task["command"][:120]})
        except Exception as error:  # noqa: BLE001 - الربط مش حرج لنجاح المهمة
            app_log.log("orchestrator.linkError", task=task_id, error=str(error)[:120])
        task["status"] = "done"
        _progress(task)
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
            "project_id": (payload.get("project_id") or "").strip(),
            "status": "queued", "createdAt": time.strftime("%Y-%m-%d %H:%M"),
            "steps": [], "resultPath": "", "error": ""}
    task["progress"] = {"done": 0, "total": 0}
    _tasks(data).insert(0, task)
    _save(data)
    _enqueue(task["id"])
    return {"ok": True, "task": task, "tasks": list_tasks()["items"]}


def list_tasks(_payload=None):
    data = _snapshot()
    rows = sorted(_tasks(data), key=lambda item: item.get("createdAt") or "", reverse=True)
    return {"ok": True, "items": rows[:20]}


def resume(payload):
    """استئناف مهمة واقفة أو فاشلة: الخطوات اللي خلصت بتفضل زي ما هي."""
    task_id = (payload.get("id") or "").strip()
    data = _snapshot()
    task = next((item for item in _tasks(data) if item.get("id") == task_id), None)
    if not task:
        return {"ok": False, "message": "مفيش مهمة بالرقم ده"}
    if task.get("status") in ("running", "queued"):
        return {"ok": True, "message": "شغالة أصلاً", "tasks": list_tasks()["items"]}
    _STOP.discard(task_id)
    for step in task.get("steps") or []:
        if step.get("status") in ("failed", "running", "pending"):
            step["status"] = "pending"
    task["status"] = "queued"
    task["error"] = ""
    task["resumedAt"] = time.strftime("%Y-%m-%d %H:%M")
    _save(data)
    _enqueue(task_id)
    app_log.log("orchestrator.resume", task=task_id)
    return {"ok": True, "tasks": list_tasks()["items"]}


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
