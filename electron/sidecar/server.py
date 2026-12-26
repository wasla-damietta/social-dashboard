"""المحرك المحلي (sidecar): HTTP على 127.0.0.1 ببورت عشوائي + توكن.

كل منطق بايثون هنا: المزوّدون، المفاتيح، الاختبار، والشات. واجهة الإلكترون
بتكلّمه عبر البورت والتوكن بس — مفيش منطق مكرر في الواجهة.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

if getattr(sys, "frozen", False):  # نسخة PyInstaller: الموديولات متضمنة جواها
    ROOT = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from providers import PROVIDERS, TEXT  # noqa: E402
from providers import catalog, probe, provider_groups, store  # noqa: E402
from providers.base import clean_key, key_shape  # noqa: E402
import app_log  # noqa: E402
import files_api
import settings_api  # noqa: E402
import chats  # noqa: E402
import content_api  # noqa: E402
import publish_api  # noqa: E402
import studio_api  # noqa: E402
import gallery_api  # noqa: E402
import link_api  # noqa: E402
import google_link  # noqa: E402
import publish_assistant  # noqa: E402
import chat_actions  # noqa: E402
import auto_refresh  # noqa: E402
import telegram_bot  # noqa: E402
import secure_link  # noqa: E402
import youtube_upload  # noqa: E402
import accounts_api  # noqa: E402
import tools_api  # noqa: E402
import plugins_api  # noqa: E402
import platforms_api  # noqa: E402
import orchestrator  # noqa: E402
import linking_api
import memory
import meta_api  # noqa: E402
import control_api  # noqa: E402

TOKEN = os.environ.get("SIDECAR_TOKEN") or ""
PORT = int(os.environ.get("SIDECAR_PORT") or 0)
NEED_KEY = "محتاج مفتاح — من «المزوّدين» اختار مزوّد وحط مفتاحه، أو اسألني عادي والشات هيجاوب مجاناً من Pollinations."


def keys():
    return store.load()


def save(keys_map):
    store.save(keys_map)


def picks():
    """الموديل المختار لكل مزوّد من شاشة المزوّدين (data.json → model_picks)."""
    data = store.load_snapshot()
    rows = data.get("model_picks") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in (rows or {}).items() if k and v}


def set_pick(payload):
    key = (payload.get("provider") or "").strip()
    model = (payload.get("model") or "").strip()
    provider = PROVIDERS.get(key)
    if not provider:
        return {"ok": False, "message": "المزوّد ده مش بيتنفّذ من هنا لسه"}
    ids = [item.id for item in provider.models]
    if model and model not in ids:
        return {"ok": False, "message": "الموديل مش موجود عند المزوّد ده"}
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    rows = data.get("model_picks") if isinstance(data.get("model_picks"), dict) else {}
    if model:
        rows[key] = model
    else:
        rows.pop(key, None)
    data["model_picks"] = rows
    store.save_snapshot(data)
    app_log.log("provider.model", provider=key, model=model)
    return {"ok": True, "picks": rows}


def provider_models(_payload=None):
    """موديلات كل مزوّد بيتنفّذ فعلاً، بأسعارها، والمختار منها."""
    chosen = picks()
    out = []
    for key, provider in PROVIDERS.items():
        rows = []
        for model in provider.models:
            rows.append({"id": model.id, "label": model.label, "kind": model.kind,
                         "cost": model.cost, "note": model.note,
                         "prices": getattr(model, "prices", None)})
        out.append({"key": key, "name": provider.name, "site": getattr(provider, "site", ""),
                    "picked": chosen.get(key) or "", "models": rows})
    return {"ok": True, "items": out}


def _catalog_map():
    return {row[0]: {"name": row[1], "kind": row[2], "badge": row[3],
                     "line": row[4], "site": row[5]} for row in catalog.CATALOG}


def _custom_providers():
    data = store.load_snapshot()
    rows = data.get("custom_providers") if isinstance(data, dict) else None
    return [row for row in (rows or []) if isinstance(row, dict) and row.get("key")]


def provider_payload():
    saved = keys()
    known = _catalog_map()
    out = []
    seen = set()
    for key, name, mark, color, site, kind, group in provider_groups.entries():
        info = known.get(key) or {}
        entries = saved.get(key) or []
        last = probe.LAST.get(key)
        out.append({
            "key": key, "name": name, "mark": mark, "color": color,
            "kind": info.get("kind") or "نص", "badge": info.get("badge") or "مفتاح",
            "line": info.get("line") or "", "site": info.get("site") or site,
            "group": group, "auth": kind,
            "ready": key in PROVIDERS, "testable": probe.supported(key),
            "keys": [{"label": e.get("label") or "مفتاح",
                      "shape": key_shape(key, e.get("key"))} for e in entries],
            "lastTest": ({"ok": last[0], "message": last[1]} if last else None),
        })
        seen.add(key)
    for row in _custom_providers():
        key = row.get("key")
        if key in seen:
            continue
        entries = saved.get(key) or []
        out.append({
            "key": key, "name": row.get("name") or key, "mark": (row.get("name") or key)[:2].upper(),
            "color": row.get("color") or "#2E7BFF", "kind": "نص", "badge": "متوافق",
            "line": row.get("base") or "", "site": row.get("base") or "",
            "group": provider_groups.GROUP_TITLES[provider_groups.COMPATIBLE],
            "auth": provider_groups.COMPATIBLE,
            "ready": key in PROVIDERS, "testable": probe.supported(key),
            "keys": [{"label": e.get("label") or "مفتاح",
                      "shape": key_shape(key, e.get("key"))} for e in entries],
            "lastTest": None,
        })
    return out


def add_compatible(payload):
    name = (payload.get("name") or "").strip()
    base = (payload.get("base") or "").strip()
    key_value = (payload.get("key") or "").strip()
    if not name or not base.startswith("https://"):
        return {"ok": False, "message": "اكتب اسم المزوّد ورابط https للـ API"}
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    rows = [row for row in (data.get("custom_providers") or []) if isinstance(row, dict)]
    key = "custom_" + "".join(ch for ch in name.lower() if ch.isalnum())[:20]
    rows = [row for row in rows if row.get("key") != key]
    kind = (payload.get("kind") or "text").strip() or "text"
    model = (payload.get("model") or "").strip()
    rows.append({"key": key, "name": name[:40], "base": base[:200],
                 "kind": kind, "model": model[:80]})
    data["custom_providers"] = rows
    store.save_snapshot(data)
    if key_value:
        saved = keys()
        saved.setdefault(key, []).append({"label": "مفتاح", "key": clean_key(key_value, key)[0]})
        save(saved)
    app_log.log("provider.addCompatible", provider=key)
    return {"ok": True, "key": key, "items": provider_payload()}


def drop_compatible(payload):
    key = (payload.get("key") or "").strip()
    data = store.load_snapshot()
    if not isinstance(data, dict):
        data = {}
    data["custom_providers"] = [row for row in (data.get("custom_providers") or [])
                                if isinstance(row, dict) and row.get("key") != key]
    store.save_snapshot(data)
    return {"ok": True, "items": provider_payload()}


def chat(payload):
    from providers.router import Router
    text = (payload.get("message") or "").strip()
    chat_id = payload.get("chatId") or ""
    provider = (payload.get("provider") or "").strip()
    assistant_id = payload.get("assistantId") or ""
    system = (payload.get("system") or "").strip()
    history = []
    if chat_id:
        found = chats.get_chat({"id": chat_id})
        if found.get("ok"):
            stored = found["chat"]
            history = [(m.get("role", "user"), m.get("content", ""))
                       for m in stored.get("messages") or []]
            if not assistant_id:
                assistant_id = stored.get("assistant") or ""
    if not system:
        for item in chats.assistants()["items"]:
            if item.get("id") == assistant_id:
                system = item.get("system") or ""
                break
    if not system:
        system = "أنت مساعد مصري موجز وواضح."
    if not text and not history:
        return {"ok": False, "message": "اكتب رسالة الأول"}
    turns = history + ([("user", text)] if text else [])
    if chat_id and text:
        chats.append(chat_id, "user", text)
    try:
        router = Router(PROVIDERS, keys(),
                        pinned=({"*": provider} if provider else None),
                        preferred=["gemini", "openai"],
                        free_text=True, picks=picks())
        result = router.text(system, turns)
        app_log.log("chat.reply", provider=result.provider.name, chars=len(result.value or ""))
        answer = {"ok": True, "reply": result.value, "provider": result.provider.name,
                  "model": result.model, "note": result.note, "cost": result.cost}
        if chat_id:
            answer["chat"] = chats.append(chat_id, "assistant", result.value,
                                          {"provider": result.provider.name, "model": result.model})
        return answer
    except Exception as error:  # noqa: BLE001 - السبب بيرجع للواجهة بالحرف
        message = str(error) or type(error).__name__
        app_log.log("chat.error", error=message[:160])
        return {"ok": False, "needKey": True, "message": message}


def models(_payload=None):
    items = []
    for provider in provider_payload():
        if not provider.get("ready"):
            continue
        has_key = bool(provider.get("keys"))
        items.append({"key": provider["key"], "name": provider["name"],
                      "hasKey": has_key, "free": provider.get("badge") == "مجاني"})
    return {"ok": True, "items": items, "auto": "تلقائي"}


def add_key(payload):
    provider = payload.get("provider") or ""
    value, problem = clean_key(payload.get("value") or "", provider)
    if problem:
        return {"ok": False, "message": problem}
    if not value:
        return {"ok": False, "message": "الصق المفتاح أولاً"}
    saved = keys()
    store.add(saved, provider, (payload.get("label") or "مفتاح").strip() or "مفتاح", value)
    save(saved)
    app_log.log("key.add", provider=provider, length=len(value))
    return {"ok": True, "shape": key_shape(provider, value)}


def drop_key(payload):
    saved = keys()
    store.remove(saved, payload.get("provider") or "", int(payload.get("index") or 0))
    save(saved)
    return {"ok": True}


def test_key(payload):
    provider = payload.get("provider") or ""
    entries = keys().get(provider) or []
    if not entries:
        return {"ok": False, "message": "مفيش مفتاح محفوظ للمزوّد ده"}
    creds = {"key": entries[-1].get("key") or ""}
    ok, message = probe.run(provider, creds)
    app_log.log("provider.test", provider=provider, ok=ok)
    return {"ok": ok, "message": message}


class Handler(BaseHTTPRequestHandler):
    server_version = "SocialCounterSidecar/1.0"

    def log_message(self, *_args):  # noqa: A003 - نخفي لوج HTTP الافتراضي
        return

    def _send(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self):
        return bool(TOKEN) and self.headers.get("x-sidecar-token") == TOKEN

    def do_GET(self):  # noqa: N802 - اسم لازم من http.server
        if not self._allowed():
            return self._send({"ok": False, "message": "توكن غلط"}, 401)
        path = urlparse(self.path).path
        if path == "/health":
            return self._send({"ok": True, "providers": len(PROVIDERS),
                               "keys": sum(len(v or []) for v in keys().values())})
        if path == "/providers/models":
            return self._send(provider_models())
        if path == "/providers":
            return self._send({"ok": True, "items": provider_payload()})
        if path == "/settings":
            return self._send(settings_api.state())
        if path == "/backups":
            return self._send(settings_api.backups())
        if path == "/diagnostics":
            return self._send(settings_api.diagnostics())
        if path == "/chats":
            return self._send(chats.list_chats())
        if path == "/assistants":
            return self._send(chats.assistants())
        if path == "/models":
            return self._send(models())
        if path == "/reports":
            return self._send(content_api.reports())
        if path == "/content":
            return self._send(content_api.content())
        if path == "/posts":
            return self._send(publish_api.list_posts())
        if path == "/publishers":
            return self._send(publish_api.publishers())
        if path == "/assistant/publish/status":
            return self._send(publish_assistant.status())
        if path == "/assistant/publish/history":
            return self._send(publish_assistant.history())
        if path == "/chat/alerts":
            return self._send(chat_actions.alerts())
        if path == "/telegram/status":
            return self._send(telegram_bot.status())
        if path == "/reports/auto":
            return self._send(auto_refresh.status())
        if path == "/reports/changes":
            return self._send(auto_refresh.take_changes())
        if path == "/quota":
            try:
                import providers.quota as gemini_quota
                return self._send(dict(gemini_quota.summary(), ok=True))
            except Exception as error:  # noqa: BLE001
                return self._send({"ok": False, "message": str(error)[:120]})
        if path == "/google/status":
            return self._send(google_link.status())
        if path == "/link/sessions":
            return self._send(link_api.listing())
        if path == "/gallery":
            return self._send(gallery_api.gallery())
        if path == "/studio":
            return self._send(studio_api.capabilities())
        if path == "/accounts":
            return self._send(accounts_api.list_accounts())
        if path == "/control":
            return self._send(control_api.panel())
        if path == "/memory":
            return self._send(memory.search({"q": ""}))
        if path == "/projects":
            return self._send(memory.projects())
        if path == "/perms":
            return self._send(memory.perms())
        if path == "/files/list":
            query = parse_qs(urlparse(self.path).query)
            return self._send(files_api.listing({"path": (query.get("path") or [""])[0]}))
        if path == "/files/read":
            query = parse_qs(urlparse(self.path).query)
            return self._send(files_api.read({"path": (query.get("path") or [""])[0]}))
        if path == "/tasks":
            return self._send(orchestrator.list_tasks())
        if path == "/meta/test":
            return self._send(meta_api.test())
        if path == "/linking-guide":
            return self._send(linking_api.listing())
        if path == "/meta":
            return self._send(meta_api.catalog())
        if path == "/platforms":
            return self._send(platforms_api.listing())
        if path == "/tools":
            return self._send(tools_api.tools())
        if path == "/plugins":
            return self._send(plugins_api.plugins())
        return self._send({"ok": False, "message": "مش موجود"}, 404)

    def do_POST(self):  # noqa: N802
        if not self._allowed():
            return self._send({"ok": False, "message": "توكن غلط"}, 401)
        length = int(self.headers.get("content-length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._send({"ok": False, "message": "JSON غلط"}, 400)
        path = urlparse(self.path).path
        routes = {"/chat": chat, "/keys": add_key, "/keys/delete": drop_key,
                  "/test": test_key,
                  "/settings/downloadDir": settings_api.set_download_dir,
                  "/settings/profile": settings_api.set_profile,
                  "/settings/profile/add": settings_api.add_profile,
                  "/backup/create": settings_api.create_backup,
                  "/backup/restore": settings_api.restore_backup,
                  "/chats/new": chats.new_chat,
                  "/chats/get": chats.get_chat,
                  "/chats/delete": chats.delete_chat,
                  "/chats/rename": chats.rename_chat,
                  "/assistants/set": chats.set_assistant,
                  "/assistants/add": chats.add_assistant,
                  "/assistants/delete": chats.drop_assistant,
                  "/assistants/update": chats.update_assistant,
                  "/reports/refresh": content_api.refresh,
                  "/content/delete": content_api.delete_item,
                  "/reports/income": content_api.set_income,
                  "/posts/save": publish_api.save_post,
                  "/posts/delete": publish_api.delete_post,
                  "/publishers/creds": publish_api.save_creds,
                  "/publish": publish_api.publish,
                  "/publish/facebook/pages": publish_api.facebook_pages,
                  "/gallery/clean": gallery_api.clean,
                  "/assistant/publish/caption": publish_assistant.caption,
                  "/assistant/publish/token": publish_assistant.token_info,
                  "/chat/execute": chat_actions.execute,
                  "/chat/alerts": chat_actions.alerts,
                  "/secure-link/start": secure_link.start,
                  "/secure-link/status": secure_link.status,
                  "/youtube/upload/start": youtube_upload.start,
                  "/youtube/upload/finish": youtube_upload.finish,
                  "/youtube/upload/status": youtube_upload.status,
                  "/youtube/upload/go": youtube_upload.upload,
                  "/assistant/publish/preview": publish_assistant.preview,
                  "/assistant/publish/create": publish_assistant.create,
                  "/assistant/publish/go": publish_assistant.publish,
                  "/assistant/publish/retry": publish_assistant.retry,
                  "/assistant/publish/remove": publish_assistant.remove,
                  "/assistant/publish/run-due": publish_assistant.run_due,
                  "/google/link/start": google_link.start,
                  "/google/link/finish": google_link.finish,
                  "/google/link/stop": google_link.stop,
                  "/google/client": google_link.save_client,
                  "/link/session": link_api.mark,
                  "/link/session/clear": link_api.clear,
                  "/studio/generate": studio_api.generate,
                  "/studio/test": studio_api.test_media,
                  "/reports/auto": auto_refresh.set_settings,
                  "/reports/auto/run": auto_refresh.run,
                  "/studio/translate": studio_api.translate,
                  "/accounts/list": accounts_api.list_accounts,
                  "/accounts/add": accounts_api.add_account,
                  "/accounts/fields": accounts_api.save_fields,
                  "/accounts/delete": accounts_api.delete_account,
                  "/profiles/ensure": accounts_api.ensure_profile,
                  "/plugins/toggle": plugins_api.toggle,
                  "/plugins/add": plugins_api.add,
                  "/plugins/delete": plugins_api.delete,
                  "/plugins/check": plugins_api.check,
                  "/telegram/save": telegram_bot.save,
                  "/telegram/test": telegram_bot.test,
                  "/telegram/chats": telegram_bot.chats,
                  "/telegram/post": telegram_bot.post,
                  "/providers/model": set_pick,
                  "/providers/add-compatible": add_compatible,
                  "/providers/drop-compatible": drop_compatible,
                  "/linking-guide/export": linking_api.export,
                  "/meta/run": meta_api.run,
                  "/meta/creds": meta_api.save_creds,
                  "/orchestrate": orchestrator.start,
                  "/tasks/stop": orchestrator.stop,
                  "/tasks/resume": orchestrator.resume,
                  "/memory/add": memory.add_memory,
                  "/memory/search": memory.search,
                  "/projects/add": memory.add_project,
                  "/projects/link": memory.link_file,
                  "/perms/set": memory.set_perm}
        handler = routes.get(path)
        if not handler:
            return self._send({"ok": False, "message": "مش موجود"}, 404)
        return self._send(handler(payload))


def main():
    global PORT
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    PORT = server.server_address[1]
    print(json.dumps({"port": PORT}), flush=True)  # الإلكترون بيقرا البورت من هنا
    app_log.log("sidecar.start", port=PORT)
    try:  # بروفايل ADHAM موجود دايمًا (من غير ما نغيّر البروفايل النشط)
        accounts_api.ensure_profile({"name": "ADHAM", "switch": False})
    except Exception as error:  # noqa: BLE001 - مش حرج
        app_log.log("profile.ensure.error", error=str(error)[:120])
    try:  # التحديث الدوري للأرقام
        auto_refresh.start()
    except Exception as error:  # noqa: BLE001 - مش حرج
        app_log.log("auto_refresh.start.error", error=str(error)[:120])
    try:  # أي مهمة اتقطعت في نصها تتعلّم كده بدل ما تفضل شغالة
        orchestrator.recover()
    except Exception as error:  # noqa: BLE001 - الاستعادة مش حرجة
        app_log.log("orchestrator.recover.error", error=str(error)[:120])
    server.serve_forever()


if __name__ == "__main__":
    main()
