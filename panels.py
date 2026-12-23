"""شاشات المساعدين الجديدة: مولّد الصور، مولّد الفيديو، وربط وإدارة المنصات.

الكود هنا module-level وبيسحب احتياجاته من main() وقت النداء عبر build(env)،
عشان main.py يفضل صغير والملفات تترفع على GitHub من غير حد الحجم.
"""
import base64
import io
import json
import httpx
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
import re
import time
import webbrowser

import flet as ft

from providers import IMAGE, TEXT, VIDEO, ProviderError, store
from providers import backup
import app_log
from providers import Router  # noqa: F401  (بيستخدمه main عبر env)
import browser.window as browser_window

# ---------- مولّد الصور والفيديو ----------
VIDEO_SIZES = [("رأسي 1080×1920 (ريلز)", 1080, 1920), ("مربع 1080×1080", 1080, 1080),
               ("أفقي 1920×1080", 1920, 1080)]

def media_folder():
    folder = os.path.join(store.folder(), "media")
    os.makedirs(folder, exist_ok=True)
    return folder

def media_state():
    if "media" not in state:
        state["media"] = {kind: {"prompt": "", "size": 0, "duration": 4, "busy": False,
                                 "error": "", "path": "", "url": "", "note": "",
                                 "width": 0, "height": 0, "kb": 0}
                          for kind in ("image", "video")}
    return state["media"]

def open_local(path):
    """يفتح ملف على الجهاز بالبرنامج الافتراضي، ولو فشل يقول المسار."""
    if not path or not os.path.exists(path):
        notify("الملف مش موجود")
        return
    try:
        page.launch_url("file://" + path.replace("\\", "/"))
    except Exception:
        notify("المسار: " + path)

def media_generate(kind):
    made = media_state()[kind]
    prompt = (made["prompt"] or "").strip()
    if not prompt:
        notify("اكتب وصف " + ("الصورة" if kind == "image" else "الفيديو") + " الأول")
        return
    if made["busy"]:
        return
    made.update(busy=True, error="", path="", note="")
    render()
    sizes = IMAGE_SIZES if kind == "image" else VIDEO_SIZES
    size = sizes[made["size"] % len(sizes)]

    def work():
        try:
            used = prompt
            if arabic_prompt(prompt):
                try:  # الموديلات المجانية بتفهم الإنجليزي بس
                    done = router(TEXT).text(TRANSLATE_SYSTEM, [("user", prompt)])
                    used = done.value.strip() or prompt
                except ProviderError:
                    pass
            if kind == "image":
                result = router(IMAGE).image(used, (size[1], size[2]))
            else:
                result = router(VIDEO).video(used, (size[1], size[2]), made["duration"])
            media = result.value
            name = f"{kind}-{datetime.now():%Y%m%d-%H%M%S}{media.extension}"
            path = os.path.join(media_folder(), name)
            with open(path, "wb") as handle:
                handle.write(media.data)
            made.update(path=path, url=media.url or "", note=result.note,
                        width=media.width or size[1], height=media.height or size[2],
                        kb=max(1, len(media.data) // 1024), prompt=prompt)
        except (ProviderError, ValueError, OSError) as error:
            made["error"] = str(error) or "تعذر التوليد"
        finally:
            made["busy"] = False
            render()

    page.run_thread(work)

def media_to_post(kind):
    made = media_state()[kind]
    if not made["path"] or not os.path.exists(made["path"]):
        notify("ولّد الملف الأول")
        return
    post = {"id": max((p["id"] for p in posts), default=0) + 1,
            "profile": active_user(),
            "title": (made["prompt"] or ("صورة" if kind == "image" else "فيديو"))[:60],
            "text": made["prompt"], "platform": "", "date": "", "status": "مسودة"}
    post["image" if kind == "image" else "video"] = made["path"]
    posts.append(post)
    page.client_storage.set("posts", posts)
    notify("اتحفظ في المحتوى كمسودة")

def media_assistant(kind):
    video = kind == "video"
    made = media_state()[kind]
    sizes = VIDEO_SIZES if video else IMAGE_SIZES
    chosen = sizes[made["size"] % len(sizes)]
    keyed = bool([e for e in (ai_keys().get("pollinations") or [])
                  if (e.get("key") or "").strip()])

    def set_size(e):
        made["size"] = int(e.control.value or 0)
        render()

    def set_duration(e):
        made["duration"] = int(e.control.value or 4)
        render()

    head = [
        ft.Row([ft.Icon(ft.Icons.MOVIE if video else ft.Icons.IMAGE, color=CYAN),
                title("مولّد الفيديو" if video else "مولّد الصور",
                      ft.Icons.MOVIE if video else ft.Icons.IMAGE)]),
        ft.Text("وصف بالعربي أو الإنجليزي، والملف بيتحفظ على الجهاز وبيدخل المحتوى كمسودة."
                if not video else
                "وصف → فيديو رأسي 1080×1920 للريلز. الفيديو محتاج مفتاح Pollinations "
                "(الصور مش محتاجة).", size=11, color=MUTED),
    ]
    form = [
        ft.Row([ft.Dropdown(label="المقاس", value=str(made["size"]), expand=1,
                            data=f"media-{kind}-size", on_change=set_size,
                            options=[ft.dropdown.Option(key=str(i), text=name)
                                     for i, (name, _, _) in enumerate(sizes)]),
                *([ft.Dropdown(label="المدة", value=str(made["duration"]), width=120,
                               data="media-video-duration", on_change=set_duration,
                               options=[ft.dropdown.Option(key=str(s), text=f"{s} ثواني")
                                        for s in (4, 6, 8)])] if video else [])]),
        ft.TextField(label="وصف " + ("الفيديو" if video else "الصورة"),
                     data=f"media-{kind}-prompt", multiline=True, min_lines=2, max_lines=5,
                     value=made["prompt"],
                     on_change=lambda e: made.__setitem__("prompt", e.control.value or "")),
        ft.Row([ft.ElevatedButton(
            ("جاري التوليد..." if made["busy"] else
             ("ولّد فيديو" if video else "ولّد صورة")),
            icon=ft.Icons.MOVIE if video else ft.Icons.IMAGE, data=f"media-{kind}-go",
            bgcolor=BLUE, color="#FFFFFF", disabled=made["busy"],
            on_click=lambda e: media_generate(kind)),
            ft.TextButton("مزوّدي الذكاء", icon=ft.Icons.KEY, data=f"media-{kind}-keys",
                          on_click=lambda e: open_providers())]),
        ft.Text("المقاس المطلوب: " + chosen[0], size=11, color=MUTED),
    ]
    if video and not keyed:
        form.append(ft.Text("مفيش مفتاح Pollinations على الجهاز. الفيديو بيرفض من غير مفتاح "
                            "(الصور بتشتغل من غيره). المفتاح مجاني من enter.pollinations.ai "
                            "وتحطه في «مزوّدي الذكاء».", size=11, color="#FFC531"))
    if made["error"]:
        form.append(ft.Text(made["error"], size=12, color="#FF6B7A"))
    items = [box(ft.Column(head + form))]
    if made["path"] and os.path.exists(made["path"]):
        preview = ([ft.Image(src=made["path"], width=320, fit=ft.ImageFit.CONTAIN,
                             border_radius=14)] if not video else
                   [ft.Row([ft.Icon(ft.Icons.MOVIE, size=42, color=CYAN),
                            ft.Text("الفيديو اتحفظ على الجهاز", size=12)])])
        items.append(box(ft.Column([
            *preview,
            ft.Text(f"{made['width']}×{made['height']} · {made['kb']} كيلوبايت", size=11,
                    color=MUTED),
            *([ft.Text(made["note"], size=11, color=CYAN)] if made.get("note") else []),
            ft.Text(made["path"], size=10, color=MUTED, selectable=True,
                    data=f"media-{kind}-path"),
            ft.Row([
                ft.ElevatedButton("افتح", icon=ft.Icons.OPEN_IN_NEW, data=f"media-{kind}-open",
                                  on_click=lambda e: open_local(made["path"])),
                ft.ElevatedButton("أضف كمنشور", icon=ft.Icons.POST_ADD,
                                  data=f"media-{kind}-post", bgcolor="#14503F",
                                  color="#FFFFFF", on_click=lambda e: media_to_post(kind)),
            ], wrap=True)], horizontal_alignment=ft.CrossAxisAlignment.CENTER)))
    return items

# ---------- اختبار مزوّد حقيقي: شغال ولا لأ، وزمن الاستجابة، والسبب الحقيقي ----------
TEST_CAUSE = {"auth": "مفتاح غلط أو مرفوض", "quota": "خلص الحد أو الرصيد",
              "net": "مشكلة شبكة", "none": "مفيش مزوّد جاهز", "error": "مش متاح"}


def provider_tests():
    if "provider_tests" not in state:
        state["provider_tests"] = {}
    return state["provider_tests"]


def provider_test(provider_key):
    """طلب حقيقي صغير على المزوّد: بيرجع شغال + الزمن، أو الخطأ الحقيقي مصنّف."""
    provider = PROVIDERS.get(provider_key)
    if not provider:
        return {"ok": False, "text": "مزوّد غير معروف", "ms": 0}
    entries = [e for e in (ai_keys().get(provider_key) or [])
               if (e.get("key") or "").strip()]
    if not entries and not provider.ready([]):
        return {"ok": False, "text": "محتاج مفتاح", "ms": 0, "need": True}
    creds = {"key": entries[0]["key"]} if entries else {"key": ""}
    started = time.monotonic()

    def elapsed():
        return int((time.monotonic() - started) * 1000)

    try:
        if provider.models_of(TEXT):
            provider.chat(creds, "اختبار سريع", [("user", "اكتب كلمة: تمام")])
        elif provider.models_of(IMAGE):
            provider.generate(creds, "test", (256, 256))
        else:
            return {"ok": True, "text": "الفيديو مش بيتختبر (مكلف)", "ms": 0}
    except ProviderError as error:
        return {"ok": False, "text": TEST_CAUSE.get(getattr(error, "cause", "error"),
                                                    str(error)[:50]), "ms": elapsed()}
    except (ValueError, OSError) as error:
        return {"ok": False, "text": TEST_CAUSE["net"] + ": " + str(error)[:40],
                "ms": elapsed()}
    return {"ok": True, "text": "شغال", "ms": elapsed()}


def provider_test_run(provider_key):
    """يشغّل الاختبار في خيط منفصل ويحدّث الشاشة."""
    def work():
        provider_tests()[provider_key] = provider_test(provider_key)
        render()

    page.run_thread(work)


def provider_test_all(e=None):
    def work():
        keys = ai_keys() or {}
        for key, provider in PROVIDERS.items():
            if (keys.get(key) or []) or provider.ready([]):
                provider_tests()[key] = provider_test(key)
        render()

    page.run_thread(work)


def provider_test_badge(provider_key):
    """شارة نتيجة الاختبار: شغال + الزمن، أو السبب الحقيقي."""
    done = provider_tests().get(provider_key)
    if not done:
        return ft.Container(ft.Text("لسه ما اتختبرش", size=10, color=MUTED),
                            data=f"lib-test-state-{provider_key}")
    color = GREEN if done.get("ok") else "#FF6B7A"
    text = done.get("text") or ""
    if done.get("ok") and done.get("ms"):
        text = f"{text} · {done['ms']}ms"
    return ft.Container(ft.Text(text, size=10, color=color),
                        data=f"lib-test-state-{provider_key}")


def status_line():
    """سطر حالة في الرئيسية: كام مزوّد جاهز وكام محتاج مفتاح."""
    keys = ai_keys_now()
    tests = provider_tests()
    ready = need = bad = 0
    for key, provider in PROVIDERS.items():
        done = tests.get(key) or {}
        if done and not done.get("ok"):
            bad += 1
        elif (keys.get(key) or []) or provider.ready([]):
            ready += 1
        else:
            need += 1
    text = f"{ready} مزوّد جاهز · {need} محتاج مفتاح"
    if bad:
        text += f" · {bad} فيه مشكلة"
    return ft.Row([ft.Icon(ft.Icons.SMART_TOY, size=14, color=CYAN),
                   ft.Text(text, size=11, color=GREEN if not bad else "#FFC531",
                           data="providers-status"),
                   ft.TextButton("اختبر الكل", data="providers-test-all",
                                 style=ft.ButtonStyle(color=MUTED),
                                 on_click=provider_test_all)], spacing=6)


# ---------- استوديو الصور والفيديو: سطر واحد → برومبت كامل → مزوّد تلقائي ----------
STUDIO_STYLE = {
    "image": "تصوير فوتوغرافي واقعي، إضاءة طبيعية، تفاصيل عالية، تكوين نظيف، مساحة للنص",
    "video": "مشهد سينمائي قصير، حركة كاميرا بطيئة، إضاءة طبيعية، مناسب للريلز",
}


def studio_state():
    if "studio" not in state:
        state["studio"] = {"kind": "image", "size": 0, "line": "", "busy": False,
                           "error": "", "advanced": False, "provider": "", "made": "",
                           "note": ""}
    return state["studio"]


def studio_sizes(kind):
    return VIDEO_SIZES if kind == "video" else IMAGE_SIZES


def studio_prompt(line, kind, size):
    """الوصف الكامل اللي التطبيق بيبعته، مبني من السطر الواحد."""
    line = (line or "").strip().rstrip(".،")
    return f"{line}، {STUDIO_STYLE[kind]}، {size[0]}"


def studio_keyed():
    return bool([e for e in (ai_keys().get("pollinations") or [])
                 if (e.get("key") or "").strip()])


def studio_files(limit=12):
    """سجل النتائج من مجلد الوسائط الفعلي، الأحدث الأول."""
    found = []
    try:
        names = os.listdir(media_folder())
    except OSError:
        return []
    for name in names:
        low = name.lower()
        kind = "video" if low.startswith("video") else ("image" if low.startswith("image")
                                                        else "")
        if not kind:
            continue
        path = os.path.join(media_folder(), name)
        if os.path.isfile(path):
            found.append((os.path.getmtime(path), kind, path))
    found.sort(reverse=True)
    return found[:limit]


def studio_download(path):
    """ينسخ الملف لمجلد التنزيلات ويقول المسار."""
    if not path or not os.path.exists(path):
        notify("الملف مش موجود")
        return
    target = os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        os.makedirs(target, exist_ok=True)
        done = os.path.join(target, os.path.basename(path))
        with open(path, "rb") as source, open(done, "wb") as sink:
            sink.write(source.read())
        notify("اتنزّل في: " + done)
    except OSError as error:
        notify(f"مش قادر أنزّل: {error} — الملف في {path}")


def studio_to_post(path, kind, text):
    """يضيف الملف كمسودة في المحتوى ويفتح شاشة النشر."""
    if not path or not os.path.exists(path):
        notify("الملف مش موجود")
        return
    post = {"id": max((p["id"] for p in posts), default=0) + 1, "profile": active_user(),
            "title": (text or ("صورة" if kind == "image" else "فيديو"))[:60], "text": text,
            "platform": "", "date": "", "status": "مسودة"}
    post["image" if kind == "image" else "video"] = path
    posts.append(post)
    page.client_storage.set("posts", posts)
    state["view"] = "publish"
    notify("اتحفظ في المحتوى كمسودة — كمّل النشر من هنا")
    render()


def studio_generate():
    st = studio_state()
    line = (st["line"] or "").strip()
    if not line:
        notify("اكتب سطر واحد الأول")
        return
    if st["busy"]:
        return
    kind = st["kind"]
    sizes = studio_sizes(kind)
    size = sizes[st["size"] % len(sizes)]
    prompt = studio_prompt(line, kind, size)
    if kind == "video" and not st["provider"] and not studio_keyed():
        st["error"] = ("توليد الفيديو محتاج مفتاح Pollinations sk_ — الصور بتشتغل بلا مفتاح. "
                       "المفتاح من enter.pollinations.ai وبتحطه في «مزوّدي الذكاء».")
        render()
        return
    st.update(busy=True, error="", made="", note="")
    render()

    def work():
        try:
            used = prompt
            if arabic_prompt(prompt):
                try:  # الموديلات المجانية بتفهم الإنجليزي بس
                    done = router(TEXT).text(TRANSLATE_SYSTEM, [("user", prompt)])
                    used = done.value.strip() or prompt
                except ProviderError:
                    pass
            pin = st["provider"] or None
            result = (router(IMAGE, pin=pin).image(used, (size[1], size[2])) if kind == "image"
                      else router(VIDEO, pin=pin).video(used, (size[1], size[2]), 4))
            media = result.value
            path = os.path.join(media_folder(),
                                f"{kind}-{datetime.now():%Y%m%d-%H%M%S}{media.extension}")
            with open(path, "wb") as handle:
                handle.write(media.data)
            # التسجيل في الفهرس لحظة التوليد — المكتبة بتقرا الفهرس مش المجلد
            try:
                store.add_media({"kind": kind, "path": path, "prompt": prompt,
                                 "provider": pin or "auto",
                                 "width": media.width or size[1],
                                 "height": media.height or size[2],
                                 "bytes": len(media.data)})
            except OSError as error:
                app_log.log("media.save.fail", kind=kind, error=str(error))
                st["error"] = "اتولّد بس مش اتسجل في المكتبة: %s" % error
            app_log.log("media.saved", kind=kind, file=os.path.basename(path),
                        kb=len(media.data) // 1024, provider=pin or "auto")
            st.update(made=path, note=result.note or "")
        except (ProviderError, ValueError, OSError) as error:
            st["error"] = str(error) or "تعذر التوليد"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)


def studio_thumb(path, width=210, height=170):
    """صورة مصغّرة من بايتات الملف نفسه (تشتغل على الويندوز وفي المتصفح)."""
    try:
        if os.path.getsize(path) <= 4 * 1024 * 1024:
            with open(path, "rb") as handle:
                return ft.Image(src_base64=base64.b64encode(handle.read()).decode(),
                                width=width, height=height, fit=ft.ImageFit.COVER,
                                border_radius=12)
    except OSError:
        pass
    return ft.Container(ft.Icon(ft.Icons.BROKEN_IMAGE, size=34, color=MUTED), width=width,
                        height=height, bgcolor="#0A0F35", border_radius=12,
                        alignment=ft.alignment.center)


def media_studio():
    """تبويب التوليد: سطر واحد، والمزود بيتختار لوحده (المجاني الأول)."""
    st = studio_state()
    kind = st["kind"]
    sizes = studio_sizes(kind)
    chosen = sizes[st["size"] % len(sizes)]
    full = studio_prompt(st["line"], kind, chosen)

    def pick_kind(value):
        st.update(kind=value, size=0, error="")
        render()

    def pick_size(index):
        st.update(size=index)
        render()

    def toggle_advanced(e=None):
        st["advanced"] = not st["advanced"]
        render()

    def seg(label, value, icon):
        on = kind == value
        return ft.ElevatedButton(label, icon=icon, data=f"studio-kind-{value}",
                                 bgcolor=PURPLE if on else CARD, color="#FFFFFF",
                                 on_click=lambda e, v=value: pick_kind(v))

    chips = [ft.ElevatedButton(size[0], data=f"studio-size-{index}", height=30,
                               bgcolor=PURPLE if index == st["size"] % len(sizes) else CARD,
                               color="#FFFFFF", on_click=lambda e, i=index: pick_size(i))
             for index, size in enumerate(sizes)]
    form = [
        ft.Row([seg("صورة", "image", ft.Icons.IMAGE), seg("فيديو", "video", ft.Icons.MOVIE),
                ft.Container(expand=True),
                ft.Container(ft.Text("المزوّد تلقائي · المجاني الأول", size=10, color=CYAN),
                             bgcolor="#0E1440", border_radius=8,
                             padding=ft.padding.symmetric(3, 8))], spacing=8),
        ft.Row([ft.TextField(value=st["line"], expand=True, text_size=13,
                             data="studio-line", border_radius=12, filled=True,
                             bgcolor="#0A0F35",
                             label="اكتب سطر واحد بس — التطبيق يبني الوصف الكامل ويولّد",
                             on_change=lambda e: st.__setitem__("line",
                                                                e.control.value or "")),
                ft.ElevatedButton("ولّد", icon=ft.Icons.AUTO_AWESOME, height=48,
                                  data="studio-go", bgcolor=PURPLE, color="#FFFFFF",
                                  disabled=st["busy"],
                                  on_click=lambda e: studio_generate())], spacing=10),
        ft.Row([ft.Text("المقاس:", size=11, color=MUTED), *chips, ft.Container(expand=True),
                ft.TextButton("إعدادات متقدمة (اختيار المزوّد يدوي)", icon=ft.Icons.TUNE,
                              data="studio-advanced", style=ft.ButtonStyle(color=MUTED),
                              on_click=toggle_advanced)], spacing=8),
    ]
    if st["advanced"]:
        options = [k for k, p in PROVIDERS.items() if p.models_of(IMAGE if kind == "image"
                                                                  else VIDEO)]
        form.append(ft.Row([
            ft.Dropdown(label="المزوّد", value=st["provider"], width=220, text_size=12,
                        data="studio-provider",
                        options=[ft.dropdown.Option("", "تلقائي (المجاني الأول)"),
                                 *[ft.dropdown.Option(k, PROVIDERS[k].name) for k in options]],
                        on_change=lambda e: (st.__setitem__("provider",
                                                            e.control.value or ""),
                                             render())),
            ft.Text("سايبه على «تلقائي» = بيختار المجاني اللي بيشتغل من غير مفتاح.",
                    size=10, color=MUTED)], spacing=8, wrap=True))
    form.append(ft.Row([ft.Icon(ft.Icons.AUTO_FIX_HIGH, size=14, color=CYAN),
                        ft.Text("الوصف الكامل اللي بيتبعت: " + full, size=10, color=MUTED,
                                data="studio-prompt")], spacing=6, wrap=True))
    if kind == "video":
        keyed = studio_keyed() or bool(st["provider"])
        form.append(ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE if keyed else ft.Icons.ERROR_OUTLINE,
                                    size=14, color=GREEN if keyed else "#FFC531"),
                            ft.Text("الفيديو جاهز بالمفتاح المحفوظ" if keyed else
                                    "فيديو: محتاج مفتاح Pollinations sk_ — الشارة بتظهر قبل "
                                    "التوليد مش بعده", size=10,
                                    color=GREEN if keyed else "#FFC531")], spacing=6))
    else:
        form.append(ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE, size=14, color=GREEN),
                            ft.Text("صور: بلا مفتاح · 768px + شعار — بيولّد فورًا"
                                    if not studio_keyed() else
                                    "صور: مفتاحك موجود — المقاس الكامل بلا شعار",
                                    size=10, color=GREEN)], spacing=6))
    if st["busy"]:
        form.append(ft.ProgressBar(color=PURPLE))
    if st["error"]:
        form.append(ft.Text(st["error"], size=11, color="#FF6B7A", data="studio-error"))

    cards = []
    for _mtime, kind_of, path in studio_files():
        art = (studio_thumb(path)
               if kind_of == "image" else
               ft.Container(ft.Icon(ft.Icons.MOVIE, size=42, color=CYAN), height=170,
                            bgcolor="#0A0F35", border_radius=12,
                            alignment=ft.alignment.center))
        cards.append(ft.Container(ft.Column([
            art,
            ft.Text(os.path.basename(path), size=10, color=MUTED, max_lines=1),
            ft.Row([ft.ElevatedButton("تنزيل", icon=ft.Icons.DOWNLOAD, height=30,
                                      data=f"studio-download-{os.path.basename(path)}",
                                      bgcolor="#0E1440", color=CYAN,
                                      on_click=lambda e, p=path: studio_download(p)),
                    ft.ElevatedButton("نشر مباشر", icon=ft.Icons.SEND, height=30,
                                      data=f"studio-publish-{os.path.basename(path)}",
                                      bgcolor=BLUE, color="#FFFFFF",
                                      on_click=lambda e, p=path, k=kind_of:
                                      studio_to_post(p, k, ""))], spacing=6)], spacing=4),
            bgcolor="#0E1440", border=ft.border.all(1, LINE), border_radius=14, width=210))

    head = [ft.Row([
        ft.Icon(ft.Icons.AUTO_AWESOME, color=CYAN),
        ft.Column([ft.Text("استوديو الصور والفيديو", size=20, weight=ft.FontWeight.BOLD),
                   ft.Text("سطر واحد، والتطبيق يبني الوصف ويختار المزوّد — بعدها نزّل أو انشر",
                           size=11, color=MUTED)], spacing=0, expand=True),
        ft.TextButton("مفاتيح المزوّدين", icon=ft.Icons.KEY, data="studio-keys",
                      style=ft.ButtonStyle(color=CYAN),
                      on_click=lambda e: open_providers())])]
    results = [ft.Row([ft.Text(f"النتائج ({len(cards)})", size=15,
                               weight=ft.FontWeight.BOLD),
                       ft.Container(expand=True),
                       ft.TextButton("فتح مجلد الوسائط", icon=ft.Icons.FOLDER_OPEN,
                                     data="studio-folder",
                                     on_click=lambda e: open_local(media_folder()),
                                     style=ft.ButtonStyle(color=MUTED))], spacing=8)]
    results.append(ft.Row(cards, wrap=True, spacing=10) if cards else
                   ft.Text("لسه مفيش نتائج — اكتب سطر واضغط «ولّد».", size=11, color=MUTED))
    return [*head, box(ft.Column(form)), *results]


