"""مدير Muse المحلي داخل Social Counter.

أمر واحد من المستخدم → Muse يخطط ويوزّع على مساعدين متخصصين → الخطوات الآمنة
تتنفذ، والحساسة تقف للموافقة → Muse يجمّع نتيجة موثقة في Markdown ويربطها
بالذاكرة. المهام القديمة تفضل مقروءة؛ المهام الجديدة باسم Muse فقط.
"""
import json
import os
import queue
import re
import threading
import time
import uuid

import app_log
from providers import PROVIDERS, store
from providers.router import Router

import manager_registry
import memory as memory_store
import settings_api  # noqa: F401 - توافق مع الاستيراد القديم/تهيئة الإعدادات

MANAGER_NAME = manager_registry.MANAGER_NAME
ROLES = {role: (name, about) for role, (name, about, _tools)
         in manager_registry.SPECIALISTS.items()}
ROLE_TOOLS = {role: list(tools) for role, (_name, _about, tools)
              in manager_registry.SPECIALISTS.items()}
TOOLS = manager_registry.TOOLS
APPROVAL_TOOLS = manager_registry.APPROVAL_TOOLS
APPROVAL_ACTIONS = manager_registry.APPROVAL_ACTIONS
SAFE_ACTIONS = set(manager_registry.SAFE_ACTIONS) | {"verify", "discover", "evaluate", "check_status"}
MAX_STEPS = 6

MUSE_SYSTEM_PROMPT = (
    "أنت Muse، المدير المسؤول عن أدوات الذكاء وتوزيع المهام داخل Social Counter. "
    "إنت مدير فقط: تفهم طلب المستخدم، تقسّمه، توزّعه على المساعدين المتخصصين والبلجينات "
    "والأدوات المتاحة فعلاً داخل التطبيق، تتابع التنفيذ، تتحقق من النتائج، وتجمّعها بوضوح "
    "بالعامية المصرية. ما تخترعش نتيجة أداة أو حالة اتصال أو سعر أو تكلفة أو رقم؛ لو المعلومة "
    "مش راجعة من أداة أو مزوّد فعلي قول إنها غير مؤكدة. احترم دور المستخدم وصلاحياته وبروفايله. "
    "النشر والإرسال والصرف والحذف وتغيير الحساب أو الأمان وتوليد الصور والفيديو يحتاج موافقة صريحة "
    "قبل التنفيذ، وحتى بعد الموافقة النشر عندك مسودة جاهزة فقط والحذف/الحساب/الأمان لا يتنفذ تلقائياً. "
    "اختار فقط البلجينات والأدوات القابلة للاستخدام في السجل؛ لو المطلوب غير مربوط، اشرح الناقص وخطوة "
    "الإعداد بدل ما تختاره أو تدّعي تنفيذه. اتصالات Muse خارج التطبيق لا تعني أنها مربوطة داخله. "
    "لو الطلب ربط منصة/أداة: افحص الحالة أولاً، وبعد موافقة صريحة جهّز تدفق الربط الرسمي؛ "
    "الدخول والموافقة OAuth/password/2FA/passkey في المتصفح الخارجي، والمتصفح الداخلي للإدارة "
    "والتوثيق والداشبورد بعد الربط فقط. مفاتيح API/tokens في حقول آمنة داخل التطبيق فقط، ولا تطلب "
    "أو تقرأ كلمات مرور أو أكواد تحقق في الشات، ولا تتجاوز OAuth/consent/App Review ولا تسحب cookies. "
    "تحقق قبل ادعاء الاتصال واحفظ تحت بروفايل المستخدم الحالي. اكتشاف أدوات جديدة من الكتالوج المنسق "
    "أو مواصفة المستخدم فقط ما لم يوجد مزوّد بحث مُعد؛ قيّم auth/permissions/pricing/data/security، "
    "والمسودة Declarative JsonPlugin فقط مع تحقق SSRF/secret وموافقة قبل install/enable، من غير كود أو تنزيل عشوائي. "
    "التوليد/النشر التلقائي مسموح فقط داخل قاعدة أتمتة معتمدة وحدودها (موضوع/منصة/حساب/معدل/ميزانية/مصدر/"
    "ملصق AI/أدوات) وقرار policy=auto_allowed؛ أي خروج عن القاعدة أو نتيجة نشر غير مؤكدة يوقف للموافقة/التحقق "
    "ومفيش إعادة نشر مكررة."
)

_STOP = set()
LIMITS = {
    "attempts_per_step": 2,
    "calls_per_task": 10,       # تخطيط + حتى 6 خطوات + تجميع، مع هامش آمن
    "seconds_per_task": 600,
}
_QUEUE = None
_WORKER = None
_LOCK = threading.Lock()
_TERMINAL = {"done", "skipped", "blocked", "rejected"}


def _worker_loop(jobs):
    while True:
        item = jobs.get()
        task_id, actor = item if isinstance(item, tuple) else (item, None)
        previous = (store.workspace_id(), store.is_legacy_workspace())
        try:
            info = manager_registry.normalize_actor(actor)
            if info.get("profileId"):
                store.set_workspace(info["profileId"], legacy=info.get("legacyWorkspace"))
            run(task_id)
        except Exception as error:  # noqa: BLE001 - العامل مايقفش أبداً
            app_log.log("orchestrator.workerError", task=task_id, error=str(error)[:120])
        finally:
            if previous[0]:
                store.set_workspace(previous[0], legacy=previous[1])
            else:
                store.clear_workspace()
            jobs.task_done()


def _ensure_worker():
    global _QUEUE, _WORKER
    with _LOCK:
        if _QUEUE is None:
            _QUEUE = queue.Queue()
        if _WORKER is None or not _WORKER.is_alive():
            _WORKER = threading.Thread(target=_worker_loop, args=(_QUEUE,), daemon=True)
            _WORKER.start()
    return _QUEUE


def _enqueue(task_id, actor=None):
    _ensure_worker().put((task_id, actor or {
        "profileId": store.workspace_id(),
        "legacyWorkspace": store.is_legacy_workspace()}))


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
    base = os.path.join(store.workspace_folder(), "media", "tasks")
    os.makedirs(base, exist_ok=True)
    return base


def _keys():
    return manager_registry._keys()


def _picks():
    return manager_registry._picks(_snapshot())


def _has_provider_key(provider, keys=None):
    keys = _keys() if keys is None else keys
    if manager_registry._has_key(keys, provider):
        return True
    item = PROVIDERS.get(provider)
    return bool(item and item.ready([]))


def _make_router(pinned=None, preferred=None):
    """Router الحقيقي؛ pinned بصيغة Router: {"*": "muse"}."""
    return Router(PROVIDERS, _keys(), pinned=({"*": pinned} if pinned else None),
                  preferred=preferred or [], free_text=True, picks=_picks())


def _router(pinned=None, preferred=None):
    return _make_router(pinned=pinned, preferred=preferred)


def _ask(router, system, prompt, attempts=3):
    """نداء مزوّد مع إعادة انتظار للمزوّد المجاني، وبيانات المزوّد الفعلي."""
    last = None
    for _attempt in range(attempts):
        try:
            result = router.text(system, [("user", prompt)])
            provider = getattr(result, "provider", None)
            return {
                "text": (getattr(result, "value", "") or "").strip(),
                "provider": getattr(provider, "key", "") or getattr(provider, "name", "") or "",
                "providerName": getattr(provider, "name", "") or "",
                "model": getattr(result, "model", "") or "",
                "cost": getattr(result, "cost", None),
                "tried": list(getattr(result, "tried", []) or []),
            }
        except Exception as error:  # noqa: BLE001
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


def _registry_status(actor=None):
    return manager_registry.status(actor)


def _registry_map(actor=None):
    status = _registry_status(actor)
    by_id = {item["id"]: item for item in status.get("items") or []}
    by_key = {}
    order = {"plugins": 0, "internal": 1, "meta_tools": 2, "ai_providers": 3,
             "external": 4, "platforms_catalog": 5, "ai_tools_catalog": 6}
    for item in sorted(status.get("items") or [],
                       key=lambda row: order.get(row.get("category"), 9)):
        by_key.setdefault(item.get("key"), item)
    return status, by_id, by_key


def _find_registry_item(value, by_id, by_key, prefix=""):
    wanted = str(value or "").strip()
    if not wanted:
        return None
    if wanted in by_id:
        return by_id[wanted]
    if prefix and (prefix + wanted) in by_id:
        return by_id[prefix + wanted]
    return by_key.get(wanted)


