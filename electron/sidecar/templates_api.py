"""مكتبة قوالب جاهزة لكل المجالات + مفضلة لكل مستخدم + اقتراحات المساعدين.

المساعدون (مدير Muse/الوكلاء) يقترحوا قوالب جديدة أو تحسينات، لكنها بتفضل
في طابور «بانتظار موافقتك» ومش بتتضاف للمكتبة إلا بعد موافقة المستخدم صراحة.
المفضلة والقوالب المعتمدة والاقتراحات بتتحفظ في مساحة المستخدم المعزولة.
"""
import json
import os
import secrets
import time

from providers import store

STATE = "templates_state.json"

DOMAINS = [
    ("agriculture", "زراعة وحدائق"), ("news", "أخبار"), ("education", "تعليم ومكتبة"),
    ("sports", "رياضة"), ("children", "أطفال وكرتون"), ("shop", "متجر ومنتجات"),
    ("food", "أكل ووصفات"), ("health", "صحة"), ("tech", "تقنية"),
    ("business", "أعمال وإعلانات"), ("occasions", "مناسبات ورمضان والعيد"),
    ("sea", "طقس وبحر وصيادين"), ("quotes", "حكم واقتباسات"),
    ("announcements", "إعلانات وتنبيهات"), ("offers", "عروض وخصومات"),
    ("competitions", "مسابقات"), ("covers", "أغلفة قصص وريلز"),
]
DOMAIN_IDS = [d[0] for d in DOMAINS]
PRESET_IDS = ("reel", "post", "portrait", "wide")
LAYOUTS = ("photo-top", "photo-full", "split", "center-card", "bar-bottom")


def _t(tid, name, domain, preset, title, subtitle, tags, primary, accent,
       font="Cairo", layout="photo-full"):
    return {"id": tid, "name": name, "domain": domain, "preset": preset,
            "title": title, "subtitle": subtitle, "hashtags": tags,
            "caption": title + " — " + subtitle + "\n" + tags,
            "colors": {"primary": primary, "accent": accent, "text": "#ffffff"},
            "font": font, "layout": layout,
            "slots": ["photo", "title", "subtitle", "logo"],
            "version": 1, "source": "seed",
            "changelog": [{"version": 1, "note": "قالب أساسي في المكتبة"}]}