# ---------- الشات: طلب ربط منصة → يفتح صفحة الدخول ويكمّل لحد الشاشة، والباقي على المستخدم ----------
LINK_ALIASES = {
    "facebook": ("فيس", "فيسبوك", "facebook", "fb"),
    "instagram": ("انستجرام", "إنستجرام", "انستا", "instagram", "ig"),
    "tiktok": ("تيك توك", "تيكتوك", "تيك", "tiktok"),
    "youtube": ("يوتيوب", "youtube", "yt"),
    "telegram": ("تليجرام", "تلجرام", "telegram", "tg"),
    "threads": ("ثريدز", "threads"),
    "x": ("تويتر", "twitter", "x.com"),
    "twitch": ("تويتش", "twitch"),
    "kick": ("كيك", "kick"),
    "steam": ("ستيم", "steam"),
    "discord": ("ديسكورد", "discord"),
}
LINK_VERBS = ("اربط", "أربط", "ربط", "وصل", "وصّل", "اضف حساب", "أضف حساب", "connect", "link")


def link_platform(command):
    """اسم المنصة لو الطلب طلب ربط، وإلا فاضي."""
    text = (command or "").lower()
    if not any(word in text for word in LINK_VERBS):
        return ""
    for name in LINK_ORDER:
        words = LINK_ALIASES.get(name) or (plat_name(name), name)
        if any(word.lower() in text for word in words):
            return name
    return ""


def chat_link(command, data=None):
    """يفتح صفحة الربط في المتصفح الداخلي ويوقف عند شاشة الدخول.

    ممنوع إدخال اسم مستخدم أو باسورد أو كود تحقق بالنيابة عن المستخدم.
    """
    name = link_platform(command)
    if not name:
        return False
    st = linker_state()
    st.update(platform=name, error="", log=[], done="", need_code=False, user="")
    url = login_url(name) or manager_url(name)
    try:
        browser_window.open_window(url, "دخول " + plat_name(name))
        opened = "فتحت صفحة الدخول في المتصفح الداخلي."
    except (browser_window.WindowError, OSError) as error:
        opened = f"المتصفح مش جاهز ({error}) — الرابط: {url}"
    link_log(f"فتحت صفحة دخول {plat_name(name)}: {url}")
    text = (f"{opened} وقفت عند شاشة دخول {plat_name(name)}. سجّل دخولك انت هناك — "
            "مش هكتب اسم مستخدم ولا باسورد ولا كود تحقق بالنيابة عنك. لما تخلص اضغط "
            "«تحقق من الربط» وأنا أقولك الحساب ظهر متصل ولا لأ.")
    said = {"role": "assistant", "text": text, "by": plat_name(name) + " · ربط",
            "link": name}
    if data is not None:
        data["main"].append({"role": "user", "text": command})
        data["main"].append(dict(said))
    chat = agents_chat()
    chat["messages"].append({"role": "user", "text": command, "by": "محمد",
                             "when": f"{datetime.now():%H:%M}"})
    chat["messages"].append({**said, "when": f"{datetime.now():%H:%M}"})
    agents_save()
    render()
    return True


def chat_link_verify(name):
    """بعد ما المستخدم يسجّل بنفسه: يتأكد إن الحساب ظهر متصل ويقول له بالحرف."""
    st = linker_state()
    st["platform"] = name
    st["error"] = ""
    try:
        page_data = browser_window.read_page()
    except (browser_window.WindowError, OSError) as error:
        return f"مش قادر أقرا المتصفح: {error}"
    if page_says_login(page_data):
        return (f"لسه على شاشة دخول {plat_name(name)} — كمّل تسجيل الدخول هناك "
                "وبعدها اضغط «تحقق من الربط» تاني.")
    title = (page_data.get("title") or "").strip()
    first = next((line.strip() for line in (page_data.get("text") or "").splitlines()
                  if line.strip()), "")
    found = title or first
    if not found:
        return f"الصفحة مفتوحة بس مش قادر أقرا اسم الحساب على {plat_name(name)}."
    key = linked_key(name) or name
    accounts[key] = {**(accounts.get(key) or {}), "linked": True, "name": found[:60]}
    store_accounts()
    st["name"] = found[:60]
    st["done"] = f"مربوط: {plat_name(name)} — {found[:60]}"
    return f"تمام — {plat_name(name)} ظهر متصل: {found[:60]}"


def link_button(name):
    """زرار «تحقق من الربط» جوه رسالة الشات."""
    def run(e):
        data = agents_state()
        message = chat_link_verify(name)
        said = {"role": "assistant", "text": message, "by": "ربط الحسابات",
                "when": f"{datetime.now():%H:%M}"}
        data["main"].append(dict(said))
        agents_chat()["messages"].append(dict(said))
        agents_save()
        render()

    return ft.ElevatedButton("تحقق من الربط", icon=ft.Icons.VERIFIED, height=30,
                             data=f"agent-link-check-{name}", bgcolor="#14503F",
                             color="#FFFFFF", on_click=run)


# ---------- مساعد ربط الحسابات ----------
LINK_ORDER = ["youtube", "tiktok", "instagram", "facebook", "telegram", "threads",
              "x", "twitch", "kick", "steam", "discord"]
LOGIN_EXTRA = {
    "facebook": "https://www.facebook.com/login",
    "telegram": "https://web.telegram.org/",
    "threads": "https://www.threads.net/login",
    "x": "https://x.com/i/flow/login",
    "twitch": "https://www.twitch.tv/login",
    "kick": "https://kick.com/login",
    "steam": "https://store.steampowered.com/login/",
    "discord": "https://discord.com/login",
}
SUBMIT_WORDS = ("تسجيل الدخول", "دخول", "التالي", "متابعة", "Log in", "Login",
                "Sign in", "Next", "Continue", "Submit")
CODE_WORDS = ("كود", "رمز التحقق", "تحقق", "verification", "verify", "2fa",
              "two-factor", "authentication code", "enter the code", "الكود")

def plat_name(key):
    return ALL[base(key)][1] if base(key) in ALL else base(key)

def login_url(key):
    name = base(key)
    return LOGIN_URLS.get(name) or LOGIN_EXTRA.get(name) or ""

def linker_state():
    if "linker" not in state:
        state["linker"] = {"platform": "", "user": "", "password": "", "remember": True,
                           "code": "", "need_code": False, "busy": False, "error": "",
                           "log": [], "done": "", "name": "", "keys_only": False,
                           "page": {}, "summary": "", "draft": None, "result": "",
                           "tab": ""}
    return state["linker"]

def link_log(text):
    linker_state()["log"].append(text)

def linked_key(name):
    return next((k for k in accounts if base(k) == name), "")

def linker_unlinked():
    return [name for name in LINK_ORDER if not linked_key(name)]

def pick_field(fields, want):
    """فهرس الحقل اللي نوعه/اسمه فيه الكلمة المطلوبة."""
    for index, field in enumerate(fields):
        if want in str(field).lower():
            return index
    return -1

def page_says_code(page_data):
    text = ((page_data or {}).get("text") or "").lower()
    title = ((page_data or {}).get("title") or "").lower()
    return any(word in text or word in title for word in CODE_WORDS)

def page_says_login(page_data):
    text = ((page_data or {}).get("text") or "").lower()
    title = ((page_data or {}).get("title") or "").lower()
    url = ((page_data or {}).get("url") or "").lower()
    if "/login" in url or "accounts.google.com" in url or "flow/login" in url:
        return True
    return any(word in title or word in text for word in
               ("تسجيل الدخول", "log in", "sign in", "login"))

def fill_login(user, password):
    """يملأ حقول الدخول في الصفحة الحالية ويضغط الزر. بيرجع الخطوة اللي وصلها."""
    data = browser_window.read_page()
    fields = data.get("fields") or []
    if not fields:
        raise browser_window.WindowError("الصفحة مفيش فيها حقول إدخال — يمكن الموقع "
                                         "بيحمّل ببطء أو طالب شيء تاني")
    password_index = pick_field(fields, "password")
    user_index = -1
    for index, field in enumerate(fields):
        text = str(field).lower()
        if index == password_index:
            continue
        if any(word in text for word in ("email", "user", "phone", "login", "text",
                                         "tel", "mail")):
            user_index = index
            break
    if user_index < 0:
        user_index = 0 if password_index != 0 else -1
    if user_index >= 0 and user:
        browser_window.fill_field(user_index, user)
        link_log(f"كتبت اسم المستخدم في الحقل {user_index}")
    if password_index >= 0 and password:
        browser_window.fill_field(password_index, password)
        link_log(f"كتبت الباسورد في الحقل {password_index}")
    for word in SUBMIT_WORDS:
        if browser_window.click_text(word):
            link_log(f"ضغطت «{word}»")
            return "submitted"
    raise browser_window.WindowError("مفيش زر دخول معروف في الصفحة")

def finish_login():
    """بعد الإدخال: يكمل خطوة تانية لو ظهرت، ويقف لو الموقع طلب كود."""
    st = linker_state()
    time.sleep(2.5)
    data = browser_window.read_page()
    fields = data.get("fields") or []
    if pick_field(fields, "password") >= 0 and st["password"]:
        # صفحات بتقسم الدخول على خطوتين: الإيميل الأول وبعده الباسورد
        browser_window.fill_field(pick_field(fields, "password"), st["password"])
        for word in SUBMIT_WORDS:
            if browser_window.click_text(word):
                link_log("كمّلت خطوة الباسورد التانية")
                break
        time.sleep(2.5)
        data = browser_window.read_page()
    if page_says_code(data):
        st["need_code"] = True
        link_log("الموقع طلب كود تحقق — مستني الكود منك")
        return "code"
    return "verify"

def linker_verify():
    """يتأكد إن الجلسة شغالة: يفتح صفحة الحساب ويقرأ الاسم."""
    st = linker_state()
    name = st["platform"]
    key = linked_key(name) or name
    creds = accounts.get(key) or {}
    handle = (st["user"] or creds.get("user") or creds.get("channel")
              or creds.get("chat") or "").strip()
    profile = account_link(key, {**creds, "user": handle} if handle else creds, {})
    if not profile:
        st["error"] = (f"الدخول تم، بس معنديش رابط حساب {plat_name(name)} عشان أتأكد — "
                       "افتح الحساب من زر الربط واكتب اسم المستخدم.")
        return "unknown"
    browser_window.open_window(profile, "تأكيد " + plat_name(name))
    time.sleep(3)
    data = browser_window.read_page()
    landed = (data.get("url") or "").lower()
    if any(part in landed for part in ("/login", "accounts.google.com", "flow/login",
                                       "/signin", "checkpoint")):
        st["error"] = f"لسه مش مربوط: {plat_name(name)} رجّع صفحة دخول بدل الحساب."
        return "no"
    title = (data.get("title") or "").strip()
    first = next((line.strip() for line in (data.get("text") or "").splitlines()
                  if line.strip()), "")
    found = title or first
    if not found:
        st["error"] = f"مش قادر أقرا صفحة الحساب على {plat_name(name)}."
        return "unknown"
    fields = FIELDS.get(base(name)) or [("user",)]
    looks_like_mail = "@" in handle and "." in handle.split("@")[-1]
    accounts[key] = {**creds, "linked": True, "name": found[:60],
                     **({fields[0][0]: handle} if handle and not looks_like_mail else {})}
    store_accounts()
    st["name"] = found[:60]
    st["done"] = f"مربوط: {plat_name(name)} — {found[:60]}"
    if st["remember"] and st["password"]:
        remember_password(name)
    link_log(f"فتحت صفحة الحساب وقرأت الاسم: {found[:60]}")
    if base(name) in NO_READ:
        link_log("ملاحظة: أرقام المتابعين هنا محتاجة تطبيق مطوّر من المنصة نفسها، "
                 "الدخول شغال لكن الأرقام لأ.")
    return "yes"

