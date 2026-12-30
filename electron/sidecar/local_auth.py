"""حسابات محلية على نفس الجهاز: مالك/أدمن/محرر/مشاهد + جلسات + تدقيق.

الملف local_users.json منفصل في providers.store.folder() (مش جوه أي
مساحة عمل) وبيتكتب ذرّيًا بصلاحيات 0600. كلمات المرور scrypt بملح لكل
مستخدم، وتوكن الجلسة بيترجع مرة واحدة وبيتخزن hash بس. مفيش أي كلمة
مرور/ملح/hash/توكن بيطلع في الردود العامة أو سجل التدقيق.

أول مالك (setup_owner) بيطالب بالبيانات القديمة: profile_id من
activeProfile في الـ snapshot القديمة (أو "shared") و legacy=True.
أي مستخدم بعده: profile_id = "user-<id>" ومساحة معزولة legacy=False.
الدخول/الإعداد بيفعّلوا مساحة المستخدم، والخروج/القفل بيلغوا التفعيل.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from providers import store

FILE = "local_users.json"
ROLES = ("owner", "admin", "editor", "viewer")
ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
SESSION_TTL_SECONDS = 12 * 60 * 60
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60
AUDIT_LIMIT = 500
# البوابة مقفولة: التطبيق بيفتح على حساب محلي تلقائي (مالك) من غير كلمة سر.
# الكود كله لسه موجود (setup/login/users) — رجّع القيمة False لو عايز البوابة ترجع.
GATE_DISABLED = True
LOCAL_OWNER_USERNAME = "local"
LOCAL_OWNER_DISPLAY = "المستخدم المحلي"

_SCRYPT = {"n": 16384, "r": 8, "p": 1, "dklen": 32}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LOCK = threading.RLock()


class _StoreError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _now():
    return int(time.time())


def _err(code, message, **extra):
    result = {"ok": False, "code": code, "message": message}
    result.update(extra)
    return result


def _guarded(func):
    """قفل + تحويل أخطاء التخزين لرد {ok: False} بدل استثناء."""
    def wrapper(*args, **kwargs):
        with _LOCK:
            try:
                return func(*args, **kwargs)
            except _StoreError as error:
                return _err(error.code, error.message)
            except OSError:
                return _err("storage_error", "مش قادر أكتب بيانات الحسابات المحلية")
    wrapper.__name__ = func.__name__
    return wrapper


# ---------- التخزين ----------
def _path():
    return os.path.join(store.folder(), FILE)


def _fresh():
    return {"version": 1, "users": [], "sessions": [], "audit": [], "attempts": {}}


def _load():
    try:
        with open(_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return _fresh()
    except (OSError, ValueError):
        # ملف موجود وتالف: نقفل الباب بدل ما نفتح setup من جديد
        raise _StoreError("auth_store_corrupt", "ملف الحسابات المحلية تالف")
    if not isinstance(data, dict):
        raise _StoreError("auth_store_corrupt", "ملف الحسابات المحلية تالف")
    for key in ("users", "sessions", "audit"):
        if not isinstance(data.get(key), list):
            data[key] = []
    if not isinstance(data.get("attempts"), dict):
        data["attempts"] = {}
    data["users"] = [u for u in data["users"] if isinstance(u, dict) and u.get("id")]
    data["sessions"] = [s for s in data["sessions"] if isinstance(s, dict)]
    data["audit"] = [a for a in data["audit"] if isinstance(a, dict)]
    return data


def _save(data):
    target = _path()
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
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass


def _prune(data, now):
    """يشيل الجلسات المنتهية ومحاولات الدخول القديمة. بيرجع True لو اتغيّر."""
    before = len(data["sessions"])
    data["sessions"] = [s for s in data["sessions"]
                        if int(s.get("expires_at") or 0) > now]
    stale = [key for key, entry in data["attempts"].items()
             if not isinstance(entry, dict)
             or int(entry.get("locked_until") or 0) <= now
             and now - int(entry.get("last_at") or 0) > 24 * 60 * 60]
    for key in stale:
        data["attempts"].pop(key, None)
    return len(data["sessions"]) != before or bool(stale)


def _audit(data, action, actor=None, target=None, details=None):
    entry = {
        "id": secrets.token_hex(6),
        "ts": _now(),
        "action": action,
        "actorId": (actor or {}).get("id") or "",
        "actorUsername": (actor or {}).get("username") or "",
        "targetId": (target or {}).get("id") or "",
        "targetUsername": (target or {}).get("username") or "",
        "details": details or {},
    }
    data["audit"].append(entry)
    if len(data["audit"]) > AUDIT_LIMIT:
        data["audit"] = data["audit"][-AUDIT_LIMIT:]
    return entry


# ---------- كلمات المرور والتوكن ----------
def _hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt,
                            maxmem=64 * 1024 * 1024, **_SCRYPT)
    return {
        "password_salt": base64.b64encode(salt).decode(),
        "password_hash": base64.b64encode(digest).decode(),
        "password_params": dict(_SCRYPT),
    }


def _verify_password(password, user):
    try:
        params = user.get("password_params") or _SCRYPT
        n, r, p = int(params["n"]), int(params["r"]), int(params["p"])
        dklen = int(params.get("dklen") or 32)
        if n < 2 or n > 2 ** 20 or (n & (n - 1)) or not (1 <= r <= 32) \
                or not (1 <= p <= 16) or not (16 <= dklen <= 64):
            return False
        salt = base64.b64decode(user.get("password_salt") or "")
        expected = base64.b64decode(user.get("password_hash") or "")
        if not salt or not expected:
            return False
        digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r,
                                p=p, dklen=dklen, maxmem=256 * 1024 * 1024)
    except (ValueError, TypeError, KeyError, OverflowError):
        return False
    return hmac.compare_digest(digest, expected)


def _dummy_verify(password):
    """نفس تكلفة التحقق الحقيقي عشان اسم المستخدم الغلط ما يبانش بالتوقيت."""
    hashlib.scrypt(password.encode("utf-8"), salt=b"socialcounter-dummy",
                   maxmem=64 * 1024 * 1024, **_SCRYPT)


def _token_hash(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _new_session(data, user, now):
    token = secrets.token_urlsafe(32)
    expires = now + int(SESSION_TTL_SECONDS)
    data["sessions"].append({
        "token_hash": _token_hash(token),
        "user_id": user["id"],
        "created_at": now,
        "expires_at": expires,
    })
    return token, expires


def _session_user(data, token, now):
    """المستخدم صاحب التوكن (داخلي) أو None. مقارنة ثابتة الوقت."""
    if not token or not isinstance(token, str):
        return None
    wanted = _token_hash(token)
    found = None
    for session in data["sessions"]:
        if hmac.compare_digest(str(session.get("token_hash") or ""), wanted):
            found = session  # ما نوقفش بدري
    if not found or int(found.get("expires_at") or 0) <= now:
        return None
    user = _find_user(data, found.get("user_id"))
    if not user or user.get("disabled"):
        return None
    return user


def _revoke_sessions(data, user_id):
    data["sessions"] = [s for s in data["sessions"] if s.get("user_id") != user_id]


# ---------- المستخدمين ----------
def _public(user):
    return {
        "id": user.get("id") or "",
        "username": user.get("username") or "",
        "email": user.get("email") or "",
        "displayName": user.get("display_name") or user.get("username") or "",
        "role": user.get("role") or "viewer",
        "disabled": bool(user.get("disabled")),
        "profileId": user.get("profile_id") or "shared",
        "legacyWorkspace": bool(user.get("legacy_workspace")),
        "createdAt": int(user.get("created_at") or 0),
        "updatedAt": int(user.get("updated_at") or 0),
        "lastLoginAt": int(user.get("last_login_at") or 0),
    }


def _find_user(data, user_id):
    for user in data["users"]:
        if user.get("id") == user_id:
            return user
    return None


def _find_by_identifier(data, identifier):
    wanted = str(identifier or "").strip().casefold()
    if not wanted:
        return None
    for user in data["users"]:
        if str(user.get("username") or "").casefold() == wanted:
            return user
        if user.get("email") and str(user["email"]).casefold() == wanted:
            return user
    return None


def _open_user_internal():
    """المستخدم المحلي التلقائي (dict داخلي) لما البوابة مقفولة، أو None.

    أول مرة بيعمل مالك من غير بوابة على نفس بيانات الجهاز (legacy)
    عشان مفيش فقد بيانات لأي نسخة قديمة.
    """
    with _LOCK:
        try:
            data = _load()
        except _StoreError:
            return None
        users = [u for u in data["users"] if not u.get("disabled")] or data["users"]
        if users:
            chosen = next((u for u in users if u.get("role") == "owner"), users[0])
            if chosen.get("disabled"):
                chosen["disabled"] = False
                chosen["updated_at"] = _now()
                try:
                    _save(data)
                except OSError:
                    pass
            return chosen
        try:
            store.clear_workspace()
            snapshot = store.load_snapshot()
            profile_id = str(snapshot.get("activeProfile") or "").strip() or "shared"
            user = _make_user(data, LOCAL_OWNER_USERNAME, "", LOCAL_OWNER_DISPLAY,
                              secrets.token_urlsafe(32), "owner", profile_id, True)
            user["last_login_at"] = _now()
            data["users"].append(user)
            _audit(data, "auto_owner", actor=user, target=user,
                   details={"profileId": profile_id, "legacyWorkspace": True,
                            "gateDisabled": True})
            _save(data)
            try:
                _seed_snapshot(profile_id, True, LOCAL_OWNER_DISPLAY)
            except OSError:
                pass
            return user
        except OSError:
            return None


def open_user():
    """نفس _open_user_internal لكن بشكل عام زي authenticate()."""
    user = _open_user_internal()
    return _public(user) if user else None


def open_session():
    """جلسة محلية تلقائية للبوابة المقفولة: (user عام, token, expires) أو None."""
    user = _open_user_internal()
    if not user:
        return None
    with _LOCK:
        try:
            data = _load()
        except _StoreError:
            return None
        user["last_login_at"] = _now()
        token, expires = _new_session(data, user, _now())
        try:
            _save(data)
        except OSError:
            return None
        return _public(user), token, expires


def _field(payload, *names):
    for name in names:
        if isinstance(payload, dict) and payload.get(name) is not None:
            return payload[name]
    return None


def _validate_identity(data, username, email, exclude_id=None):
    """بيرجع رسالة خطأ أو None. التفرد من غير حساسية لحالة الحروف."""
    if not (3 <= len(username) <= 40) or any(ch.isspace() for ch in username):
        return _err("invalid_username", "اسم المستخدم من 3 لـ 40 حرف ومن غير مسافات")
    if email and (len(email) > 120 or not _EMAIL_RE.match(email)):
        return _err("invalid_email", "الإيميل مش مظبوط")
    for user in data["users"]:
        if exclude_id and user.get("id") == exclude_id:
            continue
        if str(user.get("username") or "").casefold() == username.casefold():
            return _err("username_taken", "اسم المستخدم ده مستخدم قبل كده")
        if email and str(user.get("email") or "").casefold() == email.casefold():
            return _err("email_taken", "الإيميل ده مستخدم قبل كده")
    return None


def _validate_password(password):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return _err("weak_password",
                    "كلمة المرور لازم تكون %d حروف على الأقل" % MIN_PASSWORD_LENGTH)
    if len(password) > MAX_PASSWORD_LENGTH:
        return _err("weak_password", "كلمة المرور طويلة زيادة")
    return None


def _new_user_id(data):
    while True:
        candidate = secrets.token_hex(8)
        if not _find_user(data, candidate):
            return candidate


def _make_user(data, username, email, display_name, password, role,
               profile_id, legacy_workspace):
    now = _now()
    user = {
        "id": _new_user_id(data),
        "username": username,
        "email": email,
        "display_name": display_name or username,
        "role": role,
        "disabled": False,
        "profile_id": profile_id,
        "legacy_workspace": bool(legacy_workspace),
        "created_at": now,
        "updated_at": now,
        "last_login_at": 0,
    }
    user.update(_hash_password(password))
    return user


def _seed_snapshot(profile_id, legacy_workspace, display_name):
    """يضمن بروفايل المستخدم في snapshot مساحته من غير ما يمس بيانات قديمة."""
    folder = store.workspace_folder_for(profile_id, legacy_workspace)
    target = os.path.join(folder, store.SNAPSHOT)
    data = None
    try:
        with open(target, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        return  # snapshot تالفة: ما نمسحهاش، المطالبة بالبروفايل تكفي
    if not isinstance(data, dict):
        return
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        profiles = []
    if not any(isinstance(p, dict) and p.get("id") == profile_id for p in profiles):
        profiles.append({"id": profile_id, "name": (display_name or "حساباتي")[:40]})
    data["profiles"] = profiles
    data["activeProfile"] = profile_id
    store._atomic_write_json(target, data)


def _activate(user):
    store.set_workspace(user.get("profile_id") or "shared",
                        legacy=bool(user.get("legacy_workspace")))


def _maybe_clear_workspace(user):
    if user and store.workspace_id() == (user.get("profile_id") or ""):
        store.clear_workspace()


# ---------- الصلاحيات ----------
def role_rank(role):
    return ROLE_RANK.get(str(role or "").strip().lower(), 0)


def _resolve_actor(data, actor):
    """actor ممكن يكون توكن، أو مستخدم عام/داخلي، أو dict فيه توكن.
    الدور بيتقرا من الملف دايمًا — مش بنثق في اللي جاي من بره."""
    if isinstance(actor, str):
        return _session_user(data, actor, _now())
    if isinstance(actor, dict):
        token = _field(actor, "sessionToken", "session_token", "token")
        if token:
            return _session_user(data, token, _now())
        user = _find_user(data, actor.get("id"))
        if user and not user.get("disabled"):
            return user
    return None


def authorize(actor, minimum_role="viewer"):
    """هل actor (توكن أو مستخدم) دوره >= minimum_role؟"""
    needed = role_rank(minimum_role)
    if not needed:
        return False
    with _LOCK:
        try:
            data = _load()
        except _StoreError:
            return False
        user = _resolve_actor(data, actor)
        return bool(user) and role_rank(user.get("role")) >= needed


def _require_manager(data, actor):
    user = _resolve_actor(data, actor)
    if not user:
        return None, _err("unauthorized", "سجّل دخولك الأول")
    if role_rank(user.get("role")) < ROLE_RANK["admin"]:
        return None, _err("forbidden", "الإدارة للمالك والأدمن بس")
    return user, None


def _target_from_payload(data, payload):
    user_id = _field(payload, "id", "userId", "user_id")
    if not user_id:
        return None, _err("invalid_user", "اختار المستخدم")
    target = _find_user(data, str(user_id))
    if not target:
        return None, _err("user_not_found", "المستخدم مش موجود")
    return target, None


def _admin_touching_owner(actor, target):
    return actor.get("role") == "admin" and target.get("role") == "owner"


def _last_owner_guard(data, target, action):
    """يمنع تعطيل/تنزيل/حذف آخر مالك مفعّل (أو آخر مالك خالص عند الحذف)."""
    if target.get("role") != "owner":
        return None
    owners = [u for u in data["users"] if u.get("role") == "owner"]
    enabled = [u for u in owners if not u.get("disabled")]
    if action == "delete" and len(owners) <= 1:
        return _err("last_owner", "ده آخر مالك — ما ينفعش يتمسح")
    if action in ("disable", "demote") and not target.get("disabled") \
            and len(enabled) <= 1:
        return _err("last_owner", "ده آخر مالك مفعّل — عيّن مالك تاني الأول")
    return None


# ---------- الجلسات ----------
def authenticate(token):
    """المستخدم العام صاحب التوكن، أو None. مش بيفعّل المساحة — دي
    خطوة activate_workspace() الصريحة عشان السيرفر يتحكم في التوقيت."""
    with _LOCK:
        try:
            data = _load()
        except _StoreError:
            return None
        changed = _prune(data, _now())
        user = _session_user(data, token, _now())
        if changed:
            try:
                _save(data)
            except OSError:
                pass
        return _public(user) if user else None


def activate_workspace(user):
    """تفعيل مساحة مستخدم (dict عام/داخلي أو id). بيرجع {ok, ...}."""
    with _LOCK:
        resolved = None
        if isinstance(user, dict) and user.get("id"):
            try:
                resolved = _find_user(_load(), user["id"])
            except _StoreError as error:
                return _err(error.code, error.message)
            if resolved and resolved.get("disabled"):
                return _err("disabled", "الحساب ده موقوف")
        elif isinstance(user, str) and user:
            try:
                resolved = _find_user(_load(), user)
            except _StoreError as error:
                return _err(error.code, error.message)
            if not resolved:
                return _err("user_not_found", "المستخدم مش موجود")
            if resolved.get("disabled"):
                return _err("disabled", "الحساب ده موقوف")
        if resolved is None and isinstance(user, dict) \
                and (_field(user, "profileId", "profile_id")):
            resolved = {
                "profile_id": _field(user, "profileId", "profile_id"),
                "legacy_workspace": bool(
                    _field(user, "legacyWorkspace", "legacy_workspace")),
            }
        if resolved is None:
            return _err("invalid_user", "مفيش مستخدم لتفعيل مساحته")
        _activate(resolved)
        return {"ok": True,
                "profileId": resolved.get("profile_id") or "shared",
                "legacyWorkspace": bool(resolved.get("legacy_workspace"))}


@_guarded
def status(session_token=""):
    data = _load()
    changed = _prune(data, _now())
    user = _session_user(data, session_token, _now()) if session_token else None
    if changed:
        _save(data)
    if not user and GATE_DISABLED:
        # البوابة مقفولة: بنسلّم جلسة محلية على طول عشان التطبيق يفتح على الرئيسية.
        opened = open_session()
        if opened:
            public, token, expires = opened
            return {
                "ok": True,
                "setupRequired": False,
                "hasUsers": True,
                "authenticated": True,
                "user": public,
                "sessionToken": token,
                "sessionExpiresAt": expires,
                "gateDisabled": True,
            }
    return {
        "ok": True,
        "setupRequired": not data["users"],
        "hasUsers": bool(data["users"]),
        "authenticated": bool(user),
        "user": _public(user) if user else None,
        "gateDisabled": GATE_DISABLED,
    }


@_guarded
def me(token):
    data = _load()
    user = _session_user(data, token, _now())
    if not user:
        return _err("unauthorized", "الجلسة انتهت — سجّل دخولك تاني")
    return {"ok": True, "user": _public(user)}


@_guarded
def setup_owner(payload):
    """إنشاء أول مالك — مرة واحدة بس لما مفيش أي مستخدمين."""
    payload = payload or {}
    data = _load()
    if data["users"]:
        return _err("setup_done", "الحسابات المحلية اتعملت قبل كده")
    username = str(_field(payload, "username", "userName") or "").strip()
    email = str(payload.get("email") or "").strip()
    display = str(_field(payload, "displayName", "display_name", "name")
                  or "").strip()[:60]
    password = payload.get("password") or ""
    problem = _validate_identity(data, username, email) \
        or _validate_password(password)
    if problem:
        return problem
    # المالك الأول بيطالب بالبيانات القديمة وبروفايلها النشط
    store.clear_workspace()
    snapshot = store.load_snapshot()
    profile_id = str(snapshot.get("activeProfile") or "").strip() or "shared"
    user = _make_user(data, username, email, display, password,
                      "owner", profile_id, True)
    data["users"].append(user)
    user["last_login_at"] = _now()
    token, expires = _new_session(data, user, _now())
    _audit(data, "setup_owner", actor=user, target=user,
           details={"profileId": profile_id, "legacyWorkspace": True})
    _save(data)
    try:
        _seed_snapshot(profile_id, True, display or username)
    except OSError:
        pass
    _activate(user)
    return {"ok": True, "sessionToken": token, "sessionExpiresAt": expires,
            "user": _public(user)}


@_guarded
def login(payload):
    payload = payload or {}
    identifier = str(_field(payload, "identifier", "username", "userName",
                            "email", "login") or "").strip()
    password = payload.get("password") or ""
    if not identifier or not isinstance(password, str) or not password:
        return _err("invalid_credentials", "اسم المستخدم أو كلمة المرور غلط")
    data = _load()
    now = _now()
    _prune(data, now)
    user = _find_by_identifier(data, identifier)
    attempt_key = ("user:" + user["id"]) if user else ("id:" + identifier.casefold())
    entry = data["attempts"].get(attempt_key)
    if isinstance(entry, dict) and int(entry.get("locked_until") or 0) > now:
        retry = int(entry["locked_until"]) - now
        _audit(data, "login_locked", target=user)
        _save(data)
        return _err("locked", "محاولات كتير غلط — استنى شوية وحاول تاني",
                    retryAfterSeconds=retry)
    if isinstance(entry, dict) and int(entry.get("locked_until") or 0):
        data["attempts"].pop(attempt_key, None)  # القفل خلص: عدّاد جديد
        entry = None
    verified = _verify_password(password, user) if user else False
    if not user:
        _dummy_verify(password)
    if not verified:
        entry = entry if isinstance(entry, dict) else {"count": 0}
        entry["count"] = int(entry.get("count") or 0) + 1
        entry["last_at"] = now
        locked = entry["count"] >= MAX_FAILED_ATTEMPTS
        if locked:
            entry["locked_until"] = now + int(LOCKOUT_SECONDS)
        data["attempts"][attempt_key] = entry
        _audit(data, "login_failed", target=user,
               details={"locked": locked})
        _save(data)
        if locked:
            return _err("locked", "محاولات كتير غلط — استنى شوية وحاول تاني",
                        retryAfterSeconds=int(LOCKOUT_SECONDS))
        return _err("invalid_credentials", "اسم المستخدم أو كلمة المرور غلط")
    if user.get("disabled"):
        _audit(data, "login_disabled", target=user)
        _save(data)
        return _err("disabled", "الحساب ده موقوف — كلّم المالك")
    data["attempts"].pop(attempt_key, None)
    user["last_login_at"] = now
    token, expires = _new_session(data, user, now)
    _audit(data, "login", actor=user, target=user)
    _save(data)
    _activate(user)
    return {"ok": True, "sessionToken": token, "sessionExpiresAt": expires,
            "user": _public(user)}


def _end_session(token, action):
    data = _load()
    user = _session_user(data, token, _now())
    if user:
        wanted = _token_hash(token)
        data["sessions"] = [
            s for s in data["sessions"]
            if not hmac.compare_digest(str(s.get("token_hash") or ""), wanted)]
        _audit(data, action, actor=user, target=user)
        _save(data)
        _maybe_clear_workspace(user)
    return {"ok": True}


@_guarded
def logout(token):
    return _end_session(token, "logout")


@_guarded
def lock(token):
    """قفل الشاشة: الجلسة بتتلغي والمساحة بتتقفل؛ الدخول تاني بكلمة المرور."""
    return _end_session(token, "lock")


# ---------- الإدارة (مالك/أدمن) ----------
@_guarded
def list_users(actor):
    data = _load()
    _user, problem = _require_manager(data, actor)
    if problem:
        return problem
    items = [_public(u) for u in data["users"]]
    items.sort(key=lambda item: (-role_rank(item["role"]),
                                 item["username"].casefold()))
    return {"ok": True, "items": items}


@_guarded
def create_user(actor, payload):
    payload = payload or {}
    data = _load()
    manager, problem = _require_manager(data, actor)
    if problem:
        return problem
    username = str(_field(payload, "username", "userName") or "").strip()
    email = str(payload.get("email") or "").strip()
    display = str(_field(payload, "displayName", "display_name", "name")
                  or "").strip()[:60]
    password = payload.get("password") or ""
    role = str(payload.get("role") or "viewer").strip().lower()
    if role not in ROLES:
        return _err("invalid_role", "الدور مش معروف")
    if role == "owner" and manager.get("role") != "owner":
        return _err("forbidden", "الأدمن ما يقدرش يعمل مالك")
    problem = _validate_identity(data, username, email) \
        or _validate_password(password)
    if problem:
        return problem
    user = _make_user(data, username, email, display, password, role,
                      profile_id="", legacy_workspace=False)
    user["profile_id"] = "user-" + user["id"]
    try:
        _seed_snapshot(user["profile_id"], False, display or username)
    except OSError:
        return _err("storage_error", "مش قادر أجهّز مساحة المستخدم الجديد")
    data["users"].append(user)
    _audit(data, "user_created", actor=manager, target=user,
           details={"role": role, "profileId": user["profile_id"]})
    _save(data)
    return {"ok": True, "user": _public(user)}


@_guarded
def update_user(actor, payload):
    """تعديل دور/تعطيل/تفعيل/اسم/إيميل/اسم مستخدم."""
    payload = payload or {}
    data = _load()
    manager, problem = _require_manager(data, actor)
    if problem:
        return problem
    target, problem = _target_from_payload(data, payload)
    if problem:
        return problem
    if _admin_touching_owner(manager, target):
        return _err("forbidden", "الأدمن ما يقدرش يعدّل على مالك")

    new_role = payload.get("role")
    if new_role is not None:
        new_role = str(new_role).strip().lower()
        if new_role not in ROLES:
            return _err("invalid_role", "الدور مش معروف")
        if new_role == "owner" and target.get("role") != "owner" \
                and manager.get("role") != "owner":
            return _err("forbidden", "الأدمن ما يقدرش يرقّي حد لمالك")
        if new_role != "owner" and target.get("role") == "owner":
            problem = _last_owner_guard(data, target, "demote")
            if problem:
                return problem
    disabled = payload.get("disabled")
    if disabled is None and payload.get("enabled") is not None:
        disabled = not bool(payload["enabled"])
    if disabled is not None:
        disabled = bool(disabled)
        if disabled and not target.get("disabled"):
            problem = _last_owner_guard(data, target, "disable")
            if problem:
                return problem

    username = target.get("username") or ""
    if _field(payload, "username", "userName") is not None:
        username = str(_field(payload, "username", "userName")).strip()
    email = target.get("email") or ""
    if payload.get("email") is not None:
        email = str(payload["email"]).strip()
    if username != target.get("username") or email != (target.get("email") or ""):
        problem = _validate_identity(data, username, email,
                                     exclude_id=target["id"])
        if problem:
            return problem

    details = {}
    if new_role is not None and new_role != target.get("role"):
        details["role"] = {"from": target.get("role"), "to": new_role}
        target["role"] = new_role
    if disabled is not None and disabled != bool(target.get("disabled")):
        details["disabled"] = disabled
        target["disabled"] = disabled
        if disabled:
            _revoke_sessions(data, target["id"])
    if username != target.get("username"):
        details["username"] = {"from": target.get("username"), "to": username}
        target["username"] = username
    if email != (target.get("email") or ""):
        details["emailChanged"] = True
        target["email"] = email
    display = _field(payload, "displayName", "display_name", "name")
    if display is not None and str(display).strip():
        target["display_name"] = str(display).strip()[:60]
    target["updated_at"] = _now()
    _audit(data, "user_updated", actor=manager, target=target, details=details)
    _save(data)
    if target.get("disabled"):
        _maybe_clear_workspace(target)
    return {"ok": True, "user": _public(target)}


@_guarded
def delete_user(actor, payload):
    payload = payload or {}
    data = _load()
    manager, problem = _require_manager(data, actor)
    if problem:
        return problem
    target, problem = _target_from_payload(data, payload)
    if problem:
        return problem
    if target["id"] == manager["id"]:
        return _err("cannot_delete_self", "ما تقدرش تمسح حسابك بنفسك")
    if _admin_touching_owner(manager, target):
        return _err("forbidden", "الأدمن ما يقدرش يمسح مالك")
    problem = _last_owner_guard(data, target, "delete")
    if problem:
        return problem
    # مساحة المستخدم وملفاتها بتفضل على القرص — الحذف للحساب بس
    data["users"] = [u for u in data["users"] if u["id"] != target["id"]]
    _revoke_sessions(data, target["id"])
    _audit(data, "user_deleted", actor=manager, target=target,
           details={"role": target.get("role"),
                    "profileId": target.get("profile_id")})
    _save(data)
    _maybe_clear_workspace(target)
    return {"ok": True, "deletedId": target["id"]}


@_guarded
def reset_password(actor, payload):
    payload = payload or {}
    data = _load()
    manager, problem = _require_manager(data, actor)
    if problem:
        return problem
    target, problem = _target_from_payload(data, payload)
    if problem:
        return problem
    if _admin_touching_owner(manager, target):
        return _err("forbidden", "الأدمن ما يقدرش يغيّر كلمة مرور مالك")
    password = _field(payload, "password", "newPassword", "new_password") or ""
    problem = _validate_password(password)
    if problem:
        return problem
    target.update(_hash_password(password))
    target["updated_at"] = _now()
    _revoke_sessions(data, target["id"])
    data["attempts"].pop("user:" + target["id"], None)
    _audit(data, "password_reset", actor=manager, target=target)
    _save(data)
    _maybe_clear_workspace(target)
    return {"ok": True, "user": _public(target)}


@_guarded
def audit_log(actor, limit=100):
    data = _load()
    _user, problem = _require_manager(data, actor)
    if problem:
        return problem
    try:
        limit = max(1, min(int(limit), AUDIT_LIMIT))
    except (TypeError, ValueError):
        limit = 100
    return {"ok": True, "items": list(reversed(data["audit"][-limit:]))}


@_guarded
def record_audit(actor, action, details=None):
    """تسجيل حدث إداري/موافقة من السيرفر من غير أي سر في التفاصيل."""
    data = _load()
    user = _resolve_actor(data, actor)
    if not user:
        return _err("unauthorized", "سجّل دخولك الأول")
    safe = {}
    for key, value in (details or {}).items():
        name = str(key).lower()
        if any(word in name for word in ("password", "token", "secret", "key", "cookie")):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[str(key)[:40]] = str(value)[:160] if isinstance(value, str) else value
    entry = _audit(data, str(action or "event")[:80], actor=user, details=safe)
    _save(data)
    return {"ok": True, "item": entry}


def workspace_session_active(profile_id=None):
    """هل في جلسة غير منتهية لصاحب مساحة العمل الحالية/المحددة؟"""
    wanted = str(profile_id or store.workspace_id() or "")
    if not wanted:
        return False
    with _LOCK:
        try:
            data = _load()
        except _StoreError:
            return False
        now = _now()
        users = {u.get("id"): u for u in data["users"]}
        for session in data["sessions"]:
            if int(session.get("expires_at") or 0) <= now:
                continue
            user = users.get(session.get("user_id"))
            if user and not user.get("disabled") and \
                    str(user.get("profile_id") or "") == wanted:
                return True
        return False
