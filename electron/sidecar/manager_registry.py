"""سجل Muse الموحّد للبلجينات والأدوات داخل Social Counter.

السجل ده مصدر الحقيقة للتخطيط والواجهة: بيجمع القدرات الداخلية، بلجينات
النشر/القراءة، مزوّدي الذكاء المنفّذين فعلاً وكتالوجاتهم، أدوات Meta،
كتالوج الأدوات والمنصات، والإضافات الخارجية غير المربوطة داخل التطبيق.

قواعد صارمة:
- مفيش أي قيمة سرية بتطلع من هنا؛ بنرجّع وجود الحقل فقط.
- رابط في كتالوج أو اتصال Muse خارج التطبيق لا يعني اتصالاً داخل التطبيق.
- ``usable`` تعني أن Muse يقدر يستخدم العنصر الآن لهذا المستخدم/البروفايل،
  و``usableWithApproval`` تعني أنه جاهز لكن التنفيذ الحساس يحتاج موافقة.
"""
import json

import secure
from providers import PROVIDERS, ai_tools, catalog, meta_tools, platforms, provider_groups, store

MANAGER_NAME = "Muse"
USER_ROLES = ("viewer", "editor", "admin", "owner")
ROLE_RANK = {role: index for index, role in enumerate(USER_ROLES)}

# أدوار المساعدين الموجودة في chats.py، مع أدوار متخصصة إضافية تتحول عند
# البحث عن المساعد إلى أقرب دور مسجل. Muse نفسه هو المدير، مش منفذاً لكل شيء.
SPECIALISTS = {
    "manager": ("Muse", "المدير: يوزّع المهام، يتابع، يتحقق، ويجمّع النتيجة", ["chat", "memory", "files", "account", "security", "delete", "spend", "publish", "facebook", "meta"]),
    "researcher": ("AI RESEARCHER", "باحث يجمع الحقائق والنقاط المهمة بإيجاز", ["chat", "memory", "files", "facebook", "meta"]),
    "writer": ("AI WRITER", "كاتب يصيغ النتيجة نصاً عربياً واضحاً جاهزاً", ["chat", "memory", "files"]),
    "programmer": ("AI PROGRAMMER", "مبرمج يكتب كوداً أو يصلّحه مع شرح قصير", ["chat", "memory", "files"]),
    "designer": ("AI DESIGNER", "مصمم يجهّز تكوين الصورة وبرومبت التوليد", ["chat", "image", "memory", "files"]),
    "video_producer": ("AI VIDEO PRODUCER", "منتج فيديو يخطط المشاهد والحركة والمدة", ["chat", "image", "video", "memory", "files"]),
    "voice_assistant": ("AI VOICE ASSISTANT", "يجهّز نص التعليق الصوتي والنبرة والإيقاع", ["chat", "memory", "files"]),
    "analyst": ("AI ANALYST", "محلل يفكك الأرقام ويطلع خلاصة عملية", ["chat", "memory", "files", "facebook", "meta"]),
    "reviewer": ("AI REVIEWER", "مراجع يتحقق من الدقة والوضوح ويصحّح الأخطاء", ["chat", "memory", "files"]),
    "publisher": ("AI PUBLISHER", "يجهّز المنشور والمسودة ويحدد ما يحتاج موافقة", ["chat", "publish", "facebook", "meta", "memory", "files"]),
    "automation": ("AI AUTOMATION", "يحوّل الطلبات المتكررة إلى خطوات وجدولة آمنة", ["chat", "memory", "files", "publish", "facebook", "meta", "account"]),
    "memory_manager": ("AI MEMORY MANAGER", "ينظّم الذاكرة والملفات ويلخّصها للمشروع", ["chat", "memory", "files"]),
    "scheduler": ("AI SCHEDULER", "يجهّز الجدولة والتوقيتات من غير نشر تلقائي", ["chat", "publish", "facebook", "meta", "memory", "files"]),
    "comments": ("AI COMMENTS", "يجهّز الردود على التعليقات للمراجعة قبل الإرسال", ["chat", "facebook", "meta", "memory", "files"]),
    "caption": ("AI CAPTION", "يكتب كابشن مصرياً واضحاً مناسباً للمنصة", ["chat", "memory", "files"]),
    "reelscript": ("AI REEL SCRIPT", "يكتب سكربت ريلز قصيراً بمشاهد وتعليق صوتي", ["chat", "image", "video", "memory", "files"]),
    "hashtags": ("AI HASHTAGS", "يختار هاشتاجات مناسبة من غير حشو", ["chat", "memory", "files"]),
    "translator": ("AI TRANSLATOR", "يترجم مع الحفاظ على المعنى والنبرة", ["chat", "memory", "files"]),
}
ROLE_ASSISTANT = {
    "scheduler": "automation", "comments": "publisher", "caption": "writer",
    "reelscript": "video_producer", "hashtags": "writer", "translator": "writer",
}

TOOLS = ("chat", "image", "video", "publish", "facebook", "meta", "files",
         "memory", "delete", "account", "security", "spend")
# أدوات حساسة بطبيعتها. facebook/meta يتوقفان على action: القراءة آمنة،
# أما النشر/الإرسال/الكتابة فيحتاج موافقة.
APPROVAL_TOOLS = {"image", "video", "publish", "delete", "account", "security", "spend"}
APPROVAL_ACTIONS = {"publish", "send", "write", "delete", "spend", "account",
                    "security", "generate", "schedule", "upload", "connect",
                    "install", "enable", "link", "setup"}
SAFE_ACTIONS = {"read", "prepare", "draft", "summarize", "plan", "check"}

STATUS_LABELS = {
    "connected": "متصل داخل التطبيق",
    "configured": "مُعدّ داخل التطبيق",
    "ready": "جاهز داخل التطبيق",
    "free_ready": "جاهز مجاناً داخل التطبيق",
    "share_only": "مشاركة يدوية فقط",
    "manual_only": "يدوي فقط",
    "linked_manual": "حساب محفوظ — استخدام يدوي",
    "missing_credentials": "ناقص بيانات الربط",
    "setup_required": "يحتاج إعداداً داخل التطبيق",
    "adapter_missing": "لا يوجد محوّل تنفيذ داخل التطبيق",
    "extension_missing": "إضافة غير مربوطة داخل التطبيق",
    "not_connected_inside_app": "غير متصل داخل التطبيق",
    "catalog_only": "كتالوج فقط — ليس اتصالاً",
    "disabled": "موقوف",
    "wip": "قيد التنفيذ",
    "error": "فيه خطأ في الإعداد",
    "permission_denied": "غير متاح لدور/بروفايل المستخدم",
}

# احتياطي وصفي لو تعذّر استيراد plugins (مثلاً غياب httpx في بيئة اختبار).
# لا يُستخدم لادعاء اتصال؛ الحالة تتحسب من snapshot فقط.
_BUILTIN_PLUGINS = [
    ("telegram", "تيليجرام", "api", "token", "ready", "", [("token", "رمز البوت", True), ("chat", "القناة أو المجموعة", False)]),
    ("facebook", "فيسبوك (صفحة)", "api", "token", "ready", "image", [("token", "رمز وصول الصفحة", True), ("page", "معرّف الصفحة", False)]),
    ("instagram", "إنستجرام", "api", "token", "ready", "image", [("token", "رمز وصول الحساب", True), ("user", "معرّف حساب إنستجرام التجاري", False)]),
    ("tiktok", "تيك توك", "api", "token", "ready", "video", [("token", "رمز وصول TikTok", True)]),
    ("youtube", "يوتيوب", "share", "share", "ready", "", []),
    ("bluesky", "Bluesky", "api", "token", "ready", "", [("handle", "اسم الحساب", False), ("password", "كلمة مرور تطبيق", True)]),
    ("mastodon", "Mastodon", "api", "token", "ready", "", [("instance", "السيرفر", False), ("token", "رمز الوصول", True)]),
    ("discord", "Discord", "api", "token", "ready", "", [("webhook", "رابط الويب هوك", True)]),
    ("x", "X", "share", "share", "ready", "", []),
    ("threads", "ثريدز", "share", "share", "ready", "", []),
    ("whatsapp", "واتساب", "share", "share", "ready", "", []),
    ("reddit", "ريديت", "share", "share", "ready", "", []),
    ("metaads", "Meta Ads (قراءة)", "read", "token", "ready", "", [("token", "توكن فيه ads_read", True), ("account", "معرّف الحساب الإعلاني", False)]),
    ("gworkspace", "Google Workspace (قراءة)", "read", "oauth", "ready", "", [("token", "توكن Google للقراءة", True)]),
]

