/* v0.1.50+ — قوالب بمقاس كل منصة ولوجو ثابت.
   توسعة لمكتبة القوالب والاستوديو الاحترافي: اختار المنصة والمقاس
   الرسمي، اكتب العنوان، اللوجو الثابت (نص أو صورة محفوظة) بيتحط
   في نفس مكانه على كل مقاس، وصدّر PNG واحد أو كل المقاسات مرة. */
(function () {
  const SIZES = [
    ["youtube-thumb", "يوتيوب — صورة مصغرة", 1280, 720],
    ["youtube-banner", "يوتيوب — بانر قناة", 2560, 1440],
    ["facebook-post", "فيسبوك — منشور", 1200, 630],
    ["facebook-cover", "فيسبوك — غلاف صفحة", 1640, 924],
    ["instagram-post", "إنستجرام — منشور مربع", 1080, 1080],
    ["instagram-portrait", "إنستجرام — منشور طولي", 1080, 1350],
    ["reels-story", "ريلز/ستوري/تيك توك — عمودي", 1080, 1920],
    ["x-post", "إكس — منشور", 1600, 900],
    ["linkedin-post", "لينكدإن — منشور", 1200, 627],
    ["whatsapp-status", "واتساب — حالة", 1080, 1920],
    ["pinterest-pin", "بينترست — دبوس", 1000, 1500],
  ];
  const STYLES = [
    ["green", "أخضر زراعي", "#14532d", "#22c55e"],
    ["sea", "أزرق بحري", "#0c2d4d", "#38bdf8"],
    ["sunset", "غروب دافئ", "#431407", "#fb923c"],
    ["night", "ليلي أنيق", "#111827", "#a78bfa"],
    ["clean", "أبيض نظيف", "#f8fafc", "#0ea5e9"],
  ];
  const LS = "sc-platform-templates-v1";
  let cfg = { size: "reels-story", style: "green", title: "عنوانك هنا",
              subtitle: "سطر صغير يشرح الفكرة", logoText: "Social Counter",
              logoPos: "bottom-right", logoData: "" };
  try { Object.assign(cfg, JSON.parse(localStorage.getItem(LS) || "{}")); } catch (e) {}
  const save = () => { try { localStorage.setItem(LS, JSON.stringify(cfg)); } catch (e) {} };
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  async function draw(canvas, sizeId) {
    const [, , W, H] = SIZES.find((s) => s[0] === sizeId) || SIZES[0];
    canvas.width = W; canvas.height = H;
    const g = canvas.getContext("2d");
    const [, , bg, accent] = STYLES.find((s) => s[0] === cfg.style) || STYLES[0];
    const grad = g.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, bg); grad.addColorStop(1, accent);
    g.fillStyle = grad; g.fillRect(0, 0, W, H);
    g.fillStyle = "rgba(255,255,255,.14)";
    g.beginPath(); g.arc(W * 0.85, H * 0.15, Math.min(W, H) * 0.28, 0, 7); g.fill();
    g.beginPath(); g.arc(W * 0.1, H * 0.9, Math.min(W, H) * 0.2, 0, 7); g.fill();
    const dark = cfg.style === "clean";
    g.fillStyle = dark ? "#0f172a" : "#ffffff";
    g.textAlign = "center";
    const titleSize = Math.round(Math.min(W, H) * 0.085);
    g.font = "bold " + titleSize + "px Cairo, sans-serif";
    wrapText(g, cfg.title || "", W / 2, H * 0.42, W * 0.84, titleSize * 1.25);
    g.font = Math.round(titleSize * 0.45) + "px Cairo, sans-serif";
    g.globalAlpha = 0.9;
    wrapText(g, cfg.subtitle || "", W / 2, H * 0.62, W * 0.8, titleSize * 0.6);
    g.globalAlpha = 1;
    /* اللوجو الثابت: نفس المكان والحجم النسبي على كل مقاس */
    const margin = Math.round(Math.min(W, H) * 0.045);
    const logoH = Math.round(Math.min(W, H) * 0.09);
    let x = W - margin, y = H - margin, align = "right";
    if (cfg.logoPos === "bottom-left") { x = margin; align = "left"; }
    if (cfg.logoPos === "top-right") { y = margin + logoH; }
    if (cfg.logoPos === "top-left") { x = margin; y = margin + logoH; align = "left"; }
    if (cfg.logoData) {
      const img = new Image();
      await new Promise((r) => { img.onload = r; img.onerror = r; img.src = cfg.logoData; });
      if (img.naturalWidth) {
        const w = logoH * (img.naturalWidth / img.naturalHeight);
        g.drawImage(img, align === "right" ? x - w : x, y - logoH, w, logoH);
      }
    }
    if (cfg.logoText) {
      g.fillStyle = dark ? "#0f172a" : "#ffffff";
      g.font = "bold " + Math.round(logoH * 0.55) + "px Cairo, sans-serif";
      g.textAlign = align;
      g.fillText(cfg.logoText, x, cfg.logoData ? y + logoH * 0.5 : y);
    }
    return canvas;
  }
  function wrapText(g, text, x, y, maxW, lineH) {
    const words = String(text).split(/\s+/);
    let line = "", yy = y;
    for (const w of words) {
      if (g.measureText(line + " " + w).width > maxW && line) {
        g.fillText(line, x, yy); line = w; yy += lineH;
      } else line = line ? line + " " + w : w;
    }
    if (line) g.fillText(line, x, yy);
  }
  async function exportSize(sizeId) {
    const canvas = document.createElement("canvas");
    await draw(canvas, sizeId);
    const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
    const name = "template-" + sizeId + "-" + canvas.width + "x" + canvas.height + ".png";
    if (window.SCImportFiles) {
      try { await window.SCImportFiles([new File([blob], name, { type: "image/png" })],
              { source: "platform-template" }); return name; } catch (e) {}
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name; a.click();
    return name;
  }
  window.SCPlatformTemplate = (platformWord) => {
    const map = { "يوتيوب": "youtube-thumb", "فيسبوك": "facebook-post",
      "انستجرام": "instagram-post", "انستغرام": "instagram-post",
      "تيك توك": "reels-story", "ريلز": "reels-story", "ستوري": "reels-story",
      "قصه": "reels-story", "واتساب": "whatsapp-status", "لينكد": "linkedin-post",
      "اكس": "x-post", "تويتر": "x-post" };
    if (map[platformWord]) { cfg.size = map[platformWord]; save(); }
    const card = document.querySelector(".sc-platform-templates");
    if (card) { card.scrollIntoView({ behavior: "smooth" }); card._scRefresh && card._scRefresh(); }
  };

  function build(panel) {
    if (panel.querySelector(".sc-platform-templates")) return;
    const card = el("div", "bb-card sc-platform-templates");
    card.appendChild(el("h3", "", "🧩 قوالب بمقاس كل منصة ولوجو ثابت"));
    const status = el("p", "hint",
      "اللوجو الثابت بيتحفظ وبيظهر في نفس مكانه على كل المقاسات. صدّر مقاس واحد أو كلها مرة واحدة.");
    card.appendChild(status);
    const preview = el("canvas", "sc-template-preview");
    card.appendChild(preview);
    const refresh = async () => { await draw(preview, cfg.size); };
    card._scRefresh = refresh;

    const row = el("div", "bb-row");
    const sizeSel = el("select");
    SIZES.forEach(([id, label, w, h]) => {
      const o = el("option", "", label + " " + w + "×" + h);
      o.value = id; o.selected = id === cfg.size; sizeSel.appendChild(o);
    });
    sizeSel.addEventListener("change", () => { cfg.size = sizeSel.value; save(); refresh(); });
    const styleSel = el("select");
    STYLES.forEach(([id, label]) => {
      const o = el("option", "", label); o.value = id; o.selected = id === cfg.style;
      styleSel.appendChild(o);
    });
    styleSel.addEventListener("change", () => { cfg.style = styleSel.value; save(); refresh(); });
    row.append(sizeSel, styleSel);
    card.appendChild(row);

    const textRow = el("div", "bb-row");
    const title = el("input"); title.placeholder = "العنوان الرئيسي"; title.value = cfg.title;
    title.style.flex = "1";
    title.addEventListener("input", () => { cfg.title = title.value; save(); refresh(); });
    const subtitle = el("input"); subtitle.placeholder = "سطر صغير"; subtitle.value = cfg.subtitle;
    subtitle.style.flex = "1";
    subtitle.addEventListener("input", () => { cfg.subtitle = subtitle.value; save(); refresh(); });
    textRow.append(title, subtitle);
    card.appendChild(textRow);

    const logoRow = el("div", "bb-row");
    const logoText = el("input"); logoText.placeholder = "نص اللوجو الثابت"; logoText.value = cfg.logoText;
    logoText.addEventListener("input", () => { cfg.logoText = logoText.value; save(); refresh(); });
    const logoPos = el("select");
    [["bottom-right", "اللوجو تحت يمين"], ["bottom-left", "اللوجو تحت شمال"],
     ["top-right", "اللوجو فوق يمين"], ["top-left", "اللوجو فوق شمال"]]
      .forEach(([v, l]) => { const o = el("option", "", l); o.value = v;
        o.selected = v === cfg.logoPos; logoPos.appendChild(o); });
    logoPos.addEventListener("change", () => { cfg.logoPos = logoPos.value; save(); refresh(); });
    const logoFile = el("input"); logoFile.type = "file"; logoFile.accept = "image/*"; logoFile.hidden = true;
    const logoBtn = el("button", "", "🖼️ صورة اللوجو الثابت");
    logoBtn.addEventListener("click", () => logoFile.click());
    logoFile.addEventListener("change", () => {
      const f = logoFile.files[0]; if (!f) return;
      const reader = new FileReader();
      reader.onload = () => { cfg.logoData = String(reader.result); save(); refresh();
        status.textContent = "اللوجو الثابت اتحفظ وهيظهر على كل المقاسات."; };
      reader.readAsDataURL(f);
    });
    logoRow.append(logoText, logoPos, logoBtn, logoFile);
    card.appendChild(logoRow);

    const expRow = el("div", "bb-row");
    const oneBtn = el("button", "primary", "⬇️ صدّر المقاس ده PNG");
    oneBtn.addEventListener("click", async () => {
      status.textContent = "اتصدّر: " + await exportSize(cfg.size);
    });
    const allBtn = el("button", "", "⬇️ صدّر كل مقاسات المنصات");
    allBtn.addEventListener("click", async () => {
      const names = [];
      for (const [id] of SIZES) names.push(await exportSize(id));
      status.textContent = "اتصدّرت " + names.length + " مقاسات باللوجو الثابت.";
    });
    expRow.append(oneBtn, allBtn);
    card.appendChild(expRow);
    panel.appendChild(card);
    refresh();
  }

  function install() {
    window.SCSections = window.SCSections || {};
    const original = window.SCSections.proStudio;
    if (!original || original._scTplWrapped) return;
    const wrapped = async function (panel) { await original(panel); build(panel); };
    wrapped._scTplWrapped = true;
    window.SCSections.proStudio = wrapped;
  }
  install();
  const t = setInterval(() => {
    install();
    if (window.SCSections && window.SCSections.proStudio &&
        window.SCSections.proStudio._scTplWrapped) clearInterval(t);
  }, 400);
  setTimeout(() => clearInterval(t), 20000);
})();
