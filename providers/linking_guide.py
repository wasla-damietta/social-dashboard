"""دليل الربط: كل منصة يدعمها التطبيق، طريقة ربطها، خطواتها بالعربي، وإيه اللي بتحتاجه.

كل رابط هنا هو نفس الرابط المتحقق منه في كتالوج المزوّدين أو أدوات ميتا (اتفحص
وقتها وردّ محتوى حقيقي). الحالة بتتطبع مع كل صف:
  ✓ اتفحص وردّ محتوى · ⚠ الصفحة موجودة بس بترفض الفحص الآلي · ? محتاج تأكيد · بدون رابط
"""
from providers import catalog, meta_tools, provider_groups

# خطوات عامة لكل نوع ربط
STEPS = {
    "oauth": [
        "اضغط زر الربط في البطاقة — الصفحة بتتفتح جوّه التطبيق (مش في متصفح برّه).",
        "سجّل دخولك بنفسك على حسابك في المنصة.",
        "وافق على الصلاحيات المطلوبة للتطبيق.",
        "التطبيق يستلم الرمز ويخزنه مشفّر على الجهاز، والحالة تبقى «متصل».",
    ],
    "free": [
        "افتح صفحة المفاتيح من البطاقة جوّه التطبيق.",
        "سجّل دخول أو أنشئ حساب مجاني بنفسك.",
        "أنشئ مفتاح API من صفحة المفاتيح.",
        "الصق المفتاح في «أضف مفتاح» — بيتخزن مشفّر وبعدها اضغط «اختبر».",
    ],
    "key": [
        "افتح صفحة المفاتيح من البطاقة جوّه التطبيق.",
        "سجّل دخولك بنفسك (ومحتاج رصيد أو خطة مدفوعة عند معظمهم).",
        "أنشئ مفتاح API والصقه في «أضف مفتاح».",
        "اضغط «اختبر» — لو رجع رد سليم الحالة تبقى «متصل».",
    ],
    "compatible": [
        "هات رابط الـAPI ومفتاحه من مزوّدك.",
        "«أضف مزوّد متوافق» → الاسم، رابط الـbase، والمفتاح.",
        "اضغط «اختبر» للتأكد إنه بيرد.",
    ],
}

SUPPLY = {
    "oauth": "دخولك على حسابك في المنصة (مفيش مفتاح تنسخه)",
    "free": "مفتاح API مجاني (بعضهم بيشتغل بدون مفتاح)",
    "key": "مفتاح API + رصيد أو خطة مدفوعة عند المزوّد",
    "compatible": "رابط base URL + مفتاح",
}

GATES = {
    "oauth": "مفيش بوابة موافقة من ميتا/غيرها — الصلاحيات بتتحدد وقت الدخول",
    "free": "مفيش دفع، بس فيه حد استخدام يومي",
    "key": "محتاج رصيد مدفوع مسبقاً أو خطة",
    "compatible": "بيعتمد على المزوّد نفسه",
}

# بوابات معروفة بالدليل (مراجعة تطبيق / توثيق نشاط تجاري / تسجيل تطبيق مطوّر)
KNOWN_GATES = {
    "muse": "مدفوع بالاستخدام (pay-as-you-go) ووسيلة دفع على حساب ميتا قبل أول نداء",
    "pollinations": "مفتاح اختياري؛ النسخة المجانية فيها حد وأبعاد أقل",
}

# حالة الرابط زي ما اتفحص في الكتالوج
VERIFIED = {key: "✓" for key in catalog.WEBSITES}
for key, mark in {
    "deepseek": "⚠", "xai": "⚠", "cloudflare": "⚠", "ideogram": "⚠",
    "leonardo": "⚠", "playht": "?",
}.items():
    VERIFIED[key] = mark


def _row(name, group, method, steps, supply, gate, url, mark, note=""):
    return {"platform": name, "group": group, "method": method, "steps": steps,
            "supply": supply, "gate": gate, "url": url or "", "urlMark": mark,
            "note": note}


def rows():
    out = []
    groups = {item[0]: item for item in provider_groups.entries()}
    seen = set()
    for key, name, mark, color, site, kind, group_title in provider_groups.entries():
        if key in seen:
            continue
        seen.add(key)
        method = {provider_groups.OAUTH: "OAuth — دخول بحساب المنصة",
                  provider_groups.FREE: "مجاني — مفتاح أو بدون مفتاح",
                  provider_groups.KEY: "مفتاح API",
                  provider_groups.COMPATIBLE: "متوافق مع OpenAI"}.get(kind, kind)
        gate = KNOWN_GATES.get(key) or GATES.get(kind, "")
        out.append(_row(name, group_title, method, STEPS.get(kind, []), SUPPLY.get(kind, ""),
                        gate, catalog.website(key) if key in catalog.BY_KEY else site,
                        VERIFIED.get(key, "?")))
    # أدوات ميتا
    for tool in meta_tools.tools():
        out.append(_row(tool["name"], "Meta — " + dict(meta_tools.GROUPS).get(tool["group"], tool["group"]),
                        "Graph API" if not tool["console"] else "لوحة ويب داخل التطبيق",
                        ["افتح «بيانات ميتا» والصق رمز الوصول (بيتخزن مشفّر).",
                         "املأ المعرّفات المطلوبة (صفحة/حساب/بكسل/حساب إعلانات).",
                         "اضغط «نفّذ» — النداء بيتم من جوه التطبيق على Graph API.",
                         "لو ميتا رفضت بصلاحية، الرسالة بتقول الصلاحية الناقصة بالعربي."],
                        "رمز وصول ميتا + معرّفات الأصول",
                        tool["accessText"],
                        tool["url"], "✓" if tool["url"] else "بدون رابط",
                        "لوحة ويب مش API" if tool["console"] else ""))
    return out


def markdown():
    lines = ["# دليل ربط المنصات في Social Counter", "",
             "كل صف: المنصة، المجموعة، طريقة الربط، الخطوات، اللي بتقدمه، وأي بوابة قبل الاستخدام.",
             "حالة الرابط: ✓ اتفحص وردّ محتوى · ⚠ الصفحة موجودة بترفض الفحص الآلي · ? محتاج تأكيد · بدون رابط", ""]
    lines.append("| المنصة | المجموعة | طريقة الربط | الخطوات | اللي بتقدمه | البوابة | الرابط | حالة الرابط |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for row in rows():
        steps = " ← ".join(row["steps"]) if row["steps"] else "—"
        link = row["url"] if row["url"] else "بدون رابط"
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row["platform"], row["group"], row["method"], steps.replace("|", "/"),
            row["supply"], row["gate"].replace("|", "/"), link, row["urlMark"]))
    return "\n".join(lines) + "\n"
