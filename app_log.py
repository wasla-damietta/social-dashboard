"""سجل واحد لكل خطوة: %APPDATA%\\SocialCounter\\app.log — أساس أي تشخيص.

كل سطر: الوقت · الحدث · تفاصيل قصيرة. مفيش أي سر بيتكتب (المفاتيح بتتقصّر
لأول ٤ حروف وآخر ٤). الملف بيلف لما يعدي ١ ميجا عشان مايكبرش.
"""
import os
import sys
import time

MAX_BYTES = 1_000_000
KEEP_LINES = 200


def folder():
    """مجلد بيانات التطبيق — نفس مجلد providers.store."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "SocialCounter")
    return os.path.join(os.path.expanduser("~"), ".socialcounter")


def path():
    return os.path.join(folder(), "app.log")


def _clean(value, limit=300):
    text = str(value).replace("\n", " ").replace("\r", " ").strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def secret(value):
    """اختصار آمن للمفاتيح في السجل."""
    text = (value or "").strip()
    if len(text) <= 8:
        return "•" * max(3, len(text))
    return text[:4] + "…" + text[-4:]


def _rotate():
    try:
        if os.path.getsize(path()) < MAX_BYTES:
            return
        backup = path() + ".1"
        if os.path.exists(backup):
            os.remove(backup)
        os.replace(path(), backup)
    except OSError:
        pass


def log(event, **fields):
    """يكتب سطر واحد. لو الكتابة فشلت مفيش استثناء — السجل مايوقفش التطبيق."""
    parts = [time.strftime("%Y-%m-%d %H:%M:%S"), _clean(event, 80)]
    for name, value in fields.items():
        if value is None or value == "":
            continue
        parts.append("%s=%s" % (name, _clean(value)))
    line = " · ".join(parts)
    try:
        os.makedirs(folder(), exist_ok=True)
        _rotate()
        with open(path(), "a", encoding="utf-8", errors="replace") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
    return line


def tail(count=KEEP_LINES):
    """آخر count سطر من السجل (أو من الملف اللي قبله لو الحالي فاضي)."""
    rows = []
    for target in (path(), path() + ".1"):
        try:
            with open(target, encoding="utf-8", errors="replace") as handle:
                rows = handle.readlines()[-count:]
            if rows:
                break
        except OSError:
            continue
    return "".join(rows).strip()


def windows_version():
    if not sys.platform.startswith("win"):
        return sys.platform
    try:
        import platform
        return "%s %s" % (platform.system(), platform.release())
    except Exception:  # noqa: BLE001 - أي فشل في قراءة الإصدار
        return "Windows"


def report(extra=None):
    """تقرير جاهز للنسخ: آخر ٢٠٠ سطر + إصدار ويندوز + WebView2 + مسار ffmpeg."""
    lines = ["تقرير Social Counter", "=" * 34]
    try:
        import version
        lines.append("الإصدار: %s" % getattr(version, "BUILD", "?"))
    except Exception:  # noqa: BLE001
        lines.append("الإصدار: ?")
    lines.append("نظام التشغيل: " + windows_version())
    lines.append("بايثون: " + sys.version.split()[0])
    try:
        import browser.window as browser_window
        found = browser_window.diagnose()
        lines.append("WebView2: " + (found.get("webview2") or "مش متسطّب"))
        lines.append("pywebview: " + ("موجود" if found.get("pywebview") else "مش موجود"))
        lines.append("pythonnet: " + ("موجود" if found.get("pythonnet") else "مش موجود"))
        if found.get("last_error"):
            lines.append("آخر خطأ متصفح: " + str(found["last_error"])[:300])
    except Exception as error:  # noqa: BLE001
        lines.append("فحص المتصفح فشل: %s" % error)
    try:
        import panels
        lines.append("ffmpeg: " + (panels.ffmpeg_path() or "مش متسطّب"))
    except Exception as error:  # noqa: BLE001
        lines.append("فحص ffmpeg فشل: %s" % error)
    if extra:
        lines.append(str(extra))
    lines.append("مجلد البيانات: " + folder())
    lines.append("ملف السجل: " + path())
    lines.append("-" * 34)
    lines.append(tail(KEEP_LINES) or "مفيش سطور في السجل")
    return "\n".join(lines)
