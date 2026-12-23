"""نافذة متصفح حقيقية (pywebview + WebView2 على ويندوز) بيتحكم فيها التطبيق.

بدل الـWebView المدمج في Flet اللي بيرندر صفحة بيضا على ويندوز، بنفتح نافذة
WebView2 حقيقية، والمساعد بيقرا الصفحة ويتصرف فيها عن طريق evaluate_js —
مسار مباشر بيرجع القيمة نفسها، مش حيلة كونسول.
"""
import ctypes
import os
import sys
import webbrowser
from urllib.parse import urlparse
import threading
import time

import browser.page as browser_page

try:  # استيراد ثابت عشان PyInstaller يحلل webview كموديول جوه النسخة المبنية
    import webview as _webview_static  # noqa: F401
except Exception:  # pragma: no cover - يعتمد على الجهاز
    _webview_static = None

LOCK = threading.Lock()
STATE = {"window": None, "started": False, "error": "", "gui": ""}


class WindowError(ValueError):
    pass


def _paths():
    """أماكن محتملة لمجلد site-packages المرفق مع النسخة المبنية."""
    found = []
    base = getattr(sys, "_MEIPASS", "")
    if base:
        found.append(os.path.join(base, "site-packages"))
    if getattr(sys, "frozen", False):
        here = os.path.dirname(sys.executable)
        found += [os.path.join(here, "site-packages"),
                  os.path.join(here, "_internal", "site-packages")]
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found += [os.path.join(here, "site-packages"), os.path.join(os.getcwd(), "site-packages")]
    return found


def load():
    """يستورد webview، ولو مش على المسار يجرّب مجلد site-packages المرفق.

    بيرجّع (الموديول أو None، سبب الفشل بالتفصيل، المسارات اللي جرّبها).
    """
    if STATE.get("module") is not None:
        return STATE["module"], STATE.get("reason", ""), STATE.get("tried", [])
    import importlib
    tried, reason = [], ""
    for path in _paths():
        if path and path not in sys.path and os.path.isdir(path):
            sys.path.insert(0, path)
            tried.append(path)
        try:
            module = importlib.import_module("webview")
            STATE["module"], STATE["reason"], STATE["tried"] = module, "", tried
            return module, "", tried
        except Exception as error:  # pragma: no cover - يعتمد على الجهاز
            reason = f"{error.__class__.__name__}: {error}"
    STATE["reason"], STATE["tried"] = reason, tried
    return None, reason, tried


def reason():
    """سبب عدم توفر المحرك، بالحرف — بيتعرض في شاشة المتصفح."""
    _, why, tried = load()
    if not why:
        return ""
    extra = (" | جرّبت المسارات: " + "، ".join(tried)) if tried else ""
    return why + extra


def available():
    """هل pywebview متاح على الجهاز ده؟"""
    module, why, _ = load()
    if module is None:
        STATE["error"] = why
        return False
    return True


def engine_name():
    if not available():
        return "مش متاح"
    return "WebView2" if sys.platform.startswith("win") else "WebKit"


# نطاقات بترفض تسجيل الدخول جوه WebView2 المدمج (Google بتقول disallowed_useragent)
EXTERNAL_HOSTS = ("accounts.google.com", "aistudio.google.com", "console.cloud.google.com",
                  "openai.com", "console.anthropic.com", "groq.com", "openrouter.ai",
                  "huggingface.co")


def needs_external(url):
    """هل الصفحة دي لازم تتفتح في متصفح عادي بدل الداخلي؟"""
    host = (urlparse(url).netloc or "").lower()
    return any(host == item or host.endswith("." + item) for item in EXTERNAL_HOSTS)


def open_smart(url, title="المتصفح"):
    """يفتح الرابط: داخلي لو ينفع، ومتصفح النظام لو النطاق بيرفض المدمج.

    بيرجّع "external" أو "internal" أو "failed".
    """
    if needs_external(url):
        try:
            webbrowser.open(url)
            log("open external: " + url)
            return "external"
        except Exception:  # noqa: BLE001 - لو المتصفح مش متاح نكمّل داخلي
            log("external browser failed: " + url)
    try:
        open_window(url, title)
        return "internal"
    except Exception:  # noqa: BLE001 - السبب بيتسجل في report_text
        return "failed"