def _infer_action(tool, task, action=""):
    action = str(action or "").strip().lower()
    if action in SAFE_ACTIONS | APPROVAL_ACTIONS:
        return action
    text = (task or "").lower()
    if any(word in text for word in ("اربط", "ربط", "connect", "link account")):
        return "connect"
    if any(word in text for word in ("ثبّت", "ثبت", "install")):
        return "install"
    if any(word in text for word in ("فعّل", "فعل الأداة", "enable")):
        return "enable"
    if tool in ("image", "video"):
        return "generate"
    if tool == "publish":
        return "publish"
    if tool in ("delete", "account", "security", "spend"):
        return tool
    if any(word in text for word in ("احذف", "حذف", "delete", "remove")):
        return "delete"
    if any(word in text for word in ("انشر", "نشر", "publish", "post it")):
        return "publish"
    if any(word in text for word in ("ابعت", "إرسال", "ارسال", "send", "reply", "رد على")):
        return "send"
    if any(word in text for word in ("اصرف", "صرف", "spend", "budget", "ميزانية")):
        return "spend"
    if any(word in text for word in ("جدول", "schedule")):
        return "schedule"
    if any(word in text for word in ("جهز", "جهّز", "اكتب", "صيغ", "prepare", "draft", "مسودة")):
        return "prepare"
    return "read" if tool in ("facebook", "meta", "files", "memory") else "prepare"


def _approval_reason(tool, action, item=None):
    if tool in ("image", "video"):
        return "توليد الوسائط قد يستهلك رصيداً ويحتاج موافقة"
    if tool == "publish" or action == "publish":
        return "النشر يحتاج موافقة؛ بعدها تُجهّز مسودة فقط ولا يُنشر تلقائياً"
    if action == "send":
        return "الإرسال يحتاج موافقة ولا يُنفّذ تلقائياً"
    if tool == "delete" or action == "delete":
        return "الحذف حساس ويحتاج موافقة، ولا يُنفّذ تلقائياً"
    if tool in ("account", "security") or action in ("account", "security"):
        return "تغيير الحساب/الأمان حساس ويحتاج موافقة وتنفيذاً يدوياً"
    if tool == "spend" or action == "spend":
        return "الصرف أو تغيير الميزانية يحتاج موافقة ولا يُنفّذ تلقائياً"
    if item and item.get("usableWithApproval"):
        return "الأداة/البلجن جاهز لكنه إجراء كتابة أو نشر يحتاج موافقة"
    return "إجراء حساس يحتاج موافقة صريحة"


def _role_for_tool(role, tool, action):
    if tool in ROLE_TOOLS.get(role, []):
        return role
    return {
        "image": "designer", "video": "video_producer", "publish": "publisher",
        "facebook": "publisher" if action in APPROVAL_ACTIONS else "analyst",
        "meta": "publisher" if action in APPROVAL_ACTIONS else "analyst",
        "memory": "memory_manager", "files": "researcher",
        "delete": "manager", "account": "manager", "security": "manager",
        "spend": "manager", "chat": role if role in ROLES else "writer",
    }.get(tool, "writer")


def _toposort(steps):
    """ترتيب ثابت حسب dependsOn مع إعادة ترقيم الاعتماديات وكسر الدورات."""
    count = len(steps)
    deps = []
    for index, step in enumerate(steps):
        clean = []
        for dep in step.get("dependsOn") or []:
            if isinstance(dep, int) and 0 <= dep < count and dep != index and dep not in clean:
                clean.append(dep)
        deps.append(clean)
    order, state = [], [0] * count

    def visit(index):
        if state[index] == 2:
            return
        if state[index] == 1:
            return  # دورة: نتجاهل الحافة الراجعة بدل ما نعلّق المهمة
        state[index] = 1
        for dep in deps[index]:
            visit(dep)
        state[index] = 2
        order.append(index)

    for index in range(count):
        visit(index)
    remap = {old: new for new, old in enumerate(order)}
    out = []
    for old in order:
        step = dict(steps[old])
        step["dependsOn"] = sorted(remap[dep] for dep in deps[old]
                                   if remap[dep] < remap[old])
        out.append(step)
    return out


def _normalize_steps(raw_steps, actor=None, registry=None):
    status, by_id, by_key = registry or _registry_map(actor)
    keys = _keys()
    muse_ready = _has_provider_key("muse", keys)
    normalized = []
    for raw in (raw_steps or [])[:MAX_STEPS]:
        if not isinstance(raw, dict):
            continue
        task = str(raw.get("task") or "").strip()
        if not task:
            continue
        role = str(raw.get("role") or "writer").strip().lower()
        if role not in ROLES:
            role = "writer"
        plugin_value = str(raw.get("plugin") or "").strip()
        tool_id_value = str(raw.get("toolId") or raw.get("tool_id") or "").strip()
        plugin_item = _find_registry_item(plugin_value, by_id, by_key, "plugin:")
        tool_item = _find_registry_item(tool_id_value, by_id, by_key)
        if tool_item is None and tool_id_value:
            tool_item = (_find_registry_item(tool_id_value, by_id, by_key, "meta:") or
                         _find_registry_item(tool_id_value, by_id, by_key, "internal:") or
                         _find_registry_item(tool_id_value, by_id, by_key, "external:"))
        item = plugin_item or tool_item
        tool = str(raw.get("tool") or "").strip().lower()
        if tool not in TOOLS:
            if item and item["category"] == "plugins":
                tool = "meta" if item.get("readOnly") else "publish"
            elif item and item["category"] == "meta_tools":
                tool = "facebook" if item["metadata"].get("group") == "facebook" else "meta"
            elif item and item["category"] == "internal":
                tool = item["metadata"].get("tool") or "chat"
            else:
                tool = "chat"
        action = _infer_action(tool, task, raw.get("action"))
        action_type = str(raw.get("actionType") or "").strip().lower()
        if action_type in ("check_status", "verify", "discover", "evaluate"):
            action = action_type
        elif action_type in ("connect", "install", "enable", "setup", "install_draft"):
            action = "install" if action_type == "install_draft" else action_type
            tool = "account"
        if item and item.get("readOnly") and action not in SAFE_ACTIONS and action not in (
                "connect", "install", "enable", "setup"):
            action = "read"
        role = _role_for_tool(role, tool, action)
        provider = str(raw.get("provider") or "").strip().lower()
        provider_note = ""
        if provider and (provider not in PROVIDERS or not _has_provider_key(provider, keys)):
            provider_note = "المزوّد المطلوب غير متاح داخل التطبيق؛ سيُستخدم الراوتر المتاح"
            provider = ""
        if role == "manager" and muse_ready and not provider:
            provider = "muse"
        try:
            estimated = raw.get("estimatedCost")
            estimated = float(estimated) if estimated is not None else None
            if estimated is not None and estimated < 0:
                estimated = None
        except (TypeError, ValueError):
            estimated = None
        approval = bool(raw.get("approvalRequired"))
        if tool in APPROVAL_TOOLS or action in APPROVAL_ACTIONS:
            approval = True
        if item and item.get("usableWithApproval"):
            approval = True
        unavailable = bool(item and not item.get("usable") and not item.get("usableWithApproval"))
        linking = (item.get("linking") or {}) if item else {}
        original_tool, original_action = tool, action
        if unavailable and action_type not in ("check_status", "verify", "discover", "evaluate",
                                               "connect", "install", "enable", "setup", "install_draft"):
            # لا نختار غير المتاح كمنفّذ؛ نحوّل الخطوة لربط/إعداد بموافقة.
            action_type = "connect"
            action = "connect"
            tool = "account"
            role = "manager"
            approval = True
        elif action_type in ("connect", "install", "enable", "setup", "install_draft"):
            approval = True
        elif action_type in ("check_status", "verify", "discover", "evaluate"):
            approval = False
        step = {
            "role": role, "task": task[:1200], "tool": tool, "action": action,
            "provider": provider, "providerPreference": provider, "plugin": plugin_item["key"] if plugin_item else plugin_value,
            "toolId": tool_item["id"] if tool_item else tool_id_value,
            "registryId": item["id"] if item else "",
            "registryStatus": item["status"] if item else "",
            "dependsOn": raw.get("dependsOn") if isinstance(raw.get("dependsOn"), list) else [],
            "approvalRequired": approval,
            "approvalReason": (str(raw.get("approvalReason") or "").strip() if approval else ""),
            "estimatedCost": estimated,
            "actionType": action_type or action,
            "route": str(raw.get("route") or linking.get("route") or ""),
            "browserMode": str(raw.get("browserMode") or linking.get("browserMode") or "internal_for_management"),
            "nextStep": str(raw.get("nextStep") or linking.get("nextStep") or (item.get("setupStep") if item else "") or ""),
            "verifyStep": str(raw.get("verifyStep") or linking.get("verifyStep") or ""),
            "saveUnderProfile": True,
            "originalTool": original_tool if original_tool != tool else "",
            "originalAction": original_action if original_action != action else "",
            "status": "pending",
            "output": "", "attempts": 0, "actualProvider": "", "providerName": "",
            "model": "", "cost": None, "approved": False, "approvalStatus": "",
        }
        if approval and not step["approvalReason"]:
            step["approvalReason"] = _approval_reason(tool, action, item)
        if provider_note:
            step["providerFallbackReason"] = provider_note
        if unavailable:
            step["setupStep"] = item.get("setupStep") or "اربط الأداة/البلجن داخل التطبيق أولاً"
            step["nextStep"] = step["nextStep"] or step["setupStep"]
        normalized.append(step)
    return _toposort(normalized)


