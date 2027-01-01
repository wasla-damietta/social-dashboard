/* كتالوج v52: إضافات وتطبيقات محادثة وأدوات ذكاء اصطناعي وطرق ربط وقواعد نشر.
   ملف وصفي فقط: لا ينفّذ ربطًا ولا يدّعي أن أي خدمة مربوطة داخل التطبيق.
   الحالات الصادقة: setup = يحتاج إعدادًا/مفتاحًا/تسجيلًا، catalog = في الكتالوج فقط،
   manual = يدوي عبر المتصفح الخارجي أو الاستيراد. لا موارد خارجية. */
(function () {
  "use strict";

  var CATEGORIES = [
    "النشر والجدولة", "ذكاء اصطناعي: صور", "ذكاء اصطناعي: فيديو",
    "ذكاء اصطناعي: صوت", "ذكاء اصطناعي: موسيقى", "ذكاء اصطناعي: كتابة",
    "ذكاء اصطناعي: ترجمة", "البث المباشر والمؤثرات", "المتجر والطلبات",
    "الأخبار", "التعليم والدورات", "التحليلات والأرباح والمهام الأسبوعية",
    "النسخ الاحتياطي والمزامنة", "الألعاب", "تطبيقات المحادثة",
    "البريد والنشرة البريدية", "الخرائط والطقس", "الرياضة", "الزراعة",
    "صور المخزون", "المحاسبة والفواتير", "الأمان"
  ];

  /* طرق الربط الخمس — تُستخدم معرّفاتها في linkMethods بكل عنصر. */
  var LINK_METHODS = [
    { id: "oauth", name: "تسجيل دخول رسمي (OAuth)",
      desc: "تسجّل الدخول في صفحة المنصة الرسمية بالمتصفح الخارجي وتمنح صلاحيات محددة، من غير ما التطبيق يشوف كلمة السر.",
      needs: "حساب على المنصة + موافقة على الصلاحيات المطلوبة",
      note: "الصلاحيات الفعلية بتتحدد من المنصة، وممكن تتلغي من إعدادات حسابك في أي وقت." },
    { id: "api-key", name: "مفتاح API",
      desc: "تلصق مفتاح API من لوحة الخدمة داخل التطبيق، وبيتخزن مشفّرًا على جهازك.",
      needs: "حساب خدمة + مفتاح API صالح (وممكن يحتاج خطة مدفوعة)",
      note: "المفتاح سرّي: ما يتبعتش في الشات ولا يتنشر، ولو اتسرب يتلغي ويتعمل غيره." },
    { id: "bot-token", name: "توكن بوت",
      desc: "تعمل بوت رسمي (زي بوت تيليجرام أو ديسكورد) وتلصق التوكن داخل التطبيق.",
      needs: "بوت مُنشأ من أداة المنصة الرسمية + إضافته للقناة/المجموعة بصلاحيات مناسبة",
      note: "البوت بيشتغل بس في الأماكن اللي اتضاف فيها، ومش بديل عن حسابك الشخصي." },
    { id: "browser-login", name: "متصفح خارجي ثم إدارة داخلية",
      desc: "تسجّل الدخول بنفسك في المتصفح الخارجي، وبعدها تدير المحتوى من جوه التطبيق في حدود ما تسمح به المنصة.",
      needs: "تسجيل دخول يدوي منك في المتصفح الخارجي",
      note: "التطبيق ما بيخزنش كلمة سرك، وأي خطوة المنصة تطلب تأكيدها بتتعمل يدويًا." },
    { id: "manual", name: "يدوي / استيراد وتصدير ملفات",
      desc: "تجهّز المحتوى في التطبيق وتصدّره (نص/صورة/فيديو/CSV) وتنشره أو تستورده بنفسك.",
      needs: "لا مفاتيح ولا صلاحيات — خطوة يدوية منك عند النشر أو الاستيراد",
      note: "دي الطريقة المضمونة لما المنصة ما بتوفّرش ربطًا رسميًا مناسبًا." }
  ];

  /* كل إضافة: {id, name, cat, status, linkMethods, desc} — الحالة صادقة دائمًا. */
  var PLUGINS = [
    /* النشر والجدولة */
    { id: "pub-multi", name: "نشر متعدد المنصات", cat: "النشر والجدولة", status: "setup", linkMethods: ["oauth", "api-key", "browser-login"], desc: "نشر نفس المنشور على أكتر من منصة مربوطة، مع تعديل النص والمقاس لكل منصة." },
    { id: "pub-schedule", name: "جدولة المنشورات", cat: "النشر والجدولة", status: "catalog", linkMethods: ["oauth", "manual"], desc: "تقويم جدولة باليوم والساعة، والنشر الفعلي بيحتاج منصة مربوطة أو خطوة يدوية." },
    { id: "pub-queue", name: "طابور النشر والموافقة", cat: "النشر والجدولة", status: "catalog", linkMethods: ["manual"], desc: "تجميع المنشورات الجاهزة في طابور ومراجعتها قبل ما تطلع، من غير نشر مفاجئ." },
    { id: "pub-story", name: "نشر القصص (Story)", cat: "النشر والجدولة", status: "setup", linkMethods: ["oauth", "browser-login", "manual"], desc: "تجهيز قصة بصورة وعنوان قصير لكل منشور، والنشر حسب ما تسمح به المنصة." },
    { id: "pub-reels", name: "نشر الريلز والفيديو القصير", cat: "النشر والجدولة", status: "setup", linkMethods: ["oauth", "api-key", "manual"], desc: "رفع فيديو قصير بعنوان ووصف وهاشتاجات، مع غلاف واضح غير أسود." },
    { id: "pub-hashtags", name: "اقتراح الهاشتاجات", cat: "النشر والجدولة", status: "catalog", linkMethods: ["manual"], desc: "مجموعات هاشتاجات محفوظة حسب الموضوع، تتلصق في المنشور قبل النشر." },
    { id: "pub-crosspost", name: "مشاركة في المجموعات", cat: "النشر والجدولة", status: "manual", linkMethods: ["browser-login", "manual"], desc: "مشاركة منشور الصفحة في مجموعاتك باسم الصفحة، وبتتعمل يدويًا من المتصفح." },
    { id: "pub-calendar-view", name: "تقويم المحتوى الشهري", cat: "النشر والجدولة", status: "catalog", linkMethods: ["manual"], desc: "عرض شهري للمنشورات المجدولة والمنشورة عشان تشوف الفجوات والتكرار." },

    /* ذكاء اصطناعي: صور */
    { id: "ai-image-gen", name: "توليد صور بالذكاء الاصطناعي", cat: "ذكاء اصطناعي: صور", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "إنشاء صورة من وصف نصي بخدمة خارجية محتاجة حسابًا أو مفتاحًا." },
    { id: "ai-image-edit", name: "تحرير الصور بالذكاء الاصطناعي", cat: "ذكاء اصطناعي: صور", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "تعديل صورة موجودة: إزالة عناصر، تغيير خلفية، أو تحسين إضاءة." },
    { id: "ai-bg-remove", name: "إزالة الخلفية", cat: "ذكاء اصطناعي: صور", status: "setup", linkMethods: ["api-key", "manual"], desc: "قصّ الخلفية من صورة منتج أو شخصية وتجهيزها للتصميم." },
    { id: "ai-upscale", name: "تكبير وتحسين جودة الصور", cat: "ذكاء اصطناعي: صور", status: "setup", linkMethods: ["api-key"], desc: "رفع دقة صورة صغيرة بخدمة خارجية — ومش بديل عن الأصل عالي الدقة عند البيع." },
    { id: "ai-thumbnail", name: "أغلفة ومصغّرات", cat: "ذكاء اصطناعي: صور", status: "catalog", linkMethods: ["manual"], desc: "قوالب أغلفة ريلز وفيديو بعنوان كبير وصورة واضحة بمقاسات المنصات." },

    /* ذكاء اصطناعي: فيديو */
    { id: "ai-video-gen", name: "توليد فيديو بالذكاء الاصطناعي", cat: "ذكاء اصطناعي: فيديو", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "تحويل وصف أو صورة لمقطع متحرك بخدمة خارجية محتاجة رصيدًا أو خطة." },
    { id: "ai-video-cartoon", name: "حلقات كرتون بشخصية ثابتة", cat: "ذكاء اصطناعي: فيديو", status: "setup", linkMethods: ["api-key", "browser-login", "manual"], desc: "مشاهد كرتون متحركة بشخصية واحدة ثابتة، والتحريك الفعلي بخدمة خارجية." },
    { id: "ai-video-captions", name: "ترجمة مصاحبة تلقائية (كابشن)", cat: "ذكاء اصطناعي: فيديو", status: "setup", linkMethods: ["api-key", "manual"], desc: "تفريغ الكلام وكتابته على الفيديو، مع مراجعة يدوية قبل النشر." },
    { id: "ai-video-trim", name: "قصّ وتجميع المقاطع", cat: "ذكاء اصطناعي: فيديو", status: "catalog", linkMethods: ["manual"], desc: "تحديد نقاط القصّ وترتيب المقاطع، والتصدير حسب إمكانيات الجهاز." },

    /* ذكاء اصطناعي: صوت */
    { id: "ai-voice-tts", name: "تعليق صوتي (نص لصوت)", cat: "ذكاء اصطناعي: صوت", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "تحويل نص مشكّل لتعليق صوتي عربي، مع سماع ومراجعة النطق قبل النشر." },
    { id: "ai-voice-clone", name: "استنساخ الصوت", cat: "ذكاء اصطناعي: صوت", status: "setup", linkMethods: ["api-key"], desc: "صوت شبيه بصوتك من عيّنة تسجّلها بنفسك وبموافقتك، بخدمة خارجية." },
    { id: "ai-voice-clean", name: "تنقية الصوت وإزالة الضوضاء", cat: "ذكاء اصطناعي: صوت", status: "setup", linkMethods: ["api-key", "manual"], desc: "تقليل ضوضاء الخلفية من تسجيل صوتي قبل المونتاج." },
    { id: "ai-speech-to-text", name: "تفريغ صوتي لنص", cat: "ذكاء اصطناعي: صوت", status: "setup", linkMethods: ["api-key"], desc: "تحويل تسجيل أو فيديو لنص مكتوب قابل للتحرير والبحث." },

    /* ذكاء اصطناعي: موسيقى */
    { id: "ai-music-gen", name: "توليد موسيقى خلفية", cat: "ذكاء اصطناعي: موسيقى", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "موسيقى هادية تحت التعليق الصوتي من وصف نصي، بخدمة خارجية." },
    { id: "ai-sfx", name: "مؤثرات صوتية", cat: "ذكاء اصطناعي: موسيقى", status: "catalog", linkMethods: ["manual"], desc: "مكتبة مؤثرات قصيرة للانتقالات والتنبيهات، تُستورد كملفات." },
    { id: "ai-music-license", name: "فحص ترخيص الموسيقى", cat: "ذكاء اصطناعي: موسيقى", status: "manual", linkMethods: ["manual"], desc: "تذكير بمراجعة ترخيص أي مقطع قبل النشر التجاري، يدويًا من مصدره." },

    /* ذكاء اصطناعي: كتابة */
    { id: "ai-writing-captions", name: "كتابة عناوين ووصف المنشورات", cat: "ذكاء اصطناعي: كتابة", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "مسودات عنوان ووصف وسؤال تفاعل، وانت تراجع وتعدّل قبل النشر." },
    { id: "ai-writing-scripts", name: "كتابة سكربت ريلز", cat: "ذكاء اصطناعي: كتابة", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "سكربت قصير بهوك في أول ثوانٍ وخطوات واضحة وسؤال ختامي." },
    { id: "ai-writing-ideas", name: "أفكار محتوى أسبوعية", cat: "ذكاء اصطناعي: كتابة", status: "catalog", linkMethods: ["manual"], desc: "قوائم أفكار حسب المجال والموسم، تختار منها وتحوّلها لمنشورات." },
    { id: "ai-writing-proof", name: "تدقيق لغوي وتشكيل", cat: "ذكاء اصطناعي: كتابة", status: "setup", linkMethods: ["api-key", "manual"], desc: "مراجعة النص وتشكيله تشكيلًا صحيحًا عشان النطق يطلع مظبوط." },

    /* ذكاء اصطناعي: ترجمة */
    { id: "ai-translate-text", name: "ترجمة نصوص", cat: "ذكاء اصطناعي: ترجمة", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "ترجمة منشورات ووصف بين العربية ولغات تانية، مع مراجعة بشرية." },
    { id: "ai-translate-live", name: "ترجمة فورية للبث", cat: "ذكاء اصطناعي: ترجمة", status: "setup", linkMethods: ["api-key"], desc: "ترجمة كلام البث المباشر كنص على الشاشة، بخدمة خارجية محتاجة إعداد." },
    { id: "ai-translate-subs", name: "ترجمة ملفات الترجمة", cat: "ذكاء اصطناعي: ترجمة", status: "manual", linkMethods: ["manual"], desc: "استيراد ملف ترجمة وترجمته وتصديره، والمراجعة يدوية." },

    /* البث المباشر والمؤثرات */
    { id: "live-studio", name: "استوديو بث مباشر", cat: "البث المباشر والمؤثرات", status: "setup", linkMethods: ["api-key", "oauth"], desc: "كاميرا ومايك ومشاهد، والبث الفعلي بيحتاج مفتاح بث من المنصة." },
    { id: "live-green-screen", name: "شاشة خضراء (كروما)", cat: "البث المباشر والمؤثرات", status: "catalog", linkMethods: ["manual"], desc: "استبدال الخلفية الخضراء بصورة أو فيديو أثناء التسجيل أو البث." },
    { id: "live-effects", name: "مؤثرات وفلاتر البث", cat: "البث المباشر والمؤثرات", status: "catalog", linkMethods: ["manual"], desc: "فلاتر صورة وصوت وتنبيهات متحركة على شاشة البث." },
    { id: "live-mixer", name: "خلّاط صوت (ميكسر)", cat: "البث المباشر والمؤثرات", status: "catalog", linkMethods: ["manual"], desc: "تحكم في مستويات المايك والموسيقى والمؤثرات أثناء البث والتسجيل." },
    { id: "live-multicam", name: "كاميرات متعددة", cat: "البث المباشر والمؤثرات", status: "setup", linkMethods: ["manual"], desc: "تبديل بين أكتر من كاميرا أو مصدر شاشة، حسب أجهزة جهازك." },
    { id: "live-guests", name: "ضيوف عن بُعد", cat: "البث المباشر والمؤثرات", status: "setup", linkMethods: ["browser-login"], desc: "دعوة ضيف برابط للظهور في البث — بيحتاج خدمة إشارة/اتصال مهيأة." },
    { id: "live-polls", name: "استطلاعات وتفاعل البث", cat: "البث المباشر والمؤثرات", status: "setup", linkMethods: ["oauth", "manual"], desc: "أسئلة واستطلاعات للجمهور، والنتائج الحية حسب ربط المنصة." },
    { id: "live-clips", name: "قصّ لحظات من البث", cat: "البث المباشر والمؤثرات", status: "manual", linkMethods: ["manual"], desc: "تحديد لحظات من تسجيل البث وتجهيزها كريلز قصيرة." },

    /* المتجر والطلبات */
    { id: "store-catalog", name: "كتالوج منتجات", cat: "المتجر والطلبات", status: "catalog", linkMethods: ["manual"], desc: "منتجات بصور وأسعار ووصف، جاهزة للنشر أو التصدير." },
    { id: "store-orders", name: "إدارة الطلبات", cat: "المتجر والطلبات", status: "setup", linkMethods: ["oauth", "api-key", "manual"], desc: "تسجيل الطلبات وحالتها، والربط الفعلي بمتجر خارجي محتاج إعداد." },
    { id: "store-marketplace", name: "نشر على السوق (Marketplace)", cat: "المتجر والطلبات", status: "manual", linkMethods: ["browser-login", "manual"], desc: "تجهيز إعلان منتج ونشره يدويًا من المتصفح الخارجي." },
    { id: "store-prices", name: "قوائم أسعار قابلة للمشاركة", cat: "المتجر والطلبات", status: "catalog", linkMethods: ["manual"], desc: "صورة أو ملف قائمة أسعار بمقاس مناسب للمنشورات والقصص." },

    /* الأخبار */
    { id: "news-watch", name: "مراقبة مصادر الأخبار", cat: "الأخبار", status: "setup", linkMethods: ["api-key", "manual"], desc: "متابعة مصادر محددة وتنبيهك بالجديد، مع التحقق من التاريخ والمصدر." },
    { id: "news-digest", name: "ملخص أخبار يومي", cat: "الأخبار", status: "catalog", linkMethods: ["manual"], desc: "تجميع عناوين اليوم في منشور ملخص واحد بمصادرها وروابطها." },
    { id: "news-verify", name: "قائمة تحقق قبل نشر الخبر", cat: "الأخبار", status: "catalog", linkMethods: ["manual"], desc: "مصدر ورابط وتاريخ أصلي وفحص تكرار — قبل ما الخبر يطلع." },
    { id: "news-alerts", name: "تنبيهات عاجلة", cat: "الأخبار", status: "setup", linkMethods: ["bot-token", "api-key"], desc: "إشعار فوري عند خبر مهم من مصدر موثوق، عبر بوت أو خدمة تنبيه." },

    /* التعليم والدورات */
    { id: "edu-lessons", name: "دروس شرح سريع", cat: "التعليم والدورات", status: "catalog", linkMethods: ["manual"], desc: "قوالب شرح قاعدة أو معلومة في ٣٠ ثانية بسؤال تفاعل." },
    { id: "edu-courses", name: "إدارة دورات تعليمية", cat: "التعليم والدورات", status: "setup", linkMethods: ["oauth", "api-key", "manual"], desc: "وحدات ودروس ومواعيد، والاستضافة الفعلية على منصة خارجية محتاجة إعداد." },
    { id: "edu-quiz", name: "أسئلة واختبارات قصيرة", cat: "التعليم والدورات", status: "catalog", linkMethods: ["manual"], desc: "أسئلة اختيار من متعدد لمنشورات تفاعلية ومراجعة قبل الامتحان." },
    { id: "edu-schedule", name: "جداول مذاكرة ومراجعة", cat: "التعليم والدورات", status: "catalog", linkMethods: ["manual"], desc: "جداول مراجعة بالأيام والمواد جاهزة كصور للمنشورات." },
    { id: "edu-exams", name: "تنبيهات مواعيد الامتحانات", cat: "التعليم والدورات", status: "manual", linkMethods: ["manual"], desc: "تذكير بمواعيد مهمة تدخلها بنفسك، من غير مصدر رسمي تلقائي." },

    /* التحليلات والأرباح والمهام الأسبوعية */
    { id: "analytics-pages", name: "تحليلات الصفحات والحسابات", cat: "التحليلات والأرباح والمهام الأسبوعية", status: "setup", linkMethods: ["oauth", "api-key"], desc: "مشاهدات وتفاعل ونمو متابعين من المنصة المربوطة رسميًا." },
    { id: "analytics-earnings", name: "متابعة الأرباح والدفعات", cat: "التحليلات والأرباح والمهام الأسبوعية", status: "setup", linkMethods: ["oauth", "manual"], desc: "عرض الأرباح كما تظهر في حساب المنصة — التطبيق ما بيستلمش فلوس." },
    { id: "analytics-weekly", name: "المهام والتحديات الأسبوعية", cat: "التحليلات والأرباح والمهام الأسبوعية", status: "manual", linkMethods: ["browser-login", "manual"], desc: "تسجيل مهام الأسبوع وعدّ المنشورات والريلز، والقائمة الرسمية من المنصة." },
    { id: "analytics-best-time", name: "أفضل أوقات النشر", cat: "التحليلات والأرباح والمهام الأسبوعية", status: "catalog", linkMethods: ["manual"], desc: "اقتراح أوقات نشر من سجل منشوراتك وأدائها المسجل يدويًا أو بالربط." },
    { id: "analytics-competitors", name: "متابعة منافسين وترندات", cat: "التحليلات والأرباح والمهام الأسبوعية", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "مواضيع رائجة وكلمات بحث بخدمة خارجية محتاجة حسابًا أو مفتاحًا." },

    /* النسخ الاحتياطي والمزامنة */
    { id: "backup-local", name: "نسخ احتياطي محلي", cat: "النسخ الاحتياطي والمزامنة", status: "catalog", linkMethods: ["manual"], desc: "تصدير إعداداتك وقوالبك ومسوداتك في ملف على جهازك." },
    { id: "backup-cloud", name: "مزامنة سحابية", cat: "النسخ الاحتياطي والمزامنة", status: "setup", linkMethods: ["oauth", "api-key"], desc: "رفع النسخ لخدمة تخزين خارجية بحسابك، محتاجة ربطًا رسميًا." },
    { id: "backup-export", name: "تصدير واستيراد المشاريع", cat: "النسخ الاحتياطي والمزامنة", status: "catalog", linkMethods: ["manual"], desc: "نقل مشروع كامل بين جهازين بملف واحد." },

    /* الألعاب */
    { id: "games-stream", name: "بث الألعاب", cat: "الألعاب", status: "setup", linkMethods: ["api-key", "oauth"], desc: "التقاط شاشة اللعبة وبثها بمفتاح بث المنصة، حسب قوة الجهاز." },
    { id: "games-overlay", name: "طبقات بث الألعاب", cat: "الألعاب", status: "catalog", linkMethods: ["manual"], desc: "إطارات وتنبيهات وعدّاد متابعين فوق شاشة اللعبة." },
    { id: "games-clips", name: "لقطات ألعاب قصيرة", cat: "الألعاب", status: "manual", linkMethods: ["manual"], desc: "قصّ أفضل لحظات اللعب وتجهيزها للنشر كريلز." },

    /* تطبيقات المحادثة */
    { id: "chat-inbox", name: "صندوق محادثات موحّد", cat: "تطبيقات المحادثة", status: "setup", linkMethods: ["oauth", "bot-token", "manual"], desc: "تجميع رسائل القنوات المربوطة رسميًا فقط — التفاصيل في قسم تطبيقات المحادثة." },
    { id: "chat-autoreply", name: "ردود تلقائية بقواعد معتمدة", cat: "تطبيقات المحادثة", status: "setup", linkMethods: ["bot-token", "oauth"], desc: "ردود جاهزة لقنوات البوت/الربط الرسمي، وبقواعد توافق عليها انت الأول." },
    { id: "chat-broadcast", name: "رسائل جماعية للقنوات", cat: "تطبيقات المحادثة", status: "setup", linkMethods: ["bot-token", "oauth"], desc: "إرسال لقناة أو مجموعة عبر بوت رسمي، في حدود سياسات المنصة." },

    /* البريد والنشرة البريدية */
    { id: "mail-inbox", name: "قراءة البريد وتنظيمه", cat: "البريد والنشرة البريدية", status: "setup", linkMethods: ["oauth", "api-key"], desc: "عرض رسائل بريدك وتصنيفها بعد ربط رسمي بحساب البريد." },
    { id: "mail-newsletter", name: "نشرة بريدية", cat: "البريد والنشرة البريدية", status: "setup", linkMethods: ["api-key", "oauth"], desc: "تجهيز نشرة وإرسالها بخدمة بريد خارجية محتاجة حسابًا وقائمة مشتركين." },
    { id: "mail-templates", name: "قوالب رسائل بريد", cat: "البريد والنشرة البريدية", status: "catalog", linkMethods: ["manual"], desc: "قوالب ترحيب وعروض ومتابعة طلبات جاهزة للنسخ والتعديل." },

    /* الخرائط والطقس */
    { id: "maps-places", name: "خرائط وأماكن", cat: "الخرائط والطقس", status: "setup", linkMethods: ["api-key"], desc: "بحث أماكن وعناوين ومسافات بخدمة خرائط خارجية محتاجة مفتاحًا." },
    { id: "weather-forecast", name: "طقس وتنبيهات بحرية", cat: "الخرائط والطقس", status: "setup", linkMethods: ["api-key", "manual"], desc: "توقعات طقس ورياح وموج من مصدر خارجي، مع ذكر المصدر والتاريخ." },
    { id: "weather-posts", name: "منشورات طقس جاهزة", cat: "الخرائط والطقس", status: "catalog", linkMethods: ["manual"], desc: "قالب منشور طقس يومي تدخل فيه الأرقام من المصدر الرسمي." },

    /* الرياضة */
    { id: "sports-results", name: "نتائج ومواعيد مباريات", cat: "الرياضة", status: "setup", linkMethods: ["api-key", "manual"], desc: "نتائج وجداول من مصدر رياضي خارجي أو إدخال يدوي موثّق." },
    { id: "sports-posts", name: "منشورات رياضية جاهزة", cat: "الرياضة", status: "catalog", linkMethods: ["manual"], desc: "قوالب نشرة نتائج وتشكيل وموعد مباراة بمقاسات المنصات." },
    { id: "sports-live", name: "تغطية مباراة لحظة بلحظة", cat: "الرياضة", status: "manual", linkMethods: ["manual"], desc: "تحديثات نصية يدوية أثناء المباراة من مصدر تتابعُه بنفسك." },

    /* الزراعة */
    { id: "agri-calendar", name: "تقويم زراعة شهري", cat: "الزراعة", status: "catalog", linkMethods: ["manual"], desc: "إيه يتزرع كل شهر في البلكونة والحديقة، كقالب منشور وريلز." },
    { id: "agri-care", name: "بطاقات عناية بالنبات", cat: "الزراعة", status: "catalog", linkMethods: ["manual"], desc: "ري وتسميد وتقليم وعُقل لكل نبات، بأسماء مصرية واضحة." },
    { id: "agri-pests", name: "تشخيص آفات وأمراض نبات", cat: "الزراعة", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "تحليل صورة ورقة بخدمة خارجية — والنتيجة استرشادية وتتراجع يدويًا." },
    { id: "agri-prices", name: "أسعار سوق زراعية وأسماك", cat: "الزراعة", status: "manual", linkMethods: ["manual"], desc: "تسجيل أسعار اليوم من مصدرها ونشرها بتاريخها، من غير أرقام قديمة." },

    /* صور المخزون */
    { id: "stock-upload", name: "تجهيز صور للبيع (ستوك)", cat: "صور المخزون", status: "manual", linkMethods: ["browser-login", "manual"], desc: "عناوين وكلمات مفتاحية وترتيب رفع — والرفع الفعلي بحسابك على الموقع." },
    { id: "stock-search", name: "بحث صور مخزون للتصميم", cat: "صور المخزون", status: "setup", linkMethods: ["api-key", "browser-login"], desc: "صور جاهزة للمنشورات من مكتبة خارجية، مع احترام ترخيص كل صورة." },
    { id: "stock-keywords", name: "كلمات مفتاحية للصور", cat: "صور المخزون", status: "catalog", linkMethods: ["manual"], desc: "قوائم كلمات مفتاحية حسب موضوع الصورة، جاهزة للنسخ." },

    /* المحاسبة والفواتير */
    { id: "acct-invoices", name: "فواتير وإيصالات", cat: "المحاسبة والفواتير", status: "catalog", linkMethods: ["manual"], desc: "إنشاء فاتورة بسيطة وتصديرها ملفًا أو صورة للعميل." },
    { id: "acct-expenses", name: "تتبع مصروفات وإيرادات", cat: "المحاسبة والفواتير", status: "catalog", linkMethods: ["manual"], desc: "سجل بسيط بالمبالغ والتواريخ وتصدير جدول شهري." },
    { id: "acct-payments", name: "روابط دفع", cat: "المحاسبة والفواتير", status: "setup", linkMethods: ["api-key", "oauth"], desc: "إنشاء رابط دفع عبر مزوّد دفع خارجي بحسابك — التطبيق ما بيستلمش فلوس." },

    /* الأمان */
    { id: "sec-vault", name: "خزنة مفاتيح مشفّرة", cat: "الأمان", status: "catalog", linkMethods: ["manual"], desc: "حفظ مفاتيح API والتوكنات مشفّرة على الجهاز، مش في ملفات نصية." },
    { id: "sec-health", name: "فحص صحة الربط", cat: "الأمان", status: "setup", linkMethods: ["oauth", "api-key", "bot-token"], desc: "اختبار صلاحية كل ربط وتنبيهك لو مفتاح انتهى أو صلاحية اتلغت." },
    { id: "sec-2fa-reminder", name: "تذكير بالتحقق بخطوتين", cat: "الأمان", status: "manual", linkMethods: ["manual"], desc: "قائمة مراجعة لتفعيل التحقق بخطوتين على حساباتك، يدويًا من كل منصة." },
    { id: "sec-permissions", name: "مراجعة صلاحيات التطبيقات", cat: "الأمان", status: "manual", linkMethods: ["browser-login", "manual"], desc: "روابط إعدادات الصلاحيات في كل منصة عشان تلغي أي ربط مش محتاجه." }
  ];

  /* تطبيقات المحادثة: حالة صادقة وطريقة ربط واقعية لكل تطبيق. */
  var CHAT_APPS = [
    { id: "whatsapp", name: "واتساب WhatsApp", status: "manual", linkMethods: ["manual", "browser-login"],
      desc: "المحادثات الشخصية يدوية من التطبيق أو الويب؛ الربط الرسمي للبزنس بيحتاج حساب WhatsApp Business API ومزوّدًا معتمدًا.",
      note: "مش مربوط جوه التطبيق — مفيش قراءة أو رد تلقائي على حسابك الشخصي." },
    { id: "messenger", name: "ماسنجر Messenger", status: "setup", linkMethods: ["oauth", "browser-login"],
      desc: "رسائل الصفحات ممكن تتربط رسميًا عبر تطبيق ميتا بصلاحيات معتمدة؛ الحساب الشخصي يدوي.",
      note: "محتاج إعداد تطبيق ميتا واعتماد صلاحيات قبل أي قراءة أو رد." },
    { id: "telegram", name: "تيليجرام Telegram", status: "setup", linkMethods: ["bot-token", "manual"],
      desc: "بوت رسمي للقنوات والمجموعات اللي بيُضاف فيها؛ المحادثات الشخصية يدوية.",
      note: "محتاج إنشاء بوت ولصق التوكن داخل التطبيق." },
    { id: "discord", name: "ديسكورد Discord", status: "setup", linkMethods: ["bot-token", "oauth"],
      desc: "بوت رسمي للسيرفرات اللي بيُضاف فيها بصلاحيات محددة.",
      note: "محتاج إنشاء تطبيق/بوت في بوابة مطوّري ديسكورد ودعوته للسيرفر." },
    { id: "signal", name: "سيجنال Signal", status: "manual", linkMethods: ["manual"],
      desc: "مفيش ربط رسمي لطرف تالت للمحادثات؛ الاستخدام يدوي من تطبيق سيجنال نفسه.",
      note: "مش مربوط جوه التطبيق، ومش هيتقرأ أو يتبعت منه تلقائيًا." },
    { id: "slack", name: "سلاك Slack", status: "setup", linkMethods: ["oauth", "bot-token"],
      desc: "تطبيق سلاك رسمي لمساحة عملك بصلاحيات قنوات محددة.",
      note: "محتاج إنشاء تطبيق سلاك وموافقة مدير مساحة العمل." },
    { id: "teams", name: "مايكروسوفت تيمز Teams", status: "setup", linkMethods: ["oauth"],
      desc: "ربط رسمي عبر حساب مايكروسوفت ٣٦٥ وصلاحيات المؤسسة.",
      note: "محتاج حساب عمل وموافقة مسؤول المؤسسة غالبًا." },
    { id: "zoom-chat", name: "محادثة زووم Zoom Chat", status: "setup", linkMethods: ["oauth"],
      desc: "ربط رسمي عبر تطبيق زووم في سوق تطبيقاته، في حدود صلاحيات حسابك.",
      note: "محتاج إنشاء/اعتماد تطبيق زووم وربط الحساب." },
    { id: "instagram-dm", name: "رسائل إنستجرام Instagram DM", status: "setup", linkMethods: ["oauth", "browser-login"],
      desc: "رسائل الحسابات الاحترافية المرتبطة بصفحة ممكن تتربط عبر ميتا بصلاحيات معتمدة؛ غير كده يدوي.",
      note: "محتاج حسابًا احترافيًا وتطبيق ميتا واعتماد صلاحيات." },
    { id: "tiktok-dm", name: "رسائل تيك توك TikTok DM", status: "manual", linkMethods: ["manual", "browser-login"],
      desc: "الرسائل الخاصة يدوية من التطبيق أو الويب؛ مفيش ربط عام لقراءتها أو الرد عليها.",
      note: "مش مربوط جوه التطبيق." },
    { id: "x-dm", name: "رسائل إكس X DM", status: "setup", linkMethods: ["oauth", "api-key", "manual"],
      desc: "الربط عبر API إكس الرسمي بيحتاج حساب مطوّر وخطة تسمح بالرسائل؛ غير كده يدوي.",
      note: "محتاج حساب مطوّر ومفاتيح، وحدود الخطة بتتطبق." },
    { id: "youtube-chat", name: "محادثة يوتيوب YouTube Chat", status: "setup", linkMethods: ["oauth"],
      desc: "تعليقات ومحادثة بث قناتك عبر ربط جوجل الرسمي بصلاحيات القناة.",
      note: "محتاج تسجيل دخول جوجل ومنح صلاحيات يوتيوب." },
    { id: "twitch-chat", name: "محادثة تويتش Twitch Chat", status: "setup", linkMethods: ["oauth", "bot-token"],
      desc: "محادثة قناتك عبر ربط تويتش الرسمي أو بوت مخصص للقناة.",
      note: "محتاج ربط حساب تويتش ومنح صلاحيات المحادثة." },
    { id: "kick-chat", name: "محادثة كيك Kick Chat", status: "manual", linkMethods: ["manual", "browser-login"],
      desc: "محادثة البث يدوية من الموقع؛ الربط البرمجي العام محدود وبيتغير حسب المنصة.",
      note: "مش مربوط جوه التطبيق — أي ربط مستقبلي هيحتاج إعدادًا رسميًا." }
  ];

  /* أدوات ذكاء اصطناعي: كلها setup — مش مربوطة جوه التطبيق لسه. */
  var AI_TOOLS = [
    { id: "runway", name: "Runway", kind: "فيديو وصور", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "توليد وتحرير فيديو وصور وموسيقى وصوت بخدمة خارجية.",
      note: "مش مربوطة جوه التطبيق لسه — محتاجة حسابًا/مفتاحًا وإعدادًا قبل الاستخدام منه." },
    { id: "krea", name: "Krea", kind: "صور وفيديو", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "توليد صور وفيديو بنماذج متعددة وتشغيل تطبيقات عقدية.",
      note: "مش مربوطة جوه التطبيق لسه — الرصيد والحدود حسب حسابك وخطة الخدمة." },
    { id: "flux", name: "FLUX", kind: "صور وفيديو", status: "setup", linkMethods: ["api-key"],
      desc: "نماذج توليد وتحرير صور وفيديو من Black Forest Labs عبر API.",
      note: "مش مربوطة جوه التطبيق لسه — محتاجة مفتاح API وإعدادًا." },
    { id: "canva", name: "Canva", kind: "تصميم", status: "manual", linkMethods: ["browser-login", "manual"],
      desc: "تصاميم منشورات وعروض وملصقات وقوالب، وتصدير بمقاسات المنصات.",
      note: "مربوطة عند Muse لإنشاء/تعديل/تصدير التصاميم من الشات؛ جوه التطبيق فتح محرر Canva وتصدير واستيراد يدوي من الاستوديو الاحترافي — مفيش ربط مباشر جوه التطبيق." },
    { id: "capcut", name: "CapCut", kind: "مونتاج فيديو", status: "manual", linkMethods: ["browser-login", "manual"],
      desc: "مونتاج وترجمة ومؤثرات للريلز والفيديو القصير.",
      note: "مفيش API عام لربط CapCut — يدوي: افتحه من الاستوديو الاحترافي، عدّل وصدّر MP4، واستورد النتيجة هنا للنشر." },
    { id: "vidiq", name: "vidIQ", kind: "تحليل يوتيوب وترندات", status: "setup", linkMethods: ["oauth", "api-key", "browser-login"],
      desc: "بحث كلمات وترندات وتحليل قنوات واقتراح عناوين ومصغّرات.",
      note: "مش مربوطة جوه التطبيق لسه — محتاجة حسابًا وربط قناة/مفتاحًا." },
    { id: "meta-ai", name: "Meta AI", kind: "مساعد وكتابة وصور", status: "setup", linkMethods: ["browser-login", "manual"],
      desc: "مساعد ميتا للمحادثة والكتابة والصور من واجهته الرسمية.",
      note: "مش مربوطة جوه التطبيق لسه — الاستخدام من موقع/تطبيق ميتا مباشرة." },
    { id: "generic-image", name: "مولّد صور عام", kind: "صور", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "أي خدمة توليد صور تختارها، بمفتاحها أو من موقعها.",
      note: "مش مربوطة جوه التطبيق لسه — كل خدمة بإعدادها وحدودها." },
    { id: "generic-video", name: "مولّد فيديو عام", kind: "فيديو", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "أي خدمة تحريك/توليد فيديو تختارها، بمفتاحها أو من موقعها.",
      note: "مش مربوطة جوه التطبيق لسه — الرصيد والمدة حسب الخطة." },
    { id: "generic-voice", name: "تعليق صوتي عام", kind: "صوت", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "أي خدمة نص-لصوت عربي تختارها، مع تشكيل النص وسماع النطق قبل النشر.",
      note: "مش مربوطة جوه التطبيق لسه — محتاجة حسابًا/مفتاحًا." },
    { id: "generic-music", name: "مولّد موسيقى عام", kind: "موسيقى", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "موسيقى خلفية ومؤثرات من خدمة تختارها، مع مراجعة الترخيص.",
      note: "مش مربوطة جوه التطبيق لسه — الترخيص التجاري حسب شروط الخدمة." },
    { id: "generic-translation", name: "مترجم عام", kind: "ترجمة", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "ترجمة نصوص وترجمة مصاحبة من خدمة تختارها، بمراجعة بشرية.",
      note: "مش مربوطة جوه التطبيق لسه — محتاجة حسابًا/مفتاحًا." },
    { id: "generic-caption", name: "كابشن ووصف عام", kind: "كتابة وكابشن", status: "setup", linkMethods: ["api-key", "browser-login"],
      desc: "عناوين ووصف وهاشتاجات وترجمة مصاحبة للفيديو من خدمة تختارها.",
      note: "مش مربوطة جوه التطبيق لسه — المسودات بتتراجع قبل النشر." }
  ];

  /* قواعد النشر التلقائي: قائمة مراجعة — التفعيل قرارك، وكل قاعدة بحدودها. */
  var AUTO_PUBLISH = [
    { id: "schedule", title: "الجدولة بمواعيد محددة",
      desc: "المنشور يطلع في اليوم والساعة اللي حددتهم بس، وبفواصل معقولة بين المنشورات عشان ما تتكدسش.",
      defaultOn: false },
    { id: "story", title: "قصة مع كل منشور جديد",
      desc: "كل منشور جديد يتعمله قصة بصورته وعنوان قصير؛ وللريلز صورة ثابتة وعنوان، لأن قصص الصفحات صورة ونص.",
      defaultOn: false },
    { id: "ai-label", title: "ملصق الذكاء الاصطناعي",
      desc: "أي محتوى مولّد بالذكاء الاصطناعي يتنشر بملصق AI مفعّل ومتحقق منه؛ صورتك وفيديوهاتك الحقيقية من غير ملصق.",
      defaultOn: true },
    { id: "groups", title: "مشاركة في المجموعات باسم الصفحة",
      desc: "المشاركة في مجموعاتك تكون باسم الصفحة مش باسمك الشخصي، ومعاها رابط منشور الصفحة.",
      defaultOn: false },
    { id: "comment-replies", title: "رد على التعليقات بقواعد معتمدة",
      desc: "الردود التلقائية بس داخل قواعد وحدود توافق عليها الأول، حسب الصفحة ونوع الرسالة — وبرّه القواعد يقف ويستنى قرارك.",
      defaultOn: false },
    { id: "news-source", title: "مصدر ورابط لكل خبر",
      desc: "كل خبر معاه مصدره ورابطه وتاريخه الأصلي، ومفيش خبر قديم أو توقعات اتجاوزها الوقت تتنشر كأنها جديدة.",
      defaultOn: true },
    { id: "weekly-tasks", title: "متابعة المهام الأسبوعية",
      desc: "عدّ منشورات وريلز الأسبوع مقابل قائمة مهام المنصة، والمهام بتتصفّر كل أسبوع فالعدّ يبدأ من جديد.",
      defaultOn: false },
    { id: "approval-queue", title: "طابور موافقة قبل النشر",
      desc: "الجاهز يتجمع في طابور ويراجع بضغطة واحدة، ومفيش نشر من برّه الطابور إلا لو فعّلت قاعدة صريحة بكده.",
      defaultOn: true }
  ];

  var STATUS_LABELS = {
    setup: "يحتاج إعداد",
    catalog: "في الكتالوج فقط",
    manual: "يدوي"
  };
  var STATUS_HINTS = {
    setup: "محتاج حسابًا أو مفتاحًا أو ربطًا رسميًا قبل ما يشتغل من جوه التطبيق.",
    catalog: "موجود في الكتالوج كخطة/قالب — مش خدمة مربوطة ولا بينفّذ لوحده.",
    manual: "بيتعمل يدويًا من المتصفح الخارجي أو بالاستيراد والتصدير."
  };
  var STORAGE_KEY = "sc-v52-plugins";

  function methodName(id) {
    for (var i = 0; i < LINK_METHODS.length; i++) {
      if (LINK_METHODS[i].id === id) return LINK_METHODS[i].name;
    }
    return id;
  }

  function loadEnabled() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      var parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (e) { return {}; }
  }
  function saveEnabled(map) {
    try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map)); } catch (e) { /* تخزين غير متاح */ }
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function statusBadge(status) {
    var badge = el("span", "chip small sc-v52-badge sc-v52-" + status,
      STATUS_LABELS[status] || status);
    badge.title = STATUS_HINTS[status] || "";
    return badge;
  }

  function methodChips(methods) {
    var row = el("div", "row sc-v52-methods");
    (methods || []).forEach(function (id) {
      row.appendChild(el("span", "chip small", methodName(id)));
    });
    return row;
  }

  /* كارت واحد: اسم + حالة صادقة + وصف + طرق ربط + مفتاح تفعيل محفوظ محليًا.
     التفعيل هنا اختيار عرض/خطة بس — مش ربط فعلي بأي خدمة. */
  function buildCard(item, kindLabel, enabled, onToggle) {
    var card = el("div", "card sc-v52-card");
    card.setAttribute("data-id", item.id);
    var head = el("div", "card-head");
    head.appendChild(el("h3", "", item.name));
    head.appendChild(statusBadge(item.status));
    card.appendChild(head);

    var body = el("div", "card-body");
    var meta = el("div", "row");
    meta.appendChild(el("span", "muted small", kindLabel));
    body.appendChild(meta);
    body.appendChild(el("p", "small", item.desc));
    if (item.note) body.appendChild(el("p", "hint small", item.note));
    body.appendChild(methodChips(item.linkMethods));

    var toggleRow = el("label", "row sc-v52-toggle");
    var box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !!enabled[item.id];
    box.addEventListener("change", function () { onToggle(item.id, box.checked); });
    toggleRow.appendChild(box);
    toggleRow.appendChild(el("span", "small",
      "مفعّل في خطتي (اختيار محفوظ على الجهاز — مش ربط فعلي بالخدمة)"));
    body.appendChild(toggleRow);
    card.appendChild(body);
    return card;
  }

  function sectionTitle(text, hint) {
    var wrap = el("div", "sc-v52-section-head");
    wrap.appendChild(el("h2", "", text));
    if (hint) wrap.appendChild(el("p", "hint small", hint));
    return wrap;
  }

  function matches(item, kindLabel, query, cat, status) {
    if (cat && kindLabel !== cat) return false;
    if (status && item.status !== status) return false;
    if (!query) return true;
    var hay = (item.name + " " + kindLabel + " " + item.desc + " " +
      (item.note || "") + " " + (item.linkMethods || []).map(methodName).join(" "))
      .toLowerCase();
    return hay.indexOf(query) !== -1;
  }

  /* renderCatalog(el): بحث + فلترة بالتصنيف والحالة + كروت بمفاتيح تفعيل
     محفوظة في localStorage بمفتاح sc-v52-plugins، وشارات حالة صادقة. */
  function renderCatalog(host) {
    if (!host) return;
    host.innerHTML = "";
    host.setAttribute("dir", "rtl");
    var enabled = loadEnabled();

    var head = el("div", "home-head");
    var titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "كتالوج الإضافات والأدوات"));
    titles.appendChild(el("span", "muted",
      PLUGINS.length + " إضافة · " + CHAT_APPS.length + " تطبيق محادثة · " +
      AI_TOOLS.length + " أداة ذكاء اصطناعي · " + LINK_METHODS.length + " طرق ربط"));
    head.appendChild(titles);
    host.appendChild(head);
    host.appendChild(el("p", "hint",
      "الكتالوج ده وصفي: «يحتاج إعداد» يعني لسه محتاج حسابًا أو مفتاحًا أو ربطًا رسميًا، " +
      "و«في الكتالوج فقط» يعني خطة/قالب، و«يدوي» يعني خطوة منك في المتصفح الخارجي. " +
      "مفيش خدمة هنا مربوطة جوه التطبيق لمجرد إنها في الكتالوج، ومفتاح التفعيل اختيارك المحفوظ على الجهاز بس."));

    /* أدوات البحث والفلترة */
    var controls = el("div", "row sc-v52-controls");
    var search = document.createElement("input");
    search.type = "search";
    search.placeholder = "ابحث بالاسم أو الوصف أو طريقة الربط…";
    search.setAttribute("aria-label", "بحث في الكتالوج");
    var catSelect = document.createElement("select");
    catSelect.setAttribute("aria-label", "فلترة بالتصنيف");
    var allCats = el("option", "", "كل التصنيفات"); allCats.value = "";
    catSelect.appendChild(allCats);
    CATEGORIES.concat(["تطبيقات المحادثة (قسم)", "أدوات ذكاء اصطناعي (قسم)"])
      .forEach(function (c) {
        var opt = el("option", "", c); opt.value = c; catSelect.appendChild(opt);
      });
    var statusSelect = document.createElement("select");
    statusSelect.setAttribute("aria-label", "فلترة بالحالة");
    var allStatus = el("option", "", "كل الحالات"); allStatus.value = "";
    statusSelect.appendChild(allStatus);
    Object.keys(STATUS_LABELS).forEach(function (s) {
      var opt = el("option", "", STATUS_LABELS[s]); opt.value = s;
      statusSelect.appendChild(opt);
    });
    var count = el("span", "muted small", "");
    controls.appendChild(search);
    controls.appendChild(catSelect);
    controls.appendChild(statusSelect);
    controls.appendChild(count);
    host.appendChild(controls);

    var results = el("div", "sc-v52-results");
    host.appendChild(results);

    function onToggle(id, value) {
      enabled[id] = !!value;
      saveEnabled(enabled);
    }

    function grid(items, kindOf) {
      var g = el("div", "home-grid sc-v52-grid");
      g.style.gridTemplateColumns = "repeat(auto-fill, minmax(260px, 1fr))";
      items.forEach(function (item) {
        g.appendChild(buildCard(item, kindOf(item), enabled, onToggle));
      });
      return g;
    }

    function paint() {
      var query = (search.value || "").trim().toLowerCase();
      var cat = catSelect.value;
      var status = statusSelect.value;
      results.innerHTML = "";
      var shown = 0;

      var plugins = PLUGINS.filter(function (p) {
        return matches(p, p.cat, query, cat, status);
      });
      if (plugins.length) {
        results.appendChild(sectionTitle("الإضافات",
          "حسب المجال: نشر وجدولة، ذكاء اصطناعي، بث ومؤثرات، متجر، أخبار، تعليم، تحليلات، وغيرها."));
        results.appendChild(grid(plugins, function (p) { return p.cat; }));
        shown += plugins.length;
      }

      var chats = CHAT_APPS.filter(function (a) {
        return matches(a, "تطبيقات المحادثة (قسم)", query, cat, status);
      });
      if (chats.length) {
        results.appendChild(sectionTitle("تطبيقات المحادثة",
          "الحالة الصادقة لكل تطبيق: إيه اللي ينفع يتربط رسميًا وإيه اللي يدوي."));
        results.appendChild(grid(chats, function () { return "تطبيقات المحادثة"; }));
        shown += chats.length;
      }

      var tools = AI_TOOLS.filter(function (t) {
        return matches(t, "أدوات ذكاء اصطناعي (قسم)", query, cat, status);
      });
      if (tools.length) {
        results.appendChild(sectionTitle("أدوات الذكاء الاصطناعي",
          "كلها تحتاج إعدادًا — ولا واحدة مربوطة جوه التطبيق لمجرد وجودها هنا."));
        results.appendChild(grid(tools, function (t) { return t.kind; }));
        shown += tools.length;
      }

      if (!shown) {
        results.appendChild(el("p", "empty",
          "مفيش نتائج مطابقة — جرّب كلمة تانية أو امسح الفلاتر."));
      }
      count.textContent = shown + " عنصر ظاهر";
    }

    search.addEventListener("input", paint);
    catSelect.addEventListener("change", paint);
    statusSelect.addEventListener("change", paint);
    paint();

    /* طرق الربط الخمس */
    host.appendChild(sectionTitle("طرق الربط",
      "خمس طرق بس، وكل عنصر في الكتالوج مكتوب جنبه الطرق اللي تنفع معاه."));
    var methodsGrid = el("div", "home-grid sc-v52-grid");
    methodsGrid.style.gridTemplateColumns = "repeat(auto-fill, minmax(260px, 1fr))";
    LINK_METHODS.forEach(function (m) {
      var card = el("div", "card sc-v52-card");
      var cardHead = el("div", "card-head");
      cardHead.appendChild(el("h3", "", m.name));
      card.appendChild(cardHead);
      var body = el("div", "card-body");
      body.appendChild(el("p", "small", m.desc));
      body.appendChild(el("p", "small", "بيحتاج: " + m.needs));
      body.appendChild(el("p", "hint small", m.note));
      card.appendChild(body);
      methodsGrid.appendChild(card);
    });
    host.appendChild(methodsGrid);

    /* قواعد النشر التلقائي: قائمة مراجعة بمفاتيح محفوظة بنفس المفتاح. */
    host.appendChild(sectionTitle("قواعد النشر التلقائي",
      "قائمة مراجعة: فعّل اللي يناسبك، وكل قاعدة شغالة في حدودها المكتوبة بس."));
    var rulesCard = el("div", "card sc-v52-rules");
    var rulesBody = el("div", "card-body");
    AUTO_PUBLISH.forEach(function (rule) {
      var key = "auto:" + rule.id;
      var row = el("label", "row sc-v52-rule");
      var box = document.createElement("input");
      box.type = "checkbox";
      box.checked = key in enabled ? !!enabled[key] : !!rule.defaultOn;
      box.addEventListener("change", function () { onToggle(key, box.checked); });
      row.appendChild(box);
      var texts = el("span", "sc-v52-rule-texts");
      texts.appendChild(el("strong", "small", rule.title));
      texts.appendChild(el("span", "muted small", " — " + rule.desc));
      row.appendChild(texts);
      rulesBody.appendChild(row);
    });
    rulesCard.appendChild(rulesBody);
    host.appendChild(rulesCard);
  }

  window.SCV52Catalog = {
    PLUGINS: PLUGINS,
    CHAT_APPS: CHAT_APPS,
    AI_TOOLS: AI_TOOLS,
    LINK_METHODS: LINK_METHODS,
    AUTO_PUBLISH: AUTO_PUBLISH,
    CATEGORIES: CATEGORIES,
    STATUS_LABELS: STATUS_LABELS,
    STORAGE_KEY: STORAGE_KEY,
    renderCatalog: renderCatalog,
    renderChatApps: renderCatalog,
    renderAiAuto: renderCatalog
  };
})();
