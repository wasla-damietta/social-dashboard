"""اختبار مسار عربي: عامل التحديث لازم ينسخ الملفات لمجلد فيه حروف عربية."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def run():
    base = tempfile.mkdtemp(prefix="اختبار-تحديث-")
    try:
        target = os.path.join(base, "برنامج سوشيال كاونتر", "المجلد الرئيسي")
        source = os.path.join(base, "ملفات جديدة", "المحتوى")
        os.makedirs(os.path.join(source, "data"), exist_ok=True)
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(source, "data", "ملف عربي.txt"), "w", encoding="utf-8") as f:
            f.write("نسخة جديدة ✓")
        exe = os.path.join(target, "تشغيل.exe")
        # pid غير موجود = العامل بيكمّل على طول
        result = subprocess.run(
            [sys.executable, os.path.join(HERE, "update_worker.py"), "999999", source,
             target, exe], capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        copied = os.path.join(target, "data", "ملف عربي.txt")
        assert os.path.exists(copied), "الملف ماوصلش للمسار العربي"
        with open(copied, encoding="utf-8") as handle:
            assert handle.read() == "نسخة جديدة ✓"
        assert not os.path.exists(source), "المجلد المؤقت ماتشالش"
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("path encoding ok")


if __name__ == "__main__":
    run()