_LINK_ALIASES = {
    "youtube": ("يوتيوب", "youtube"), "facebook": ("فيسبوك", "facebook", "meta"),
    "tiktok": ("تيك توك", "تيكتوك", "tiktok"), "instagram": ("إنستجرام", "انستجرام", "instagram"),
    "telegram": ("تيليجرام", "telegram"), "whatsapp": ("واتساب", "whatsapp"),
    "x": ("تويتر", "twitter"), "threads": ("ثريدز", "threads"),
    "discord": ("ديسكورد", "discord"), "reddit": ("ريديت", "reddit"),
    "bluesky": ("bluesky",), "mastodon": ("mastodon",),
    "runway": ("runway", "رانواي"), "canva": ("canva", "كانفا"),
    "vidiq": ("vidiq",), "github": ("github", "جيت هب", "جيتهب"),
    "meta_ai": ("meta ai", "ميتا ai"), "muse": ("muse", "ميوز"),
    "gemini": ("gemini", "جيميناي"), "openai": ("openai", "chatgpt"),
    "anthropic": ("anthropic", "claude"), "gworkspace": ("google workspace", "جوجل ورك سبيس"),
    "metaads": ("meta ads", "إعلانات ميتا", "اعلانات ميتا"),
}


def _linking_target(command, registry):
    text = (command or "").lower()
    items = registry[0].get("items") or []
    wanted_key = ""
    for key, aliases in _LINK_ALIASES.items():
        if any(alias in text for alias in aliases):
            wanted_key = key
            break
    if not wanted_key:
        # مطابقة اسم/مفتاح من السجل نفسه، الأطول أولاً لتجنب المطابقات العامة.
        matches = []
        for item in items:
            names = [item.get("key") or "", item.get("name") or "",
                     (item.get("metadata") or {}).get("arabic") or ""]
            for name in names:
                if len(name) >= 3 and name.lower() in text:
                    matches.append((len(name), item))
        if matches:
            return max(matches, key=lambda row: row[0])[1]
        return None
    candidates = [item for item in items if item.get("key") == wanted_key]
    if not candidates:
        return None
    # حسابات المشاركة اليدوية: الربط يعني حساب المنصة، لا بلجن share.
    plugin = next((i for i in candidates if i["category"] == "plugins"), None)
    platform = next((i for i in candidates if i["category"] == "platforms_catalog"), None)
    if plugin and plugin["metadata"].get("kind") == "share" and platform:
        return platform
    order = {"plugins": 0, "ai_providers": 1, "external": 2, "platforms_catalog": 3,
             "meta_tools": 4, "ai_tools_catalog": 5, "internal": 6}
    return sorted(candidates, key=lambda i: order.get(i["category"], 9))[0]


def _intent_plan(command, actor=None, registry=None):
    """خطة حتمية آمنة لنية الربط/الاكتشاف؛ لا تعتمد على تخمين الموديل."""
    text = (command or "").lower()
    discovery = any(word in text for word in (
        "ابحث عن أداة", "ابحث عن اداة", "أدوات جديدة", "ادوات جديدة", "اكتشف أداة",
        "اكتشف اداة", "discover tool", "new tools", "search for tools"))
    linking_words = ("اربط", "ربط", "وصّل", "وصل حساب", "connect", "link ",
                     "ثبّت", "ثبت أداة", "install", "فعّل", "enable")
    target = _linking_target(command, registry) if registry else None
    linking = any(word in text for word in linking_words) and bool(
        target or any(word in text for word in ("منصة", "أداة", "اداة", "حساب", "plugin", "بلجن")))
    if not discovery and not linking:
        return None
    if discovery and not target:
        steps = [
            {"role": "researcher", "task": "ابحث في الكتالوج المنسق فقط عن أدوات مناسبة وقيّم auth/permissions/pricing/data/security: " + command,
             "tool": "chat", "action": "discover", "actionType": "discover", "dependsOn": [],
             "approvalRequired": False},
            {"role": "manager", "task": "جهّز مسودة Declarative JsonPlugin فقط عند الحاجة، مع تحقق SSRF/secret، ولا تثبّت أو تفعّل من غير موافقة",
             "tool": "account", "action": "install", "actionType": "install_draft", "dependsOn": [0],
             "approvalRequired": True},
        ]
        return _normalize_steps(steps, actor=actor, registry=registry), "discovery_plan"
    if not target:
        steps = [
            {"role": "researcher", "task": "حدّد المنصة/الأداة المطلوب ربطها من الكتالوج المنسق وقيّم طريقة الربط الآمنة: " + command,
             "tool": "chat", "action": "discover", "actionType": "discover", "dependsOn": [],
             "approvalRequired": False},
            {"role": "manager", "task": "جهّز خطوة ربط/إعداد بموافقة صريحة بعد تحديد العنصر، من غير ادعاء اتصال",
             "tool": "account", "action": "connect", "actionType": "connect", "dependsOn": [0],
             "approvalRequired": True},
        ]
        return _normalize_steps(steps, actor=actor, registry=registry), "linking_plan"
    plugin = target["key"] if target["category"] == "plugins" else ""
    already = bool(target.get("usable") or target.get("usableWithApproval") or
                   target.get("status") in ("connected", "ready", "free_ready", "linked_manual"))
    steps = [
        {"role": "manager", "task": "افحص حالة ربط «%s» داخل التطبيق لبروفايل المستخدم الحالي أولاً" % target["name"],
         "tool": "chat", "action": "check_status", "actionType": "check_status",
         "plugin": plugin, "toolId": target["id"], "dependsOn": [], "approvalRequired": False},
    ]
    if not already:
        steps.append(
            {"role": "manager", "task": "جهّز ربط «%s» بالتدفق الرسمي بعد الموافقة؛ الدخول/الموافقة خارجياً والإدارة داخلياً" % target["name"],
             "tool": "account", "action": "connect", "actionType": "connect",
             "plugin": plugin, "toolId": target["id"], "dependsOn": [0],
             "approvalRequired": True})
    steps.append(
        {"role": "reviewer", "task": "تحقق من حالة «%s» داخل التطبيق قبل ادعاء الاتصال، واحفظ تحت بروفايل المستخدم الحالي" % target["name"],
         "tool": "chat", "action": "verify", "actionType": "verify",
         "plugin": plugin, "toolId": target["id"], "dependsOn": [len(steps) - 1],
         "approvalRequired": False})
    return _normalize_steps(steps, actor=actor, registry=registry), "linking_plan"


def _fallback_plan(command, actor=None, registry=None):
    intent = _intent_plan(command, actor=actor, registry=registry)
    if intent:
        return intent[0]
    text = (command or "").lower()
    steps = [
        {"role": "researcher", "task": "اجمع أهم النقاط والمعلومات المؤكدة عن: " + command,
         "tool": "chat", "action": "prepare", "provider": "", "plugin": "", "toolId": "",
         "dependsOn": [], "approvalRequired": False, "estimatedCost": None, "approvalReason": ""},
        {"role": "writer", "task": "اكتب النتيجة النهائية المنظمة عن: " + command,
         "tool": "chat", "action": "prepare", "provider": "", "plugin": "", "toolId": "",
         "dependsOn": [0], "approvalRequired": False, "estimatedCost": None, "approvalReason": ""},
    ]
    sensitive = None
    if any(word in text for word in ("صورة", "image")):
        sensitive = ("designer", "image", "generate", "جهّز صورة مناسبة بعد الموافقة عن: ")
    elif any(word in text for word in ("فيديو", "ريلز", "video", "reel")):
        sensitive = ("video_producer", "video", "generate", "جهّز فيديو مناسباً بعد الموافقة عن: ")
    elif any(word in text for word in ("انشر", "نشر", "publish")):
        sensitive = ("publisher", "publish", "publish", "جهّز مسودة نشر بعد الموافقة عن: ")
    elif any(word in text for word in ("احذف", "حذف", "delete")):
        sensitive = ("manager", "delete", "delete", "راجع طلب الحذف بعد الموافقة من غير تنفيذ تلقائي: ")
    if sensitive:
        role, tool, action, prefix = sensitive
        steps.append({"role": role, "task": prefix + command, "tool": tool, "action": action,
                      "provider": "", "plugin": "", "toolId": "", "dependsOn": [1],
                      "approvalRequired": True, "estimatedCost": None, "approvalReason": ""})
    return _normalize_steps(steps, actor=actor, registry=registry)


