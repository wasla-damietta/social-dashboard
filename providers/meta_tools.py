"""أدوات ميتا: كتالوج حقيقي بنداءات Graph API، مش روابط لصفحات ميتا.

كل أداة ليها:
- id واسم ومجموعة.
- method + path: النداء الفعلي على graph.facebook.com/v21.0.
- url: رابط التوثيق الرسمي — وكل رابط هنا اتفحص وردّ محتوى حقيقي.
  الأداة اللي مفيش لها رابط متأكد بتتعلم «بدون رابط» بدل ما نخترع واحد.
- access: إيه اللي محتاجه قبل ما تشتغل (مراجعة التطبيق / توثيق النشاط التجاري).
"""

GRAPH = "https://graph.facebook.com/v21.0"

# access: own = بيشتغل على أصولك أنت من غير مراجعة · review = محتاج App Review
#         + Advanced Access عشان يشتغل بره أصولك · verify = محتاج Business Verification
GROUPS = [
    ("facebook", "Facebook Pages"),
    ("instagram", "Instagram"),
    ("threads", "Threads"),
    ("messenger", "Messenger"),
    ("whatsapp", "WhatsApp Business"),
    ("ads", "Meta Ads / Marketing API"),
    ("business", "Meta Business Suite و Graph API"),
    ("capi", "Conversions API"),
]

# (id، الاسم، المجموعة، الشرح، method، path، حقول الإدخال، access، التوثيق)
TOOLS = [
    ("fb_publish", "نشر منشور على صفحة فيسبوك", "facebook",
     "بينشر نص على الصفحة، أو صورة برابط عام لو حطيت رابط صورة.",
     "POST", "/{page_id}/feed", ["message", "image_url"], "own",
     "https://developers.facebook.com/docs/pages-api/posts"),
    ("fb_insights", "إحصائيات صفحة فيسبوك", "facebook",
     "أرقام الصفحة: الوصول والتفاعل والزوار.",
     "GET", "/{page_id}/insights", ["metric", "period"], "own",
     "https://developers.facebook.com/docs/graph-api/reference/page/insights"),
    ("fb_comments", "تعليقات منشور على فيسبوك", "facebook",
     "بترجّع تعليقات منشور بالمعرّف بتاعه.",
     "GET", "/{post_id}/comments", ["post_id", "limit"], "own",
     "https://developers.facebook.com/docs/graph-api/reference/page-post/comments/"),
    ("fb_reply", "رد على تعليق فيسبوك", "facebook",
     "بيكتب رد على تعليق معيّن.",
     "POST", "/{comment_id}/comments", ["comment_id", "message"], "own",
     "https://developers.facebook.com/documentation/pages-api/comments-mentions"),

    ("ig_publish", "نشر على إنستجرام", "instagram",
     "حاوية صورة برابط عام ثم نشرها (خطوتين زي ما إنستجرام بيطلب).",
     "POST", "/{ig_user_id}/media", ["image_url", "caption"], "own",
     "https://developers.facebook.com/docs/instagram-platform/content-publishing"),
    ("ig_insights", "إحصائيات حساب إنستجرام", "instagram",
     "الوصول والتفاعل والمتابعين على الحساب التجاري.",
     "GET", "/{ig_user_id}/insights", ["metric", "period"], "own",
     "https://developers.facebook.com/docs/instagram-platform/insights"),
    ("ig_comments", "تعليقات منشور إنستجرام", "instagram",
     "تعليقات منشور إنستجرام بالمعرّف.",
     "GET", "/{ig_media_id}/comments", ["ig_media_id", "limit"], "own",
     "https://developers.facebook.com/docs/instagram-platform/comment-moderation"),
    ("ig_reply", "رد على تعليق إنستجرام", "instagram",
     "رد على تعليق على منشور إنستجرام.",
     "POST", "/{ig_comment_id}/replies", ["ig_comment_id", "message"], "own",
     "https://developers.facebook.com/docs/instagram-platform/comment-moderation"),

    ("threads_publish", "نشر على ثريدز", "threads",
     "حاوية نص ثم نشرها على حساب ثريدز.",
     "POST", "/{threads_user_id}/threads", ["text"], "own",
     "https://developers.facebook.com/docs/threads/posts"),
    ("threads_insights", "إحصائيات ثريدز", "threads",
     "مشاهدات ولايكات وردود منشور ثريدز.",
     "GET", "/{threads_media_id}/insights", ["threads_media_id", "metric"], "own",
     "https://developers.facebook.com/docs/threads/insights"),

    ("messenger_send", "إرسال رسالة ماسنجر", "messenger",
     "رسالة نصية لمستخدم عنده محادثة مفتوحة مع الصفحة.",
     "POST", "/{page_id}/messages", ["recipient_id", "message"], "review",
     "https://developers.facebook.com/docs/messenger-platform/send-messages"),
    ("messenger_reply", "رد على رسالة ماسنجر", "messenger",
     "رد مرتبط برسالة معيّنة (reply_to) جوّه المحادثة.",
     "POST", "/{page_id}/messages", ["recipient_id", "message", "reply_to"], "review",
     "https://developers.facebook.com/docs/messenger-platform/send-messages"),

    ("wa_send", "إرسال رسالة واتساب", "whatsapp",
     "رسالة نصية من رقم WhatsApp Business Cloud API.",
     "POST", "/{wa_phone_id}/messages", ["to", "message"], "verify",
     "https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages"),
    ("wa_templates", "قوالب واتساب", "whatsapp",
     "قوالب الرسائل المعتمدة على حساب WhatsApp Business.",
     "GET", "/{wa_business_id}/message_templates", ["limit"], "verify",
     "https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/overview"),

    ("ads_campaigns", "حملات ميتا الإعلانية", "ads",
     "كل الحملات على حساب الإعلانات بحالة كل واحدة.",
     "GET", "/act_{ad_account_id}/campaigns", ["fields", "limit"], "review",
     "https://developers.facebook.com/docs/marketing-api/reference/ad-campaign-group"),
    ("ads_insights", "مصروف ونتائج الحملات", "ads",
     "الإنفاق والنتائج (spend / impressions / clicks / actions) لفترة محددة.",
     "GET", "/act_{ad_account_id}/insights", ["date_preset", "fields"], "review",
     "https://developers.facebook.com/docs/marketing-api/insights"),

    ("capi_send", "إرسال حدث Conversions API", "capi",
     "حدث تحويل (Purchase مثلاً) على البيكسل — للقياس من غير متصفح.",
     "POST", "/{pixel_id}/events", ["event_name", "event_time", "value", "currency"], "verify",
     "https://developers.facebook.com/docs/marketing-api/conversions-api"),

    ("business_suite", "Meta Business Suite", "business",
     "لوحة إدارة النشاط التجاري — ويب مش API، بتتفتح جوّه المتصفح الداخلي للتطبيق.",
     "CONSOLE", "", [], "own", ""),
    ("graph_explorer", "Graph API Explorer", "business",
     "أداة تجربة نداءات Graph API — ويب، بتتفتح جوّه المتصفح الداخلي للتطبيق.",
     "CONSOLE", "", [], "own",
     "https://developers.facebook.com/docs/graph-api/guides/explorer/"),
]

