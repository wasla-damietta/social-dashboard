"""اختبار الحسابات المحلية ومساحات العمل: إعداد مالك، دخول، قفل بعد
محاولات غلط، انتهاء جلسة، أدوار وآخر مالك، وعزل snapshot/مفاتيح/شات/ذاكرة.
كله في مجلد مؤقت — ما بيلمسش بيانات المستخدم الحقيقية."""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "electron", "sidecar"))

try:
    import httpx  # noqa: F401  (providers/__init__ بيستورده؛ الاختبار مش محتاجه)
except ImportError:
    import types
    sys.modules["httpx"] = types.ModuleType("httpx")

from providers import store  # noqa: E402
import chats  # noqa: E402
import local_auth  # noqa: E402
import memory  # noqa: E402

TMP = tempfile.mkdtemp(prefix="sc-local-auth-")
store.folder = lambda: TMP
store.clear_workspace()

OWNER_PW = "owner-secret-123"
EDITOR_PW = "editor-secret-123"
ADMIN_PW = "admin-secret-123"
VIEWER_PW = "viewer-secret-123"
TOKENS = []


def track(result):
    assert result["ok"], result
    TOKENS.append(result["sessionToken"])
    return result


def auth_file_text():
    with open(os.path.join(TMP, "local_users.json"), encoding="utf-8") as handle:
        return handle.read()