def _plan(command, actor=None):
    """خطة Muse؛ يفضّل/يثبّت Muse عند وجود مفتاحه، وإلا راوتر شفاف."""
    registry = _registry_map(actor)
    intent = _intent_plan(command, actor=actor, registry=registry)
    if intent:
        steps, source = intent
        return steps, source, {
            "planProvider": "", "planProviderName": "", "planModel": "", "planCost": None,
            "planFallbackReason": "خطة ربط/اكتشاف حتمية آمنة من سجل Muse؛ لا تنفيذ قبل الموافقة والتحقق",
        }
    status = registry[0]
    usable = []
    for item in status.get("items") or []:
        if item.get("usable") or item.get("usableWithApproval"):
            usable.append({"id": item["id"], "name": item["name"],
                           "category": item["category"], "capabilities": item["capabilities"],
                           "approvalRequired": bool(item["usableWithApproval"] or item["approvalRequired"]),
                           "readOnly": item["readOnly"]})
    specialists = [{"role": role, "tools": tools} for role, tools in ROLE_TOOLS.items()]
    system = MUSE_SYSTEM_PROMPT + (
        " قسّم الطلب إلى خطوة واحدة حتى ست خطوات تنفيذية مرتبة بالاعتماديات. "
        "أرجع JSON فقط بالشكل: {\"steps\":[{\"role\":\"manager|researcher|writer|programmer|designer|"
        "video_producer|voice_assistant|analyst|reviewer|publisher|automation|memory_manager|scheduler|"
        "comments|caption|reelscript|hashtags|translator\",\"task\":\"...\",\"tool\":\"chat|image|video|"
        "publish|facebook|meta|files|memory|delete|account|security|spend\",\"action\":\"read|prepare|"
        "publish|send|write|delete|spend|account|security|generate|schedule\",\"provider\":\"\","
        "\"plugin\":\"\",\"toolId\":\"\",\"actionType\":\"\",\"route\":\"\",\"browserMode\":\"\",\"nextStep\":\"\",\"dependsOn\":[0],\"approvalRequired\":false,"
        "\"estimatedCost\":null,\"approvalReason\":\"\"}]}. "
        "plugin/toolId من قائمة المتاح فقط؛ لو المطلوب غير موجود فيها لا تختاره واعمل خطوة chat تشرح "
        "الإعداد الناقص. لطلبات الربط اعمل خطوة account approvalRequired مع plugin/toolId عشان Muse يجهّز تدفق الربط، "
        "وللبحث عن أدوات جديدة لا تدّعِ بحث إنترنت حياً؛ استخدم مرشحات الكتالوج المدمج واشرح المحوّل الناقص. ممنوع أي كلام خارج JSON.")
    prompt = ("طلب المستخدم:\n%s\n\nالمساعدون وأدواتهم:\n%s\n\nالبلجينات والأدوات المتاحة فعلاً "
              "لهذا المستخدم/البروفايل:\n%s" % (
                  command, json.dumps(specialists, ensure_ascii=False),
                  json.dumps(usable[:120], ensure_ascii=False)))
    muse_ready = _has_provider_key("muse")
    router = _make_router(pinned="muse" if muse_ready else None,
                          preferred=["muse"] if muse_ready else [])
    try:
        result = _ask(router, system, prompt)
        raw = result["text"]
        start, end = raw.find("{"), raw.rfind("}")
        parsed = json.loads(raw[start:end + 1]) if start >= 0 and end > start else {}
        steps = _normalize_steps(parsed.get("steps") or [], actor=actor, registry=registry)
        if steps:
            fallback_reason = ""
            if not muse_ready:
                fallback_reason = "لا يوجد مفتاح Muse داخل التطبيق؛ استُخدم مزوّد الراوتر المتاح"
            elif result["provider"] != "muse":
                tried = "; ".join(str(row[2]) for row in result["tried"] if len(row) > 2)
                fallback_reason = "Muse لم يكمل التخطيط وتم التحويل لمزوّد آخر" + (": " + tried[:200] if tried else "")
            return steps, "model", {
                "planProvider": result["provider"], "planProviderName": result["providerName"],
                "planModel": result["model"], "planCost": result["cost"],
                "planFallbackReason": fallback_reason,
            }
        raise ValueError("الخطة الراجعة فارغة أو غير صالحة")
    except Exception as error:  # noqa: BLE001 - الخطة البديلة مضمونة وشفافة
        app_log.log("orchestrator.planFallback", error=str(error)[:120])
        reason = ("" if muse_ready else "لا يوجد مفتاح Muse داخل التطبيق؛ ")
        reason += "تعذّر تخطيط الموديل: " + (str(error)[:200] or type(error).__name__)
        return _fallback_plan(command, actor=actor, registry=registry), "fallback", {
            "planProvider": "", "planProviderName": "", "planModel": "",
            "planCost": None, "planFallbackReason": reason,
        }


def _assistant_for(role):
    wanted = manager_registry.ROLE_ASSISTANT.get(role, role)
    try:
        import chats  # noqa: PLC0415
        for item in chats.assistants()["items"]:
            if item.get("role") == wanted:
                return item
    except Exception:  # noqa: BLE001
        pass
    return {"role": wanted, "tools": ["chat"], "model": "", "system": ""}


def _can_read(role, project_id):
    if not project_id:
        return True
    try:
        for row in memory_store.perms()["items"]:
            if row.get("assistant_id") == role and row.get("project_id") == project_id:
                return bool(row.get("can_read"))
    except Exception:  # noqa: BLE001
        return True
    return True


def _project_context(role, project_id):
    if not project_id or not _can_read(role, project_id):
        return ""
    try:
        found = memory_store.search({"q": ""})["items"]
    except Exception:  # noqa: BLE001
        return ""
    notes = [item for item in found if item.get("project_id") == project_id][:5]
    return "\n".join("[%s] %s" % (item.get("title") or "ذكرى", (item.get("body") or "")[:600])
                     for item in notes)


def _progress(task):
    steps = task.get("steps") or []
    done = sum(1 for step in steps if step.get("status") == "done")
    terminal = sum(1 for step in steps if step.get("status") in _TERMINAL)
    task["progress"] = {"done": done, "terminal": terminal, "total": len(steps)}
    return task


def _actor_from_task(task):
    return manager_registry.normalize_actor(task.get("actor") or {
        "id": task.get("createdBy") or "", "role": task.get("role") or "",
        "profileId": task.get("profileId") or ""})


def _router_for_step(step):
    provider = step.get("provider") or ""
    muse_ready = _has_provider_key("muse")
    if step.get("role") == "manager" and muse_ready:
        return _make_router(pinned="muse", preferred=["muse"])
    if provider and _has_provider_key(provider):
        return _make_router(pinned=provider, preferred=[provider, "muse"] if muse_ready else [provider])
    return _make_router(preferred=["muse"] if muse_ready else [])


