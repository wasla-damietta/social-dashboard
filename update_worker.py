"""عامل التحديث: ينتظر إغلاق التطبيق، ينسخ الملفات الجديدة، يفتح النسخة الجديدة.

بيتشاف من غير cmd ومن غير ملفات bat — كل المسارات بتمر كوسائط (Unicode)،
فمسار فيه عربي أو مسافات بيشتغل زي أي مسار تاني.
"""
import os
import shutil
import subprocess
import sys
import time


def alive(pid):
    """هل العملية صاحبة الـpid لسه شغالة؟ (ويندوز: tasklist، غير كده: os.kill)"""
    if os.name == "nt":
        try:
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid],
                                 capture_output=True, text=True, timeout=15,
                                 encoding="oem", errors="replace")
            return str(pid) in (out.stdout or "")
        except (OSError, subprocess.SubprocessError):
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main(argv):
    if len(argv) < 5:
        return 2
    pid, source, target, exe_path = int(argv[1]), argv[2], argv[3], argv[4]
    deadline = time.time() + 180
    while alive(pid) and time.time() < deadline:
        time.sleep(1)
    if os.path.isdir(source):
        shutil.copytree(source, target, dirs_exist_ok=True)
    try:
        subprocess.Popen([exe_path], cwd=target, close_fds=True)
    except OSError:
        pass
    shutil.rmtree(os.path.dirname(source), ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
