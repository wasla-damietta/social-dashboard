"""شاشات المساعدين الجديدة: مولّد الصور، مولّد الفيديو، وربط وإدارة المنصات.

الكود هنا module-level وبيسحب احتياجاته من main() وقت النداء عبر build(env)،
عشان main.py يفضل صغير والملفات تترفع على GitHub من غير حد الحجم.
"""
import base64
import os
import re
import time
from datetime import datetime

import flet as ft

from providers import IMAGE, TEXT, VIDEO, ProviderError, store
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
        st["error"] = f"المتصفح مش جاهز: {error}"
    render()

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
            st["error"] = f"المتصفح وقف: {error}"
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
        raise ValueError(SESSION_WHY.get(name, "") + " " + SESSION_HOW)
    found = re.search(pattern, text)
    if not found:
        raise ValueError("مش لاقي عدد المتابعين في الصفحة — اتأكد إنك مسجّل دخول "
                         "وإن الصفحة بتاعة الحساب الصح")
    return {"followers": session_count(found[1])}


# ---------- الشات الطولي: رسائل بتتحرك في النص وخانة كتابة ملزوقة تحت ----------
BUBBLE_TEXT = 13

NEED_KEY_TEXT = "محتاج مفتاح Gemini أو OpenAI — من مكتبة البلجنات > مزوّدات AI"


def chat_answer(key, provider, system, text, past, model):
    """يرد على أي رسالة: رد حقيقي، أو طلب مفتاح، أو سبب الفشل — مش سكوت أبداً."""
    if not key:
        return ("need_key", NEED_KEY_TEXT)
    try:
        reply = ai_request(key, system, text, provider, past, model)
    except ValueError as error:
        return ("error", "تعذر الرد: " + str(error))
    except Exception as error:  # شبكة أو أي عطل غير متوقع
        why = str(error) or type(error).__name__
        if "ascii" in why or "codec" in why:
            why = "المفتاح فيه حروف غير صالحة — الصق مفتاح المزوّد الإنجليزي زي ما هو"
        return ("error", "تعذر الرد: " + why)
    return ("ok", reply, provider)


def chat_bubble(text, mine=False, who="", note="", kind="", provider=""):
    """فقاعة رسالة واحدة: رسائلي يمين بلون أزرق، والباقي شمال على كارت."""
    lines = []
    if who and not mine:
        lines.append(ft.Text(who, size=10, color=CYAN, weight=ft.FontWeight.BOLD))
    lines.append(ft.Text(text or "", size=BUBBLE_TEXT, selectable=True,
                         color="#FFFFFF" if mine else "#E7EDFF"))
    if kind == "ok" and provider:
        lines.append(ft.Text("المزوّد: " + provider, size=9, color=MUTED))
    if kind == "need_key":
        lines.append(ft.OutlinedButton("افتح مكتبة البلجنات", icon=ft.Icons.EXTENSION,
                                       data="chat-open-library", on_click=lambda e: open_providers()))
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
        if not text or state["chat_busy"]:
            return
        key = "مفتاح-تجريبي-غلط"
        past = list(chat)
        chat.append(("user", text))
        state["chat_busy"] = True
        render()

        def work():
            try:
                chat.append(chat_answer(key, provider, assistant_system(), text,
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
                         on_click=lambda e: ask(field.value))
    head = [ft.Row([ft.Icon(ft.Icons.SMART_TOY, color=CYAN, size=18),
                    ft.Text("محادثة المساعدين", size=14, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    ft.IconButton(ft.Icons.OPEN_IN_FULL, icon_size=16, tooltip="الشات كامل",
                                  data="home-chat-full",
                                  on_click=lambda e: open_assistant())])]
    if state["chat_busy"]:
        head.append(ft.ProgressBar(color=PURPLE))
    messages = [chat_bubble(t, mine=(chat_item[0] == "user"),
                            kind=chat_item[0],
                            provider=chat_item[2] if len(chat_item) > 2 else "")
                for chat_item in chat[-14:] for t in [chat_item[1]]]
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
        for group, name, note, _price, badge in external:
            chip = BADGE.get(badge)
            rows.append(library_row(
                ft.Icons.OPEN_IN_NEW, name, f"{group} · {note}", name, kind="tool",
                action=lambda u=TOOL_URL.get(name): page.launch_url(u) if u else None,
                action_label="فتح",
                extra=ft.Container(ft.Text(chip[0], size=10, color=chip[1]),
                                   bgcolor=chip[2], border_radius=10,
                                   padding=ft.padding.symmetric(3, 9),
                                   data=f"lib-badge-{name}") if chip else None))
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



def build(env):
    """يحقن احتياجات main() في مساحة أسماء الموديول ويرجّع الدوال الجاهزة."""
    globals().update(env)
    return {"media_assistant": media_assistant,
            "chat_bubble": chat_bubble, "chat_composer": chat_composer,
            "chat_page": chat_page, "session_read": session_read, "session_panel": session_panel, "read_error": read_error,
            "engine_card": engine_card, "install_engine": install_engine,
            "library_view": library_view, "need_badge": need_badge,
            "media_studio": media_studio, "chat_link": chat_link, "home_chat": home_chat,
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
            "media_generate": media_generate}