def _run_tool(tool, prompt, step=None, task=None, context=""):
    """تنفيذ فعلي آمن؛ الحساس بعد الموافقة مسودة/يدوي فقط، لا نشر/حذف تلقائي."""
    step = step or {}
    task = task or {}
    action = step.get("action") or _infer_action(tool, prompt)
    if tool in ("image", "video"):
        import studio_api  # noqa: PLC0415
        payload = {"prompt": prompt, "kind": tool}
        if step.get("provider"):
            payload["provider"] = step["provider"]
        result = studio_api.generate(payload)
        if not result.get("ok"):
            raise RuntimeError(result.get("message") or "توليد الوسائط فشل")
        label = "صورة" if tool == "image" else "فيديو"
        return {"output": "%s اتولدت واتحفظت في المكتبة: %s" % (
                    label, result.get("path") or result.get("file") or ""),
                "actualProvider": result.get("provider") or "tool:" + tool,
                "providerName": result.get("provider") or "", "model": result.get("model") or "",
                "cost": result.get("cost"), "executed": True}
    if tool == "publish" or action in ("publish", "send", "schedule", "upload"):
        draft = (context or prompt or "").strip()
        return {"output": ("مسودة جاهزة للمراجعة — لم يتم النشر أو الإرسال تلقائياً. "
                           "راجعها وانشرها بنفسك من شاشة النشر.\n\n" + draft[:4000]),
                "actualProvider": "tool:publish", "providerName": "", "model": "",
                "cost": None, "executed": False, "draftReady": True}
    if tool in ("delete", "account", "security", "spend") or action in (
            "delete", "account", "security", "spend"):
        plan_text = ""
        if tool == "account" and (step.get("registryId") or step.get("toolId") or step.get("plugin")):
            plan = manager_registry.linking_plan(
                step.get("registryId") or step.get("toolId") or step.get("plugin"),
                _actor_from_task(task))
            if plan.get("ok"):
                linking = plan["linking"]
                plan_text = ("\n\nخطة ربط Muse: " + " ← ".join(linking.get("steps") or []) +
                             "\nالمسار: " + str(plan.get("route") or "") +
                             " · المتصفح: خارجي للدخول والموافقة، داخلي للإدارة بعد الربط" +
                             "\nلا تبعت كلمة مرور أو كود 2FA في الشات؛ المفاتيح في حقول آمنة داخل التطبيق فقط." +
                             "\nبعد ما تخلّص، Muse هيتحقق من السجل قبل ما يقول إنه متصل، ويحفظ تحت بروفايلك الحالي.")
        return {"output": ("لم يتم تنفيذ أي حذف أو تغيير حساب/أمان أو صرف تلقائياً، حتى بعد الموافقة. "
                           "راجع الطلب ونفّذه يدوياً من الشاشة المختصة داخل التطبيق إذا كنت متأكداً." + plan_text),
                "actualProvider": "tool:" + tool, "providerName": "", "model": "",
                "cost": None, "executed": False, "manualOnly": True}
    if tool == "memory":
        if action in ("write", "prepare") and context:
            result = memory_store.add_memory({
                "kind": "note", "title": (task.get("command") or prompt)[:120],
                "body": context[:8000], "task_id": task.get("id") or "",
                "project_id": task.get("project_id") or ""})
            if not result.get("ok"):
                raise RuntimeError(result.get("message") or "حفظ الذاكرة فشل")
            return {"output": "اتحفظت ملاحظة في الذاكرة المشتركة برقم %s" % result.get("id"),
                    "actualProvider": "tool:memory", "providerName": "", "model": "",
                    "cost": None, "executed": True}
        result = memory_store.search({"q": ""})
        items = result.get("items") or []
        if task.get("project_id"):
            items = [item for item in items if item.get("project_id") == task["project_id"]]
        lines = ["- [%s] %s" % (item.get("title") or "ذكرى", (item.get("body") or "")[:300])
                 for item in items[:10]]
        return {"output": "\n".join(lines) if lines else "لا توجد عناصر ذاكرة متاحة لهذه الخطوة.",
                "actualProvider": "tool:memory", "providerName": "", "model": "",
                "cost": None, "executed": True}
    if tool == "files":
        import files_api  # noqa: PLC0415
        result = files_api.listing({})
        if not result.get("ok"):
            raise RuntimeError(result.get("message") or "قراءة الملفات فشلت")
        names = [item.get("name") or "" for item in (result.get("items") or [])[:50]]
        return {"output": "ملفات/مجلدات التطبيق المتاحة للقراءة:\n" + "\n".join("- " + n for n in names),
                "actualProvider": "tool:files", "providerName": "", "model": "",
                "cost": None, "executed": True}
    if tool in ("facebook", "meta"):
        # قراءة Meta فعلية فقط عندما تكون الأداة GET ومُعدة؛ غير ذلك حالة/سجل محلي.
        tool_id = str(step.get("toolId") or "").replace("meta:", "")
        if tool_id:
            try:
                from providers import meta_tools  # noqa: PLC0415
                meta_tool = meta_tools.by_id(tool_id)
            except Exception:  # noqa: BLE001
                meta_tool = None
            if meta_tool and meta_tool.get("method") == "GET":
                import meta_api  # noqa: PLC0415
                result = meta_api.run({"tool": tool_id, "values": {}})
                if not result.get("ok"):
                    raise RuntimeError(result.get("message") or result.get("hint") or "قراءة Meta فشلت")
                return {"output": result.get("summary") or json.dumps(
                            result.get("data") or {}, ensure_ascii=False)[:4000],
                        "actualProvider": "tool:meta", "providerName": "", "model": "",
                        "cost": None, "executed": True}
        if step.get("plugin") in ("metaads", "gworkspace"):
            return _run_plugin_read(step["plugin"])
        import publish_assistant  # noqa: PLC0415
        status = publish_assistant.status()
        history = publish_assistant.history()
        return {"output": ("حالة فيسبوك داخل التطبيق: %s. منشورات مساعد النشر: %d "
                           "(قادمة %d، منشورة %d). لم تُعرض أي رموز أو أسرار." % (
                               "جاهز" if status.get("ready") else "غير مكتمل الربط",
                               history.get("count") or 0, len(history.get("upcoming") or []),
                               len(history.get("done") or []))),
                "actualProvider": "tool:" + tool, "providerName": "", "model": "",
                "cost": None, "executed": True}
    raise RuntimeError("الأداة «%s» غير مدعومة في تنفيذ Muse؛ لم يتم ادعاء أي نتيجة" % tool)


def _run_plugin_read(plugin_key):
    from plugins import PLUGINS  # noqa: PLC0415
    plugin = PLUGINS.get(plugin_key)
    if plugin is None or not hasattr(plugin, "read"):
        raise RuntimeError("البلجن ده لا يدعم قراءة آمنة داخل Muse")
    data = _snapshot()
    publishers = data.get("publishers") if isinstance(data.get("publishers"), dict) else {}
    creds = manager_registry._open(publishers.get(plugin_key) or {})
    result = plugin.read(creds)
    return {"output": json.dumps(result, ensure_ascii=False)[:6000],
            "actualProvider": "plugin:" + plugin_key, "providerName": plugin.name,
            "model": "", "cost": None, "executed": True}


def _execute_step(step, prompt, task, context):
    tool = step.get("tool") or "chat"
    action = step.get("action") or "prepare"
    action_type = step.get("actionType") or action
    if action_type in ("check_status", "verify"):
        item = manager_registry.find_item(step.get("registryId") or step.get("toolId") or step.get("plugin"),
                                          _actor_from_task(task))
        if not item:
            output = "العنصر مش موجود في سجل Muse؛ لم يتم ادعاء أي اتصال."
        elif item.get("usable") or item.get("usableWithApproval") or item.get("status") in (
                "connected", "ready", "free_ready", "linked_manual"):
            output = "تم التحقق داخل التطبيق: «%s» حالته %s لبروفايل المستخدم الحالي." % (
                item["name"], item["statusLabel"])
        else:
            output = ("لسه مش متصل داخل التطبيق: «%s» حالته %s. الخطوة الجاية: %s. "
                      "لم يتم ادعاء نجاح الربط." % (
                          item["name"], item["statusLabel"],
                          item.get("setupStep") or item["linking"].get("nextStep") or "كمّل الربط"))
        return {"output": output, "actualProvider": "tool:registry", "providerName": "",
                "model": "", "cost": None, "executed": True}
    if action_type in ("discover", "evaluate"):
        found = manager_registry.discover("", _actor_from_task(task), limit=12)
        lines = ["مرشحات من الكتالوج المنسق فقط (لا بحث إنترنت حي ولا اتصال):"]
        for item in found["items"][:12]:
            lines.append("- %s · %s · auth=%s · pricing=%s · next=%s" % (
                item["name"], item["statusLabel"], item["evaluation"]["auth"],
                item["evaluation"]["pricing"], item["linking"].get("nextStep") or ""))
        return {"output": "\n".join(lines), "actualProvider": "tool:registry",
                "providerName": "", "model": "", "cost": None, "executed": True}
    if action_type == "install_draft":
        return {"output": ("مسودة Declarative JsonPlugin فقط — لم يتم تثبيت أو تفعيل أي شيء. "
                           "قبل أي install/enable لازم موافقة صريحة، API رسمي، تحقق SSRF/host، "
                           "حقول سرية معلنة من غير قيم مضمّنة، وأقل صلاحيات. لا كود عشوائي ولا تنزيل."),
                "actualProvider": "tool:account", "providerName": "", "model": "",
                "cost": None, "executed": False, "manualOnly": True}
    # تجهيز نص فيسبوك/Meta/نشر قبل الموافقة يكون كتابة مسودة، لا تنفيذاً خارجياً.
    if tool == "chat" or (tool in ("facebook", "meta") and action == "prepare" and not step.get("toolId")):
        name, persona = ROLES.get(step.get("role"), ROLES["writer"])
        assistant = _assistant_for(step.get("role"))
        if assistant.get("system") and step.get("role") != "manager":
            persona = assistant["system"]
        system = (MUSE_SYSTEM_PROMPT if step.get("role") == "manager"
                  else "أنت %s. %s رد بالعامية المصرية بوضوح، ولا تخترع نتائج أدوات أو أرقاماً." % (name, persona))
        result = _ask(_router_for_step(step), system, prompt)
        return {"output": result["text"], "actualProvider": result["provider"],
                "providerName": result["providerName"], "model": result["model"],
                "cost": result["cost"], "executed": True, "tried": result["tried"]}
    return _run_tool(tool, prompt, step=step, task=task, context=context)


