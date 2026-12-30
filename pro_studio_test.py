"""اختبارات الاستوديو الاحترافي ومرفقات الشات."""
import base64
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "electron", "sidecar"))
sys.path.insert(0, os.path.dirname(__file__))

import types
if "httpx" not in sys.modules:
    _h = types.ModuleType("httpx")
    _h.HTTPError = type("HTTPError", (Exception,), {})
    sys.modules["httpx"] = _h
from providers import store  # noqa: E402
import pro_studio_api as studio  # noqa: E402

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 600).decode()
failures = []


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        failures.append(name)


with tempfile.TemporaryDirectory() as tmp:
    store.workspace_folder = lambda: tmp  # مساحة معزولة مؤقتة للاختبار
    result = studio.import_file({
        "name": "صورة.png", "dataUrl": "data:image/png;base64," + PNG,
        "page": "أوكسجين", "project": "برعوم", "source": "studio"})
    check("import image", result["ok"] and result["item"]["kind"] == "image")
    check("stored inside workspace", result["item"]["path"].startswith(tmp))
    dup = studio.import_file({"name": "نسخة.png", "dataUrl": "data:image/png;base64," + PNG})
    check("dedupe by hash", dup["ok"] and dup["duplicate"])
    check("reject exe", not studio.import_file(
        {"name": "x.exe", "dataUrl": "data:application/octet-stream;base64," + PNG})["ok"])
    check("reject mime mismatch", not studio.import_file(
        {"name": "x.png", "dataUrl": "data:text/html;base64," + PNG})["ok"])
    check("reject traversal name ext", not studio.import_file(
        {"name": "../../evil.sh", "dataUrl": "data:text/plain;base64," + PNG})["ok"])
    doc = studio.import_file({
        "name": "ملاحظات.txt", "source": "chat",
        "dataUrl": "data:text/plain;base64," + base64.b64encode("هرمون التجذير IBA".encode()).decode()})
    check("import chat doc", doc["ok"] and doc["item"]["source"] == "chat")
    items, context = studio.attachment_context([doc["item"]["id"], "missing"])
    check("attachment context excerpt", len(items) == 1 and "IBA" in context)
    listing = studio.listing({"kind": "image"})
    check("list filter", listing["count"] == 1 and listing["pages"] == ["أوكسجين"])
    updated = studio.update({"id": result["item"]["id"], "aiGenerated": True, "aiLabel": False,
                             "trimStart": 1.5})
    check("update flags", updated["ok"] and updated["item"]["aiGenerated"])
    check("presets", any(p["width"] == 1080 and p["height"] == 1920
                         for p in studio.presets()["presets"]))
    deleted = studio.delete({"id": doc["item"]["id"]})
    check("delete removes file", deleted["ok"] and not os.path.exists(doc["item"]["path"]))

    logo = studio.save_logo({"page": "أوكسجين", "text": "أوكسجين", "position": "top-right",
                             "size": 64, "opacity": 0.8, "font": "Cairo"})
    check("save logo", logo["ok"] and logo["logo"]["text"] == "أوكسجين")
    check("logo in listing", studio.listing()["logos"]["أوكسجين"]["position"] == "top-right")
    check("font library", any(f["id"] == "Cairo" for f in studio.presets()["fonts"]))
    check("reject bad position", not studio.save_logo({"position": "middle"})["ok"])
print("FAILURES:", failures)
sys.exit(1 if failures else 0)
