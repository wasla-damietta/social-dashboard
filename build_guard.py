"""حارس الحزمة: يرفض أي نسخة فيها .git أو أي سلسلة تشبه توكن.

بيتشاف في الـ workflow بعد البناء وقبل النشر، وينفع يتشغّل محلياً:
    python build_guard.py مسار/app.zip
"""
import io
import re
import sys
import zipfile

TOKEN_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"ghs_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
]
TEXT_EXT = (".py", ".json", ".txt", ".md", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".js")
SECRET_FILES = (".env", ".git", ".pem", ".key", ".pfx", "id_rsa")


def check_zip(path):
    """(مشاكل) — قائمة نصية، فاضية معناها الحزمة نضيفة."""
    problems = []
    with zipfile.ZipFile(path) as bundle:
        names = bundle.namelist()
        for name in names:
            if name.startswith(".git/") or "/.git/" in name:
                problems.append(".git في الحزمة: " + name)
            base = name.rsplit("/", 1)[-1]
            if base in SECRET_FILES or base.endswith((".pem", ".key", ".pfx")):
                problems.append("ملف مفتاح/سر في الحزمة: " + name)
        for name in names:
            if not name.endswith(TEXT_EXT):
                continue
            try:
                text = bundle.read(name).decode("utf-8", "ignore")
            except (OSError, zipfile.BadZipFile):
                continue
            for pattern in TOKEN_PATTERNS:
                found = pattern.search(text)
                if found:
                    problems.append("سلسلة تشبه توكن في %s (بادئة %s)" % (name, found.group()[:4]))
                    break
    return problems


def check_outer(path):
    """الحزمة الخارجية نفسها: ممنوع .git وملفات المفاتيح."""
    problems = []
    with zipfile.ZipFile(path) as bundle:
        for name in bundle.namelist():
            if name.startswith(".git/") or "/.git/" in name:
                problems.append(".git في الحزمة الخارجية: " + name)
            if name.rsplit("/", 1)[-1] in SECRET_FILES:
                problems.append("ملف سر في الحزمة الخارجية: " + name)
    return problems


def main(argv):
    if len(argv) < 2:
        print("الاستخدام: python build_guard.py app.zip [الخارجية.zip]")
        return 2
    problems = check_zip(argv[1])
    if len(argv) > 2:
        problems += check_outer(argv[2])
    for problem in problems[:20]:
        print("✗ " + problem)
    if problems:
        print("فشل: الحزمة فيها %d مشكلة — مش هتتنشر" % len(problems))
        return 1
    print("الحزمة نضيفة: مفيش .git ولا مفاتيح ولا سلاسل تشبه توكن")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