_EXTERNAL = [
    ("runway", "Runway", "توليد فيديو خارجي", "https://runwayml.com/"),
    ("canva", "Canva", "تصميم خارجي", "https://www.canva.com/"),
    ("vidiq", "vidIQ", "بحث وتحليل يوتيوب خارجي", "https://vidiq.com/"),
    ("meta_ai", "Meta AI", "محادثات Meta AI خارج التطبيق", "https://www.meta.ai/"),
    ("github", "GitHub", "مستودعات وكود خارج التطبيق", "https://github.com/"),
]


def normalize_actor(actor=None, payload=None):
    """يحوّل أشكال actor المختلفة إلى {id,name,role,profileId} من غير أسرار."""
    source = {}
    if isinstance(payload, dict):
        source.update(payload)
    if isinstance(actor, dict):
        source.update(actor)
        nested = actor.get("actor") or actor.get("user")
        if isinstance(nested, dict):
            merged = dict(nested)
            merged.update({k: v for k, v in actor.items() if k not in ("actor", "user")})
            source.update(merged)
    elif actor:
        source["id"] = actor
    nested = source.get("actor") or source.get("user")
    if isinstance(nested, dict):
        merged = dict(nested)
        merged.update({k: v for k, v in source.items() if k not in ("actor", "user")})
        source = merged
    role = str(source.get("role") or source.get("userRole") or source.get("user_role") or "").strip().lower()
    if role not in USER_ROLES:
        role = ""
    return {
        "id": str(source.get("id") or source.get("userId") or source.get("createdBy")
                  or source.get("username") or "").strip(),
        "name": str(source.get("name") or source.get("displayName") or "").strip(),
        "role": role,
        "profileId": str(source.get("profileId") or source.get("profile_id")
                         or source.get("profile") or "").strip(),
        "legacyWorkspace": bool(source.get("legacyWorkspace")
                                or source.get("legacy_workspace")),
    }


def actor_can(actor, minimum="editor"):
    """غياب actor توافقاً مع المسار القديم؛ وجود دور معروف يفرض الحد."""
    info = normalize_actor(actor)
    if not info["role"]:
        return True
    return ROLE_RANK[info["role"]] >= ROLE_RANK[minimum]


def _snapshot():
    try:
        data = store.load_snapshot()
    except Exception:  # noqa: BLE001 - السجل يعرض حالة ناقصة بدل ما يقع
        return {}
    return data if isinstance(data, dict) else {}


def _keys():
    """وجود مفاتيح المزودين فقط؛ القيم لا تخرج من هذه الدالة للواجهة."""
    try:
        from server import keys as keys_fn  # noqa: PLC0415 - نفس مصدر server
        data = keys_fn()
    except Exception:  # noqa: BLE001 - server قد لا يكون محملاً في الاختبارات
        try:
            data = store.load()
        except Exception:  # noqa: BLE001
            data = {}
    return data if isinstance(data, dict) else {}


def _picks(snapshot):
    rows = snapshot.get("model_picks") if isinstance(snapshot, dict) else None
    return {str(k): str(v) for k, v in (rows or {}).items() if k and v}


def _has_key(keys, provider):
    return any(isinstance(entry, dict) and str(entry.get("key") or "").strip()
               for entry in (keys.get(provider) or []))


def _open(value):
    try:
        opened = secure.open_account(value or {})
    except Exception:  # noqa: BLE001 - بيانات تالفة تعني غير مُعدة
        return {}
    return opened if isinstance(opened, dict) else {}


def _present(creds, name):
    return bool(str((creds or {}).get(name) or "").strip())


def _action(action_id, label, enabled, required_role="editor", approval=False,
            route_hint="", confirm=False):
    return {"id": action_id, "label": label, "enabled": bool(enabled),
            "requiresRole": required_role, "approvalRequired": bool(approval),
            "routeHint": route_hint, "confirm": bool(confirm)}


def _item(**fields):
    status = fields.get("status") or "setup_required"
    item = {
        "id": "", "key": "", "name": "", "category": "", "source": "",
        "status": status, "statusLabel": STATUS_LABELS.get(status, status),
        "description": "", "configured": False, "connected": False,
        "usable": False, "usableWithApproval": False, "manualOnly": False,
        "readOnly": False, "capabilities": [], "accessMode": "",
        "requiredRole": "editor", "approvalRequired": False,
        "approvalPolicy": "", "costRisk": "none", "estimatedCost": None,
        "missing": [], "setupStep": "", "nextAction": "", "actions": [],
        "lastVerifiedAt": "", "lastError": "", "profileId": "",
        "accountCount": 0, "url": "", "fields": [], "metadata": {}, "linking": {},
    }
    item.update(fields)
    item["statusLabel"] = STATUS_LABELS.get(item["status"], item["status"])
    return item


def _apply_actor(item, actor, active_profile):
    """يمنع استخدام عنصر مُعد لبروفايل آخر أو فوق صلاحية الدور."""
    role = actor.get("role") or ""
    profile = actor.get("profileId") or active_profile
    item["profileId"] = item.get("profileId") or profile
    owner_profile = item["metadata"].get("ownerProfileId") or ""
    profile_blocked = bool(owner_profile and profile and owner_profile != profile
                           and role not in ("admin", "owner"))
    role_blocked = bool(role and ROLE_RANK[role] < ROLE_RANK[item["requiredRole"]])
    if profile_blocked or role_blocked:
        item["usable"] = False
        item["usableWithApproval"] = False
        item["metadata"]["permissionBlocked"] = True
        item["metadata"]["permissionReason"] = (
            "العنصر مُعد لبروفايل مختلف" if profile_blocked else
            "دور المستخدم لا يسمح باستخدام هذا العنصر")
        if item["status"] in ("connected", "configured", "ready", "free_ready", "share_only"):
            item["status"] = "permission_denied"
            item["statusLabel"] = STATUS_LABELS["permission_denied"]
    for action in item["actions"]:
        needed = action.get("requiresRole") or "viewer"
        if role and ROLE_RANK[role] < ROLE_RANK.get(needed, 0):
            action["enabled"] = False
        if profile_blocked and action["id"] not in ("open", "view"):
            action["enabled"] = False
    return item


def _accounts(snapshot, profile):
    raw = snapshot.get("accounts") if isinstance(snapshot.get("accounts"), dict) else {}
    grouped = {}
    for key, value in raw.items():
        creds = _open(value)
        owner = str(creds.get("profile") or "shared")
        if profile and owner != profile:
            continue
        platform = str(key).split("#")[0].strip().lower()
        grouped.setdefault(platform, []).append({
            "key": str(key), "profile": owner,
            "hasSecret": bool(creds.get("key") or creds.get("token")),
            "pageConfigured": bool(creds.get("page") or creds.get("page_id")),
        })
    return grouped