SEED = [
    _t("agri-winter", "خضار الشتا", "agriculture", "reel", "ازرع في الشتا", "خطوات بسيطة في البلكونة", "#أوكسجين #زراعة_منزلية #خضار_شتوي", "#14532d", "#22c55e"),
    _t("agri-cuttings", "عُقَل الشتا", "agriculture", "reel", "سلسلة عُقَل الشتا", "عُقْلَة جديدة كل يوم", "#أوكسجين #عقل #تعقيل", "#166534", "#84cc16"),
    _t("agri-tip", "نصيحة زراعية", "agriculture", "post", "نصيحة اليوم", "غلطة بتقتل نباتك", "#أوكسجين #نصائح_زراعية", "#14532d", "#eab308", layout="center-card"),
    _t("news-breaking", "خبر عاجل", "news", "post", "عاجل", "تابع التفاصيل والمصدر", "#أخبار #عزبة_البرج #دمياط", "#7f1d1d", "#ef4444", layout="bar-bottom"),
    _t("news-daily", "نشرة اليوم", "news", "portrait", "أخبار النهاردة", "أهم ما حدث في مدينتك", "#أخبار_دمياط", "#1e3a8a", "#38bdf8"),
    _t("news-history", "من تاريخنا", "news", "post", "من تاريخ عزبة البرج", "حكاية من الماضي", "#تاريخ #عزبة_البرج", "#713f12", "#f59e0b", font="Georgia"),
    _t("edu-series", "سلسلة أخطاء المذاكرة", "education", "reel", "سلسلة أخطاء المذاكرة", "جزء جديد كل يوم", "#مكتبة_الشرقاوي #مذاكرة #امتحانات", "#1e40af", "#facc15"),
    _t("edu-exam", "ليلة الامتحان", "education", "post", "ليلة الامتحان", "نام بدري واصحى فايق", "#امتحانات #طلاب", "#312e81", "#818cf8", layout="center-card"),
    _t("edu-question", "سؤال للطلاب", "education", "post", "سؤال لطلابنا", "شاركنا إجابتك في التعليقات", "#مكتبة_الشرقاوي #تعليم", "#0f766e", "#2dd4bf"),
    _t("sport-result", "نتيجة مباراة", "sports", "post", "انتهت المباراة", "النتيجة والتفاصيل", "#نادي_زلموكة #كرة_قدم", "#065f46", "#34d399", layout="split"),
    _t("sport-preview", "قبل الماتش", "sports", "reel", "مباراة اليوم", "توقعاتك إيه؟", "#كرة_قدم #مباراة_اليوم", "#111827", "#f97316"),
    _t("sport-star", "نجم المباراة", "sports", "portrait", "نجم المباراة", "أداء يستحق التحية", "#رياضة", "#7c2d12", "#fb923c"),
    _t("kids-baroum", "برعوم يزرع", "children", "reel", "برعوم يزرع", "حلقة جديدة للأطفال", "#برعوم #زراعة_للأطفال #أوكسجين", "#15803d", "#fde047"),
    _t("kids-learn", "اتعلم والعب", "children", "post", "اتعلم والعب", "نشاط بسيط في البيت", "#أطفال #تعليم_باللعب", "#0369a1", "#7dd3fc", layout="center-card"),
    _t("kids-story", "حكاية قبل النوم", "children", "portrait", "حكاية النهاردة", "قصة قصيرة للأطفال", "#حكايات_أطفال", "#6d28d9", "#c4b5fd", font="Almarai"),
    _t("shop-product", "منتج جديد", "shop", "post", "وصل حديثًا", "متوفر الآن في المكتبة", "#مكتبة_الشرقاوي #منتجات", "#9a3412", "#fdba74", layout="photo-top"),
    _t("shop-price", "سعر وعرض", "shop", "post", "عرض خاص", "الكمية محدودة", "#عروض #تسوق", "#991b1b", "#fca5a5"),
    _t("shop-back", "العودة للمدارس", "shop", "portrait", "العودة للمدارس", "كل مستلزماتك في مكان واحد", "#مدارس #مكتبة_الشرقاوي", "#1d4ed8", "#93c5fd"),
    _t("food-recipe", "وصفة سريعة", "food", "reel", "وصفة في دقيقة", "مكونات بسيطة من مطبخك", "#وصفات #طبخ", "#9a3412", "#fb923c"),
    _t("food-healthy", "أكل صحي", "food", "post", "طبق صحي", "فوائد على السفرة", "#أكل_صحي", "#166534", "#86efac"),
    _t("food-dessert", "حلو النهاردة", "food", "portrait", "حلو النهاردة", "جربه وقولنا رأيك", "#حلويات", "#831843", "#f9a8d4"),
    _t("health-tip", "نصيحة صحية", "health", "post", "صحتك أولًا", "نصيحة بسيطة كل يوم", "#صحة", "#0e7490", "#67e8f9", layout="center-card"),
    _t("health-water", "اشرب مية", "health", "reel", "افتكر تشرب مية", "عادة صغيرة فرق كبير", "#صحة #عادات_صحية", "#075985", "#38bdf8"),
    _t("health-sleep", "نوم صحي", "health", "post", "نام كويس", "راحة جسمك وعقلك", "#نوم #صحة", "#3730a3", "#a5b4fc"),
    _t("tech-tip", "حيلة تقنية", "tech", "reel", "حيلة في موبايلك", "هتوفر عليك وقت", "#تقنية #حيل", "#111827", "#22d3ee"),
    _t("tech-app", "تطبيق الأسبوع", "tech", "post", "تطبيق يستحق التجربة", "مميزاته باختصار", "#تطبيقات", "#1e293b", "#818cf8"),
    _t("tech-security", "أمان حسابك", "tech", "post", "احمِ حسابك", "خطوات الأمان الأساسية", "#أمان #تقنية", "#450a0a", "#f87171"),
    _t("biz-ad", "إعلان محلي", "business", "post", "خدمة في منطقتك", "تواصل معانا النهاردة", "#إعلان #خدمات", "#713f12", "#fbbf24", layout="split"),
    _t("biz-open", "افتتاح", "business", "portrait", "افتتحنا", "أهلًا بيكم في مكاننا الجديد", "#افتتاح", "#7c2d12", "#fdba74"),
    _t("biz-thanks", "شكر العملاء", "business", "post", "شكرًا لثقتكم", "بيكم بنكبر", "#شكرًا", "#14532d", "#4ade80", layout="center-card"),
    _t("occ-ramadan", "رمضان كريم", "occasions", "post", "رمضان كريم", "كل سنة وأنتم طيبين", "#رمضان", "#14532d", "#facc15", font="Georgia"),
    _t("occ-eid", "عيد سعيد", "occasions", "post", "عيد سعيد", "تقبل الله منا ومنكم", "#عيد", "#065f46", "#fde68a"),
    _t("occ-friday", "جمعة مباركة", "occasions", "reel", "جمعة مباركة", "صباح الخير والبركة", "#جمعة_مباركة", "#134e4a", "#5eead4"),
    _t("sea-weather", "حالة البحر", "sea", "post", "حالة البحر النهاردة", "تنبيه للصيادين قبل الخروج", "#البحر #الصيادين #عزبة_البرج", "#0c4a6e", "#38bdf8", layout="bar-bottom"),
    _t("sea-fishprice", "أسعار السمك", "sea", "post", "أسعار السمك اليوم", "من سوق عزبة البرج", "#أسعار_السمك #دمياط", "#164e63", "#22d3ee"),
    _t("sea-greece", "صيادين اليونان", "sea", "post", "ركن الصيادين المصريين في اليونان", "كل ما يهمك", "#الصيادين_المصريين #اليونان", "#1e3a8a", "#facc15"),
    _t("quote-morning", "حكمة الصباح", "quotes", "post", "صباح الخير", "كلمة تفتح نفسك لليوم", "#حكمة #صباح_الخير", "#78350f", "#fcd34d", layout="center-card", font="Georgia"),
    _t("quote-patience", "صبر وأمل", "quotes", "reel", "الصبر مفتاح الفرج", "خليك واثق", "#أمل", "#365314", "#bef264"),
    _t("quote-thanks", "شكر وامتنان", "quotes", "post", "الحمد لله", "على كل نعمة", "#الحمد_لله", "#134e4a", "#99f6e4"),
    _t("ann-alert", "تنبيه مهم", "announcements", "post", "تنبيه مهم", "يرجى الانتباه", "#تنبيه", "#7f1d1d", "#fca5a5", layout="bar-bottom"),
    _t("ann-event", "موعد وفعالية", "announcements", "portrait", "موعدنا قريب", "التفاصيل في المنشور", "#فعالية", "#581c87", "#d8b4fe"),
    _t("ann-winner", "إعلان فائز", "announcements", "post", "مبروك للفائز", "شكرًا لكل المشاركين", "#مبروك", "#713f12", "#fde047"),
    _t("offer-discount", "خصم كبير", "offers", "post", "خصم النهاردة", "لفترة محدودة", "#خصم #عرض", "#991b1b", "#fbbf24", layout="split"),
    _t("offer-bundle", "عرض الحزمة", "offers", "portrait", "خد اتنين ووفر", "عرض يستاهل", "#عروض", "#9a3412", "#fed7aa"),
    _t("offer-free", "هدية مجانية", "offers", "reel", "هدية لمتابعينا", "شارك واكسب", "#هدية", "#831843", "#f9a8d4"),
    _t("comp-photo", "مسابقة أجمل صورة", "competitions", "post", "مسابقة أجمل صورة", "شارك بصورتك واكسب", "#مسابقة #أوكسجين", "#166534", "#facc15"),
    _t("comp-question", "سؤال وجواب", "competitions", "reel", "مين يعرف الإجابة؟", "جاوب في التعليقات", "#مسابقة", "#1e40af", "#93c5fd"),
    _t("comp-guess", "خمّن واكسب", "competitions", "post", "ما هذا؟", "خمّن وشاركنا", "#ما_هذا", "#713f12", "#fcd34d"),
    _t("cover-reel", "غلاف ريلز", "covers", "reel", "عنوان الريلز", "شوف للآخر", "#ريلز", "#111827", "#f472b6"),
    _t("cover-story", "غلاف قصة", "covers", "reel", "جديد النهاردة", "اسحب وشوف", "#قصة", "#312e81", "#a5b4fc"),
    _t("cover-series", "غلاف سلسلة", "covers", "reel", "سلسلة جديدة", "حلقة كل يوم", "#سلسلة", "#14532d", "#86efac"),
]