def is_open():
    return STATE.get("window") is not None


def open_window(url, title="المتصفح"):
    """يفتح نافذة WebView2 (أو يعيد استخدام المفتوحة) ويحمّل الرابط."""
    try:
        return _open_window(url, title)
    except Exception as error:  # noqa: BLE001 - بنسجّل السبب بالحرف
        STATE["error"] = "%s: %s" % (type(error).__name__, error)
        log("open_window failed")
        raise


def _open_window(url, title="المتصفح"):
    webview, why, _ = load()
    if webview is None:
        raise WindowError("محرك المتصفح مش متاح: " + (why or "webview مش موجود"))

    with LOCK:
        window = STATE.get("window")
        if window is not None:
            try:
                window.load_url(url)
                return window
            except Exception:
                STATE["window"] = None
        if sys.platform.startswith("win"):
            # WebView2 بيقرا الإعدادات دي من البيئة: بلا GPU (شاشة بيضاء على
            # كروت قديمة) وبروفايل في AppData (صلاحيات الكتابة مضمونة).
            profile = os.path.join(_data_folder(), "webview2")
            try:
                os.makedirs(profile, exist_ok=True)
            except OSError:
                profile = ""
            args = "--disable-gpu --disable-software-rasterizer"
            if profile:
                args += ' --user-data-dir="%s"' % profile
            os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = args
            os.environ.setdefault("WEBVIEW2_USER_DATA_FOLDER", profile)
        window = webview.create_window(title, url, width=1100, height=800,
                                       text_select=True)
        STATE["window"] = window
        if not STATE["started"]:
            STATE["started"] = True
            STATE["error"] = ""
            gui = "edgechromium" if sys.platform.startswith("win") else None
            STATE["gui"] = gui or ""
            kwargs = {"gui": gui} if gui else {}

            def run():
                # WinForms/WebView2 محتاجين STA؛ خيط بايثون بيبدأ MTA فالنافذة
                # بتطلع بيضاء أو ما بتفتحش. CoInitializeEx(0x2) بيحوّله لـSTA.
                if sys.platform.startswith("win"):
                    try:
                        ctypes.windll.ole32.CoInitializeEx(None, 0x2)
                    except Exception:
                        pass
                try:
                    webview.start(**kwargs)
                except TypeError:  # نسخة pywebview أقدم من storage_path
                    webview.start(**({"gui": kwargs["gui"]} if kwargs.get("gui") else {}))
                except BaseException as error:
                    STATE["error"] = str(error) or error.__class__.__name__
                finally:
                    STATE["window"] = None
                    STATE["started"] = False

            threading.Thread(target=run, daemon=True).start()
            # لو الحلقة فشلت (مثلاً مش على الخيط الرئيسي) بتفشل فورًا — نستنى ثانية ونتأكد
            for _ in range(10):
                time.sleep(0.1)
                if STATE["error"]:
                    break
            if STATE["error"]:
                STATE["window"] = None
                raise WindowError(STATE["error"])
        return window


def close_window():
    window = STATE.get("window")
    STATE["window"] = None
    if window is not None:
        try:
            window.destroy()
        except Exception:
            pass


def evaluate(script):
    """ينفّذ JavaScript في الصفحة الحالية ويرجّع النتيجة مباشرة."""
    window = STATE.get("window")
    if window is None:
        raise WindowError("نافذة المتصفح مش مفتوحة")
    try:
        return window.evaluate_js(script)
    except Exception as error:
        raise WindowError(str(error))


def read_page(limit=browser_page.LIMIT):
    """يرجّع {title, url, text, links, fields} من الصفحة الحالية."""
    result = evaluate(browser_page.read_expr(limit))
    if not isinstance(result, dict):
        raise WindowError("الصفحة رجعت قراءة غير مفهومة")
    return result