def _facebook_state(snapshot, accounts, active_profile):
    publishers = snapshot.get("publishers") if isinstance(snapshot.get("publishers"), dict) else {}
    saved = _open(publishers.get("facebook") or {})
    oauth = _open(snapshot.get("facebook_oauth") or {})
    oauth_app = _open(snapshot.get("facebook_oauth_app") or {})
    oauth_ready = _present(oauth, "token") and _present(oauth, "page_id")
    publisher_ready = _present(saved, "token") and _present(saved, "page")
    account_rows = accounts.get("facebook") or []
    account_ready = any(row["hasSecret"] and row["pageConfigured"] for row in account_rows)
    configured = oauth_ready or publisher_ready or account_ready
    return {
        "configured": configured, "connected": configured,
        "source": "oauth" if oauth_ready else ("accounts" if account_ready else
                  ("publishers" if publisher_ready else "")),
        "accountCount": len(account_rows), "pageConfigured": bool(
            _present(oauth, "page_id") or _present(saved, "page") or
            any(row["pageConfigured"] for row in account_rows)),
        "tokenConfigured": bool(_present(oauth, "token") or _present(saved, "token") or
                                any(row["hasSecret"] for row in account_rows)),
        "oauthAppConfigured": bool(_present(oauth_app, "id") and _present(oauth_app, "secret")),
        "oauthConnected": oauth_ready,
        "connectedAt": str(oauth.get("connected_at") or ""),
        "profileId": active_profile,
    }


def _plugin_objects(snapshot):
    objects = {}
    import_error = ""
    try:
        from plugins import PLUGINS  # noqa: PLC0415
        objects.update(PLUGINS)
    except Exception as error:  # noqa: BLE001 - نعرض الكتالوج الوصفي بصدق
        import_error = str(error)[:160]
        for key, name, kind, auth, state, media, fields in _BUILTIN_PLUGINS:
            objects[key] = type("PluginInfo", (), {
                "key": key, "name": name, "kind": kind, "auth": auth,
                "state": state, "media": media, "fields": fields, "limit": 0,
                "help": "", "icon": "◆"})()
    custom_errors = []
    for spec in snapshot.get("custom_plugins") or []:
        try:
            from plugins.custom import JsonPlugin, parse_spec  # noqa: PLC0415
            plugin = JsonPlugin(parse_spec(json.dumps(spec, ensure_ascii=False)))
            objects[plugin.key] = plugin
        except Exception as error:  # noqa: BLE001 - مواصفة غلط تظهر كخطأ
            name = spec.get("name") if isinstance(spec, dict) else "Custom JSON"
            custom_errors.append((str(name or "Custom JSON")[:40], str(error)[:160]))
    return objects, import_error, custom_errors


def _plugin_items(snapshot, accounts, active_profile, actor_profile=None):
    publishers = snapshot.get("publishers") if isinstance(snapshot.get("publishers"), dict) else {}
    off = set(snapshot.get("plugin_off") or [])
    plugins, import_error, custom_errors = _plugin_objects(snapshot)
    items = []
    for key, plugin in plugins.items():
        creds = _open(publishers.get(key) or {})
        # فيسبوك قد يكون مربوطاً من الحسابات لا من publishers.
        if key == "facebook" and not (_present(creds, "token") and _present(creds, "page")):
            oauth = _open(snapshot.get("facebook_oauth") or {})
            if _present(oauth, "token") and _present(oauth, "page_id"):
                creds = {"token": oauth.get("token"), "page": oauth.get("page_id")}
        if key == "facebook" and not (_present(creds, "token") and _present(creds, "page")):
            raw_accounts = snapshot.get("accounts") if isinstance(snapshot.get("accounts"), dict) else {}
            for account_key, value in raw_accounts.items():
                if str(account_key).split("#")[0].strip().lower() != "facebook":
                    continue
                candidate = _open(value)
                if str(candidate.get("profile") or "shared") != (actor_profile or active_profile):
                    continue
                if _present(candidate, "token") or _present(candidate, "key"):
                    creds = {"token": candidate.get("token") or candidate.get("key"),
                             "page": candidate.get("page") or candidate.get("page_id") or ""}
                    break
        fields = []
        missing = []
        for field in getattr(plugin, "fields", []) or []:
            name, label, secret = (list(field) + ["", "", False])[:3]
            present = _present(creds, name)
            fields.append({"name": name, "label": label, "secret": bool(secret), "present": present})
            if not present:
                missing.append(label or name)
        kind = getattr(plugin, "kind", "api") or "api"
        state = getattr(plugin, "state", "ready") or "ready"
        enabled = key not in off
        configured = kind == "share" or not missing
        if not enabled:
            status = "disabled"
        elif state == "wip":
            status = "wip"
        elif kind == "share":
            status = "share_only"
        elif missing:
            status = "missing_credentials"
        else:
            status = "connected"
        read_only = kind == "read"
        approval = kind in ("api", "share")
        usable = bool(enabled and state != "wip" and configured and read_only)
        usable_approval = bool(enabled and state != "wip" and configured and approval)
        setup = ""
        if missing:
            setup = "كمّل بيانات الربط داخل التطبيق: " + " · ".join(missing)
        elif not enabled:
            setup = "فعّل البلجن من شاشة البلجينات داخل التطبيق"
        elif kind == "share":
            setup = "المشاركة يدوية: Muse يجهّز النص وأنت تضغط نشر"
        items.append(_item(
            id="plugin:" + key, key=key, name=getattr(plugin, "name", key),
            category="plugins", source="custom_json" if key.startswith("custom_") else "plugins",
            status=status, description=getattr(plugin, "help", "") or "",
            configured=configured, connected=bool(configured and kind != "share"),
            usable=usable, usableWithApproval=usable_approval,
            manualOnly=kind == "share", readOnly=read_only,
            capabilities=(["read"] if read_only else ["publish"] if kind == "api" else ["share_manual"]),
            accessMode=kind, requiredRole="viewer" if read_only else "editor",
            approvalRequired=approval,
            approvalPolicy="النشر/الإرسال يحتاج موافقة؛ Muse يجهّز مسودة فقط" if approval else "قراءة فقط",
            costRisk="none", missing=missing, setupStep=setup,
            nextAction=("connect" if missing else "enable" if not enabled else "test"),
            fields=fields, accountCount=len(accounts.get(key) or []),
            actions=[
                _action("connect", "ربط/تعديل البيانات", enabled and kind != "share", "admin", False, "/publishers/creds"),
                _action("test", "اختبار الاتصال", enabled and configured, "editor", False, "/plugins/check"),
                _action("enable" if not enabled else "disable", "تفعيل" if not enabled else "إيقاف",
                        True, "admin", False, "/plugins/toggle", confirm=enabled),
                _action("disconnect", "فصل البيانات", configured and kind != "share", "admin", True,
                        "/publishers/creds", confirm=True),
            ],
            metadata={"kind": kind, "auth": getattr(plugin, "auth", ""), "state": state,
                      "media": getattr(plugin, "media", ""), "limit": getattr(plugin, "limit", 0),
                      "enabled": enabled, "custom": key.startswith("custom_"),
                      "ownerProfileId": active_profile, "importError": import_error},
        ))
    for index, (name, error) in enumerate(custom_errors):
        items.append(_item(
            id="plugin:custom_invalid_%d" % index, key="custom_invalid_%d" % index,
            name=name, category="plugins", source="custom_json", status="error",
            description="مواصفة JSON غير صالحة", lastError=error,
            setupStep="صحّح مواصفة البلجن JSON داخل التطبيق", nextAction="connect",
            actions=[_action("connect", "تصحيح المواصفة", True, "admin", False, "/plugins/add")],
            metadata={"custom": True, "ownerProfileId": active_profile}))
    return items


