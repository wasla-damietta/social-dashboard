"""محادثات الشات: محفوظة على القرص + مساعدين متعددين.

المساحة القديمة (legacy): chats.json و assistants.json في مجلد بيانات
التطبيق زي ما هي. أي مستخدم محلي تاني: نفس الأسماء جوه مجلد مساحته
المعزولة (providers.store.workspace_folder). الكتابة ذرّية (ملف مؤقت ثم
استبدال) عشان ما نضيّعش محادثة لو التطبيق قفل فجأة.
"""
import json
import os
import secrets
import time

from providers import store

CHATS = "chats.json"
ASSISTANTS = "assistants.json"

ASSISTANT_SEED = [
    {"id": "manager", "name": "المدير", "role": "manager", "model": "auto", "tools": ["chat"],
     "system": "أنت AI MANAGER. تدير الفريق وتقسّم المهام وتتابع التنفيذ وتجمع النتائج، وترد بالعربية بإيجاز."},
    {"id": "researcher", "name": "الباحث", "role": "researcher", "model": "auto", "tools": ["chat"],
     "system": "أنت AI RESEARCHER. تجمع الحقائق والمصادر وتلخّصها في نقاط دقيقة من غير حشو."},
    {"id": "writer", "name": "الكاتب", "role": "writer", "model": "auto", "tools": ["chat"],
     "system": "أنت AI WRITER. تكتب نصوص ومقالات ومنشورات عربية واضحة بجُمل قصيرة."},
    {"id": "programmer", "name": "المبرمج", "role": "programmer", "model": "auto", "tools": ["chat"],
     "system": "أنت AI PROGRAMMER. تكتب كود عملي وتصلّح الأخطاء وتشرح في سطرين."},
    {"id": "designer", "name": "المصمم", "role": "designer", "model": "auto", "tools": ["chat", "image"],
     "system": "أنت AI DESIGNER. تصف تكوين الصور والإضاءة والألوان، وتكتب برومبت إنجليزي جاهز لتوليد الصور."},
    {"id": "video_producer", "name": "منتج الفيديو", "role": "video_producer", "model": "auto",
     "tools": ["chat", "image", "video"],
     "system": "أنت AI VIDEO PRODUCER. تخطط المشاهد والحركة والمدة، وتكتب برومبتات فيديو جاهزة."},
    {"id": "voice_assistant", "name": "مساعد الصوت", "role": "voice_assistant", "model": "auto", "tools": ["chat"],
     "system": "أنت AI VOICE ASSISTANT. تجهّز نصوص التعليق الصوتي وتضبط النبرة والسرعة والإيقاع."},
    {"id": "analyst", "name": "المحلل", "role": "analyst", "model": "auto", "tools": ["chat"],
     "system": "أنت AI ANALYST. تفكّك الأرقام وتطلع خلاصة عملية في نقاط."},
    {"id": "reviewer", "name": "المراجع", "role": "reviewer", "model": "auto", "tools": ["chat"],
     "system": "أنت AI REVIEWER. تتحقق من الدقة والوضوح واللغة وتشير للأخطاء بالتحديد."},
    {"id": "publisher", "name": "الناشر", "role": "publisher", "model": "auto", "tools": ["chat", "publish"],
     "system": "أنت AI PUBLISHER. تجهّز المنشور النهائي (عنوان، وصف، وسوم) وتقول إيه اللي محتاج موافقة قبل النشر."},
    {"id": "automation", "name": "الأتمتة", "role": "automation", "model": "auto", "tools": ["chat"],
     "system": "أنت AI AUTOMATION. تحوّل الطلبات المتكررة إلى خطوات قابلة للتشغيل وتحدد المشغّل والشرط."},
    {"id": "memory_manager", "name": "مدير الذاكرة", "role": "memory_manager", "model": "auto", "tools": ["chat"],
     "system": "أنت AI MEMORY MANAGER. تنظّم المعرفة والقرارات والملفات وتلخّصها بما يخدم المشروع."},
]

ROLE_LIBRARY = {
    "manager": ("AI MANAGER", "يدير الفريق ويقسّم المهام ويتابع التنفيذ"),
    "researcher": ("AI RESEARCHER", "باحث يجمع الحقائق والنقاط المهمة"),
    "writer": ("AI WRITER", "كاتب يصيغ المحتوى النهائي"),
    "programmer": ("AI PROGRAMMER", "مبرمج يكتب ويصلّح الكود"),
    "designer": ("AI DESIGNER", "مصمم يكتب برومبتات الصور والتكوين"),
    "video_producer": ("AI VIDEO PRODUCER", "يخطط المشاهد وبرومبتات الفيديو"),
    "voice_assistant": ("AI VOICE ASSISTANT", "نص إلى صوت وتجهيز التعليق الصوتي"),
    "analyst": ("AI ANALYST", "محلل بيانات وتقارير"),
    "reviewer": ("AI REVIEWER", "مراجع يتحقق من الدقة والوضوح"),
    "publisher": ("AI PUBLISHER", "يجهّز المحتوى للنشر"),
    "automation": ("AI AUTOMATION", "مهام متكررة وعمليات آلية"),
    "memory_manager": ("AI MEMORY MANAGER", "يدير الذاكرة المشتركة والملفات"),
}