def _path():
    return os.path.join(store.workspace_folder(), STATE)


def _load():
    try:
        with open(_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            data.setdefault("favorites", [])
            data.setdefault("custom", [])
            data.setdefault("proposals", [])
            return data
    except (OSError, ValueError):
        pass
    return {"favorites": [], "custom": [], "proposals": []}


def _save(data):
    target = _path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = "%s.tmp-%d-%s" % (target, os.getpid(), secrets.token_hex(4))
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, target)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass


def _clean(value, limit=160):
    return str(value or "").strip()[:limit]


def _all(state):
    return SEED + state["custom"]


def listing(payload=None):
    payload = payload if isinstance(payload, dict) else {}
    state = _load()
    favorites = set(state["favorites"])
    domain = _clean(payload.get("domain"), 30)
    query = _clean(payload.get("q"), 200).lower()
    fav_only = bool(payload.get("favoritesOnly"))
    out = []
    for tpl in _all(state):
        if domain and tpl["domain"] != domain:
            continue
        if fav_only and tpl["id"] not in favorites:
            continue
        if query and query not in (tpl["name"] + " " + tpl["title"]).lower():
            continue
        out.append(dict(tpl, favorite=tpl["id"] in favorites))
    # المفضلة الأول، وبعدين ترتيب المجالات
    out.sort(key=lambda t: (not t["favorite"], DOMAIN_IDS.index(t["domain"])
                            if t["domain"] in DOMAIN_IDS else 99, t["name"]))
    counts = {}
    for tpl in _all(state):
        counts[tpl["domain"]] = counts.get(tpl["domain"], 0) + 1
    return {"ok": True, "templates": out, "count": len(out),
            "domains": [{"id": d, "label": label, "count": counts.get(d, 0)}
                        for d, label in DOMAINS],
            "favoritesCount": len(favorites),
            "proposals": [p for p in state["proposals"] if p["status"] == "pending"],
            "note": "اقتراحات المساعدين ما بتتضافش للمكتبة إلا بعد موافقتك."}


