/* v0.1.54 — المدير العام (القائمة نفسها زي ما هي، من غير إعادة تنظيم):
   تحكم كامل بأوامر صوتية/كتابية/برومبت + خريطة اتصال لكل بلجن ومزوّد
   ومنصة وأداة: خط أخضر = مربوط صح، أحمر = مشكلة، أصفر = محتاج إعداد/اختبار.
   الميكسر ما اتلمسش. النشر والصرف والحذف وتغيير الحسابات بموافقة المستخدم. */
(function () {
  const api = window.api;
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const norm = (t) => (t || "").replace(/[ً-ٰٟ]/g, "")
    .replace(/[إأآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").trim().toLowerCase();
  const go = (id) => window.SCSelectSection && window.SCSelectSection(id);

  /* ---------- تصنيف حالة الاتصال ---------- */
  function classify(item) {
    const health = item.health || {};
    const state = health.state || "";
    const status = item.status || "";
    if (health.severity === "danger" || state === "expired" || state === "error" ||
        status === "error" || status === "expired") return "red";
    const verified = item.lastVerifiedAt || item.lastVerified || health.lastVerifiedAt;
    if ((status === "connected" || status === "configured") &&
        (verified || state === "connected" || health.severity === "ok" &&
         state !== "oauth_completed_unverified_live")) return "green";
    return "yellow"; /* محتاج إعداد أو اختبار حي — مش مربوط صح لسه */
  }
  const CAT_LABEL = {
    ai_providers: "المزوّدين", plugins: "البلجينات", platforms_catalog: "المنصات",
    messaging: "برامج الشات", meta_tools: "أدوات ميتا", ai_tools_catalog: "أدوات ذكاء",
    internal: "داخلي", external: "خارجي", oauth: "تسجيل دخول", discovery: "اكتشاف",
  };

  /* ---------- راوتر أوامر المدير ---------- */
  const SECTION_WORDS = [
    [/المدير العام|المدير/, "hub"], [/الرئيسيه|الهوم/, "home"],
    [/لوحه التحكم/, "control"], [/المحادثات|الشات/, "agents"],
    [/المحتوى والتقارير|التقارير/, "content"], [/استوديو التوليد|التوليد/, "studio"],
    [/الاستوديو الاحترافي|التصميم|القوالب|كانفا|canva|كاب ?كت|capcut|المونتاج/, "proStudio"], [/معرض الصور|المعرض|الميديا/, "media"],
    [/ادوات الذكاء|النشر التلقائي/, "aiAuto"], [/بنشات النشر|النشر/, "publish"],
    [/الاعلانات|مساعد النشر|الاتمته/, "assistantPublish"], [/الحسابات والمنصات/, "platforms"],
    [/واجهات البث/, "livePro"], [/استوديو البث|الميكسر/, "liveStudio"],
    [/الالعاب|لعبه/, "games"], [/البودكاست/, "podcast"],
    [/المساعد الصوتي/, "voiceAssistant"], [/ربط المنصات|الربط/, "linking"],
    [/برامج الشات/, "chatApps"], [/البلجينات/, "plugins"],
    [/المزودين|المزودون/, "providers"], [/ادوات ميتا|ميتا/, "meta"],
    [/المتصفح/, "browser"], [/الاعدادات/, "settings"], [/الادوات/, "tools"],
  ];
  function clickVisible(re) {
    const hit = [...document.querySelectorAll("button")]
      .filter((b) => b.offsetParent && !b.disabled)
      .find((b) => re.test(norm(b.textContent)));
    if (hit) { hit.click(); return true; }
    return false;
  }

  let lastTestAll = null; /* يُضبط من خريطة الاتصال */
  async function runManagerCommand(raw, say) {
    const t = norm(raw);
    if (!t) return;
    const reply = (msg) => { if (say) say(msg); };
    if (/اختبر (الكل|الاتصالات|الربط)|اختبار الكل/.test(t)) {
      go("hub");
      setTimeout(() => {
        if (window.SCShowManagerTab) window.SCShowManagerTab("map");
        if (lastTestAll) lastTestAll();
      }, 600);
      reply("بختبر كل الاتصالات دلوقتي، الأخضر مربوط صح والأحمر فيه مشكلة.");
      return;
    }
    if (/ابدا البث|ابدأ البث|اطلع لايف|شغل البث/.test(t)) {
      go("livePro");
      setTimeout(() => {
        if (!clickVisible(/بدء البث|ابدأ البث|start/))
          reply("فتحت واجهات البث، اختار مصدرك ودوس بدء البث. البث الخارجي محتاج منصة مفعّلة بمفتاحها.");
        else reply("بدأت البث.");
      }, 700);
      return;
    }
    if (/اوقف البث|انهي البث|وقف البث/.test(t)) {
      setTimeout(() => clickVisible(/انهاء البث|إنهاء البث|اوقف البث/), 100);
      reply("بوقف البث."); return;
    }
    if (/اخفي الشات|خبي الشات/.test(t)) { go("livePro"); setTimeout(() => clickVisible(/اخفاء الشات|إخفاء الشات/), 600); reply("خفيت الشات."); return; }
    if (/اظهر الشات|بين الشات/.test(t)) { go("livePro"); setTimeout(() => clickVisible(/اظهار الشات|إظهار الشات/), 600); reply("الشات ظهر."); return; }
    if (/اربط\s/.test(t)) {
      go("hub");
      reply("جهزت لك الربط في المدير العام، الدخول والموافقة في متصفحك الخارجي.");
      setTimeout(async () => {
        try {
          const plan = await api.sidecarCall("/connections/intent", "POST",
            { message: raw, approved: true });
          const d = plan.descriptor || plan;
          if ((plan.externalUrl || d.externalUrl) && api.openExternal)
            await api.openExternal(plan.externalUrl || d.externalUrl, "auth");
          else if (plan.section || d.section) go(plan.section || d.section);
        } catch (e) { /* يفضل في المدير */ }
      }, 500);
      return;
    }
    if (/^(افتح|روح|وديني|هات|اعرض)/.test(t) || t.length < 28) {
      for (const [re, id] of SECTION_WORDS)
        if (re.test(t)) { go(id); reply("تمام، فتحت لك القسم."); return; }
    }
    /* أي برومبت تاني: مهمة للمدير يوزعها على المساعدين والأدوات */
    go("hub");
    setTimeout(() => {
      const input = document.querySelector(".task-card input");
      const btn = [...document.querySelectorAll(".task-card button")]
        .find((b) => /نفذ|نفّذ/.test(b.textContent));
      if (input && btn) {
        input.value = raw;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        btn.click();
        reply("استلمت البرومبت وبوزّعه على المساعدين والأدوات المربوطة.");
      } else reply("استلمت الأمر: " + raw);
    }, 700);
  }
  window.SCManagerCommand = runManagerCommand;

  /* ---------- شريط أوامر المدير (صوت/كتابة/برومبت) ---------- */
  function commandCard() {
    const card = el("div", "card manager-command-card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "🧠 أمر للمدير العام — صوت أو كتابة أو برومبت"));
    card.appendChild(head);
    const body = el("div", "card-body");
    const row = el("div", "row manager-command-row");
    const input = el("input", "manager-command-input");
    input.placeholder = "مثال: افتح البث · اختبر الكل · اربط يوتيوب · اكتب منشور عن…";
    input.setAttribute("aria-label", "أمر المدير العام");
    const mic = el("button", "mini manager-mic", "🎙️ صوت");
    const run = el("button", "primary small", "نفّذ");
    const out = el("p", "hint manager-command-out", "");
    const say = (msg) => {
      out.textContent = msg;
      try {
        const u = new SpeechSynthesisUtterance(msg); u.lang = "ar-EG";
        speechSynthesis.cancel(); speechSynthesis.speak(u);
      } catch (e) {}
    };
    const submit = () => { const v = input.value.trim(); if (v) runManagerCommand(v, say); };
    run.addEventListener("click", submit);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
    mic.addEventListener("click", () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { say("التعرف الصوتي مش متاح هنا، اكتب الأمر أو البرومبت."); return; }
      const rec = new SR(); rec.lang = "ar-EG"; rec.interimResults = false;
      mic.textContent = "🔴 بسمعك…";
      rec.onresult = (e) => {
        const text = e.results[0][0].transcript;
        input.value = text; runManagerCommand(text, say);
      };
      rec.onerror = () => say("ما سمعتش كويس، جرّب تاني أو اكتب الأمر.");
      rec.onend = () => { mic.textContent = "🎙️ صوت"; };
      rec.start();
    });
    row.append(input, mic, run);
    body.appendChild(row);
    const chips = el("div", "actions manager-chips");
    for (const label of ["اختبر الكل", "افتح واجهات البث", "افتح الألعاب", "اربط يوتيوب", "افتح البلجينات"]) {
      const chip = el("button", "mini", label);
      chip.addEventListener("click", () => { input.value = label; submit(); });
      chips.appendChild(chip);
    }
    body.appendChild(chips);
    body.appendChild(out);
    card.appendChild(body);
    return card;
  }

  /* ---------- خريطة الاتصال بخطوط ملونة + اختبار الكل ---------- */
  function connectionMapCard() {
    const card = el("div", "card conn-map-card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "خريطة الاتصال بالمدير العام"));
    const legend = el("p", "hint conn-legend");
    legend.innerHTML = '<span class="conn-dot green"></span> أخضر: مربوط صح ' +
      '<span class="conn-dot red"></span> أحمر: مشكلة ' +
      '<span class="conn-dot yellow"></span> أصفر: محتاج إعداد أو اختبار';
    head.appendChild(legend);
    card.appendChild(head);
    const body = el("div", "card-body");
    const bar = el("div", "actions conn-map-bar");
    const testAllBtn = el("button", "primary small", "🧪 اختبر الكل");
    const summary = el("span", "muted small conn-summary", "بجيب الاتصالات…");
    const search = el("input", "conn-search");
    search.type = "search"; search.placeholder = "دوّر باسم بلجن أو مزوّد أو منصة…";
    bar.append(testAllBtn, summary, search);
    body.appendChild(bar);
    const centre = el("div", "conn-centre", "🧠 المدير العام");
    body.appendChild(centre);
    const groupsBox = el("div", "conn-groups");
    body.appendChild(groupsBox);
    card.appendChild(body);

    let items = [];
    const nodeById = new Map();
    function paintSummary() {
      const c = { green: 0, red: 0, yellow: 0 };
      for (const item of items) c[classify(item)] += 1;
      summary.textContent = `🟢 ${c.green} مربوط صح · 🔴 ${c.red} مشكلة · 🟡 ${c.yellow} محتاج إعداد/اختبار · الكل ${items.length}`;
      const dot = document.querySelector(".nav-manager-dot");
      if (dot) dot.className = "nav-manager-dot " + (c.red ? "red" : c.green ? "green" : "yellow");
    }
    function draw() {
      groupsBox.innerHTML = ""; nodeById.clear();
      const q = norm(search.value);
      const byCat = new Map();
      for (const item of items) {
        if (q && !norm((item.name || "") + " " + (item.key || "")).includes(q)) continue;
        const cat = CAT_LABEL[item.category] || item.category || "أخرى";
        if (!byCat.has(cat)) byCat.set(cat, []);
        byCat.get(cat).push(item);
      }
      for (const [cat, rows] of byCat) {
        const det = el("details", "conn-group");
        if (q || rows.some((r) => classify(r) !== "yellow")) det.open = true;
        const c = { green: 0, red: 0, yellow: 0 };
        rows.forEach((r) => { c[classify(r)] += 1; });
        det.appendChild(el("summary", "", `${cat} (${rows.length}) — 🟢${c.green} 🔴${c.red} 🟡${c.yellow}`));
        const list = el("div", "conn-nodes");
        for (const item of rows) {
          const state = classify(item);
          const node = el("div", "conn-node " + state);
          node.appendChild(el("span", "conn-line " + state));
          node.appendChild(el("span", "conn-dot " + state));
          const name = el("span", "conn-name", item.name || item.key || item.id);
          node.appendChild(name);
          const label = (item.health && item.health.label) || item.statusLabel || item.status || "";
          node.appendChild(el("span", "muted small conn-state", label));
          const fix = el("button", "mini conn-fix", state === "green" ? "إدارة" : "إصلاح/ربط");
          fix.addEventListener("click", () => {
            if (item.category === "ai_providers") go("providers");
            else if (item.category === "plugins") go("plugins");
            else if (item.category === "meta_tools") go("meta");
            else if (item.category === "messaging") go("chatApps");
            else go("linking");
          });
          node.appendChild(fix);
          nodeById.set(item.id, { node, item });
          list.appendChild(node);
        }
        det.appendChild(list);
        groupsBox.appendChild(det);
      }
      paintSummary();
    }
    async function load() {
      const data = await api.sidecarCall("/connections", "GET");
      items = data.items || [];
      draw();
    }
    async function testOne(item) {
      const entry = nodeById.get(item.id);
      if (entry) entry.node.classList.add("testing");
      try {
        let ok = null;
        if (item.category === "plugins") {
          const r = await api.sidecarCall("/plugins/check", "POST", { key: item.key || item.id });
          ok = !!r.ok; item._testMessage = r.message || "";
        } else if (item.category === "ai_providers" && api.testProvider &&
                   (item.status === "connected" || item.status === "configured")) {
          const r = await api.testProvider({ provider: item.key });
          ok = !!(r && (r.ok || r.success)); item._testMessage = (r && r.message) || "";
        }
        if (ok !== null) {
          item.status = ok ? "connected" : "error";
          item.lastVerifiedAt = new Date().toLocaleTimeString("ar-EG");
          item.health = { severity: ok ? "ok" : "danger",
            label: ok ? "اتختبر حيًا: شغال ✓ " + item.lastVerifiedAt
                      : "الاختبار فشل — أعد الربط" };
        }
      } catch (e) {
        item.status = "error";
        item.health = { severity: "danger", label: "تعذر الاختبار: " + e.message };
      } finally {
        if (entry) entry.node.classList.remove("testing");
      }
    }
    async function testAll() {
      testAllBtn.disabled = true;
      const testable = items.filter((i) => i.category === "plugins" ||
        (i.category === "ai_providers" && (i.status === "connected" || i.status === "configured")));
      let done = 0;
      summary.textContent = `بيختبر ${testable.length} اتصال قابل للاختبار الحي…`;
      const queue = [...testable];
      await Promise.all(Array.from({ length: 4 }, async () => {
        while (queue.length) {
          await testOne(queue.shift());
          done += 1;
          summary.textContent = `اتختبر ${done}/${testable.length}…`;
        }
      }));
      await load().catch(() => draw());
      testAllBtn.disabled = false;
      paintSummary();
      summary.textContent += " · اللي مالوش اختبار حي فضل أصفر لحد ما يتربط ويتختبر.";
    }
    lastTestAll = testAll;
    testAllBtn.addEventListener("click", testAll);
    search.addEventListener("input", draw);
    load().catch((e) => { summary.textContent = "تعذر تحميل الاتصالات: " + e.message; });
    return card;
  }

  /* خريطة الاتصال تبويب لوحدها جوه صفحة المدير، جنب المحتوى الموجود */
  window.SCManagerCommandCard = commandCard;
  window.SCConnectionMapCard = connectionMapCard;
  window.SCManagerExtras = function () {
    const wrap = el("div", "manager-extras");
    wrap.appendChild(commandCard());
    return wrap;
  };

  /* زر المدير العام في الشريط العلوي */
  document.addEventListener("DOMContentLoaded", () => {
    const pill = document.getElementById("manager-pill");
    if (pill) pill.addEventListener("click", () => go("hub"));
  });
})();
