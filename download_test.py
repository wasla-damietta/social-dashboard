"""اختبار تنزيل الأداة جوه التطبيق: طلب حقيقي + البادج بيتحول لـ«جاهزة»."""
import os
import sys

sys.path.insert(0, ".")

import flet as ft

import panels
from providers import store

notes = []


class FakePage:
    def run_thread(self, work):
        work()

    def update(self):
        pass


panels.build({
    "state": {}, "render": lambda: None, "notify": notes.append, "page": FakePage(),
    "store": store, "box": lambda c: ft.Container(c),
    "MUTED": "#9AA6D8", "CARD": "#111A4A", "GREEN": "#22E58A", "CYAN": "#19D3FF",
    "BLUE": "#0A6CFF", "PURPLE": "#8B2CF5", "LINE": "#26347A", "BG": "#070B2A",
})

import json as _json
import shutil

name = "clipcheck"
# نضّف أي تثبيت قديم من تجربة سابقة عشان الاختبار يبقى قابل للتكرار
old = panels.tools_installed().get(name)
if old:
    shutil.rmtree(old, ignore_errors=True)
    index_path = os.path.join(store.folder(), "tools_installed.json")
    with open(index_path, encoding="utf-8") as handle:
        data = _json.load(handle)
    data.pop(name, None)
    with open(index_path, "w", encoding="utf-8") as handle:
        _json.dump(data, handle, ensure_ascii=False)

before = panels.tools_installed()
assert name not in before, before
panels.tool_install(name)
after = panels.tools_installed()
assert name in after, (after, notes)
target = after[name]
files = []
for folder, _dirs, names in os.walk(target):
    files += [os.path.join(folder, n) for n in names]
assert files, "المجلد فاضي — التنزيل مافيش"
total = sum(os.path.getsize(f) for f in files)
print("downloaded", len(files), "files", total // 1024, "KB ->", target)
print("notes:", notes)
print("download test ok")
