"""تنفيذ تشغيلات الأتمتة المعتمدة فعلياً عبر قدرات التطبيق الحالية.

automation.py يحكم بالسياسة؛ هذا الملف ينفّذ فقط تشغيلاً حالته queued
(أو running عند الاستئناف) ويبلّغ كل مرحلة. لا ينشر مشاركة يدوية، ولا
يعيد محاولة نتيجة نشر غير مؤكدة، ولا يدّعي رابطاً حياً لم يرجع من المنصة.
"""
import os

import automation
import publish_api
import studio_api
from providers import store
from providers import PROVIDERS
from providers.router import Router


def _transition(run_id, stage, status, actor, **extra):
    return automation.transition_run(
        {"runId": run_id, "stageId": stage, "status": status, **extra}, actor=actor)


def _fail(run_id, stage, actor, error, kind="permanent", confirmed_not_sent=False):
    return automation.mark_failure(
        {"runId": run_id, "stageId": stage, "error": str(error)[:500],
         "failureKind": kind, "confirmedNotSent": confirmed_not_sent}, actor=actor)


def _caption(rule, item):
    caption = (item.get("caption") or "").strip()
    provider = model = ""
    cost = None
    if not caption:
        allowed = [p for p in (rule.get("allowedProviders") or []) if p in PROVIDERS]
        pinned = {}
        # Muse أولاً لو القاعدة تسمح به ومفتاحه موجود؛ غير كده الراوتر يختار
        # من المسموح فقط (preferred) ولا يخرج عن القاعدة.
        keys = store.load()
        if "muse" in allowed and (keys.get("muse") or []):
            pinned = {"*": "muse"}
        router = Router(PROVIDERS, keys, pinned=pinned, preferred=allowed,
                        free_text=False)
        # لو القاعدة حددت مزوّدين، اقصر السجل عليهم.
        if allowed:
            router.registry = {k: v for k, v in PROVIDERS.items() if k in allowed}
        system = (
            "أنت كاتب محتوى عربي. اكتب منشوراً جاهزاً للنشر باللهجة المصرية، "
            "بهوك واضح في أول سطر وسؤال تفاعل في الآخر. لا تخترع أخباراً أو أرقاماً؛ "
            "استخدم الموضوع والمصدر المرفقين فقط. أضف إفصاح الذكاء الاصطناعي لو مطلوب.")
        prompt = "الموضوع: %s\nالعنوان: %s\nالمصدر: %s %s\nالهاشتاجات: %s\nإفصاح AI: %s" % (
            item.get("topic") or "", item.get("title") or "",
            item.get("sourceName") or "", item.get("sourceUrl") or "",
            " ".join(rule.get("hashtags") or []),
            rule.get("aiDisclosure") if rule.get("requireAiLabel") else "")
        result = router.text(system, [("user", prompt)])
        caption = str(result.value or "").strip()
        provider = getattr(result.provider, "key", "") or result.provider.name
        model = result.model
        cost = result.cost
    # ضمانات القاعدة على النص النهائي
    tags = list(dict.fromkeys((item.get("hashtags") or []) + (rule.get("hashtags") or [])))
    for tag in tags:
        if tag not in caption:
            caption = (caption + "\n" + tag).strip()
    if rule.get("requireSourceLink") and item.get("sourceUrl") \
            and item["sourceUrl"] not in caption:
        caption = (caption + "\nالمصدر: " + item["sourceUrl"]).strip()
    disclosure = item.get("aiDisclosure") or rule.get("aiDisclosure") or ""
    if rule.get("requireAiLabel") and disclosure and disclosure not in caption:
        caption = (caption + "\n" + disclosure).strip()
    return caption, provider, model, cost


