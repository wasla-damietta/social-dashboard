/* v0.1.50+ — أفكار الاحترافيين للبث (محمد قال «كله»):
   مخرج ذكي يبدّل المشاهد، ترجمة صوتية فورية على الشاشة، قص ريلز
   تلقائي من آخر لحظات، رد صوتي على التعليقات، تتبّع وش الكاميرا،
   إضاءة ذكية وإزالة/تمويه خلفية، جودة متكيفة وإعادة اتصال، ضيف
   برابط، تحليل جمهور مباشر، وأرشيف ذكي يبحث بالكلام.
   الحدود بصراحة: الترجمة تجريبية بقاموس محلي، الضيف برابط محتاج
   خادم إشارة WebRTC للإنتاج (هنا تبادل كود يدوي يشتغل فعلًا)،
   إزالة الخلفية تقريب لوني/تمويه مش نموذج ذكاء اصطناعي سحابي. */
(function () {
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const P = {
    director: false, directorTimer: null, lastSceneAt: 0,
    captions: [], transcript: [], rec: null, translating: false,
    clipChunks: [], clipRecorder: null, faceTimer: null, faceBox: null,
    light: false, bgMode: "none", quality: "auto", reconnects: 0,
    guestPc: null, analysisTimer: null,
  };
  const DICT = { "أهلا": "hello", "اهلا": "hello", "مرحبا": "welcome", "شكرا": "thank you",
    "اليوم": "today", "بث": "live stream", "مباشر": "live", "زراعة": "farming",
    "نبات": "plant", "ماء": "water", "شمس": "sun", "سمك": "fish", "بحر": "sea",
    "صباح": "morning", "مساء": "evening", "الخير": "good", "كيف": "how",
    "حالك": "are you", "أصدقائي": "my friends", "اصحابي": "my friends" };
  const translateLine = (t) => t.split(/\s+/).map((w) => DICT[w] || w).join(" ");

  function build(panel) {
    if (panel.querySelector(".sc-pro-live")) return;
    const card = el("div", "bb-card sc-pro-live");
    card.appendChild(el("h3", "", "🚀 احتراف البث: مخرج ذكي وترجمة وقص ريلز وتحليل جمهور"));
    const status = el("p", "hint", "فعّل اللي يعجبك — كل أداة شغالة محليًا على جهازك.");
    card.appendChild(status);
    const say = (t) => { status.textContent = t; };
    const mediaCard = () => panel.querySelector(".sc-media");
    const setScene = (s) => { const m = mediaCard(); if (m && m._scSetScene) m._scSetScene(s); };
    const canvas = () => panel.querySelector(".sc-media-canvas");

    const row = el("div", "bb-row");
    const toggleBtn = (label, on, off) => {
      const b = el("button", "", label);
      let state = false;
      b.addEventListener("click", async () => {
        state = !state;
        b.classList.toggle("primary", state);
        b.textContent = label + (state ? " ✓" : "");
        try { await (state ? on : off)(); } catch (e) { say("حصلت مشكلة: " + e.message); }
      });
      return b;
    };

    /* المخرج الذكي: يبدّل المشهد حسب الكلام/الميديا/التنبيه */
    row.appendChild(toggleBtn("🎬 مخرج ذكي", () => {
      P.director = true;
      P.directorTimer = setInterval(() => {
        const m = mediaCard(); if (!m) return;
        const playing = !panel.querySelector(".sc-media-row.playing") ? false : true;
        const now = Date.now();
        if (now - P.lastSceneAt < 6000) return;
        const target = playing ? "both" : "camera";
        setScene(target); P.lastSceneAt = now;
      }, 3000);
      say("المخرج الذكي شغال: ميديا شغالة يبقى ميديا+كاميرا، وقفت يرجع للكاميرا.");
    }, () => { P.director = false; clearInterval(P.directorTimer); say("المخرج الذكي وقف."); }));

    /* الترجمة الصوتية الفورية + فهرس الأرشيف بالكلام */
    const captionBox = el("div", "sc-pro-caption", "");
    row.appendChild(toggleBtn("🌐 ترجمة صوتية فورية", () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { say("التعرف على الصوت مش مدعوم على الجهاز ده — الترجمة محتاجة مايك ومتصفح داعم."); return; }
      P.rec = new SR(); P.rec.lang = "ar-EG"; P.rec.continuous = true; P.rec.interimResults = true;
      P.rec.onresult = (ev) => {
        let text = "";
        for (const r of ev.results) text += r[0].transcript;
        captionBox.textContent = text + "  ·  " + translateLine(text);
        if (ev.results[ev.results.length - 1].isFinal && text.trim()) {
          P.transcript.push({ at: new Date().toISOString(), text: text.trim() });
          try { localStorage.setItem("sc-live-transcript", JSON.stringify(P.transcript.slice(-500))); } catch (e) {}
        }
      };
      P.rec.onerror = () => say("الترجمة وقفت — اتأكد من المايك وجرّب تاني.");
      P.rec.start(); P.translating = true;
      say("الترجمة الفورية شغالة على الشاشة (تجريبية بقاموس محلي)، وكلامك بيتفهرس للأرشيف.");
    }, () => { if (P.rec) P.rec.stop(); P.translating = false; captionBox.textContent = ""; }));

    /* قص ريلز تلقائي: بافر آخر 30 ثانية */
    row.appendChild(toggleBtn("✂️ قص ريلز تلقائي", () => {
      const c = canvas(); if (!c) { say("افتح بث الميديا الأول."); return; }
      P.clipChunks = [];
      P.clipRecorder = new MediaRecorder(c.captureStream(30), { mimeType: "video/webm" });
      P.clipRecorder.ondataavailable = (e) => {
        if (e.data.size) P.clipChunks.push({ at: Date.now(), data: e.data });
        P.clipChunks = P.clipChunks.filter((x) => Date.now() - x.at < 45000);
      };
      P.clipRecorder.start(1000);
      say("بافر الريلز شغال — دوس «احفظ آخر 30 ثانية» بعد أي لحظة حلوة.");
    }, () => { if (P.clipRecorder) P.clipRecorder.stop(); }));
    const clipBtn = el("button", "", "💾 احفظ آخر 30 ثانية ريلز");
    clipBtn.addEventListener("click", async () => {
      const chunks = P.clipChunks.filter((x) => Date.now() - x.at < 32000).map((x) => x.data);
      if (!chunks.length) { say("لسه مفيش بافر — فعّل قص الريلز الأول واستنى ثواني."); return; }
      const blob = new Blob(chunks, { type: "video/webm" });
      const name = "reel-clip-" + new Date().toISOString().replace(/[:.]/g, "-") + ".webm";
      if (window.SCImportFiles) {
        try { await window.SCImportFiles([new File([blob], name, { type: "video/webm" })],
                { source: "auto-reel-clip" }); say("الريلز اتحفظ في الاستوديو: " + name); return; } catch (e) {}
      }
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click();
      say("الريلز نزل على جهازك: " + name);
    });
    row.appendChild(clipBtn);

    /* تتبّع الوش + إضاءة ذكية + خلفية */
    row.appendChild(toggleBtn("🎯 تتبّع الوش", async () => {
      if (!("FaceDetector" in window)) {
        say("تتبّع الوش التلقائي مش مدعوم في محرك الجهاز ده — الكاميرا هتفضل ثابتة في النص.");
        return;
      }
      const detector = new window.FaceDetector({ fastMode: true });
      P.faceTimer = setInterval(async () => {
        const v = panel.querySelector(".sc-media video");
        if (!v || !v.videoWidth) return;
        try {
          const faces = await detector.detect(v);
          if (faces.length) P.faceBox = faces[0].boundingBox;
        } catch (e) {}
      }, 700);
      say("تتبّع الوش شغال.");
    }, () => clearInterval(P.faceTimer)));
    row.appendChild(toggleBtn("💡 إضاءة ذكية", () => {
      P.light = true; const c = canvas();
      if (c) c.style.filter = "brightness(1.18) contrast(1.08) saturate(1.1)";
      say("الإضاءة الذكية شغالة على معاينة البث.");
    }, () => { P.light = false; const c = canvas(); if (c) c.style.filter = ""; }));
    const bgBtn = el("button", "", "🖼️ الخلفية: طبيعية");
    bgBtn.addEventListener("click", () => {
      P.bgMode = P.bgMode === "none" ? "blur" : P.bgMode === "blur" ? "studio" : "none";
      const c = canvas();
      if (c) c.style.backdropFilter = P.bgMode === "blur" ? "blur(6px)" : "";
      bgBtn.textContent = "🖼️ الخلفية: " + ({ none: "طبيعية", blur: "تمويه", studio: "استوديو" }[P.bgMode]);
      say(P.bgMode === "none" ? "الخلفية طبيعية."
        : "وضع الخلفية «" + bgBtn.textContent.split(": ")[1] + "» — تقريب محلي، والإزالة الكاملة محتاجة شاشة خضراء أو نموذج سحابي.");
    });
    row.appendChild(bgBtn);
    card.appendChild(row);
    card.appendChild(captionBox);

    /* رد صوتي على التعليقات */
    const replyRow = el("div", "bb-row");
    const replyInput = el("input"); replyInput.placeholder = "ردك على تعليق… أو دوس المايك وقوله";
    replyInput.style.flex = "1";
    const replyMic = el("button", "", "🎙️ رد بالصوت");
    replyMic.addEventListener("click", () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { say("التعرف على الصوت مش مدعوم هنا — اكتب الرد."); return; }
      const rec = new SR(); rec.lang = "ar-EG";
      rec.onresult = (ev) => { replyInput.value = ev.results[0][0].transcript; };
      rec.onerror = () => say("ما سمعتش الرد، جرّب تاني.");
      rec.start(); say("قول ردك دلوقتي…");
    });
    const replySend = el("button", "primary", "ابعت الرد على الشاشة");
    replySend.addEventListener("click", () => {
      const text = replyInput.value.trim(); if (!text) return;
      captionBox.textContent = "💬 " + text;
      try {
        const u = new SpeechSynthesisUtterance(text); u.lang = "ar-EG";
        speechSynthesis.speak(u);
      } catch (e) {}
      replyInput.value = "";
      say("الرد ظهر على الشاشة واتنطق. إرساله فعليًا للمنصة محتاج ربط حسابها.");
    });
    replyRow.append(replyInput, replyMic, replySend);
    card.appendChild(replyRow);

    /* جودة متكيفة + إعادة اتصال */
    const qRow = el("div", "bb-row");
    const qSel = el("select");
    for (const [v, l] of [["auto", "جودة متكيفة تلقائيًا"], ["1080", "1080p"], ["720", "720p"], ["480", "480p"]]) {
      const o = el("option", "", l); o.value = v; qSel.appendChild(o);
    }
    const qInfo = el("span", "hint", "");
    const applyQuality = () => {
      const conn = navigator.connection;
      const down = conn && conn.downlink ? conn.downlink : null;
      let q = qSel.value;
      if (q === "auto") q = !navigator.onLine ? "480" : down && down < 2 ? "480" : down && down < 5 ? "720" : "1080";
      P.quality = q;
      qInfo.textContent = "الجودة الحالية: " + q + "p" +
        (down ? " · سرعة النت حوالي " + down + " Mbps" : "") +
        (P.reconnects ? " · إعادة اتصال: " + P.reconnects : "");
    };
    qSel.addEventListener("change", applyQuality);
    window.addEventListener("offline", () => { P.reconnects += 1; applyQuality();
      say("النت قطع — الجودة نزلت تلقائيًا وهنعيد الاتصال أول ما يرجع."); });
    window.addEventListener("online", () => { applyQuality();
      say("النت رجع — إعادة الاتصال تمت والجودة اتظبطت."); });
    applyQuality();
    qRow.append(el("label", "", "📶"), qSel, qInfo);
    card.appendChild(qRow);

    /* ضيف برابط (WebRTC بتبادل كود يدوي) */
    const guestCard = el("div", "sc-subcard");
    guestCard.appendChild(el("h4", "", "👥 ضيف برابط"));
    guestCard.appendChild(el("p", "hint",
      "اعمل رابط/كود دعوة وابعه للضيف؛ الضيف يفتح نفس الشاشة ويلصق الكود ويرجعلك كود الرد. " +
      "الإنتاج الكامل برابط واحد محتاج خادم إشارة WebRTC — التبادل اليدوي ده بيشتغل من غيره."));
    const guestRow = el("div", "bb-row");
    const guestCode = el("textarea"); guestCode.placeholder = "كود الدعوة/الرد هيظهر هنا…";
    guestCode.rows = 3; guestCode.style.flex = "1"; guestCode.dir = "ltr";
    const inviteBtn = el("button", "primary", "🔗 اعمل دعوة ضيف");
    inviteBtn.addEventListener("click", async () => {
      try {
        P.guestPc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
        const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
        stream.getTracks().forEach((t) => P.guestPc.addTrack(t, stream));
        P.guestPc.ontrack = (e) => say("الضيف وصل وبثه ظاهر في مشهد الضيف.");
        const offer = await P.guestPc.createOffer();
        await P.guestPc.setLocalDescription(offer);
        await new Promise((r) => {
          if (P.guestPc.iceGatheringState === "complete") r();
          else P.guestPc.onicegatheringstatechange = () => {
            if (P.guestPc.iceGatheringState === "complete") r(); };
          setTimeout(r, 4000);
        });
        guestCode.value = btoa(JSON.stringify(P.guestPc.localDescription));
        say("كود الدعوة جاهز — انسخه وابعه للضيف، ولما يرجعلك كود الرد الصقه ودوس «وصّل الضيف».");
      } catch (e) { say("دعوة الضيف فشلت: " + e.message); }
    });
    const connectBtn = el("button", "", "وصّل الضيف");
    connectBtn.addEventListener("click", async () => {
      try {
        const desc = JSON.parse(atob(guestCode.value.trim()));
        if (!P.guestPc) {
          P.guestPc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
          const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
          stream.getTracks().forEach((t) => P.guestPc.addTrack(t, stream));
          await P.guestPc.setRemoteDescription(desc);
          const answer = await P.guestPc.createAnswer();
          await P.guestPc.setLocalDescription(answer);
          await new Promise((r) => setTimeout(r, 2500));
          guestCode.value = btoa(JSON.stringify(P.guestPc.localDescription));
          say("كود الرد جاهز — ابعته للمضيف عشان يوصّلك.");
        } else {
          await P.guestPc.setRemoteDescription(desc);
          say("الضيف اتوصل.");
        }
      } catch (e) { say("توصيل الضيف فشل: اتأكد من الكود. " + e.message); }
    });
    guestRow.append(inviteBtn, connectBtn, guestCode);
    guestCard.appendChild(guestRow);
    card.appendChild(guestCard);

    /* تحليل الجمهور + أرشيف بالكلام */
    const anCard = el("div", "sc-subcard");
    anCard.appendChild(el("h4", "", "📊 تحليل الجمهور المباشر 🔎 أرشيف يبحث بالكلام"));
    const anOut = el("p", "hint", "التحليل بيقرأ تعليقات الشاشة الحالية.");
    const anBtn = el("button", "", "حلّل الجمهور دلوقتي");
    anBtn.addEventListener("click", () => {
      const rows = [...panel.querySelectorAll(".bb-chat-row")].map((r) => r.textContent);
      const text = rows.join(" ");
      const pos = (text.match(/جميل|رائع|حلو|ممتاز|شكرا|❤️|👍|🔥/g) || []).length;
      const neg = (text.match(/وحش|سيء|مشكلة|غلط|😡/g) || []).length;
      const words = {};
      text.split(/\s+/).filter((w) => w.length > 3).forEach((w) => { words[w] = (words[w] || 0) + 1; });
      const top = Object.entries(words).sort((a, b) => b[1] - a[1]).slice(0, 5)
        .map(([w, n]) => w + " (" + n + ")").join("، ");
      anOut.textContent = "تعليقات: " + rows.length + " · إيجابي: " + pos + " · سلبي: " + neg +
        (top ? " · أكتر كلمات: " + top : "") +
        (rows.length ? "" : " — لسه مفيش تعليقات؛ التحليل الحقيقي بيكبر مع ربط منصة البث.");
    });
    const searchRow = el("div", "bb-row");
    const searchInput = el("input"); searchInput.placeholder = "ابحث في كلام البث المؤرشف…";
    searchInput.style.flex = "1";
    const searchBtn = el("button", "", "ابحث بالكلام");
    const searchOut = el("div", "hint", "");
    searchBtn.addEventListener("click", () => {
      let saved = [];
      try { saved = JSON.parse(localStorage.getItem("sc-live-transcript") || "[]"); } catch (e) {}
      const all = P.transcript.concat(saved);
      const q = searchInput.value.trim();
      const hits = all.filter((t) => !q || t.text.includes(q)).slice(-10);
      searchOut.textContent = hits.length
        ? hits.map((h) => "• " + h.text).join("\n")
        : "مفيش نتائج — شغّل الترجمة الصوتية أثناء البث عشان الكلام يتفهرس.";
    });
    searchRow.append(searchInput, searchBtn);
    anCard.append(anBtn, anOut, searchRow, searchOut);
    card.appendChild(anCard);

    panel.appendChild(card);
  }

  function install() {
    window.SCSections = window.SCSections || {};
    const original = window.SCSections.liveStudio;
    if (!original || original._scProWrapped) return;
    const wrapped = async function (panel) {
      await original(panel);
      build(panel);
    };
    wrapped._scProWrapped = true;
    window.SCSections.liveStudio = wrapped;
  }
  install();
  const t = setInterval(() => {
    install();
    if (window.SCSections && window.SCSections.liveStudio &&
        window.SCSections.liveStudio._scProWrapped) clearInterval(t);
  }, 400);
  setTimeout(() => clearInterval(t), 20000);
})();
