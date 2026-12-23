"""تحديث نسخة الكمبيوتر: تنزيل الـzip، تجهيز سكربت الاستبدال، وتشغيله بعد الإغلاق."""
import os
import subprocess
import tempfile
import zipfile

import httpx


def app_folder():
    """مجلد تشغيل التطبيق على ويندوز (مجلد ملف exe الجاري)."""
    import ctypes
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, 1024)
    return buffer.value

def find_payload(root, exe_name):
    """المجلد داخل الأرشيف الذي يحوي ملف التشغيل."""
    for folder, _, files in os.walk(root):
        if any(f.lower() == exe_name.lower() for f in files):
            return folder
    return None

def update_script(source, target, exe_path, pid):
    return ("@echo off\r\n"
            f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
            "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
            f"robocopy \"{source}\" \"{target}\" /E /IS /IT /R:3 /W:1 >NUL\r\n"
            f"start \"\" \"{exe_path}\"\r\n"
            f"rmdir /S /Q \"{os.path.dirname(source)}\" 2>NUL\r\n")

def install_desktop_update(url, progress=lambda text: None):
    """ينزّل الإصدار ويجهّز نص الاستبدال ويشغّله؛ يعيد True عند البدء."""
    exe_path = app_folder()
    target = os.path.dirname(exe_path)
    probe = os.path.join(target, ".write-test")
    try:
        with open(probe, "w") as handle:
            handle.write("x")
        os.remove(probe)
    except OSError:
        raise ValueError("لا توجد صلاحية للكتابة في مجلد التطبيق، انقله إلى مجلد عادي")
    work = tempfile.mkdtemp(prefix="socialcounter-")
    archive = os.path.join(work, "update.zip")
    progress("جاري التنزيل...")
    try:
        with httpx.stream("GET", url, timeout=120, follow_redirects=True) as response:
            if response.status_code != 200:
                raise ValueError("تعذر تنزيل التحديث")
            with open(archive, "wb") as out:
                for chunk in response.iter_bytes():
                    out.write(chunk)
    except httpx.HTTPError:
        raise ValueError("تعذر تنزيل التحديث")
    progress("جاري التجهيز...")
    extracted = os.path.join(work, "files")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extracted)
    source = find_payload(extracted, os.path.basename(exe_path))
    if not source:
        raise ValueError("ملف التحديث غير مناسب")
    script = os.path.join(work, "update.bat")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(update_script(source, target, exe_path, os.getpid()))
    subprocess.Popen(["cmd", "/c", script], creationflags=0x00000008 | 0x00000200,
                     close_fds=True)
    return True