def _provider_items(snapshot, keys, picks):
    catalog_by_key = {row[0]: row for row in catalog.CATALOG}
    group_by_key = {}
    for key, name, _mark, _color, site, auth, group in provider_groups.entries():
        group_by_key.setdefault(key, {"name": name, "site": site, "auth": auth, "group": group})
    custom = {}
    for row in snapshot.get("custom_providers") or []:
        if isinstance(row, dict) and row.get("key"):
            custom[str(row["key"])] = row
    all_keys = list(dict.fromkeys(list(PROVIDERS) + list(catalog_by_key) +
                                  list(group_by_key) + list(custom) + list(keys)))
    items = []
    for key in all_keys:
        provider = PROVIDERS.get(key)
        cat = catalog_by_key.get(key)
        group = group_by_key.get(key) or {}
        has_key = _has_key(keys, key)
        free_ready = bool(provider and provider.ready([]))
        executable = provider is not None
        kinds = provider.kinds() if provider else []
        models = []
        if provider:
            for model in provider.models:
                models.append({"id": model.id, "label": model.label, "kind": model.kind,
                               "cost": model.cost, "note": model.note})
        if executable and (has_key or free_ready):
            status = "free_ready" if free_ready and not has_key else "connected"
        elif executable:
            status = "missing_credentials"
        elif has_key or key in custom:
            status = "adapter_missing"
        else:
            status = "not_connected_inside_app"
        usable = bool(executable and (has_key or free_ready))
        paid = bool(cat and cat[3] == catalog.PAID) or any(
            (model.get("cost") or 0) > 0 for model in models)
        setup = ""
        if status == "missing_credentials":
            setup = "أضف مفتاح المزوّد من شاشة مزوّدي الذكاء داخل التطبيق"
        elif status == "adapter_missing":
            setup = "المفتاح/الإعداد موجود لكن لا يوجد محوّل تنفيذ لهذا المزوّد داخل التطبيق"
        elif status == "not_connected_inside_app":
            setup = "هذا كتالوج فقط؛ يحتاج محوّل تنفيذ ومفتاحاً داخل التطبيق"
        try:
            from providers import probe as _probe  # noqa: PLC0415
            last_test = _probe.LAST.get(key)
        except Exception:  # noqa: BLE001
            last_test = None
        items.append(_item(
            id="provider:" + key, key=key,
            name=(provider.name if provider else (cat[1] if cat else group.get("name") or
                  (custom.get(key) or {}).get("name") or key)),
            category="ai_providers", source="providers" if executable else "provider_catalog",
            status=status, description=(cat[4] if cat else ""),
            configured=bool(has_key or free_ready), connected=usable,
            usable=usable, usableWithApproval=False,
            capabilities=kinds or ([cat[2]] if cat else []),
            accessMode="api_key" if executable else "catalog",
            requiredRole="editor", approvalRequired=bool(paid and usable),
            approvalPolicy="التوليد المدفوع/المستهلك للرصيد يحتاج موافقة" if paid else "حسب نوع المهمة",
            costRisk="paid_or_credits" if paid else ("free_or_unknown" if usable else "unknown"),
            lastError=("" if not last_test or last_test[0] else str(last_test[1])[:200]),
            missing=[] if usable else (["مفتاح API"] if executable else ["محوّل تنفيذ داخل التطبيق"]),
            setupStep=setup, nextAction="connect" if not usable else "test",
            url=(catalog.website(key) if cat else group.get("site") or ""),
            fields=[{"name": "api_key", "label": "مفتاح API", "secret": True, "present": has_key}],
            actions=[
                _action("connect", "إضافة/تعديل المفتاح", executable, "admin", False, "/keys"),
                _action("test", "اختبار المفتاح", usable, "editor", False, "/test"),
                _action("disconnect", "حذف المفتاح", has_key, "admin", True, "/keys/delete", confirm=True),
                _action("open", "فتح موقع المزوّد", bool(cat or group), "viewer", False, ""),
            ],
            metadata={"executable": executable, "hasKey": has_key, "freeReady": free_ready,
                      "pickedModel": picks.get(key) or "",
                      "defaultModels": {kind: provider.default_model(kind) for kind in kinds} if provider else {},
                      "models": models, "catalogKind": cat[2] if cat else "",
                      "badge": cat[3] if cat else "", "group": group.get("group") or "",
                      "auth": group.get("auth") or "", "custom": key in custom,
                      "lastTest": ({"ok": bool(last_test[0]), "message": str(last_test[1])[:200]}
                                   if last_test else None)},
        ))
    return items


def _meta_items(snapshot, active_profile):
    publishers = snapshot.get("publishers") if isinstance(snapshot.get("publishers"), dict) else {}
    ids = snapshot.get("meta_ids") if isinstance(snapshot.get("meta_ids"), dict) else {}
    token_by_group = {}
    for group, plugin_key in (("facebook", "facebook"), ("instagram", "instagram"),
                              ("threads", "threads"), ("messenger", "facebook"),
                              ("whatsapp", "whatsapp"), ("ads", "metaads"),
                              ("business", "facebook"), ("capi", "facebook")):
        creds = _open(publishers.get(plugin_key) or {})
        token_by_group[group] = _present(creds, "token")
    oauth = _open(snapshot.get("facebook_oauth") or {})
    if _present(oauth, "token"):
        for group in ("facebook", "messenger", "business", "capi"):
            token_by_group[group] = True
    # معرّفات قد تكون في بيانات البلجن نفسها.
    facebook = _open(publishers.get("facebook") or {})
    instagram = _open(publishers.get("instagram") or {})
    metaads = _open(publishers.get("metaads") or {})
    effective_ids = dict(ids)
    effective_ids.setdefault("page_id", facebook.get("page") or oauth.get("page_id") or "")
    effective_ids.setdefault("ig_user_id", instagram.get("user") or "")
    effective_ids.setdefault("ad_account_id", str(metaads.get("account") or "").replace("act_", ""))
    required_id = {
        "fb_publish": "page_id", "fb_insights": "page_id", "fb_comments": "",
        "fb_reply": "", "ig_publish": "ig_user_id", "ig_insights": "ig_user_id",
        "ig_comments": "", "ig_reply": "", "threads_publish": "threads_user_id",
        "threads_insights": "threads_user_id", "messenger_send": "page_id",
        "messenger_reply": "page_id", "wa_send": "wa_phone_id",
        "wa_templates": "wa_business_id", "ads_campaigns": "ad_account_id",
        "ads_insights": "ad_account_id", "capi_send": "pixel_id",
    }
    items = []
    for tool in meta_tools.tools():
        method = tool["method"]
        read_only = method == "GET"
        console = bool(tool["console"])
        has_token = bool(token_by_group.get(tool["group"]))
        id_name = required_id.get(tool["id"], "")
        has_id = bool(str(effective_ids.get(id_name) or "").strip()) if id_name else True
        missing = []
        if not console and not has_token:
            missing.append("رمز وصول Meta")
        if id_name and not has_id:
            missing.append(id_name)
        if console:
            status = "manual_only"
        elif missing:
            status = "missing_credentials"
        else:
            status = "connected"
        configured = not missing and not console
        approval = not read_only and not console
        items.append(_item(
            id="meta:" + tool["id"], key=tool["id"], name=tool["name"],
            category="meta_tools", source="meta_tools", status=status,
            description=tool["line"], configured=configured, connected=configured,
            usable=bool(configured and read_only),
            usableWithApproval=bool(configured and approval),
            manualOnly=console, readOnly=read_only,
            capabilities=["read"] if read_only else ["manual_console"] if console else ["write"],
            accessMode=tool["access"], requiredRole="viewer" if read_only else "editor",
            approvalRequired=approval,
            approvalPolicy="الكتابة/الإرسال/النشر يحتاج موافقة" if approval else "قراءة فقط",
            costRisk="spend_possible" if tool["group"] in ("ads", "capi") else "none",
            missing=missing,
            setupStep=("افتح اللوحة يدوياً داخل التطبيق" if console else
                       "كمّل بيانات Meta داخل التطبيق: " + " · ".join(missing) if missing else ""),
            nextAction="open" if console else ("connect" if missing else "test"),
            url=tool["url"],
            fields=[{"name": "token", "label": "رمز وصول Meta", "secret": True, "present": has_token}] +
                   ([{"name": id_name, "label": id_name, "secret": False, "present": has_id}] if id_name else []),
            actions=[
                _action("connect", "إعداد بيانات Meta", not console, "admin", False, "/meta/creds"),
                _action("test", "اختبار Meta", configured, "editor", False, "/meta/test"),
                _action("open", "فتح التوثيق/اللوحة", bool(tool["url"] or console), "viewer", False, "/meta"),
                _action("disconnect", "فصل بيانات Meta", has_token, "admin", True, "/meta/creds", confirm=True),
            ],
            metadata={"group": tool["group"], "method": method, "path": tool["path"],
                      "access": tool["access"], "accessText": tool["accessText"],
                      "inputFields": tool["fields"], "console": console,
                      "ownerProfileId": active_profile},
        ))
    return items


