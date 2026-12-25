"""مساعد النشر: طابور منشورات الصفحة، نشر فوري أو مجدول، أول كومنت، سجل، وإعادة محاولة آمنة.

كل النداءات على Graph API بتوكن الصفحة اللي في «بيانات المنصة» (مشفّر على الجهاز).
مفيش توليد محتوى هنا: المنشور بييجي من المستخدم (نص/صورة/كابشن).
"""
import hashlib
import os
import struct
import time

import httpx

import app_log
import secure
from providers import store

GRAPH = "https://graph.facebook.com/v21.0"
MIN_LEAD = 10 * 60          # ميتا: أقل مدة للجدولة ١٠ دقايق
MAX_LEAD = 75 * 24 * 3600   # وأقصى مدة ٧٥ يوم


def _snapshot():
    data = store.load_snapshot()
    return data if isinstance(data, dict) else {}


def _save(data):
    store.save_snapshot(data)


def _posts(data):
    rows = data.get("assistant_posts")
    return rows if isinstance(rows, list) else []


def _creds():
    """توكن فيسبوك والـPage ID من **نفس مخزن الحسابات** اللي العدّاد بيقرأ منه،
    وبعدها بس من «بيانات المنصة» لو مفيش حساب فيسبوك مربوط. مصدر واحد للتوكن."""
    data = _snapshot()
    accounts = secure.open_all(data.get("accounts") or {})
    for key, creds in (accounts or {}).items():
        if (key or "").split("#")[0].strip().lower() != "facebook":
            continue
        creds = creds or {}
        token = (creds.get("token") or creds.get("key") or "").strip()
        if token:
            return {"token": token,
                    "page": (creds.get("page") or creds.get("page_id") or "").strip(),
                    "source": "accounts"}
    saved = secure.open_account((data.get("publishers") or {}).get("facebook") or {})
    return {"token": (saved.get("token") or "").strip(),
            "page": (saved.get("page") or "").strip(), "source": "publishers"}


def token_info(_payload=None):
    """حالة توكن فيسبوك: من فين، ومعاه صلاحيات النشر ولا لأ."""
    creds = _creds()
    if not creds["token"]:
        return {"ok": False, "source": creds["source"],
                "message": "مفيش توكن فيسبوك محفوظ — اربط حساب فيسبوك من «الحسابات والمنصات»."}
    out = {"ok": True, "source": creds["source"], "page": creds["page"]}
    try:
        response = httpx.get(GRAPH + "/me/permissions",
                             params={"access_token": creds["token"]}, timeout=20)
        body = response.json()
        granted = {row.get("permission") for row in (body.get("data") or [])
                   if row.get("status") == "granted"}
        out["permissions"] = sorted(granted)
        out["canPost"] = "pages_manage_posts" in granted
        out["canRead"] = "pages_read_engagement" in granted
    except Exception as error:  # noqa: BLE001
        out["error"] = str(error)[:160]
    try:
        page = httpx.get(GRAPH + "/me", params={"fields": "id,name",
                                                "access_token": creds["token"]}, timeout=20).json()
        out["pageName"] = page.get("name") or ""
        if not out.get("page") and page.get("id"):
            out["page"] = page.get("id")
    except Exception:  # noqa: BLE001
        pass
    return out


def _error(body, fallback="ميتا رفضت الطلب"):
    error = (body or {}).get("error") or {}
    code = error.get("code")
    hint = {
        190: "التوكن انتهى أو مش صالح — اعمل واحد جديد من بيانات المنصة",
        200: "الصلاحية ناقصة — التطبيق محتاج pages_manage_posts",
        10: "الصلاحية ناقصة أو التطبيق مش معتمد",
        100: "معرّف الصفحة أو حقل غلط",
        4: "وصلت حد الاستخدام — استنى شوية",
    }.get(code, "")
    message = error.get("message") or fallback
    return message + ((" · " + hint) if hint else "")


# ── توليد الوصف: أول مزوّد شغال عنده مفتاح من شاشة «المزوّدين» ──
CAPTION_SYSTEM = (
    "أنت كاتب محتوى مصري شغال على صفحات فيسبوك. بتكتب كابشن بالعامية المصرية "
    "من ٢ لـ٤ سطور، ودود ومباشر من غير مبالغة، وبعده ٥ لـ٨ هاشتاجات مناسبة. "
    "بترجّع الكابشن النهائي بس، من غير أي شرح ولا علامات اقتباس."
)


