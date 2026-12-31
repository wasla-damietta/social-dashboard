/* v0.1.50 — بث الميديا والمشاهد (استخدام شخصي):
   إصلاح ربط الكاميرا واللعبة/الشاشة (منتقي مصادر حقيقي من Electron)،
   قائمة تشغيل ومكتبة ميديا بمجلدات وبحث ومفضلة، تشغيل فوري، خلط
   كاميرا PiP، قناة صوت ميديا مع Ducking، مشهد استراحة وانتقالات
   ناعمة وعد تنازلي وتنبيهات، تسجيل محلي، ريموت موبايل على الشبكة،
   اختصارات كيبورد، فحص قبل البث، وضع عمودي، حفظ الإعدادات،
   وزر واضح لإظهار/إخفاء المساعد. */
(function () {
  const api = window.api || {};
  const LS = "sc-media-broadcast-v1";
  let cfg = { scene: "media", vertical: false, volume: 0.8, duck: true,
              cameraId: "", micId: "", transition: true, repeat: false,
              breakText: "راجعين بعد شوية ☕", countdownSec: 10 };
  try { Object.assign(cfg, JSON.parse(localStorage.getItem(LS) || "{}")); } catch (e) {}
  const saveCfg = () => { try { localStorage.setItem(LS, JSON.stringify(cfg)); } catch (e) {} };

  /* ---------- زر إظهار/إخفاء المساعد (دائمًا ظاهر + اختصار) ---------- */
  function assistantToggle() {
    let btn = document.getElementById("sc-assistant-toggle");
    if (!btn) {
      btn = document.createElement("button");
      btn.id = "sc-assistant-toggle";
      btn.className = "sc-assistant-toggle";
      btn.title = "إظهار/إخفاء المساعد (Ctrl+Shift+A)";
      document.body.appendChild(btn);
      btn.addEventListener("click", () => setAssistantVisible(!assistantVisible()));
    }
    btn.textContent = assistantVisible() ? "🤖 إخفاء المساعد" : "🤖 إظهار المساعد";
    return btn;
  }
  function assistantVisible() {
    const box = document.querySelector(".bb-avatar");
    return localStorage.getItem("sc-assistant-hidden") !== "1" && !(box && box.hidden);
  }
  function setAssistantVisible(show) {
    localStorage.setItem("sc-assistant-hidden", show ? "0" : "1");
    const box = document.querySelector(".bb-avatar");
    if (box) box.hidden = !show;
    assistantToggle();
  }
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.shiftKey && (e.key === "A" || e.key === "a")) {
      e.preventDefault(); setAssistantVisible(!assistantVisible());
    }
  });
  const avatarWatch = setInterval(() => {
    const box = document.querySelector(".bb-avatar");
    if (box) {
      if (localStorage.getItem("sc-assistant-hidden") === "1") box.hidden = true;
      assistantToggle(); clearInterval(avatarWatch);
    }
  }, 500);
  setTimeout(() => assistantToggle(), 800);

  /* ---------- حالة البث ---------- */
  const M = {
    items: [],           // {id,name,folder,kind,url,fav}
    index: -1, scene: cfg.scene, fade: 1, fadeFrom: null,
    camStream: null, screenStream: null, micStream: null, micMuted: false,
    audioCtx: null, mediaGain: null, micAnalyser: null, duckLevel: 1,
    alerts: [], countdownUntil: 0, recorder: null, recChunks: [],
    remoteTimer: null, raf: 0,
  };
  try {
    const meta = JSON.parse(localStorage.getItem(LS + "-library") || "[]");
    M.libraryMeta = Array.isArray(meta) ? meta : [];
  } catch (e) { M.libraryMeta = []; }
  const saveLibraryMeta = () => {
    M.libraryMeta = M.items.map((i) => ({ name: i.name, folder: i.folder, fav: i.fav }));
    try { localStorage.setItem(LS + "-library", JSON.stringify(M.libraryMeta)); } catch (e) {}
  };

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function renderMediaBroadcast(panel) {
    const card = el("div", "bb-card sc-media");
    card.appendChild(el("h3", "", "🎬 بث الميديا والمشاهد والكاميرا واللعبة"));
    const status = el("p", "hint", "اختار مصدر كاميرا أو شاشة/لعبة، أو ضيف ميديا من جهازك وشغّلها على طول.");
    card.appendChild(status);
    const say = (t) => { status.textContent = t; };

    /* المسرح المركّب */
    const stageWrap = el("div", "sc-media-stage");
    const canvas = el("canvas", "sc-media-canvas");
    const setSize = () => {
      canvas.width = cfg.vertical ? 720 : 1280;
      canvas.height = cfg.vertical ? 1280 : 720;
      stageWrap.classList.toggle("vertical", cfg.vertical);
    };
    setSize();
    stageWrap.appendChild(canvas);
    card.appendChild(stageWrap);

    const mediaVideo = document.createElement("video");
    mediaVideo.playsInline = true; mediaVideo.crossOrigin = "anonymous";
    const mediaImg = new Image();
    const camVideo = document.createElement("video");
    camVideo.muted = true; camVideo.playsInline = true;
    const screenVideo = document.createElement("video");
    screenVideo.muted = true; screenVideo.playsInline = true;

    /* الصوت: قناة ميديا مستقلة + Ducking مع صوت المايك */
    function ensureAudio() {
      if (M.audioCtx) return M.audioCtx;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      M.audioCtx = new AC();
      M.mediaGain = M.audioCtx.createGain();
      M.mediaGain.gain.value = cfg.volume;
      M.recordDest = M.audioCtx.createMediaStreamDestination();
      M.mediaGain.connect(M.audioCtx.destination);
      M.mediaGain.connect(M.recordDest);
      try {
        const src = M.audioCtx.createMediaElementSource(mediaVideo);
        src.connect(M.mediaGain);
      } catch (e) { /* عنصر مربوط قبل كده */ }
      return M.audioCtx;
    }
    function attachMicAnalyser(stream) {
      if (!ensureAudio() || !stream.getAudioTracks().length) return;
      const src = M.audioCtx.createMediaStreamSource(stream);
      M.micAnalyser = M.audioCtx.createAnalyser();
      M.micAnalyser.fftSize = 512;
      src.connect(M.micAnalyser);
      const micGain = M.audioCtx.createGain(); micGain.gain.value = 1;
      src.connect(micGain); micGain.connect(M.recordDest);
      M.micGain = micGain;
    }
    function micLevel() {
      if (!M.micAnalyser || M.micMuted) return 0;
      const buf = new Uint8Array(M.micAnalyser.frequencyBinCount);
      M.micAnalyser.getByteTimeDomainData(buf);
      let peak = 0;
      for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128);
      return peak;
    }

    /* الرسم */
    const tmp = document.createElement("canvas");
    function drawCover(g, src, w, h, W, H) {
      if (!w || !h) return;
      const scale = Math.max(W / w, H / h);
      const dw = w * scale, dh = h * scale;
      g.drawImage(src, (W - dw) / 2, (H - dh) / 2, dw, dh);
    }
    function drawScene(g, scene, W, H) {
      g.fillStyle = "#0b1220"; g.fillRect(0, 0, W, H);
      const item = M.items[M.index];
      const drawMedia = () => {
        if (item && item.kind === "image" && mediaImg.complete && mediaImg.naturalWidth)
          drawCover(g, mediaImg, mediaImg.naturalWidth, mediaImg.naturalHeight, W, H);
        else if (mediaVideo.videoWidth)
          drawCover(g, mediaVideo, mediaVideo.videoWidth, mediaVideo.videoHeight, W, H);
        else {
          g.fillStyle = "#93c5fd"; g.font = "bold 44px Cairo, sans-serif"; g.textAlign = "center";
          g.fillText("🎬 ضيف ميديا وشغّلها", W / 2, H / 2);
        }
      };
      const drawCam = (pip) => {
        if (!camVideo.videoWidth) {
          if (!pip) { g.fillStyle = "#93c5fd"; g.font = "bold 40px Cairo, sans-serif";
            g.textAlign = "center"; g.fillText("📷 شغّل الكاميرا من تحت", W / 2, H / 2); }
          return;
        }
        if (!pip) { drawCover(g, camVideo, camVideo.videoWidth, camVideo.videoHeight, W, H); return; }
        const pw = W * 0.26, ph = pw * 0.75, x = W - pw - 24, y = H - ph - 24;
        g.save();
        g.beginPath(); g.roundRect(x, y, pw, ph, 18); g.clip();
        g.drawImage(camVideo, x, y, pw, ph);
        g.restore();
        g.strokeStyle = "rgba(255,255,255,.7)"; g.lineWidth = 3;
        g.beginPath(); g.roundRect(x, y, pw, ph, 18); g.stroke();
      };
      if (scene === "camera") drawCam(false);
      else if (scene === "media") drawMedia();
      else if (scene === "both") { drawMedia(); drawCam(true); }
      else if (scene === "game") {
        if (screenVideo.videoWidth) drawCover(g, screenVideo, screenVideo.videoWidth, screenVideo.videoHeight, W, H);
        else { g.fillStyle = "#93c5fd"; g.font = "bold 40px Cairo, sans-serif"; g.textAlign = "center";
               g.fillText("🎮 اختار شاشة/نافذة اللعبة من تحت", W / 2, H / 2); }
        drawCam(true);
      } else if (scene === "break") {
        const grad = g.createLinearGradient(0, 0, W, H);
        grad.addColorStop(0, "#12264a"); grad.addColorStop(1, "#3b1d5a");
        g.fillStyle = grad; g.fillRect(0, 0, W, H);
        g.fillStyle = "#fff"; g.font = "bold 64px Cairo, sans-serif"; g.textAlign = "center";
        g.fillText(cfg.breakText || "راجعين بعد شوية ☕", W / 2, H / 2);
      }
      /* العد التنازلي */
      const remain = Math.ceil((M.countdownUntil - Date.now()) / 1000);
      if (remain > 0) {
        g.fillStyle = "rgba(0,0,0,.55)"; g.fillRect(0, 0, W, H);
        g.fillStyle = "#fff"; g.textAlign = "center";
        g.font = "bold 54px Cairo, sans-serif";
        g.fillText("البث هيبدأ كمان", W / 2, H / 2 - 90);
        g.font = "bold 170px Cairo, sans-serif";
        g.fillText(String(remain), W / 2, H / 2 + 80);
      }
      /* التنبيهات */
      const now = Date.now();
      M.alerts = M.alerts.filter((a) => now - a.at < 6000);
      M.alerts.slice(-1).forEach((a) => {
        g.fillStyle = "rgba(190,24,93,.92)";
        const w = Math.min(W - 80, 640), x = (W - w) / 2, y = 36;
        g.beginPath(); g.roundRect(x, y, w, 84, 20); g.fill();
        g.fillStyle = "#fff"; g.font = "bold 36px Cairo, sans-serif"; g.textAlign = "center";
        g.fillText(a.text, W / 2, y + 54);
      });
    }
    function draw() {
      if (!document.body.contains(card)) { cancelAnimationFrame(M.raf); return; }
      const g = canvas.getContext("2d");
      const W = canvas.width, H = canvas.height;
      if (M.fade < 1 && M.fadeFrom) {
        tmp.width = W; tmp.height = H;
        drawScene(tmp.getContext("2d"), M.fadeFrom, W, H);
        g.globalAlpha = 1; g.drawImage(tmp, 0, 0);
        g.globalAlpha = M.fade;
        drawScene(g, M.scene, W, H);
        g.globalAlpha = 1;
        M.fade = Math.min(1, M.fade + 0.045);
      } else drawScene(g, M.scene, W, H);
      /* Ducking */
      if (M.mediaGain) {
        const target = cfg.duck && micLevel() > 0.06 ? cfg.volume * 0.25 : cfg.volume;
        M.duckLevel += (target - M.duckLevel) * 0.12;
        M.mediaGain.gain.value = M.duckLevel;
      }
      M.raf = requestAnimationFrame(draw);
    }
    cancelAnimationFrame(M.raf); draw();

    function setScene(scene) {
      if (cfg.transition && scene !== M.scene) { M.fadeFrom = M.scene; M.fade = 0; }
      M.scene = scene; cfg.scene = scene; saveCfg();
      card.querySelectorAll("[data-scene]").forEach((b) =>
        b.classList.toggle("primary", b.dataset.scene === scene));
    }

    /* مشاهد جاهزة */
    const sceneRow = el("div", "bb-row sc-scenes");
    for (const [id, label] of [["camera", "📷 كاميرا"], ["media", "🎬 ميديا"],
        ["both", "🖼️ ميديا + كاميرا"], ["game", "🎮 لعبة/شاشة"], ["break", "☕ استراحة"]]) {
      const b = el("button", id === M.scene ? "primary" : "", label);
      b.dataset.scene = id;
      b.addEventListener("click", () => setScene(id));
      sceneRow.appendChild(b);
    }
    const vertBtn = el("button", "", cfg.vertical ? "📱 عمودي 9:16 ✓" : "📱 وضع عمودي 9:16");
    vertBtn.addEventListener("click", () => {
      cfg.vertical = !cfg.vertical; saveCfg(); setSize();
      vertBtn.textContent = cfg.vertical ? "📱 عمودي 9:16 ✓" : "📱 وضع عمودي 9:16";
      say(cfg.vertical ? "الوضع العمودي شغال بمقاس ريلز/تيك توك." : "رجعنا للأفقي 16:9.");
    });
    const countBtn = el("button", "", "⏳ عد تنازلي");
    countBtn.addEventListener("click", () => {
      M.countdownUntil = Date.now() + (Number(cfg.countdownSec) || 10) * 1000;
      say("العد التنازلي شغال على الشاشة.");
    });
    const alertBtn = el("button", "", "🔔 تنبيه متابع/هدية");
    alertBtn.addEventListener("click", () => pushAlert("🎉 متابع جديد! أهلًا بيك"));
    sceneRow.append(vertBtn, countBtn, alertBtn);
    card.appendChild(sceneRow);

    function pushAlert(text) {
      M.alerts.push({ text, at: Date.now() });
      try {
        ensureAudio();
        const o = M.audioCtx.createOscillator(), gn = M.audioCtx.createGain();
        o.frequency.value = 880; gn.gain.value = 0.08;
        o.connect(gn); gn.connect(M.audioCtx.destination);
        o.start(); o.stop(M.audioCtx.currentTime + 0.25);
      } catch (e) {}
    }

    /* الكاميرا والمايك والشاشة/اللعبة */
    const srcCard = el("div", "sc-subcard");
    srcCard.appendChild(el("h4", "", "📷 الكاميرا والمايك 🎮 الشاشة/اللعبة"));
    const devRow = el("div", "bb-row");
    const camSel = el("select"); camSel.title = "الكاميرا";
    const micSel = el("select"); micSel.title = "المايك";
    const refreshDevices = async () => {
      try {
        const listed = await window.SCMedia.listDevices();
        const devices = listed.cameras.concat(listed.mics);
        const fill = (sel, kind, saved, fallback) => {
          sel.innerHTML = "";
          const list = devices.filter((d) => d.kind === kind);
          if (!list.length) { const o = el("option", "", fallback); o.value = ""; sel.appendChild(o); }
          list.forEach((d, i) => {
            const o = el("option", "", d.label || (fallback + " " + (i + 1)));
            o.value = d.deviceId; o.selected = d.deviceId === saved;
            sel.appendChild(o);
          });
        };
        fill(camSel, "videoinput", cfg.cameraId, "كاميرا");
        fill(micSel, "audioinput", cfg.micId, "مايك");
      } catch (e) { say(window.SCMedia.explain(e, "camera")); }
    };
    const camBtn = el("button", "primary", "📷 شغّل الكاميرا والمايك");
    camBtn.addEventListener("click", async () => {
      try {
        if (M.camStream) M.camStream.getTracks().forEach((t) => t.stop());
        if (M.micStream) M.micStream.getTracks().forEach((t) => t.stop());
        cfg.cameraId = camSel.value; cfg.micId = micSel.value; saveCfg();
        const errors = [];
        try { M.camStream = await window.SCMedia.getCamera(cfg.cameraId);
          camVideo.srcObject = M.camStream; await camVideo.play();
        } catch (e) { errors.push(window.SCMedia.explain(e, "camera")); }
        try { M.micStream = await window.SCMedia.getMic(cfg.micId);
          attachMicAnalyser(M.micStream);
        } catch (e) { errors.push(window.SCMedia.explain(e, "mic")); }
        await refreshDevices();
        say(errors.length ? errors.join(" ") :
          "الكاميرا والمايك شغالين واتحفظ اختيارك للمرة الجاية.");
      } catch (e) { say(window.SCMedia.explain(e, "camera")); }
    });
    const muteBtn = el("button", "", "🔇 كتم المايك");
    muteBtn.addEventListener("click", () => toggleMute());
    function toggleMute() {
      M.micMuted = !M.micMuted;
      if (M.micStream) M.micStream.getAudioTracks().forEach((t) => { t.enabled = !M.micMuted; });
      muteBtn.textContent = M.micMuted ? "🎙️ تشغيل المايك" : "🔇 كتم المايك";
      say(M.micMuted ? "المايك مكتوم." : "المايك شغال.");
    }
    const refreshBtn = el("button", "", "🔄 تحديث الأجهزة");
    refreshBtn.addEventListener("click", async () => { await refreshDevices();
      say("اتحدثت قائمة الكاميرات والمايكات. لو الاسم فاضي شغّل الكاميرا مرة عشان ويندوز يسمح بقراءة الأسماء."); });
    devRow.append(camSel, micSel, refreshBtn, camBtn, muteBtn);
    srcCard.appendChild(devRow);

    const capRow = el("div", "bb-row");
    const capBtn = el("button", "", "🎮 اعرض الشاشات ونوافذ الألعاب");
    const capGrid = el("div", "sc-capture-grid");
    capBtn.addEventListener("click", async () => {
      capGrid.innerHTML = "";
      if (!api.captureSources) { say("منتقي المصادر متاح في نسخة سطح المكتب."); return; }
      try {
        const sources = await api.captureSources();
        if (!sources.length) { say("مفيش شاشات/نوافذ متاحة دلوقتي."); return; }
        for (const s of sources) {
          const b = el("button", "sc-capture-item");
          if (s.thumbnail) { const img = el("img"); img.src = s.thumbnail; img.alt = ""; b.appendChild(img); }
          b.appendChild(el("span", "", (s.kind === "screen" ? "🖥️ " : "🎮 ") + s.name));
          b.addEventListener("click", async () => {
            try {
              if (M.screenStream) M.screenStream.getTracks().forEach((t) => t.stop());
              M.screenStream = await window.SCMedia.getDisplay(api, s.id);
              screenVideo.srcObject = M.screenStream; await screenVideo.play();
              setScene("game");
              say("«" + s.name + "» شغالة في مشهد اللعبة/الشاشة" +
                  (M.screenStream.getAudioTracks().length ? " ومعاها صوتها." : " من غير صوت نظام."));
            } catch (e) { say(window.SCMedia.explain(e, "screen")); }
          });
          capGrid.appendChild(b);
        }
        say("اختار الشاشة أو نافذة اللعبة اللي عايز تبثها.");
      } catch (e) { say(window.SCMedia.explain(e, "screen")); }
    });
    capRow.appendChild(capBtn);
    srcCard.append(capRow, capGrid);
    card.appendChild(srcCard);
    refreshDevices();

    /* مكتبة الميديا وقائمة التشغيل */
    const libCard = el("div", "sc-subcard");
    libCard.appendChild(el("h4", "", "🎞️ مكتبة الميديا وقائمة التشغيل"));
    const addRow = el("div", "bb-row");
    const filePicker = el("input"); filePicker.type = "file"; filePicker.multiple = true; filePicker.hidden = true;
    filePicker.accept = "video/*,audio/*,image/*";
    const folderPicker = el("input"); folderPicker.type = "file"; folderPicker.hidden = true;
    folderPicker.setAttribute("webkitdirectory", "");
    const addBtn = el("button", "primary", "➕ ضيف ميديا");
    addBtn.addEventListener("click", () => filePicker.click());
    const folderBtn = el("button", "", "📁 ضيف مجلد كامل");
    folderBtn.addEventListener("click", () => folderPicker.click());
    const search = el("input"); search.placeholder = "🔎 ابحث في المكتبة…"; search.type = "search";
    const folderSel = el("select");
    addRow.append(addBtn, folderBtn, search, folderSel, filePicker, folderPicker);
    libCard.appendChild(addRow);

    const listBox = el("div", "sc-media-list");
    libCard.appendChild(listBox);

    function addFiles(files) {
      let added = 0;
      for (const f of files) {
        const kind = f.type.startsWith("image/") ? "image"
          : f.type.startsWith("audio/") ? "audio" : "video";
        const folder = (f.webkitRelativePath || "").split("/")[0] || "ميديا";
        const meta = M.libraryMeta.find((m) => m.name === f.name);
        M.items.push({ id: Date.now() + "-" + added + "-" + f.name, name: f.name,
                       folder, kind, url: URL.createObjectURL(f), fav: Boolean(meta && meta.fav) });
        added += 1;
      }
      saveLibraryMeta(); drawList();
      say("اتضافت " + added + " ميديا. دوس على أي واحدة تشتغل فورًا على شاشة البث.");
      if (M.index < 0 && M.items.length) playIndex(0);
    }
    card.addEventListener("dragover", (e) => e.preventDefault());
    card.addEventListener("drop", (e) => { e.preventDefault();
      const files = [...(e.dataTransfer.files || [])].filter((f) => /^(video|audio|image)\//.test(f.type));
      if (files.length) addFiles(files); else say("اسحب فيديو أو صورة أو ملف صوت بس."); });
    filePicker.addEventListener("change", () => { addFiles([...filePicker.files]); filePicker.value = ""; });
    folderPicker.addEventListener("change", () => { addFiles([...folderPicker.files]); folderPicker.value = ""; });

    function drawList() {
      const folders = ["الكل", ...new Set(M.items.map((i) => i.folder))];
      const current = folderSel.value || "الكل";
      folderSel.innerHTML = "";
      folders.forEach((f) => { const o = el("option", "", f); o.value = f; o.selected = f === current; folderSel.appendChild(o); });
      listBox.innerHTML = "";
      const q = search.value.trim();
      const visible = M.items.map((item, idx) => ({ item, idx })).filter(({ item }) =>
        (folderSel.value === "الكل" || item.folder === folderSel.value) &&
        (!q || item.name.includes(q)));
      if (!visible.length) {
        listBox.appendChild(el("p", "hint", M.items.length
          ? "مفيش نتائج للبحث/المجلد ده."
          : "المكتبة فاضية — ضيف فيديو أو صورة أو صوت من جهازك. المفضلة والمجلدات بتتحفظ، والملفات نفسها بتتضاف كل جلسة من جهازك."));
        return;
      }
      for (const { item, idx } of visible) {
        const row = el("div", "sc-media-row" + (idx === M.index ? " playing" : ""));
        const play = el("button", "sc-media-name",
          (item.kind === "image" ? "🖼️ " : item.kind === "audio" ? "🎵 " : "🎬 ") +
          item.name + "  ·  " + item.folder);
        play.title = "تشغيل فوري على شاشة البث";
        play.addEventListener("click", () => playIndex(idx));
        const fav = el("button", "mini", item.fav ? "⭐" : "☆");
        fav.title = "مفضلة";
        fav.addEventListener("click", () => { item.fav = !item.fav; saveLibraryMeta(); drawList(); });
        const up = el("button", "mini", "⬆️"); up.title = "قدّم في القائمة";
        up.addEventListener("click", () => move(idx, -1));
        const down = el("button", "mini", "⬇️"); down.title = "أخّر في القائمة";
        down.addEventListener("click", () => move(idx, 1));
        const del = el("button", "mini", "🗑️"); del.title = "شيل من القائمة";
        del.addEventListener("click", () => {
          URL.revokeObjectURL(item.url); M.items.splice(idx, 1);
          if (M.index >= M.items.length) M.index = M.items.length - 1;
          saveLibraryMeta(); drawList();
        });
        row.append(play, fav, up, down, del);
        listBox.appendChild(row);
      }
    }
    function move(idx, dir) {
      const j = idx + dir;
      if (j < 0 || j >= M.items.length) return;
      [M.items[idx], M.items[j]] = [M.items[j], M.items[idx]];
      if (M.index === idx) M.index = j; else if (M.index === j) M.index = idx;
      saveLibraryMeta(); drawList();
    }
    search.addEventListener("input", drawList);
    folderSel.addEventListener("change", drawList);

    function playIndex(idx) {
      const item = M.items[idx];
      if (!item) return;
      M.index = idx;
      ensureAudio();
      if (M.audioCtx && M.audioCtx.state === "suspended") M.audioCtx.resume();
      if (item.kind === "image") { mediaImg.src = item.url; mediaVideo.pause(); }
      else {
        mediaVideo.src = item.url;
        mediaVideo.loop = cfg.repeat;
        mediaVideo.play().catch((e) => say("التشغيل وقف: " + e.message));
      }
      if (M.scene === "camera" || M.scene === "break") setScene("both");
      drawList();
      say("شغال دلوقتي: " + item.name);
    }
    mediaVideo.addEventListener("ended", () => {
      if (cfg.repeat) return;
      if (M.index + 1 < M.items.length) playIndex(M.index + 1);
    });

    const ctrlRow = el("div", "bb-row");
    const prevBtn = el("button", "", "⏮️ اللي قبله");
    prevBtn.addEventListener("click", () => playIndex(Math.max(0, M.index - 1)));
    const playBtn = el("button", "primary", "▶️/⏸️ تشغيل/إيقاف");
    playBtn.addEventListener("click", () => togglePlay());
    function togglePlay() {
      if (M.index < 0 && M.items.length) { playIndex(0); return; }
      if (mediaVideo.paused) mediaVideo.play().catch(() => {}); else mediaVideo.pause();
    }
    const nextBtn = el("button", "", "⏭️ اللي بعده");
    nextBtn.addEventListener("click", () => playIndex(Math.min(M.items.length - 1, M.index + 1)));
    const repeatBtn = el("button", "", cfg.repeat ? "🔁 تكرار ✓" : "🔁 تكرار");
    repeatBtn.addEventListener("click", () => {
      cfg.repeat = !cfg.repeat; saveCfg(); mediaVideo.loop = cfg.repeat;
      repeatBtn.textContent = cfg.repeat ? "🔁 تكرار ✓" : "🔁 تكرار";
    });
    const volLab = el("label", "", "🔊 صوت الميديا");
    const vol = el("input"); vol.type = "range"; vol.min = "0"; vol.max = "1"; vol.step = "0.01";
    vol.value = String(cfg.volume);
    vol.addEventListener("input", () => { cfg.volume = Number(vol.value); saveCfg(); });
    const duckLab = el("label", "bb-check");
    const duck = el("input"); duck.type = "checkbox"; duck.checked = cfg.duck;
    duck.addEventListener("change", () => { cfg.duck = duck.checked; saveCfg(); });
    duckLab.append(duck, document.createTextNode(" خفض الميديا وانت بتتكلم (Ducking)"));
    ctrlRow.append(prevBtn, playBtn, nextBtn, repeatBtn, volLab, vol, duckLab);
    libCard.appendChild(ctrlRow);
    card.appendChild(libCard);
    drawList();

    /* فحص قبل البث + تسجيل + ريموت */
    const toolRow = el("div", "bb-row");
    const checkBtn = el("button", "", "✅ فحص قبل البث");
    checkBtn.addEventListener("click", async () => {
      const parts = [];
      try {
        const devices = await navigator.mediaDevices.enumerateDevices();
        parts.push("كاميرات: " + devices.filter((d) => d.kind === "videoinput").length);
        parts.push("مايكات: " + devices.filter((d) => d.kind === "audioinput").length);
      } catch (e) { parts.push("الأجهزة: مش مقروءة"); }
      parts.push("الكاميرا: " + (M.camStream ? "شغالة ✓" : "مش شغالة"));
      parts.push("المايك: " + (M.micStream ? (M.micMuted ? "مكتوم ⚠️" : "شغال ✓") : "مش شغال"));
      parts.push("الشاشة/اللعبة: " + (M.screenStream ? "شغالة ✓" : "مش مختارة"));
      parts.push("الميديا: " + M.items.length + " في القائمة");
      const conn = navigator.connection;
      parts.push("النت: " + (navigator.onLine
        ? "متصل" + (conn && conn.downlink ? " · حوالي " + conn.downlink + " Mbps" : "") + " ✓"
        : "مش متصل ⚠️"));
      say("فحص قبل البث — " + parts.join(" · "));
    });
    const recBtn = el("button", "", "⏺️ سجّل محليًا");
    recBtn.addEventListener("click", () => toggleRecord());
    function toggleRecord() {
      if (M.recorder && M.recorder.state !== "inactive") { M.recorder.stop(); return; }
      try {
        ensureAudio();
        const stream = canvas.captureStream(30);
        if (M.recordDest) M.recordDest.stream.getAudioTracks()
          .forEach((t) => stream.addTrack(t));
        M.recChunks = [];
        M.recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
        M.recorder.ondataavailable = (e) => { if (e.data.size) M.recChunks.push(e.data); };
        M.recorder.onstop = async () => {
          recBtn.textContent = "⏺️ سجّل محليًا";
          const blob = new Blob(M.recChunks, { type: "video/webm" });
          const name = "social-counter-live-" + new Date().toISOString().replace(/[:.]/g, "-") + ".webm";
          if (window.SCImportFiles) {
            try { await window.SCImportFiles([new File([blob], name, { type: "video/webm" })],
                    { source: "media-broadcast-recording" });
                  say("التسجيل اتحفظ في الاستوديو: " + name); return; } catch (e) {}
          }
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob); a.download = name; a.click();
          say("التسجيل نزل على جهازك: " + name);
        };
        M.recorder.start(1000);
        recBtn.textContent = "⏹️ وقّف التسجيل";
        say("التسجيل المحلي شغال — المشهد والصوت بيتسجلوا على جهازك.");
      } catch (e) { say("التسجيل ما بدأش: " + e.message); }
    }
    const remoteBtn = el("button", "", "📱 ريموت الموبايل");
    const remoteInfo = el("span", "hint", "");
    remoteBtn.addEventListener("click", async () => {
      if (!api.remoteStart) { say("الريموت متاح في نسخة سطح المكتب."); return; }
      try {
        const r = await api.remoteStart();
        remoteInfo.textContent = "افتح من موبايلك على نفس الشبكة: " + r.url;
        clearInterval(M.remoteTimer);
        M.remoteTimer = setInterval(async () => {
          if (!document.body.contains(card)) { clearInterval(M.remoteTimer); return; }
          const cmds = await api.remotePoll().catch(() => []);
          for (const c of cmds || []) handleCommand(c);
        }, 700);
        say("الريموت شغال — افتح الرابط من موبايلك على نفس شبكة الواي فاي.");
      } catch (e) { say("الريموت ما بدأش: " + e.message); }
    });
    toolRow.append(checkBtn, recBtn, remoteBtn, remoteInfo);
    card.appendChild(toolRow);
    card.appendChild(el("p", "hint",
      "اختصارات: مسافة تشغيل/إيقاف · N اللي بعده · P اللي قبله · 1–5 المشاهد · M كتم المايك · R تسجيل · Ctrl+Shift+A إظهار/إخفاء المساعد. " +
      "الإرسال الفعلي لمنصة بث لسه محتاج مفتاح المنصة وربط حسابها للتعليقات والإحصائيات."));

    function handleCommand(c) {
      if (c === "play") { if (mediaVideo.paused) togglePlay(); }
      else if (c === "pause") mediaVideo.pause();
      else if (c === "next") playIndex(Math.min(M.items.length - 1, M.index + 1));
      else if (c === "prev") playIndex(Math.max(0, M.index - 1));
      else if (c === "scene-camera") setScene("camera");
      else if (c === "scene-media") setScene("media");
      else if (c === "scene-both") setScene("both");
      else if (c === "scene-break") setScene("break");
      else if (c === "mute") toggleMute();
      else if (c === "alert") pushAlert("🎉 متابع جديد! أهلًا بيك");
    }
    card._scCommand = handleCommand;
    card._scTogglePlay = togglePlay;
    card._scToggleMute = toggleMute;
    card._scToggleRecord = toggleRecord;
    card._scSetScene = setScene;
    card._scPlayIndex = playIndex;
    return card;
  }

  /* اختصارات الكيبورد داخل الاستوديو */
  document.addEventListener("keydown", (e) => {
    const card = document.querySelector(".sc-media");
    if (!card || !card.offsetParent) return;
    const tag = (e.target && e.target.tagName) || "";
    if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) || e.ctrlKey || e.metaKey || e.altKey) return;
    const scenes = ["camera", "media", "both", "game", "break"];
    if (e.code === "Space") { e.preventDefault(); card._scTogglePlay(); }
    else if (e.key === "n" || e.key === "N") card._scCommand("next");
    else if (e.key === "p" || e.key === "P") card._scCommand("prev");
    else if (e.key === "m" || e.key === "M") card._scToggleMute();
    else if (e.key === "r" || e.key === "R") card._scToggleRecord();
    else if (["1", "2", "3", "4", "5"].includes(e.key)) card._scSetScene(scenes[Number(e.key) - 1]);
  });

  /* تركيب البطاقة داخل استوديو البث بعد رسمه */
  function install() {
    window.SCSections = window.SCSections || {};
    const original = window.SCSections.liveStudio;
    if (!original || original._scMediaWrapped) return;
    const wrapped = async function (panel) {
      await original(panel);
      if (!panel.querySelector(".sc-media")) panel.appendChild(renderMediaBroadcast(panel));
    };
    wrapped._scMediaWrapped = true;
    window.SCSections.liveStudio = wrapped;
  }
  install();
  const installTimer = setInterval(() => {
    install();
    if (window.SCSections && window.SCSections.liveStudio &&
        window.SCSections.liveStudio._scMediaWrapped) clearInterval(installTimer);
  }, 400);
  setTimeout(() => clearInterval(installTimer), 15000);
})();