def _internal_items(snapshot, keys, facebook):
    providers_ready = [key for key, provider in PROVIDERS.items()
                       if _has_key(keys, key) or provider.ready([])]
    text_ready = [key for key in providers_ready if PROVIDERS[key].models_of("text")]
    image_ready = [key for key in providers_ready if PROVIDERS[key].models_of("image")]
    video_ready = [key for key in providers_ready if PROVIDERS[key].models_of("video")]
    auto = snapshot.get("auto_refresh") if isinstance(snapshot.get("auto_refresh"), dict) else {}
    rows = [
        ("chat", "محادثة المساعدين", "chat", bool(text_ready), ["chat"], "editor", False,
         "أضف مفتاح مزوّد نصي أو استخدم مزوّداً مجانياً جاهزاً", "/chat"),
        ("studio_image", "استوديو توليد الصور", "image", bool(image_ready), ["image"], "editor", True,
         "أضف مفتاح مزوّد صور داخل التطبيق", "/studio/generate"),
        ("studio_video", "استوديو توليد الفيديو", "video", bool(video_ready), ["video"], "editor", True,
         "أضف مفتاح مزوّد فيديو منفّذ داخل التطبيق", "/studio/generate"),
        ("publish_draft", "مسودات النشر", "publish", True, ["prepare", "draft"], "editor", False,
         "", "/posts/save"),
        ("publish_schedule", "جدولة النشر", "publish", bool(facebook["configured"]),
         ["schedule", "publish"], "editor", True,
         "اربط صفحة فيسبوك داخل التطبيق أولاً", "/assistant/publish/create"),
        ("facebook_publish", "نشر فيسبوك من داخل التطبيق", "facebook", bool(facebook["configured"]),
         ["publish"], "editor", True, "اربط رمز الصفحة ومعرّفها داخل التطبيق", "/assistant/publish/go"),
        ("files", "ملفات التطبيق", "files", True, ["read"], "viewer", False, "", "/files/list"),
        ("memory", "الذاكرة المشتركة والمشاريع", "memory", True, ["read", "write"], "viewer", False,
         "", "/memory/search"),
        ("gallery", "مكتبة الميديا", "files", True, ["read"], "viewer", False, "", "/gallery"),
        ("content_reports", "تقارير المحتوى والأرقام", "meta", True, ["read"], "viewer", False,
         "", "/reports"),
        ("automation", "التحديث التلقائي والأتمتة", "automation", True, ["read", "prepare"],
         "editor", False, "", "/reports/auto"),
        ("backup", "النسخ الاحتياطي والإعدادات", "security", True, ["read", "prepare"],
         "admin", True, "", "/backups"),
    ]
    items = []
    for key, name, tool, ready, capabilities, required, approval, setup, route in rows:
        status = "ready" if ready else "setup_required"
        items.append(_item(
            id="internal:" + key, key=key, name=name, category="internal",
            source="app", status=status, configured=ready, connected=ready,
            usable=bool(ready and not approval), usableWithApproval=bool(ready and approval),
            readOnly=capabilities == ["read"], capabilities=capabilities,
            accessMode="local", requiredRole=required, approvalRequired=approval,
            approvalPolicy="يحتاج موافقة قبل التنفيذ الحساس" if approval else "آمن للقراءة/التجهيز",
            costRisk="paid_or_credits" if key in ("studio_image", "studio_video") else "none",
            missing=[] if ready else ["إعداد داخل التطبيق"], setupStep="" if ready else setup,
            nextAction="open" if ready else "connect",
            actions=[_action("open", "فتح داخل التطبيق", True, required, approval, route),
                     _action("test", "فحص الحالة", True, "viewer", False, route)],
            metadata={"tool": tool, "providersReady": providers_ready,
                      "autoRefreshEnabled": bool(auto.get("enabled")) if key == "automation" else None},
        ))
    return items


def _catalog_items(snapshot, accounts):
    items = []
    for number, name, url, _verified in ai_tools.TOOLS:
        items.append(_item(
            id="ai_tool:%d" % number, key=str(number), name=name,
            category="ai_tools_catalog", source="ai_tools", status="catalog_only",
            description="رابط/مرجع في كتالوج الأدوات؛ ليس اتصالاً ولا تنفيذاً داخل التطبيق",
            manualOnly=True, capabilities=["catalog_link"], accessMode="catalog",
            requiredRole="viewer", setupStep="يحتاج محوّل تنفيذ وربطاً داخل التطبيق قبل أن يستخدمه Muse",
            nextAction="open", url=url,
            actions=[_action("open", "فتح الرابط", bool(url), "viewer", False, "/tools")],
            metadata={"number": number, "verifiedLink": bool(url)}))
    for row in platforms.PLATFORMS:
        key, en, ar, about, color, letters, category, site, login = row
        linked = accounts.get(key) or []
        status = "linked_manual" if linked else "not_connected_inside_app"
        items.append(_item(
            id="platform:" + key, key=key, name=en, category="platforms_catalog",
            source="platforms", status=status, description=about or ar,
            configured=bool(linked), connected=False, manualOnly=True,
            capabilities=["manual_login"], accessMode="manual_account",
            requiredRole="viewer", accountCount=len(linked),
            setupStep=("الحساب محفوظ للفتح اليدوي؛ لا يوجد تنفيذ API تلقائي من هذا السجل"
                       if linked else "اربط الحساب من شاشة المنصات داخل التطبيق للاستخدام اليدوي"),
            nextAction="open" if linked else "connect",
            url=login or (("https://" + site) if site and not site.startswith("http") else site),
            actions=[_action("connect", "ربط حساب يدوي", True, "admin", False, "/accounts/add"),
                     _action("open", "فتح المنصة", bool(login or site), "viewer", False, "/platforms"),
                     _action("disconnect", "حذف الحساب المحفوظ", bool(linked), "admin", True,
                             "/accounts/delete", confirm=True)],
            metadata={"arabic": ar, "platformCategory": category, "color": color,
                      "letters": letters, "popular": key in platforms.POPULAR}))
    return items