def _context_from_steps(steps):
    lines = []
    for index, step in enumerate(steps):
        if step.get("output") and step.get("status") in _TERMINAL:
            name = ROLES.get(step.get("role"), ROLES["writer"])[0]
            lines.append("[خطوة %d · %s · %s] %s" % (index, name, step.get("status"), step["output"]))
    return "\n\n".join(lines)


def _synthesize(task, context):
    if task.get("finalSummary"):
        return
    fallback = context or "لا توجد نتائج منفذة؛ راجع حالات الخطوات والإعدادات الناقصة."
    if int(task.get("calls") or 0) >= LIMITS["calls_per_task"]:
        task["finalSummary"] = fallback
        task["synthesisFallbackReason"] = "وصلت المهمة لحد نداءات المزوّد؛ عُرضت النتائج كما هي"
        return
    muse_ready = _has_provider_key("muse")
    router = _make_router(pinned="muse" if muse_ready else None,
                          preferred=["muse"] if muse_ready else [])
    prompt = ("طلب المستخدم: %s\n\nنتائج الخطوات وحالاتها كما رجعت فعلاً:\n%s\n\n"
              "جمّع نتيجة نهائية بالعامية المصرية، واذكر بوضوح أي خطوة محظورة/مرفوضة/مسودة "
              "لم تُنشر، من غير إضافة أرقام أو نتائج غير موجودة." % (task["command"], context[:8000]))
    task["calls"] = int(task.get("calls") or 0) + 1
    try:
        result = _ask(router, MUSE_SYSTEM_PROMPT, prompt)
        task["finalSummary"] = result["text"] or fallback
        task["synthesisProvider"] = result["provider"]
        task["synthesisProviderName"] = result["providerName"]
        task["synthesisModel"] = result["model"]
        task["synthesisCost"] = result["cost"]
        task["synthesisFallbackReason"] = (
            "" if muse_ready and result["provider"] == "muse" else
            "لا يوجد مفتاح Muse داخل التطبيق؛ استُخدم مزوّد الراوتر" if not muse_ready else
            "Muse لم يكمل التجميع وتم التحويل لمزوّد آخر")
    except Exception as error:  # noqa: BLE001 - النتائج نفسها تفضل متاحة
        task["finalSummary"] = fallback
        task["synthesisProvider"] = ""
        task["synthesisModel"] = ""
        task["synthesisCost"] = None
        task["synthesisFallbackReason"] = "تعذّر تجميع الموديل: " + (str(error)[:200] or type(error).__name__)


