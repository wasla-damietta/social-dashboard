/* الدفعة الكبيرة v0.1.49 — لأي مستخدم:
   مساعد صوتي بالمصري + إنسان آلي متحرك يتكلم كل شوية + بحث صوتي +
   «اشتغل لوحدك» + استوديو بث (كاميرات/مشاهد/شاشة خضراء/ترجمة فورية/ضيوف/
   مقاطع/مؤثرات وتصويت/تسجيل/تحليل صوت) + ميكسر احترافي + بودكاست +
   مكتبة أصوات وموسيقى + بث ألعاب وبث متعدد فعلي RTMP عبر ffmpeg
   في العملية الرئيسية (المفاتيح مش بتوصل الواجهة). */
(function () {
  const api = window.api;
  let S = null; // state from sidecar
  const $ = (s, r) => (r || document).querySelector(s);
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  async function load() {
    try {
      const r = await api.sidecarCall("/big-batch", "GET");
      if (r && r.ok) S = r.state;
    } catch (e) { /* المحرك لسه بيقوم */ }
    return S;
  }
  async function save(section, values) {
    const r = await api.sidecarCall("/big-batch/save", "POST", { section, values });
    if (r && r.ok) {
      /* نحافظ على هوية كائن القسم المحلي (الميكسر/المساعد) عشان عناصر
         التحكم المرسومة تفضل مربوطة بنفس القنوات بعد كل حفظ */
      const keep = S && ["mixer", "assistant", "autopilot"].includes(section)
        ? S[section] : null;
      S = r.state;
      if (keep) S[section] = keep;
    }
    return r;
  }

  /* ---------- الصوت: نطق + تعرّف (حسب دعم الجهاز، والكتابة بديل دائم) ---------- */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function speak(text) {
    /* الرد يظهر دايمًا في الفقاعة حتى لو الصوت مكتوم أو المساعد مقفول —
       الكتم معناه فقاعة بس، مش سكوت تام يبان كأنه مش بيرد */
    avatarSay(text);
    if (!S || !S.assistant.enabled || S.assistant.muted) return;
    try {
      const u = new SpeechSynthesisUtterance(text);
      const voice = (S.voices || []).find((v) => v.id === S.assistant.voiceId);
      u.lang = voice ? voice.lang : "ar-EG";
      const match = speechSynthesis.getVoices().find((v) => v.lang && v.lang.startsWith(u.lang.slice(0, 2)));
      if (match) u.voice = match;
      u.onstart = () => avatarTalking(true);
      u.onend = u.onerror = () => avatarTalking(false);
      speechSynthesis.cancel();
      speechSynthesis.speak(u);
    } catch (e) { avatarTalking(false); }
  }
  function listen(onText, onError) {
    if (!SR) { onError && onError("التعرف على الصوت مش مدعوم على الجهاز ده — اكتب الأمر."); return null; }
    const rec = new SR();
    rec.lang = "ar-EG"; rec.interimResults = true;
    rec.onresult = (ev) => {
      let final = "", interim = "";
      for (const res of ev.results) (res.isFinal ? final += res[0].transcript : interim += res[0].transcript);
      onText(final || interim, Boolean(final));
    };
    rec.onerror = () => onError && onError("ما سمعتش كويس، جرّب تاني أو اكتب.");
    rec.start();
    return rec;
  }

  /* ---------- الإنسان الآلي المتحرك ---------- */
  let avatarBox, avatarBubble, periodicTimer = null;
  const TIPS = [
    "أهلًا بيك! قولّي أجهزلك إيه النهاردة؟",
    "لو عايز تبدأ بث، افتح استوديو البث والميكسر وأنا أظبطلك المشهد.",
    "جرّب البحث الصوتي: اسألني عن أي قالب أو ملف أو حلقة.",
    "فعّل «اشتغل لوحدك» بقواعدك، وأنا أتابع وأبعتلك تقرير.",
    "الميكسر جاهز: ظبط مستوى صوتك والموسيقى والمؤثرات قبل اللايف.",
  ];
  let tipIdx = 0;
  function buildAvatar() {
    if (avatarBox) return;
    avatarBox = el("div", "bb-avatar");
    avatarBox.innerHTML =
      '<div class="bb-bubble" hidden></div>' +
      '<button class="bb-robot" title="مساعدك الصوتي — دوس وكلمني" aria-label="المساعد الصوتي">' +
      '<span class="bb-antenna"></span><span class="bb-head">' +
      '<span class="bb-eye left"></span><span class="bb-eye right"></span>' +
      '<span class="bb-mouth"></span><span class="bb-cheek left"></span><span class="bb-cheek right"></span>' +
      '</span><span class="bb-body"></span></button>' +
      '<div class="bb-avatar-tools"><button class="mini" data-act="mute">كتم</button>' +
      '<button class="mini" data-act="hide">إخفاء</button></div>';
    document.body.appendChild(avatarBox);
    avatarBubble = $(".bb-bubble", avatarBox);
    $(".bb-robot", avatarBox).addEventListener("click", async () => {
      if (!S) await load();
      if (window.SCSelectSection) window.SCSelectSection("voiceAssistant");
      speak("أنا سامعك، قول أو اكتب اللي عايزه.");
      setTimeout(() => { const c = document.getElementById("bb-cmd"); if (c) c.focus(); }, 350);
    });
    avatarBox.addEventListener("click", async (ev) => {
      const act = ev.target.dataset && ev.target.dataset.act;
      if (act === "hide") avatarBox.hidden = true;
      if (act === "mute" && S) {
        S.assistant.muted = !S.assistant.muted;
        ev.target.textContent = S.assistant.muted ? "تشغيل الصوت" : "كتم";
        await save("assistant", S.assistant);
      }
    });
  }
  function avatarSay(text) {
    buildAvatar();
    avatarBubble.textContent = text;
    avatarBubble.hidden = false;
    clearTimeout(avatarSay._t);
    avatarSay._t = setTimeout(() => { avatarBubble.hidden = true; }, 7000);
  }
  function avatarTalking(on) {
    buildAvatar();
    avatarBox.classList.toggle("talking", Boolean(on));
  }
  function startPeriodic() {
    clearInterval(periodicTimer);
    if (!S || !S.assistant.enabled || !S.assistant.periodic) return;
    const mins = Math.max(1, Number(S.assistant.intervalMin) || 20);
    periodicTimer = setInterval(() => {
      if (!window.SCCurrentUser || !window.SCCurrentUser()) return;
      speak(TIPS[tipIdx++ % TIPS.length]);
    }, mins * 60 * 1000);
  }

  /* ---------- تنفيذ الأوامر ---------- */
  async function runCommand(text, out) {
    let r = null;
    try { r = await api.sidecarCall("/big-batch/command", "POST", { text }); }
    catch (e) { r = { reply: "المحرك لسه بيقوم أو مش بيرد — جرّب تاني بعد ثواني، وأمرك محفوظ هنا: " + text }; }
    const action = r && r.action;
    speak((r && r.reply) || "حاضر.");
    if (out) out.textContent = (r && r.reply) || "";
    const go = (id) => window.SCSelectSection && window.SCSelectSection(id);
    if (action === "open-live") go("liveStudio");
    else if (action === "open-podcast") go("podcast");
    else if (action === "open-templates") go("proStudio");
    else if (action === "open-linking") go("linking");
    else if (action === "search") { go("voiceAssistant"); setTimeout(() => doSearch(text), 300); }
    else if (action === "autopilot") { go("voiceAssistant"); setTimeout(showReport, 300); }
    else { // draft-*/chat: يروح لمدير Muse كمسودة، من غير نشر حساس تلقائي
      go("agents");
      setTimeout(() => {
        const input = document.getElementById("chat-input");
        if (input) { input.value = text; input.focus(); }
      }, 300);
    }
    try { await api.sidecarCall("/big-batch/autopilot/activity", "POST",
      { text: "أمر صوتي/مكتوب: " + text, kind: "command" }); } catch (e) { /* تسجيل النشاط مش لازم يوقف الرد */ }
  }
  async function doSearch(q) {
    const box = document.getElementById("bb-search-results");
    const input = document.getElementById("bb-search-input");
    const query = (q || (input && input.value) || "").replace(/^(ابحث|دوّر|دور على|فين)\s*/, "").trim();
    if (!query || !box) return;
    const r = await api.sidecarCall("/big-batch/search", "POST", { q: query });
    box.innerHTML = "";
    if (!r || !r.ok || !(r.items || []).length) {
      box.appendChild(el("p", "hint", (r && r.message) || "مفيش نتائج."));
      speak("ما لقيتش حاجة مطابقة.");
      return;
    }
    speak("لقيت " + r.items.length + " نتيجة.");
    for (const item of r.items) {
      const b = el("button", "bb-result", item.kind + ": " + item.title);
      b.addEventListener("click", () => window.SCSelectSection && window.SCSelectSection(item.section));
      box.appendChild(b);
    }
  }
  async function showReport() {
    const box = document.getElementById("bb-report");
    if (!box) return;
    const r = await api.sidecarCall("/big-batch/autopilot/report", "POST", {});
    box.textContent = (r && r.report) || "";
    box.hidden = false;
  }

  /* ---------- قسم المساعد الصوتي ---------- */
  async function renderAssistant(panel) {
    await load();
    if (!S) S = { assistant: { enabled: true, muted: false, periodic: false, intervalMin: 20, voiceId: "" },
      voices: [], autopilot: { enabled: false, rules: [] } };
    panel.innerHTML = "";
    const wrap = el("div", "bb-wrap");
    wrap.appendChild(el("h2", "", "🤖 المساعد الصوتي والإنسان الآلي"));
    wrap.appendChild(el("p", "hint",
      "كلّم مساعدك بالمصري أو اكتب: «انشر ريلز عن…»، «رد على التعليقات»، «جهز أخبار النهاردة»، «ابحث عن قالب…». " +
      "الأوامر الحساسة بتتجهز كمسودة لمدير Muse ومش بتتنشر لوحدها. التعرف على الصوت حسب دعم جهازك."));
    const cmdRow = el("div", "bb-row");
    const cmd = el("input"); cmd.id = "bb-cmd"; cmd.placeholder = "قول أو اكتب أمرك هنا…";
    const mic = el("button", "primary", SR ? "🎙️ اتكلم" : "🎙️ الصوت غير مدعوم");
    const send = el("button", "primary", "نفّذ");
    const out = el("p", "hint");
    mic.addEventListener("click", () => listen((t, fin) => {
      cmd.value = t; if (fin) runCommand(t, out);
    }, (m) => { out.textContent = m; }));
    send.addEventListener("click", () => cmd.value.trim() && runCommand(cmd.value.trim(), out));
    cmd.addEventListener("keydown", (e) => { if (e.key === "Enter" && cmd.value.trim()) runCommand(cmd.value.trim(), out); });
    cmdRow.append(cmd, mic, send);
    wrap.append(cmdRow, out);

    const searchCard = el("div", "bb-card");
    searchCard.appendChild(el("h3", "", "🔎 بحث صوتي في كل حاجة"));
    const sRow = el("div", "bb-row");
    const sInput = el("input"); sInput.id = "bb-search-input"; sInput.placeholder = "ابحث عن قالب أو ملف أو حلقة أو قسم…";
    const sMic = el("button", "", "🎙️");
    const sBtn = el("button", "primary", "ابحث");
    sMic.addEventListener("click", () => listen((t, fin) => { sInput.value = t; if (fin) doSearch(t); },
      (m) => { out.textContent = m; }));
    sBtn.addEventListener("click", () => doSearch());
    sRow.append(sInput, sMic, sBtn);
    const results = el("div", "bb-results"); results.id = "bb-search-results";
    searchCard.append(sRow, results);
    wrap.appendChild(searchCard);

    const a = S.assistant;
    const card = el("div", "bb-card");
    card.appendChild(el("h3", "", "إعدادات الإنسان الآلي المتحرك"));
    const mkCheck = (label, key) => {
      const lab = el("label", "bb-check");
      const c = el("input"); c.type = "checkbox"; c.checked = Boolean(a[key]);
      c.addEventListener("change", async () => { a[key] = c.checked; await save("assistant", a); startPeriodic(); });
      lab.append(c, document.createTextNode(" " + label));
      return lab;
    };
    card.append(mkCheck("المساعد مفعّل", "enabled"), mkCheck("يتكلم كل شوية من نفسه", "periodic"),
      mkCheck("كتم الصوت (فقاعة كلام بس)", "muted"));
    const intRow = el("div", "bb-row");
    intRow.appendChild(el("label", "", "كل كام دقيقة؟"));
    const intInput = el("input"); intInput.type = "number"; intInput.min = "1"; intInput.value = a.intervalMin;
    intInput.addEventListener("change", async () => { a.intervalMin = Number(intInput.value) || 20; await save("assistant", a); startPeriodic(); });
    const voiceSel = el("select");
    for (const v of S.voices) {
      const o = el("option", "", v.name); o.value = v.id; o.selected = v.id === a.voiceId; voiceSel.appendChild(o);
    }
    voiceSel.addEventListener("change", async () => { a.voiceId = voiceSel.value; await save("assistant", a); speak("أهلًا بيك، ده صوتي الجديد."); });
    const test = el("button", "", "جرّب الصوت");
    test.addEventListener("click", () => speak("أهلًا بيك! أنا مساعدك، جاهز أشتغل معاك."));
    intRow.append(intInput, voiceSel, test);
    card.appendChild(intRow);
    wrap.appendChild(card);

    const auto = S.autopilot;
    const autoCard = el("div", "bb-card");
    autoCard.appendChild(el("h3", "", "🌙 وضع «اشتغل لوحدك»"));
    autoCard.appendChild(el("p", "hint",
      "وافق على قواعدك مرة، والتطبيق يشتغل جواها ويسجل نشاطه ويجهزلك تقرير. " +
      "أي حاجة برّه القواعد أو حساسة بتقف لموافقتك."));
    const enLab = el("label", "bb-check");
    const en = el("input"); en.type = "checkbox"; en.checked = Boolean(auto.enabled);
    en.addEventListener("change", async () => { auto.enabled = en.checked; await save("autopilot", auto); });
    enLab.append(en, document.createTextNode(" تفعيل الوضع"));
    autoCard.appendChild(enLab);
    const ruleRow = el("div", "bb-row");
    const rule = el("input"); rule.placeholder = "قاعدة جديدة: مثال «رد على الأسئلة المتكررة بس»";
    const addRule = el("button", "primary", "ضيف قاعدة");
    const rulesBox = el("div", "bb-results");
    const drawRules = () => {
      rulesBox.innerHTML = "";
      (auto.rules || []).forEach((r, i) => {
        const row = el("div", "bb-row");
        row.appendChild(el("span", "", "• " + (r.text || r)));
        const del = el("button", "mini danger", "حذف");
        del.addEventListener("click", async () => { auto.rules.splice(i, 1); await save("autopilot", auto); drawRules(); });
        row.appendChild(del); rulesBox.appendChild(row);
      });
    };
    addRule.addEventListener("click", async () => {
      if (!rule.value.trim()) return;
      auto.rules = auto.rules || []; auto.rules.push({ text: rule.value.trim() });
      rule.value = ""; await save("autopilot", auto); drawRules();
    });
    ruleRow.append(rule, addRule);
    const repBtn = el("button", "", "اعرض التقرير");
    repBtn.addEventListener("click", showReport);
    const report = el("pre", "bb-report"); report.id = "bb-report"; report.hidden = true;
    autoCard.append(ruleRow, rulesBox, repBtn, report);
    drawRules();
    wrap.appendChild(autoCard);
    panel.appendChild(wrap);
    buildAvatar();
  }

  /* ---------- الميكسر + البث ---------- */
  const Live = {
    ctx: null, master: null, analyser: null, channels: {}, streams: {},
    camStream: null, screenStream: null, guestStream: null, recorder: null,
    chunks: [], startedAt: 0, raf: 0, captionRec: null, musicEl: null,
  };
  function audioCtx() {
    if (!Live.ctx) {
      Live.ctx = new (window.AudioContext || window.webkitAudioContext)();
      Live.master = Live.ctx.createGain(); Live.master.gain.value = 0.9;
      Live.analyser = Live.ctx.createAnalyser(); Live.analyser.fftSize = 2048;
      /* السماع (Monitor) مستقل عن التسجيل: بيتحكم في اللي بتسمعه إنت بس */
      Live.monitor = Live.ctx.createGain(); Live.monitor.gain.value = 0.9;
      /* v0.1.55 مؤثرات الميكسر على مسار الصوت فقط — شكل الميكسر ما اتلمسش:
         ضاغط صوت + بوابة ضوضاء + محدد ذروة بين الماستر والمحلل */
      Live.fxComp = Live.ctx.createDynamicsCompressor();
      Live.fxGate = Live.ctx.createGain();
      Live.fxLimiter = Live.ctx.createDynamicsCompressor();
      Live.fxLimiter.threshold.value = -1; Live.fxLimiter.ratio.value = 20;
      Live.fxLimiter.attack.value = 0.001; Live.fxLimiter.release.value = 0.1;
      Live.master.connect(Live.fxComp); Live.fxComp.connect(Live.fxGate);
      Live.fxGate.connect(Live.fxLimiter); Live.fxLimiter.connect(Live.analyser);
      Live.analyser.connect(Live.monitor);
      applyMixerFx();
      Live.monitor.connect(Live.ctx.destination);
      Live.recordDest = Live.ctx.createMediaStreamDestination();
      Live.master.connect(Live.recordDest);
    }
    if (Live.ctx.state === "suspended") Live.ctx.resume();
    return Live.ctx;
  }

  /* v0.1.55: تحكم مؤثرات الميكسر من لوحة إضافات البث */
  function mixerFxSettings() {
    try { return Object.assign({ comp: true, gate: false, gateLevel: 0.02, limiter: true, preset: "voice" },
      JSON.parse(localStorage.getItem("sc-mixer-fx-v55") || "{}")); } catch (e) {
      return { comp: true, gate: false, gateLevel: 0.02, limiter: true, preset: "voice" }; }
  }
  function applyMixerFx() {
    const fx = mixerFxSettings();
    if (Live.fxComp) {
      const c = Live.fxComp;
      if (fx.preset === "music") { c.threshold.value = -18; c.ratio.value = 3; c.attack.value = 0.01; c.release.value = 0.3; }
      else if (fx.preset === "game") { c.threshold.value = -14; c.ratio.value = 6; c.attack.value = 0.003; c.release.value = 0.15; }
      else { c.threshold.value = -20; c.ratio.value = 4; c.attack.value = 0.005; c.release.value = 0.2; }
      if (!fx.comp) { c.threshold.value = 0; c.ratio.value = 1; }
    }
    if (Live.fxLimiter && !fx.limiter) { Live.fxLimiter.threshold.value = 0; Live.fxLimiter.ratio.value = 1; }
    else if (Live.fxLimiter) { Live.fxLimiter.threshold.value = -1; Live.fxLimiter.ratio.value = 20; }
    if (Live.fxGateTimer) { clearInterval(Live.fxGateTimer); Live.fxGateTimer = null; }
    if (Live.fxGate) Live.fxGate.gain.value = 1;
    if (fx.gate && Live.fxGate && Live.analyser) {
      const buf = new Float32Array(Live.analyser.fftSize);
      Live.fxGateTimer = setInterval(() => {
        Live.analyser.getFloatTimeDomainData(buf);
        let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v));
        const target = peak >= Number(fx.gateLevel || 0.02) ? 1 : 0.05;
        Live.fxGate.gain.setTargetAtTime(target, Live.ctx.currentTime, 0.03);
      }, 80);
    }
    return fx;
  }
  window.SCMixerFx = {
    get: mixerFxSettings,
    set(patch) {
      const next = Object.assign(mixerFxSettings(), patch || {});
      try { localStorage.setItem("sc-mixer-fx-v55", JSON.stringify(next)); } catch (e) {}
      audioCtx(); return applyMixerFx();
    },
  };
  function channelNode(id) {
    const ctx = audioCtx();
    if (!Live.channels[id]) {
      const bass = ctx.createBiquadFilter(); bass.type = "lowshelf"; bass.frequency.value = 200;
      const mid = ctx.createBiquadFilter(); mid.type = "peaking"; mid.frequency.value = 1000; mid.Q.value = 0.9;
      const treble = ctx.createBiquadFilter(); treble.type = "highshelf"; treble.frequency.value = 4000;
      const panner = ctx.createStereoPanner ? ctx.createStereoPanner() : ctx.createGain();
      const gain = ctx.createGain();
      const analyser = ctx.createAnalyser(); analyser.fftSize = 512;
      bass.connect(mid); mid.connect(treble); treble.connect(panner);
      panner.connect(gain); gain.connect(analyser); analyser.connect(Live.master);
      Live.channels[id] = { gain, analyser, source: null, bass, mid, treble, panner, input: bass };
    }
    return Live.channels[id];
  }
  function applyMixer() {
    if (!S) return;
    const chans = S.mixer.channels;
    const anySolo = chans.some((c) => c.solo);
    /* زر الباور: مطفي = خروج الميكسر كله واقف (سماع وتسجيل) */
    const power = S.mixer.power !== false;
    if (Live.master) Live.master.gain.value = power ? Number(S.mixer.master ?? 0.9) : 0;
    if (Live.monitor) Live.monitor.gain.value = Number(S.mixer.monitor ?? 0.9);
    if (Live.echoFb) Live.echoFb.gain.value = Number(S.mixer.echoAmount ?? 0.35);
    if (Live.reverbWet) Live.reverbWet.gain.value = Number(S.mixer.reverbAmount ?? 0.4);
    for (const c of chans) {
      const node = channelNode(c.id);
      node.gain.gain.value = (c.muted || (anySolo && !c.solo)) ? 0 : Number(c.gain);
      const eq = c.eq || {};
      node.bass.gain.value = Number(eq.bass || 0);
      node.mid.gain.value = Number(eq.mid || 0);
      node.treble.gain.value = Number(eq.treble || 0);
      if (node.panner.pan) node.panner.pan.value = Number(c.pan || 0);
    }
  }
  function effectChain(source, effect) {
    const ctx = audioCtx();
    if (effect === "echo") {
      const delay = ctx.createDelay(1); delay.delayTime.value = 0.28;
      const fb = ctx.createGain(); fb.gain.value = Number((S.mixer && S.mixer.echoAmount) ?? 0.35);
      Live.echoFb = fb; /* كمية الصدى تتظبط مباشرة من البكرة */
      const wet = ctx.createGain(); wet.gain.value = 0.4;
      source.connect(delay); delay.connect(fb); fb.connect(delay); delay.connect(wet);
      return wet;
    }
    if (effect === "reverb") {
      const conv = ctx.createConvolver();
      const len = ctx.sampleRate * 1.6, buf = ctx.createBuffer(2, len, ctx.sampleRate);
      for (let ch = 0; ch < 2; ch++) {
        const d = buf.getChannelData(ch);
        for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 2.4);
      }
      conv.buffer = buf;
      const wet = ctx.createGain();
      wet.gain.value = Number((S.mixer && S.mixer.reverbAmount) ?? 0.4);
      Live.reverbWet = wet;
      source.connect(conv); conv.connect(wet);
      return wet;
    }
    if (effect === "robot") {
      const osc = ctx.createOscillator(); osc.frequency.value = 55;
      const ring = ctx.createGain(); ring.gain.value = 0;
      osc.connect(ring.gain); osc.start();
      source.connect(ring);
      return ring;
    }
    if (effect === "radio") {
      const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 1400; bp.Q.value = 0.8;
      source.connect(bp);
      return bp;
    }
    return source;
  }
  function wireMic(stream) {
    const ctx = audioCtx();
    const node = channelNode("mic");
    if (node.source) try { node.source.disconnect(); } catch (e) {}
    let src = ctx.createMediaStreamSource(stream);
    const vc = S.mixer.voiceChanger;
    if (vc && vc !== "none") src = effectChain(src, vc === "deep" || vc === "chipmunk" ? "radio" : vc);
    else if (S.mixer.effect !== "none") src = effectChain(src, S.mixer.effect);
    src.connect(node.input);
    node.source = src;
    Live.streams.mic = stream;
    applyMixer();
  }
  /* تغيير التأثير/الصوت يتطبق فورًا على المايك الشغال من غير إعادة تشغيله */
  function rewireMicFx() {
    if (Live.streams.mic) wireMic(Live.streams.mic);
    return Boolean(Live.streams.mic);
  }
  async function attachMic(channelId, constraints) {
    const noise = !S.mixer || S.mixer.noiseRemoval !== false;
    const stream = constraints ? await navigator.mediaDevices.getUserMedia(constraints)
      : await window.SCMedia.getMic("");
    if (channelId === "mic") { wireMic(stream); return stream; }
    const ctx = audioCtx();
    const node = channelNode(channelId);
    if (node.source) try { node.source.disconnect(); } catch (e) {}
    const src = ctx.createMediaStreamSource(stream);
    src.connect(node.input);
    node.source = src;
    Live.streams[channelId] = stream;
    applyMixer();
    return stream;
  }
  function attachStreamAudio(channelId, stream) {
    if (!stream || !stream.getAudioTracks().length) return false;
    const ctx = audioCtx(); const node = channelNode(channelId);
    if (node.source) try { node.source.disconnect(); } catch (e) {}
    const src = ctx.createMediaStreamSource(stream);
    src.connect(node.input); node.source = src;
    Live.streams[channelId] = stream; applyMixer();
    return true;
  }
  function soundFx(kind) {
    const ctx = audioCtx();
    const node = channelNode("fx");
    const t = ctx.currentTime;
    if (kind === "laughter") {
      /* ضحك مولّد: دفعات قصيرة نازلة زي «ها ها ها» */
      for (let i = 0; i < 6; i++) {
        const o = ctx.createOscillator(), g = ctx.createGain();
        const start = t + i * 0.16, base = 620 - i * 35;
        o.type = "sawtooth";
        o.frequency.setValueAtTime(base, start);
        o.frequency.exponentialRampToValueAtTime(base * 0.62, start + 0.11);
        const bp = ctx.createBiquadFilter(); bp.type = "bandpass";
        bp.frequency.value = 1100; bp.Q.value = 1.2;
        g.gain.setValueAtTime(0.0001, start);
        g.gain.exponentialRampToValueAtTime(0.32, start + 0.02);
        g.gain.exponentialRampToValueAtTime(0.001, start + 0.13);
        o.connect(bp); bp.connect(g); g.connect(node.input);
        o.start(start); o.stop(start + 0.15);
      }
      return;
    }
    if (kind === "gunshot") {
      const len = ctx.sampleRate * 0.35, buf = ctx.createBuffer(1, len, ctx.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3);
      const src = ctx.createBufferSource(); src.buffer = buf;
      const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 900;
      const g = ctx.createGain(); g.gain.value = 0.9;
      src.connect(lp); lp.connect(g); g.connect(node.input); src.start();
      return;
    }
    if (kind === "applause" || kind === "cheer") {
      const len = ctx.sampleRate * 1.4, buf = ctx.createBuffer(1, len, ctx.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.sin(Math.PI * i / len);
      const src = ctx.createBufferSource(); src.buffer = buf;
      const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = kind === "cheer" ? 900 : 1600;
      src.connect(bp); bp.connect(node.input); src.start();
      return;
    }
    const osc = ctx.createOscillator(), g = ctx.createGain();
    osc.frequency.setValueAtTime(kind === "ding" ? 1320 : kind === "pop" ? 500 : 880, t);
    osc.frequency.exponentialRampToValueAtTime(kind === "pop" ? 120 : 660, t + 0.25);
    g.gain.setValueAtTime(0.5, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.4);
    osc.connect(g); g.connect(node.input); osc.start(); osc.stop(t + 0.45);
  }
  function levelOf(analyser) {
    const data = new Uint8Array(analyser.fftSize);
    analyser.getByteTimeDomainData(data);
    let sum = 0, peak = 0;
    for (const v of data) { const x = (v - 128) / 128; sum += x * x; peak = Math.max(peak, Math.abs(x)); }
    return { rms: Math.sqrt(sum / data.length), peak };
  }

  async function renderLive(panel) {
    await load();
    panel.innerHTML = "";
    const wrap = el("div", "bb-wrap");
    wrap.appendChild(el("h2", "", "🎙️ استوديو البث المباشر والميكسر الاحترافي"));
    wrap.appendChild(el("p", "hint",
      "بث ألعاب وشاشة وكاميرات متعددة ومشاهد، شاشة خضراء ذكية، ترجمة فورية، ضيوف، مؤثرات وتصويت، " +
      "تسجيل ومقاطع تلقائية، وتحليل صوت. البث الخارجي فعلي: فعّل منصة وحط مفتاحها تحت، " +
      "شغّل مصدر صورة، ودوس بدء البث — الإرسال بيتم بـ RTMP عبر ffmpeg لكل المنصات المفعّلة."));

    /* تخطيط OBS / TikTok Live Studio: مسرح + لوحة جانبية */
    const liveGrid = el("div", "bb-live-grid");
    const mainCol = el("div", "bb-live-main");
    const sideCol = el("aside", "bb-live-side");
    liveGrid.append(mainCol, sideCol);
    wrap.appendChild(liveGrid);

    const stage = el("div", "bb-stage");
    const canvas = el("canvas", "bb-canvas"); canvas.width = 1280; canvas.height = 720;
    const caption = el("div", "bb-caption", "");
    const overlayBox = el("div", "bb-overlay", "");
    const liveBadge = el("div", "bb-live-badge", "● LIVE");
    liveBadge.hidden = true;
    const viewersBadge = el("div", "bb-viewers-badge", "👁 —");
    const floatLayer = el("div", "bb-float-layer");
    stage.append(canvas, overlayBox, caption, liveBadge, viewersBadge, floatLayer);
    mainCol.appendChild(stage);

    /* شريط بدء البث + الإحصائيات */
    const goBar = el("div", "bb-gobar");
    const goBtn = el("button", "bb-go-live", "🔴 بدء البث المباشر");
    const liveTimer = el("span", "bb-live-timer", "00:00:00");
    const goHint = el("span", "hint", "");
    const mixerToggle = el("button", "bb-mixer-toggle", "🎚️ الميكسر");
    mixerToggle.title = "افتح/اقفل الميكسر كشاشة منبثقة داخل الاستوديو";
    goBar.append(goBtn, liveTimer, mixerToggle, goHint);
    mainCol.appendChild(goBar);
    const status = el("p", "hint", "المشهد جاهز. شغّل الكاميرا أو الشاشة/اللعبة.");
    mainCol.appendChild(status);

    const statsCard = el("div", "bb-card bb-stats");
    statsCard.appendChild(el("h3", "", "📊 إحصائيات البث"));
    const statGrid = el("div", "bb-stat-grid");
    const statEls = {};
    for (const [key, label] of [["duration", "مدة البث"], ["viewers", "المشاهدون"],
      ["comments", "التعليقات"], ["reactions", "التفاعلات"],
      ["platforms", "منصات مفعّلة"], ["quality", "الجودة"]]) {
      const cell = el("div", "bb-stat");
      cell.append(el("span", "bb-stat-label", label), el("strong", "bb-stat-value", "—"));
      statEls[key] = cell.lastChild;
      statGrid.appendChild(cell);
    }
    statsCard.appendChild(statGrid);
    statsCard.appendChild(el("p", "hint",
      "المشاهدون الحقيقيون بيظهروا بعد ربط منصة بث بمفتاحها؛ قبل كده الرقم «—» بصراحة."));
    sideCol.appendChild(statsCard);

    /* التعليقات والتفاعلات */
    const chatCard = el("div", "bb-card bb-chat");
    chatCard.appendChild(el("h3", "", "💬 التعليقات والتفاعلات"));
    const chatFeed = el("div", "bb-chat-feed");
    const drawChat = () => {
      chatFeed.innerHTML = "";
      const chat = S.live.chat || [];
      if (!chat.length) chatFeed.appendChild(el("p", "hint",
        "تعليقات المشاهدين هتظهر هنا لما تربط منصة بث. جرّب دلوقتي بكتابة تعليق تجريبي تحت."));
      for (const c of chat.slice(-50)) {
        const row = el("div", "bb-chat-row");
        row.append(el("strong", "", c.name), el("span", "", c.text));
        if (c.platform) row.appendChild(el("em", "", c.platform));
        chatFeed.appendChild(row);
      }
      chatFeed.scrollTop = chatFeed.scrollHeight;
      statEls.comments.textContent = String(chat.length);
    };
    const reactRow = el("div", "bb-react-row");
    const floatReaction = (emoji) => {
      const f = el("span", "bb-float", emoji);
      f.style.insetInlineStart = (8 + Math.random() * 70) + "%";
      floatLayer.appendChild(f);
      setTimeout(() => f.remove(), 2600);
    };
    for (const emoji of ["❤️", "👍", "🔥", "😂", "👏"]) {
      const b = el("button", "bb-react", emoji);
      b.addEventListener("click", async () => {
        S.live.reactions = (S.live.reactions || 0) + 1;
        statEls.reactions.textContent = String(S.live.reactions);
        floatReaction(emoji);
        await save("live", S.live);
      });
      reactRow.appendChild(b);
    }
    const chatInputRow = el("div", "bb-row");
    const chatName = el("input"); chatName.placeholder = "الاسم"; chatName.value = "مشاهد";
    const chatText = el("input"); chatText.placeholder = "اكتب تعليق تجريبي…";
    const chatSend = el("button", "primary", "ابعت");
    const sendChat = async () => {
      const text = chatText.value.trim(); if (!text) return;
      S.live.chat = (S.live.chat || []).concat(
        [{ name: chatName.value.trim() || "مشاهد", text, platform: "تجريبي", at: Math.floor(Date.now() / 1000) }]);
      chatText.value = "";
      drawChat();
      await save("live", S.live);
    };
    chatSend.addEventListener("click", sendChat);
    chatText.addEventListener("keydown", (e) => { if (e.key === "Enter") sendChat(); });
    chatInputRow.append(chatName, chatText, chatSend);
    chatCard.append(chatFeed, reactRow, chatInputRow);
    sideCol.appendChild(chatCard);
    drawChat();
    statEls.quality.dir = "ltr";
    statEls.reactions.textContent = String(S.live.reactions || 0);

    /* حالة جلسة البث */
    Live.liveOn = false; Live.liveStartedAt = 0;
    const fmtDur = (sec) => [sec / 3600, sec / 60 % 60, sec % 60]
      .map((n) => String(Math.floor(n)).padStart(2, "0")).join(":");
    const refreshStats = () => {
      const targets = S.live.targets || [];
      const enabled = targets.filter((t) => t.enabled);
      const ready = enabled.filter((t) => t.status === "ready-to-connect");
      statEls.platforms.textContent = enabled.length + " (" + ready.length + " جاهزة)";
      statEls.quality.textContent = "1280×720 · 30fps";
      statEls.viewers.textContent = "—"; /* المشاهدون محتاجين ربط حساب المنصة، مش مفتاح البث بس */
      const sec = Live.liveOn ? Math.round((Date.now() - Live.liveStartedAt) / 1000) : 0;
      liveTimer.textContent = fmtDur(sec);
      statEls.duration.textContent = fmtDur(sec);
      goHint.textContent = Live.liveOn
        ? "🔴 بيتبعت فعليًا دلوقتي على: " + ready.map((t) => t.platform).join("، ")
        : ready.length
          ? "جاهز للبث الفعلي على: " + ready.map((t) => t.platform).join("، ")
          : "مفيش منصة مفعّلة بمفتاحها لسه — اربط وفعّل منصة من كروت البث تحت.";
    };
    refreshStats();
    const statsTimer = setInterval(() => {
      if (!document.body.contains(panel)) { clearInterval(statsTimer); return; }
      refreshStats();
    }, 1000);
    /* البث الخارجي الفعلي: ستريم البرنامج = كانفس المشهد (كاميرا/شاشة/
       لعبة/ضيف + عنوان) + خروج الميكسر، بيتبعت RTMP عبر ffmpeg في
       العملية الرئيسية للمنصات المفعّلة المحفوظة. الميكسر نفسه مش بيتلمس. */
    const ffmpegBox = window.SCRtmp ? window.SCRtmp.ffmpegStatusElement(
      (state) => { if (state.message) status.textContent = state.message; }) : null;
    if (ffmpegBox) mainCol.appendChild(ffmpegBox);
    const setLiveUi = (on) => {
      Live.liveOn = on;
      Live.liveStartedAt = on ? Date.now() : 0;
      liveBadge.hidden = !on;
      goBtn.textContent = on ? "⏹️ إنهاء البث" : "🔴 بدء البث المباشر";
      goBtn.classList.toggle("on", on);
      refreshStats();
    };
    if (window.SCRtmp) {
      window.SCRtmp.onState((state) => {
        if (!document.body.contains(panel)) return;
        if (state.message) status.textContent = state.message;
        if (state.state === "live" && !Live.liveOn) setLiveUi(true);
        if ((state.state === "error" || state.state === "stopped") && Live.liveOn) {
          setLiveUi(false);
          if (ffmpegBox && ffmpegBox.refresh) ffmpegBox.refresh();
        }
        if (state.state === "live" && state.bitrateKbps) {
          statEls.quality.textContent = "1280×720 · " + (state.fps || 30) +
            "fps · " + state.bitrateKbps + "kbps";
        }
      });
    }
    goBtn.addEventListener("click", async () => {
      if (Live.liveOn || (window.SCRtmp && window.SCRtmp.isLive())) {
        goBtn.disabled = true;
        status.textContent = "بنوقف البث الخارجي…";
        try { await window.SCRtmp.stop(); } catch (e) { /* الحالة هتوصل */ }
        goBtn.disabled = false;
        setLiveUi(false);
        status.textContent = "البث الخارجي انتهى. التسجيل والمقاطع محفوظة في الاستوديو لو سجلت.";
        return;
      }
      const hasSource = [Live.camStream, Live.screenStream, Live.guestStream]
        .some((stream) => stream && stream.getVideoTracks()
          .some((t) => t.readyState === "live"));
      if (!hasSource) {
        status.textContent = "مفيش مصدر صورة شغال — شغّل الكاميرا أو شارك الشاشة/اللعبة الأول، وبعدين ابدأ البث.";
        return;
      }
      if (!window.SCRtmp) {
        status.textContent = "البث الخارجي محتاج نسخة التطبيق المكتبية (Electron).";
        return;
      }
      goBtn.disabled = true;
      status.textContent = "بنبدأ البث الخارجي الفعلي…";
      try {
        audioCtx(); /* خروج الميكسر (recordDest) هو صوت البث */
        const program = canvas.captureStream(30);
        if (Live.recordDest) {
          Live.recordDest.stream.getAudioTracks()
            .forEach((t) => program.addTrack(t));
        }
        const result = await window.SCRtmp.start(program, {
          sourceLabel: "استوديو البث — " + (S.live.scene || "camera"),
          width: 1280, height: 720,
          onStatus: (state) => { if (state.message) status.textContent = state.message; },
        });
        if (result && result.ok) {
          setLiveUi(true);
          status.textContent = result.message ||
            "بنوصّل بمنصات البث المفعّلة… أول ما يوصل تأكيد الإرسال هيظهر هنا.";
        } else {
          status.textContent = (result && result.message) || "البث الخارجي ما بدأش.";
          if (ffmpegBox && ffmpegBox.refresh) ffmpegBox.refresh();
        }
      } catch (e) {
        status.textContent = "مقدرناش نبدأ البث الخارجي: " + e.message;
      } finally {
        goBtn.disabled = false;
      }
    });

    const camVideo = document.createElement("video"); camVideo.muted = true; camVideo.playsInline = true;
    const screenVideo = document.createElement("video"); screenVideo.muted = true; screenVideo.playsInline = true;
    const guestVideo = document.createElement("video"); guestVideo.muted = true; guestVideo.playsInline = true;
    const tmp = document.createElement("canvas");

    function draw() {
      const g = canvas.getContext("2d");
      g.fillStyle = "#0b1220"; g.fillRect(0, 0, 1280, 720);
      const scene = S.live.scene;
      const drawVid = (v, x, y, w, h, chroma) => {
        if (!v.videoWidth) return;
        if (!chroma) { g.drawImage(v, x, y, w, h); return; }
        tmp.width = w; tmp.height = h;
        const tg = tmp.getContext("2d");
        tg.drawImage(v, 0, 0, w, h);
        const img = tg.getImageData(0, 0, w, h), d = img.data;
        for (let i = 0; i < d.length; i += 4) {
          if (d[i + 1] > 90 && d[i + 1] > d[i] * 1.35 && d[i + 1] > d[i + 2] * 1.35) d[i + 3] = 0;
        }
        tg.putImageData(img, 0, 0);
        g.drawImage(tmp, x, y);
      };
      if (scene === "screen" || scene === "game") drawVid(screenVideo, 0, 0, 1280, 720, false);
      if (scene === "camera") drawVid(camVideo, 0, 0, 1280, 720, S.live.greenScreen);
      if (scene === "both") { drawVid(screenVideo, 0, 0, 1280, 720, false); drawVid(camVideo, 940, 440, 320, 240, S.live.greenScreen); }
      if (scene === "guest") { drawVid(camVideo, 0, 0, 640, 720, false); drawVid(guestVideo, 640, 0, 640, 720, false); }
      if (S.live.title) {
        g.fillStyle = "rgba(0,0,0,.55)"; g.fillRect(0, 640, 1280, 80);
        g.fillStyle = "#fff"; g.font = "bold 40px Cairo, sans-serif"; g.textAlign = "center";
        g.fillText(S.live.title, 640, 692);
      }
      Live.raf = requestAnimationFrame(draw);
    }
    cancelAnimationFrame(Live.raf); draw();

    const srcRow = el("div", "bb-row");
    const mkBtn = (label, fn) => { const b = el("button", "", label); b.addEventListener("click", () => fn().catch((e) => { status.textContent = window.SCMedia.explain(e, /شاشة|لعبة|نظام/.test(label) ? "screen" : /مايك/.test(label) ? "mic" : "camera"); })); return b; };
    srcRow.append(
      mkBtn("📷 شغّل الكاميرا والمايك", async () => {
        window.SCMedia.stop(Live.camStream); window.SCMedia.stop(Live.streams.mic);
        const errors = [];
        try { Live.camStream = await window.SCMedia.getCamera("");
          camVideo.srcObject = Live.camStream; await camVideo.play();
        } catch (e) { errors.push(window.SCMedia.explain(e, "camera")); }
        try { await attachMic("mic"); } catch (e) { errors.push(window.SCMedia.explain(e, "mic")); }
        status.textContent = errors.length ? errors.join(" ") : "الكاميرا والمايك شغالين.";
      }),
      mkBtn("🖥️ شارك شاشة/لعبة/نافذة", async () => {
        window.SCMedia.stop(Live.screenStream);
        Live.screenStream = await window.SCMedia.getDisplay(window.api, "");
        screenVideo.srcObject = Live.screenStream; await screenVideo.play();
        const hasGameAudio = attachStreamAudio("game", Live.screenStream);
        S.live.scene = "game"; await save("live", S.live);
        status.textContent = hasGameAudio
          ? "مشاركة الشاشة/اللعبة شغالة وصوتها في قناة «اللعبة» بالميكسر."
          : "مشاركة الشاشة شغالة من غير صوت — فعّل مشاركة الصوت من نافذة الاختيار.";
      }),
      mkBtn("👥 ضيف محلي (كاميرا تانية)", async () => {
        const devices = (await window.SCMedia.listDevices()).cameras;
        const other = devices[1] || devices[0];
        window.SCMedia.stop(Live.guestStream);
        Live.guestStream = await window.SCMedia.getCamera(other ? other.deviceId : "");
        guestVideo.srcObject = Live.guestStream; await guestVideo.play();
        status.textContent = devices.length > 1 ? "الضيف المحلي شغال." : "كاميرا واحدة بس متاحة، ظهرت كضيف.";
      }),
      mkBtn("🔊 صوت النظام", async () => {
        const stream = await window.SCMedia.getDisplay(window.api, "");
        const ok = attachStreamAudio("system", stream);
        stream.getVideoTracks().forEach((t) => t.stop());
        status.textContent = ok
          ? "صوت النظام شغال في قناته المستقلة بالميكسر."
          : "ما وصلش صوت نظام — اختار مشاركة صوت الشاشة/النظام من النافذة.";
      }),
      mkBtn("⏹️ وقّف المصادر", async () => {
        for (const s of [Live.camStream, Live.screenStream, Live.guestStream])
          if (s) s.getTracks().forEach((t) => t.stop());
        status.textContent = "المصادر وقفت.";
      }),
    );
    mainCol.appendChild(srcRow);

    const sceneRow = el("div", "bb-row");
    sceneRow.appendChild(el("label", "", "المشهد:"));
    const sceneSel = el("select");
    for (const [v, label] of [["camera", "كاميرا"], ["screen", "شاشة"], ["game", "لعبة"],
      ["both", "شاشة + كاميرا صغيرة"], ["guest", "مقدم + ضيف"]]) {
      const o = el("option", "", label); o.value = v; o.selected = S.live.scene === v; sceneSel.appendChild(o);
    }
    sceneSel.addEventListener("change", async () => { S.live.scene = sceneSel.value; await save("live", S.live); });
    const greenLab = el("label", "bb-check");
    const green = el("input"); green.type = "checkbox"; green.checked = Boolean(S.live.greenScreen);
    green.addEventListener("change", async () => { S.live.greenScreen = green.checked; await save("live", S.live); });
    greenLab.append(green, document.createTextNode(" شاشة خضراء ذكية"));
    const titleInput = el("input"); titleInput.placeholder = "عنوان البث على الشاشة"; titleInput.value = S.live.title || "";
    titleInput.addEventListener("change", async () => { S.live.title = titleInput.value; await save("live", S.live); });
    sceneRow.append(sceneSel, greenLab, titleInput);
    mainCol.appendChild(sceneRow);

    /* الترجمة الفورية + المؤثرات والتصويت */
    const capCard = el("div", "bb-card");
    capCard.appendChild(el("h3", "", "💬 ترجمة فورية ومؤثرات وتصويت على الشاشة"));
    const capRow = el("div", "bb-row");
    const capBtn = el("button", "", "شغّل الترجمة الفورية");
    const transLab = el("label", "bb-check");
    const trans = el("input"); trans.type = "checkbox"; trans.checked = Boolean(S.live.translate);
    trans.addEventListener("change", async () => { S.live.translate = trans.checked; await save("live", S.live); });
    transLab.append(trans, document.createTextNode(" ترجمة إنجليزية مبسطة (تجريبية)"));
    capBtn.addEventListener("click", () => {
      if (Live.captionRec) { Live.captionRec.stop(); Live.captionRec = null; capBtn.textContent = "شغّل الترجمة الفورية"; caption.textContent = ""; return; }
      Live.captionRec = listen((t) => {
        caption.textContent = trans.checked ? t + "  ·  [EN: " + t.split(" ").length + " words]" : t;
      }, (m) => { status.textContent = m; });
      if (Live.captionRec) capBtn.textContent = "وقّف الترجمة";
    });
    capRow.append(capBtn, transLab);
    const pollRow = el("div", "bb-row");
    const pollQ = el("input"); pollQ.placeholder = "سؤال التصويت"; pollQ.value = (S.live.poll || {}).question || "";
    const pollOpts = el("input"); pollOpts.placeholder = "الاختيارات مفصولة بـ /"; pollOpts.value = ((S.live.poll || {}).options || []).join(" / ");
    const pollBtn = el("button", "", "اعرض التصويت");
    pollBtn.addEventListener("click", async () => {
      S.live.poll = { question: pollQ.value, options: pollOpts.value.split("/").map((x) => x.trim()).filter(Boolean) };
      await save("live", S.live);
      overlayBox.textContent = "🗳️ " + S.live.poll.question + " — " + S.live.poll.options.join("  |  ");
    });
    const fxBtn = el("button", "", "✨ مؤثر بصري");
    fxBtn.addEventListener("click", () => {
      stage.classList.remove("bb-sparkle"); void stage.offsetWidth; stage.classList.add("bb-sparkle");
      soundFx("cheer");
    });
    pollRow.append(pollQ, pollOpts, pollBtn, fxBtn);
    capCard.append(capRow, pollRow);
    wrap.appendChild(capCard);

    /* الميكسر بشكل كارت صوت البث (LIVE SOUND CARD) زي الجهاز:
       بكرات معدنية دوّارة + شاشة LED + أزرار مؤثرات ملوّنة + باور أحمر،
       وكل بكرة وزر مربوطين بوظيفة صوت حقيقية. القنوات الكاملة
       (فيدرز/EQ/بان/كتم/عزل/بريستات/ملف موسيقى) في قسم «القنوات» تحت. */
    const mixerCard = el("div", "bb-card bb-console bb-soundcard");
    for (const ch of S.mixer.channels) ch.eq = ch.eq || { bass: 0, mid: 0, treble: 0 };
    const micCh = S.mixer.channels.find((c) => c.id === "mic");
    const musicCh = S.mixer.channels.find((c) => c.id === "music");
    if (S.mixer.power === undefined) S.mixer.power = true;
    if (S.mixer.monitor === undefined) S.mixer.monitor = 0.9;
    if (S.mixer.reverbAmount === undefined) S.mixer.reverbAmount = 0.4;
    if (S.mixer.mode === undefined) S.mixer.mode = "";
    const saveMixerSoon = (() => { let t; return () => { clearTimeout(t); t = setTimeout(() => save("mixer", S.mixer), 250); }; })();
    const faceSync = [];
    const syncFace = () => faceSync.forEach((f) => f());
    let syncStrips = () => {};
    const pct = (v) => Math.round(v * 100) + "%";
    const db = (v) => (v > 0 ? "+" : "") + Math.round(v) + "dB";

    /* بكرة دوّارة زي الجهاز: سحب رأسي/عجلة فأرة/أسهم كيبورد، والقيمة ظاهرة */
    function rotaryKnob(opts) {
      const wrapK = el("div", "bb-rknob" + (opts.big ? " big" : ""));
      const lab = el("div", "bb-rknob-label");
      lab.append(document.createTextNode(opts.label + " "));
      if (opts.tag) lab.appendChild(el("small", "", opts.tag));
      const dial = el("div", "bb-dial" + (opts.rgb ? " rgb" : ""));
      dial.tabIndex = 0;
      dial.setAttribute("role", "slider");
      dial.setAttribute("aria-label", opts.label);
      dial.setAttribute("aria-valuemin", opts.min);
      dial.setAttribute("aria-valuemax", opts.max);
      dial.title = "اسحب لفوق/لتحت أو استخدم الأسهم — ودوس مرتين للرجوع للافتراضي";
      const pointer = el("span", "bb-dial-pointer");
      dial.appendChild(pointer);
      const val = el("span", "bb-rknob-val");
      const paint = () => {
        const v = opts.get(), frac = (v - opts.min) / (opts.max - opts.min);
        pointer.style.transform = "rotate(" + (-135 + frac * 270) + "deg)";
        val.textContent = opts.format(v);
        dial.setAttribute("aria-valuenow", Math.round(v * 100) / 100);
        dial.setAttribute("aria-valuetext", opts.format(v));
      };
      const commit = (v) => {
        v = Math.min(opts.max, Math.max(opts.min, Math.round(v / opts.step) * opts.step));
        opts.set(v); paint(); applyMixer(); saveMixerSoon(); syncStrips();
      };
      dial.addEventListener("pointerdown", (e) => {
        e.preventDefault(); dial.focus();
        const y0 = e.clientY, v0 = opts.get(), range = opts.max - opts.min;
        const move = (ev) => commit(v0 + (y0 - ev.clientY) / 140 * range);
        const up = () => {
          window.removeEventListener("pointermove", move);
          window.removeEventListener("pointerup", up);
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", up);
      });
      dial.addEventListener("wheel", (e) => {
        e.preventDefault();
        commit(opts.get() + (e.deltaY < 0 ? 1 : -1) * opts.step * 2);
      }, { passive: false });
      dial.addEventListener("keydown", (e) => {
        if (e.key === "ArrowUp" || e.key === "ArrowRight") commit(opts.get() + opts.step);
        else if (e.key === "ArrowDown" || e.key === "ArrowLeft") commit(opts.get() - opts.step);
        else if (e.key === "PageUp") commit(opts.get() + opts.step * 5);
        else if (e.key === "PageDown") commit(opts.get() - opts.step * 5);
        else if (e.key === "Home") commit(opts.min);
        else if (e.key === "End") commit(opts.max);
        else return;
        e.preventDefault();
      });
      dial.addEventListener("dblclick", () => commit(opts.reset));
      wrapK.append(lab, dial, val);
      paint();
      faceSync.push(paint);
      return wrapK;
    }

    const face = el("div", "bb-sc-face");
    /* الصف العلوي: تريبل/ميد/بيز (EQ المايك) + المرافقة + السماع */
    const topRow = el("div", "bb-sc-top");
    topRow.append(
      rotaryKnob({ label: "تريبل", tag: "Treble", min: -12, max: 12, step: 1, reset: 0,
        get: () => micCh.eq.treble, set: (v) => { micCh.eq.treble = v; }, format: db }),
      rotaryKnob({ label: "ميد", tag: "Mid", min: -12, max: 12, step: 1, reset: 0,
        get: () => micCh.eq.mid, set: (v) => { micCh.eq.mid = v; }, format: db }),
      rotaryKnob({ label: "بيز", tag: "Bass", min: -12, max: 12, step: 1, reset: 0,
        get: () => micCh.eq.bass, set: (v) => { micCh.eq.bass = v; }, format: db }),
      rotaryKnob({ label: "المرافقة", tag: "Accompany", min: 0, max: 1.5, step: 0.01, reset: 0.4,
        get: () => musicCh.gain, set: (v) => { musicCh.gain = v; }, format: pct }),
      rotaryKnob({ label: "السماع", tag: "Monitor", min: 0, max: 1.5, step: 0.01, reset: 0.9,
        get: () => Number(S.mixer.monitor ?? 0.9), set: (v) => { S.mixer.monitor = v; }, format: pct }),
      rotaryKnob({ label: "كمية التأثير", tag: "Echo/Reverb", min: 0, max: 1, step: 0.05, reset: 0.35,
        get: () => Number(S.mixer.echoAmount ?? 0.35),
        set: (v) => { S.mixer.echoAmount = v; S.mixer.reverbAmount = v; }, format: pct }),
    );
    face.appendChild(topRow);

    /* الصف الأوسط: بكرة المايك الكبيرة بحلقة RGB + BT | شاشة LED | باور + ماستر */
    const midRow = el("div", "bb-sc-mid");
    const leftCol = el("div", "bb-sc-side");
    leftCol.appendChild(rotaryKnob({ label: "المايك", tag: "MIC", big: true, rgb: true,
      min: 0, max: 1.5, step: 0.01, reset: 0.9,
      get: () => micCh.gain, set: (v) => { micCh.gain = v; }, format: pct }));
    const btBtn = el("button", "bb-sc-bt", "BT");
    btBtn.title = "اختيار مخرج الصوت: سماعة بلوتوث أو أي مخرج تاني";
    btBtn.setAttribute("aria-label", "اختيار مخرج الصوت بلوتوث");
    btBtn.addEventListener("click", async () => {
      try {
        audioCtx();
        if (navigator.mediaDevices && navigator.mediaDevices.selectAudioOutput &&
            Live.ctx.setSinkId) {
          const dev = await navigator.mediaDevices.selectAudioOutput();
          await Live.ctx.setSinkId(dev.deviceId);
          status.textContent = "مخرج الصوت بقى: " + (dev.label || "الجهاز المختار") + " 🎧";
        } else {
          status.textContent = "اختيار مخرج صوت (بلوتوث/سماعة) من جوه التطبيق غير مدعوم على الجهاز ده — اختاره من إعدادات صوت النظام وهيشتغل هنا على طول.";
        }
      } catch (e) { status.textContent = "ما اخترتش مخرج صوت."; }
    });
    leftCol.append(btBtn, el("span", "bb-sc-bt-label", "مخرج الصوت"));
    midRow.appendChild(leftCol);

    const ledBox = el("div", "bb-sc-led");
    ledBox.appendChild(el("div", "bb-sc-led-title", "LIVE SOUND CARD · مستويات الصوت"));
    const ledCols = el("div", "bb-sc-led-cols");
    const ledMeters = {};
    for (const [key, label, tag] of [["mic", "المايك", "MIC"], ["guest", "الضيف", "GUEST"],
      ["music", "المرافقة", "ACCOMPANY"], ["monitor", "السماع", "MONITOR"],
      ["record", "التسجيل", "RECORD"], ["fx", "المؤثرات", "FX"]]) {
      const col = el("div", "bb-sc-led-col");
      const bars = el("div", "bb-sc-led-bars");
      for (let i = 0; i < 10; i++) bars.appendChild(el("span", i > 7 ? "hot" : i > 5 ? "warn" : ""));
      col.append(bars, el("span", "bb-sc-led-name", label), el("small", "", tag));
      ledMeters[key] = bars;
      ledCols.appendChild(col);
    }
    const ledHint = el("div", "bb-sc-led-hint", "شغّل المايك أو الموسيقى عشان المستويات تتحرك");
    ledBox.append(ledCols, ledHint);
    midRow.appendChild(ledBox);

    const rightCol = el("div", "bb-sc-side");
    const powerBtn = el("button", "bb-sc-power");
    powerBtn.innerHTML = '<svg viewBox="0 0 24 24" width="30" height="30" fill="none" ' +
      'stroke="currentColor" stroke-width="2.4" stroke-linecap="round">' +
      '<path d="M12 3v8"/><path d="M6.3 6.5a8 8 0 1 0 11.4 0"/></svg>';
    powerBtn.title = "باور الميكسر: تشغيل/إيقاف خروج الصوت كله";
    powerBtn.setAttribute("aria-label", "باور الميكسر");
    const paintPower = () => {
      const on = S.mixer.power !== false;
      powerBtn.classList.toggle("on", on);
      powerBtn.setAttribute("aria-pressed", String(on));
      mixerCard.classList.toggle("sc-off", !on);
    };
    powerBtn.addEventListener("click", async () => {
      S.mixer.power = !(S.mixer.power !== false);
      paintPower(); applyMixer();
      await save("mixer", S.mixer);
      status.textContent = S.mixer.power
        ? "الميكسر اشتغل 🔊"
        : "الميكسر مطفي: خروج الصوت واقف (سماع وتسجيل) لحد ما تشغّل الباور.";
    });
    faceSync.push(paintPower);
    rightCol.append(powerBtn, el("span", "bb-sc-bt-label", "الباور"));
    rightCol.appendChild(rotaryKnob({ label: "الماستر", tag: "Master", min: 0, max: 1.5,
      step: 0.01, reset: 0.9, get: () => Number(S.mixer.master ?? 0.9),
      set: (v) => { S.mixer.master = v; }, format: pct }));
    midRow.appendChild(rightCol);
    face.appendChild(midRow);

    /* أزرار المؤثرات الملوّنة زي الجهاز — كلها شغالة فعليًا */
    const btnGrid = el("div", "bb-sc-buttons");
    function scButton(label, tag, color, onClick, isActive) {
      const b = el("button", "bb-sc-btn " + color);
      b.append(el("span", "", label), el("small", "", tag));
      b.addEventListener("click", onClick);
      if (isActive) {
        const paint = () => {
          const a = Boolean(isActive());
          b.classList.toggle("active", a);
          b.setAttribute("aria-pressed", String(a));
        };
        faceSync.push(paint); paint();
      }
      btnGrid.appendChild(b);
      return b;
    }
    const afterFxChange = async (msg) => {
      const live = rewireMicFx();
      applyMixer(); syncFace(); syncStrips();
      await save("mixer", S.mixer);
      status.textContent = msg + (live ? " — اتطبق فورًا على المايك الشغال." : " — هيتطبق لما تشغّل المايك.");
    };
    /* أوضاع الجهاز: بريستات EQ + تأثير حقيقية على قناة المايك */
    const MODES = {
      primal: { label: "الصوت الأصلي", tag: "Primal Sound", color: "white",
        apply() { micCh.eq = { bass: 0, mid: 0, treble: 0 };
          S.mixer.effect = "none"; S.mixer.voiceChanger = "none"; } },
      pop: { label: "بوب", tag: "POP", color: "green",
        apply() { micCh.eq = { bass: 2, mid: 2, treble: 4 };
          S.mixer.effect = "reverb"; S.mixer.reverbAmount = 0.3; S.mixer.voiceChanger = "none"; } },
      mc: { label: "مذيع", tag: "MC", color: "red",
        apply() { micCh.eq = { bass: 1, mid: 4, treble: 3 };
          S.mixer.effect = "echo"; S.mixer.echoAmount = 0.18; S.mixer.voiceChanger = "none"; } },
      ktv: { label: "كاريوكي", tag: "KTV", color: "orange",
        apply() { micCh.eq = { bass: 3, mid: 0, treble: 3 };
          S.mixer.effect = "reverb"; S.mixer.reverbAmount = 0.7;
          S.mixer.voiceChanger = "none"; musicCh.gain = 0.7; } },
    };
    for (const [id, mode] of Object.entries(MODES)) {
      scButton(mode.label, mode.tag, mode.color, async () => {
        if (S.mixer.mode === id) { S.mixer.mode = ""; }
        else { S.mixer.mode = id; mode.apply(); }
        await afterFxChange("وضع «" + mode.label + "» " +
          (S.mixer.mode === id ? "اشتغل" : "اتلغى"));
      }, () => S.mixer.mode === id);
    }
    scButton("إزالة ضوضاء", "Denoise", "green", async () => {
      S.mixer.noiseRemoval = !(S.mixer.noiseRemoval !== false);
      syncFace(); syncStrips();
      await save("mixer", S.mixer);
      status.textContent = S.mixer.noiseRemoval
        ? "إزالة الضوضاء مفعّلة: بوابة ضوضاء شغالة دلوقتي، وتنقية المايك عند إعادة تشغيله."
        : "إزالة الضوضاء متوقفة.";
    }, () => S.mixer.noiseRemoval !== false);
    scButton("خفض الموسيقى", "Ducking", "blue", async () => {
      S.mixer.ducking = !S.mixer.ducking;
      syncFace();
      await save("mixer", S.mixer);
      status.textContent = S.mixer.ducking
        ? "خفض الموسيقى عند الكلام شغال: الموسيقى هتوطى لوحدها وانت بتتكلم (محتاج مايك شغال)."
        : "خفض الموسيقى عند الكلام اتوقف.";
    }, () => S.mixer.ducking);
    const toggleEffect = (fx, label) => async () => {
      S.mixer.effect = S.mixer.effect === fx ? "none" : fx;
      S.mixer.mode = "";
      await afterFxChange("تأثير «" + label + "» " +
        (S.mixer.effect === fx ? "اشتغل" : "اتوقف"));
    };
    scButton("صدى", "Echo", "blue", toggleEffect("echo", "صدى"),
      () => S.mixer.effect === "echo");
    scButton("قاعة", "Reverb", "green", toggleEffect("reverb", "قاعة"),
      () => S.mixer.effect === "reverb");
    const toggleVoice = (vc, label) => async () => {
      S.mixer.voiceChanger = S.mixer.voiceChanger === vc ? "none" : vc;
      S.mixer.mode = "";
      await afterFxChange("تغيير الصوت «" + label + "» " +
        (S.mixer.voiceChanger === vc ? "اشتغل" : "اتوقف"));
    };
    scButton("صوت عميق", "Deep Voice", "purple", toggleVoice("deep", "عميق"),
      () => S.mixer.voiceChanger === "deep");
    scButton("صوت رفيع", "Chipmunk", "purple", toggleVoice("chipmunk", "رفيع"),
      () => S.mixer.voiceChanger === "chipmunk");
    scButton("روبوت", "Robot", "red", toggleEffect("robot", "روبوت"),
      () => S.mixer.effect === "robot");
    scButton("راديو", "Radio", "orange", toggleEffect("radio", "راديو"),
      () => S.mixer.effect === "radio");
    /* ساوندبورد: أصوات مولّدة فعليًا في قناة المؤثرات */
    for (const [kind, label, tag, color] of [
      ["laughter", "ضحك", "Laughter", "green"],
      ["cheer", "هتاف", "Cheer", "green"],
      ["applause", "تصفيق", "Applause", "orange"],
      ["ding", "تنبيه", "Ding", "blue"],
      ["pop", "فرقعة", "Pop FX", "orange"],
      ["gunshot", "طلقة", "Gunshot", "red"],
    ]) {
      scButton(label, tag, color, () => {
        if (S.mixer.power === false) {
          status.textContent = "الميكسر مطفي — شغّل الباور الأول.";
          return;
        }
        soundFx(kind);
      });
    }
    face.appendChild(btnGrid);
    mixerCard.appendChild(face);

    /* القنوات الكاملة والبريستات — من غير ما نخسر أي وظيفة */
    const channelsBox = el("details", "bb-sc-channels");
    channelsBox.appendChild(el("summary", "", "🎚️ القنوات والبريستات وملف الموسيقى"));
    const presetRow = el("div", "bb-presets");
    presetRow.appendChild(el("span", "bb-console-label", "بريست:"));
    const presetBtns = {};
    for (const [pid, preset] of Object.entries(S.mixerPresets || {})) {
      const b = el("button", "bb-preset", preset.name);
      presetBtns[pid] = b;
      b.addEventListener("click", async () => {
        for (const ch of S.mixer.channels)
          if (preset.gains[ch.id] !== undefined) ch.gain = preset.gains[ch.id];
        S.mixer.effect = preset.effect; S.mixer.preset = pid; S.mixer.mode = "";
        rewireMicFx(); applyMixer(); syncFace(); syncStrips();
        await save("mixer", S.mixer);
        status.textContent = "بريست «" + preset.name + "» اتطبق.";
      });
      presetRow.appendChild(b);
    }
    faceSync.push(() => {
      for (const [pid, b] of Object.entries(presetBtns))
        b.classList.toggle("active", S.mixer.preset === pid);
    });
    channelsBox.appendChild(presetRow);
    const strips = el("div", "bb-strips");
    const meters = {};
    const stripRefs = {};
    const knob = (label, value, min, max, step, onInput) => {
      const wrapK = el("label", "bb-knob");
      wrapK.appendChild(el("span", "", label));
      const r = el("input"); r.type = "range"; r.min = min; r.max = max; r.step = step; r.value = value;
      r.addEventListener("input", () => onInput(Number(r.value)));
      wrapK.appendChild(r);
      wrapK._input = r;
      return wrapK;
    };
    for (const ch of S.mixer.channels) {
      const strip = el("div", "bb-strip");
      strip.appendChild(el("div", "bb-strip-name", ch.name));
      const vu = el("div", "bb-vu");
      for (let i = 0; i < 12; i++) vu.appendChild(el("span", i > 9 ? "hot" : i > 7 ? "warn" : ""));
      meters[ch.id] = vu;
      strip.appendChild(vu);
      const eqKnobs = {
        treble: knob("تريبل", ch.eq.treble, -12, 12, 1, (v) => { ch.eq.treble = v; applyMixer(); saveMixerSoon(); syncFace(); }),
        mid: knob("ميد", ch.eq.mid, -12, 12, 1, (v) => { ch.eq.mid = v; applyMixer(); saveMixerSoon(); syncFace(); }),
        bass: knob("بيز", ch.eq.bass, -12, 12, 1, (v) => { ch.eq.bass = v; applyMixer(); saveMixerSoon(); syncFace(); }),
        pan: knob("بان", ch.pan || 0, -1, 1, 0.05, (v) => { ch.pan = v; applyMixer(); saveMixerSoon(); }),
      };
      strip.append(eqKnobs.treble, eqKnobs.mid, eqKnobs.bass, eqKnobs.pan);
      const faderWrap = el("div", "bb-fader-wrap");
      const fader = el("input", "bb-fader"); fader.type = "range";
      fader.min = "0"; fader.max = "1.5"; fader.step = "0.01"; fader.value = ch.gain;
      fader.setAttribute("aria-label", "مستوى " + ch.name);
      const gainVal = el("span", "bb-gain-val", Math.round(ch.gain * 100) + "%");
      fader.addEventListener("input", () => {
        ch.gain = Number(fader.value); gainVal.textContent = Math.round(ch.gain * 100) + "%";
        applyMixer(); saveMixerSoon(); syncFace();
      });
      faderWrap.append(fader, gainVal);
      strip.appendChild(faderWrap);
      const btnRow = el("div", "bb-strip-btns");
      const mute = el("button", "bb-ms mute" + (ch.muted ? " active" : ""), "M");
      mute.title = "كتم";
      mute.addEventListener("click", async () => { ch.muted = !ch.muted; mute.classList.toggle("active", ch.muted); applyMixer(); await save("mixer", S.mixer); });
      const solo = el("button", "bb-ms solo" + (ch.solo ? " active" : ""), "S");
      solo.title = "عزل (Solo)";
      solo.addEventListener("click", async () => { ch.solo = !ch.solo; solo.classList.toggle("active", ch.solo); applyMixer(); await save("mixer", S.mixer); });
      btnRow.append(mute, solo);
      strip.appendChild(btnRow);
      strips.appendChild(strip);
      stripRefs[ch.id] = { fader, gainVal, eqKnobs };
    }
    /* قناة الماستر */
    const masterStrip = el("div", "bb-strip bb-master");
    masterStrip.appendChild(el("div", "bb-strip-name", "الماستر"));
    const masterVu = el("div", "bb-vu");
    for (let i = 0; i < 12; i++) masterVu.appendChild(el("span", i > 9 ? "hot" : i > 7 ? "warn" : ""));
    meters.master = masterVu;
    masterStrip.appendChild(masterVu);
    const masterWrap = el("div", "bb-fader-wrap");
    const masterFader = el("input", "bb-fader"); masterFader.type = "range";
    masterFader.min = "0"; masterFader.max = "1.5"; masterFader.step = "0.01";
    masterFader.value = S.mixer.master ?? 0.9;
    const masterVal = el("span", "bb-gain-val", Math.round((S.mixer.master ?? 0.9) * 100) + "%");
    masterFader.addEventListener("input", () => {
      S.mixer.master = Number(masterFader.value);
      masterVal.textContent = Math.round(S.mixer.master * 100) + "%";
      applyMixer(); saveMixerSoon(); syncFace();
    });
    masterWrap.append(masterFader, masterVal);
    masterStrip.appendChild(masterWrap);
    strips.appendChild(masterStrip);
    channelsBox.appendChild(strips);

    const fxRow = el("div", "bb-row bb-console-fx");
    fxRow.appendChild(el("label", "", "تأثير الصوت:"));
    const fxSel = el("select");
    for (const [v, label] of [["none", "بدون"], ["echo", "صدى"], ["reverb", "قاعة"], ["robot", "روبوت"], ["radio", "راديو"]]) {
      const o = el("option", "", label); o.value = v; o.selected = S.mixer.effect === v; fxSel.appendChild(o);
    }
    fxSel.addEventListener("change", async () => {
      S.mixer.effect = fxSel.value; S.mixer.mode = "";
      await afterFxChange("تأثير الصوت اتغيّر");
    });
    fxRow.appendChild(el("label", "", "تغيير الصوت:"));
    const vcSel = el("select");
    for (const [v, label] of [["none", "طبيعي"], ["deep", "عميق"], ["chipmunk", "رفيع"], ["robot", "روبوت"]]) {
      const o = el("option", "", label); o.value = v; o.selected = S.mixer.voiceChanger === v; vcSel.appendChild(o);
    }
    vcSel.addEventListener("change", async () => {
      S.mixer.voiceChanger = vcSel.value; S.mixer.mode = "";
      await afterFxChange("تغيير الصوت اتغيّر");
    });
    const musicFile = el("input"); musicFile.type = "file"; musicFile.accept = "audio/*";
    musicFile.addEventListener("change", async () => {
      const file = musicFile.files[0]; if (!file) return;
      const ctx = audioCtx();
      if (!Live.musicEl) {
        Live.musicEl = new Audio(); Live.musicEl.loop = true;
        const src = ctx.createMediaElementSource(Live.musicEl);
        src.connect(channelNode("music").input);
      }
      Live.musicEl.src = URL.createObjectURL(file);
      await Live.musicEl.play();
      status.textContent = "الموسيقى شغالة في قناة المرافقة.";
    });
    const noiseLab = el("label", "bb-check");
    const noiseChk = el("input"); noiseChk.type = "checkbox";
    noiseChk.checked = S.mixer.noiseRemoval !== false;
    noiseChk.addEventListener("change", async () => {
      S.mixer.noiseRemoval = noiseChk.checked; syncFace();
      await save("mixer", S.mixer);
      status.textContent = noiseChk.checked
        ? "إزالة الضوضاء مفعّلة (بوابة ضوضاء + تنقية مايك عند إعادة تشغيله)."
        : "إزالة الضوضاء متوقفة.";
    });
    noiseLab.append(noiseChk, document.createTextNode(" إزالة الضوضاء"));
    const echoLab = el("label", "bb-check", "كمية Echo:");
    const echoRange = el("input"); echoRange.type = "range";
    echoRange.min = "0"; echoRange.max = "1"; echoRange.step = "0.05";
    echoRange.value = S.mixer.echoAmount ?? 0.35;
    echoRange.addEventListener("input", () => {
      S.mixer.echoAmount = Number(echoRange.value);
      if (S.mixer.effect !== "echo") { S.mixer.effect = "echo"; S.mixer.mode = ""; rewireMicFx(); }
      applyMixer(); syncFace(); saveMixerSoon();
      status.textContent = "Echo " + Math.round(S.mixer.echoAmount * 100) + "%";
    });
    echoLab.appendChild(echoRange);
    fxRow.append(fxSel, vcSel, noiseLab, echoLab, el("label", "", "ملف موسيقى:"), musicFile);
    channelsBox.appendChild(fxRow);
    mixerCard.appendChild(channelsBox);
    const analysis = el("p", "hint", "تحليل الصوت: شغّل المايك وهنراقب المستوى والضوضاء.");
    mixerCard.appendChild(analysis);
    /* مزامنة قسم القنوات مع بكرات وأزرار وجه كارت الصوت */
    syncStrips = () => {
      for (const ch of S.mixer.channels) {
        const refs = stripRefs[ch.id];
        if (!refs) continue;
        refs.fader.value = ch.gain;
        refs.gainVal.textContent = Math.round(ch.gain * 100) + "%";
        refs.eqKnobs.treble._input.value = ch.eq.treble;
        refs.eqKnobs.mid._input.value = ch.eq.mid;
        refs.eqKnobs.bass._input.value = ch.eq.bass;
      }
      masterFader.value = S.mixer.master ?? 0.9;
      masterVal.textContent = Math.round((S.mixer.master ?? 0.9) * 100) + "%";
      fxSel.value = S.mixer.effect;
      vcSel.value = S.mixer.voiceChanger;
      noiseChk.checked = S.mixer.noiseRemoval !== false;
      echoRange.value = S.mixer.echoAmount ?? 0.35;
    };
    syncFace();
    /* الميكسر شاشة منبثقة عائمة داخل الاستوديو: سحب وتكبير وتصغير وإغلاق */
    const mixerPopup = el("div", "bb-mixer-popup");
    mixerPopup.setAttribute("role", "dialog");
    mixerPopup.setAttribute("aria-label", "ميكسر كارت صوت البث");
    const popupHead = el("div", "bb-mixer-popup-head");
    popupHead.appendChild(el("strong", "", "🎚️ كارت صوت البث — اسحبني من هنا"));
    const popupBtns = el("div", "bb-mixer-popup-btns");
    const minBtn = el("button", "", "—"); minBtn.title = "تصغير";
    const closeBtn = el("button", "", "✕"); closeBtn.title = "إغلاق";
    popupBtns.append(minBtn, closeBtn);
    popupHead.appendChild(popupBtns);
    const popupBody = el("div", "bb-mixer-popup-body");
    popupBody.appendChild(mixerCard);
    mixerPopup.append(popupHead, popupBody);
    mainCol.appendChild(mixerPopup);
    const setMixerOpen = (open) => {
      mixerPopup.classList.toggle("open", open);
      mixerToggle.classList.toggle("active", open);
      mixerToggle.textContent = open ? "🎚️ اقفل الميكسر" : "🎚️ الميكسر";
    };
    setMixerOpen(true);
    mixerToggle.addEventListener("click", () =>
      setMixerOpen(!mixerPopup.classList.contains("open")));
    closeBtn.addEventListener("click", () => setMixerOpen(false));
    minBtn.addEventListener("click", () => {
      const min = mixerPopup.classList.toggle("minimized");
      minBtn.textContent = min ? "▢" : "—";
      minBtn.title = min ? "تكبير" : "تصغير";
    });
    popupHead.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button")) return;
      const rect = mixerPopup.getBoundingClientRect();
      const parent = mainCol.getBoundingClientRect();
      const dx = e.clientX - rect.left, dy = e.clientY - rect.top;
      mixerPopup.style.width = rect.width + "px";
      const move = (ev) => {
        const x = Math.min(Math.max(ev.clientX - parent.left - dx, -rect.width + 90),
          parent.width - 90);
        const y = Math.max(ev.clientY - parent.top - dy, 0);
        mixerPopup.style.insetInlineStart = "auto";
        mixerPopup.style.left = x + "px";
        mixerPopup.style.top = y + "px";
      };
      const up = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    });
    const paintVu = (vu, level) => {
      const lit = Math.round(Math.min(1, level) * 12);
      [...vu.children].forEach((seg, i) => seg.classList.toggle("on", i < lit));
    };
    const paintLed = (bars, level) => {
      const lit = Math.round(Math.min(1, level) * 10);
      [...bars.children].forEach((seg, i) => seg.classList.toggle("on", i < lit));
    };
    const meterTimer = setInterval(() => {
      if (!document.body.contains(panel)) { clearInterval(meterTimer); return; }
      const powerOn = S.mixer.power !== false;
      const levels = {};
      for (const ch of S.mixer.channels) {
        const node = Live.channels[ch.id];
        levels[ch.id] = node && powerOn ? levelOf(node.analyser).rms : 0;
        if (meters[ch.id]) paintVu(meters[ch.id], levels[ch.id] * 2.2);
      }
      const micNode = Live.channels.mic;
      const micLevel = micNode ? levelOf(micNode.analyser).rms : 0;
      if (micNode && S.mixer.noiseRemoval !== false) {
        const anySolo = S.mixer.channels.some((c) => c.solo);
        const base = (micCh.muted || (anySolo && !micCh.solo)) ? 0 : Number(micCh.gain);
        micNode.gain.gain.value = micLevel < 0.012 ? base * 0.15 : base;
      }
      /* Ducking: الموسيقى المرافقة توطى لوحدها وانت بتتكلم في المايك */
      const musicNode = Live.channels.music;
      if (musicNode && Live.ctx) {
        const anySolo = S.mixer.channels.some((c) => c.solo);
        const base = (musicCh.muted || (anySolo && !musicCh.solo)) ? 0 : Number(musicCh.gain);
        const target = S.mixer.ducking && micLevel > 0.03 ? base * 0.25 : base;
        musicNode.gain.gain.setTargetAtTime(target, Live.ctx.currentTime, 0.08);
      }
      let masterRms = 0;
      if (Live.analyser && powerOn) {
        const { rms, peak } = levelOf(Live.analyser);
        masterRms = rms;
        paintVu(meters.master, rms * 2.2);
        analysis.textContent = "تحليل الصوت: المستوى " + Math.round(rms * 100) + "% · الذروة " + Math.round(peak * 100) + "%" +
          (peak > 0.92 ? " ⚠️ الصوت عالي قوي، قلّل المستوى." : rms > 0 && rms < 0.02 ? " ⚠️ الصوت واطي أو ضوضاء خلفية." : " ✅ المستوى كويس.");
      } else if (!powerOn) {
        paintVu(meters.master, 0);
        analysis.textContent = "الميكسر مطفي — دوس زر الباور الأحمر لتشغيل خروج الصوت.";
      }
      /* شاشة LED زي الجهاز: مستويات حقيقية من محللات القنوات */
      paintLed(ledMeters.mic, (levels.mic || 0) * 2.2);
      paintLed(ledMeters.guest, (levels.guest || 0) * 2.2);
      paintLed(ledMeters.music, (levels.music || 0) * 2.2);
      paintLed(ledMeters.fx, (levels.fx || 0) * 2.2);
      paintLed(ledMeters.record, masterRms * 2.2);
      paintLed(ledMeters.monitor, masterRms * 2.2 * Number(S.mixer.monitor ?? 0.9));
      const hasSource = Boolean(Live.streams.mic || Live.streams.game ||
        Live.streams.system || (Live.musicEl && !Live.musicEl.paused));
      const hint = !powerOn ? "الميكسر مطفي — دوس زر الباور الأحمر"
        : !hasSource ? "شغّل المايك أو الموسيقى عشان المستويات تتحرك"
        : S.mixer.ducking ? "خفض الموسيقى عند الكلام شغال"
        : "المستويات مباشرة من قنوات الميكسر";
      if (ledHint.textContent !== hint) ledHint.textContent = hint;
    }, 200);

    /* التسجيل والمقاطع والضيوف والبث المتعدد */
    const recCard = el("div", "bb-card");
    recCard.appendChild(el("h3", "", "⏺️ تسجيل ومقاطع تلقائية وضيوف وبث متعدد"));
    const recRow = el("div", "bb-row");
    const recBtn = el("button", "primary", "ابدأ التسجيل");
    const clipBtn = el("button", "", "✂️ علّم مقطع (أفضل لحظة)");
    const guestBtn = el("button", "", "🔗 كود دعوة ضيف عن بُعد");
    recBtn.addEventListener("click", async () => {
      if (Live.recorder && Live.recorder.state === "recording") { Live.recorder.stop(); return; }
      audioCtx();
      const stream = canvas.captureStream(30);
      Live.recordDest.stream.getAudioTracks().forEach((t) => stream.addTrack(t));
      Live.chunks = []; Live.startedAt = Date.now();
      Live.recorder = new MediaRecorder(stream);
      Live.recorder.ondataavailable = (e) => e.data.size && Live.chunks.push(e.data);
      Live.recorder.onstop = async () => {
        recBtn.textContent = "ابدأ التسجيل";
        const blob = new Blob(Live.chunks, { type: "video/webm" });
        const file = new File([blob], "live-" + Date.now() + ".webm", { type: "video/webm" });
        if (window.SCImportFiles) {
          const saved = await window.SCImportFiles([file], { source: "live-recording" });
          status.textContent = saved.length ? "التسجيل اتحفظ في الاستوديو الاحترافي." : "التسجيل خلص بس الحفظ فشل.";
        }
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob); a.download = file.name; a.click();
      };
      Live.recorder.start(1000);
      recBtn.textContent = "⏹️ وقّف التسجيل";
      status.textContent = "التسجيل شغال…";
    });
    clipBtn.addEventListener("click", async () => {
      const at = Live.startedAt ? Math.round((Date.now() - Live.startedAt) / 1000) : 0;
      const r = await api.sidecarCall("/big-batch/clip", "POST",
        { title: "أفضل لحظة عند " + at + " ثانية", atSec: Math.max(0, at - 15), durationSec: 30, source: "auto-highlight" });
      status.textContent = r.ok ? "اتعلّم مقطع 30 ثانية حوالين اللحظة دي." : r.message;
      drawClips();
    });
    guestBtn.addEventListener("click", async () => {
      const r = await api.sidecarCall("/big-batch/guest", "POST", { name: "ضيف" });
      status.textContent = r.ok ? ("كود دعوة الضيف: " + r.guest.code + " — " + r.message) : r.message;
    });
    recRow.append(recBtn, clipBtn, guestBtn);
    const clipsBox = el("div", "bb-results");
    const drawClips = () => {
      clipsBox.innerHTML = "";
      for (const c of (S.live.clips || []).slice(0, 8))
        clipsBox.appendChild(el("span", "pill", "✂️ " + c.title));
    };
    recCard.append(recRow, clipsBox);
    drawClips();

    wrap.appendChild(recCard);
    /* منصات البث: كروت كيك/تويتش/يوتيوب وغيرها */
    const streamCard = el("div", "bb-card bb-stream");
    streamCard.appendChild(el("h3", "", "📡 ربط منصات البث — بث متعدد في نفس الوقت"));
    streamCard.appendChild(el("p", "hint",
      "فعّل المنصات اللي هتبث عليها وحط مفتاح البث من كل منصة. المفاتيح بتتحفظ مقنّعة ومش بتظهر بعد الحفظ، " +
      "وزر «بدء البث المباشر» فوق بيبعت فعليًا بـ RTMP لكل المنصات المفعّلة في نفس الوقت."));
    const platGrid = el("div", "bb-plat-grid");
    const savedTarget = (id) => (S.live.targets || []).find((t) => t.platform === id);
    const persistTargets = async () => {
      const r = await save("live", S.live);
      if (!r.ok) status.textContent = r.message;
      return r;
    };
    for (const plat of S.streamPlatforms || []) {
      const saved = savedTarget(plat.id);
      const card = el("div", "bb-plat");
      card.style.setProperty("--plat", plat.color);
      const head = el("div", "bb-plat-head");
      const dot = el("span", "bb-plat-dot");
      const titles = el("div", "bb-plat-titles");
      titles.append(el("strong", "", plat.name), el("span", "", plat.nameEn));
      const badge = el("span", "bb-plat-badge",
        saved && saved.status === "ready-to-connect" ? "🟢 جاهز للربط" : "🟡 محتاج إعداد");
      const toggleLab = el("label", "bb-switch");
      const toggle = el("input"); toggle.type = "checkbox";
      toggle.checked = Boolean(saved && saved.enabled);
      toggle.title = "تفعيل البث المتعدد على " + plat.name;
      toggleLab.append(toggle, el("span", "bb-switch-track"));
      head.append(dot, titles, badge, toggleLab);
      card.appendChild(head);
      const urlIn = el("input", "bb-plat-url"); urlIn.dir = "ltr";
      urlIn.placeholder = "rtmp://…"; urlIn.value = (saved && saved.rtmpUrl) || plat.rtmpUrl || "";
      const keyIn = el("input", "bb-plat-key"); keyIn.dir = "ltr"; keyIn.type = "password";
      keyIn.placeholder = saved && saved.streamKeyMasked
        ? "المفتاح محفوظ " + saved.streamKeyMasked + " — اكتب جديد للتغيير"
        : "مفتاح البث Stream Key";
      card.append(el("label", "bb-plat-label", "خادم RTMP"), urlIn,
        el("label", "bb-plat-label", "مفتاح البث"), keyIn);
      const guide = el("details", "bb-plat-guide");
      guide.appendChild(el("summary", "", "خطوات الربط بالعربي"));
      const ol = el("ol");
      for (const step of plat.steps || []) ol.appendChild(el("li", "", step));
      guide.append(ol, el("p", "hint", plat.keyHint));
      card.appendChild(guide);
      const msg = el("p", "hint bb-plat-msg", "");
      const btnRow = el("div", "bb-row");
      const upsert = () => {
        const rest = (S.live.targets || []).filter((t) => t.platform !== plat.id);
        S.live.targets = rest.concat([{
          id: saved && saved.id, platform: plat.id,
          rtmpUrl: urlIn.value.trim(), streamKey: keyIn.value.trim(),
          enabled: toggle.checked,
        }]);
      };
      const saveBtn = el("button", "primary", "حفظ الربط");
      saveBtn.addEventListener("click", async () => {
        upsert();
        const r = await persistTargets();
        if (r.ok) { keyIn.value = ""; msg.textContent = "اتحفظ. الحالة: " +
          ((savedTarget(plat.id) || {}).status === "ready-to-connect" ? "جاهز للربط بمفتاحك." : "محتاج إعداد (رابط + مفتاح).");
          badge.textContent = (savedTarget(plat.id) || {}).status === "ready-to-connect" ? "🟢 جاهز للربط" : "🟡 محتاج إعداد"; }
        else msg.textContent = r.message;
      });
      const testBtn = el("button", "", "اختبار الاتصال");
      testBtn.addEventListener("click", async () => {
        msg.textContent = "بختبر الوصول لخادم البث…";
        const r = await api.sidecarCall("/big-batch/test-target", "POST",
          { platform: plat.id, rtmpUrl: urlIn.value.trim(), streamKey: keyIn.value.trim() });
        msg.textContent = r.message || (r.ok ? "الخادم بيرد." : "الاختبار فشل.");
        badge.textContent = r.ok ? "🟢 جاهز للربط" : "🟡 محتاج إعداد";
      });
      toggle.addEventListener("change", async () => {
        upsert();
        const r = await persistTargets();
        msg.textContent = r.ok
          ? (toggle.checked ? "مفعّلة في البث المتعدد." : "اتوقفت من البث المتعدد.")
          : r.message;
      });
      btnRow.append(saveBtn, testBtn);
      card.append(btnRow, msg);
      platGrid.appendChild(card);
    }
    streamCard.appendChild(platGrid);
    const cloudRow = el("div", "bb-row");
    const backupBtn = el("button", "", "💾 نسخة احتياطية محلية (تصدير)");
    backupBtn.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(S, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "social-counter-backup.json"; a.click();
    });
    cloudRow.append(backupBtn, el("span", "hint",
      "التسجيل السحابي: محتاج ربط حساب تخزين (setup-required) — النسخ المحلي شغال."));
    streamCard.appendChild(cloudRow);
    wrap.appendChild(streamCard);

    panel.appendChild(wrap);
    applyMixer();
  }

  /* ---------- البودكاست ومكتبة الأصوات والموسيقى ---------- */
  async function renderPodcast(panel) {
    await load();
    panel.innerHTML = "";
    const wrap = el("div", "bb-wrap");
    wrap.appendChild(el("h2", "", "🎧 البودكاست ومكتبة الأصوات والموسيقى"));
    wrap.appendChild(el("p", "hint",
      "سجّل حلقات صوتية بالمايك والميكسر، حدّد نقاط القص، وجهّز كابشن النشر. " +
      "الموسيقى: استورد ملفاتك المرخّصة من الحاسوب — مش بنوزع موسيقى بحقوق غيرك."));
    const card = el("div", "bb-card");
    const title = el("input"); title.placeholder = "عنوان الحلقة";
    const recBtn = el("button", "primary", "⏺️ سجّل حلقة");
    const status = el("p", "hint", "");
    let recorder = null, chunks = [], started = 0;
    recBtn.addEventListener("click", async () => {
      if (recorder && recorder.state === "recording") { recorder.stop(); return; }
      try {
        await attachMic("mic");
        audioCtx();
        chunks = []; started = Date.now();
        recorder = new MediaRecorder(Live.recordDest.stream);
        recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
        recorder.onstop = async () => {
          recBtn.textContent = "⏺️ سجّل حلقة";
          const blob = new Blob(chunks, { type: "audio/webm" });
          const file = new File([blob], "podcast-" + Date.now() + ".webm", { type: "audio/webm" });
          let fileId = "";
          if (window.SCImportFiles) {
            const saved = await window.SCImportFiles([file], { source: "podcast" });
            if (saved.length) fileId = saved[0].id || "";
          }
          const r = await api.sidecarCall("/big-batch/episode", "POST", {
            title: title.value.trim() || "حلقة بودكاست", fileId,
            durationSec: Math.round((Date.now() - started) / 1000),
            caption: (title.value.trim() || "حلقة جديدة") + " 🎧 #بودكاست",
          });
          status.textContent = r.ok ? "الحلقة اتحفظت وجاهزة للنشر من الاستوديو." : r.message;
          await load(); drawEpisodes();
        };
        recorder.start(1000);
        recBtn.textContent = "⏹️ وقّف التسجيل";
        status.textContent = "التسجيل شغال… اتكلم براحتك.";
      } catch (e) { status.textContent = "مش قادر أشغّل المايك: " + e.message; }
    });
    const row = el("div", "bb-row"); row.append(title, recBtn);
    const episodes = el("div", "bb-results");
    const drawEpisodes = () => {
      episodes.innerHTML = "";
      for (const ep of S.podcast.episodes || []) {
        const r = el("div", "bb-row");
        r.appendChild(el("span", "", "🎧 " + ep.title + " · " + ep.durationSec + " ثانية · " + ep.status));
        const trim = el("button", "mini", "نقاط قص");
        trim.addEventListener("click", async () => {
          ep.trimStart = 0; ep.trimEnd = ep.durationSec;
          await save("podcast", S.podcast);
          status.textContent = "نقاط القص اتحفظت للحلقة.";
        });
        r.appendChild(trim); episodes.appendChild(r);
      }
      if (!(S.podcast.episodes || []).length) episodes.appendChild(el("p", "hint", "مفيش حلقات لسه."));
    };
    card.append(row, status, episodes);
    drawEpisodes();
    wrap.appendChild(card);

    const lib = el("div", "bb-card");
    lib.appendChild(el("h3", "", "🎵 مكتبة الأصوات واللهجات والموسيقى"));
    for (const v of S.voices) {
      const r = el("div", "bb-row");
      r.appendChild(el("span", "", "🗣️ " + v.name + " (" + v.dialect + ")"));
      const prev = el("button", "mini", "معاينة");
      prev.addEventListener("click", async () => {
        S.assistant.voiceId = v.id; await save("assistant", S.assistant);
        speak("أهلًا بيك، ده صوت " + v.name + ".");
      });
      r.appendChild(prev); lib.appendChild(r);
    }
    for (const m of S.music) {
      const r = el("div", "bb-row");
      r.appendChild(el("span", "", "🎶 " + m.name + " · " + m.mood + " · " + m.license));
      const imp = el("label", "mini", "استورد ملفك");
      const picker = el("input"); picker.type = "file"; picker.accept = "audio/*"; picker.hidden = true;
      picker.addEventListener("change", async () => {
        if (picker.files[0] && window.SCImportFiles) {
          await window.SCImportFiles([picker.files[0]], { source: "music-library" });
          status.textContent = "الموسيقى اتحفظت في الاستوديو.";
        }
      });
      imp.appendChild(picker); r.appendChild(imp); lib.appendChild(r);
    }
    wrap.appendChild(lib);
    panel.appendChild(wrap);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.voiceAssistant = renderAssistant;
  window.SCSections.liveStudio = renderLive;
  window.SCSections.podcast = renderPodcast;
  window.SCSpeak = speak;

  /* الأفاتار يظهر بعد الدخول ويتكلم كل شوية حسب إعدادات المستخدم */
  (async () => {
    for (let i = 0; i < 40; i++) {
      if (window.SCCurrentUser && window.SCCurrentUser()) break;
      await new Promise((r) => setTimeout(r, 500));
    }
    await load();
    if (S && S.assistant.enabled) {
      buildAvatar();
      startPeriodic();
      setTimeout(() => speak(TIPS[0]), 1500);
    }
  })();
})();