def _messaging_items(snapshot):
    """واتساب/ماسنجر: الشخصي منفصل تماماً عن الأعمال/الصفحات."""
    wa = snapshot.get("whatsapp_personal") or {}
    ms = snapshot.get("messenger_personal") or {}
    publishers = snapshot.get("publishers") or {}
    fb = publishers.get("facebook") or {}
    page_configured = bool(fb)
    return [
        _item(id="messaging:whatsapp-personal", key="whatsapp-personal",
              name="واتساب شخصي", category="messaging", source="whatsapp_web",
              status="linked_manual" if wa.get("status") == "linked" else "setup_required",
              description="WhatsApp Web الرسمي في المتصفح الداخلي بجلسة معزولة؛ ربط QR/كود من الموبايل، إرسال يدوي بموافقة",
              configured=wa.get("status") == "linked", connected=False, manualOnly=True,
              usableWithApproval=True, capabilities=["manual", "text", "image", "video"],
              accessMode="manual_linked_device", requiredRole="editor",
              approvalRequired=True, url="https://web.whatsapp.com/",
              setupStep="افتح واتساب الشخصي وأكد الربط من موبايلك؛ الرقم لوحده مش كفاية",
              nextAction="open",
              metadata={"personal": True, "automaticPublish": False,
                        "statusDetail": wa.get("status") or "not_linked"}),
        _item(id="messaging:whatsapp-business", key="whatsapp-business",
              name="WhatsApp Business Cloud API", category="messaging", source="meta",
              status="setup_required",
              description="رسائل عملاء وقوالب عبر Cloud API؛ منفصل عن واتساب الشخصي والمجموعات والحالة",
              manualOnly=False, capabilities=["message", "templates"], accessMode="api",
              requiredRole="admin", approvalRequired=True,
              setupStep="حساب WhatsApp Business + تحقق نشاط + Phone Number ID وتوكن داخل التطبيق",
              nextAction="connect", metadata={"personal": False, "automaticPublish": False}),
        _item(id="messaging:messenger-personal", key="messenger-personal",
              name="ماسنجر شخصي", category="messaging", source="messenger_web",
              status="linked_manual" if ms.get("status") == "linked" else "setup_required",
              description="messenger.com الرسمي في المتصفح الداخلي بجلسة معزولة؛ إرسال بموافقة بعد معاينة",
              configured=ms.get("status") == "linked", connected=False, manualOnly=True,
              usableWithApproval=True, capabilities=["manual", "text", "image", "video"],
              accessMode="manual_web", requiredRole="editor", approvalRequired=True,
              url="https://www.messenger.com/",
              setupStep="افتح ماسنجر الشخصي وسجل دخولك على صفحة ميتا الرسمية",
              nextAction="open",
              metadata={"personal": True, "automaticPublish": False,
                        "statusDetail": ms.get("status") or "not_linked"}),
        _item(id="messaging:telegram-personal", key="telegram-personal",
              name="تليجرام شخصي", category="messaging", source="telegram_web",
              status="linked_manual" if (snapshot.get("telegram_personal") or {}).get("status") == "linked" else "setup_required",
              description="Telegram Web الرسمي في المتصفح الداخلي بجلسة معزولة؛ إرسال مسودة/بموافقة",
              configured=(snapshot.get("telegram_personal") or {}).get("status") == "linked",
              connected=False, manualOnly=True, usableWithApproval=True,
              capabilities=["manual", "text", "image", "video"], accessMode="manual_web",
              requiredRole="editor", approvalRequired=True, url="https://web.telegram.org/",
              setupStep="افتح تليجرام الشخصي وأكد QR/الكود بنفسك", nextAction="open",
              metadata={"personal": True, "automaticPublish": False}),
        _item(id="messaging:telegram-bot", key="telegram-bot",
              name="قنوات تليجرام بالبوت", category="messaging", source="telegram_bot_api",
              status="configured" if snapshot.get("telegram_bot") else "setup_required",
              description="قنوات/مجموعات عبر Bot API بتوكن بوت آمن؛ نشر داخل قواعد معتمدة",
              configured=bool(snapshot.get("telegram_bot")), connected=False,
              usableWithApproval=bool(snapshot.get("telegram_bot")),
              capabilities=["publish", "reply", "text", "image", "video"], accessMode="api",
              requiredRole="admin", approvalRequired=True,
              setupStep="حط توكن البوت واختار القناة/المجموعة واختبر", nextAction="connect",
              metadata={"personal": False, "automaticPublish": False}),
        _item(id="messaging:messenger-page", key="messenger-page",
              name="ماسنجر صفحاتي", category="messaging", source="messenger_platform",
              status="configured" if page_configured else "setup_required",
              description="محادثات الصفحة عبر Messenger Platform/Graph بتوكن الصفحة وصلاحية pages_messaging",
              configured=page_configured, connected=False, manualOnly=False,
              usableWithApproval=page_configured,
              capabilities=["read", "reply", "message"], accessMode="api",
              requiredRole="editor", approvalRequired=True,
              setupStep="اربط فيسبوك واختر الصفحة؛ App Review ونوافذ المراسلة حسب ميتا",
              nextAction="connect" if not page_configured else "open",
              metadata={"personal": False, "automaticPublish": False}),
    ]

def _external_items(keys, accounts):
    items = []
    for key, name, description, url in _EXTERNAL:
        has_key = _has_key(keys, key) or (key == "meta_ai" and _has_key(keys, "muse"))
        linked_account = bool(accounts.get(key))
        status = "extension_missing" if has_key else "not_connected_inside_app"
        items.append(_item(
            id="external:" + key, key=key, name=name, category="external",
            source="external_extension", status=status, description=description,
            configured=False, connected=False, manualOnly=True,
            capabilities=[], accessMode="external", requiredRole="editor",
            approvalRequired=True, approvalPolicy="لا تنفيذ قبل وجود محوّل وربط داخل التطبيق وموافقة",
            costRisk="paid_or_credits" if key in ("runway", "vidiq") else "unknown",
            missing=["محوّل تنفيذ داخل التطبيق", "ربط/مفتاح داخل التطبيق"],
            setupStep=("اتصال Muse خارج التطبيق لا ينتقل إلى Social Counter؛ "
                       "يحتاج محوّلاً وربطاً داخل التطبيق"),
            nextAction="connect", url=url, accountCount=len(accounts.get(key) or []),
            fields=[{"name": "api_key", "label": "مفتاح داخل التطبيق", "secret": True,
                     "present": has_key}],
            actions=[_action("connect", "إعداد داخل التطبيق", False, "admin", False, ""),
                     _action("open", "فتح الموقع", True, "viewer", False, "")],
            metadata={"outsideAppConnectionTransfers": False, "hasKeyInsideApp": has_key,
                      "linkedManualAccount": linked_account}))
    return items


def _specialists():
    return [{"role": role, "name": name, "about": about, "tools": list(tools),
             "assistantRole": ROLE_ASSISTANT.get(role, role)}
            for role, (name, about, tools) in SPECIALISTS.items()]


