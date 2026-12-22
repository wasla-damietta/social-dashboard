"""تشفير بيانات الحسابات على الجهاز — نفس مسار مفاتيح الذكاء (DPAPI على ويندوز).

القيم السرية فقط هي اللي تتشفّر (مفتاح/توكن/سر)، والباقي زي ما هو. على غير ويندوز
المخزن بيرجع "plain:base64" زي providers.store بالظبط، فالتطبيق يفضل شغال.
"""
from providers.store import protect, unprotect

SECRET_FIELDS = {"key", "token", "client_secret", "bot", "secret", "password",
                 "webhook", "access_token"}
SEALS = ("dpapi1:", "plain:")


def sealed(value):
    return isinstance(value, str) and value.startswith(SEALS)


def seal_account(creds):
    """نسخة آمنة للتخزين: القيم السرية مشفّرة."""
    out = {}
    for name, value in (creds or {}).items():
        if name in SECRET_FIELDS and isinstance(value, str) and value and not sealed(value):
            out[name] = protect(value)
        else:
            out[name] = value
    return out


def open_account(creds):
    """نسخة للاستخدام في الذاكرة: القيم السرية مفكوكة."""
    out = {}
    for name, value in (creds or {}).items():
        out[name] = unprotect(value) if sealed(value) else value
    return out


def seal_all(accounts):
    return {key: seal_account(creds) for key, creds in (accounts or {}).items()}


def open_all(accounts):
    return {key: open_account(creds) for key, creds in (accounts or {}).items()}
