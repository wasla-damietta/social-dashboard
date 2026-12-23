"""اختبار ذهاب وعودة للنسخة الاحتياطية: بروفايل فيه بيانات → نسخة → بروفايل نضيف → استعادة."""
import json
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

SECRET = "sk-live-SECRETTOKEN1234567890abcdef"
MEDIA_BYTES = b"\x89PNG\r\n\x1a\n" + b"demo-image-bytes" * 40


def profile(home):
    os.environ["HOME"] = home
    os.environ.pop("APPDATA", None)
    for name in [m for m in list(sys.modules) if m.startswith("providers")]:
        del sys.modules[name]
    from providers import store, backup
    return store, backup


def main():
    base = tempfile.mkdtemp(prefix="sc-backup-")
    a, b = os.path.join(base, "profile-a"), os.path.join(base, "profile-b")
    os.makedirs(a)
    os.makedirs(b)

    # ---------- بروفايل أ: بيانات تجريبية ----------
    store, backup = profile(a)
    from secure import seal_all
    media_file = os.path.join(store.media_folder(), "ai-demo.png")
    with open(media_file, "wb") as handle:
        handle.write(MEDIA_BYTES)
    store.add_media({"kind": "image", "path": media_file, "prompt": "صورة تجريبية",
                     "platform": "فيسبوك", "created_at": "2026-12-23 20:00"})
    video_file = os.path.join(store.media_folder(), "cam-demo.mp4")
    with open(video_file, "wb") as handle:
        handle.write(b"demo-video-bytes" * 20)
    store.add_media({"kind": "video", "path": video_file, "prompt": "فيديو تجريبي",
                     "created_at": "2026-12-23 20:05"})
    accounts = {
        "facebook:محمد": {"username": "mohamed", "name": "محمد", "token": SECRET,
                          "key": SECRET, "profile": "محمد"},
        "instagram:2": {"username": "m.el", "name": "حساب تاني", "password": SECRET},
    }
    posts = [{"title": "بوست تجريبي", "text": "نص البوست", "status": "منشور",
              "media": media_file}]
    store.save_snapshot({"accounts": seal_all(accounts),
                         "stats": {"facebook:محمد": {"followers": 1200}},
                         "history": {"facebook:محمد": {"2026-12-23": 1200}},
                         "posts": posts})
    assert store.load_media() and len(store.load_media()) == 2

    path, relink, missing = backup.create(settings={"layout": "classic", "ai_order": ["a"]})
    print("backup:", os.path.basename(path), os.path.getsize(path), "bytes")
    print("relink:", relink, "| missing:", missing)

    # ---------- فحص الملف نفسه: مفيش أسرار ولا توكنز ----------
    with open(path, "rb") as handle:
        raw = handle.read()
    assert SECRET.encode() not in raw, "التوكن اتسرب جوه النسخة!"
    assert b"dpapi1:" not in raw and b"plain:" not in raw, "قيمة مشفّرة اتسربت"
    with zipfile.ZipFile(path) as bundle:
        names = bundle.namelist()
        meta = json.loads(bundle.read("backup.json").decode("utf-8"))
        assert meta["snapshot"]["accounts"]["facebook:محمد"].get("relink") is True
        assert "token" not in meta["snapshot"]["accounts"]["facebook:محمد"]
        assert "password" not in meta["snapshot"]["accounts"]["instagram:2"]
        assert meta["snapshot"]["accounts"]["facebook:محمد"]["username"] == "mohamed"
        assert len([n for n in names if n.startswith("media/")]) == 2, names
    print("zip ok:", names)

    # ---------- بروفايل ب: نضيف تماماً ----------
    store_b, backup_b = profile(b)
    assert not store_b.load_media() and not store_b.load_snapshot()
    report = backup_b.restore(path)
    print("restore report:", json.dumps(report, ensure_ascii=False))

    items = store_b.load_media()
    assert len(items) == 2, items
    for item in items:
        assert os.path.isfile(item["path"]), item
        assert os.path.dirname(item["path"]) == store_b.media_folder()
    image = [i for i in items if i["kind"] == "image"][0]
    with open(image["path"], "rb") as handle:
        assert handle.read() == MEDIA_BYTES, "ملف الصورة مش مطابق"
    video = [i for i in items if i["kind"] == "video"][0]
    assert os.path.getsize(video["path"]) == len(b"demo-video-bytes" * 20)

    snap = store_b.load_snapshot()
    assert snap["posts"] and snap["posts"][0]["title"] == "بوست تجريبي"
    assert snap["stats"]["facebook:محمد"]["followers"] == 1200
    assert snap["accounts"]["facebook:محمد"].get("relink") is True
    assert not any(store_b.unprotect(v) == SECRET for v in
                   json.dumps(snap, ensure_ascii=False).split('"') if v)
    assert report["media"] == 2 and set(report["relink"]) == {"محمد", "حساب تاني"}

    # ---------- استعادة فوق نفس البروفايل مرتين: مايكررش الملفات ----------
    report2 = backup_b.restore(path)
    assert report2["media"] == 2
    assert len(store_b.load_media()) == 2

    # ---------- نسخة فيها ملف ميديا ضايع: بتقول عليه ----------
    store_b.save_media([{"id": "m1", "kind": "image", "path": os.path.join(
        store_b.media_folder(), "missing.png")}])
    path2, _, missing2 = backup_b.create()
    assert missing2 and "missing.png" in missing2[0], missing2
    print("missing reported:", missing2)

    print("backup round-trip ok")
    shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