def _exif_tags(raw):
    """وسوم EXIF المفيدة من كتلة APP1 — من غير أي مكتبة خارجية."""
    out = {}
    try:
        if not raw.startswith(b"Exif\x00\x00"):
            return out
        tiff = raw[6:]
        if tiff[:2] == b"II":
            endian = "<"
        elif tiff[:2] == b"MM":
            endian = ">"
        else:
            return out
        offset = struct.unpack(endian + "I", tiff[4:8])[0]
        count = struct.unpack(endian + "H", tiff[offset:offset + 2])[0]
        pos = offset + 2
        wanted = {0x010F: "ماركة الكاميرا", 0x0110: "موديل الكاميرا",
                  0x0132: "تاريخ التصوير", 0x010E: "وصف مكتوب في الصورة",
                  0x0131: "البرنامج"}
        for _ in range(min(count, 64)):
            entry = tiff[pos:pos + 12]
            if len(entry) < 12:
                break
            tag, typ, num = struct.unpack(endian + "HHI", entry[:8])
            value_off = struct.unpack(endian + "I", entry[8:12])[0]
            if tag in wanted and typ == 2:
                text = entry[8:8 + num] if num <= 4 else tiff[value_off:value_off + num]
                text = text.split(b"\x00")[0].decode("utf-8", "ignore").strip()
                if text:
                    out[wanted[tag]] = text[:120]
            pos += 12
    except Exception:  # noqa: BLE001 - EXIF مش حرج
        pass
    return out


def _jpeg_info(fh):
    out = {}
    fh.seek(2)
    while True:
        marker = fh.read(2)
        if len(marker) < 2 or marker[0] != 0xFF:
            break
        code = marker[1]
        if code in (0xD8, 0xD9):
            continue
        length_bytes = fh.read(2)
        if len(length_bytes) < 2:
            break
        length = struct.unpack(">H", length_bytes)[0]
        if code == 0xE1:
            out.update(_exif_tags(fh.read(max(0, length - 2))))
            continue
        if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            data = fh.read(max(0, length - 2))
            if len(data) >= 5:
                height, width = struct.unpack(">HH", data[1:5])
                out["size"] = "%dx%d" % (width, height)
            continue
        fh.seek(max(0, length - 2), 1)
    return out


def _png_info(fh):
    out = {}
    try:
        fh.seek(16)
        data = fh.read(8)
        if len(data) == 8:
            width, height = struct.unpack(">II", data)
            out["size"] = "%dx%d" % (width, height)
    except Exception:  # noqa: BLE001
        pass
    return out


def media_context(path):
    """اسم الصورة ومقاسها وأي EXIF — سياق إضافي للمساعد."""
    out = {}
    if not path:
        return out
    try:
        if not os.path.isfile(path):
            return {"missing": True}
        out["filename"] = os.path.basename(path)
        out["bytes"] = os.path.getsize(path)
        out["modified"] = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path)))
        with open(path, "rb") as fh:
            head = fh.read(2)
            fh.seek(0)
            if head == b"\xff\xd8":
                out.update(_jpeg_info(fh))
            elif head == b"\x89P":
                out.update(_png_info(fh))
    except Exception:  # noqa: BLE001
        pass
    return out


def _picks():
    data = _snapshot()
    rows = data.get("model_picks") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in (rows or {}).items() if k and v}