def fill_field(index, value):
    result = evaluate(browser_page.fill_script(index, value))
    return str(result or "") == "filled"


def click_text(text):
    result = evaluate(browser_page.click_script(text))
    return str(result or "") == "clicked"


def current_url():
    try:
        return evaluate("location.href")
    except WindowError:
        return ""


# ---------- تشخيص شامل: ليه المتصفح مش شغال على جهاز المستخدم ----------
WEBVIEW2_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
RUNTIME_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
NO_RUNTIME = ("WebView2 Runtime مش متسطّب على ويندوز. نزّله من الرابط الرسمي "
              "(تثبيت ٢ ميجا، وبعدها اقفل التطبيق وافتحه تاني).")


def webview2_version():
    """نسخة WebView2 Runtime من الريجستري أو من مجلد التثبيت، '' يعني مش موجود."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        import winreg
    except ImportError:
        winreg = None
    if winreg is not None:
        places = [(winreg.HKEY_LOCAL_MACHINE,
                   r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\\" + WEBVIEW2_GUID),
                  (winreg.HKEY_LOCAL_MACHINE,
                   r"SOFTWARE\Microsoft\EdgeUpdate\Clients\\" + WEBVIEW2_GUID),
                  (winreg.HKEY_CURRENT_USER,
                   r"Software\Microsoft\EdgeUpdate\Clients\\" + WEBVIEW2_GUID)]
        for root, path in places:
            try:
                with winreg.OpenKey(root, path) as key:
                    value, _ = winreg.QueryValueEx(key, "pv")
                if value:
                    return str(value)
            except OSError:
                continue
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if not base:
            continue
        folder = os.path.join(base, "Microsoft", "EdgeWebView", "Application")
        try:
            found = sorted(os.listdir(folder))
        except OSError:
            continue
        for version in reversed(found):
            if os.path.exists(os.path.join(folder, version, "msedgewebview2.exe")):
                return version
    return ""


def pythonnet_ready():
    """pythonnet (clr) هو اللي pywebview بيستخدمه على ويندوز."""
    try:
        import clr  # noqa: F401
        return True
    except Exception:
        return False


def diagnose():
    """قاموس بالفحوصات: كل احتمال ليه قيمة واضحة، بيتكتب في browser.log."""
    module, why, tried = load()
    runtime = webview2_version()
    return {"platform": sys.platform, "pywebview": module is not None,
            "pywebview_error": why, "tried": tried,
            "pythonnet": pythonnet_ready(), "webview2": runtime,
            "window": STATE.get("window") is not None, "last_error": STATE.get("error") or "",
            "frozen": bool(getattr(sys, "frozen", False)), "exe": sys.executable}


def problem():
    """(عنوان المشكلة، الحل المقترح) — جاهزين للعرض في شاشة المتصفح."""
    found = diagnose()
    if not found["pywebview"]:
        return ("حزمة المتصفح الداخلي مش موجودة في النسخة",
                "النسخة دي مش متسطّب فيها pywebview/pythonnet. حدّث التطبيق من لينك "
                "الإصدار، أو افتح الصفحة في متصفح النظام.")
    if sys.platform.startswith("win") and not found["webview2"]:
        return ("WebView2 Runtime مش متسطّب", NO_RUNTIME)
    if sys.platform.startswith("win") and not found["pythonnet"]:
        return ("pythonnet مش متحمّل", "شغّل التطبيق تاني بعد التحديث؛ ولو استمر "
                "افتح الصفحة في متصفح النظام.")
    if found["last_error"]:
        return ("المحرك موجود بس النافذة فشلت", found["last_error"][:300])
    return ("المحرك جاهز", "افتح المتصفح، ولو النافذة طلعت بيضاء حدّث WebView2.")


def log(note=""):
    """يكتب تقرير الفحص في %APPDATA%\\SocialCounter\\browser.log — من غير أسرار."""
    found = diagnose()
    target = os.path.join(_data_folder(), "browser.log")
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(
                "%s %s pywebview=%s webview2=%s pythonnet=%s window=%s frozen=%s\n"
                "  error=%s\n  tried=%s\n  exe=%s\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), note or "-",
                    "ok" if found["pywebview"] else "fail", found["webview2"] or "none",
                    "ok" if found["pythonnet"] else "fail", found["window"],
                    found["frozen"], (found["pywebview_error"] or found["last_error"] or "-")[:400],
                    "، ".join(found["tried"]) or "-", found["exe"]))
        return target
    except OSError:
        return ""


def report_text():
    """تقرير جاهز للنسخ: إيه الناقص بالحرف + آخر سطور من السجل."""
    found = diagnose()
    head, fix = problem()
    lines = [
        "تقرير مشكلة المتصفح الداخلي — Social Counter",
        "المشكلة: " + head,
        "الحل المقترح: " + fix,
        "pywebview: " + ("موجود" if found["pywebview"] else "مش موجود")
        + (" — " + found["pywebview_error"][:300] if found["pywebview_error"] else ""),
        "pythonnet: " + ("موجود" if found["pythonnet"] else "مش موجود"),
        "WebView2: " + (found["webview2"] or "مش متسطّب"),
        "آخر خطأ: " + (found["last_error"] or "مفيش"),
        "النافذة: " + ("مفتوحة" if found["window"] else "مقفولة"),
        "منصة: " + found["platform"] + " · frozen=" + str(found["frozen"]),
        "مسارات جرّبها: " + ("، ".join(found["tried"]) or "مفيش"),
        "exe: " + found["exe"],
    ]
    tail = log_tail(12)
    if tail:
        lines += ["", "آخر سطور browser.log:", tail]
    return "\n".join(lines)


def log_path():
    return os.path.join(_data_folder(), "browser.log")


def log_tail(count=12):
    try:
        with open(log_path(), encoding="utf-8", errors="replace") as handle:
            rows = handle.readlines()
        return "".join(rows[-count:]).strip()
    except OSError:
        return ""


def _data_folder():
    """مجلد بيانات التطبيق — نفس مسار مفاتيح الذكاء (providers.store)."""
    try:
        from providers.store import folder
        return folder()
    except Exception:
        base = os.environ.get("APPDATA") if sys.platform.startswith("win") else ""
        return os.path.join(base or os.path.expanduser("~"), "SocialCounter")


def install_runtime(progress=lambda text: ""):
    """ينزّل WebView2 Evergreen Bootstrapper ويشغّله صامت — بلا أي خطوة من المستخدم.

    بيرجع (نجح؟، رسالة عربية للعرض).
    """
    if not sys.platform.startswith("win"):
        return False, "التثبيت التلقائي لمحرك المتصفح على ويندوز فقط"
    if webview2_version():
        return True, "WebView2 موجود بالفعل (نسخة %s)" % webview2_version()
    import subprocess
    target = os.path.join(_data_folder(), "MicrosoftEdgeWebview2Setup.exe")
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
    except OSError:
        pass
    progress("بنزّل محرك المتصفح...")
    try:
        import httpx
        with httpx.stream("GET", RUNTIME_URL, follow_redirects=True, timeout=180) as answer:
            answer.raise_for_status()
            with open(target, "wb") as handle:
                for chunk in answer.iter_bytes():
                    handle.write(chunk)
    except Exception as error:  # الشبكة أو الكتابة
        return False, "تعذر تنزيل محرك المتصفح: %s" % error
    progress("بثبّت المحرك...")
    try:
        done = subprocess.run([target, "/silent", "/install"], timeout=300,
                              capture_output=True)
    except (OSError, subprocess.SubprocessError) as error:
        return False, "تعذر تشغيل مثبّت المحرك: %s" % error
    version = webview2_version()
    if version:
        return True, "اتسطّب WebView2 (نسخة %s). اقفل التطبيق وافتحه تاني." % version
    return False, ("المثبّت خلص (كود %s) بس WebView2 لسه مش ظاهر — شغّل التطبيق "
                   "كمسؤول مرة واحدة أو نزّله من الرابط." % done.returncode)