def main():
    # ---------- بيانات قديمة موجودة قبل أي حساب ----------
    store.save_snapshot({"profiles": [{"id": "p-legacy", "name": "حساباتي"}],
                         "activeProfile": "p-legacy",
                         "marker": "legacy-data"})
    store.save({"openai": [{"label": "قديم", "key": "sk-legacy-key-1234",
                            "added": ""}]})
    legacy_chat = chats.new_chat({"title": "محادثة قديمة"})["chat"]
    assert memory.add_memory({"title": "legacy note",
                              "body": "legacy-memory-word"})["ok"]
    store.add_media({"kind": "image", "path": "legacy.png"})
    assert os.path.exists(os.path.join(TMP, "data.json"))
    assert os.path.exists(os.path.join(TMP, "ai_keys.dat"))
    assert os.path.exists(os.path.join(TMP, "chats.json"))
    assert memory.db_path() == os.path.join(TMP, "socialverse.db")

    # ---------- إعداد المالك الأول ----------
    status = local_auth.status()
    assert status["ok"] and status["setupRequired"] and not status["authenticated"]
    weak = local_auth.setup_owner({"username": "mohamed", "password": "short"})
    assert not weak["ok"] and weak["code"] == "weak_password", weak
    owner = track(local_auth.setup_owner(
        {"username": "Mohamed", "email": "Owner@Example.com",
         "displayName": "محمد", "password": OWNER_PW}))
    owner_user, owner_token = owner["user"], owner["sessionToken"]
    assert owner_user["role"] == "owner"
    assert owner_user["profileId"] == "p-legacy" and owner_user["legacyWorkspace"]
    assert store.workspace_id() == "p-legacy" and store.is_legacy_workspace()
    assert store.load_snapshot()["marker"] == "legacy-data"  # البيانات اتطالبت
    assert store.load()["openai"][0]["key"] == "sk-legacy-key-1234"
    again = local_auth.setup_owner({"username": "other", "password": OWNER_PW})
    assert not again["ok"] and again["code"] == "setup_done", again
    assert local_auth.authenticate(owner_token)["id"] == owner_user["id"]
    assert local_auth.me(owner_token)["user"]["username"] == "Mohamed"
    assert local_auth.status(owner_token)["authenticated"]
    assert local_auth.authorize(owner_token, "admin")
    assert local_auth.role_rank("owner") > local_auth.role_rank("viewer")

    # ---------- إنشاء مستخدمين وأدوار ----------
    editor = local_auth.create_user(owner_token, {
        "username": "editor1", "email": "ed@example.com",
        "displayName": "محرر", "password": EDITOR_PW, "role": "editor"})
    assert editor["ok"], editor
    editor_user = editor["user"]
    assert editor_user["profileId"] == "user-" + editor_user["id"]
    assert not editor_user["legacyWorkspace"]
    admin = local_auth.create_user(owner_user, {  # actor كـ dict كمان شغال
        "username": "admin1", "password": ADMIN_PW, "role": "admin"})
    assert admin["ok"], admin
    admin_user = admin["user"]
    viewer = local_auth.create_user(owner_token, {
        "username": "viewer1", "password": VIEWER_PW, "role": "viewer"})
    assert viewer["ok"], viewer
    viewer_user = viewer["user"]

    dup_name = local_auth.create_user(owner_token, {
        "username": "EDITOR1", "password": EDITOR_PW, "role": "viewer"})
    assert not dup_name["ok"] and dup_name["code"] == "username_taken", dup_name
    dup_email = local_auth.create_user(owner_token, {
        "username": "someone", "email": "ED@example.com",
        "password": EDITOR_PW, "role": "viewer"})
    assert not dup_email["ok"] and dup_email["code"] == "email_taken", dup_email

    # المحرر/المشاهد ما يديرش، والأدمن ما يلمسش مالك ولا يعمل/يرقّي مالك
    editor_login = track(local_auth.login(
        {"username": "editor1", "password": EDITOR_PW}))
    editor_token = editor_login["sessionToken"]
    assert not local_auth.list_users(editor_token)["ok"]
    assert not local_auth.create_user(editor_token, {
        "username": "x1x", "password": VIEWER_PW})["ok"]
    assert not local_auth.audit_log(editor_token)["ok"]
    admin_login = track(local_auth.login(
        {"identifier": "admin1", "password": ADMIN_PW}))
    admin_token = admin_login["sessionToken"]
    assert local_auth.list_users(admin_token)["ok"]
    assert not local_auth.create_user(admin_token, {
        "username": "owner2", "password": OWNER_PW, "role": "owner"})["ok"]
    assert not local_auth.update_user(admin_token, {
        "id": editor_user["id"], "role": "owner"})["ok"]
    assert not local_auth.update_user(admin_token, {
        "id": owner_user["id"], "role": "viewer"})["ok"]
    assert not local_auth.delete_user(admin_token,
                                      {"id": owner_user["id"]})["ok"]
    assert not local_auth.reset_password(admin_token, {
        "id": owner_user["id"], "password": "brand-new-pass"})["ok"]
    # الأدمن يقدر يدير اللي تحته
    promoted = local_auth.update_user(admin_token, {
        "id": viewer_user["id"], "role": "editor"})
    assert promoted["ok"] and promoted["user"]["role"] == "editor", promoted
    demoted = local_auth.update_user(admin_token, {
        "id": viewer_user["id"], "role": "viewer"})
    assert demoted["ok"], demoted

    # ---------- آخر مالك ----------
    assert local_auth.update_user(owner_token, {
        "id": owner_user["id"], "role": "admin"})["code"] == "last_owner"
    assert local_auth.update_user(owner_token, {
        "id": owner_user["id"], "disabled": True})["code"] == "last_owner"
    assert not local_auth.delete_user(owner_token,
                                      {"id": owner_user["id"]})["ok"]
    owner2 = local_auth.create_user(owner_token, {
        "username": "owner2", "password": OWNER_PW, "role": "owner"})
    assert owner2["ok"], owner2
    owner2_user = owner2["user"]
    assert local_auth.update_user(owner_token, {
        "id": owner2_user["id"], "disabled": True})["ok"]
    # المالك التاني موقوف: تنزيل المالك المفعّل الوحيد ممنوع برضه
    assert local_auth.update_user(owner_token, {
        "id": owner_user["id"], "role": "admin"})["code"] == "last_owner"
    assert local_auth.update_user(owner_token, {
        "id": owner2_user["id"], "enabled": True})["ok"]
    assert local_auth.delete_user(owner_token,
                                  {"id": owner2_user["id"]})["ok"]

    # ---------- عزل المساحات ----------
    editor_login = track(local_auth.login(
        {"email": "ed@example.com", "password": EDITOR_PW}))  # دخول بالإيميل
    editor_token = editor_login["sessionToken"]
    assert store.workspace_id() == editor_user["profileId"]
    assert not store.is_legacy_workspace()
    snap = store.load_snapshot()
    assert snap.get("marker") is None and snap["activeProfile"] == \
        editor_user["profileId"], snap
    store.save_snapshot(dict(snap, marker="editor-data"))
    assert store.load() == {}  # مفاتيح المالك مش باينة
    store.save({"gemini": [{"label": "محرر", "key": "editor-key-9876",
                            "added": ""}]})
    assert chats.list_chats()["items"] == []
    chats.new_chat({"title": "محادثة المحرر"})
    assert os.path.exists(os.path.join(store.workspace_folder(), "chats.json"))
    assert chats.assistants()["ok"]
    assert os.path.exists(os.path.join(store.workspace_folder(),
                                       "assistants.json"))
    assert memory.search({"q": "legacy"})["items"] == []
    assert memory.add_memory({"title": "editor note",
                              "body": "editor-memory-word"})["ok"]
    assert store.load_media() == []
    store.add_media({"kind": "image", "path": "editor.png"})
    assert store.media_folder().startswith(store.workspace_folder())

    assert local_auth.logout(editor_token)["ok"]
    assert store.workspace_id() == "" and store.is_legacy_workspace()
    assert local_auth.authenticate(editor_token) is None
    # رجعنا للقديم: كل حاجة زي ما كانت
    assert store.load_snapshot()["marker"] == "legacy-data"
    assert store.load()["openai"][0]["key"] == "sk-legacy-key-1234"
    assert [c["id"] for c in chats.list_chats()["items"]] == [legacy_chat["id"]]
    assert memory.search({"q": "legacy"})["items"]
    assert memory.search({"q": "editor"})["items"] == []
    assert len(store.load_media()) == 1

    # تفعيل صريح لمساحة من مستخدم عام
    assert local_auth.activate_workspace(editor_user)["ok"]
    assert store.load_snapshot()["marker"] == "editor-data"
    store.clear_workspace()

    # تنظيف profile_id الخطر ما يطلعش بره مجلد workspaces
    store.set_workspace("../../etc/passwd")
    assert os.path.abspath(store.workspace_folder()).startswith(
        os.path.join(TMP, "workspaces") + os.sep)
    store.clear_workspace()

    # ---------- غلطات الدخول والقفل المؤقت ----------
    for _ in range(local_auth.MAX_FAILED_ATTEMPTS - 1):
        bad = local_auth.login({"username": "viewer1", "password": "wrong-pass"})
        assert not bad["ok"] and bad["code"] == "invalid_credentials", bad
    bad = local_auth.login({"username": "viewer1", "password": "wrong-pass"})
    assert not bad["ok"] and bad["code"] == "locked", bad
    locked = local_auth.login({"username": "viewer1", "password": VIEWER_PW})
    assert not locked["ok"] and locked["code"] == "locked", locked
    assert locked["retryAfterSeconds"] > 0
    # اسم مش موجود: نفس الرد العام
    ghost = local_auth.login({"username": "ghost", "password": "whatever-123"})
    assert ghost["code"] == "invalid_credentials", ghost
    # فك القفل يدويًا في الملف (محاكاة مرور الوقت) ثم دخول ناجح
    data = json.loads(auth_file_text())
    for entry in data["attempts"].values():
        entry["locked_until"] = 1
    with open(os.path.join(TMP, "local_users.json"), "w",
              encoding="utf-8") as handle:
        json.dump(data, handle)
    viewer_login = track(local_auth.login(
        {"username": "VIEWER1", "password": VIEWER_PW}))
    viewer_token = viewer_login["sessionToken"]
    assert store.workspace_id() == viewer_user["profileId"]

    # ---------- انتهاء الجلسة والقفل ----------
    data = json.loads(auth_file_text())
    for session in data["sessions"]:
        session["expires_at"] = 1
    with open(os.path.join(TMP, "local_users.json"), "w",
              encoding="utf-8") as handle:
        json.dump(data, handle)
    assert local_auth.authenticate(viewer_token) is None
    assert not local_auth.me(viewer_token)["ok"]
    viewer_login = track(local_auth.login(
        {"username": "viewer1", "password": VIEWER_PW}))
    viewer_token = viewer_login["sessionToken"]
    assert local_auth.lock(viewer_token)["ok"]
    assert local_auth.authenticate(viewer_token) is None
    assert store.workspace_id() == ""

    # ---------- تعطيل وإعادة كلمة مرور ----------
    editor_login = track(local_auth.login(
        {"username": "editor1", "password": EDITOR_PW}))
    editor_token = editor_login["sessionToken"]
    owner_login = track(local_auth.login(
        {"username": "mohamed", "password": OWNER_PW}))
    owner_token = owner_login["sessionToken"]
    assert local_auth.update_user(owner_token, {
        "id": editor_user["id"], "disabled": True})["ok"]
    assert local_auth.authenticate(editor_token) is None  # جلساته اتلغت
    denied = local_auth.login({"username": "editor1", "password": EDITOR_PW})
    assert not denied["ok"] and denied["code"] == "disabled", denied
    assert local_auth.update_user(owner_token, {
        "id": editor_user["id"], "disabled": False})["ok"]
    admin_token = track(local_auth.login(
        {"username": "admin1", "password": ADMIN_PW}))["sessionToken"]
    assert local_auth.reset_password(admin_token, {
        "id": editor_user["id"], "newPassword": "editor-new-pass"})["ok"]
    assert not local_auth.login(
        {"username": "editor1", "password": EDITOR_PW})["ok"]
    track(local_auth.login({"username": "editor1",
                            "password": "editor-new-pass"}))
    assert local_auth.logout(owner_token)["ok"]

    # ---------- مفيش أسرار بره ----------
    text = auth_file_text()
    for secret in (OWNER_PW, EDITOR_PW, ADMIN_PW, VIEWER_PW,
                   "editor-new-pass", *TOKENS):
        assert secret not in text, "secret leaked into local_users.json"
    public = local_auth.list_users(admin_token)["items"]
    for item in public:
        assert not any(k in item for k in
                       ("password", "password_hash", "password_salt",
                        "token", "token_hash")), item
    audit = local_auth.audit_log(admin_token, limit=500)
    assert audit["ok"] and audit["items"], audit
    actions = {item["action"] for item in audit["items"]}
    assert {"setup_owner", "login", "login_failed", "user_created",
            "user_updated", "user_deleted", "password_reset",
            "logout", "lock"} <= actions, actions
    audit_text = json.dumps(audit, ensure_ascii=False)
    for secret in (OWNER_PW, EDITOR_PW, *TOKENS):
        assert secret not in audit_text

    # سقف سجل التدقيق
    local_auth.AUDIT_LIMIT = 10
    for _ in range(12):
        local_auth.login({"username": "ghost", "password": "whatever-123"})
    assert len(json.loads(auth_file_text())["audit"]) <= 10

    print("local_auth_test: PASS (%d users, workspace isolation ok)"
          % len(public))


if __name__ == "__main__":
    try:
        main()
    finally:
        store.clear_workspace()
        shutil.rmtree(TMP, ignore_errors=True)
