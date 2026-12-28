"""دليل الربط من جوه التطبيق: نفس البيانات اللي في providers/linking_guide.py."""
import os

import app_log
from providers import linking_guide, store


def listing(_payload=None):
    rows = linking_guide.rows()
    return {"ok": True, "count": len(rows), "rows": rows,
            "marks": {"✓": "اتفحص وردّ محتوى", "⚠": "الصفحة موجودة بس بترفض الفحص الآلي",
                      "?": "محتاج تأكيد", "بدون رابط": "بدون رابط"}}


def export(_payload=None):
    body = linking_guide.markdown()
    folder = os.path.join(store.workspace_folder(), "exports")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "linking-guide.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    app_log.log("linking.export", bytes=len(body))
    return {"ok": True, "path": path, "bytes": len(body), "rows": len(linking_guide.rows())}