def linker_open_only():
    st = linker_state()
    url = login_url(st["platform"])
    if not url:
        st["error"] = "معرفش صفحة دخول المنصة دي."
        render()
        return
    try:
        browser_window.open_window(url, "دخول " + plat_name(st["platform"]))
        link_log(f"فتحت صفحة دخول {plat_name(st['platform'])} — سجّل بنفسك وبعدها اضغط «تحقق»")
    except (browser_window.WindowError, OSError) as error:
        head, fix = browser_window.problem()
        browser_window.log("linker open failed")
        st["error"] = f"{head} — {fix} (الخطأ: {error})"
    render()

def linker_copy_report():
    """تقرير المتصفح على الحافظة — محمد يبعته بكلمة واحدة لو الربط مش شغال."""
    try:
        page.set_clipboard(browser_window.report_text())
        notify("اتنسخ تقرير المشكلة — ابعته زي ما هو")
    except Exception:  # noqa: BLE001 - الحافظة مش متاحة
        notify("ملف السجل: " + browser_window.log_path())

def linker_check():
    st = linker_state()
    if not st["platform"]:
        return
    st["busy"], st["error"] = True, ""
    render()

    def work():
        try:
            linker_verify()
        except (browser_window.WindowError, OSError) as error:
            head, fix = browser_window.problem()
            browser_window.log("linker verify failed")
            st["error"] = f"{head} — {fix} (الخطأ: {error})"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)

def linker_start():
    st = linker_state()
    name = st["platform"]
    st["error"], st["log"], st["need_code"], st["done"], st["name"] = "", [], False, "", ""
    if not name:
        st["error"] = "اختار منصة الأول."
        render()
        return
    if not browser_window.available():
        st["error"] = ("محرك المتصفح (WebView2) مش متاح على الجهاز — الربط التلقائي محتاجه. "
                       "شغّل نسخة ويندوز.")
        render()
        return
    url = login_url(name)
    if not url:
        st["error"] = f"معرفش صفحة دخول {plat_name(name)}."
        render()
        return
    key = linked_key(name)
    creds = accounts.get(key) or {}
    user = (st["user"] or creds.get("user") or creds.get("channel")
            or creds.get("chat") or "").strip()
    password = st["password"] or creds.get("password") or ""
    st["busy"] = True
    render()

    def work():
        try:
            browser_window.open_window(url, "ربط " + plat_name(name))
            link_log(f"فتحت صفحة دخول {plat_name(name)}")
            time.sleep(3)
            if not user or not password:
                st["error"] = (f"محتاج اسم المستخدم والباسورد بتاع {plat_name(name)} مرة "
                               "واحدة عشان أكمل الدخول بنفسي.")
                return
            fill_login(user, password)
            step = finish_login()
            if step == "code":
                return
            linker_verify()
        except (browser_window.WindowError, OSError) as error:
            st["error"] = f"المتصفح وقف: {error}"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)

def linker_send_code():
    st = linker_state()
    code = (st["code"] or "").strip()
    if not code:
        notify("اكتب الكود اللي وصلك")
        return
    st["busy"], st["error"] = True, ""
    render()

    def work():
        try:
            data = browser_window.read_page()
            fields = data.get("fields") or []
            index = pick_field(fields, "code") if pick_field(fields, "code") >= 0 else 0
            browser_window.fill_field(index, code)
            link_log("كتبت كود التحقق")
            for word in SUBMIT_WORDS + ("تحقق", "Verify", "Continue"):
                if browser_window.click_text(word):
                    link_log(f"ضغطت «{word}»")
                    break
            st["need_code"] = False
            time.sleep(2.5)
            if page_says_code(browser_window.read_page()):
                st["need_code"] = True
                st["error"] = "الموقع طلب كود تاني — اتأكد إن الكود صح ولسه صالح."
                return
            linker_verify()
        except (browser_window.WindowError, OSError) as error:
            st["error"] = f"المتصفح وقف: {error}"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)

def remember_password(name):
    """يخزّن الباسورد مشفّر على الجهاز (نفس مسار DPAPI) — مايتطبعش في أي مكان."""
    st = linker_state()
    key = linked_key(name)
    if not key or not st["password"]:
        return
    accounts[key] = {**accounts[key], "password": st["password"]}
    store_accounts()
    link_log("حفظت الباسورد مشفّر على الجهاز")

SITES = {
    "youtube": "https://studio.youtube.com", "tiktok": "https://www.tiktok.com",
    "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com",
    "telegram": "https://web.telegram.org", "threads": "https://www.threads.net",
    "x": "https://x.com", "twitch": "https://dashboard.twitch.tv",
    "kick": "https://kick.com/dashboard", "steam": "https://steamcommunity.com",
    "discord": "https://discord.com/app",
}
POST_WORDS = ("نشر", "انشر", "Post", "Publish", "Tweet", "Share", "إرسال", "Send",
              "رد", "Reply", "Comment", "تعليق")
DELETE_WORDS = ("حذف", "Delete", "Remove", "إزالة")
SUMMARIZE_SYSTEM = ("أنت تلخّص صفحة منصة تواصل بالعربي في ٣ أسطر: اسم الحساب، أهم "
                    "المحتوى الظاهر، وأي شيء يحتاج تصرف. اعتمد على النص المعطى فقط.")

def manager_url(key):
    """رابط التاب: صفحة الحساب لو موجودة، وإلا الصفحة الرئيسية للمنصة."""
    name = base(key)
    creds = accounts.get(linked_key(name) or name) or {}
    return account_link(name, creds, {}) or SITES.get(name, "")

def summarize_page(data):
    """ملخص عربي: بالموديل لو فيه مفتاح نص، وإلا استخراج محلي من الصفحة."""
    text = data.get("text") or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    local = " · ".join(lines[:5])[:400]
    try:
        result = router(TEXT).text(SUMMARIZE_SYSTEM, [("user", text[:3000])])
        return result.value.strip()
    except ProviderError:
        return (local or "الصفحة مفيهاش نص مقروء") + \
               "\n(ملخص محلي — مفيش مفتاح مزوّد نص على الجهاز)"

def manager_open():
    st = linker_state()
    key = st["platform"]
    if not key:
        st["error"] = "اختار منصة الأول."
        render()
        return
    url = manager_url(key)
    if not url:
        st["error"] = f"معرفش رابط {plat_name(key)}."
        render()
        return
    st["tab"] = url
    link_log(f"فتحت تاب {plat_name(key)} جوه المتصفح: {url}")
    open_link(url)

def manager_read():
    st = linker_state()
    if st["busy"]:
        return
    st["busy"], st["error"] = True, ""
    render()

    def work():
        try:
            data = browser_window.read_page()
            st["page"] = {"title": data.get("title") or "", "url": data.get("url") or "",
                          "text": (data.get("text") or "")[:4000],
                          "links": data.get("links") or []}
            st["summary"] = summarize_page(st["page"])
            link_log(f"قرأت الصفحة: {(st['page']['title'] or '')[:60]}")
        except (browser_window.WindowError, OSError) as error:
            st["error"] = f"مش قادر أقرا الصفحة: {error}"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)

def manager_draft(kind):
    st = linker_state()
    st["draft"] = {"kind": kind, "text": "", "when": "", "done": ""}
    st["error"] = ""
    render()

def manager_execute():
    """تنفيذ الإجراء بعد ما المستخدم ضغط «نفّذ» — مفيش تنفيذ تلقائي."""
    st = linker_state()
    draft = st["draft"] or {}
    text = (draft.get("text") or "").strip()
    if not text:
        notify("اكتب نص الإجراء الأول")
        return
    if st["busy"]:
        return
    st["busy"], st["error"] = True, ""
    render()

    def work():
        try:
            if draft["kind"] == "schedule":
                posts.append({"id": max((p["id"] for p in posts), default=0) + 1,
                              "profile": active_user(), "title": text[:60], "text": text,
                              "platform": base(st["platform"]), "date": draft.get("when", ""),
                              "status": "مجدول"})
                page.client_storage.set("posts", posts)
                draft["done"] = ("اتحفظ كمنشور مجدول في التطبيق. التنفيذ على المنصة نفسها "
                                 "بيحصل لما تفتحها في الميعاد — التطبيق مش بينشر لوحده.")
                link_log("حفظت الجدولة في المحتوى")
            elif draft["kind"] == "delete":
                if not browser_window.click_text(next(w for w in DELETE_WORDS)):
                    raise browser_window.WindowError("مفيش زر حذف ظاهر في الصفحة")
                draft["done"] = "ضغطت زر الحذف في الصفحة — راجع النتيجة بعينك."
                link_log("ضغطت زر الحذف")
            else:  # منشور أو رد
                data = browser_window.read_page()
                fields = data.get("fields") or []
                if not fields:
                    raise browser_window.WindowError(
                        "مفيش خانة كتابة ظاهرة — افتح محرر المنشور أو صندوق الردود الأول")
                index = pick_field(fields, "textarea")
                if index < 0:
                    index = len(fields) - 1
                browser_window.fill_field(index, text)
                link_log(f"كتبت النص في الخانة {index}")
                hit = next((word for word in POST_WORDS if browser_window.click_text(word)),
                           "")
                if not hit:
                    raise browser_window.WindowError(
                        "كتبت النص بس مفيش زر نشر/رد معروف — دوس الزر بنفسك")
                draft["done"] = f"كتبت النص وضغطت «{hit}» — راجع المنشور على المنصة."
                link_log(f"ضغطت «{hit}»")
            st["result"] = draft["done"]
        except (browser_window.WindowError, OSError) as error:
            st["error"] = f"الإجراء ما اتنفذش: {error}"
        finally:
            st["busy"] = False
            render()

    page.run_thread(work)

def linker_assistant():
    st = linker_state()
    if st["platform"] and st["platform"] not in LINK_ORDER:
        st["platform"] = ""
    rows = []
    for name in LINK_ORDER:
        linked = bool(linked_key(name))
        reason = ("مربوط" if linked else
                  ("الأرقام محتاجة تطبيق مطوّر — الدخول بيشتغل" if name in NO_READ
                   else "مش مربوط"))
        rows.append(ft.Row([
            ft.Icon(ft.Icons.CHECK_CIRCLE if linked else ft.Icons.RADIO_BUTTON_UNCHECKED,
                    size=16, color=GREEN if linked else MUTED),
            ft.Text(plat_name(name), size=12, expand=True),
            ft.Text(reason, size=10, color=GREEN if linked else MUTED),
            ft.ElevatedButton("اربط" if not linked else "تأكد", data=f"linker-row-{name}",
                              on_click=lambda e, n=name: (
                                  st.update(platform=n, error="", log=[], done="",
                                            need_code=False),
                                  render())),
        ]))
    items = [box(ft.Column([
        title("ربط الحسابات", ft.Icons.LINK),
        ft.Text("بختار المنصة، بفتح صفحة الدخول الرسمية جوه المتصفح الداخلي، وأكمّل الدخول "
                "بنفسي. لو ظهر كود تحقق بوقف وأطلب منك الكود.", size=11, color=MUTED),
        *rows]))]
    if not st["platform"]:
        items.append(ft.Text("اختار منصة من القائمة عشان أبدأ.", size=11, color=MUTED))
        return items
    name = st["platform"]
    key = linked_key(name)
    creds = accounts.get(key) or {}
    saved_user = creds.get("user") or creds.get("channel") or creds.get("chat") or ""
    detail = [
        ft.Text(f"المنصة: {plat_name(name)}", size=13, weight=ft.FontWeight.BOLD),
        ft.Text("الدخول بيحصل على صفحة المنصة نفسها جوه المتصفح الداخلي. مفيش أي بيانات "
                "بتتبعت للسيرفر، والباسورد بيتخزن مشفّر على الجهاز بس.",
                size=10, color=MUTED),
        ft.TextField(label="اسم المستخدم أو الإيميل", data="linker-user", text_size=12,
                     value=st["user"] or saved_user,
                     on_change=lambda e: st.__setitem__("user", e.control.value or "")),
        ft.Text("مش هكتب اسم مستخدم ولا باسورد ولا كود تحقق بالنيابة عنك: أنا أفتح صفحة "
                "الدخول الرسمية وأوقف عند شاشة الدخول، وانت اللي تسجّل.", size=10,
                color="#FFC531"),
        ft.Row([
            ft.ElevatedButton("افتح صفحة الدخول", icon=ft.Icons.OPEN_IN_BROWSER,
                              data="linker-open-only", on_click=lambda e: linker_open_only()),
            ft.TextButton("انسخ تقرير المشكلة", icon=ft.Icons.COPY, data="linker-report",
                          on_click=lambda e: linker_copy_report()),
            ft.ElevatedButton("تحقق من الجلسة", icon=ft.Icons.VERIFIED, data="linker-check",
                              on_click=lambda e: linker_check()),
        ], wrap=True),
    ]
    detail.append(box(ft.Column([
        title("أدوات المنصة", ft.Icons.OPEN_IN_BROWSER),
        ft.Text("بفتح المنصة في تاب جوه المتصفح، بقرأ الصفحة وألخّصها، وبنفّذ إجراء بعد "
                "ما توافق عليه — مفيش حاجة بتتنفذ لوحدها.", size=10, color=MUTED),
        ft.Row([
            ft.ElevatedButton("افتح تاب", icon=ft.Icons.TAB, data="manager-open",
                              on_click=lambda e: manager_open()),
            ft.ElevatedButton("اقرأ ولخّص", icon=ft.Icons.ARTICLE, data="manager-read",
                              disabled=st["busy"], on_click=lambda e: manager_read()),
        ], wrap=True),
        ft.Row([
            ft.ElevatedButton("منشور", icon=ft.Icons.POST_ADD, data="manager-draft-publish",
                              on_click=lambda e: manager_draft("publish")),
            ft.ElevatedButton("رد على تعليق", icon=ft.Icons.REPLY, data="manager-draft-reply",
                              on_click=lambda e: manager_draft("reply")),
            ft.ElevatedButton("جدولة", icon=ft.Icons.SCHEDULE, data="manager-draft-schedule",
                              on_click=lambda e: manager_draft("schedule")),
            ft.ElevatedButton("حذف", icon=ft.Icons.DELETE_OUTLINE, data="manager-draft-delete",
                              on_click=lambda e: manager_draft("delete")),
        ], wrap=True),
        *([ft.Column([ft.Text(st["page"].get("title", ""), size=12,
                              weight=ft.FontWeight.BOLD, data="manager-title"),
                      ft.Text(st["page"].get("url", ""), size=10, color=MUTED),
                      ft.Text(st["summary"], size=11, data="manager-summary")])]
          if st.get("summary") else []),
        *([ft.Column([
            ft.Text("مسودة الإجراء (لسه ما اتنفذتش):", size=11, color="#FFC531"),
            ft.TextField(label="النص", data="manager-draft-text", multiline=True,
                         min_lines=2, value=st["draft"]["text"],
                         on_change=lambda e: st["draft"].__setitem__(
                             "text", e.control.value or "")),
            *([ft.TextField(label="الميعاد (YYYY-MM-DD HH:MM)",
                            data="manager-draft-when", value=st["draft"]["when"],
                            on_change=lambda e: st["draft"].__setitem__(
                                "when", e.control.value or ""))]
              if st["draft"]["kind"] == "schedule" else []),
            ft.Row([
                ft.ElevatedButton("نفّذ", icon=ft.Icons.PLAY_ARROW, data="manager-execute",
                                  bgcolor="#14503F", color="#FFFFFF", disabled=st["busy"],
                                  on_click=lambda e: manager_execute()),
                ft.ElevatedButton("إلغاء", icon=ft.Icons.CLOSE, data="manager-cancel",
                                  on_click=lambda e: (st.update(draft=None), render())),
            ], wrap=True),
            *([ft.Text(st["draft"]["done"], size=11, color=GREEN)] if st["draft"]["done"]
              else []),
        ])] if st.get("draft") else []),
        *([ft.Text(st["result"], size=11, color=CYAN, data="manager-result")]
          if st.get("result") else []),
    ])))
    if st["error"]:
        detail.append(ft.Text(st["error"], size=12, color="#FF6B7A", data="linker-error"))
    if st["done"]:
        detail.append(ft.Text(st["done"], size=12, color=GREEN, data="linker-done"))
    if st["log"]:
        detail.append(box(ft.Column([ft.Text("الخطوات:", size=11, color=MUTED),
                                     *[ft.Text(line, size=11, data="linker-log")
                                       for line in st["log"]]])))
    items.append(box(ft.Column(detail)))
    return items



def read_error(name, message):
    """رسالة أوضح للمنصات اللي بترفض القراءة المباشرة (فيسبوك/إنستجرام/رامبل)."""
    why = SESSION_WHY.get(name)
    return why + " استخدم «اقرأ الرقم من المتصفح»." if why else message


def session_panel(key, stats, errors):
    """كارت «اقرأ الرقم من المتصفح» للحسابات اللي منصتها بترفض القراءة المباشرة."""
    name = base(key)
    if name not in SESSION_READ:
        return []

    def read(e):
        def work():
            try:
                stats[key] = {**(stats.get(key) or {}),
                              **session_read(name, accounts.get(key) or {})}
                errors.pop(key, None)
                page.client_storage.set("stats", stats)
                notify("اتقرأ من المتصفح: {:,} متابع".format(stats[key].get("followers", 0)))
            except (ValueError, OSError) as error:
                notify(str(error))
            finally:
                render()

        page.run_thread(work)

    return [box(ft.Column([
        ft.Text(SESSION_WHY[name], size=11, color="#FFC531", rtl=True),
        ft.Text(SESSION_HOW, size=11, color=MUTED, rtl=True),
        ft.ElevatedButton("اقرأ الرقم من المتصفح", icon=ft.Icons.PUBLIC,
                          data=f"session-read-{key}", bgcolor=BLUE, color="#FFFFFF",
                          on_click=read)]))]


# ---------- قراءة من جلسة المتصفح الداخلي ----------
# فيسبوك وإنستجرام ورامبل بيرفضوا أي قراءة من برنامج أو سيرفر (لوجين وول / Cloudflare)،
# فبنقرا الرقم من الصفحة نفسها في نافذة المتصفح بجلسة محمد — من غير أي دخول بالنيابة عنه.
SESSION_READ = {
    "instagram": ("https://www.instagram.com/{}", r"([\d.,]+[KMB]?)\s*(?:متابع|followers)"),
    "facebook": ("https://www.facebook.com/{}", r"([\d.,]+[KMB]?)\s*(?:متابع|followers)"),
    "rumble": ("https://rumble.com/c/{}", r"([\d.,]+[KMB]?)\s*[Ff]ollowers"),
}
SESSION_WHY = {
    "instagram": "إنستجرام بيرفض أي قراءة من غير جلسة دخول (لوجين وول، مش rate limit).",
    "facebook": "فيسبوك بيرفض القراءة العامة، ومحتاج توكن صفحة أو جلسة دخول.",
    "rumble": "رامبل ورا حماية Cloudflare وبيرفض الطلبات من أي برنامج.",
}
SESSION_HOW = ("افتح الحساب في المتصفح الداخلي وسجّل دخولك بنفسك مرة واحدة، وبعدها "
               "«اقرأ الرقم من المتصفح» بياخد الرقم من الصفحة اللي قدامك.")