ACCESS_TEXT = {
    "own": "بيشتغل على أصولك أنت (Admin/Dev) من غير مراجعة. بره أصولك: محتاج App Review + Advanced Access",
    "review": "محتاج App Review + Advanced Access للصلاحية، وتوثيق النشاط التجاري في حساب الأعمال",
    "verify": "محتاج توثيق النشاط التجاري (Business Verification) + حساب WhatsApp Business معتمد",
}

FIELD_LABELS = {
    "message": "نص الرسالة", "image_url": "رابط صورة عام (اختياري)", "metric": "المترية",
    "period": "الفترة (day/week)", "post_id": "معرّف المنشور", "limit": "عدد النتائج",
    "comment_id": "معرّف التعليق", "caption": "الكابشن", "ig_media_id": "معرّف منشور إنستجرام",
    "ig_comment_id": "معرّف تعليق إنستجرام", "text": "نص المنشور",
    "threads_media_id": "معرّف منشور ثريدز", "recipient_id": "معرّف المستخدم (PSID)",
    "reply_to": "معرّف الرسالة (MID)", "to": "رقم المستلم بالصيغة الدولية",
    "fields": "الحقول المطلوبة", "date_preset": "الفترة (last_7d مثلاً)",
    "event_name": "اسم الحدث", "event_time": "وقت الحدث (Unix)",
    "value": "القيمة", "currency": "العملة",
}

DEFAULTS = {"metric": "page_impressions", "period": "day", "limit": "25",
            "fields": "name,status,objective", "date_preset": "last_7d",
            "event_name": "Purchase", "currency": "EGP"}


def tools():
    """كل الأدوات مع حالة الرابط والوصول — للعرض في الواجهة."""
    out = []
    for tid, name, group, line, method, path, fields, access, url in TOOLS:
        out.append({"id": tid, "name": name, "group": group, "line": line,
                    "method": method, "path": path, "fields": fields,
                    "fieldLabels": [FIELD_LABELS.get(f, f) for f in fields],
                    "access": access, "accessText": ACCESS_TEXT[access],
                    "url": url, "noLink": not bool(url),
                    "console": method == "CONSOLE"})
    return out


def groups():
    return [{"id": gid, "name": name,
             "tools": [item for item in tools() if item["group"] == gid]}
            for gid, name in GROUPS]


def by_id(tool_id):
    return next((item for item in tools() if item["id"] == tool_id), None)