DEFAULT_ASSISTANTS = [
    {"id": "general", "name": "مساعد عام",
     "system": "أنت مساعد مصري موجز وواضح. تجاوب بالعامية المصرية لما يكون مناسب."},
    {"id": "writer", "name": "كاتب محتوى",
     "system": "أنت كاتب محتوى عربي. تكتب بوضوح وجُمل قصيرة، وتبعد عن الحشو."},
    {"id": "coder", "name": "مبرمج",
     "system": "أنت مبرمج مساعد. ترد بكود عملي مختصر وشرح سطرين."},
    {"id": "analyst", "name": "محلل بيانات",
     "system": "أنت محلل بيانات. تفكك الأرقام وتطلع خلاصة عملية في نقاط."},
]


def _path(name):
    # legacy: المجلد الأصلي؛ غيره: مجلد مساحة المستخدم المعزولة
    base = store.folder() if store.is_legacy_workspace() else store.workspace_folder()
    return os.path.join(base, name)


def _read(name, fallback):
    try:
        with open(_path(name), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else fallback
    except (OSError, ValueError):
        return fallback


def _write(name, data):
    target = _path(name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = "%s.tmp-%d-%s" % (target, os.getpid(), secrets.token_hex(4))
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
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


def _now():
    return time.strftime("%Y-%m-%d %H:%M")


def _new_id(prefix):
    return "%s%d" % (prefix, int(time.time() * 1000) % 10 ** 12)


# ---------- المساعدين ----------
ROLE_BY_ID = {"general": "manager", "writer": "writer", "coder": "programmer",
              "analyst": "researcher", "reviewer": "reviewer", "publisher": "publisher"}


def assistants():
    data = _read(ASSISTANTS, {})
    stored = data.get("items")
    if stored:
        rename = {"general": "manager", "coder": "programmer"}  # الأربعة القدام ياخدوا الأدوار الجديدة
        seen = {}
        for item in stored:
            item["id"] = rename.get(item.get("id"), item.get("id"))
            if item["id"] not in seen:
                seen[item["id"]] = item
        stored = list(seen.values())
        data["items"] = stored
        by_id = {item.get("id"): item for item in stored}
        for seed in ASSISTANT_SEED:  # المساعدين الجدد بيتضافوا والقدام بيتحدثوا
            found = by_id.get(seed["id"])
            if not found:
                stored.append(dict(seed))
                continue
            for field in ("role", "tools", "model"):
                if not found.get(field):
                    found[field] = seed[field]
            if found.get("id") == "analyst" and found.get("role") == "researcher":
                found["role"] = "analyst"  # تصحيح دور قديم اتحفظ بالغلط
            if not found.get("system"):
                found["system"] = seed["system"]
        data["items"] = stored
        _write(ASSISTANTS, data)
        items = stored
    else:
        items = [dict(seed) for seed in ASSISTANT_SEED]
        data["items"] = items
        _write(ASSISTANTS, data)
    for item in items:  # المساعدين القدامى بياخدوا دور وأدوات افتراضية
        item.setdefault("role", ROLE_BY_ID.get(item.get("id"), "writer"))
        item.setdefault("tools", ["chat"])
        item.setdefault("model", "")
    active = data.get("active") or (items[0]["id"] if items else "general")
    return {"ok": True, "items": items, "active": active,
            "roles": [{"id": key, "name": value[0], "about": value[1]}
                      for key, value in ROLE_LIBRARY.items()]}


def set_assistant(payload):
    data = _read(ASSISTANTS, {})
    items = data.get("items") or DEFAULT_ASSISTANTS
    wanted = payload.get("id") or ""
    if wanted not in [item.get("id") for item in items]:
        return {"ok": False, "message": "المساعد مش موجود"}
    data["items"] = items
    data["active"] = wanted
    _write(ASSISTANTS, data)
    return {"ok": True, "active": wanted}


def add_assistant(payload):
    name = (payload.get("name") or "").strip()
    system = (payload.get("system") or "").strip()
    if not name:
        return {"ok": False, "message": "اكتب اسم للمساعد"}
    data = _read(ASSISTANTS, {})
    items = data.get("items") or list(DEFAULT_ASSISTANTS)
    new_id = _new_id("a")
    items.append({"id": new_id, "name": name[:40], "system": system or "أنت مساعد مصري موجز وواضح."})
    data["items"] = items
    data["active"] = new_id
    _write(ASSISTANTS, data)
    return {"ok": True, "items": items, "active": new_id}


def drop_assistant(payload):
    data = _read(ASSISTANTS, {})
    items = data.get("items") or list(DEFAULT_ASSISTANTS)
    wanted = payload.get("id") or ""
    items = [item for item in items if item.get("id") != wanted]
    if not items:
        items = list(DEFAULT_ASSISTANTS)
    data["items"] = items
    data["active"] = items[0]["id"]
    _write(ASSISTANTS, data)
    return {"ok": True, "items": items, "active": data["active"]}


# ---------- المحادثات ----------
def _store():
    data = _read(CHATS, {})
    if not isinstance(data.get("chats"), list):
        data["chats"] = []
    return data


def list_chats(_payload=None):
    data = _store()
    items = []
    for chat in data["chats"]:
        messages = chat.get("messages") or []
        items.append({"id": chat.get("id"), "title": chat.get("title") or "محادثة",
                      "updatedAt": chat.get("updatedAt") or chat.get("createdAt") or "",
                      "count": len(messages)})
    items.sort(key=lambda item: item.get("updatedAt") or "", reverse=True)
    return {"ok": True, "items": items, "active": data.get("active") or ""}


def new_chat(payload):
    data = _store()
    chat = {"id": _new_id("c"), "title": (payload.get("title") or "محادثة جديدة")[:60],
            "assistant": payload.get("assistant") or assistants()["active"],
            "createdAt": _now(), "updatedAt": _now(), "messages": []}
    data["chats"].append(chat)
    data["active"] = chat["id"]
    _write(CHATS, data)
    return {"ok": True, "chat": chat}


def get_chat(payload):
    data = _store()
    wanted = payload.get("id") or data.get("active")
    for chat in data["chats"]:
        if chat.get("id") == wanted:
            data["active"] = wanted
            _write(CHATS, data)
            return {"ok": True, "chat": chat}
    return {"ok": False, "message": "المحادثة مش موجودة"}


def delete_chat(payload):
    data = _store()
    wanted = payload.get("id") or ""
    data["chats"] = [chat for chat in data["chats"] if chat.get("id") != wanted]
    if data.get("active") == wanted:
        data["active"] = data["chats"][-1]["id"] if data["chats"] else ""
    _write(CHATS, data)
    return {"ok": True, "active": data.get("active") or ""}


def rename_chat(payload):
    data = _store()
    wanted = payload.get("id") or ""
    title = (payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "message": "اكتب عنوان"}
    for chat in data["chats"]:
        if chat.get("id") == wanted:
            chat["title"] = title[:60]
            _write(CHATS, data)
            return {"ok": True}
    return {"ok": False, "message": "المحادثة مش موجودة"}


def append(chat_id, role, content, meta=None):
    """يضيف رسالة ويحفظ. بيرجّع المحادثة بعد التحديث."""
    data = _store()
    for chat in data["chats"]:
        if chat.get("id") != chat_id:
            continue
        message = {"role": role, "content": content, "ts": _now()}
        if meta:
            message.update(meta)
        chat.setdefault("messages", []).append(message)
        chat["updatedAt"] = _now()
        if role == "user" and (chat.get("title") in (None, "", "محادثة جديدة")):
            chat["title"] = content.strip().replace("\n", " ")[:60] or "محادثة"
        data["active"] = chat_id
        _write(CHATS, data)
        return chat
    return None


DEFAULT_TOOLS = ["chat"]


def update_assistant(payload):
    """تعديل دور المساعد وأدواته وموديله وشخصيته."""
    wanted = (payload.get("id") or "").strip()
    data = _read(ASSISTANTS, {})
    items = data.get("items") or list(DEFAULT_ASSISTANTS)
    found = None
    for item in items:
        if item.get("id") == wanted:
            found = item
            break
    if not found:
        return {"ok": False, "message": "المساعد مش موجود"}
    if payload.get("name"):
        found["name"] = str(payload["name"])[:60]
    if payload.get("role") in ROLE_LIBRARY:
        found["role"] = payload["role"]
    if payload.get("model") is not None:
        found["model"] = str(payload["model"])[:80]
    if isinstance(payload.get("tools"), list):
        found["tools"] = [str(tool)[:30] for tool in payload["tools"]]
    if payload.get("system") is not None:
        found["system"] = str(payload["system"])[:2000]
    data["items"] = items
    _write(ASSISTANTS, data)
    return {"ok": True, "assistant": found, "items": items}