def _with_timeout(work, seconds=30):
    """المزوّد ممكن يعلّق — منسيبش الواجهة مستنية للأبد."""
    import threading
    box = {}

    def run():
        try:
            box["value"] = work()
        except Exception as error:  # noqa: BLE001
            box["error"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise TimeoutError("المزوّد اتأخر في الرد (أكتر من %d ثانية)" % seconds)
    if "error" in box:
        raise box["error"]
    return box["value"]


def caption(payload):
    """كابشن مقترح للصورة — بأول مزوّد شغال عنده مفتاح."""
    payload = payload or {}
    media = (payload.get("media") or "").strip()
    hint = (payload.get("hint") or "").strip()
    context = media_context(media)
    lines = ["اكتب كابشن منشور لصفحة فيسبوك."]
    if context.get("filename"):
        lines.append("الصورة: " + str(context.get("filename")))
    if context.get("size"):
        lines.append("مقاس الصورة: " + str(context.get("size")))
    for key, value in (context.get("exif") or {}).items():
        lines.append("%s: %s" % (key, value))
    if hint:
        lines.append("ملاحظة من صاحب الصفحة (التزم بيها): " + hint[:400])
    lines.append("العامية المصرية، ٢-٤ سطور، وبعدهم ٥-٨ هاشتاجات.")
    try:
        from providers import PROVIDERS
        from providers.router import Router
        # ترتيب محمد: Gemini الافتراضي، وGPT (openai) احتياطي، والباقي بعده
        router = Router(PROVIDERS, store.load(), free_text=True, picks=_picks(),
                        preferred=["gemini", "openai"])
        result = _with_timeout(
            lambda: router.text(CAPTION_SYSTEM, [("user", "\n".join(lines))]), 30)
        text = (result.value or "").strip()
        if not text:
            raise RuntimeError("المزوّد رجّع رد فاضي")
        app_log.log("assistant.caption", provider=result.provider.name, chars=len(text))
        return {"ok": True, "caption": text, "provider": result.provider.name,
                "model": result.model, "context": context}
    except Exception as error:  # noqa: BLE001 - السبب بيرجع للواجهة بالحرف
        message = str(error) or type(error).__name__
        app_log.log("assistant.caption.error", error=message[:160])
        return {"ok": False, "needKey": True, "message": message}


def status(_payload=None):
    creds = _creds()
    data = _snapshot()
    rows = _posts(data)
    counts = {}
    for row in rows:
        counts[row.get("status") or "draft"] = counts.get(row.get("status") or "draft", 0) + 1
    return {"ok": True, "ready": bool(creds["token"] and creds["page"]),
            "page": creds["page"], "hasToken": bool(creds["token"]),
            "counts": counts, "count": len(rows)}


def preview(payload):
    """يبني معاينة المنشور قبل أي نشر — مفيش أي نداء لميتا هنا."""
    payload = payload or {}
    creds = _creds()
    page = (payload.get("page") or creds["page"] or "").strip()
    caption = (payload.get("caption") or "").strip()
    media = (payload.get("media") or "").strip()
    first_comment = (payload.get("firstComment") or "").strip()
    when = (payload.get("when") or "").strip()
    draft = bool(payload.get("draft"))   # مسودة من الشات: تتخزن قبل ربط فيسبوك
    problems = []
    if not draft and not creds["token"]:
        problems.append("مفيش توكن صفحة محفوظ — روح «بيانات المنصة» وحطه")
    if not draft and not page:
        problems.append("مفيش معرّف صفحة (Page ID)")
    if not caption and not media:
        problems.append("محتاج كابشن أو صورة على الأقل")
    if media and not (media.startswith("http") or os.path.isfile(media)):
        problems.append("مسار الصورة مش موجود على الجهاز")
    delay = 0
    if when:
        try:
            delay = int(float(when) - time.time())
        except (TypeError, ValueError):
            problems.append("وقت الجدولة مش مفهوم")
    return {"ok": not problems, "problems": problems, "page": page,
            "caption": caption, "media": media, "firstComment": first_comment,
            "when": when, "delay": delay,
            "mode": ("جدولة عند ميتا" if delay >= MIN_LEAD else
                     ("جدولة محلية" if delay > 0 else "نشر فوري")),
            "mediaKind": "صورة" if media else "نص"}


def create(payload):
    """يحفظ المنشور في الطابور (مسودة/مجدول) — النشر نفسه بحاجة تأكيد."""
    payload = payload or {}
    check = preview(payload)
    if not check["ok"]:
        return {"ok": False, "message": " · ".join(check["problems"]), "preview": check}
    data = _snapshot()
    rows = _posts(data)
    post_id = "ap%d" % int(time.time() * 1000)
    row = {"id": post_id, "page": check["page"], "caption": check["caption"],
           "media": check["media"], "firstComment": check["firstComment"],
           "when": check["when"], "status": "queued" if check["delay"] <= 0 else "scheduled",
           "created_at": time.strftime("%Y-%m-%d %H:%M"),
           "scheduled_at": (time.strftime("%Y-%m-%d %H:%M",
                                          time.localtime(float(check["when"])))
                            if check["when"] else ""),
           "post_id": "", "permalink": "", "comment_id": "",
           "caption_source": str(payload.get("captionSource") or "manual")[:16],
           "repeat": str(payload.get("repeat") or "")[:8],
           "attempts": 0, "last_error": ""}
    rows.append(row)
    data["assistant_posts"] = rows[-300:]
    _save(data)
    app_log.log("assistant.create", post=post_id, scheduled=bool(check["when"]))
    return {"ok": True, "item": row, "preview": check}


def _fingerprint(caption):
    return hashlib.sha256((caption or "").strip().encode("utf-8")).hexdigest()[:16]


def _already_published(page, caption, token, window_minutes=60):
    """بنسأل صفحتنا نفسها: هل البوست ده موجود فعلًا؟ (منع الدبل بوست)"""
    try:
        response = httpx.get(GRAPH + "/%s/posts" % page,
                             params={"fields": "id,message,created_time,permalink_url",
                                     "limit": 25, "access_token": token}, timeout=30)
        body = response.json()
    except (httpx.HTTPError, ValueError):
        return None, "مش قادر أقرا بوستات الصفحة للتأكد"
    if isinstance(body, dict) and body.get("error"):
        return None, _error(body)
    wanted = _fingerprint(caption)
    for item in body.get("data") or []:
        if _fingerprint(item.get("message") or "") == wanted:
            return item, ""
    return None, ""


def publish(payload):
    """نشر فعلي (فوري أو مجدول عند ميتا) + أول كومنت. بيرجع اللينك والمعرّف."""
    payload = payload or {}
    post_id = (payload.get("id") or "").strip()
    data = _snapshot()
    rows = _posts(data)
    row = next((item for item in rows if item.get("id") == post_id), None)
    if row is None:
        return {"ok": False, "message": "المنشور مش موجود في الطابور"}
    if row.get("status") == "published" and row.get("post_id"):
        return {"ok": False, "message": "المنشور ده اتنشر بالفعل: " + str(row.get("post_id"))}

    creds = _creds()
    if not creds["token"] or not creds["page"]:
        return {"ok": False, "message": "توكن الصفحة أو معرّفها ناقص — روح «بيانات المنصة»"}
    if not payload.get("confirm"):
        return {"ok": False, "message": "النشر محتاج تأكيد صريح", "needsConfirm": True}

    caption = row.get("caption") or ""
    media = row.get("media") or ""
    when = float(row.get("when") or 0)
    delay = int(when - time.time()) if when else 0

    # منع الدبل بوست: لو نفس الكابشن موجود على الصفحة، منعملش تاني.
    found, reason = _already_published(creds["page"], caption, creds["token"])
    if reason:
        row["last_error"] = reason
        row["status"] = "failed"
        _save(data)
        return {"ok": False, "message": reason}
    if found:
        row.update({"status": "published", "post_id": found.get("id") or "",
                    "permalink": found.get("permalink_url") or "",
                    "last_error": "كان منشور بالفعل — مفيش تكرار"})
        _save(data)
        return {"ok": True, "item": row, "recovered": True,
                "message": "المنشور كان موجود على الصفحة فعلًا، فعلّمناه منشور من غير تكرار"}

    params = {"access_token": creds["token"]}
    endpoint = GRAPH + "/%s/feed" % creds["page"]
    files = None
    if media:
        endpoint = GRAPH + "/%s/photos" % creds["page"]
        if media.startswith("http"):
            params["url"] = media
        else:
            try:
                handle = open(media, "rb")
            except OSError as error:
                return {"ok": False, "message": "مش قادر أفتح الصورة: " + str(error)[:100]}
            files = {"source": (os.path.basename(media), handle, "image/jpeg")}
        params["caption"] = caption
    else:
        params["message"] = caption

    if delay >= MIN_LEAD:
        params["published"] = "false"
        params["scheduled_publish_time"] = str(int(when))
    elif delay > MAX_LEAD:
        return {"ok": False, "message": "الجدولة أقصاها ٧٥ يوم"}

    row["attempts"] = int(row.get("attempts") or 0) + 1
    try:
        if files:
            response = httpx.post(endpoint, data=params, files=files, timeout=120)
        else:
            response = httpx.post(endpoint, data=params, timeout=60)
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        row["status"] = "failed"
        row["last_error"] = "تعذّر الوصول لميتا: " + str(error)[:120]
        _save(data)
        return {"ok": False, "message": row["last_error"]}
    finally:
        if files:
            try:
                files["source"][1].close()
            except Exception:  # noqa: BLE001 - الإغلاق مش حرج
                pass

    if isinstance(body, dict) and body.get("error"):
        row["status"] = "failed"
        row["last_error"] = _error(body)
        _save(data)
        return {"ok": False, "message": row["last_error"]}

    row["post_id"] = body.get("id") or body.get("post_id") or ""
    row["status"] = "scheduled" if delay >= MIN_LEAD else "published"
    row["last_error"] = ""
    if delay < MIN_LEAD:
        row["published_at"] = time.strftime("%Y-%m-%d %H:%M")

    # أول كومنت بعد النشر الفوري فقط (المجدول لسه مش منشور)
    comment_text = (row.get("firstComment") or "").strip()
    if comment_text and row["status"] == "published" and row["post_id"]:
        try:
            reply = httpx.post(GRAPH + "/%s/comments" % row["post_id"],
                               data={"message": comment_text,
                                     "access_token": creds["token"]}, timeout=30).json()
            row["comment_id"] = reply.get("id") or ""
            row["comment_error"] = _error(reply) if reply.get("error") else ""
        except (httpx.HTTPError, ValueError) as error:
            row["comment_error"] = str(error)[:120]

    if row["post_id"] and row["status"] == "published":
        try:
            meta = httpx.get(GRAPH + "/" + row["post_id"],
                             params={"fields": "permalink_url", "access_token": creds["token"]},
                             timeout=30).json()
            row["permalink"] = meta.get("permalink_url") or ""
        except (httpx.HTTPError, ValueError):
            pass

    _save(data)
    app_log.log("assistant.publish", post=row["id"], ok=True, scheduled=row["status"] == "scheduled")
    return {"ok": True, "item": row}


def retry(payload):
    payload = dict(payload or {})
    payload["confirm"] = True
    return publish(payload)


def history(_payload=None):
    rows = _posts(_snapshot())
    rows = list(reversed(rows))
    return {"ok": True, "items": rows, "count": len(rows),
            "upcoming": [row for row in rows if row.get("status") in ("queued", "scheduled")],
            "done": [row for row in rows if row.get("status") == "published"]}


def remove(payload):
    wanted = ((payload or {}).get("id") or "").strip()
    data = _snapshot()
    rows = [row for row in _posts(data) if row.get("id") != wanted]
    data["assistant_posts"] = rows
    _save(data)
    return {"ok": True, "count": len(rows)}


def _next_round(result):
    """الجدولة اليومية: بعد ما الدورة تتنفّذ، بنجهّز نسخة بكرة بنفس المحتوى."""
    if not result.get("ok"):
        return
    row = result.get("item") or {}
    if row.get("repeat") != "daily":
        return
    when = float(row.get("when") or 0)
    if not when:
        return
    data = _snapshot()
    rows = _posts(data)
    if any(item.get("from") == row.get("id") for item in rows):
        return
    following = when + 86400
    clone = dict(row)
    clone.update({"id": "ap%d" % int(time.time() * 1000) + "d",
                  "when": str(int(following)),
                  "scheduled_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(following)),
                  "status": "scheduled", "post_id": "", "permalink": "", "comment_id": "",
                  "published_at": "", "attempts": 0, "last_error": "",
                  "created_at": time.strftime("%Y-%m-%d %H:%M"),
                  "from": row.get("id")})
    rows.append(clone)
    data["assistant_posts"] = rows[-300:]
    _save(data)
    app_log.log("assistant.repeat", post=clone["id"], when=clone["scheduled_at"])


def run_due(_payload=None):
    """بينشر المنشورات المجدولة محليًا (أقل من ١٠ دقايق) اللي ميعادها جه."""
    data = _snapshot()
    due = []
    for row in _posts(data):
        if row.get("status") != "scheduled":
            continue
        if row.get("post_id"):      # متجدول عند ميتا نفسها — ميتا هي اللي بتنشره
            continue
        when = float(row.get("when") or 0)
        if when and when <= time.time() + 5 and (when - time.time()) < MIN_LEAD:
            due.append(row.get("id"))
    results = []
    for post_id in due:
        result = publish({"id": post_id, "confirm": True})
        results.append(result)
        _next_round(result)
    return {"ok": True, "ran": len(results), "results": results}
