/* v0.1.50+ — أوامر صوتية بالمصري لكل حاجة في التطبيق.
   زرار مايك ثابت + اختصار Ctrl+Shift+V، ويفهم كلام مصري طبيعي:
   «افتح استوديو البث»، «شغّل الكاميرا»، «مشهد الاستراحة»،
   «اللي بعده»، «اكتم المايك»، «سجّل»، «اخفي المساعد»،
   «اعمل قالب يوتيوب»، «روح للمنصات»… إلخ. */
(function () {
  const SECTIONS = [
    [/الرئيسية|الهوم/, "home"], [/المحادثات|الشات/, "agents"],
    [/لوحة التحكم/, "control"], [/المحتوى والتقارير|المحتوى/, "content"],
    [/استوديو التوليد/, "studio"], [/النشر|بنشات/, "publish"],
    [/الأتمتة|مساعد النشر/, "assistantPublish"], [/معرض الصور|المعرض/, "media"],
    [/الاستوديو الاحترافي|الاحترافي/, "proStudio"], [/الألعاب/, "games"],
    [/المساعد الصوتي/, "voiceAssistant"], [/استوديو البث|الميكسر|البث المباشر/, "liveStudio"],
    [/البودكاست/, "podcast"], [/ربط المنصات|الربط/, "linking"],
    [/البلجينات/, "plugins"], [/المزوّدين|المزودين/, "providers"],
    [/الأدوات/, "tools"], [/ميتا/, "meta"], [/الحسابات والمنصات|المنصات/, "platforms"],
    [/المتصفح/, "browser"], [/الإعدادات|الاعدادات/, "settings"],
  ];
  const norm = (t) => (t || "").replace(/[ً-ٰٟ]/g, "")
    .replace(/[إأآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").trim();

  function clickText(pattern) {
    const btns = [...document.querySelectorAll("button")].filter((b) => b.offsetParent);
    const hit = btns.find((b) => pattern.test(norm(b.textContent)));
    if (hit) { hit.click(); return true; }
    return false;
  }
  function speak(text) {
    try {
      const u = new SpeechSynthesisUtterance(text); u.lang = "ar-EG";
      speechSynthesis.cancel(); speechSynthesis.speak(u);
    } catch (e) {}
    showToast(text);
  }
  function showToast(text) {
    let t = document.getElementById("sc-voice-toast");
    if (!t) { t = document.createElement("div"); t.id = "sc-voice-toast";
      t.className = "sc-voice-toast"; document.body.appendChild(t); }
    t.textContent = "🎙️ " + text; t.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { t.hidden = true; }, 4500);
  }

  function runCommand(raw) {
    const t = norm(raw);
    if (!t) return;
    const go = (id, label) => { window.SCSelectSection && window.SCSelectSection(id); speak(label); };
    /* المساعد */
    if (/اخفي المساعد|خبي المساعد/.test(t)) {
      const b = document.getElementById("sc-assistant-toggle");
      if (b && /إخفاء/.test(b.textContent)) b.click();
      speak("خفيت المساعد. قول «اظهر المساعد» أو دوس الزر تحت."); return;
    }
    if (/اظهر المساعد|بين المساعد|رجع المساعد/.test(t)) {
      const b = document.getElementById("sc-assistant-toggle");
      if (b && /إظهار/.test(b.textContent)) b.click();
      speak("المساعد ظهر."); return;
    }
    /* القوالب */
    const tpl = t.match(/قالب\s*(يوتيوب|فيسبوك|انستجرام|انستغرام|تيك توك|تويتر|اكس|لينكد|واتساب|ريلز|ستوري|قصه)?/);
    if (/قالب|قوالب/.test(t)) {
      go("proStudio", "فتحت القوالب بمقاسات المنصات واللوجو الثابت.");
      setTimeout(() => {
        if (window.SCPlatformTemplate && tpl && tpl[1])
          window.SCPlatformTemplate(tpl[1]);
      }, 700);
      return;
    }
    /* مشاهد وميديا البث */
    const sceneMap = [[/مشهد الكاميرا|كاميرا بس/, "camera"], [/مشهد الميديا|ميديا بس/, "media"],
      [/ميديا وكاميرا|الاتنين/, "both"], [/مشهد اللعبه|اللعبه/, "game"],
      [/استراحه|بريك/, "break"]];
    if (/مشهد|استراحه|بريك/.test(t)) {
      go("liveStudio", "فتحت استوديو البث.");
      setTimeout(() => {
        const card = document.querySelector(".sc-media");
        for (const [re, scene] of sceneMap)
          if (re.test(t) && card && card._scSetScene) { card._scSetScene(scene); speak("المشهد اتبدل."); break; }
      }, 700);
      return;
    }
    const mediaCmds = [
      [/شغل الكاميرا|افتح الكاميرا/, /شغل الكاميرا والمايك/, "الكاميرا بتشتغل."],
      [/اعرض الشاشات|شارك الشاشه|شاشه اللعبه|نوافذ الالعاب/, /اعرض الشاشات ونوافذ الالعاب/, "اختار الشاشة أو نافذة اللعبة."],
      [/اللي بعده|التالي/, /اللي بعده/, "اللي بعده."],
      [/اللي قبله|السابق/, /اللي قبله/, "اللي قبله."],
      [/اكتم المايك|كتم المايك/, /كتم المايك/, "المايك اتكتم."],
      [/شغل المايك|افتح المايك/, /تشغيل المايك/, "المايك اشتغل."],
      [/وقف الميديا|ايقاف مؤقت|بوز/, /تشغيل\/ايقاف/, "تمام."],
      [/شغل الميديا|بلاي/, /تشغيل\/ايقاف/, "الميديا شغالة."],
      [/سجل|تسجيل/, /سجل محليا|وقف التسجيل/, "التسجيل المحلي."],
      [/فحص قبل البث|افحص/, /فحص قبل البث/, "بفحص الكاميرا والمايك والنت."],
      [/ريموت الموبايل|الريموت/, /ريموت الموبايل/, "الريموت بيجهز."],
      [/عد تنازلي/, /عد تنازلي/, "العد التنازلي بدأ."],
      [/وضع عمودي|عمودي/, /وضع عمودي|عمودي 9/, "الوضع العمودي."],
      [/مخرج ذكي/, /مخرج ذكي/, "المخرج الذكي."],
      [/ترجمه صوتيه|الترجمه/, /ترجمه صوتيه فوريه/, "الترجمة الصوتية."],
      [/قص ريلز|احفظ.*ريلز/, /احفظ اخر 30 ثانيه ريلز/, "بحفظ الريلز."],
      [/تنبيه متابع/, /تنبيه متابع/, "تنبيه متابع على الشاشة."],
    ];
    for (const [re, btnRe, label] of mediaCmds) {
      if (re.test(t)) {
        go("liveStudio", label);
        setTimeout(() => { if (!clickText(btnRe)) speak("افتح استوديو البث ودوس الزر بنفسك المرة دي."); }, 800);
        return;
      }
    }
    /* فتح الأقسام */
    if (/افتح|روح|وديني|هات/.test(t)) {
      for (const [re, id] of SECTIONS)
        if (re.test(norm(t))) { go(id, "فتحت " + t.replace(/افتح|روح|وديني|هات/g, "").trim() + "."); return; }
    }
    for (const [re, id] of SECTIONS)
      if (re.test(t) && t.length < 30) { go(id, "تمام."); return; }
    speak("سمعتك بتقول: " + raw + " — جرّب «افتح استوديو البث» أو «مشهد الاستراحة» أو «اعمل قالب يوتيوب».");
  }
  window.SCEgyptianVoiceCommand = runCommand;

  function listen() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { speak("التعرف على الصوت مش مدعوم على الجهاز ده."); return; }
    const rec = new SR();
    rec.lang = "ar-EG"; rec.interimResults = false;
    btn.classList.add("listening"); btn.textContent = "🎙️ سامعك…";
    rec.onresult = (ev) => runCommand(ev.results[0][0].transcript);
    rec.onerror = () => speak("ما سمعتش كويس، جرّب تاني.");
    rec.onend = () => { btn.classList.remove("listening"); btn.textContent = "🎙️ أمر صوتي"; };
    rec.start();
  }
  const btn = document.createElement("button");
  btn.id = "sc-voice-command";
  btn.className = "sc-voice-command";
  btn.textContent = "🎙️ أمر صوتي";
  btn.title = "أمر صوتي بالمصري (Ctrl+Shift+V)";
  btn.addEventListener("click", listen);
  document.body.appendChild(btn);
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.shiftKey && (e.key === "V" || e.key === "v")) {
      e.preventDefault(); listen();
    }
  });
})();