def _linking_base(item):
    """خطة ربط صادقة: Muse يجهّز تلقائياً، لكن لا يخترع موافقة أو بيانات دخول."""
    category, status, key = item["category"], item["status"], item["key"]
    base = {"mode": "manual", "canManagerPrepare": True, "canManagerAutoLink": False,
            "autoLinkLevel": "prepare_only", "requiresCredentials": False,
            "requiresOAuth": False, "requiresUserConsent": False,
            "requiresApproval": True, "requiresAdapter": False,
            "flowId": "", "steps": [],
            "browserMode": "internal_for_management",
            "loginBrowser": "internal", "managementBrowser": "internal"}
    if item.get("usable") or item.get("usableWithApproval") or status in ("connected", "ready", "free_ready"):
        base.update({"mode": "already_available", "canManagerAutoLink": True,
                     "autoLinkLevel": "already_linked", "requiresApproval": False,
                     "steps": ["العنصر متاح داخل التطبيق؛ Muse يقدر يستخدمه حسب سياسة الموافقة"]})
        return base
    if category == "plugins" and item["metadata"].get("kind") == "share":
        base.update({"mode": "share_manual", "canManagerAutoLink": True,
                     "autoLinkLevel": "prepare_share", "requiresUserConsent": True,
                     "steps": ["Muse يجهّز النص/المسودة", "يفتح التطبيق صفحة المشاركة",
                               "المستخدم يضغط نشر بنفسه"]})
        return base
    if key == "facebook" and category in ("plugins", "platforms_catalog"):
        base.update({"mode": "facebook_oauth", "requiresCredentials": True,
                     "requiresOAuth": True, "requiresUserConsent": True,
                     "flowId": "facebook_oauth", "browserMode": "external_for_login_internal_for_management",
                     "loginBrowser": "external", "managementBrowser": "internal",
                     "steps": ["إعداد Meta App ID/Secret داخل التطبيق مرة واحدة",
                               "Muse يجهّز رابط/تدفق Facebook OAuth",
                               "المستخدم يوافق في فيسبوك ويختار الصفحة",
                               "Muse يختبر الاتصال ويحدّث السجل"]})
        return base
    if category == "plugins":
        oauth = item["metadata"].get("auth") == "oauth" or key in ("instagram", "tiktok", "gworkspace")
        base.update({"mode": "oauth" if oauth else "credential_form",
                     "requiresCredentials": True, "requiresOAuth": oauth,
                     "requiresUserConsent": True, "flowId": "plugin_credentials",
                     "browserMode": "external_for_login_internal_for_management" if oauth else "internal_for_management",
                     "loginBrowser": "external" if oauth else "internal",
                     "managementBrowser": "internal",
                     "steps": ["Muse يفتح نموذج الربط الصحيح داخل التطبيق",
                               "المستخدم يدخل/يوافق بنفسه: OAuth/password/2FA خارجياً، والمفاتيح في حقول آمنة داخل التطبيق",
                               "Muse يختبر البلجن ويحدّث السجل"]})
        return base
    if category == "ai_providers" and item["metadata"].get("executable"):
        base.update({"mode": "api_key_form", "requiresCredentials": True,
                     "requiresUserConsent": True, "flowId": "provider_api_key",
                     "steps": ["المستخدم يلصق مفتاح API في نموذج المزوّدين داخل التطبيق",
                               "Muse يختبر المفتاح ويختار الموديل المناسب"]})
        return base
    if category == "platforms_catalog":
        base.update({"mode": "manual_login", "requiresCredentials": True,
                     "requiresUserConsent": True, "flowId": "platform_manual_account",
                     "browserMode": "external_for_login_internal_for_management",
                     "loginBrowser": "external", "managementBrowser": "internal",
                     "steps": ["Muse يجهّز صفحة دخول المنصة الرسمية في المتصفح الخارجي",
                               "المستخدم يسجّل دخوله بنفسه",
                               "التطبيق يحفظ هوية الحساب للاستخدام اليدوي فقط"]})
        return base
    if category == "meta_tools":
        base.update({"mode": "meta_credentials", "requiresCredentials": True,
                     "requiresOAuth": True, "requiresUserConsent": True,
                     "flowId": "meta_credentials",
                     "browserMode": "external_for_login_internal_for_management",
                     "loginBrowser": "external", "managementBrowser": "internal",
                     "steps": ["اربط فيسبوك/Meta من تدفق الدخول الخارجي للموافقة",
                               "كمّل المعرّفات الناقصة داخل التطبيق",
                               "Muse يختبر الأداة ويحدّث السجل"]})
        return base
    if category == "internal":
        base.update({"mode": "app_setup", "requiresUserConsent": True,
                     "flowId": "internal_setup",
                     "steps": [item.get("setupStep") or "كمّل الإعداد داخل التطبيق"]})
        return base
    if category in ("ai_tools_catalog", "external") or status in (
            "adapter_missing", "extension_missing", "catalog_only", "not_connected_inside_app"):
        base.update({"mode": "needs_adapter", "requiresAdapter": True,
                     "requiresCredentials": True, "requiresUserConsent": True,
                     "flowId": "custom_json_or_adapter",
                     "steps": ["ابحث عن API رسمي/مواصفة Custom JSON آمنة إن كانت خدمة نشر",
                               "أضف محوّل تنفيذ داخل التطبيق واختبره",
                               "اربط المفتاح/الحساب داخل التطبيق بموافقة المستخدم"]})
        return base
    base["steps"] = [item.get("setupStep") or "كمّل الإعداد داخل التطبيق"]
    return base


def _tool_for_item(item):
    category = item["category"]
    if category == "plugins":
        return "meta" if item.get("readOnly") else "publish"
    if category == "meta_tools":
        return "facebook" if item["metadata"].get("group") == "facebook" else "meta"
    if category == "ai_providers":
        caps = item.get("capabilities") or []
        return "video" if "video" in caps and "text" not in caps else "image" if "image" in caps and "text" not in caps else "chat"
    if category == "internal":
        return item["metadata"].get("tool") or "chat"
    return "account"


def _linking_for(item):
    linking = _linking_base(item)
    connect_action = next((a for a in item.get("actions") or [] if a.get("id") == "connect"), {})
    route = linking.get("flowId") or connect_action.get("routeHint") or item.get("url") or ""
    already = linking["mode"] == "already_available"
    linking.update({
        "actionType": "verify" if already else "connect",
        "route": route, "routeHint": connect_action.get("routeHint") or route,
        "approvalRequired": bool(linking.get("requiresApproval")),
        "tool": _tool_for_item(item),
        "plugin": item["key"] if item["category"] == "plugins" else "",
        "toolId": item["id"], "registryId": item["id"],
        "nextStep": (item.get("setupStep") or (linking["steps"][0] if linking["steps"] else "")),
        "verifyStep": "اختبر الاتصال داخل التطبيق وحدّث السجل قبل ادعاء أنه متصل",
        "verifyBeforeClaim": True,
        "saveUnderProfile": True, "saveScope": "current_local_user_profile",
        "credentialHandling": ("secure_in_app_fields_only" if linking["requiresCredentials"]
                               else "no_credentials"),
        "securityRules": [
            "لا تطلب أو تقرأ كلمة مرور أو كود 2FA/passkey في الشات",
            "الدخول والموافقة OAuth/password/2FA في المتصفح الخارجي الرسمي",
            "المتصفح الداخلي للإدارة والتوثيق والداشبورد بعد الربط فقط",
            "مفاتيح API/tokens في حقول آمنة داخل التطبيق فقط",
            "لا تجاوز OAuth/consent/App Review ولا سحب cookies",
            "تحقق من الاتصال قبل ادعاء النجاح واحفظه تحت بروفايل المستخدم الحالي",
        ],
    })
    return linking


def linking_plan(item_id, actor=None):
    """خطة ربط عنصر واحد للواجهة/مدير الشات، من غير تنفيذ أو أسرار."""
    item = find_item(item_id, actor)
    if not item:
        return {"ok": False, "message": "العنصر مش موجود في سجل Muse"}
    linking = item.get("linking") or _linking_for(item)
    return {"ok": True, "item": item, "linking": linking,
            "canManagerAutoLink": linking["canManagerAutoLink"],
            "canManagerPrepare": linking["canManagerPrepare"],
            "requiresUserAction": bool(linking["requiresCredentials"] or
                                       linking["requiresOAuth"] or
                                       linking["requiresUserConsent"]),
            "requiresApproval": linking["requiresApproval"],
            "actionType": linking["actionType"], "route": linking["route"],
            "browserMode": linking["browserMode"],
            "approvalRequired": linking["approvalRequired"],
            "tool": linking["tool"], "plugin": linking["plugin"],
            "toolId": linking["toolId"], "nextStep": linking["nextStep"],
            "verifyStep": linking["verifyStep"],
            "saveUnderProfile": True, "securityRules": linking["securityRules"],
            "actions": item["actions"],
            "note": ("Muse يجهّز الربط تلقائياً ويفتح التدفق الصحيح، لكنه لا يدخل كلمات مرور "
                     "أو مفاتيح ولا يوافق OAuth بدل المستخدم.")}