def toggle_favorite(payload):
    payload = payload if isinstance(payload, dict) else {}
    tpl_id = _clean(payload.get("id"), 60)
    state = _load()
    if tpl_id not in [t["id"] for t in _all(state)]:
        return {"ok": False, "message": "القالب مش موجود"}
    if tpl_id in state["favorites"]:
        state["favorites"].remove(tpl_id)
        favorite = False
    else:
        state["favorites"].append(tpl_id)
        favorite = True
    _save(state)
    return {"ok": True, "id": tpl_id, "favorite": favorite,
            "favoritesCount": len(state["favorites"])}


def _validate_template(raw):
    raw = raw if isinstance(raw, dict) else {}
    name, domain = _clean(raw.get("name"), 80), _clean(raw.get("domain"), 30)
    if not name:
        return None, "اسم القالب مطلوب"
    if domain not in DOMAIN_IDS:
        return None, "مجال القالب غير معروف"
    preset = _clean(raw.get("preset"), 20) or "post"
    if preset not in PRESET_IDS:
        return None, "مقاس القالب غير معروف"
    layout = _clean(raw.get("layout"), 20) or "photo-full"
    if layout not in LAYOUTS:
        return None, "تخطيط القالب غير معروف"
    colors = raw.get("colors") if isinstance(raw.get("colors"), dict) else {}
    tpl = _t("tpl-" + secrets.token_hex(5), name, domain, preset,
             _clean(raw.get("title"), 100) or name,
             _clean(raw.get("subtitle"), 140),
             _clean(raw.get("hashtags"), 200),
             _clean(colors.get("primary"), 20) or "#14532d",
             _clean(colors.get("accent"), 20) or "#22c55e",
             font=_clean(raw.get("font"), 40) or "Cairo", layout=layout)
    return tpl, ""


def propose(payload):
    """المساعد يقترح قالب جديد أو تحسين قالب موجود — بيروح لطابور الموافقة بس."""
    payload = payload if isinstance(payload, dict) else {}
    tpl, error = _validate_template(payload.get("template") or payload)
    if error:
        return {"ok": False, "message": error}
    state = _load()
    improve_of = _clean(payload.get("improveOf"), 60)
    if improve_of and improve_of not in [t["id"] for t in _all(state)]:
        return {"ok": False, "message": "القالب المراد تحسينه مش موجود"}
    if any(p["status"] == "pending" and p["template"]["name"] == tpl["name"]
           for p in state["proposals"]):
        return {"ok": True, "duplicate": True, "message": "الاقتراح ده مستني موافقتك أصلًا"}
    proposal = {"id": "prop-" + secrets.token_hex(5), "status": "pending",
                "by": _clean(payload.get("by"), 60) or "مساعد Muse",
                "reason": _clean(payload.get("reason"), 300),
                "improveOf": improve_of, "template": tpl,
                "createdAt": time.strftime("%Y-%m-%d %H:%M")}
    state["proposals"].append(proposal)
    _save(state)
    return {"ok": True, "proposal": proposal,
            "message": "الاقتراح في طابور الموافقة — مش هيتضاف إلا بموافقتك"}


