"""اختبار حارس الحزمة: يمسك .git والتوكنات، ويعدّي الحزمة النضيفة."""
import os
import tempfile
import zipfile

import build_guard


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, text in files.items():
            bundle.writestr(name, text)


def run():
    work = tempfile.mkdtemp(prefix="guard-")
    clean = os.path.join(work, "clean.zip")
    dirty = os.path.join(work, "dirty.zip")
    token = os.path.join(work, "token.zip")
    make_zip(clean, {"main.py": "print('ok')\n", "data/readme.txt": "نسخة نضيفة"})
    make_zip(dirty, {"main.py": "x = 1\n", ".git/config": "[core]\n"})
    make_zip(token, {"settings.py": 'KEY = "ghs_' + "a" * 36 + '"\n'})
    assert build_guard.check_zip(clean) == [], build_guard.check_zip(clean)
    assert any(".git" in item for item in build_guard.check_zip(dirty))
    assert any("توكن" in item for item in build_guard.check_zip(token))
    assert build_guard.main(["build_guard.py", clean]) == 0
    assert build_guard.main(["build_guard.py", dirty]) == 1
    print("build guard ok")


if __name__ == "__main__":
    run()