def discover(query="", actor=None, limit=50):
    """بحث أدوات جديدة داخل الكتالوجات المدمجة فقط؛ لا يدّعي بحث إنترنت حياً."""
    wanted = str(query or "").strip().lower()
    items = status(actor)["items"]
    candidates = []
    for item in items:
        haystack = " ".join(str(item.get(field) or "") for field in
                            ("id", "key", "name", "category", "description", "status")).lower()
        haystack += " " + " ".join(item.get("capabilities") or [])
        if wanted and wanted not in haystack:
            continue
        if item.get("usable") or item.get("usableWithApproval"):
            continue
        row = dict(item)
        row["evaluation"] = {
            "auth": item["linking"]["mode"], "permissions": item["capabilities"],
            "pricing": item["costRisk"], "data": "راجع سياسة الخصوصية ومكان تخزين البيانات قبل الربط",
            "security": item["linking"]["securityRules"],
            "installMode": "declarative_json_plugin_draft_only",
            "approvalRequired": True, "arbitraryCodeAllowed": False,
            "downloadAllowed": False,
            "validation": ["SSRF/host validation", "secret fields declared, never embedded",
                           "official API/docs", "least-privilege scopes"],
        }
        candidates.append(row)
    order = {"plugins": 0, "ai_providers": 1, "external": 2, "platforms_catalog": 3,
             "meta_tools": 4, "ai_tools_catalog": 5, "internal": 6}
    candidates.sort(key=lambda item: (order.get(item["category"], 9), item["name"].lower()))
    try:
        limit = max(1, min(int(limit or 50), 200))
    except (TypeError, ValueError):
        limit = 50
    return {"ok": True, "query": query or "", "source": "curated_catalog",
            "configuredSearchProvider": False,
            "liveInternetSearch": False, "count": len(candidates),
            "items": candidates[:limit],
            "note": ("دي مرشحات من كتالوجات التطبيق المدمجة، مش نتائج بحث إنترنت حي ومش اتصالات. "
                     "الربط يحتاج محوّلاً/بيانات/موافقة حسب خطة كل عنصر.")}


def status(actor=None):
    """حالة السجل كاملة لهذا actor/profile، من غير أي سر."""
    snapshot = _snapshot()
    keys = _keys()
    picks = _picks(snapshot)
    info = normalize_actor(actor)
    active_profile = str(snapshot.get("activeProfile") or "shared")
    profile = info["profileId"] or active_profile
    info["profileId"] = profile
    accounts = _accounts(snapshot, profile)
    facebook = _facebook_state(snapshot, accounts, profile)

    items = []
    items.extend(_internal_items(snapshot, keys, facebook))
    items.extend(_plugin_items(snapshot, accounts, active_profile, profile))
    provider_items = _provider_items(snapshot, keys, picks)
    items.extend(provider_items)
    meta_items = _meta_items(snapshot, active_profile)
    items.extend(meta_items)
    items.extend(_catalog_items(snapshot, accounts))
    items.extend(_messaging_items(snapshot))
    external_items = _external_items(keys, accounts)
    items.extend(external_items)
    for item in items:
        item["linking"] = _linking_for(item)
    items = [_apply_actor(item, info, active_profile) for item in items]

    muse_provider = PROVIDERS.get("muse")
    muse_configured = _has_key(keys, "muse")
    muse_model = picks.get("muse") or (muse_provider.default_model("text") if muse_provider else "")
    categories = []
    for category in dict.fromkeys(item["category"] for item in items):
        rows = [item for item in items if item["category"] == category]
        categories.append({
            "id": category, "count": len(rows),
            "usable": sum(1 for item in rows if item["usable"]),
            "usableWithApproval": sum(1 for item in rows if item["usableWithApproval"]),
            "configured": sum(1 for item in rows if item["configured"]),
            "connected": sum(1 for item in rows if item["connected"]),
        })
    return {
        "ok": True,
        "manager": {"name": MANAGER_NAME, "role": "manager",
                    "description": "Muse يدير ويوزّع ويتحقق ويجمّع؛ لا ينفّذ الحساس من غير موافقة"},
        "actor": {**info, "canExecute": actor_can(info, "editor"),
                  "canApprove": actor_can(info, "editor"),
                  "canAdmin": actor_can(info, "admin")},
        "profileId": profile, "activeProfileId": active_profile,
        "muse": {"configured": muse_configured, "preferred": True,
                 "provider": "muse", "model": muse_model,
                 "status": "connected" if muse_configured else "missing_credentials",
                 "setupStep": "" if muse_configured else "أضف مفتاح Muse من شاشة مزوّدي الذكاء"},
        "facebook": facebook,
        "specialists": _specialists(),
        "tools": [{"id": tool, "approvalRequired": tool in APPROVAL_TOOLS,
                   "safeActions": sorted(SAFE_ACTIONS)} for tool in TOOLS],
        "approvalPolicy": {
            "always": sorted(APPROVAL_TOOLS),
            "actions": sorted(APPROVAL_ACTIONS),
            "safe": sorted(SAFE_ACTIONS),
            "publishAfterApproval": "draft_only",
            "destructiveAfterApproval": "manual_only_not_executed",
        },
        "categories": categories,
        "counts": {"total": len(items),
                   "usable": sum(1 for item in items if item["usable"]),
                   "usableWithApproval": sum(1 for item in items if item["usableWithApproval"]),
                   "configured": sum(1 for item in items if item["configured"]),
                   "connected": sum(1 for item in items if item["connected"])},
        "items": items,
        "providers": [item for item in items if item["category"] == "ai_providers"],
        "plugins": [item for item in items if item["category"] == "plugins"],
        "metaTools": [item for item in items if item["category"] == "meta_tools"],
        "external": [item for item in items if item["category"] == "external"],
        "linking": {"autoPrepare": sum(1 for item in items if item["linking"]["canManagerPrepare"]),
                    "autoLink": sum(1 for item in items if item["linking"]["canManagerAutoLink"]),
                    "needsUserAction": sum(1 for item in items if item["linking"]["requiresUserConsent"]),
                    "needsAdapter": sum(1 for item in items if item["linking"]["requiresAdapter"])},
        "discovery": {"source": "curated_catalog", "configuredSearchProvider": False, "liveInternetSearch": False,
                      "candidateCount": sum(1 for item in items if not item["usable"] and not item["usableWithApproval"])},
        "catalogSummary": {
            "aiTools": {"count": ai_tools.COUNT, "withUrl": ai_tools.WITH_URL,
                        "noUrl": ai_tools.NO_URL, "connected": 0},
            "platforms": {"count": platforms.COUNT,
                          "linkedManual": sum(1 for item in items
                                              if item["category"] == "platforms_catalog"
                                              and item["status"] == "linked_manual")},
            "metaTools": {"count": len(meta_items),
                          "groups": [{"id": group_id, "name": name,
                                      "count": sum(1 for item in meta_items
                                                   if item["metadata"].get("group") == group_id)}
                                     for group_id, name in meta_tools.GROUPS]},
        },
    }


def find_item(item_id, actor=None):
    """عنصر واحد بالمعرّف الموحّد أو بالمفتاح المختصر عند عدم الالتباس."""
    wanted = str(item_id or "").strip()
    if not wanted:
        return None
    items = status(actor)["items"]
    exact = next((item for item in items if item["id"] == wanted), None)
    if exact:
        return exact
    matches = [item for item in items if item["key"] == wanted]
    # الأولوية للعناصر القابلة للتنفيذ على الكتالوجات.
    order = {"plugins": 0, "internal": 1, "meta_tools": 2, "ai_providers": 3,
             "external": 4, "platforms_catalog": 5, "ai_tools_catalog": 6}
    matches.sort(key=lambda item: order.get(item["category"], 9))
    return matches[0] if matches else None
