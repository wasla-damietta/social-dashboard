"""نافذة متصفح حقيقية (pywebview + WebView2 على ويندوز) بيتحكم فيها التطبيق.

بدل الـWebView المدمج في Flet اللي بيرندر صفحة بيضا على ويندوز، بنفتح نافذة
WebView2 حقيقية، والمساعد بيقرا الصفحة ويتصرف فيها عن طريق evaluate_js —
مسار مباشر بيرجع القيمة نفسها، مش حيلة كونسول.
"""
import os
import sys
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


def is_open():
    return STATE.get("window") is not None


def open_window(url, title="المتصفح"):
    """يفتح نافذة WebView2 (أو يعيد استخدام المفتوحة) ويحمّل الرابط."""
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
                try:
                    webview.start(**kwargs)
                except BaseException as error:  # الحلقة لازم تشتغل في الخيط الرئيسي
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