def decide_proposal(payload):
    payload = payload if isinstance(payload, dict) else {}
    state = _load()
    for proposal in state["proposals"]:
        if proposal["id"] != payload.get("id") or proposal["status"] != "pending":
            continue
        if not payload.get("approve"):
            proposal["status"] = "rejected"
            _save(state)
            return {"ok": True, "status": "rejected"}
        proposal["status"] = "approved"
        tpl = proposal["template"]
        if proposal.get("improveOf"):
            for existing in state["custom"]:
                if existing["id"] == proposal["improveOf"]:
                    existing.update({k: tpl[k] for k in
                                     ("name", "title", "subtitle", "hashtags",
                                      "caption", "colors", "font", "layout", "preset")})
                    existing["version"] = existing.get("version", 1) + 1
                    existing.setdefault("changelog", []).append(
                        {"version": existing["version"],
                         "note": proposal.get("reason") or "تحسين من المساعد"})
                    _save(state)
                    return {"ok": True, "status": "approved", "template": existing}
            # تحسين قالب أساسي: بيتحفظ كنسخة مخصصة جديدة عشان الأصل يفضل موجود
            tpl["source"] = "assistant-improvement"
        else:
            tpl["source"] = "assistant"
        tpl["changelog"] = [{"version": 1, "note": proposal.get("reason")
                             or "اقتراح مساعد وافق عليه المستخدم"}]
        state["custom"].append(tpl)
        _save(state)
        return {"ok": True, "status": "approved", "template": tpl}
    return {"ok": False, "message": "الاقتراح مش موجود أو اتحسم قبل كده"}


_IDEAS = [
    ("agriculture", "تقويم الزراعة الشهري", "إيه يتزرع الشهر ده"),
    ("news", "ملخص الأسبوع", "أهم أخبار الأسبوع في صورة واحدة"),
    ("education", "جدول مراجعة", "خطة مراجعة قبل الامتحان"),
    ("sports", "ترتيب الدوري", "جدول الترتيب بعد الجولة"),
    ("children", "برعوم يسأل", "سؤال تفاعلي للأطفال"),
    ("shop", "منتج اليوم", "تسليط ضوء على منتج"),
    ("food", "من مطبخنا", "وصفة من مكونات البيت"),
    ("health", "عادة الأسبوع", "عادة صحية صغيرة"),
    ("tech", "أخبار التقنية", "جديد التطبيقات والأجهزة"),
    ("business", "قصة نجاح", "حكاية مشروع محلي"),
    ("occasions", "تهنئة خاصة", "مناسبة سعيدة"),
    ("sea", "نشرة الصيادين", "طقس وبحر وأسعار"),
    ("quotes", "كلمة اليوم", "اقتباس يلهمك"),
    ("announcements", "تذكير بالموعد", "ما تنساش الموعد"),
    ("offers", "عرض نهاية الأسبوع", "خصم لفترة قصيرة"),
    ("competitions", "تحدي الأسبوع", "شارك واكسب"),
    ("covers", "غلاف بث مباشر", "لايف النهاردة"),
]


def generate_suggestions(payload=None):
    """المساعدون يقترحوا باستمرار: بنملأ المجالات الأقل قوالب الأول.

    الاقتراحات بتروح لطابور الموافقة بس — مفيش إضافة تلقائية للمكتبة.
    """
    payload = payload if isinstance(payload, dict) else {}
    try:
        limit = min(10, max(1, int(payload.get("limit") or 5)))
    except (TypeError, ValueError):
        limit = 5
    state = _load()
    counts = {}
    for tpl in _all(state):
        counts[tpl["domain"]] = counts.get(tpl["domain"], 0) + 1
    existing_names = {t["name"] for t in _all(state)}
    pending_names = {p["template"]["name"] for p in state["proposals"]
                     if p["status"] == "pending"}
    ideas = sorted(_IDEAS, key=lambda idea: counts.get(idea[0], 0))
    created = []
    for domain, name, subtitle in ideas:
        if len(created) >= limit:
            break
        if name in existing_names or name in pending_names:
            continue
        result = propose({"by": "مساعدو Muse",
                          "reason": "تطوير مستمر: مجال «%s» محتاج قوالب أكتر"
                          % dict(DOMAINS).get(domain, domain),
                          "template": {"name": name, "domain": domain,
                                       "preset": "post", "title": name,
                                       "subtitle": subtitle,
                                       "hashtags": "#قوالب"}})
        if result.get("ok") and result.get("proposal"):
            created.append(result["proposal"])
    return {"ok": True, "created": len(created), "proposals": created,
            "message": "اتعمل %d اقتراح في طابور موافقتك" % len(created)}
