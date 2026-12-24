"""محادثات الشات: محفوظة على القرص + مساعدين متعددين.

كل حاجة في مجلد بيانات التطبيق (نفس مجلد المفاتيح): chats.json و assistants.json.
الكتابة ذرّية (ملف مؤقت ثم استبدال) عشان ما نضيّعش محادثة لو التطبيق قفل فجأة.
"""
import json
import os
import time

from providers import store

CHATS = "chats.json"
ASSISTANTS = "assistants.json"

ROLE_LIBRARY = {
    "manager": ("AI MANAGER", "يدير الفريق ويقسّم المهام ويتابع التنفيذ"),
    "researcher": ("AI RESEARCHER", "باحث يجمع الحقائق والنقاط المهمة"),
    "writer": ("AI WRITER", "كاتب يصيغ المحتوى النهائي"),
    "reviewer": ("AI REVIEWER", "مراجع يتحقق من الدقة والوضوح"),
    "programmer": ("AI PROGRAMMER", "مبرمج يكتب ويصلّح الكود"),
    "publisher": ("AI PUBLISHER", "يجهّز المحتوى للنشر"),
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
    return os.path.join(store.folder(), name)


def _read(name, fallback):
    try:
        with open(_path(name), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else fallback
    except (OSError, ValueError):
        return fallback


def _write(name, data):
    os.makedirs(store.folder(), exist_ok=True)
    temp = _path(name) + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(temp, _path(name))


def _now():
    return time.strftime("%Y-%m-%d %H:%M")


def _new_id(prefix):
    return "%s%d" % (prefix, int(time.time() * 1000) % 10 ** 12)


# ---------- المساعدين ----------
ROLE_BY_ID = {"general": "manager", "writer": "writer", "coder": "programmer",
              "analyst": "researcher", "reviewer": "reviewer", "publisher": "publisher"}


def assistants():
    data = _read(ASSISTANTS, {})
    items = data.get("items") or DEFAULT_ASSISTANTS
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