def execute_run(run_id, actor):
    runs = automation.list_runs({"limit": 500}, actor=actor)
    run = next((r for r in runs.get("items") or [] if r.get("id") == run_id), None)
    if not run:
        return {"ok": False, "message": "التشغيل مش موجود"}
    if run.get("status") not in ("queued", "running"):
        return {"ok": False, "message": "التشغيل مش في الطابور (%s)؛ لا تنفيذ" % run.get("status"),
                "item": run}
    rule_result = automation.get_rule({"id": run.get("ruleId")}, actor=actor)
    rule = rule_result.get("item") or {}
    item = run.get("item") or {}
    platform = (item.get("platform") or (rule.get("platforms") or [""])[0]).lower()

    def stage(name, status, **extra):
        return _transition(run_id, name, status, actor, **extra)

    try:
        stage("idea_source", "completed",
              outputs={"topic": item.get("topic") or "", "sourceUrl": item.get("sourceUrl") or ""})
        # التحقق: مصدر مطلوب/حساس/غير مؤكد اتحكم في السياسة قبل الطابور؛
        # هنا نسجل حالة التحقق المعلنة ولا نخترع تحققاً خارجياً.
        stage("research_verify", "completed",
              outputs={"sourceName": item.get("sourceName") or "",
                       "sourceUrl": item.get("sourceUrl") or "",
                       "verificationStatus": item.get("verificationStatus") or "supplied"})
        caption, provider, model, cost = _caption(rule, item)
        if not caption:
            return _fail(run_id, "script_caption_hashtags", actor, "الكابشن فاضي بعد التوليد")
        extra = {"provider": provider, "model": model,
                 "outputs": {"caption": caption[:4000]}}
        if cost is not None:
            extra["actualCost"] = cost
        stage("script_caption_hashtags", "completed", **extra)

        media_path = ""
        content_type = item.get("contentType") or "post"
        if content_type in ("image", "video", "reel", "story"):
            kind = "video" if content_type in ("video", "reel") else "image"
            generated = studio_api.generate(
                {"kind": kind, "prompt": caption[:600],
                 "promptAr": caption[:600], "size": "portrait" if kind == "video" else "square"})
            if not generated.get("ok"):
                return _fail(run_id, "media_generation", actor,
                             generated.get("message") or "توليد الميديا فشل",
                             kind="provider")
            media_path = generated.get("path") or ""
            stage("media_generation", "completed",
                  provider=generated.get("provider") or "",
                  model=generated.get("model") or "",
                  outputs={"mediaPath": os.path.basename(media_path)})
        else:
            stage("media_generation", "skipped")

        # مراجعة حتمية: مصدر/إفصاح/هاشتاج/طول
        problems = []
        if rule.get("requireSourceLink") and not item.get("sourceUrl"):
            problems.append("رابط المصدر ناقص")
        if rule.get("requireAiLabel") and rule.get("aiDisclosure") \
                and rule["aiDisclosure"] not in caption:
            problems.append("إفصاح الذكاء الاصطناعي ناقص")
        if len(caption) < 10:
            problems.append("النص قصير جداً")
        if problems:
            return _fail(run_id, "review", actor, "؛ ".join(problems))
        stage("review", "completed", outputs={"qualityReport": "passed"})

        saved = publish_api.save_post(
            {"title": item.get("title") or item.get("topic") or caption[:40],
             "text": caption, "platform": platform, "media": media_path})
        if not saved.get("ok"):
            return _fail(run_id, "adaptation", actor, saved.get("message") or "حفظ المسودة فشل")
        stage("adaptation", "completed", outputs={"draftId": saved.get("id") or ""})

        # النشر: plugins API فقط. المشاركة اليدوية/الكتالوج لا تُنفذ تلقائياً.
        publishers = {row["key"]: row for row in publish_api.publishers().get("items") or []}
        pub = publishers.get(platform) or {}
        if pub.get("kind") != "api" or not pub.get("configured"):
            return _fail(run_id, "schedule_publish", actor,
                         "المنصة %s مش نشر API مهيأ داخل التطبيق؛ وقفنا قبل النشر" % platform,
                         confirmed_not_sent=True)
        # ملصق AI على فيسبوك لا يفعّله Graph publish هنا؛ السياسة توقف
        # مسبقاً لو aiLabelCapable غير مثبت. الإفصاح النصي موجود في الكابشن.
        published = publish_api.publish(
            {"publisher": platform, "postId": saved.get("id"), "text": caption,
             "media": media_path if media_path.startswith("http") else ""})
        if not published.get("ok"):
            msg = published.get("message") or "النشر فشل"
            kind = "network" if "الاتصال" in msg else "permanent"
            return _fail(run_id, "schedule_publish", actor, msg, kind=kind)
        if published.get("share"):
            return _fail(run_id, "schedule_publish", actor,
                         "المنصة رجعت رابط مشاركة يدوية؛ لم يُنشر تلقائياً",
                         confirmed_not_sent=True)
        post_id = published.get("postId") or ""
        permalink = published.get("permalink") or ""
        stage("schedule_publish", "completed", plugin=platform,
              outputs={"postId": post_id, "permalink": permalink,
                       "message": published.get("message") or ""},
              links={"permalink": permalink} if permalink else {})

        if rule.get("storyCompanion"):
            # لا محوّل قصص API في التطبيق؛ السياسة كان يجب أن توقف، فلا ندّعي.
            stage("story_companion", "blocked",
                  error="لا يوجد محوّل نشر قصص API داخل التطبيق")
        else:
            stage("story_companion", "skipped")

        if permalink or post_id:
            stage("verify_live", "completed",
                  outputs={"postId": post_id, "permalink": permalink, "live": True},
                  links={"permalink": permalink} if permalink else {},
                  readback=True)
        else:
            stage("verify_live", "blocked",
                  error="المنصة لم ترجع معرّف/رابط منشور للقراءة الرجوعية")
        stage("comments_analytics", "skipped",
              outputs={"note": "متابعة التعليقات/الأرقام من شاشات المنصة؛ لا رد تلقائي"})
        result = stage("report", "completed",
                       outputs={"platform": platform, "postId": post_id,
                                "permalink": permalink})
        return {"ok": True, "item": result.get("item"),
                "message": published.get("message") or "اتنشر داخل القاعدة المعتمدة",
                "postId": post_id, "permalink": permalink}
    except Exception as error:  # noqa: BLE001 - نسجل ولا نكرر نشراً مجهولاً
        return _fail(run_id, "schedule_publish", actor,
                     str(error)[:300] or type(error).__name__, kind="network")
