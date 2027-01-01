/* v0.1.55 — إضافات البث اللي محمد طلبها: مؤثرات صوتية على الميكسر
   الموجود من غير تغيير شكله، NDI وكاميرا افتراضية بحالتهما الصادقة،
   تحكم WebSocket حقيقي، Browser Source، انتقالات مشاهد احترافية،
   Multistream، وبلجينات ذكاء. الترجمة والقص والضيف والتحليل
   والمخرج وتتبع الوش والخلفية والجودة والتنبيهات والريموت موجودين
   أصلًا في لوحتي «احتراف البث» و«بث الميديا» فوق — هنا بنجمع حالتهم. */
(function () {
  const el = (tag, cls, text) => { const n = document.createElement(tag);
    if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const api = window.api || {};
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k) || "null") ?? d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  };

  function build(panel) {
    if (panel.querySelector(".sc-v55")) return;
    const card = el("div", "bb-card sc-v55");
    card.appendChild(el("h3", "", "🧩 إضافات البث v0.1.55 — مؤثرات وNDI وكاميرا افتراضية وWebSocket وBrowser Source وMultistream"));
    const status = el("p", "hint", "الميكسر زي ما هو — المؤثرات بتتطبق على صوته بس.");
    card.appendChild(status);
    const say = (t) => { status.textContent = t; };
    const grid = el("div", "bb-grid"); card.appendChild(grid);
    const box = (title) => { const b = el("div", "bb-subcard"); b.appendChild(el("h4", "", title)); grid.appendChild(b); return b; };
    const row = (parent) => { const r = el("div", "bb-row"); parent.appendChild(r); return r; };
    const btn = (parent, label, fn) => { const b = el("button", "", label);
      b.addEventListener("click", () => Promise.resolve().then(fn).catch((e) => say("حصلت مشكلة: " + e.message)));
      parent.appendChild(b); return b; };

    /* 1) مؤثرات الميكسر */
    const fxBox = box("🎚️ مؤثرات صوتية على الميكسر (الشكل ثابت)");
    const fx = () => (window.SCMixerFx ? window.SCMixerFx.get() : {});
    const fxRow = row(fxBox);
    const fxToggle = (label, key) => { const b = btn(fxRow, label, () => {
      if (!window.SCMixerFx) { say("افتح الميكسر الأول."); return; }
      const next = window.SCMixerFx.set({ [key]: !fx()[key] });
      b.classList.toggle("primary", Boolean(next[key]));
      say(label + (next[key] ? " شغال على خروج الميكسر." : " وقف."));
    }); b.classList.toggle("primary", Boolean(fx()[key])); return b; };
    fxToggle("ضاغط صوت Compressor", "comp");
    fxToggle("بوابة ضوضاء Noise Gate", "gate");
    fxToggle("محدد ذروة Limiter", "limiter");
    const presetRow = row(fxBox);
    for (const [v, l] of [["voice", "🎙️ صوت"], ["music", "🎵 موسيقى"], ["game", "🎮 لعبة"]])
      btn(presetRow, l, () => { window.SCMixerFx.set({ preset: v, comp: true });
        say("بريسيت المؤثرات بقى: " + l); });
    fxBox.appendChild(el("p", "hint", "الصدى والريفيرب وتغيير الصوت وخفض الموسيقى تحت الكلام موجودين في الميكسر نفسه."));

    /* 2) انتقالات المشاهد */
    const trBox = box("🎬 انتقالات مشاهد احترافية Scene Transitions");
    const trRow = row(trBox);
    const applyTransition = (kind) => {
      const stage = panel.querySelector(".v52l-pane-program .v52l-stage") ||
                    panel.querySelector(".sc-media-canvas");
      if (!stage) { say("افتح واجهات البث الاحترافية الأول عشان الانتقال يبان على البرنامج."); return; }
      const dur = Number(store.get("sc-v55-transition-ms", 600));
      stage.style.transition = "none"; stage.style.opacity = ""; stage.style.transform = "";
      stage.style.clipPath = "";
      void stage.offsetWidth;
      stage.style.transition = `all ${dur}ms ease`;
      if (kind === "fade") { stage.style.opacity = "0"; requestAnimationFrame(() =>
        requestAnimationFrame(() => { stage.style.opacity = "1"; })); }
      else if (kind === "slide") { stage.style.transform = "translateX(6%)"; requestAnimationFrame(() =>
        requestAnimationFrame(() => { stage.style.transform = ""; })); }
      else if (kind === "zoom") { stage.style.transform = "scale(1.08)"; requestAnimationFrame(() =>
        requestAnimationFrame(() => { stage.style.transform = ""; })); }
      else if (kind === "wipe") { stage.style.clipPath = "inset(0 100% 0 0)"; requestAnimationFrame(() =>
        requestAnimationFrame(() => { stage.style.clipPath = "inset(0 0 0 0)"; })); }
      store.set("sc-v55-transition", kind);
      say("انتقال «" + kind + "» اتطبق على البرنامج خلال " + dur + "ms.");
    };
    window.SCV55Transition = applyTransition;
    for (const [v, l] of [["fade", "Fade تلاشي"], ["slide", "Slide انزلاق"], ["zoom", "Zoom زووم"], ["wipe", "Wipe مسح"]])
      btn(trRow, l, () => applyTransition(v));
    const durSel = el("select"); durSel.setAttribute("aria-label", "مدة الانتقال");
    for (const ms of [300, 600, 1000, 1500]) { const o = el("option", "", ms + "ms"); o.value = ms;
      if (ms === Number(store.get("sc-v55-transition-ms", 600))) o.selected = true; durSel.appendChild(o); }
    durSel.addEventListener("change", () => store.set("sc-v55-transition-ms", Number(durSel.value)));
    trRow.appendChild(durSel);
    trBox.appendChild(el("p", "hint", "Fade وSlide وCut موجودين أصلًا في واجهات البث — هنا زودنا Zoom وWipe ومدة قابلة للظبط."));

    /* 3) Browser Source */
    const bsBox = box("🌐 Browser Source — صفحة ويب داخل البث");
    const bsRow = row(bsBox);
    const bsUrl = el("input"); bsUrl.type = "url"; bsUrl.placeholder = "https://… رابط صفحة أو أداة ويب";
    bsUrl.value = store.get("sc-v55-browser-source", ""); bsUrl.style.flex = "1";
    bsRow.appendChild(bsUrl);
    const bsFrameWrap = el("div", "sc-v55-browser-source");
    bsFrameWrap.style.cssText = "display:none;aspect-ratio:16/9;background:#000;border-radius:10px;overflow:hidden";
    bsBox.appendChild(bsFrameWrap);
    btn(bsRow, "اعرض داخل البث", () => {
      const url = bsUrl.value.trim();
      if (!/^https:\/\//i.test(url)) { say("حط رابط https صحيح."); return; }
      store.set("sc-v55-browser-source", url);
      bsFrameWrap.innerHTML = "";
      const f = document.createElement("iframe");
      f.src = url; f.style.cssText = "width:100%;height:100%;border:0";
      f.setAttribute("sandbox", "allow-scripts allow-same-origin");
      bsFrameWrap.appendChild(f); bsFrameWrap.style.display = "block";
      say("Browser Source شغال. ملحوظة بصراحة: مواقع بتمنع التضمين هتظهر فاضية — دي سياسة الموقع نفسه.");
    });
    btn(bsRow, "إخفاء", () => { bsFrameWrap.style.display = "none"; bsFrameWrap.innerHTML = ""; });

    /* 4) WebSocket */
    const wsBox = box("🔌 WebSocket — التحكم في البث من تطبيق آخر");
    const wsInfo = el("p", "hint", "شغّله واتصل من أي تطبيق على نفس الشبكة وابعت أوامر JSON.");
    const wsRow = row(wsBox);
    let wsTimer = null;
    const runCmd = (cmd) => {
      if (cmd.startsWith("transition-")) { applyTransition(cmd.slice(11)); return; }
      if (cmd === "alert") { const b = [...panel.querySelectorAll("button")]
        .find((x) => x.textContent.includes("تنبيه متابع")); if (b) b.click(); return; }
      say("وصل أمر WebSocket: " + cmd + " — أوامر المشاهد بتتنفذ من ريموت الميديا، والانتقالات والتنبيه من هنا.");
    };
    btn(wsRow, "تشغيل خادم WebSocket", async () => {
      if (!api.wsStart) { say("WebSocket متاح في نسخة سطح المكتب."); return; }
      const r = await api.wsStart();
      wsInfo.textContent = "اتصل على: " + r.url + " وابعت {\"cmd\":\"transition-fade\"} أو {\"cmd\":\"alert\"}.";
      say("خادم WebSocket شغال على شبكتك المحلية بس، وبرمز سري في الرابط.");
      clearInterval(wsTimer);
      wsTimer = setInterval(async () => {
        if (!document.body.contains(card)) { clearInterval(wsTimer); return; }
        const cmds = await api.wsPoll().catch(() => []);
        (cmds || []).forEach(runCmd);
        if (cmds && cmds.length) api.wsSend({ at: new Date().toISOString(), last: cmds }).catch(() => {});
      }, 700);
    });
    btn(wsRow, "إيقاف", async () => { clearInterval(wsTimer);
      if (api.wsStop) await api.wsStop(); wsInfo.textContent = "الخادم وقف."; });
    wsBox.appendChild(wsInfo);
    wsBox.appendChild(el("p", "hint", "بصراحة: ده بروتوكول التطبيق نفسه للريموتات؛ التحكم في OBS خارجي محتاج obs-websocket شغال عنده."));

    /* 5) Multistream */
    const msBox = box("📡 Multistream — البث لأكثر من منصة");
    const msInfo = el("p", "hint", "البث الخارجي بيروح لكل المنصات المفعّلة بمفاتيحها مرة واحدة.");
    const msRow = row(msBox);
    btn(msRow, "حالة المنصات والمفاتيح", async () => {
      const st = api.rtmpStatus ? await api.rtmpStatus().catch(() => null) : null;
      msInfo.textContent = st ? ("حالة الإرسال: " + JSON.stringify(st).slice(0, 300))
        : "افتح ربط المنصات وحط مفتاح كل منصة وفعّلها، وزر بدء البث هيبعت للكل.";
    });
    btn(msRow, "افتح ربط المنصات", () => {
      const item = [...document.querySelectorAll("button,a")].find((x) =>
        /ربط المنصات/.test(x.textContent)); if (item) item.click();
      else say("قسم ربط المنصات في القائمة الجانبية."); });
    msBox.appendChild(msInfo);
    msBox.appendChild(el("p", "hint", "المفتاح بيبعت صورة وصوت بس؛ التعليقات والمشاهدين جوه الاستوديو محتاجين ربط حساب المنصة كمان."));

    /* 6) NDI + كاميرا افتراضية — بصراحة */
    const ndiBox = box("🖧 NDI وكاميرا افتراضية Virtual Camera");
    ndiBox.appendChild(el("p", "hint",
      "🟡 محتاج إعداد خارجي: NDI والكاميرا الافتراضية محتاجين تعريف/بلجن على ويندوز " +
      "(NDI Tools أو OBS مع بلجن NDI وكاميرته الافتراضية) — التطبيق لوحده ما يقدرش يخلق كاميرا نظام. " +
      "الطريق الشغال: ابعت بثك لـOBS بالمفتاح أو شارك نافذة التطبيق، وفعّل Virtual Camera من OBS، " +
      "وبعدين اختارها ككاميرا في أي برنامج تاني. ولنقل NDI بين البرامج فعّل بلجن NDI في OBS على نفس الشبكة."));
    const ndiRow = row(ndiBox);
    btn(ndiRow, "افتح صفحة NDI Tools الرسمية", () => {
      if (api.openExternal) api.openExternal("https://ndi.video/tools/", "auth"); });
    btn(ndiRow, "افتح صفحة OBS الرسمية", () => {
      if (api.openExternal) api.openExternal("https://obsproject.com/", "auth"); });

    /* 7) بلجينات ذكاء */
    const aiBox = box("🤖 AI Plugins — تحسين صوت وصورة وأتمتة مشاهد");
    const aiRow = row(aiBox);
    btn(aiRow, "تحسين الصوت (ضاغط + بوابة + محدد)", () => {
      if (window.SCMixerFx) window.SCMixerFx.set({ comp: true, gate: true, limiter: true, preset: "voice" });
      say("تحسين الصوت شغال محليًا على خروج الميكسر."); });
    btn(aiRow, "أتمتة المشاهد (المخرج الذكي فوق)", () => {
      const b = [...panel.querySelectorAll("button")].find((x) => x.textContent.includes("مخرج ذكي"));
      if (b) { b.scrollIntoView({ behavior: "smooth" }); say("فعّل «مخرج ذكي» من لوحة احتراف البث فوق."); }
      else say("المخرج الذكي في لوحة احتراف البث."); });
    aiBox.appendChild(el("p", "hint",
      "شغال محليًا: تحسين الصوت، المخرج الذكي، تتبع الوش، تمويه الخلفية، الترجمة التجريبية، قص الريلز. " +
      "🟡 محتاج مزوّد/مفتاح: إزالة خلفية كاملة، ترجمة دقيقة، تحسين صورة سحابي — اربط مزوّدك من قسم المزوّدين."));

    /* 8) حالة باقي الإضافات الموجودة */
    const haveBox = box("✅ موجود أصلًا في الاستوديو فوق");
    haveBox.appendChild(el("p", "hint",
      "ترجمة صوتية فورية، قص ريلز تلقائي، ضيف برابط (تبادل كود يدوي — الرابط المباشر محتاج خادم إشارة)، " +
      "تحليل جمهور، مخرج ذكي، تتبع وش، إضاءة وخلفية، جودة متكيفة وإعادة اتصال، تنبيهات متابعين وهدايا، " +
      "ريموت موبايل على الشبكة — كلها في لوحتي «احتراف البث» و«بث الميديا» في نفس الشاشة."));

    panel.appendChild(card);
  }

  function install() {
    window.SCSections = window.SCSections || {};
    const original = window.SCSections.liveStudio;
    if (!original || original._scV55Wrapped) return;
    const wrapped = async function (panel) { await original(panel); build(panel); };
    wrapped._scV55Wrapped = true;
    window.SCSections.liveStudio = wrapped;
  }
  install();
  const t = setInterval(() => { install();
    if (window.SCSections && window.SCSections.liveStudio &&
        window.SCSections.liveStudio._scV55Wrapped) clearInterval(t); }, 400);
  setTimeout(() => clearInterval(t), 20000);
})();