def shared_show(key, info, known=False, hidden=False, mine=False):
    """هل تظهر منصة من الملف المشترك؟ اللي بتتقري من المتصفح تظهر حتى بدون رقم."""
    return (known and not hidden and not mine
            and not (info.get("followers") is None and key not in SESSION_READ))


def session_handle(name, creds):
    """اسم الحساب أو الرابط من بيانات الربط."""
    creds = creds or {}
    if name == "facebook" and creds.get("url"):
        return creds["url"]
    for field in ("user", "channel", "chat", "url"):
        value = (creds.get(field) or "").strip()
        if value:
            return value.split("?")[0].rstrip("/").split("/")[-1].lstrip("@")
    return ""


def session_count(text):
    """'2,234' أو '1.2K' إلى رقم."""
    found = re.search(r"([\d][\d,.]*)\s*([KMB])?", text or "")
    if not found:
        raise ValueError("مش لاقي رقم في الصفحة")
    scale = {None: 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[found[2]]
    return int(round(float(found[1].replace(",", "")) * scale))


def session_read(name, creds):
    """يقرا عدد المتابعين من الصفحة المفتوحة في نافذة المتصفح الداخلي."""
    if name not in SESSION_READ:
        raise ValueError("المنصة دي مش محتاجة قراءة من المتصفح")
    template, pattern = SESSION_READ[name]
    handle = session_handle(name, creds)
    if not handle:
        raise ValueError("محتاج رابط الحساب أو اسم المستخدم في الربط الأول")
    url = handle if str(handle).startswith("http") else template.format(handle)
    if not browser_window.available():
        raise browser_window.WindowError(
            "محرك المتصفح (WebView2) مش متاح على الجهاز — القراءة من المتصفح محتاجة نسخة ويندوز")
    browser_window.open_window(url, "قراءة " + plat_name(name))
    time.sleep(4)
    data = browser_window.read_page()
    text = ((data.get("text") or "") + " " + (data.get("title") or ""))
    lowered = text.lower()
    if any(word in lowered for word in ("just a moment", "verify you are human",
                                        "log in", "sign in", "تسجيل الدخول")):
        app_log.log("session.expired", platform=name)
        raise ValueError("الجلسة انتهت — " + SESSION_WHY.get(name, "") + " " + SESSION_HOW)
    found = re.search(pattern, text)
    if not found:
        raise ValueError("مش لاقي عدد المتابعين في الصفحة — اتأكد إنك مسجّل دخول "
                         "وإن الصفحة بتاعة الحساب الصح")
    app_log.log("session.read", platform=name, followers=session_count(found[1]))
    return {"followers": session_count(found[1])}


# ---------- الشات الطولي: رسائل بتتحرك في النص وخانة كتابة ملزوقة تحت ----------
BUBBLE_TEXT = 13

NEED_KEY_TEXT = "محتاج مفتاح Gemini أو OpenAI — من مكتبة البلجنات > مزوّدات AI"


def free_text_reply(system, text, past=None):
    """رد مجاني بدون مفتاح من Pollinations — fallback للشات لما مفيش مفتاح.

    بيرجّع النص، أو "" لو الخدمة رفضت (حد الـ٤٥ ثانية أو الشبكة).
    """
    try:
        from providers import PROVIDERS
        turns = [(r, t) for r, t in (past or [])] + [("user", text)]
        reply = PROVIDERS["pollinations"].chat({"key": ""}, system, turns)
        return (reply or "").strip()
    except Exception as error:  # noqa: BLE001 - أي فشل معناه: نرجع لتنبيه المفتاح
        app_log.log("chat.free.error", error=str(error)[:160])
        return ""


def chat_answer(key, provider, system, text, past, model):
    """رد حقيقي من المزوّد بمفتاح المستخدم — مفيش أي رد بديل ولا قالب جاهز.

    بيرجّع (الحالة، النص، المزوّد، سطر التفاصيل): ok / need_key / error.
    """
    when = datetime.now().strftime("%H:%M")
    if not key:
        free = free_text_reply(system, text, past)
        if free:
            app_log.log("chat.reply", provider="pollinations-free", chars=len(free))
            return ("ok", free, "Pollinations (مجاني — بدون مفتاح)",
                    "المزوّد: Pollinations مجاني · %s" % when)
        return ("need_key", NEED_KEY_TEXT, provider, "")
    try:
        app_log.log("chat.call", provider=provider, model=model or "default",
                    history=len(past or []), prompt=(text or "")[:80])
        reply = ai_request(key, system, text, provider, past, model)
    except ValueError as error:
        app_log.log("chat.error", provider=provider, error=str(error))
        return ("error", "مفيش رد من " + provider + ": " + str(error), provider, "")
    except Exception as error:  # noqa: BLE001 - أي عطل غير متوقع بيتكتب بالحرف
        why = str(error) or type(error).__name__
        app_log.log("chat.error", provider=provider, error=why)
        return ("error", "مفيش رد من " + provider + ": " + why, provider, "")
    app_log.log("chat.reply", provider=provider, chars=len(reply or ""))
    return ("ok", reply, provider, "المزوّد: %s · %s" % (provider, when))


def append_reply(chat, result):
    """يضيف رد الشات، ويمنع تكرار نفس تنبيه «مفيش مفتاح» في كل رسالة."""
    kind = (result or ("error",))[0]
    if kind == "need_key":
        state["need_key"] = True
        return False
    if kind == "error":
        text = result[1] if len(result) > 1 else ""
        if chat and chat[-1][0] == "error" and len(chat[-1]) > 1 and chat[-1][1] == text:
            return False
    else:
        state.pop("need_key", None)
    chat.append(result)
    return True


def need_key_banner():
    """تنبيه واحد فوق الشات لما مفيش مفتاح، والإرسال متوقف لحد ما يتحط."""
    if not state.get("need_key"):
        return None
    return box(ft.Column([
        ft.Text(NEED_KEY_TEXT, size=12, color="#FFD166"),
        ft.Row([ft.ElevatedButton("حط مفتاح", icon=ft.Icons.KEY, data="chat-need-key",
                                  bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: open_providers()),
                ft.Text("الإرسال متوقف لحد ما يتحط مفتاح.", size=10, color=MUTED)],
               spacing=8)], spacing=4))


def chat_bubble(text, mine=False, who="", note="", kind="", provider=""):
    """فقاعة رسالة واحدة: رسائلي يمين بلون أزرق، والباقي شمال على كارت."""
    lines = []
    if who and not mine:
        lines.append(ft.Text(who, size=10, color=CYAN, weight=ft.FontWeight.BOLD))
    lines.append(ft.Text(text or "", size=BUBBLE_TEXT, selectable=True,
                         color="#FFFFFF" if mine else "#E7EDFF"))
    if kind == "ok" and provider:
        lines.append(ft.Text("المزوّد: " + provider, size=9, color=MUTED))
    if kind in ("need_key", "error"):
        lines.append(ft.OutlinedButton("حط مفتاح", icon=ft.Icons.KEY, data="chat-open-library",
                                       on_click=lambda e: open_providers()))
    if note:
        lines.append(ft.Text(note, size=9, color="#CBD6FF" if mine else MUTED))
    return ft.Row([ft.Container(
        ft.Column(lines, spacing=2, tight=True),
        bgcolor=BLUE if mine else CARD, padding=ft.padding.symmetric(9, 12),
        border_radius=ft.border_radius.only(top_left=16, top_right=16,
                                           bottom_left=4 if mine else 16,
                                           bottom_right=16 if mine else 4),
        border=None if mine else ft.border.all(1, LINE))],
        alignment=ft.MainAxisAlignment.END if mine else ft.MainAxisAlignment.START)


def chat_composer(field, send, hint=""):
    """خانة الكتابة: شريط ملزوق في آخر الصفحة، مش في نصها."""
    return ft.Container(
        ft.Column([*([ft.Text(hint, size=10, color=MUTED)] if hint else []),
                   ft.Row([field, send], spacing=8,
                          vertical_alignment=ft.CrossAxisAlignment.CENTER)], spacing=4),
        bgcolor="#0A0F35", border=ft.border.all(1, LINE), border_radius=14,
        padding=ft.padding.symmetric(8, 10), data="chat-composer")


def chat_page(head, messages, composer, height=None,
              empty="لسه مفيش رسائل — اكتب الأول تحت."):
    """صفحة شات طولية: رأس فوق، رسائل بتتحرك في النص، وخانة الكتابة تحت خالص.

    height=None: تاخد طول الصفحة كلها. رقم: كارت بطول ثابت جوه صفحة أطول منه.
    """
    stream = ft.Column(messages or [ft.Text(empty, size=11, color=MUTED)],
                       spacing=8, scroll=ft.ScrollMode.AUTO, expand=True, auto_scroll=True)
    inner = ft.Column([*head, ft.Container(stream, expand=True), composer],
                      spacing=8, expand=True)
    if height:  # كارت شات جوه صفحة فيها حاجات تانية
        return ft.Container(ft.Container(inner, padding=ft.padding.all(12)), height=height,
                            bgcolor="#0A0F35", border=ft.border.all(1, LINE),
                            border_radius=16, data="chat-page")
    return ft.Column(inner.controls, spacing=8, expand=True, data="chat-page")


def home_chat():
    """محادثة المساعدين كعمود على يسار الرئيسية — نفس محادثة شاشة المساعد."""
    chat = state.setdefault("chat", [])
    provider = page.client_storage.get("ai_provider") or (
        "claude" if page.client_storage.get("ai_key") else "gemini")
    key = page.client_storage.get(KEY_NAME[provider]) or (
        "local" if provider == "ollama" else None)

    def ask(text):
        text = (text or "").strip()
        if not text or state["chat_busy"] or state.get("need_key"):
            return
        past = list(chat)
        chat.append(("user", text))
        state["chat_busy"] = True
        render()

        def work():
            try:
                append_reply(chat, chat_answer(key, provider, assistant_system(), text,
                                               past[-10:], model_of(provider)))
            finally:
                state["chat_busy"] = False
                render()

        page.run_thread(work)

    field = ft.TextField(hint_text="اكتب سؤالك...", expand=True, data="home-chat-input",
                         text_size=12, border_radius=12, filled=True, bgcolor="#0A0F35",
                         on_submit=lambda e: ask(e.control.value))
    send = ft.IconButton(ft.Icons.SEND, data="home-chat-send", bgcolor=PURPLE,
                         icon_color="#FFFFFF", tooltip="ابعت",
                         disabled=bool(state.get("need_key")),
                         on_click=lambda e: ask(field.value))
    head = [ft.Row([ft.Icon(ft.Icons.SMART_TOY, color=CYAN, size=18),
                    ft.Text("محادثة المساعدين", size=14, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    ft.IconButton(ft.Icons.OPEN_IN_FULL, icon_size=16, tooltip="الشات كامل",
                                  data="home-chat-full",
                                  on_click=lambda e: open_assistant())])]
    if state["chat_busy"]:
        head.append(ft.ProgressBar(color=PURPLE))
    if need_key_banner():
        head.append(need_key_banner())
    messages = [chat_bubble(chat_item[1], mine=(chat_item[0] == "user"),
                            kind=chat_item[0],
                            provider=chat_item[2] if len(chat_item) > 2 else "",
                            note=chat_item[3] if len(chat_item) > 3 else "")
                for chat_item in chat[-14:]]
    if not chat:
        messages = [ft.Text("اسألني عن أرقامك، أو اطلب خطة أو منشورات جاهزة.",
                            size=11, color=MUTED),
                    ft.Row([ft.OutlinedButton(q, data="home-chat-chip",
                                              on_click=lambda e, q=q: ask(q))
                            for q in ("ما أفضل منصة نمواً؟", "اقترح 3 منشورات")]
                           , wrap=True, spacing=6)]
    try:
        height = max(420, int(page.height or 0) - 210)
    except (TypeError, ValueError):
        height = 560
    return chat_page(head, messages, chat_composer(field, send), height=height)



# ======================= الاستوديو: ميديا · مايك · كاميرا · تسجيل =======================

def ffmpeg_path():
    """مسار ffmpeg: المرفق مع التطبيق، أو المثبّت في AppData، أو اللي في PATH."""
    local = os.path.join(store.folder(), "ffmpeg", "ffmpeg.exe")
    if os.path.exists(local):
        return local
    found = shutil.which("ffmpeg")
    if found:
        return found
    beside = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
    return beside if os.path.exists(beside) else None


FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def install_ffmpeg(e=None):
    """ينزّل ffmpeg مرة واحدة في AppData (مش في مجلد التثبيت) عشان التسجيل يشتغل."""
    def work():
        try:
            target = os.path.join(store.folder(), "ffmpeg")
            os.makedirs(target, exist_ok=True)
            with httpx.stream("GET", FFMPEG_URL, follow_redirects=True, timeout=120) as got:
                data = b"".join(got.iter_bytes())
            archive = zipfile.ZipFile(io.BytesIO(data))
            for member in archive.namelist():
                if member.endswith("/bin/ffmpeg.exe"):
                    with archive.open(member) as src, \
                            open(os.path.join(target, "ffmpeg.exe"), "wb") as out:
                        out.write(src.read())
                    break
            notify("تم تثبيت ffmpeg" if ffmpeg_path() else "تعذر تثبيت ffmpeg")
        except Exception as error:
            notify("تعذر تنزيل ffmpeg: " + (str(error) or type(error).__name__))
        render()

    notify("بينزّل ffmpeg (~90 ميجا)...")
    page.run_thread(work)


def devices(kind):
    """أجهزة الصوت/الصورة من ffmpeg dshow: [(الاسم)] — فاضي لو مش متاح."""
    exe = ffmpeg_path()
    if not exe:
        return []
    try:
        done = subprocess.run([exe, "-hide_banner", "-list_devices", "true",
                               "-f", "dshow", "-i", "dummy"],
                              capture_output=True, text=True, timeout=20)
        text = (done.stderr or "") + (done.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return []
    names, inside = [], False
    for line in text.splitlines():
        if "DirectShow" in line and "devices" in line:
            inside = True
            continue
        if not inside:
            continue
        if f"({kind})" in line:
            part = line.split('"')
            if len(part) > 1:
                names.append(part[1])
    return names


def media_delete(item):
    try:
        path = item.get("path") or ""
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass
    items = [x for x in store.load_media() if x.get("id") != item.get("id")]
    store.save_media(items)


# ---------- التسجيل: الشاشة، التعليق الصوتي، صوت تطبيق تاني ----------
REC = {}


def _flags():
    return 0x08000000 if sys.platform.startswith("win") else 0


def rec_active(key):
    proc = REC.get(key)
    return bool(proc and proc.poll() is None)


def rec_stop(key, wait=20):
    """يقفل تسجيل ffmpeg بلطف (q) عشان الملف يتقفل صح، ويرجّع مساره."""
    proc = REC.pop(key, None)
    if not proc:
        return ""
    try:
        if proc.stdin:
            proc.stdin.write(b"q")
            proc.stdin.flush()
        proc.wait(timeout=wait)
    except (OSError, ValueError, subprocess.SubprocessError):
        try:
            proc.kill()
        except (OSError, subprocess.SubprocessError):
            pass
    return getattr(proc, "rec_path", "")


def rec_spawn(key, cmd, out):
    """يشغّل ffmpeg في الخلفية ويكتب الملف على out."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    proc = subprocess.Popen(cmd + [out], stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=_flags())
    proc.rec_path = out
    REC[key] = proc
    return proc


def ffmpeg_box():
    """بلوك التثبيت لو ffmpeg مش موجود."""
    return [box(ft.Column([
        ft.Text("التسجيل محتاج ffmpeg", size=14, weight=ft.FontWeight.BOLD),
        ft.Text("التطبيق بينزّله مرة واحدة في مجلد البيانات (مش جوّه التطبيق).",
                size=11, color=MUTED),
        ft.ElevatedButton("ثبّت ffmpeg", icon=ft.Icons.DOWNLOAD, data="ffmpeg-install",
                          bgcolor=GREEN, color="#0B1020", on_click=install_ffmpeg)],
        spacing=8))]


def audio_devices():
    return devices("audio")


def device_picker(label, value, options, data):
    return ft.Dropdown(label=label, value=value or None, data=data, width=430,
                       options=[ft.dropdown.Option(key=name, text=name) for name in options])


def screen_recorder():
    """تسجيل الشاشة أو نافذة مع صوت المايك — gdigrab على ويندوز."""
    if not ffmpeg_path():
        return ffmpeg_box()
    cfg = state.setdefault("screen_rec", {"target": "screen", "title": "", "mic": "",
                                          "fps": 30, "out": "", "note": ""})
    found = audio_devices()
    if cfg["mic"] and cfg["mic"] not in found:
        cfg["mic"] = ""
    if not cfg["mic"] and found:
        cfg["mic"] = found[0]
    running = rec_active("screen")

    def pick_target(value):
        cfg["target"] = value
        render()

    def start(e=None):
        if rec_active("screen"):
            return
        if cfg["target"] == "window" and not (cfg["title"] or "").strip():
            notify("اكتب اسم النافذة الأول (زي: Chrome)")
            return
        out = os.path.join(store.media_folder(),
                           f"screen-{datetime.now():%Y%m%d-%H%M%S}.mp4")
        cmd = [ffmpeg_path(), "-y", "-hide_banner", "-f", "gdigrab",
               "-framerate", str(cfg["fps"]),
               "-i", "desktop" if cfg["target"] == "screen" else f"title={cfg['title'].strip()}"]
        if cfg["mic"]:
            cmd += ["-f", "dshow", "-i", f"audio={cfg['mic']}"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
        if cfg["mic"]:
            cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
        try:
            rec_spawn("screen", cmd, out)
            cfg["out"] = out
            cfg["note"] = "بيسجّل..."
            notify("بدأ التسجيل — «وقف التسجيل» أو Ctrl+Shift+R")
        except (OSError, subprocess.SubprocessError) as error:
            cfg["note"] = ""
            notify("تعذر بدء التسجيل: " + str(error))
        render()

    def stop(e=None):
        path = rec_stop("screen")
        cfg["note"] = ""
        if path and os.path.isfile(path) and os.path.getsize(path) > 1024:
            store.add_media({"kind": "video", "path": path,
                             "prompt": "تسجيل شاشة" if cfg["target"] == "screen"
                                       else f"تسجيل نافذة: {cfg['title'].strip()}"})
            notify("التسجيل اتحفظ في مكتبة الميديا")
        else:
            notify("التسجيل وقف من غير ملف — جرّب تاني")
        render()

    def hotkey(e):
        if getattr(e, "ctrl", False) and getattr(e, "shift", False) \
                and (getattr(e, "key", "") or "").lower() == "r":
            stop() if rec_active("screen") else start()

    try:
        page.on_keyboard_event = hotkey
    except Exception:  # noqa: BLE001 - المتصفح الداخلي مش دايمًا بيدعم الاختصارات
        pass

    rows = [ft.Row([ft.Icon(ft.Icons.DESKTOP_WINDOWS, color=CYAN),
                    ft.Text("تسجيل الشاشة أو نافذة", size=18, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    ft.Text("Ctrl+Shift+R للبدء والوقف", size=10, color=MUTED)]),
            ft.Row([ft.ElevatedButton("الشاشة كلها", icon=ft.Icons.DESKTOP_WINDOWS,
                                      data="rec-screen", expand=1,
                                      bgcolor=BLUE if cfg["target"] == "screen" else CARD,
                                      color="#FFFFFF", on_click=lambda e: pick_target("screen")),
                    ft.ElevatedButton("نافذة معيّنة", icon=ft.Icons.WINDOW,
                                      data="rec-window", expand=1,
                                      bgcolor=BLUE if cfg["target"] == "window" else CARD,
                                      color="#FFFFFF", on_click=lambda e: pick_target("window"))],
                   spacing=8)]
    if cfg["target"] == "window":
        rows.append(ft.TextField(label="اسم النافذة (زي Chrome)", value=cfg["title"],
                                 data="rec-title", rtl=True, width=430,
                                 on_change=lambda e: state["screen_rec"].update(title=e.control.value)))
    rows.append(device_picker("صوت المايك", cfg["mic"], found, "rec-mic"))
    rows.append(ft.Row([ft.Dropdown(label="الإطارات", value=str(cfg["fps"]), data="rec-fps",
                                    width=130,
                                    options=[ft.dropdown.Option(key=str(x), text=f"{x} fps")
                                             for x in (15, 30, 60)],
                                    on_change=lambda e: state["screen_rec"].update(
                                        fps=int(e.control.value or 30))),
                        ft.Text(f"{len(found)} جهاز صوت", size=11, color=MUTED)],
                       spacing=12))
    rows.append(ft.Row([
        ft.ElevatedButton("ابدأ التسجيل", icon=ft.Icons.FIBER_MANUAL_RECORD, data="rec-start",
                          bgcolor="#B3261E" if not running else CARD, color="#FFFFFF",
                          on_click=start, disabled=running),
        ft.ElevatedButton("وقف التسجيل", icon=ft.Icons.STOP, data="rec-stop",
                          bgcolor=GREEN if running else CARD, color="#0B1020",
                          on_click=stop, disabled=not running)], spacing=8))
    if not found:
        rows.append(ft.Text("مفيش مايك ظاهر — التسجيل هيشتغل من غير صوت. "
                            "وصّل مايك وحدّث.", size=11, color="#FFC531"))
    if cfg["out"]:
        rows.append(ft.Text("آخر ملف: " + os.path.basename(cfg["out"]), size=11, color=MUTED))
    rows.append(ft.Text("الفيديو بيتحفظ في مكتبة الميديا (AppData) وبيفضل بعد التحديث.",
                        size=11, color=MUTED))
    return rows


def voice_over():
    """تعليق صوتي: تسجّل صوتك على فيديو من المكتبة والتطبيق يدمجهم بـffmpeg."""
    if not ffmpeg_path():
        return ffmpeg_box()
    videos = [x for x in store.load_media()
              if (x.get("kind") or "") == "video" and os.path.isfile(x.get("path") or "")]
    cfg = state.setdefault("voice_rec", {"video": "", "mic": "", "voice": "", "note": ""})
    found = audio_devices()
    if cfg["mic"] and cfg["mic"] not in found:
        cfg["mic"] = ""
    if not cfg["mic"] and found:
        cfg["mic"] = found[0]
    names = [os.path.basename(v.get("path") or "") for v in videos]
    if cfg["video"] not in names:
        cfg["video"] = names[0] if names else ""
    paths = {os.path.basename(v.get("path") or ""): v.get("path") for v in videos}
    recording = rec_active("voice")

    def record(e=None):
        if rec_active("voice"):
            return
        if not cfg["mic"]:
            notify("اختار مايك الأول")
            return
        out = os.path.join(store.media_folder(),
                           f"voice-{datetime.now():%Y%m%d-%H%M%S}.wav")
        try:
            rec_spawn("voice", [ffmpeg_path(), "-y", "-hide_banner", "-f", "dshow",
                                "-i", f"audio={cfg['mic']}", "-ac", "1", "-ar", "44100"], out)
            cfg["voice"] = ""
            cfg["note"] = "بيسجّل التعليق..."
            notify("بدأ تسجيل التعليق — «وقف التعليق» لما تخلص")
        except (OSError, subprocess.SubprocessError) as error:
            notify("تعذر التسجيل: " + str(error))
        render()

    def stop(e=None):
        path = rec_stop("voice")
        cfg["note"] = ""
        if path and os.path.isfile(path) and os.path.getsize(path) > 1024:
            cfg["voice"] = path
            notify("التعليق اتسجل — دوس «ادمج مع الفيديو»")
        else:
            notify("مفيش صوت اتسجل — جرّب تاني")
        render()

    def merge(e=None):
        video = paths.get(cfg["video"])
        if not (video and cfg["voice"] and os.path.isfile(cfg["voice"])):
            notify("اختار فيديو وسجّل تعليق الأول")
            return
        out = os.path.join(store.media_folder(),
                           f"voiced-{datetime.now():%Y%m%d-%H%M%S}.mp4")

        def work():
            try:
                done = subprocess.run(
                    [ffmpeg_path(), "-y", "-hide_banner", "-i", video,
                     "-i", cfg["voice"], "-map", "0:v:0", "-map", "1:a:0",
                     "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out],
                    capture_output=True, timeout=600)
                if done.returncode == 0 and os.path.isfile(out):
                    store.add_media({"kind": "video", "path": out,
                                     "prompt": f"تعليق صوتي على {cfg['video']}"})
                    notify("الفيديو بالتعليق اتحفظ في مكتبة الميديا")
                else:
                    notify("الدمج فشل: " + (done.stderr or b"").decode("utf-8", "ignore")[-160:])
            except (OSError, subprocess.SubprocessError) as error:
                notify("الدمج فشل: " + str(error))
            render()

        notify("بيدمج الصوت مع الفيديو...")
        page.run_thread(work)

    rows = [ft.Row([ft.Icon(ft.Icons.RECORD_VOICE_OVER, color=CYAN),
                    ft.Text("تعليق صوتي على فيديو", size=18, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    ft.Text(f"{len(videos)} فيديو في المكتبة", size=11, color=MUTED)]),
            ft.Dropdown(label="الفيديو", value=cfg["video"] or None, data="vo-video",
                        width=430,
                        options=[ft.dropdown.Option(key=name, text=name) for name in names],
                        on_change=lambda e: state["voice_rec"].update(video=e.control.value)),
            device_picker("مايك التعليق", cfg["mic"], found, "vo-mic"),
            ft.Row([ft.ElevatedButton("سجّل التعليق", icon=ft.Icons.MIC, data="vo-record",
                                      bgcolor="#B3261E" if not recording else CARD,
                                      color="#FFFFFF", on_click=record, disabled=recording),
                    ft.ElevatedButton("وقف التعليق", icon=ft.Icons.STOP, data="vo-stop",
                                      bgcolor=GREEN if recording else CARD, color="#0B1020",
                                      on_click=stop, disabled=not recording),
                    ft.ElevatedButton("ادمج مع الفيديو", icon=ft.Icons.MERGE_TYPE,
                                      data="vo-merge", bgcolor=BLUE, color="#FFFFFF",
                                      on_click=merge)], spacing=8)]
    if cfg["voice"]:
        rows.append(ft.Text("تعليق جاهز: " + os.path.basename(cfg["voice"]),
                            size=11, color=GREEN))
    if not videos:
        rows.append(ft.Text("مفيش فيديو في المكتبة — سجّل فيديو من الكاميرا أو الشاشة الأول.",
                            size=11, color="#FFC531"))
    if not found:
        rows.append(ft.Text("مفيش مايك ظاهر. وصّل مايك وحدّث.", size=11, color="#FFC531"))
    rows.append(ft.Text("الصوت بيتحط على الفيديو من غير إعادة ترميز للصورة (سريع ونفس الجودة).",
                        size=11, color=MUTED))
    return rows


def app_audio():
    """تسجيل صوت تطبيق تاني: Stereo Mix أو كابل صوتي وهمي على ويندوز."""
    if not ffmpeg_path():
        return ffmpeg_box()
    cfg = state.setdefault("app_rec", {"device": "", "note": ""})
    every = audio_devices()
    loops = [name for name in every
             if any(word in name.lower() for word in
                    ("stereo", "loopback", "what u hear", "mix", "cable output"))]
    if cfg["device"] not in loops:
        cfg["device"] = loops[0] if loops else ""
    recording = rec_active("app")

    def open_sound(e=None):
        try:
            if sys.platform.startswith("win"):
                os.startfile("ms-settings:sound")  # noqa: S606 - إعدادات ويندوز
            else:
                notify("الإعداد ده على ويندوز بس")
        except OSError:
            notify("افتح إعدادات الصوت: System > Sound")

    def start(e=None):
        if rec_active("app"):
            return
        if not cfg["device"]:
            notify("مفيش جهاز تسجيل صوت النظام — فعّل Stereo Mix الأول")
            return
        out = os.path.join(store.media_folder(),
                           f"appaudio-{datetime.now():%Y%m%d-%H%M%S}.m4a")
        try:
            rec_spawn("app", [ffmpeg_path(), "-y", "-hide_banner", "-f", "dshow",
                              "-i", f"audio={cfg['device']}", "-c:a", "aac",
                              "-b:a", "160k"], out)
            cfg["note"] = "بيسجّل صوت النظام..."
            notify("بدأ تسجيل صوت التطبيقات")
        except (OSError, subprocess.SubprocessError) as error:
            notify("تعذر التسجيل: " + str(error))
        render()

    def stop(e=None):
        path = rec_stop("app")
        cfg["note"] = ""
        if path and os.path.isfile(path) and os.path.getsize(path) > 1024:
            store.add_media({"kind": "audio", "path": path,
                             "prompt": "صوت تطبيق/النظام"})
            notify("الصوت اتحفظ في مكتبة الميديا")
        else:
            notify("التسجيل وقف من غير ملف — اتأكد إن فيه صوت شغال")
        render()

    rows = [ft.Row([ft.Icon(ft.Icons.GRAPHIC_EQ, color=CYAN),
                    ft.Text("تسجيل صوت تطبيق تاني", size=18, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    ft.Text(f"{len(loops)} جهاز نظام", size=11, color=MUTED)])]
    if loops:
        rows.append(device_picker("جهاز صوت النظام", cfg["device"], loops, "app-device"))
        rows.append(ft.Row([ft.ElevatedButton("ابدأ", icon=ft.Icons.FIBER_MANUAL_RECORD,
                                              data="app-start", bgcolor="#B3261E",
                                              color="#FFFFFF", on_click=start,
                                              disabled=recording),
                            ft.ElevatedButton("وقف", icon=ft.Icons.STOP, data="app-stop",
                                              bgcolor=GREEN if recording else CARD,
                                              color="#0B1020", on_click=stop,
                                              disabled=not recording)], spacing=8))
    else:
        rows.append(box(ft.Column([
            ft.Text("مفيش جهاز بيسجّل صوت النظام على الجهاز ده.", size=13,
                    weight=ft.FontWeight.BOLD),
            ft.Text("ويندوز بيسجّل صوت تطبيق تاني عن طريق Stereo Mix أو كابل صوتي وهمي. "
                    "فعّل «Stereo Mix» من إعدادات الصوت (Recording) واعمله Enable، "
                    "وبعدها ارجع للشاشة دي وهتلاقيه في القائمة.", size=11, color=MUTED),
            ft.ElevatedButton("افتح إعدادات الصوت", icon=ft.Icons.SETTINGS,
                              data="app-sound", bgcolor=BLUE, color="#FFFFFF",
                              on_click=open_sound)], spacing=6)))
        rows.append(ft.Text("ملاحظة: تسجيل صوت تطبيق واحد لوحده (Process Loopback) محتاج "
                            "ويندوز ١٠/١١ وAPI خاصة؛ التطبيق بيسجّل صوت النظام كله من "
                            "الجهاز الظاهري ده وبيقولك لو مش موجود.",
                            size=11, color=MUTED))
    if cfg["note"]:
        rows.append(ft.Text(cfg["note"], size=11, color=GREEN))
    return rows


def studio_view():
    """الاستوديو: مكتبة الميديا اللي بتتحفظ تلقائياً + إعدادات المايك والكاميرا والتسجيل."""
    seg = state.get("studio_seg") or "library"

    def go(name):
        state["studio_seg"] = name
        render()

    def seg_button(key, label, icon):
        return ft.ElevatedButton(label, icon=icon, data=f"studio-{key}", expand=1,
                                 bgcolor=BLUE if seg == key else CARD, color="#FFFFFF",
                                 on_click=lambda e, k=key: go(k))

    tabs = ft.Row([seg_button("library", "مكتبة الميديا", ft.Icons.PERM_MEDIA),
                   seg_button("mic", "المايك", ft.Icons.MIC),
                   seg_button("cam", "الكاميرا", ft.Icons.VIDEOCAM)], spacing=6)
    tabs2 = ft.Row([seg_button("screen", "تسجيل الشاشة", ft.Icons.DESKTOP_WINDOWS),
                    seg_button("voice", "تعليق صوتي", ft.Icons.RECORD_VOICE_OVER),
                    seg_button("app", "صوت تطبيق تاني", ft.Icons.GRAPHIC_EQ)], spacing=6)

    def library():
        kind = state.get("media_kind") or "image"
        query = (state.get("media_query") or "").strip().lower()
        items = [x for x in store.load_media()
                 if (x.get("kind") or "image") == kind]
        if query:
            items = [x for x in items
                     if query in (x.get("prompt") or "").lower()
                     or query in os.path.basename(x.get("path") or "").lower()]
        items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        rows = []
        for item in items[:60]:
            path = item.get("path") or ""
            exists = os.path.exists(path)
            thumb = (ft.Image(src=path, width=96, height=64, fit=ft.ImageFit.COVER,
                              border_radius=8) if kind == "image" and exists
                     else ft.Container(ft.Icon(ft.Icons.MOVIE, color=CYAN, size=28),
                                       width=96, height=64, bgcolor="#0A0F35",
                                       border_radius=8,
                                       alignment=ft.alignment.center))
            published = item.get("platform") or ""
            rows.append(ft.Container(ft.Row([
                thumb,
                ft.Column([ft.Text((item.get("prompt") or "بدون وصف")[:70], size=12,
                                   max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                           ft.Text(f"{item.get('created_at') or ''}"
                                   + (f" · اتنشر على {published}" if published else ""),
                                   size=10, color=MUTED)], spacing=2, expand=True),
                ft.IconButton(ft.Icons.REPLAY, tooltip="إعادة نشر", data=f"media-repost-{item['id']}",
                              on_click=lambda e, it=item: (open_publish(), notify("اختار المنصة واربط الصورة"))),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="حذف",
                              data=f"media-del-{item['id']}",
                              on_click=lambda e, it=item: (media_delete(it), render())),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=CARD, border_radius=14, padding=10,
                border=ft.border.all(1, LINE)))
        search = ft.TextField(hint_text="ابحث بالاسم أو الوصف...", data="media-search",
                              value=state.get("media_query") or "", text_size=12,
                              prefix_icon=ft.Icons.SEARCH,
                              on_change=lambda e: (state.update(media_query=e.control.value), render()))
        kinds = ft.Row([
            ft.ElevatedButton(f"صور ({sum(1 for x in store.load_media() if (x.get('kind') or 'image') == 'image')})",
                              data="media-images", expand=1,
                              bgcolor=BLUE if kind == "image" else CARD, color="#FFFFFF",
                              on_click=lambda e: (state.update(media_kind="image"), render())),
            ft.ElevatedButton(f"فيديو ({sum(1 for x in store.load_media() if x.get('kind') == 'video')})",
                              data="media-videos", expand=1,
                              bgcolor=BLUE if kind == "video" else CARD, color="#FFFFFF",
                              on_click=lambda e: (state.update(media_kind="video"), render()))], spacing=6)
        head = ft.Row([ft.Icon(ft.Icons.PERM_MEDIA, color=CYAN),
                       ft.Text("مكتبة الميديا", size=18, weight=ft.FontWeight.BOLD),
                       ft.Container(expand=True),
                       ft.Text(f"{len(items)} عنصر · الأحدث أولاً", size=11, color=MUTED)])
        if not rows:
            rows = [ft.Text("لسه مفيش حاجة هنا. أي صورة أو فيديو تولّده من التطبيق "
                            "بيتحفظ هنا تلقائياً.", size=12, color=MUTED)]
        return [head, kinds, search, *rows]

    def needs_ffmpeg():
        return ffmpeg_box()

    def mic():
        if not ffmpeg_path():
            return needs_ffmpeg()
        found = devices("audio")
        chosen = state.get("mic_device") or (found[0] if found else "")
        level = state.get("mic_level") or 0
        rows = [ft.Row([ft.Icon(ft.Icons.MIC, color=CYAN),
                        ft.Text("إعدادات المايك", size=18, weight=ft.FontWeight.BOLD),
                        ft.Container(expand=True),
                        ft.Text(f"{len(found)} جهاز إدخال", size=11, color=MUTED)]),
                ft.Dropdown(label="جهاز الإدخال", value=chosen or None, data="mic-device",
                            width=430,
                            options=[ft.dropdown.Option(key=name, text=name) for name in found],
                            on_change=lambda e: (state.update(mic_device=e.control.value),
                                                 render())),
                ft.Text("مستوى الصوت", size=12, color=MUTED),
                ft.ProgressBar(value=min(1, max(0, level)), color=GREEN, data="mic-meter"),
                ft.Row([ft.ElevatedButton("اقيس المستوى", icon=ft.Icons.GRAPHIC_EQ,
                                          data="mic-live", bgcolor=BLUE, color="#FFFFFF",
                                          on_click=lambda e: mic_measure(chosen)),
                        ft.ElevatedButton("جرّب ٥ ثواني", icon=ft.Icons.FIBER_MANUAL_RECORD,
                                          data="mic-try", bgcolor=PURPLE, color="#FFFFFF",
                                          on_click=lambda e: mic_test(chosen))], spacing=8)]
        if not found:
            rows.append(ft.Text("مفيش أجهزة إدخال ظاهرة. وصّل مايك وحدّث.", size=11, color="#FFC531"))
        return rows

    def mic_measure(device):
        exe = ffmpeg_path()
        if not (exe and device):
            notify("اختار جهاز مايك الأول")
            return

        def work():
            try:
                done = subprocess.run(
                    [exe, "-hide_banner", "-f", "dshow", "-i", f"audio={device}",
                     "-t", "1", "-af", "astats=metadata=1:reset=1",
                     "-f", "null", "-"], capture_output=True, text=True, timeout=25)
                peak = 0.0
                for line in (done.stderr or "").splitlines():
                    if "Peak level dB" in line:
                        try:
                            peak = max(peak, float(line.split(":")[-1]))
                        except ValueError:
                            pass
                state["mic_level"] = min(1.0, max(0.0, (peak + 60) / 60))
                notify("المستوى اتقاس")
            except (OSError, subprocess.SubprocessError) as error:
                notify("تعذر القياس: " + str(error))
            render()

        page.run_thread(work)

    def mic_test(device):
        exe = ffmpeg_path()
        if not (exe and device):
            notify("اختار جهاز مايك الأول")
            return
        target = os.path.join(store.media_folder(), f"mic-{datetime.now():%H%M%S}.wav")

        def work():
            try:
                subprocess.run([exe, "-y", "-hide_banner", "-f", "dshow",
                                "-i", f"audio={device}", "-t", "5", target],
                               capture_output=True, timeout=40)
                store.add_media({"kind": "audio", "path": target,
                                 "prompt": "تسجيل تجربة المايك ٥ ثواني"})
                notify("اتسجل ٥ ثواني — تلاقيه في مكتبة الميديا")
            except (OSError, subprocess.SubprocessError) as error:
                notify("تعذر التسجيل: " + str(error))
            render()

        page.run_thread(work)

    def cam():
        if not ffmpeg_path():
            return needs_ffmpeg()
        found = devices("video")
        chosen = state.get("cam_device") or (found[0] if found else "")
        shot = state.get("cam_shot")
        rows = [ft.Row([ft.Icon(ft.Icons.VIDEOCAM, color=CYAN),
                        ft.Text("إعدادات الكاميرا", size=18, weight=ft.FontWeight.BOLD),
                        ft.Container(expand=True),
                        ft.Text(f"{len(found)} كاميرا", size=11, color=MUTED)]),
                ft.Dropdown(label="الكاميرا", value=chosen or None, data="cam-device",
                            width=430,
                            options=[ft.dropdown.Option(key=name, text=name) for name in found],
                            on_change=lambda e: (state.update(cam_device=e.control.value),
                                                 render()))]
        if shot and os.path.exists(shot):
            rows.append(ft.Image(src=shot, height=220, fit=ft.BoxFit.CONTAIN, data="cam-preview"))
        else:
            rows.append(ft.Container(ft.Text("المعاينة هتظهر هنا", size=12, color=MUTED),
                                     height=160, bgcolor="#0A0F35", border_radius=12,
                                     alignment=ft.alignment.center))
        rows.append(ft.Row([
            ft.Dropdown(label="الدقة", value=state.get("cam_size") or "1280x720",
                        data="cam-size", expand=1,
                        options=[ft.dropdown.Option(key=s, text=s) for s in
                                 ("640x480", "1280x720", "1920x1080")],
                        on_change=lambda e: state.update(cam_size=e.control.value)),
            ft.Dropdown(label="الفريمات", value=state.get("cam_fps") or "30", data="cam-fps",
                        expand=1,
                        options=[ft.dropdown.Option(key=s, text=s + " fps")
                                 for s in ("15", "24", "30")],
                        on_change=lambda e: state.update(cam_fps=e.control.value))], spacing=8))
        rows.append(ft.Row([
            ft.ElevatedButton("معاينة", icon=ft.Icons.PREVIEW, data="cam-preview-btn",
                              bgcolor=BLUE, color="#FFFFFF",
                              on_click=lambda e: cam_snap(chosen)),
            ft.ElevatedButton("سجّل", icon=ft.Icons.FIBER_MANUAL_RECORD, data="cam-record",
                              bgcolor=PURPLE, color="#FFFFFF",
                              on_click=lambda e: cam_record(chosen))], spacing=8))
        if not found:
            rows.append(ft.Text("مفيش كاميرا ظاهرة.", size=11, color="#FFC531"))
        return rows

    def cam_snap(device):
        exe = ffmpeg_path()
        if not (exe and device):
            notify("اختار كاميرا الأول")
            return
        size = state.get("cam_size") or "1280x720"
        shot = os.path.join(store.media_folder(), "cam-preview.png")

        def work():
            try:
                subprocess.run([exe, "-y", "-hide_banner", "-f", "dshow",
                                "-i", f"video={device}", "-frames:v", "1",
                                "-s", size, shot], capture_output=True, timeout=30)
                state["cam_shot"] = shot
            except (OSError, subprocess.SubprocessError) as error:
                notify("تعذر المعاينة: " + str(error))
            render()

        page.run_thread(work)

    def cam_record(device):
        exe = ffmpeg_path()
        if not (exe and device):
            notify("اختار كاميرا الأول")
            return
        size = state.get("cam_size") or "1280x720"
        fps = state.get("cam_fps") or "30"
        target = os.path.join(store.media_folder(), f"cam-{datetime.now():%H%M%S}.mp4")

        def work():
            try:
                subprocess.run([exe, "-y", "-hide_banner", "-f", "dshow",
                                "-i", f"video={device}", "-t", "10", "-r", fps,
                                "-s", size, target], capture_output=True, timeout=60)
                store.add_media({"kind": "video", "path": target,
                                 "prompt": f"تسجيل كاميرا {size} {fps}fps"})
                notify("اتسجل ١٠ ثواني كاميرا — في مكتبة الميديا")
            except (OSError, subprocess.SubprocessError) as error:
                notify("تعذر التسجيل: " + str(error))
            render()

        page.run_thread(work)

    def placeholder(title, note, icon):
        return [ft.Row([ft.Icon(icon, color=CYAN),
                        ft.Text(title, size=18, weight=ft.FontWeight.BOLD)]),
                box(ft.Column([ft.Text(note, size=12, color=MUTED),
                               ft.Text("الحاجة دي بتتحضّر في ٥٧ — هتشتغل بنفس ffmpeg "
                                       "اللي بينزّل مرة واحدة.", size=11, color=MUTED)],
                              spacing=6))]

    body = {
        "library": library,
        "mic": mic,
        "cam": cam,
        "screen": screen_recorder,
        "voice": voice_over,
        "app": app_audio,
    }[seg]()
    return [ft.Row([ft.Icon(ft.Icons.VIDEO_LIBRARY, color=CYAN),
                    ft.Text("الاستوديو", size=20, weight=ft.FontWeight.BOLD)]),
            tabs, tabs2, *body]


def backup_box():
    """نسخة احتياطية zip واحدة: البيانات + ملفات الميديا نفسها، من غير أي أسرار."""
    def make(e=None):
        settings = {"layout": page.client_storage.get("layout") or "classic",
                    "ai_order": page.client_storage.get("ai_order") or []}
        try:
            path, relink, missing = backup.create(settings=settings)
            with zipfile.ZipFile(path) as bundle:
                files = len([n for n in bundle.namelist() if n.startswith("media/")])
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            notify("تعذر إنشاء النسخة: " + str(error))
            return
        line = f"النسخة اتحفظت: {os.path.basename(path)} — {files} ملف ميديا"
        if relink:
            line += f" · {len(relink)} حساب محتاج إعادة ربط بعد الاستعادة"
        if missing:
            line += f" · {len(missing)} ملف ميديا ناقص من الأصل"
        notify(line)

    def restore(e=None):
        path = backup.latest()
        if not path:
            notify("مفيش نسخة احتياطية في مجلد البيانات")
            return
        try:
            meta = backup.read_meta(path)
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            notify("النسخة تالفة: " + str(error))
            return
        files = len([x for x in (meta.get("media") or []) if x.get("file")])
        names = [x for x in (meta.get("relink") or []) if x]

        def do_restore(e2=None):
            try:
                report = backup.restore(path)
            except (OSError, ValueError, zipfile.BadZipFile) as error:
                notify("تعذرت الاستعادة: " + str(error))
                return
            state["restored"] = True  # نمنع أي حفظ فوق البيانات المستعادة
            page.client_storage.set("layout", report["settings"].get("layout")
                                    or page.client_storage.get("layout") or "classic")
            if report["settings"].get("ai_order"):
                page.client_storage.set("ai_order", report["settings"]["ai_order"])
            page.close(dialog)
            rows = [ft.Text(f"رجعت {report['media']} ملف ميديا و{report['media_index']} عنصر "
                            "في المكتبة، والبيانات والمنشورات.", size=12, rtl=True)]
            if report["relink"]:
                rows.append(ft.Text("الحسابات دي محتاجة إعادة ربط (الباسوردات والتوكنز مش "
                                    "بتتحفظ في النسخة):", size=12, color="#FFB020", rtl=True))
                rows.extend(ft.Text("• " + name, size=12, rtl=True)
                            for name in report["relink"])
            if report["missing"]:
                rows.append(ft.Text("ملفات ميديا كانت ناقصة وقت النسخ: "
                                    + "، ".join(report["missing"][:5]), size=11,
                                    color=MUTED, rtl=True))
            rows.append(ft.Text("اقفل التطبيق وافتحه تاني، وبعدها اربط الحسابات اللي فوق.",
                                size=12, color=GREEN, rtl=True))
            done = ft.AlertDialog(
                bgcolor=CARD, title=ft.Text("تمت الاستعادة", rtl=True),
                content=ft.Column(rows, tight=True, width=340, scroll=ft.ScrollMode.AUTO),
                actions=[ft.ElevatedButton("تمام", data="restore-done", bgcolor=BLUE,
                                           color="#FFFFFF",
                                           on_click=lambda e3: page.close(done))])
            page.open(done)

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("استعادة النسخة الاحتياطية", rtl=True),
            content=ft.Column([
                ft.Text(f"هيتم استبدال بياناتك الحالية بالنسخة: {os.path.basename(path)}",
                        size=12, rtl=True),
                ft.Text(f"اتعملت في {meta.get('created_at') or '—'} · فيها {files} ملف ميديا.",
                        size=12, color=MUTED, rtl=True),
                ft.Text("الحسابات والأرقام والمنشورات هترجع زي وقت النسخة، وأي حساب "
                        "محتاج إعادة ربط هيظهرلك في الآخر.",
                        size=12, rtl=True)], tight=True, width=340, spacing=6),
            actions=[ft.TextButton("إلغاء", on_click=lambda e2: page.close(dialog)),
                     ft.ElevatedButton("استعادة", data="backup-confirm", bgcolor=GREEN,
                                       color="#0B1020", on_click=do_restore)])
        page.open(dialog)

    def open_folder(e=None):
        open_local(store.folder())

    return box(ft.Column([
        ft.Text("النسخة الاحتياطية", size=13, weight=ft.FontWeight.BOLD),
        ft.Text("ملف zip واحد فيه البيانات ومكتبة الميديا بملفاتها نفسها — "
                "من غير باسوردات أو مفاتيح أو توكنز.", size=11, color=MUTED),
        ft.Row([ft.ElevatedButton("نسخة احتياطية", icon=ft.Icons.SAVE, data="backup-save",
                                  bgcolor=BLUE, color="#FFFFFF", on_click=make),
                ft.ElevatedButton("استعادة", icon=ft.Icons.RESTORE, data="backup-restore",
                                  bgcolor=CARD, color="#FFFFFF", on_click=restore),
                ft.TextButton("مجلد النسخ", icon=ft.Icons.FOLDER_OPEN, data="backup-folder",
                              on_click=open_folder)],
               spacing=8, wrap=True)], spacing=6))


TOOL_DOWNLOADS = {
    "Cutlass": "https://github.com/1mrnewton/cutlass/archive/refs/heads/main.zip",
    "clipcheck": "https://github.com/klakix-ai/clipcheck/archive/refs/heads/main.zip",
    "ReaVideo": "https://github.com/JuneYaooo/rea-video/archive/refs/heads/main.zip",
    "HyperFrames": "https://github.com/heygen-com/hyperframes/archive/refs/heads/main.zip",
}


def tools_folder():
    path = os.path.join(store.folder(), "tools")
    os.makedirs(path, exist_ok=True)
    return path


def tools_installed():
    try:
        with open(os.path.join(store.folder(), "tools_installed.json"), encoding="utf-8") as h:
            data = json.load(h)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def tool_downloads():
    """حالة التنزيل الجاري: {اسم الأداة: نسبة 0..1}."""
    return state.setdefault("tool_dl", {})


def tool_install(name):
    """ينزّل الأداة جوه التطبيق في AppData\\SocialCounter\\tools — من غير أدمن."""
    url = TOOL_DOWNLOADS.get(name)
    if not url:
        notify("مفيش رابط تنزيل للأداة دي")
        return
    running = tool_downloads()
    if running.get(name) is not None:
        notify(f"{name} بتتنزّل بالفعل")
        return
    running[name] = 0.0
    render()

    def work():
        target = os.path.join(tools_folder(), name)
        try:
            os.makedirs(target, exist_ok=True)
            chunks, got_total = [], 0
            with httpx.stream("GET", url, follow_redirects=True, timeout=180) as got:
                total = int(got.headers.get("content-length") or 0)
                for chunk in got.iter_bytes():
                    chunks.append(chunk)
                    got_total += len(chunk)
                    if total:
                        running[name] = min(0.99, got_total / total)
                        render()
            data = b"".join(chunks)
            running[name] = 0.99
            render()
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(target)
            done = tools_installed()
            done[name] = target
            with open(os.path.join(store.folder(), "tools_installed.json"), "w",
                      encoding="utf-8") as handle:
                json.dump(done, handle, ensure_ascii=False)
            app_log.log("tool.install", name=name, kb=got_total // 1024, path=target)
            notify(f"اتنزّلت {name} جوه التطبيق ({got_total // 1024} ك.ب) — البادج بقت جاهزة")
        except Exception as error:  # noqa: BLE001 - شبكة أو أرشيف تالف
            app_log.log("tool.fail", name=name, error=str(error))
            notify(f"تعذر تنزيل {name}: " + (str(error) or type(error).__name__))
        finally:
            running.pop(name, None)
            render()

    page.run_thread(work)


def tool_open(name):
    path = tools_installed().get(name)
    if path and os.path.isdir(path):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", path])
            return
        except OSError:
            pass
    url = TOOL_URL.get(name)
    if url:
        page.launch_url(url)


def install_engine(e=None):
    """تنزيل وتثبيت WebView2 من جوه التطبيق — من غير أي خطوة من المستخدم."""
    def work():
        ok, message = browser_window.install_runtime()
        notify(message)
        if ok:
            try:
                browser_window.close_window()
            except Exception:
                pass
        render()

    page.run_thread(work)


# بادجات أدوات المكتبة: جاهزة / محتاجة مفتاح / محتاجة تثبيت
BADGE = {"ready": ("جاهزة", "#0B1020", "#22E58A"),
         "key": ("محتاجة مفتاح", "#0B1020", "#FFC531"),
         "install": ("محتاجة تثبيت", "#0B1020", "#19D3FF")}

LIBRARY_CATS = [("platforms", "منصات", ft.Icons.SEND),
                ("agents", "مساعدين", ft.Icons.SUPPORT_AGENT),
                ("tools", "أدوات", ft.Icons.APPS),
                ("ai", "مزوّدات AI", ft.Icons.SMART_TOY)]

# أدوات جوه التطبيق نفسه (مش روابط خارجية) — بتتفعّل وتتطفّي من المكتبة
IN_APP_TOOLS = [
    ("لخّص الصفحة", "مساعد المتصفح يقرا الصفحة الحالية ويلخّصها"),
    ("اقترح رد", "يقترح رد جاهز على محتوى الصفحة"),
    ("املأ أول حقل", "يكتب نص في أول حانة إدخال في الصفحة"),
    ("اضغط زراً", "يضغط زر بالاسم في الصفحة المفتوحة"),
    ("قراءة الصفحة", "يسحب نص الصفحة وروابطها وحقولها"),
    ("مولّد الصور", "توليد صورة من وصف وحفظها على الجهاز"),
    ("مولّد الفيديو", "توليد فيديو رأسي من وصف"),
    ("ربط الحسابات", "مساعد الربط والتحقق من الجلسة"),
    ("قراءة من المتصفح", "يقرا الأرقام من جلسة المتصفح للمنصات المغلقة"),
]


def library_state():
    """البلجنات المطفية محفوظة على الجهاز (النوع:الاسم)."""
    if "plugin_off" not in state:
        state["plugin_off"] = list(page.client_storage.get("plugin_off") or [])
    return state["plugin_off"]


def library_off(kind, key):
    return f"{kind}:{key}" in library_state()


def library_toggle(key, on):
    off = library_state()
    if on and key in off:
        off.remove(key)
    elif not on and key not in off:
        off.append(key)
    page.client_storage.set("plugin_off", off)
    render()


def library_row(icon, name, note, key, action=None, action_label="إعداد",
                extra=None, kind="pub"):
    """صف واحد في المكتبة: اسم وحالة ومفتاح تشغيل وزرار."""
    on = not library_off(kind, key)
    full = f"{kind}:{key}"
    cells = [ft.Icon(icon, size=18, color=CYAN if on else MUTED),
             ft.Column([ft.Text(name, size=13, weight=ft.FontWeight.BOLD, rtl=True),
                        ft.Text(note, size=10, color=MUTED, rtl=True)],
                       spacing=0, expand=True)]
    if extra is not None:
        cells.append(extra)
    cells.append(ft.Switch(value=on, data=f"lib-switch-{full}",
                           on_change=lambda e, k=full: library_toggle(k,
                                                                     bool(e.control.value))))
    if action:
        cells.append(ft.TextButton(action_label, data=f"lib-open-{full}",
                                   on_click=lambda e: action()))
    return ft.Container(ft.Row(cells, spacing=8,
                               vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.padding.symmetric(6, 10), border_radius=12,
                        bgcolor="#0E1440", data=f"lib-row-{full}")


def ai_keys_now():
    """مفاتيح المزوّدين من غير ما نملأ كاش ai_keys (الكاش بيتعبّى في مكانه الصح)."""
    keys = state.get("ai_keys")
    return keys if keys is not None else (store.load() or {})


def key_ready(provider):
    """هل فيه مفتاح محفوظ للمزوّد ده؟ (مخزن المفاتيح أو المفتاح السريع)."""
    if not provider:
        return True
    try:
        if (ai_keys_now() or {}).get(provider):
            return True
    except Exception:
        pass
    name = (KEY_NAME or {}).get(provider)
    return bool(name and page.client_storage.get(name))


def need_badge(entry):
    """شارة صريحة: المساعد محتاج مفتاح إيه، وموجود ولا لأ."""
    prov = entry.get("provider") or entry.get("need") or ""
    if not prov:
        return ft.Container(ft.Text("بلا مفتاح", size=10, color=GREEN),
                            data=f"lib-need-{entry['key']}")
    provider = PROVIDERS.get(prov)
    name = provider.name if provider else prov
    if key_ready(prov):
        return ft.Container(ft.Text(f"مفتاح {name} موجود", size=10, color=GREEN),
                            data=f"lib-need-{entry['key']}")
    if entry.get("free"):
        text = "بلا مفتاح · 768px"
    elif entry.get("key") in ("video", "videoeditor"):
        text = f"محتاج مفتاح {name} (فيديو)"
    else:
        text = f"محتاج مفتاح {name}"
    return ft.Container(ft.Text(text, size=10, color="#FFC531"),
                        data=f"lib-need-{entry['key']}")


def library_view():
    """مكتبة البلجنات: منصات · مساعدين · أدوات · مزوّدات AI — كلها بتتفعّل وتتطفّي."""
    cat = state.get("lib_cat") or "platforms"
    pubs = dict(PUBLISHERS)
    specs = list(page.client_storage.get("custom_plugins") or [])
    keys = ai_keys() or {}
    data = agents_state()
    assistants = list(data.get("items") or [])
    external = [(group, tool[0], tool[2], tool[3], tool[4] if len(tool) > 4 else "")
                for group, group_tools in AI_TOOLS.items() for tool in group_tools]

    def on_count(kind, names):
        return sum(1 for n in names if not library_off(kind, n))

    totals = {
        "platforms": (len(pubs) + len(specs),
                      on_count("pub", list(pubs)) + len(specs)),
        "agents": (len(assistants), on_count("agent", [a["key"] for a in assistants])),
        "tools": (len(IN_APP_TOOLS) + len(external),
                  on_count("tool", [t[0] for t in IN_APP_TOOLS] + [t[1] for t in external])),
        "ai": (len(PROVIDERS), on_count("ai", list(PROVIDERS))),
    }

    def chips():
        made = []
        for key, label, icon in LIBRARY_CATS:
            have, on = totals[key]
            made.append(ft.ElevatedButton(
                f"{label} ({on}/{have})", data=f"lib-cat-{key}", height=30,
                bgcolor=BLUE if key == cat else CARD, color="#FFFFFF", icon=icon,
                on_click=lambda e, k=key: (state.update(lib_cat=k), render())))
        return ft.Row(made, spacing=6, wrap=True)

    def pubs_rows():
        rows = []
        for key, plugin in pubs.items():
            saved = pub_creds(key) or {}
            ready = plugin.ready(saved) if hasattr(plugin, "ready") else bool(saved)
            kind = ("نشر مباشر بالـAPI" if getattr(plugin, "kind", "") == "api"
                    else "بتفتح صفحة النشر وتضغط أنت")
            state_text = "متصل" if ready else "مش متصل"
            rows.append(library_row(
                ft.Icons.SEND if getattr(plugin, "kind", "") == "api" else ft.Icons.OPEN_IN_NEW,
                plugin.name, f"{kind} · {state_text}", key,
                action=lambda k=key: setup_plugin(k), kind="pub",
                extra=ft.Container(ft.Text(state_text, size=10,
                                           color=GREEN if ready else "#FFC531"),
                                   data=f"lib-state-{key}")))
        for spec in specs:
            key = plugin_key(spec)
            rows.append(library_row(ft.Icons.EXTENSION, spec.get("name") or key,
                                    "بلجن مخصص (وصفي، مفيش كود)", key,
                                    action=lambda: open_plugins(), action_label="إدارة",
                                    kind="pub"))
        return rows or [ft.Text("مفيش بلجنات منصات.", size=11, color=MUTED)]

    def agent_rows():
        rows = []
        for entry in assistants:
            rows.append(library_row(
                AGENT_ICONS.get(entry.get("icon"), ft.Icons.SMART_TOY),
                entry.get("name", ""),
                (entry.get("mission") or "مساعد") +
                (" · مخصص" if entry.get("custom") else ""),
                entry["key"], kind="agent", extra=need_badge(entry),
                action=lambda: (state.update(view="agents"), render()), action_label="افتح"))
        return rows or [ft.Text("مفيش مساعدين.", size=11, color=MUTED)]

    def tool_rows():
        rows = [ft.Text("أدوات جوه التطبيق", size=12, color=CYAN,
                        weight=ft.FontWeight.BOLD, rtl=True)]
        for name, note in IN_APP_TOOLS:
            rows.append(library_row(ft.Icons.BUILD, name, note, name, kind="tool"))
        rows.append(ft.Text(f"أدوات ذكاء خارجية ({len(external)})", size=12, color=CYAN,
                            weight=ft.FontWeight.BOLD, rtl=True))
        done = tools_installed()
        for group, name, note, _price, badge in external:
            installed = name in done
            chip = BADGE.get("ready" if installed else badge)
            extra = []
            if chip:
                extra.append(ft.Container(ft.Text(chip[0], size=10, color=chip[1]),
                                          bgcolor=chip[2], border_radius=10,
                                          padding=ft.padding.symmetric(3, 9),
                                          data=f"lib-badge-{name}"))
            downloading = tool_downloads().get(name)
            if badge == "install" and name in TOOL_DOWNLOADS:
                if downloading is not None:
                    extra.append(ft.Column([
                        ft.Text("بينزّل...", size=10, color=CYAN),
                        ft.ProgressBar(value=None if not downloading else downloading,
                                       color=CYAN, width=110, data=f"lib-progress-{name}")],
                        spacing=2, width=110))
                elif installed:
                    extra.append(ft.TextButton("افتح المجلد", icon=ft.Icons.FOLDER_OPEN,
                                               data=f"lib-open-{name}",
                                               on_click=lambda e, n=name: tool_open(n)))
                else:
                    extra.append(ft.ElevatedButton("نزّل", icon=ft.Icons.DOWNLOAD,
                                                   data=f"lib-install-{name}",
                                                   bgcolor=GREEN, color="#0B1020",
                                                   on_click=lambda e, n=name: tool_install(n)))
                # أدوات التنزيل مالهاش أي فتح لمتصفح خارجي — كل حاجة جوه التطبيق
                rows.append(library_row(
                    ft.Icons.DOWNLOAD, name, f"{group} · {note}", name, kind="tool",
                    extra=ft.Row(extra, spacing=6) if extra else None))
                continue
            rows.append(library_row(
                ft.Icons.OPEN_IN_NEW, name, f"{group} · {note}", name, kind="tool",
                action=lambda u=TOOL_URL.get(name): page.launch_url(u) if u else None,
                action_label="الموقع",
                extra=ft.Row(extra, spacing=6) if extra else None))
        return rows

    def ai_rows():
        rows = []
        for key, provider in PROVIDERS.items():
            kinds = " · ".join({"text": "نص", "image": "صورة", "video": "فيديو"}.get(k, k)
                               for k in provider.kinds())
            have = len(keys.get(key) or [])
            rows.append(library_row(
                ft.Icons.SMART_TOY, provider.name, f"{kinds} · {len(provider.models)} موديل",
                key, kind="ai", action=lambda: open_providers(), action_label="المفاتيح",
                extra=ft.Row([ft.Container(ft.Text(f"{have} مفتاح" if have else "بلا مفتاح",
                                                  size=10,
                                                  color=GREEN if have else "#FFC531"),
                                          data=f"lib-keys-{key}"),
                              provider_test_badge(key),
                              ft.TextButton("اختبر", icon=ft.Icons.BOLT,
                                            data=f"lib-test-{key}",
                                            on_click=lambda e, k=key:
                                            provider_test_run(k))], spacing=6)))
        return rows

    body = {"platforms": pubs_rows, "agents": agent_rows, "tools": tool_rows,
            "ai": ai_rows}[cat]()
    have, on = totals[cat]
    label = dict((k, l) for k, l, _ in LIBRARY_CATS)[cat]
    head = ft.Row([ft.Icon(ft.Icons.STOREFRONT, color=CYAN),
                   ft.Column([ft.Text("مكتبة البلجنات", size=20, weight=ft.FontWeight.BOLD),
                              ft.Text(f"{on} من {have} مفعّل في «{label}» · "
                                      "الإطفاء بيخفيه من شاشته", size=11, color=MUTED)],
                             spacing=0, expand=True),
                   ft.ElevatedButton("إضافة بلجن", icon=ft.Icons.ADD, data="lib-add",
                                     bgcolor=BLUE, color="#FFFFFF",
                                     on_click=lambda e: open_plugins())])
    return [head, chips(), box(ft.Column(body, spacing=6))]


def engine_card(problem, webview2, open_outside):
    """شاشة «محرك المتصفح مش متاح»: السبب بالحرف + الحل + بديل مضمون.

    problem: (العنوان، الحل) من browser.window.problem، webview2: النسخة أو "".
    """
    head, hint = problem
    rows = [ft.Icon(ft.Icons.WARNING_AMBER, color="#FFC531", size=30),
            ft.Text(head, size=14, weight=ft.FontWeight.BOLD, rtl=True,
                    text_align=ft.TextAlign.CENTER),
            ft.Text(hint, size=11, color=MUTED, rtl=True, text_align=ft.TextAlign.CENTER)]
    if not webview2:  # الحل الأول: نسطّبه من جوه التطبيق، مش نفتح بره
        rows.append(ft.ElevatedButton("ثبّت محرك المتصفح تلقائياً", icon=ft.Icons.DOWNLOAD,
                                      data="browser-install", bgcolor=PURPLE,
                                      color="#FFFFFF", on_click=install_engine))
        rows.append(ft.TextButton("أو نزّله بنفسك من مايكروسوفت", data="browser-runtime",
                                  on_click=lambda e: open_outside(browser_window.RUNTIME_URL)))
    rows.append(ft.TextButton("فتح في متصفح النظام (بديل مؤقت)", icon=ft.Icons.OPEN_IN_NEW,
                              data="browser-outside", on_click=lambda e: open_outside()))
    return ft.Column(rows, spacing=8, alignment=ft.MainAxisAlignment.CENTER,
                     horizontal_alignment=ft.CrossAxisAlignment.CENTER)


def quick_bar():
    """شريط المنصات فوق صفحة المتصفح: المربوط الأول وعليه نقطة خضرا."""
    linked = [name for name in LINK_ORDER if linked_key(name)]
    rest = [name for name in LINK_ORDER if not linked_key(name)]

    def chip(name):
        on = bool(linked_key(name))
        return ft.ElevatedButton(
            plat_name(name), data=f"quick-{name}", bgcolor=CARD if not on else "#12343F",
            color="#FFFFFF",
            icon=ft.Icons.CIRCLE if on else ft.Icons.PUBLIC,
            icon_color=GREEN if on else MUTED,
            on_click=lambda e, n=name: page.launch_url(manager_url(n)))

    if not state.get("quick_open", True):
        return ft.Row([ft.IconButton(ft.Icons.EXPAND_MORE, icon_size=16,
                                     data="quick-toggle", tooltip=None,
                                     on_click=lambda e: (state.update(quick_open=True),
                                                         render())),
                       ft.Text("منصاتي", size=11, color=MUTED)])
    return ft.Column([ft.Row([
        ft.Text("منصاتي", size=11, color=MUTED),
        ft.Container(ft.Row([chip(name) for name in linked + rest], spacing=6,
                            scroll=ft.ScrollMode.AUTO), expand=True),
        ft.IconButton(ft.Icons.EXPAND_LESS, icon_size=16, data="quick-toggle",
                      on_click=lambda e: (state.update(quick_open=False), render()))],
        spacing=6)], spacing=0)


def platform_strip():
    """شريط المنصات: صف تصنيفات + أول منصات التصنيف النشط + «المزيد» — مفيش قص ولا أكتر من صفين."""
    cats = [head for head in CATEGORIES if any(n in ALL for n in CATEGORIES[head])]
    active = state.get("plat_cat") if state.get("plat_cat") in cats else (cats[0] if cats else "")

    def cat_chip(head):
        return ft.ElevatedButton(
            head, data=f"plat-cat-{head}", height=26,
            bgcolor=BLUE if head == active else CARD, color="#FFFFFF",
            on_click=lambda e, h=head: (state.update(plat_cat=h), render()))

    def plat_chip(name):
        on = bool(linked_key(name))
        return ft.ElevatedButton(
            ALL[name][1], data=f"plat-strip-{name}", height=26,
            bgcolor="#12343F" if on else CARD, color="#FFFFFF",
            icon=ft.Icons.CIRCLE if on else ft.Icons.PUBLIC,
            icon_color=GREEN if on else MUTED,
            on_click=lambda e, n=name: page.launch_url(manager_url(n)))

    names = [n for n in CATEGORIES.get(active, []) if n in ALL]
    shown, rest = names[:5], names[5:]
    more = []
    if rest:
        def open_more(e):
            def pick(name):
                page.close(dialog)
                page.launch_url(manager_url(name))
            chips = [ft.ElevatedButton(
                ALL[name][1], data=f"plat-more-{name}", height=26,
                bgcolor="#12343F" if linked_key(name) else CARD, color="#FFFFFF",
                icon=ft.Icons.CIRCLE if linked_key(name) else ft.Icons.PUBLIC,
                icon_color=GREEN if linked_key(name) else MUTED,
                on_click=lambda ev, n=name: pick(n)) for name in rest]
            dialog = ft.AlertDialog(
                bgcolor=CARD, title=ft.Text(f"منصات {active}", rtl=True),
                content=ft.Container(ft.Column([ft.Row(chips, wrap=True, spacing=4)],
                                               tight=True, scroll=ft.ScrollMode.AUTO),
                                     width=560, height=320),
                actions=[ft.TextButton("إغلاق", on_click=lambda ev: page.close(dialog))])
            page.open(dialog)
        more = [ft.TextButton(f"المزيد ({len(rest)})", data="plat-more", on_click=open_more)]
    return ft.Container(ft.Row([
        ft.Row([cat_chip(head) for head in cats], spacing=4),
        ft.VerticalDivider(width=1, color=LINE),
        ft.Row([plat_chip(n) for n in shown], spacing=4),
        *more,
        ft.Container(expand=True),
        ft.Text("● مربوط", size=10, color=MUTED)], spacing=6,
        vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor="#0A0F35", border=ft.border.all(1, LINE), border_radius=12,
        padding=ft.padding.symmetric(4, 8), height=46, data="plat-strip")

AGENT_ICONS = {"edit": ft.Icons.EDIT_NOTE, "calendar": ft.Icons.CALENDAR_MONTH,
               "forum": ft.Icons.FORUM, "insights": ft.Icons.INSIGHTS,
               "travel_explore": ft.Icons.TRAVEL_EXPLORE, "image": ft.Icons.IMAGE,
               "movie": ft.Icons.MOVIE, "link": ft.Icons.LINK, "hub": ft.Icons.HUB,
               "smart_toy": ft.Icons.SMART_TOY, "notes": ft.Icons.EDIT_NOTE,
               "palette": ft.Icons.PALETTE, "movie_creation": ft.Icons.MOVIE_CREATION,
               "fact_check": ft.Icons.FACT_CHECK, "tag": ft.Icons.TAG,
               "quickreply": ft.Icons.QUICKREPLY, "translate": ft.Icons.TRANSLATE,
               "content_cut": ft.Icons.CONTENT_CUT, "compare_arrows": ft.Icons.COMPARE_ARROWS,
               "schedule": ft.Icons.SCHEDULE}

def new_agent_dialog():
    data = agents_state()
    name = ft.TextField(label="اسم المساعد", data="new-agent-name")
    role = ft.TextField(label="دوره في سطر", data="new-agent-role")
    prompt = ft.TextField(label="البرومبت", data="new-agent-prompt", multiline=True,
                          min_lines=3, max_lines=6)
    tools = {}
    tool_row = []
    for key, label in (("read", "قراءة"), ("reply", "رد"), ("publish", "نشر"),
                       ("schedule", "جدولة")):
        tools[key] = ft.Checkbox(label=label, value=key == "read",
                                 data=f"new-agent-tool-{key}")
        tool_row.append(tools[key])
    when = ft.TextField(label="المواعيد (مثال: كل يوم ٨ م)", data="new-agent-when")
    mode = ft.Dropdown(label="وضع التنفيذ", data="new-agent-mode", value="draft",
                       options=[ft.dropdown.Option("draft", "مسودة تحتاج موافقة"),
                                ft.dropdown.Option("auto", "تلقائي")])

    def save(e):
        title_ = (name.value or "").strip()
        if not title_:
            notify("اكتب اسم المساعد")
            return
        key = "custom-" + re.sub(r"\W+", "-", title_.lower())[:24] + str(len(data["items"]))
        entry = {"key": key, "name": title_, "icon": "smart_toy", "custom": True,
                 "mission": (role.value or "").strip() or "مساعد مخصص",
                 "system": (prompt.value or "").strip() or "أنت مساعد مخصص لمهمة واحدة.",
                 "tools": [k for k, box_ in tools.items() if box_.value],
                 "mode": mode.value or "draft", "schedule": (when.value or "").strip(),
                 "provider": "", "model": "", "chat": []}
        data["items"].append(entry)
        agents_save()
        data["active"] = key
        page.close(dialog)
        notify("اتضاف المساعد")
        render()

    dialog = ft.AlertDialog(
        modal=True, bgcolor=CARD, title=ft.Text("مساعد جديد", rtl=True),
        content=ft.Column([name, role, prompt, ft.Text("الأدوات المسموحة", size=11),
                           ft.Row(tool_row, wrap=True), when, mode], spacing=8,
                          tight=True, scroll=ft.ScrollMode.AUTO, width=420),
        actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                 ft.ElevatedButton("حفظ", data="new-agent-save", bgcolor=BLUE,
                                   color="#FFFFFF", on_click=save)])
    page.open(dialog)


def agents_chat():
    """المحادثة الجماعية الحالية — بتتعمل لو مفيش ولا واحدة."""
    data = agents_state()
    if not data["chats"]:
        data["chats"].append({"id": "c1", "title": "محادثة 1",
                              "when": f"{datetime.now():%Y-%m-%d %H:%M}",
                              "messages": []})
        data["active_chat"] = "c1"
    chat = next((c for c in data["chats"] if c["id"] == data["active_chat"]), None)
    if chat is None:
        chat = data["chats"][-1]
        data["active_chat"] = chat["id"]
    return chat

def new_chat():
    data = agents_state()
    number = len(data["chats"]) + 1
    chat = {"id": f"c{number}", "title": f"محادثة {number}",
            "when": f"{datetime.now():%Y-%m-%d %H:%M}", "messages": []}
    data["chats"].append(chat)
    data["active_chat"] = chat["id"]
    data["main"] = []
    agents_save()
    render()

def pick_chat(chat_id):
    data = agents_state()
    data["active_chat"] = chat_id
    chat = next((c for c in data["chats"] if c["id"] == chat_id), None)
    data["main"] = [m for m in (chat or {}).get("messages", []) if m["role"] == "assistant"]
    render()


TASK_COLORS = {"جديد": "#9AA6B5", "شغال": "#FFC531", "خلص": "#2ED573",
               "محتاج موافقة": "#B06BFF"}


def group_chat():
    """محادثة المساعدين: كارت طولي، الرسائل بتتحرك في النص، وخانة الكتابة تحت."""
    data = agents_state()
    chat = agents_chat()
    lines = []
    for message in chat["messages"][-40:]:
        who = "محمد" if message["role"] == "user" else message.get("by") or "مساعد"
        block = [chat_bubble(message["text"], mine=message["role"] == "user", who=who,
                             note=message.get("when", ""))]
        if message["role"] != "user":
            index = chat["messages"].index(message)
            block.append(ft.Row([
                *([ft.TextButton("نفّذ", data=f"chat-run-{index}",
                                 on_click=lambda e, m=message: agent_execute(m))]
                  if message.get("action") else []),
                ft.TextButton("عدّل", data=f"chat-edit-{index}",
                              on_click=lambda e, m=message: data.__setitem__(
                                  "command", m["text"]) or render()),
                ft.TextButton("اعمل غيره", data=f"chat-again-{index}",
                              on_click=lambda e, m=message: agent_dispatch(
                                  "اعمل نسخة تانية من: " + m["text"])),
                *([link_button(message["link"])] if message.get("link") else []),
            ], spacing=2))
        lines.append(ft.Column(block, spacing=2, tight=True))
    chats = data.get("chats") or []
    switch = ft.Row([ft.Text("محادثة المساعدين", size=14, weight=ft.FontWeight.BOLD),
                     *[ft.ElevatedButton(
                         f"{c['title']} ({len(c['messages'])})",
                         data=f"chat-pick-{c['id']}",
                         bgcolor="#1E6BFF" if c["id"] == chat["id"] else "#1B2740",
                         color="#FFFFFF",
                         on_click=lambda e, i=c["id"]: pick_chat(i)) for c in chats[-3:]],
                     ft.ElevatedButton("محادثة جديدة", data="chat-new", bgcolor="#1B2740",
                                       color="#FFFFFF",
                                       on_click=lambda e: new_chat())],
                    spacing=6, wrap=True, data="chat-pick")
    field = ft.TextField(hint_text="اكتب طلبك للمساعدين...", data="agent-command",
                         text_size=12, expand=True, value=data.get("command", ""),
                         border_radius=12, filled=True, bgcolor="#0A0F35",
                         on_change=lambda e: data.__setitem__("command",
                                                              e.control.value or ""),
                         on_submit=lambda e: agent_dispatch(e.control.value))
    send = ft.IconButton(ft.Icons.SEND, data="agent-dispatch", bgcolor=BLUE,
                         icon_color="#FFFFFF", tooltip="ابعت",
                         on_click=lambda e: agent_dispatch(data.get("command", "")))
    head_block = [ft.Container(switch, padding=ft.padding.only(bottom=8)),
                 ft.Divider(height=1, color=LINE)]
    return chat_page(
        [*head_block,
         *([ft.ProgressBar(color="#B06BFF")] if data["busy"] else []),
         *([ft.Text(data["error"], size=11, color="#FF6B7A")] if data["error"] else [])],
        lines,
        chat_composer(field, send,
                      "اكتب مرة واحدة — المدير يوزّع والردود بتيجي هنا باسم كل مساعد."),
        height=420, empty="لسه مفيش رسائل — اكتب أول طلب تحت.")


def tasks_panel():
    """المطلوب منهم: كل طلب وحالته ومين مسؤول عنه."""
    data = agents_state()
    tasks = data.get("tasks") or []
    rows = []
    for task in tasks[-30:]:
        color = TASK_COLORS.get(task["status"], MUTED)
        rows.append(ft.Container(
            ft.Row([ft.Container(ft.Text(task["status"], size=9, color=color),
                                 padding=ft.padding.symmetric(3, 8), border_radius=8,
                                 bgcolor="#0E2230"),
                    ft.Text(task["text"], size=11, expand=True, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(task.get("owner", ""), size=9, color=CYAN),
                    ft.Text(task.get("when", "")[-5:], size=9, color=MUTED)],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.padding.symmetric(4, 8), border_radius=10, bgcolor=CARD,
            data=f"task-{task['id']}",
            on_click=lambda e, t=task: pick_chat(t.get("chat") or "")))
    return box(ft.Column([
        title("المطلوب منهم", ft.Icons.CHECKLIST),
        *([ft.Text("لسه مفيش طلبات — اكتب أول طلب في المحادثة.", size=11, color=MUTED)]
          if not rows else rows)]))


def agent_execute(message):
    """«نفّذ» على رد: بيمر على نفس تأكيد الإجراءات، مفيش تنفيذ مباشر."""
    action = (message or {}).get("action") or {}
    data = agents_state()
    data["actions"] = [action] if action else []
    render()



def diagnose_box():
    """شاشة التشخيص: آخر ٢٠٠ سطر + ويندوز + WebView2 + ffmpeg، وزرار نسخ."""
    def copy_report(e=None):
        try:
            page.set_clipboard(app_log.report())
            notify("اتنسخ تقرير التشخيص — ابعته زي ما هو")
        except Exception:  # noqa: BLE001 - الحافظة مش متاحة
            notify("ملف السجل: " + app_log.path())

    def open_log(e=None):
        target = app_log.path()
        try:
            if hasattr(os, "startfile"):
                os.startfile(target)  # noqa: S606 - فتح السجل في Notepad
                return
        except OSError:
            pass
        notify("ملف السجل: " + target)

    from providers import probe as _probe
    from providers.base import key_shape as _key_shape
    try:
        saved = store.load()
    except Exception:  # noqa: BLE001 - المخزن ممكن يكون مشفّر لجهاز تاني
        saved = {}
    key_lines = []
    for _provider, _entries in saved.items():
        for _entry in _entries or []:
            _last = _probe.LAST.get(_provider)
            _test = ("آخر اختبار: " + ("نجح — " if _last[0] else "فشل — ") + _last[1]
                     if _last else "مافيش اختبار لسه")
            key_lines.append(ft.Text(
                "%s · %s · %s" % (_provider, _key_shape(_provider, _entry.get("key")), _test),
                size=10, color=MUTED, selectable=True))
    if not key_lines:
        key_lines = [ft.Text("مفيش مفاتيح محفوظة.", size=10, color=MUTED)]
    sample = app_log.tail(6) or "مفيش سطور بعد"
    return box(ft.Column([
        ft.Row([ft.Text("التشخيص", size=13, weight=ft.FontWeight.BOLD),
                ft.Container(expand=True),
                ft.ElevatedButton("انسخ التقرير", icon=ft.Icons.COPY, data="diag-copy",
                                  bgcolor=BLUE, color="#FFFFFF", on_click=copy_report),
                ft.TextButton("ملف السجل", icon=ft.Icons.DESCRIPTION, data="diag-log",
                              on_click=open_log)]),
        ft.Text("التقرير فيه آخر ٢٠٠ سطر + إصدار ويندوز + WebView2 + مسار ffmpeg، "
                "ومن غير أي مفاتيح.", size=11, color=MUTED),
        ft.Text("المفاتيح المحفوظة", size=11, weight=ft.FontWeight.BOLD),
        *key_lines,
        ft.Text(sample, size=10, color=MUTED, selectable=True, max_lines=6,
                overflow=ft.TextOverflow.ELLIPSIS)], spacing=4))


def browser_report_box(head, fix, color, open_engine):
    """بلوك تشخيص المتصفح الداخلي: السبب بالحرف + انسخ التقرير + ملف السجل."""
    def copy_report(e=None):
        try:
            page.set_clipboard(browser_window.report_text())
            notify("اتنسخ تقرير المشكلة — ابعته زي ما هو")
        except Exception:  # noqa: BLE001 - الحافظة مش متاحة
            notify("مش قادر أنسخ — التقرير في: " + browser_window.log_path())

    def open_log(e=None):
        path = browser_window.log("manual-report") or browser_window.log_path()
        try:
            if hasattr(os, "startfile"):
                os.startfile(path)  # noqa: S606 - فتح ملف السجل في Notepad
                return
        except OSError:
            pass
        notify("ملف السجل: " + path)

    return box(ft.Column([
        ft.Row([ft.Text(head, size=12, weight=ft.FontWeight.BOLD, color=color),
                ft.Container(expand=True),
                ft.ElevatedButton("افتح نافذة المتصفح", icon=ft.Icons.OPEN_IN_BROWSER,
                                  data="browser-engine-open", bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: open_engine())], wrap=True),
        ft.Text(fix, size=11, color=MUTED, rtl=True),
        ft.Row([ft.ElevatedButton("انسخ تقرير المشكلة", icon=ft.Icons.COPY,
                                  data="browser-report", bgcolor=CARD, color="#FFFFFF",
                                  on_click=copy_report),
                ft.TextButton("ملف السجل", icon=ft.Icons.DESCRIPTION, data="browser-log",
                              on_click=open_log),
                ft.Text("الملف: %APPDATA%\\SocialCounter\\browser.log", size=10,
                        color=MUTED)], wrap=True, spacing=8)], spacing=4))


def build(env):
    """يحقن احتياجات main() في مساحة أسماء الموديول ويرجّع الدوال الجاهزة."""
    globals().update(env)
    return {"media_assistant": media_assistant,
            "chat_bubble": chat_bubble, "chat_composer": chat_composer,
            "chat_page": chat_page, "session_read": session_read, "session_panel": session_panel, "read_error": read_error,
            "engine_card": engine_card, "install_engine": install_engine,
            "library_view": library_view, "need_badge": need_badge,
            "media_studio": media_studio, "chat_link": chat_link, "home_chat": home_chat, "diagnose_box": diagnose_box, "browser_report_box": browser_report_box, "studio_view": studio_view, "backup_box": backup_box, "tool_install": tool_install, "tool_open": tool_open, "tools_installed": tools_installed,
            "shared_show": shared_show, "chat_answer": chat_answer,
            "status_line": status_line,
            "link_button": link_button,
            "linker_assistant": linker_assistant,
            "quick_bar": quick_bar,
            "platform_strip": platform_strip,
            "new_agent_dialog": new_agent_dialog,
            "AGENT_ICONS": AGENT_ICONS,
            "group_chat": group_chat, "tasks_panel": tasks_panel,
            "agents_chat": agents_chat, "new_chat": new_chat, "pick_chat": pick_chat,
            "media_state": media_state,
            "media_generate": media_generate, "providers_view": providers_view,
            "append_reply": append_reply, "need_key_banner": need_key_banner,
            "open_page_smart": open_page_smart, "ask_external": ask_external}


def ask_external(url):
    """حوار: الصفحة الداخلية فاضية — افتحها في متصفح النظام."""
    def open_out(e=None):
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - مفيش متصفح نظام
            notify("مش لاقي متصفح عادي على الجهاز — الصفحة: " + url)
        page.close(dialog)

    dialog = ft.AlertDialog(
        bgcolor=CARD, title=ft.Text("الصفحة مش بتفتح جوه التطبيق", rtl=True),
        content=ft.Text("المتصفح الداخلي فتحها لكن مفيش محتوى — غالباً الموقع بيرفض "
                        "المتصفحات المدمجة. افتحها في متصفح عادي وسجّل بنفسك.",
                        size=12, rtl=True, width=360),
        actions=[ft.TextButton("قفل", on_click=lambda e: page.close(dialog)),
                 ft.ElevatedButton("افتح في المتصفح العادي", data="open-external",
                                   bgcolor=BLUE, color="#FFFFFF", on_click=open_out)])
    page.open(dialog)


def open_page_smart(url, title="المتصفح"):
    """يفتح صفحة: متصفح النظام للنطاقات اللي بترفض المدمج، وإلا داخلي + فحص فاضي."""
    if browser_window.needs_external(url):
        browser_window.open_smart(url, title)
        notify("الصفحة دي لازم تتفتح في متصفح عادي — فتحتها لك في متصفح النظام.")
        return "external"
    result = browser_window.open_smart(url, title)
    if result == "failed":
        notify("مش قادر أفتح المتصفح الداخلي — " + (browser_window.reason() or "السبب في التشخيص"))
        return "failed"

    def check():
        time.sleep(9)
        try:
            text = browser_window.read_page() or ""
        except Exception:  # noqa: BLE001 - القراءة نفسها ممكن تفشل
            text = ""
        if len(text.strip()) < 20:
            app_log.log("browser.blank", url=url)
            ask_external(url)

    page.run_thread(check)
    return "internal"


def providers_view():
    """شاشة المزوّدين من الكتالوج: تبويبات نص/صور/فيديو/صوت + بادج + مفتاح + اختبر."""
    from providers import catalog, probe
    registry = PROVIDERS
    keys_all = ai_keys
    edit_key = key_dialog
    tab = state.get("prov_tab") or catalog.TEXT

    def pick(kind):
        state["prov_tab"] = kind
        render()

    def test_key(provider_key, index):
        entries = keys_all().get(provider_key) or []
        if index >= len(entries):
            return
        creds = {"key": entries[index].get("key") or ""}

        def work():
            app_log.log("provider.test", provider=provider_key)
            ok, message = probe.run(provider_key, creds)
            app_log.log("provider.test.done", provider=provider_key, ok=ok, message=message)
            notify(("✅ " if ok else "⚠️ ") + registry[provider_key].name + ": " + message)
        page.run_thread(work)

    def key_site(link):
        url = link if link.startswith("http") else "https://" + link
        open_page_smart(url, "صفحة المفاتيح")

    def card(item):
        provider_key, name, kind, badge, line, site = item
        ready = provider_key in registry
        entries = keys_all().get(provider_key) or []
        badge_chip = ft.Container(ft.Text(badge, size=9, color="#0B1020"),
                                  bgcolor=catalog.badge_colors(badge),
                                  padding=ft.padding.symmetric(horizontal=6, vertical=2),
                                  border_radius=6)
        rows = [ft.Row([ft.Text(name, size=13, weight=ft.FontWeight.BOLD),
                        badge_chip,
                        ft.Container(expand=True),
                        ft.Text(f"{len(entries)} مفتاح" if entries else "بدون مفتاح", size=10,
                                color=GREEN if entries else "#FFB020")]),
                ft.Text(line, size=11, color=MUTED)]
        for i, entry in enumerate(entries):
            rows.append(ft.Row([
                ft.Text(entry.get("label") or "مفتاح", size=11, expand=True),
                ft.Text(store.mask(entry.get("key")), size=10, color=MUTED),
                ft.IconButton(ft.Icons.EDIT, icon_size=15,
                              data=f"pkey-edit-{provider_key}-{i}",
                              on_click=lambda e, k=provider_key, i=i: edit_key(k, i))]))
        buttons = [ft.ElevatedButton("أضف مفتاح" if not entries else "مفتاح جديد", icon=ft.Icons.ADD,
                                     data=f"pkey-add-{provider_key}", bgcolor=BLUE,
                                     color="#FFFFFF", height=32,
                                     on_click=lambda e, k=provider_key: edit_key(k))]
        if ready and probe.supported(provider_key) and entries:
            buttons.append(ft.ElevatedButton("اختبر", icon=ft.Icons.BOLT, height=32,
                                             data=f"ptest-{provider_key}",
                                             bgcolor=CYAN, color="#0B1020",
                                             on_click=lambda e, k=provider_key:
                                             test_key(k, len(keys_all().get(k) or []) - 1)))
        buttons.append(ft.TextButton("صفحة المفاتيح", icon=ft.Icons.OPEN_IN_NEW, height=32,
                                     data=f"psite-{provider_key}",
                                     on_click=lambda e, u=site: key_site(u)))
        rows.append(ft.Row(buttons, spacing=6))
        if not ready:
            rows.append(ft.Text("الاتصال الفعلي بالمزوّد ده لسه مش متضاف — المفتاح بيتحفظ، "
                                "والاختبار بيتفتح لما النداء يتضاف.", size=10, color=MUTED))
        return box(ft.Column(rows, spacing=5))

    def pin(task, provider_key):
        updated = dict(ai_pins())
        if provider_key:
            updated[task] = provider_key
        else:
            updated.pop(task, None)
        page.client_storage.set("ai_pin", updated)
        render()

    def pin_row(task, label):
        pins = ai_pins()
        options = [ft.dropdown.Option(key="", text="الوكيل يختار (الأرخص ثم الأفضل)")]
        options += [ft.dropdown.Option(key=k, text=p.name)
                    for k, p in registry.items() if p.models_of(task)]
        return ft.Dropdown(label=label, value=pins.get(task) or None, data=f"pin-{task}",
                           options=options,
                           on_change=lambda e, t=task: pin(t, e.control.value))

    tabs = [ft.Container(ft.Text(kind, size=12), padding=ft.padding.symmetric(horizontal=12, vertical=6),
                         bgcolor=BLUE if tab == kind else "#0E1740", border_radius=8,
                         data=f"ptab-{kind}", on_click=lambda e, k=kind: pick(k))
            for kind in (catalog.TEXT, catalog.IMAGE, catalog.VIDEO, catalog.AUDIO)]
    items = catalog.of(tab)
    kinds = {catalog.TEXT: "text", catalog.IMAGE: "image", catalog.VIDEO: "video"}
    known = {item[0] for item in items}
    for pkey, provider in registry.items():
        if pkey in known or not provider.models_of(kinds.get(tab, "")):
            continue
        cheapest = min([m.cost for m in provider.models if m.cost is not None] or [0])
        items.insert(0, (pkey, provider.name, tab,
                         catalog.FREE if not cheapest else catalog.PAID,
                         (provider.help or "")[:110], provider.site or ""))
    pins = box(ft.Column([title("تثبيت مزوّد لمهمة", ft.Icons.PUSH_PIN),
                          pin_row("image", "توليد الصور"),
                          pin_row("text", "النصوص والكتابة")], spacing=6))
    return [pins, ft.Row(tabs, spacing=6),
            ft.Text(f"{len(items)} مزوّد في «{tab}» — كل مزوّد بسطر واحد وبادج يوضّح هل هو "
                    "مجاني أو محتاج مفتاح أو مدفوع.", size=11, color=MUTED),
            *[card(item) for item in items]]
