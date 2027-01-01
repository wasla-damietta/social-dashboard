/* v52 — Live Studio بواجهات متعددة (مستوحاة من FrameLab):
   بسيط / احترافي / عمودي. من v0.1.54 زر «بدء البث» بيبعت فعليًا:
   ستريم البرنامج (الكاميرا والمايك) بيروح للعملية الرئيسية، وهي
   تشغّل ffmpeg وتبعت RTMP للمنصات المفعّلة المحفوظة بمفاتيحها
   (المفاتيح مش بتوصل الواجهة دي). الشات هنا تجريبي محلي ومُعلَّم
   «تجريبي» لحد ما حسابات المنصات تتربط للتعليقات.
   المكسر مش جزء من الملف ده ومش بيتلمس: الزر بيبعت حدث
   'sc-open-mixer' والمكسر الحالي هو اللي يفتح لو محمّل. */
(function () {
  "use strict";

  var LS_LAYOUT = "sc-v52-live-layout";
  var LS_SCHEDULE = "sc-v52-live-schedule";
  var LS_TRANSITION = "sc-v52-live-transition";
  var LS_SOURCES = "sc-v52-live-sources";
  var LS_CHAT = "sc-v52-live-chat-visible";
  var LS_PANELS = "sc-v52-live-panels";

  var PLATFORMS = [
    { id: "youtube", name: "يوتيوب", icon: "▶️" },
    { id: "facebook", name: "فيسبوك", icon: "📘" },
    { id: "tiktok", name: "تيك توك", icon: "🎵" },
    { id: "twitch", name: "تويتش", icon: "🟣" },
    { id: "kick", name: "كيك", icon: "🟢" },
    { id: "x", name: "إكس", icon: "𝕏" }
  ];
  var SCENES = ["استعداد", "كاميرا رئيسية", "مشاركة شاشة", "استراحة BRB", "ميديا", "لعبة"];
  var DEFAULT_SOURCES = [
    { id: "camera", name: "📷 الكاميرا", visible: true, locked: false },
    { id: "mic", name: "🎙️ الميكروفون", visible: true, locked: false },
    { id: "screen", name: "🖥️ مشاركة الشاشة", visible: false, locked: false },
    { id: "logo", name: "🏷️ الشعار", visible: true, locked: true },
    { id: "ticker", name: "📰 شريط نصي", visible: true, locked: false },
    { id: "media", name: "🎬 ملف ميديا", visible: false, locked: false }
  ];

  function loadJSON(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function saveJSON(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* تخزين ممتلئ/ممنوع */ }
  }

  var S = {
    layout: "pro",
    stream: null, micStream: null, screenStream: null,
    activeKind: "camera", liveOn: false, liveStartedAt: 0, liveTimer: null, mediaUrl: "", mediaName: "", mediaKind: "",
    recorder: null,
    recChunks: [],
    recStartedAt: 0,
    recTimer: null,
    previewScene: "استعداد",
    programScene: "استعداد",
    sources: loadJSON(LS_SOURCES, null) || DEFAULT_SOURCES.slice(),
    chatFilter: "all",
    chatVisible: true,
    chat: [
      { platform: "youtube", user: "مشاهد تجريبي", text: "أهلًا! دي رسالة تجريبية محلية 👋", demo: true },
      { platform: "facebook", user: "متابع تجريبي", text: "الشات الموحّد هيجمع تعليقات المنصات هنا بعد ربط الحسابات.", demo: true },
      { platform: "tiktok", user: "زائر تجريبي", text: "جرّب فلتر المنصات فوق 👆", demo: true },
      { platform: "twitch", user: "لاعب تجريبي", text: "المشاهد والمصادر على الشمال جاهزة للتبديل.", demo: true }
    ],
    transition: loadJSON(LS_TRANSITION, { type: "Fade", duration: 500 }),
    schedule: loadJSON(LS_SCHEDULE, null)
  };
  try { S.chatVisible = localStorage.getItem(LS_CHAT) !== "0"; } catch (e) { /* تجاهل */ }
  try {
    var savedLayout = localStorage.getItem(LS_LAYOUT);
    if (["simple", "pro", "vertical"].indexOf(savedLayout) >= 0) S.layout = savedLayout;
  } catch (e) { /* تجاهل */ }
  if (!Array.isArray(S.sources) || !S.sources.length) S.sources = DEFAULT_SOURCES.slice();

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function btn(cls, text, onClick) {
    var b = el("button", cls, text);
    b.type = "button";
    if (onClick) b.addEventListener("click", onClick);
    return b;
  }
  function platformName(id) {
    for (var i = 0; i < PLATFORMS.length; i++) if (PLATFORMS[i].id === id) return PLATFORMS[i].name;
    return id;
  }

  function injectStyles() {
    if (document.getElementById("v52l-style")) return;
    var st = document.createElement("style");
    st.id = "v52l-style";
    st.textContent = [
      ".v52l-root{direction:rtl;text-align:right;font-family:inherit;color:#e8ecf4;background:linear-gradient(180deg,#0b1026,#12151d);border:1px solid #2a3040;border-radius:14px;padding:14px;box-sizing:border-box}",
      ".v52l-root *{box-sizing:border-box}",
      ".v52l-head{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:10px}",
      ".v52l-title{font-size:19px;font-weight:800;margin:0}",
      ".v52l-sub{font-size:12px;color:#9aa5ba;margin:2px 0 0}",
      /* تبويبات الواجهات فوق شاشة البث: شريط كامل العرض، واجهة واحدة بس ظاهرة */
      ".v52l-layouts{display:flex;gap:6px;background:#1b202c;border:1px solid #2a3040;border-bottom:3px solid #3b82f6;border-radius:12px 12px 0 0;padding:6px 6px 0;margin-bottom:12px;position:sticky;top:0;z-index:5}",
      ".v52l-layout-btn{flex:1;background:transparent;color:#c6cede;border:1px solid transparent;border-bottom:0;border-radius:9px 9px 0 0;padding:11px 14px;cursor:pointer;font-size:15px;font-weight:800}",
      ".v52l-layout-btn:hover{background:#232a3a}",
      ".v52l-layout-btn.v52l-on{background:#3b82f6;color:#fff;border-color:#3b82f6}",
      ".v52l-chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}",
      ".v52l-chip{display:inline-flex;gap:6px;align-items:center;background:#1b202c;border:1px solid #2a3040;border-radius:999px;padding:5px 11px;font-size:12px}",
      ".v52l-chip-status{color:#f5b544;font-weight:700}",
      ".v52l-grid{display:grid;grid-template-columns:240px minmax(0,1fr) 320px;gap:12px;align-items:start}",
      ".v52l-root.v52l-simple .v52l-grid{grid-template-columns:1fr}",
      ".v52l-root.v52l-simple .v52l-advanced{display:none}",
".v52l-root.v52l-vertical .v52l-grid{grid-template-columns:200px minmax(280px,420px) 280px;justify-content:center}",
      ".v52l-root.v52l-chat-hidden .v52l-grid{grid-template-columns:220px 1fr}",
      ".v52l-root.v52l-chat-hidden.v52l-vertical .v52l-grid{grid-template-columns:200px minmax(280px,420px);justify-content:center}",
      ".v52l-root.v52l-chat-hidden .v52l-chat-col{display:none}",
      ".v52l-card{background:#181c26;position:relative}",
      ".v52l-drag{cursor:grab;user-select:none}",
      ".v52l-drag:active{cursor:grabbing}",
      ".v52l-card.v52l-dragging{opacity:.45;outline:2px dashed #3b82f6}",
      ".v52l-card{background:#181c26;border:1px solid #2a3040;border-radius:12px;padding:11px;margin-bottom:12px}",
      ".v52l-card h4{margin:0 0 9px;font-size:14px}",
      ".v52l-panes{display:grid;grid-template-columns:1fr 1fr;gap:12px}",
      ".v52l-root.v52l-simple .v52l-panes{grid-template-columns:1fr}",
      ".v52l-root.v52l-vertical .v52l-panes{grid-template-columns:1fr}",
      ".v52l-pane{background:#0b0d12;border:2px solid #2a3040;border-radius:12px;overflow:hidden}",
      ".v52l-pane-program{border-color:#e5484d}",
      ".v52l-pane-preview{border-color:#46a758}",
      ".v52l-pane-head{display:flex;justify-content:space-between;align-items:center;padding:7px 10px;font-size:12px;font-weight:800;background:#181c26}",
      ".v52l-pane-program .v52l-pane-head{color:#ff8a8e}",
      ".v52l-pane-preview .v52l-pane-head{color:#7ee2a0}",
      ".v52l-stage{position:relative;aspect-ratio:16/9;background:radial-gradient(circle at 50% 35%,#232a3a,#0b0d12 75%)}",
      ".v52l-root.v52l-vertical .v52l-stage{aspect-ratio:9/16}",
      ".v52l-stage video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}",
      ".v52l-placeholder{position:absolute;inset:0;display:flex;flex-direction:column;gap:6px;align-items:center;justify-content:center;color:#8b96ad;font-size:13px;text-align:center;padding:12px}",
      ".v52l-placeholder-icon{font-size:38px}",
      ".v52l-scene-tag{position:absolute;bottom:8px;inset-inline-start:8px;background:rgba(0,0,0,.65);color:#fff;border-radius:7px;padding:3px 9px;font-size:12px;font-weight:700;z-index:2}",
      ".v52l-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}",
      ".v52l-btn{background:#232a3a;color:#e8ecf4;border:1px solid #39435a;border-radius:9px;padding:8px 14px;cursor:pointer;font-size:13px;font-weight:700}",
      ".v52l-btn:hover{background:#2b3449}",
      ".v52l-btn.v52l-primary{background:#3b82f6;border-color:#3b82f6;color:#fff}",
      ".v52l-btn.v52l-danger{background:#e5484d;border-color:#e5484d;color:#fff}",
      ".v52l-btn:disabled{opacity:.5;cursor:not-allowed}",
      ".v52l-go{flex:1;min-width:220px;font-size:20px;padding:16px;border-radius:12px;box-shadow:0 6px 22px rgba(229,72,77,.35)}",
      ".v52l-scene{display:block;width:100%;text-align:right;background:#1f2534;color:#e8ecf4;border:1px solid #2a3040;border-radius:9px;padding:9px 11px;margin-bottom:6px;cursor:pointer;font-size:13px;font-weight:700}",
      ".v52l-scene.v52l-on{border-color:#46a758;background:#1d2f24}",
      ".v52l-scene.v52l-live{border-color:#e5484d;background:#331d20}",
      ".v52l-scene small{display:block;color:#9aa5ba;font-weight:400;margin-top:2px}",
      ".v52l-source{display:flex;align-items:center;gap:4px;background:#1f2534;border:1px solid #2a3040;border-radius:9px;padding:6px 8px;margin-bottom:6px;font-size:13px}",
      ".v52l-source-name{flex:1;font-weight:700}",
      ".v52l-source.v52l-hidden-src .v52l-source-name{opacity:.45;text-decoration:line-through}",
      ".v52l-icon-btn{background:transparent;border:0;color:#c6cede;cursor:pointer;font-size:14px;padding:3px 5px;border-radius:6px}",
      ".v52l-icon-btn:hover{background:#2b3449}",
      ".v52l-icon-btn:disabled{opacity:.35;cursor:not-allowed}",
      ".v52l-tabs{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px}",
      ".v52l-tab{background:#1f2534;color:#c6cede;border:1px solid #2a3040;border-radius:999px;padding:4px 11px;cursor:pointer;font-size:12px;font-weight:700}",
      ".v52l-tab.v52l-on{background:#3b82f6;color:#fff;border-color:#3b82f6}",
      ".v52l-chat{height:230px;overflow-y:auto;background:#10131b;border:1px solid #2a3040;border-radius:9px;padding:8px;display:flex;flex-direction:column;gap:7px}",
      ".v52l-msg{font-size:13px;line-height:1.55;background:#1b202c;border-radius:8px;padding:6px 9px}",
      ".v52l-msg-user{font-weight:800}",
      ".v52l-badge{display:inline-block;background:#5b4a17;color:#ffd97a;border-radius:5px;padding:0 6px;font-size:10px;font-weight:800;margin-inline-start:5px;vertical-align:middle}",
      ".v52l-badge-plat{background:#26324d;color:#a9c6ff}",
      ".v52l-chat-form{display:flex;gap:6px;margin-top:8px}",
      ".v52l-input,.v52l-select{flex:1;min-width:0;background:#10131b;color:#e8ecf4;border:1px solid #39435a;border-radius:9px;padding:8px 10px;font-size:13px;font-family:inherit}",
      ".v52l-field{display:block;margin-bottom:8px;font-size:12px;color:#9aa5ba;font-weight:700}",
      ".v52l-field .v52l-input,.v52l-field .v52l-select{width:100%;margin-top:4px}",
      ".v52l-notice{display:none;background:#2b2413;border:1px solid #8a6d1f;color:#ffe1a1;border-radius:10px;padding:10px 12px;font-size:13px;line-height:1.7;margin-top:10px}",
      ".v52l-notice.v52l-show{display:block}",
      ".v52l-status{font-size:12px;color:#9aa5ba;margin-top:8px;min-height:16px}",
      ".v52l-capture-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-top:10px}",
      ".v52l-capture-item{background:#1f2534;color:#e8ecf4;border:1px solid #39435a;border-radius:9px;padding:7px;cursor:pointer;text-align:right}",
      ".v52l-capture-item img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px;display:block;margin-bottom:5px}",
      ".v52l-stage img.v52l-media-img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}",
      ".v52l-plat-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;background:#1f2534;border:1px solid #2a3040;border-radius:9px;padding:8px 10px;margin-bottom:6px;font-size:13px}",
      ".v52l-plat-need{color:#f5b544;font-size:12px;font-weight:700}",
      ".v52l-range{flex:1;accent-color:#3b82f6}",
      ".v52l-saved{background:#1d2f24;border:1px solid #2f5b3d;border-radius:9px;padding:8px 10px;font-size:13px;line-height:1.7;margin-top:8px}",
      "@keyframes v52l-fade{from{opacity:.15}to{opacity:1}}",
      "@keyframes v52l-slide{from{transform:translateX(-28px);opacity:.3}to{transform:none;opacity:1}}",
      ".v52l-anim-fade{animation:v52l-fade var(--v52l-dur,500ms) ease}",
      ".v52l-anim-slide{animation:v52l-slide var(--v52l-dur,500ms) ease}",
      "@media (max-width:980px){.v52l-grid,.v52l-root.v52l-vertical .v52l-grid{grid-template-columns:1fr}.v52l-panes{grid-template-columns:1fr}}"
    ].join("\n");
    document.head.appendChild(st);
  }

  function render(host) {
    if (!host) return;
    injectStyles();
    host.textContent = "";

    var root = el("div", "v52l-root v52l-" + S.layout + (S.chatVisible ? "" : " v52l-chat-hidden"));
    root.dir = "rtl";
    root.lang = "ar";
    host.appendChild(root);

    /* ---------- الترويسة + مبدّل الواجهات ---------- */
    var head = el("div", "v52l-head");
    var titleBox = el("div");
    titleBox.appendChild(el("h3", "v52l-title", "🔴 استوديو البث المباشر"));
    titleBox.appendChild(el("p", "v52l-sub",
      "واجهات متعددة زي FrameLab — اختار اللي يناسبك، واختيارك بيتحفظ. البث الخارجي فعلي للمنصات المفعّلة بمفتاح بث محفوظ."));
    head.appendChild(titleBox);
    var chatToggle = btn("v52l-btn", S.chatVisible ? "💬 إخفاء الشات" : "💬 إظهار الشات", function () {
      S.chatVisible = !S.chatVisible;
      try { localStorage.setItem(LS_CHAT, S.chatVisible ? "1" : "0"); } catch (e) { /* تجاهل */ }
      render(host);
    });
    chatToggle.id = "v52l-chat-toggle";
    chatToggle.setAttribute("aria-pressed", S.chatVisible ? "true" : "false");
    head.appendChild(chatToggle);

    root.appendChild(head);

    /* تبويبات فوق شاشة البث: تختار واجهة واحدة، والباقي مش بيظهر تحتها */
    var layouts = el("div", "v52l-layouts");
    layouts.setAttribute("role", "tablist");
    layouts.setAttribute("aria-label", "واجهات البث — اختار واجهة واحدة");
    [["simple", "🟢 بسيط"], ["pro", "📺 احترافي"], ["vertical", "📱 عمودي"]].forEach(function (pair) {
      var selected = S.layout === pair[0];
      var b = btn("v52l-layout-btn" + (selected ? " v52l-on" : ""), pair[1], function () {
        if (S.layout === pair[0]) return;
        S.layout = pair[0];
        try { localStorage.setItem(LS_LAYOUT, S.layout); } catch (e) { /* تجاهل */ }
        render(host); /* الستريم محفوظ في الحالة وبيتركّب تاني */
      });
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", selected ? "true" : "false");
      b.setAttribute("data-layout", pair[0]);
      b.id = "v52l-tab-" + pair[0];
      layouts.appendChild(b);
    });
    root.appendChild(layouts);
    root.setAttribute("data-active-layout", S.layout);

    /* ---------- شرائح المنصات (حالة صادقة) ---------- */
    var chips = el("div", "v52l-chips");
    var chipStatus = {};
    PLATFORMS.forEach(function (p) {
      var chip = el("span", "v52l-chip");
      chip.appendChild(el("span", "", p.icon + " " + p.name));
      chipStatus[p.id] = el("span", "v52l-chip-status", "⚪ بنتحقق من الربط…");
      chip.appendChild(chipStatus[p.id]);
      chips.appendChild(chip);
    });
    root.appendChild(chips);
    /* حالة الربط الحقيقية من الإعدادات المحفوظة (مقنّعة، من غير مفاتيح) */
    var platRowStatus = {};
    function refreshPlatformStatus() {
      if (!window.api || !window.api.sidecarCall) return;
      window.api.sidecarCall("/big-batch", "GET").then(function (r) {
        var targets = (r && r.ok && r.state && r.state.live &&
          r.state.live.targets) || [];
        PLATFORMS.forEach(function (p) {
          var t = null;
          targets.forEach(function (x) { if (x.platform === p.id) t = x; });
          var text = !t ? "⚪ يحتاج إعداد: مفتاح بث"
            : t.status !== "ready-to-connect" ? "🟡 محتاج رابط + مفتاح بث"
            : t.enabled ? "🟢 مفعّلة وجاهزة للبث الفعلي"
            : "⚪ مربوطة بس مش مفعّلة";
          if (chipStatus[p.id]) chipStatus[p.id].textContent = text;
          if (platRowStatus[p.id]) platRowStatus[p.id].textContent = text;
        });
      }).catch(function () { /* المحرك لسه بيقوم */ });
    }

    var notice = el("div", "v52l-notice");
    notice.setAttribute("role", "alert");
    var status = el("p", "v52l-status", "");
    status.setAttribute("aria-live", "polite");
    function say(text) { status.textContent = text; }
    function warn(text) { notice.textContent = text; notice.classList.add("v52l-show"); }

    /* ---------- الشبكة الرئيسية ---------- */
    var grid = el("div", "v52l-grid");
    root.appendChild(grid);

    /* عمود المشاهد والمصادر */
    var sideCol = el("div", "v52l-advanced"); sideCol.dataset.panelParent = "side";
    grid.appendChild(sideCol);

    var scenesCard = el("div", "v52l-card");
    scenesCard.appendChild(el("h4", "", "🎬 المشاهد الجاهزة"));
    var sceneList = el("div");
    scenesCard.appendChild(sceneList);
    sideCol.appendChild(scenesCard);

    var sourcesCard = el("div", "v52l-card");
    sourcesCard.appendChild(el("h4", "", "🧩 المصادر"));
    sourcesCard.appendChild(el("p", "v52l-sub", "👁️ إظهار/إخفاء · 🔒 قفل · ⬆️⬇️ ترتيب الطبقات. الترتيب بيتحفظ."));
    var sourceList = el("div");
    sourcesCard.appendChild(sourceList);
    sideCol.appendChild(sourcesCard);

    /* عمود المعاينة والبرنامج */
    var mainCol = el("div"); mainCol.dataset.panelParent = "main";
    grid.appendChild(mainCol);

    var panes = el("div", "v52l-panes");
    mainCol.appendChild(panes);

    function makePane(kind, label) {
      var pane = el("div", "v52l-pane v52l-pane-" + kind);
      var ph = el("div", "v52l-pane-head");
      ph.appendChild(el("span", "", label));
      var sceneName = el("span", "", "");
      ph.appendChild(sceneName);
      pane.appendChild(ph);
      var stage = el("div", "v52l-stage");
      var video = document.createElement("video");
      video.autoplay = true;
      video.playsInline = true;
      video.muted = true; /* منع الصدى؛ الصوت بيروح للمكسر الحالي */
      stage.appendChild(video);
      var img = document.createElement("img"); img.className = "v52l-media-img"; img.alt = ""; img.style.display = "none";
      stage.appendChild(img);
      var ph2 = el("div", "v52l-placeholder");
      ph2.appendChild(el("div", "v52l-placeholder-icon", kind === "program" ? "📺" : "🎥"));
      ph2.appendChild(el("div", "", kind === "program"
        ? "البرنامج فاضي — شغّل الكاميرا في المعاينة وبعدين انقلها هنا."
        : "لسه مفيش كاميرا — دوس «تشغيل الكاميرا» تحت."));
      stage.appendChild(ph2);
      var tag = el("span", "v52l-scene-tag", "");
      stage.appendChild(tag);
      pane.appendChild(stage);
      panes.appendChild(pane);
      return { pane: pane, stage: stage, video: video, img: img, placeholder: ph2, sceneName: sceneName, tag: tag };
    }
    var preview = makePane("preview", "🟢 المعاينة Preview");
    var program = makePane("program", "🔴 البرنامج Program");

    function activeStream() {
      return S.activeKind === "screen" ? S.screenStream :
        S.activeKind === "camera" ? S.stream : null;
    }
    function attachStream() {
      var stream = activeStream();
      [preview, program].forEach(function (p) {
        var showMedia = S.activeKind === "media" && S.mediaUrl;
        p.video.srcObject = stream || null;
        p.video.src = (!stream && showMedia && S.mediaKind !== "image") ? S.mediaUrl : "";
        p.video.controls = Boolean(showMedia && S.mediaKind !== "image");
        p.video.muted = S.activeKind === "camera";
        p.img.src = (showMedia && S.mediaKind === "image") ? S.mediaUrl : "";
        p.img.style.display = (showMedia && S.mediaKind === "image") ? "block" : "none";
        p.placeholder.style.display = (stream || showMedia) ? "none" : "flex";
        if ((stream || showMedia) && p.video.play) p.video.play().catch(function () {});
      });
      preview.sceneName.textContent = S.previewScene;
      program.sceneName.textContent = S.programScene;
      preview.tag.textContent = "🎬 " + S.previewScene;
      program.tag.textContent = "🔴 " + S.programScene;
    }

    function renderScenes() {
      sceneList.textContent = "";
      SCENES.forEach(function (name) {
        var b = btn("v52l-scene" +
          (name === S.programScene ? " v52l-live" : name === S.previewScene ? " v52l-on" : ""), "", function () {
          S.previewScene = name;
          renderScenes();
          attachStream();
          say("المشهد «" + name + "» جاهز في المعاينة — دوس «نقل للبرنامج» عشان يطلع على الهواء المحلي.");
        });
        b.appendChild(el("span", "", name));
        b.appendChild(el("small", "",
          name === S.programScene ? "على البرنامج دلوقتي" :
          name === S.previewScene ? "في المعاينة — جاهز للنقل" : "دوس للتجهيز في المعاينة"));
        sceneList.appendChild(b);
      });
    }

    function renderSources() {
      sourceList.textContent = "";
      S.sources.forEach(function (src, i) {
        var row = el("div", "v52l-source" + (src.visible ? "" : " v52l-hidden-src"));
        row.appendChild(el("span", "v52l-source-name", src.name));
        var eye = btn("v52l-icon-btn", src.visible ? "👁️" : "🙈", function () {
          if (src.locked) { say("المصدر «" + src.name + "» مقفول — افتح القفل الأول."); return; }
          src.visible = !src.visible;
          saveJSON(LS_SOURCES, S.sources);
          renderSources();
          say(src.visible ? "المصدر ظاهر." : "المصدر مخفي من المشهد.");
        });
        eye.title = src.visible ? "إخفاء" : "إظهار";
        var lock = btn("v52l-icon-btn", src.locked ? "🔒" : "🔓", function () {
          src.locked = !src.locked;
          saveJSON(LS_SOURCES, S.sources);
          renderSources();
        });
        lock.title = src.locked ? "فتح القفل" : "قفل";
        var up = btn("v52l-icon-btn", "⬆️", function () { move(i, -1); });
        up.title = "طبقة أعلى";
        up.disabled = i === 0 || src.locked;
        var down = btn("v52l-icon-btn", "⬇️", function () { move(i, 1); });
        down.title = "طبقة أقل";
        down.disabled = i === S.sources.length - 1 || src.locked;
        row.appendChild(eye); row.appendChild(lock); row.appendChild(up); row.appendChild(down);
        sourceList.appendChild(row);
      });
    }
    function move(i, dir) {
      var j = i + dir;
      if (j < 0 || j >= S.sources.length) return;
      var tmp = S.sources[i]; S.sources[i] = S.sources[j]; S.sources[j] = tmp;
      saveJSON(LS_SOURCES, S.sources);
      renderSources();
    }

    /* أزرار الكاميرا والنقل والانتقال */
    var controls = el("div", "v52l-card");
    mainCol.appendChild(controls);

    var camSel = el("select", "v52l-select"); camSel.setAttribute("aria-label", "الكاميرا");
    var micSel = el("select", "v52l-select"); micSel.setAttribute("aria-label", "المايك");
    function fillDevices(sel, list, label) {
      var current = sel.value; sel.textContent = "";
      if (!list.length) { var o = el("option", "", "مفيش " + label + " ظاهر"); o.value = ""; sel.appendChild(o); }
      list.forEach(function (d, i) {
        var o = el("option", "", d.label || (label + " " + (i + 1)));
        o.value = d.deviceId; o.selected = d.deviceId === current; sel.appendChild(o);
      });
    }
    function refreshDevices() {
      return window.SCMedia.listDevices().then(function (listed) {
        fillDevices(camSel, listed.cameras, "كاميرا");
        fillDevices(micSel, listed.mics, "مايك");
        say("الأجهزة: " + listed.cameras.length + " كاميرا و" + listed.mics.length +
          " مايك. لو الاسم فاضي شغّل الكاميرا/المايك مرة عشان ويندوز يسمح بقراءة الأسماء.");
      }).catch(function (e) { warn(window.SCMedia.explain(e, "camera")); });
    }
    var camBtn = btn("v52l-btn v52l-primary", S.stream ? "⏹️ إيقاف الكاميرا" : "🎥 تشغيل الكاميرا", function () {
      if (S.stream) { stopCamera(); return; }
      camBtn.disabled = true; camBtn.textContent = "⏳ بنفتح الكاميرا…";
      window.SCMedia.getCamera(camSel.value).then(function (stream) {
        S.stream = stream; S.activeKind = "camera"; S.previewScene = "كاميرا رئيسية";
        camBtn.disabled = false; camBtn.textContent = "⏹️ إيقاف الكاميرا";
        notice.classList.remove("v52l-show"); attachStream(); renderScenes(); refreshDevices();
        say("الكاميرا شغالة في المعاينة والبرنامج.");
      }).catch(function (e) {
        camBtn.disabled = false; camBtn.textContent = "🎥 تشغيل الكاميرا";
        warn(window.SCMedia.explain(e, "camera"));
      });
    });
    function stopCamera() {
      if (window.SCRtmp && window.SCRtmp.isLive()) window.SCRtmp.stop();
      if (S.recorder && S.recorder.state !== "inactive") S.recorder.stop();
      window.SCMedia.stop(S.stream); S.stream = null;
      if (S.activeKind === "camera") S.activeKind = S.screenStream ? "screen" : "media";
      camBtn.textContent = "🎥 تشغيل الكاميرا"; attachStream(); say("الكاميرا وقفت.");
    }
    var micBtn = btn("v52l-btn", S.micStream ? "⏹️ إيقاف المايك" : "🎙️ تشغيل المايك", function () {
      if (S.micStream) {
        window.SCMedia.stop(S.micStream); S.micStream = null;
        micBtn.textContent = "🎙️ تشغيل المايك"; say("المايك وقف."); return;
      }
      micBtn.disabled = true; micBtn.textContent = "⏳ بنفتح المايك…";
      window.SCMedia.getMic(micSel.value).then(function (stream) {
        S.micStream = stream; micBtn.disabled = false; micBtn.textContent = "⏹️ إيقاف المايك";
        notice.classList.remove("v52l-show"); refreshDevices();
        say("المايك شغال لوحده، حتى لو الكاميرا مقفولة.");
      }).catch(function (e) {
        micBtn.disabled = false; micBtn.textContent = "🎙️ تشغيل المايك";
        warn(window.SCMedia.explain(e, "mic"));
      });
    });
    var capGrid = el("div", "v52l-capture-grid");
    var screenBtn = btn("v52l-btn v52l-primary", "🖥️🎮 اختار شاشة أو لعبة أو نافذة", function () {
      var api = window.api || {};
      if (!api.captureSources) {
        window.SCMedia.getDisplay(api, "").then(showScreen)
          .catch(function (e) { warn(window.SCMedia.explain(e, "screen")); });
        return;
      }
      screenBtn.disabled = true; screenBtn.textContent = "⏳ بنجيب الشاشات والنوافذ…";
      api.captureSources().then(function (sources) {
        screenBtn.disabled = false; screenBtn.textContent = "🖥️🎮 اختار شاشة أو لعبة أو نافذة";
        capGrid.textContent = "";
        if (!sources || !sources.length) {
          warn("مفيش شاشة أو نافذة ظاهرة. شغّل اللعبة وخليها مش مصغّرة، وبعدين دوس تاني."); return;
        }
        sources.forEach(function (src) {
          var b = btn("v52l-capture-item", "", function () {
            window.SCMedia.stop(S.screenStream);
            window.SCMedia.getDisplay(api, src.id).then(function (stream) { showScreen(stream, src.name); })
              .catch(function (e) { warn(window.SCMedia.explain(e, "screen")); });
          });
          if (src.thumbnail) { var im = el("img"); im.src = src.thumbnail; im.alt = ""; b.appendChild(im); }
          b.appendChild(el("span", "", (src.kind === "screen" ? "🖥️ " : "🎮 ") + src.name));
          capGrid.appendChild(b);
        });
        say("اختار الشاشة أو نافذة اللعبة من الصور اللي تحت.");
      }).catch(function (e) {
        screenBtn.disabled = false; screenBtn.textContent = "🖥️🎮 اختار شاشة أو لعبة أو نافذة";
        warn(window.SCMedia.explain(e, "screen"));
      });
    });
    function showScreen(stream, name) {
      S.screenStream = stream; S.activeKind = "screen";
      S.previewScene = "مشاركة شاشة"; notice.classList.remove("v52l-show");
      attachStream(); renderScenes();
      say("«" + (name || "الشاشة") + "» شغالة" +
        (stream.getAudioTracks().length ? " ومعاها صوتها." : " من غير صوت نظام."));
      stream.getVideoTracks().forEach(function (t) {
        t.onended = function () { if (S.screenStream === stream) { S.screenStream = null; attachStream(); } };
      });
    }
    var fileInput = el("input"); fileInput.type = "file";
    fileInput.accept = "video/*,audio/*,image/*"; fileInput.hidden = true;
    fileInput.addEventListener("change", function () {
      var f = fileInput.files && fileInput.files[0]; fileInput.value = "";
      if (!f) return;
      if (S.mediaUrl) URL.revokeObjectURL(S.mediaUrl);
      S.mediaUrl = URL.createObjectURL(f); S.mediaName = f.name;
      S.mediaKind = f.type.indexOf("image/") === 0 ? "image" :
        f.type.indexOf("audio/") === 0 ? "audio" : "video";
      S.activeKind = "media"; S.previewScene = "ميديا";
      notice.classList.remove("v52l-show"); attachStream(); renderScenes();
      say("المحتوى «" + f.name + "» شغال على شاشة البث.");
    });
    var mediaBtn = btn("v52l-btn", "🎬 ضيف محتوى من الجهاز", function () { fileInput.click(); });
    controls.addEventListener("dragover", function (e) { e.preventDefault(); });
    controls.addEventListener("drop", function (e) {
      e.preventDefault();
      var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f && /^(video|audio|image)\//.test(f.type)) {
        fileInput.files = e.dataTransfer.files;
        fileInput.dispatchEvent(new Event("change"));
      } else warn("اسحب فيديو أو صورة أو ملف صوت بس.");
    });

    var takeBtn = btn("v52l-btn", "⇄ نقل للبرنامج (TAKE)", function () {
      S.programScene = S.previewScene;
      var type = S.transition.type;
      program.stage.style.setProperty("--v52l-dur", S.transition.duration + "ms");
      program.stage.classList.remove("v52l-anim-fade", "v52l-anim-slide");
      if (type === "Fade" || type === "Slide") {
        void program.stage.offsetWidth; /* إعادة تشغيل الأنيميشن */
        program.stage.classList.add(type === "Fade" ? "v52l-anim-fade" : "v52l-anim-slide");
      }
      renderScenes();
      attachStream();
      say("المشهد «" + S.programScene + "» بقى على البرنامج بانتقال " + type +
        (type === "Cut" ? " (فوري)." : " خلال " + S.transition.duration + " مللي ثانية."));
    });

    var transSelect = el("select", "v52l-select");
    transSelect.setAttribute("aria-label", "نوع الانتقال");
    ["Fade", "Cut", "Slide"].forEach(function (t) {
      var o = el("option", "", t === "Fade" ? "Fade — تلاشي" : t === "Cut" ? "Cut — قطع فوري" : "Slide — انزلاق");
      o.value = t;
      if (S.transition.type === t) o.selected = true;
      transSelect.appendChild(o);
    });
    var durRange = el("input", "v52l-range");
    durRange.type = "range"; durRange.min = "0"; durRange.max = "2000"; durRange.step = "100";
    durRange.value = String(S.transition.duration);
    durRange.setAttribute("aria-label", "مدة الانتقال بالمللي ثانية");
    var durLabel = el("span", "", S.transition.duration + "ms");
    function saveTransition() {
      S.transition = { type: transSelect.value, duration: Number(durRange.value) };
      durLabel.textContent = S.transition.duration + "ms";
      saveJSON(LS_TRANSITION, S.transition);
    }
    transSelect.addEventListener("change", saveTransition);
    durRange.addEventListener("input", saveTransition);

    var transRow = el("div", "v52l-row");
    transRow.appendChild(el("span", "", "🎞️ الانتقال:"));
    transRow.appendChild(transSelect);
    transRow.appendChild(durRange);
    transRow.appendChild(durLabel);

    var devRow = el("div", "v52l-row");
    devRow.appendChild(camSel); devRow.appendChild(micSel);
    devRow.appendChild(btn("v52l-btn", "🔄 تحديث الأجهزة", refreshDevices));
    controls.appendChild(devRow);
    var camRow = el("div", "v52l-row");
    camRow.appendChild(camBtn); camRow.appendChild(micBtn);
    camRow.appendChild(screenBtn); camRow.appendChild(mediaBtn);
    camRow.appendChild(takeBtn); camRow.appendChild(fileInput);
    controls.appendChild(camRow);
    controls.appendChild(capGrid);
    refreshDevices();
    controls.appendChild(transRow);

    /* بدء البث الخارجي الفعلي + تسجيل + المكسر الحالي */
    var goRow = el("div", "v52l-row");
    var broadcasting = false;
    function setBroadcastUi(on) {
      broadcasting = on;
      S.liveOn = on;
      if (on) {
        S.liveStartedAt = Date.now();
        clearInterval(S.liveTimer);
        S.liveTimer = setInterval(function () {
          var sec = Math.floor((Date.now() - S.liveStartedAt) / 1000);
          goBtn.textContent = "⏹️ إنهاء البث " +
            String(Math.floor(sec / 60)).padStart(2, "0") + ":" +
            String(sec % 60).padStart(2, "0");
        }, 500);
      } else {
        clearInterval(S.liveTimer);
        goBtn.textContent = "🔴 بدء البث المباشر";
      }
    }
    var goBtn = btn("v52l-btn v52l-danger v52l-go", "🔴 بدء البث المباشر", async function () {
      if (broadcasting || (window.SCRtmp && window.SCRtmp.isLive())) {
        goBtn.disabled = true;
        say("بنوقف البث الخارجي…");
        try { await window.SCRtmp.stop(); } catch (e) { /* الحالة هتوصل */ }
        goBtn.disabled = false;
        setBroadcastUi(false);
        say("البث الخارجي وقف.");
        return;
      }
      var source = activeStream();
      if (!source && S.activeKind === "media" && S.mediaUrl &&
          program.video.captureStream) {
        try { source = program.video.captureStream(); } catch (e) { source = null; }
      }
      if (!source) {
        warn("مفيش مصدر صورة شغال — شغّل الكاميرا أو اختار شاشة/لعبة/نافذة أو ضيف ميديا الأول، وبعدين ابدأ البث. " +
          "البث بيروح للمنصات المفعّلة بمفتاح بث محفوظ من استوديو البث (كروت ربط منصات البث).");
        return;
      }
      if (S.micStream && !source.getAudioTracks().length) {
        source = new MediaStream(source.getVideoTracks()
          .concat(S.micStream.getAudioTracks()));
      }
      if (!window.SCRtmp) {
        warn("البث الخارجي محتاج نسخة التطبيق المكتبية (Electron) عشان ffmpeg يشتغل.");
        return;
      }
      goBtn.disabled = true;
      notice.classList.remove("v52l-show");
      say("بنبدأ البث الخارجي الفعلي…");
      try {
        var result = await window.SCRtmp.start(source, {
          sourceLabel: "واجهات البث الاحترافية — " + S.programScene,
          onStatus: function (state) { if (state.message) say(state.message); },
        });
        if (result && result.ok) {
          setBroadcastUi(true);
          say(result.message || "بنوصّل بمنصات البث المفعّلة…");
        } else {
          warn((result && result.message) || "البث الخارجي ما بدأش.");
          if (ffmpegBox && ffmpegBox.refresh) ffmpegBox.refresh();
        }
      } catch (e) {
        warn("مقدرناش نبدأ البث الخارجي: " + e.message);
      } finally {
        goBtn.disabled = false;
      }
    });
    goBtn.id = "v52l-start-broadcast";
    goBtn.setAttribute("aria-label", "بدء البث المباشر");
    var ffmpegBox = window.SCRtmp ? window.SCRtmp.ffmpegStatusElement(
      function (state) { if (state.message) say(state.message); }) : null;
    if (window.SCRtmp) {
      window.SCRtmp.onState(function (state) {
        if (!document.body.contains(root)) return;
        if (state.message) say(state.message);
        if (state.state === "live") setBroadcastUi(true);
        if (state.state === "error" || state.state === "stopped") {
          setBroadcastUi(false);
          refreshPlatformStatus();
        }
      });
    }
    var recBtn = btn("v52l-btn", "⏺️ تسجيل محلي", function () {
      if (S.recorder && S.recorder.state === "recording") { S.recorder.stop(); return; }
      if (!activeStream()) {
        warn("التسجيل محتاج كاميرا أو شاشة/لعبة شغالة الأول.");
        return;
      }
      if (typeof MediaRecorder === "undefined") {
        warn("التسجيل (MediaRecorder) غير مدعوم في البيئة دي.");
        return;
      }
      try {
        S.recChunks = [];
        S.recorder = new MediaRecorder(activeStream());
      } catch (e) {
        warn("مقدرناش نبدأ التسجيل: " + e.message);
        return;
      }
      S.recorder.ondataavailable = function (ev) { if (ev.data && ev.data.size) S.recChunks.push(ev.data); };
      S.recorder.onstop = function () {
        clearInterval(S.recTimer); clearInterval(S.liveTimer); S.liveOn = false;
        recBtn.textContent = "⏺️ تسجيل محلي";
        var blob = new Blob(S.recChunks, { type: S.recorder.mimeType || "video/webm" });
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "live-record-" + new Date().toISOString().replace(/[:.]/g, "-") + ".webm";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        say("التسجيل خلص ونزل على جهازك (" + Math.round(blob.size / 1024) + " كيلوبايت).");
      };
      S.recorder.start(1000);
      S.recStartedAt = Date.now();
      recBtn.textContent = "⏹️ إيقاف التسجيل 00:00";
      S.recTimer = setInterval(function () {
        var s = Math.floor((Date.now() - S.recStartedAt) / 1000);
        recBtn.textContent = "⏹️ إيقاف التسجيل " +
          String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
      }, 500);
      say("التسجيل المحلي شغال من ستريم المعاينة…");
    });
    /* المكسر الحالي برّه الملف ده تمامًا — مجرد حدث */
    var mixerBtn = btn("v52l-btn", "🎚️ يفتح المكسر الحالي", function () {
      window.dispatchEvent(new CustomEvent("sc-open-mixer", { detail: { source: "v52-live" } }));
      say("بعتنا طلب فتح المكسر الحالي (sc-open-mixer) — لو المكسر محمّل في التطبيق هيفتح، وهو مش جزء من الواجهة دي.");
    });
    goRow.appendChild(goBtn);
    goRow.appendChild(recBtn);
    goRow.appendChild(mixerBtn);
    controls.insertBefore(goRow, transRow);
    if (ffmpegBox) controls.appendChild(ffmpegBox);
    controls.appendChild(notice);
    controls.appendChild(status);

    /* عمود الشات الموحّد */
    var chatCol = el("div", "v52l-advanced v52l-chat-col"); chatCol.dataset.panelParent = "chat";
    grid.appendChild(chatCol);
    var chatCard = el("div", "v52l-card");
    chatCard.appendChild(el("h4", "", "💬 الشات الموحّد"));
    chatCard.appendChild(el("p", "v52l-sub",
      "الرسائل اللي تحت تجريبية محلية ومُعلَّمة «تجريبي» — تعليقات المنصات الحقيقية هتظهر بعد ربط الحسابات."));
    var tabs = el("div", "v52l-tabs");
    var chatBox = el("div", "v52l-chat");
    chatBox.setAttribute("aria-live", "polite");

    function renderChat() {
      chatBox.textContent = "";
      var shown = S.chat.filter(function (m) {
        return S.chatFilter === "all" || m.platform === S.chatFilter;
      });
      if (!shown.length) {
        chatBox.appendChild(el("div", "v52l-msg", "مفيش رسائل للفلتر ده لسه."));
      }
      shown.forEach(function (m) {
        var row = el("div", "v52l-msg");
        var head2 = el("div");
        head2.appendChild(el("span", "v52l-msg-user", m.user));
        head2.appendChild(el("span", "v52l-badge v52l-badge-plat", platformName(m.platform)));
        if (m.demo) head2.appendChild(el("span", "v52l-badge", "تجريبي"));
        row.appendChild(head2);
        row.appendChild(el("div", "", m.text));
        chatBox.appendChild(row);
      });
      chatBox.scrollTop = chatBox.scrollHeight;
    }
    function renderTabs() {
      tabs.textContent = "";
      [{ id: "all", name: "الكل" }].concat(PLATFORMS).forEach(function (p) {
        var t = btn("v52l-tab" + (S.chatFilter === p.id ? " v52l-on" : ""), p.name, function () {
          S.chatFilter = p.id;
          renderTabs();
          renderChat();
        });
        tabs.appendChild(t);
      });
    }
    var chatForm = el("div", "v52l-chat-form");
    var chatInput = el("input", "v52l-input");
    chatInput.type = "text";
    chatInput.placeholder = "اكتب رسالة محلية للتجربة…";
    chatInput.setAttribute("aria-label", "رسالة شات محلية");
    function sendChat() {
      var text = chatInput.value.trim();
      if (!text) return;
      S.chat.push({
        platform: S.chatFilter === "all" ? "youtube" : S.chatFilter,
        user: "أنت (محلي)", text: text, demo: true
      });
      chatInput.value = "";
      renderChat();
      say("الرسالة اتضافت محليًا بس — مش بتتبعت لأي منصة لحد ربط الحسابات.");
    }
    chatInput.addEventListener("keydown", function (ev) { if (ev.key === "Enter") sendChat(); });
    chatForm.appendChild(chatInput);
    chatForm.appendChild(btn("v52l-btn v52l-primary", "إرسال", sendChat));
    chatCard.appendChild(tabs);
    chatCard.appendChild(chatBox);
    chatCard.appendChild(chatForm);
    chatCol.appendChild(chatCard);

    /* ---------- جدولة البث الجاي + إدارة المنصات ---------- */
    var bottom = el("div", "v52l-panes v52l-advanced"); bottom.dataset.panelParent = "bottom";
    bottom.style.marginTop = "12px";
    root.appendChild(bottom);

    var schedCard = el("div", "v52l-card");
    schedCard.appendChild(el("h4", "", "🗓️ جدولة البث الجاي"));
    var fTitle = el("label", "v52l-field", "عنوان البث");
    var inTitle = el("input", "v52l-input"); inTitle.type = "text";
    inTitle.placeholder = "مثال: لايف أسئلة وأجوبة";
    fTitle.appendChild(inTitle);
    var fWhen = el("label", "v52l-field", "المعاد");
    var inWhen = el("input", "v52l-input"); inWhen.type = "datetime-local";
    fWhen.appendChild(inWhen);
    var fPlat = el("label", "v52l-field", "المنصة");
    var inPlat = el("select", "v52l-select");
    PLATFORMS.forEach(function (p) {
      var o = el("option", "", p.icon + " " + p.name); o.value = p.id; inPlat.appendChild(o);
    });
    fPlat.appendChild(inPlat);
    if (S.schedule) {
      inTitle.value = S.schedule.title || "";
      inWhen.value = S.schedule.when || "";
      inPlat.value = S.schedule.platform || "youtube";
    }
    var savedBox = el("div");
    function renderSaved() {
      savedBox.textContent = "";
      if (!S.schedule) return;
      var when = S.schedule.when ? new Date(S.schedule.when) : null;
      var box = el("div", "v52l-saved",
        "📌 البث المجدول: «" + (S.schedule.title || "بدون عنوان") + "» على " +
        platformName(S.schedule.platform) +
        (when && !isNaN(when) ? " — " + when.toLocaleString("ar-EG") : "") +
        " (محفوظ على الجهاز؛ النشر على المنصة محتاج ربط حسابها).");
      savedBox.appendChild(box);
    }
    var schedRow = el("div", "v52l-row");
    schedRow.appendChild(btn("v52l-btn v52l-primary", "💾 حفظ الجدولة", function () {
      if (!inTitle.value.trim() || !inWhen.value) {
        warn("اكتب عنوان البث واختار المعاد الأول عشان الجدولة تتحفظ.");
        return;
      }
      S.schedule = { title: inTitle.value.trim(), when: inWhen.value, platform: inPlat.value };
      saveJSON(LS_SCHEDULE, S.schedule);
      notice.classList.remove("v52l-show");
      renderSaved();
      say("الجدولة اتحفظت على الجهاز.");
    }));
    schedRow.appendChild(btn("v52l-btn", "🗑️ مسح الجدولة", function () {
      S.schedule = null;
      try { localStorage.removeItem(LS_SCHEDULE); } catch (e) { /* تجاهل */ }
      inTitle.value = ""; inWhen.value = "";
      renderSaved();
      say("الجدولة اتمسحت.");
    }));
    schedCard.appendChild(fTitle);
    schedCard.appendChild(fWhen);
    schedCard.appendChild(fPlat);
    schedCard.appendChild(schedRow);
    schedCard.appendChild(savedBox);
    bottom.appendChild(schedCard);

    var platCard = el("div", "v52l-card");
    platCard.appendChild(el("h4", "", "🔗 إدارة المنصات"));
    PLATFORMS.forEach(function (p) {
      var row = el("div", "v52l-plat-row");
      row.appendChild(el("span", "", p.icon + " " + p.name));
      platRowStatus[p.id] = el("span", "v52l-plat-need", "⚪ بنتحقق من الربط…");
      row.appendChild(platRowStatus[p.id]);
      row.appendChild(btn("v52l-btn", "إعداد", function () {
        warn("إعداد " + p.name + ": افتح إعدادات البث المباشر في حسابك على " + p.name +
          " وانسخ مفتاح البث (Stream Key)، وحطه وفعّل المنصة من كروت «ربط منصات البث» في استوديو البث والميكسر. " +
          "المفتاح سرّي — ما تبعتهوش في شات ولا تشاركه مع حد. بعد الحفظ والتفعيل، زر «بدء البث» هيبعت لها فعليًا.");
      }));
      platCard.appendChild(row);
    });
    bottom.appendChild(platCard);

    /* لوحات قابلة للسحب وإعادة الترتيب، والترتيب بيتحفظ */
    var panels = [
      ["scenes", scenesCard], ["sources", sourcesCard], ["controls", controls],
      ["chat", chatCard], ["schedule", schedCard], ["platforms", platCard]
    ];
    function savePanels() {
      var data = panels.map(function (pair) {
        var card = pair[1], parent = card.parentElement;
        return { id: pair[0], parent: parent ? parent.dataset.panelParent : "",
          index: parent ? Array.prototype.indexOf.call(parent.children, card) : 0 };
      });
      saveJSON(LS_PANELS, data);
    }
    panels.forEach(function (pair) {
      var card = pair[1]; card.dataset.panel = pair[0];
      var handle = card.querySelector("h4") || card;
      handle.classList.add("v52l-drag");
      handle.title = "اسحب اللوحة من هنا لإعادة ترتيبها";
      handle.addEventListener("mousedown", function () { card.draggable = true; });
      card.addEventListener("dragstart", function (e) {
        card.classList.add("v52l-dragging");
        e.dataTransfer.setData("text/plain", pair[0]);
        e.dataTransfer.effectAllowed = "move";
      });
      card.addEventListener("dragend", function () {
        card.classList.remove("v52l-dragging"); card.draggable = false;
      });
      card.addEventListener("dragover", function (e) { e.preventDefault(); });
      card.addEventListener("drop", function (e) {
        e.preventDefault();
        var id = e.dataTransfer.getData("text/plain");
        var dragged = null;
        panels.forEach(function (x) { if (x[0] === id) dragged = x[1]; });
        if (!dragged || dragged === card) return;
        var marker = document.createElement("div");
        dragged.parentElement.insertBefore(marker, dragged);
        card.parentElement.insertBefore(dragged, card);
        marker.parentElement.insertBefore(card, marker);
        marker.remove();
        savePanels();
        say("اتعاد ترتيب اللوحات واتحفظ الشكل.");
      });
    });
    (function restorePanels() {
      var saved = loadJSON(LS_PANELS, null);
      if (!Array.isArray(saved)) return;
      var parents = { side: sideCol, main: mainCol, chat: chatCol, bottom: bottom };
      saved.slice().sort(function (a, b) { return a.index - b.index; }).forEach(function (item) {
        var found = null;
        panels.forEach(function (x) { if (x[0] === item.id) found = x[1]; });
        if (found && parents[item.parent]) parents[item.parent].appendChild(found);
      });
    })();
    var resetPanels = btn("v52l-btn", "↺ إعادة ترتيب اللوحات", function () {
      try { localStorage.removeItem(LS_PANELS); } catch (e) {}
      render(host);
    });
    head.appendChild(resetPanels);

    renderScenes();
    renderSources();
    renderTabs();
    renderChat();
    renderSaved();
    refreshPlatformStatus();
    attachStream();
    if (S.stream) say("الكاميرا لسه شغالة من الواجهة اللي قبلها.");
  }

  function destroy() {
    if (window.SCRtmp && window.SCRtmp.isLive()) window.SCRtmp.stop();
    if (S.recorder && S.recorder.state !== "inactive") S.recorder.stop();
    clearInterval(S.recTimer);
    window.SCMedia.stop(S.stream); window.SCMedia.stop(S.micStream);
    window.SCMedia.stop(S.screenStream);
    S.stream = null; S.micStream = null; S.screenStream = null;
  }

  window.SCV52Live = { render: render, destroy: destroy };
})();