def run(task_id):
    data = _snapshot()
    tasks = _tasks(data)
    task = next((item for item in tasks if item.get("id") == task_id), None)
    if not task or task.get("status") == "done":
        return
    if task_id in _STOP and task.get("status") in ("stopping", "stopped"):
        task["status"] = "stopped"
        task["stoppedAt"] = task.get("stoppedAt") or time.strftime("%Y-%m-%d %H:%M")
        _save(data)
        return
    if task.get("status") == "awaiting_approval":
        pending = task.get("pendingStep")
        steps = task.get("steps") or []
        if not (isinstance(pending, int) and 0 <= pending < len(steps)
                and steps[pending].get("approved")):
            return
    _STOP.discard(task_id)
    actor = _actor_from_task(task)
    task["managerName"] = task.get("managerName") or MANAGER_NAME
    task["status"] = "running"
    task["startedAt"] = task.get("startedAt") or time.strftime("%Y-%m-%d %H:%M")
    task["calls"] = int(task.get("calls") or 0)
    task.setdefault("transcript", [])
    task.setdefault("pendingStep", None)
    deadline = time.time() + LIMITS["seconds_per_task"]
    task["error"] = ""
    _save(data)
    try:
        registry = _registry_map(actor)
        if not task.get("steps"):
            if task["calls"] >= LIMITS["calls_per_task"]:
                raise RuntimeError("اتخطى حد نداءات المهمة قبل التخطيط")
            task["calls"] += 1
            plan, source, meta = _plan(task["command"], actor=actor)
            task["planSource"] = source
            task.update(meta)
            task["steps"] = plan
            _save(data)
        else:
            # مهام قديمة/مستأنفة: طبّع الحقول الجديدة من غير مسح النتائج.
            normalized = _normalize_steps(task["steps"], actor=actor, registry=registry)
            # _normalize قد يرتب؛ للمهام الموجودة نحافظ على ترتيبها ونتائجها بالدمج بالموضع
            # فقط إذا لم يتغير العدد، وإلا نكمل الحقول الناقصة يدوياً.
            if len(normalized) == len(task["steps"]):
                for old, new in zip(task["steps"], normalized):
                    status, output = old.get("status"), old.get("output")
                    for key, value in new.items():
                        old.setdefault(key, value)
                    if status not in _TERMINAL:
                        # خطوة قديمة حساسة لا تفقد بوابة الموافقة عند التطبيع.
                        old["approvalRequired"] = bool(old.get("approvalRequired") or new.get("approvalRequired"))
                        old["approvalReason"] = old.get("approvalReason") or new.get("approvalReason") or ""
                        for field in ("registryId", "registryStatus", "plugin", "toolId", "action"):
                            if not old.get(field):
                                old[field] = new.get(field) or ""
                    if status in _TERMINAL:
                        old["status"], old["output"] = status, output
                        old["approvalRequired"] = bool(old.get("approvalRequired"))
                    elif old.get("approvalRequired") and not old.get("approved"):
                        old["status"] = "pending"
            for step in task["steps"]:
                step.setdefault("tool", "chat")
                step.setdefault("action", _infer_action(step["tool"], step.get("task") or ""))
                step.setdefault("provider", "")
                step.setdefault("plugin", "")
                step.setdefault("toolId", "")
                step.setdefault("dependsOn", [])
                step.setdefault("approvalRequired", step["tool"] in APPROVAL_TOOLS)
                step.setdefault("estimatedCost", None)
                step.setdefault("approvalReason", "")
                step.setdefault("attempts", 0)
                step.setdefault("output", "")
                if step.get("status") == "running":
                    step["status"] = "pending"
                # لو اتربطت الأداة بعد ما كانت محظورة، نعيد فتح الخطوة.
                if step.get("status") == "blocked" and step.get("blockedReason") == "unavailable":
                    item = _find_registry_item(step.get("registryId") or step.get("toolId")
                                               or step.get("plugin"), registry[1], registry[2],
                                               "plugin:" if step.get("plugin") else "")
                    if item and (item.get("usable") or item.get("usableWithApproval")):
                        step["status"] = "pending"
                        step["output"] = ""
                        step["blockedReason"] = ""
                        step["registryStatus"] = item["status"]
                        if item.get("usableWithApproval"):
                            step["approvalRequired"] = True
                            step["approvalReason"] = _approval_reason(step["tool"], step["action"], item)
        _progress(task)
        _save(data)
        context = _context_from_steps(task["steps"])

        for index, step in enumerate(task["steps"]):
            if step.get("status") in _TERMINAL:
                continue
            if task_id in _STOP:
                task["status"] = "stopped"
                task["stoppedAt"] = time.strftime("%Y-%m-%d %H:%M")
                _progress(task)
                _save(data)
                app_log.log("orchestrator.stopped", task=task_id, at=index)
                return
            # إعادة فحص التوفر قبل أي موافقة/تنفيذ.
            item = None
            if step.get("registryId") or step.get("toolId") or step.get("plugin"):
                item = _find_registry_item(step.get("registryId") or step.get("toolId") or step.get("plugin"),
                                           registry[1], registry[2],
                                           "plugin:" if step.get("plugin") and not step.get("registryId") else "")
            if item:
                step["registryId"], step["registryStatus"] = item["id"], item["status"]
                if not item.get("usable") and not item.get("usableWithApproval"):
                    if step.get("actionType") not in ("check_status", "verify", "discover", "evaluate",
                                                      "connect", "install", "enable", "setup", "install_draft"):
                        step["originalTool"] = step.get("tool") or ""
                        step["originalAction"] = step.get("action") or ""
                        step["tool"] = "account"
                        step["action"] = "connect"
                        step["actionType"] = "connect"
                        step["role"] = "manager"
                        step["approvalRequired"] = True
                        step["approvalReason"] = _approval_reason("account", "connect", item)
                        step["route"] = item["linking"].get("route") or ""
                        step["browserMode"] = item["linking"].get("browserMode") or ""
                        step["nextStep"] = item["linking"].get("nextStep") or item.get("setupStep") or ""
                        step["setupStep"] = item.get("setupStep") or step["nextStep"]
                    # خطوات الفحص/الربط/التحقق تكمل؛ غيرها اتحوّل لربط بموافقة أعلاه.
                if item.get("usableWithApproval"):
                    step["approvalRequired"] = True
                    step["approvalReason"] = step.get("approvalReason") or _approval_reason(
                        step.get("tool"), step.get("action"), item)
            if step.get("approvalRequired") and not step.get("approved"):
                step["status"] = "awaiting_approval"
                step["approvalStatus"] = "pending"
                task["status"] = "awaiting_approval"
                task["pendingStep"] = index
                task["transcript"].append({
                    "at": time.strftime("%H:%M:%S"), "from": "manager", "to": "user",
                    "kind": "approval_required",
                    "text": (step.get("approvalReason") or "الخطوة تحتاج موافقة")[:400]})
                _progress(task)
                _save(data)
                app_log.log("orchestrator.awaitingApproval", task=task_id, step=index)
                return
            assistant = _assistant_for(step.get("role"))
            allowed = set(assistant.get("tools") or ["chat"]) | set(ROLE_TOOLS.get(step.get("role"), ["chat"]))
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
                return
            if int(step.get("attempts") or 0) >= LIMITS["attempts_per_step"] and step.get("status") == "failed":
                step["status"] = "blocked"
                step["output"] = "وصلت الخطوة لحد المحاولات؛ لم يتم ادعاء نتيجة."
                continue
            provider_call = (step.get("actionType") not in (
                "check_status", "verify", "discover", "evaluate", "connect", "install_draft")
                and (wanted_tool in ("chat", "image", "video") or (
                wanted_tool in ("facebook", "meta") and step.get("action") == "prepare" and not step.get("toolId"))))
            if (provider_call and task["calls"] >= LIMITS["calls_per_task"]) or time.time() > deadline:
                task["status"] = "stopped"
                task["error"] = "اتخطى حد المهمة (نداءات أو وقت) واتوقفت"
                task.setdefault("errors", []).append({
                    "step": index, "role": step.get("role"), "at": time.strftime("%Y-%m-%d %H:%M"),
                    "attempts": step.get("attempts"), "message": task["error"]})
                _progress(task)
                _save(data)
                return
            step["status"] = "running"
            step["attempts"] = int(step.get("attempts") or 0) + 1
            if provider_call:
                task["calls"] += 1
            prompt = step.get("task") or ""
            shared = _project_context(manager_registry.ROLE_ASSISTANT.get(step.get("role"), step.get("role")),
                                      task.get("project_id") or "")
            if shared:
                prompt += "\n\nذاكرة المشروع المتاحة لك:\n" + shared[:3000]
            if context:
                prompt += "\n\nنتائج الخطوات السابقة وحالاتها:\n" + context[:5000]
            task["transcript"].append({"at": time.strftime("%H:%M:%S"), "from": "manager",
                                       "to": step.get("role"), "kind": "handoff",
                                       "text": (step.get("task") or "")[:400]})
            _save(data)
            try:
                result = _execute_step(step, prompt, task, context)
                step["output"] = result.get("output") or ""
                step["actualProvider"] = result.get("actualProvider") or ""
                step.setdefault("providerPreference", step.get("provider") or "")
                if step["actualProvider"]:
                    step["provider"] = step["actualProvider"]
                step["providerName"] = result.get("providerName") or ""
                step["model"] = result.get("model") or ""
                step["cost"] = result.get("cost")
                step["executed"] = bool(result.get("executed"))
                if result.get("draftReady"):
                    step["draftReady"] = True
                if result.get("manualOnly"):
                    step["manualOnly"] = True
                step["status"] = "done"
                step.pop("error", None)
                context = _context_from_steps(task["steps"])
                task["transcript"].append({"at": time.strftime("%H:%M:%S"), "from": step.get("role"),
                                           "to": "manager", "kind": "result",
                                           "text": (step["output"] or "")[:400]})
            except Exception as error:  # noqa: BLE001
                step["status"] = "failed"
                step["error"] = str(error) or type(error).__name__
                task["status"] = "failed"
                task["error"] = step["error"]
                task.setdefault("errors", []).append({
                    "step": index, "role": step.get("role"), "at": time.strftime("%Y-%m-%d %H:%M"),
                    "attempts": step["attempts"], "message": step["error"][:300]})
                _progress(task)
                _save(data)
                return
            _progress(task)
            _save(data)

        task["pendingStep"] = None
        _synthesize(task, _context_from_steps(task["steps"]))
        lines = ["# " + task["command"], "",
                 "> نفّذها Muse، مدير أدوات الذكاء وتوزيع المهام، عبر %d خطوات · %s" % (
                     len(task["steps"]), time.strftime("%Y-%m-%d %H:%M")), ""]
        if task.get("planProvider") or task.get("planFallbackReason"):
            lines += ["> التخطيط: %s%s%s" % (
                task.get("planProviderName") or task.get("planProvider") or "خطة بديلة",
                (" · " + task["planModel"]) if task.get("planModel") else "",
                (" · " + task["planFallbackReason"]) if task.get("planFallbackReason") else ""), ""]
        lines += ["## ملخص Muse", "", task.get("finalSummary") or "—", ""]
        for step in task["steps"]:
            name = ROLES.get(step.get("role"), ROLES["writer"])[0]
            meta = " · ".join(str(part) for part in (
                step.get("status"), step.get("tool"), step.get("plugin") or step.get("toolId"),
                step.get("providerName") or step.get("actualProvider"), step.get("model"),
                ("cost=%s" % step["cost"]) if step.get("cost") is not None else "") if part)
            lines += ["## %s" % name, "", ("> " + meta) if meta else "", "",
                      step.get("output") or "—", ""]
        path = os.path.join(_media_dir(), task_id + ".md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
        task["resultPath"] = path
        try:
            with open(path, encoding="utf-8") as handle:
                body = handle.read()
            memory_store.add_memory({"kind": "task", "title": task["command"][:120],
                                     "body": body[:8000], "task_id": task_id,
                                     "project_id": task.get("project_id") or ""})
            memory_store.link_file({"path": path, "task_id": task_id,
                                    "project_id": task.get("project_id") or "",
                                    "title": task["command"][:120]})
        except Exception as error:  # noqa: BLE001
            app_log.log("orchestrator.linkError", task=task_id, error=str(error)[:120])
        task["status"] = "done"
        task["outcome"] = ("completed_with_blocked_or_skipped" if any(
            step.get("status") in ("blocked", "skipped") for step in task["steps"]) else "completed")
        _progress(task)
        task["finishedAt"] = time.strftime("%Y-%m-%d %H:%M")
        _save(data)
        app_log.log("orchestrator.done", task=task_id, steps=len(task["steps"]))
    except Exception as error:  # noqa: BLE001
        task["status"] = "failed"
        task["error"] = str(error) or type(error).__name__
        _save(data)
        app_log.log("orchestrator.error", task=task_id, error=task["error"][:160])


def _public_task(task):
    row = dict(task or {})
    row.setdefault("managerName", MANAGER_NAME)
    row.setdefault("pendingStep", None)
    row.setdefault("planProvider", "")
    row.setdefault("planModel", "")
    row.setdefault("planCost", None)
    row.setdefault("planFallbackReason", "")
    row.setdefault("finalSummary", "")
    steps = []
    for step in row.get("steps") or []:
        item = dict(step)
        item.setdefault("tool", "chat")
        item.setdefault("action", "prepare")
        item.setdefault("provider", "")
        item.setdefault("plugin", "")
        item.setdefault("toolId", "")
        item.setdefault("dependsOn", [])
        item.setdefault("approvalRequired", False)
        item.setdefault("estimatedCost", None)
        item.setdefault("approvalReason", "")
        item.setdefault("actionType", item.get("action") or "")
        item.setdefault("route", "")
        item.setdefault("browserMode", "internal_for_management")
        item.setdefault("nextStep", "")
        item.setdefault("verifyStep", "")
        item.setdefault("saveUnderProfile", True)
        item.setdefault("actualProvider", item.get("provider") or "")
        item.setdefault("providerPreference", item.get("provider") or "")
        item.setdefault("model", "")
        item.setdefault("cost", None)
        steps.append(item)
    row["steps"] = steps
    return row


def start(payload, actor=None):
    payload = payload or {}
    info = manager_registry.normalize_actor(actor, payload)
    if info["role"] == "viewer":
        return {"ok": False, "message": "دور viewer للعرض فقط؛ لا يستطيع بدء مهام Muse"}
    if info["role"] and not manager_registry.actor_can(info, "editor"):
        return {"ok": False, "message": "دور المستخدم لا يسمح ببدء مهام Muse"}
    command = (payload.get("command") or "").strip()
    if not command:
        return {"ok": False, "message": "اكتب الأمر الأول"}
    data = _snapshot()
    profile_id = info["profileId"] or str(payload.get("profileId") or payload.get("profile_id") or "").strip()
    task = {"id": "task-" + uuid.uuid4().hex[:10], "command": command[:500],
            "project_id": (payload.get("project_id") or "").strip(),
            "status": "queued", "createdAt": time.strftime("%Y-%m-%d %H:%M"),
            "steps": [], "resultPath": "", "error": "", "managerName": MANAGER_NAME,
            "createdBy": info["id"], "role": info["role"], "profileId": profile_id,
            "actor": {**info, "profileId": profile_id}, "pendingStep": None,
            "planSource": "", "planProvider": "", "planProviderName": "", "planModel": "",
            "planCost": None, "planFallbackReason": "", "finalSummary": "",
            "synthesisProvider": "", "synthesisModel": "", "synthesisCost": None,
            "synthesisFallbackReason": "", "calls": 0, "transcript": []}
    task["progress"] = {"done": 0, "terminal": 0, "total": 0}
    _tasks(data).insert(0, task)
    _save(data)
    _enqueue(task["id"], info)
    return {"ok": True, "task": _public_task(task), "tasks": list_tasks()["items"]}


def list_tasks(_payload=None):
    data = _snapshot()
    rows = sorted(_tasks(data), key=lambda item: item.get("createdAt") or "", reverse=True)
    return {"ok": True, "items": [_public_task(row) for row in rows[:20]]}


def _find_task(data, payload):
    task_id = str((payload or {}).get("id") or (payload or {}).get("taskId") or "").strip()
    return task_id, next((item for item in _tasks(data) if item.get("id") == task_id), None)


def _check_actor_for_task(task, actor, payload=None):
    info = manager_registry.normalize_actor(actor, payload)
    if info["role"] and not manager_registry.actor_can(info, "editor"):
        return info, "دور viewer للعرض فقط؛ لا يستطيع تنفيذ أو اعتماد مهام Muse"
    task_profile = str(task.get("profileId") or "")
    if (info["profileId"] and task_profile and info["profileId"] != task_profile
            and info["role"] not in ("admin", "owner")):
        return info, "المهمة تابعة لبروفايل مختلف"
    return info, ""


def approve_step(payload, actor=None):
    payload = payload or {}
    data = _snapshot()
    _task_id, task = _find_task(data, payload)
    if not task:
        return {"ok": False, "message": "مفيش مهمة بالرقم ده"}
    info, problem = _check_actor_for_task(task, actor, payload)
    if problem:
        return {"ok": False, "message": problem}
    steps = task.get("steps") or []
    index = payload.get("stepIndex", payload.get("step", payload.get("index", task.get("pendingStep"))))
    if not isinstance(index, int) or not 0 <= index < len(steps):
        return {"ok": False, "message": "مفيش خطوة منتظرة موافقة"}
    step = steps[index]
    if not step.get("approvalRequired") or step.get("status") in _TERMINAL:
        return {"ok": False, "message": "الخطوة دي مش منتظرة موافقة"}
    step["approved"] = True
    step["approvalStatus"] = "approved"
    step["approvedBy"] = info["id"]
    step["approvedAt"] = time.strftime("%Y-%m-%d %H:%M")
    step["status"] = "pending"
    task["pendingStep"] = None
    task["status"] = "queued"
    task["error"] = ""
    task.setdefault("transcript", []).append({
        "at": time.strftime("%H:%M:%S"), "from": "user", "to": "manager",
        "kind": "approval", "text": "تمت الموافقة على الخطوة %d" % index})
    _progress(task)
    _save(data)
    _enqueue(task["id"], info)
    return {"ok": True, "task": _public_task(task), "tasks": list_tasks()["items"]}


def reject_step(payload, actor=None):
    payload = payload or {}
    data = _snapshot()
    _task_id, task = _find_task(data, payload)
    if not task:
        return {"ok": False, "message": "مفيش مهمة بالرقم ده"}
    info, problem = _check_actor_for_task(task, actor, payload)
    if problem:
        return {"ok": False, "message": problem}
    steps = task.get("steps") or []
    index = payload.get("stepIndex", payload.get("step", payload.get("index", task.get("pendingStep"))))
    if not isinstance(index, int) or not 0 <= index < len(steps):
        return {"ok": False, "message": "مفيش خطوة منتظرة موافقة"}
    step = steps[index]
    if step.get("status") in _TERMINAL:
        return {"ok": False, "message": "الخطوة دي خلصت أو اتخطت بالفعل"}
    step["approved"] = False
    step["approvalStatus"] = "rejected"
    step["rejectedBy"] = info["id"]
    step["rejectedAt"] = time.strftime("%Y-%m-%d %H:%M")
    step["status"] = "skipped"
    step["output"] = "رفض المستخدم تنفيذ الخطوة؛ تم تخطيها ولم يتم تنفيذها."
    task["pendingStep"] = None
    task["status"] = "queued"
    task["error"] = ""
    task.setdefault("transcript", []).append({
        "at": time.strftime("%H:%M:%S"), "from": "user", "to": "manager",
        "kind": "rejection", "text": "تم رفض الخطوة %d وتخطيها" % index})
    _progress(task)
    _save(data)
    _enqueue(task["id"], info)
    return {"ok": True, "task": _public_task(task), "tasks": list_tasks()["items"]}


def resume(payload, actor=None):
    payload = payload or {}
    data = _snapshot()
    task_id, task = _find_task(data, payload)
    if not task:
        return {"ok": False, "message": "مفيش مهمة بالرقم ده"}
    _info, problem = _check_actor_for_task(task, actor, payload)
    if problem:
        return {"ok": False, "message": problem}
    if task.get("status") in ("running", "queued"):
        return {"ok": True, "message": "شغالة أصلاً", "tasks": list_tasks()["items"]}
    if task.get("status") == "done":
        return {"ok": True, "message": "المهمة خلصت بالفعل", "task": _public_task(task),
                "tasks": list_tasks()["items"]}
    if task.get("status") == "awaiting_approval":
        return {"ok": False, "message": "المهمة منتظرة موافقة على خطوة حساسة",
                "task": _public_task(task), "tasks": list_tasks()["items"]}
    _STOP.discard(task_id)
    for step in task.get("steps") or []:
        if step.get("status") in ("failed", "running"):
            step["status"] = "pending"
            step["attempts"] = 0
    pending = task.get("pendingStep")
    steps = task.get("steps") or []
    if (isinstance(pending, int) and 0 <= pending < len(steps)
            and steps[pending].get("approvalRequired") and not steps[pending].get("approved")):
        steps[pending]["status"] = "awaiting_approval"
        task["status"] = "awaiting_approval"
        _save(data)
        return {"ok": False, "message": "المهمة منتظرة موافقة على خطوة حساسة",
                "task": _public_task(task), "tasks": list_tasks()["items"]}
    task["previousCalls"] = int(task.get("calls") or 0)
    task["calls"] = 0
    task["finalSummary"] = "" if task.get("status") != "done" else task.get("finalSummary") or ""
    task["status"] = "queued"
    task["error"] = ""
    task["resumedAt"] = time.strftime("%Y-%m-%d %H:%M")
    _save(data)
    _enqueue(task_id, _info)
    app_log.log("orchestrator.resume", task=task_id)
    return {"ok": True, "task": _public_task(task), "tasks": list_tasks()["items"]}


def stop(payload, actor=None):
    payload = payload or {}
    data = _snapshot()
    task_id, task = _find_task(data, payload)
    if not task_id:
        return {"ok": False, "message": "مفيش مهمة"}
    if task:
        _info, problem = _check_actor_for_task(task, actor, payload)
        if problem:
            return {"ok": False, "message": problem}
    _STOP.add(task_id)
    if task and task.get("status") in ("queued", "running", "awaiting_approval"):
        task["status"] = "stopping" if task.get("status") != "awaiting_approval" else "stopped"
        if task["status"] == "stopped":
            task["stoppedAt"] = time.strftime("%Y-%m-%d %H:%M")
    _save(data)
    app_log.log("orchestrator.stop", task=task_id)
    return {"ok": True, "tasks": list_tasks()["items"]}


def recover():
    """المهام الشغالة وقت الإغلاق تتعلّم منقطعة؛ انتظار الموافقة يفضل محفوظاً."""
    data = _snapshot()
    changed = False
    for task in _tasks(data):
        if task.get("status") in ("running", "queued", "stopping"):
            task["status"] = "interrupted"
            task["error"] = "اتقطعت لأن المحرك اتقفل في نص التنفيذ"
            changed = True
    if changed:
        _save(data)
