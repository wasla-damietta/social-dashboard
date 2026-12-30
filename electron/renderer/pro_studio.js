/* الاستوديو الاحترافي: ملفات خارجية من الحاسوب (منتقي/سحب/لصق)، تنظيم
   بالصفحة والمشروع، معاينة، وتصدير صور بمقاسات المنصات مع نص عربي وعلامة.
   الفيديو: معاينة وحفظ نقاط قص فقط — مفيش إعادة ترميز، وده معلن في الواجهة. */
(function () {
  const api = window.api;
  const ACCEPT = "image/*,video/*,audio/*,.pdf,.txt,.md,.csv,.json,.docx,.xlsx,.pptx";

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function bytes(size) {
    if (size > 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " ميجا";
    if (size > 1024) return Math.round(size / 1024) + " كيلو";
    return (size || 0) + " بايت";
  }
  function readAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("مش قادر أقرا " + file.name));
      reader.readAsDataURL(file);
    });
  }

  /* رفع مشترك: الاستوديو والشات بيستخدموه. بيرجّع العناصر المحفوظة. */
  window.SCImportFiles = async function (files, opts) {
    const saved = [];
    const errors = [];
    for (const file of Array.from(files || [])) {
      try {
        const dataUrl = await readAsDataUrl(file);
        const result = await api.sidecarCall("/pro-studio/import", "POST",
          Object.assign({ name: file.name, dataUrl }, opts || {}));
        if (result.ok) saved.push(result.item);
        else errors.push(file.name + ": " + (result.message || "اترفض"));
      } catch (error) {
        errors.push(file.name + ": " + error.message);
      }
    }
    return { saved, errors };
  };

  async function previewInto(frame, item) {
    if (item.kind === "document") {
      frame.appendChild(el("span", "gallery-kind", "📄 " + item.name.split(".").pop().toUpperCase()));
      return;
    }
    try {
      const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(item.path), "GET");
      if (!file.ok) { frame.appendChild(el("span", "gallery-kind", file.message || "معاينة غير متاحة")); return; }
      if (item.kind === "image") {
        const img = el("img", "gallery-img ready");
        img.src = file.dataUrl; img.alt = item.name;
        frame.appendChild(img);
      } else if (item.kind === "video") {
        const video = document.createElement("video");
        video.src = file.dataUrl; video.controls = true; video.preload = "metadata";
        video.className = "pro-media";
        frame.appendChild(video);
      } else if (item.kind === "audio") {
        const audio = document.createElement("audio");
        audio.src = file.dataUrl; audio.controls = true; audio.className = "pro-media";
        frame.appendChild(audio);
      }
    } catch (error) {
      frame.appendChild(el("span", "gallery-kind", "معاينة غير متاحة: " + error.message));
    }
  }

  /* تصدير صورة فعلي بالكانفس: قص مركزي للمقاس + نص عربي + علامة نصية. */
  let studioLogos = {};
  let studioFonts = [];
  function fontFamily(id) {
    const found = studioFonts.find((f) => f.id === id);
    return found ? found.family : "Cairo, Almarai, sans-serif";
  }
  function logoFor(item) {
    return studioLogos[item.page] || studioLogos.default || null;
  }
  async function drawLogo(ctx, canvas, logo) {
    if (!logo || (!logo.text && !logo.imageId)) return;
    ctx.save();
    ctx.globalAlpha = logo.opacity ?? 0.9;
    const size = logo.size || 48;
    const margin = 36;
    let x = canvas.width - margin, y = margin + size, align = "right";
    if (logo.position === "top-left") { x = margin; align = "left"; }
    if (logo.position === "bottom-right") y = canvas.height - margin;
    if (logo.position === "bottom-left") { x = margin; y = canvas.height - margin; align = "left"; }
    if (logo.position === "center") { x = canvas.width / 2; y = canvas.height / 2; align = "center"; }
    if (logo.imageId) {
      const listing = await api.sidecarCall("/pro-studio", "GET");
      const imageItem = (listing.items || []).find((i) => i.id === logo.imageId);
      if (imageItem) {
        const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(imageItem.path), "GET");
        if (file.ok) {
          const logoImg = new Image();
          await new Promise((resolve) => { logoImg.onload = resolve; logoImg.onerror = resolve; logoImg.src = file.dataUrl; });
          const w = size * 3, h = w * (logoImg.height / Math.max(1, logoImg.width));
          const dx = align === "right" ? x - w : align === "center" ? x - w / 2 : x;
          const dy = logo.position.startsWith("bottom") ? y - h : logo.position === "center" ? y - h / 2 : margin;
          ctx.drawImage(logoImg, dx, dy, w, h);
        }
      }
    }
    if (logo.text) {
      ctx.direction = "rtl";
      ctx.fillStyle = logo.color || "#ffffff";
      ctx.font = "bold " + size + "px " + fontFamily(logo.font);
      ctx.textAlign = align;
      ctx.shadowColor = "rgba(0,0,0,0.6)"; ctx.shadowBlur = 8;
      ctx.fillText(logo.text, x, y);
    }
    ctx.restore();
  }

  async function exportImage(host, item, preset, caption, watermark, toast, textStyle) {
    const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(item.path), "GET");
    if (!file.ok) { toast(file.message || "مش قادر أقرا الصورة", true); return; }
    const img = new Image();
    await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; img.src = file.dataUrl; });
    const canvas = document.createElement("canvas");
    canvas.width = preset.width; canvas.height = preset.height;
    const ctx = canvas.getContext("2d");
    const scale = Math.max(preset.width / img.width, preset.height / img.height);
    const w = img.width * scale, h = img.height * scale;
    ctx.drawImage(img, (preset.width - w) / 2, (preset.height - h) / 2, w, h);
    ctx.direction = "rtl";
    if (caption) {
      ctx.fillStyle = "rgba(0,0,0,0.55)";
      ctx.fillRect(0, preset.height - 170, preset.width, 170);
      const style = textStyle || {};
      ctx.fillStyle = style.color || "#ffffff";
      ctx.font = (style.bold ? "bold " : "") + (style.size || 54) + "px " + fontFamily(style.font);
      ctx.textAlign = "center";
      if (style.shadow) { ctx.shadowColor = "rgba(0,0,0,0.8)"; ctx.shadowBlur = 10; }
      ctx.fillText(caption, preset.width / 2, preset.height - 70, preset.width - 80);
      ctx.shadowBlur = 0;
    }
    if (watermark) {
      ctx.fillStyle = "rgba(255,255,255,0.85)";
      ctx.font = "bold 40px " + fontFamily((textStyle || {}).font);
      ctx.textAlign = "right";
      ctx.fillText(watermark, preset.width - 36, 64, preset.width - 72);
    }
    await drawLogo(ctx, canvas, logoFor(item));
    const dataUrl = canvas.toDataURL("image/jpeg", 0.92);
    const name = item.name.replace(/\.[^.]+$/, "") + "-" + preset.id + ".jpg";
    const result = await api.sidecarCall("/pro-studio/import", "POST", {
      name, dataUrl, page: item.page, project: item.project, rights: item.rights,
      aiGenerated: item.aiGenerated, aiLabel: item.aiLabel,
      source: "studio", derivedFrom: item.id, preset: preset.id,
    });
    toast(result.ok ? "اتصدّرت نسخة جاهزة: " + name : (result.message || "التصدير فشل"), !result.ok);
    if (result.ok) render(host);
  }

  function card(host, item, presets, toast) {
    const box = el("div", "gallery-card");
    const frame = el("div", "gallery-thumb");
    previewInto(frame, item);
    box.appendChild(frame);
    box.appendChild(el("strong", "gallery-name", item.name));
    box.appendChild(el("span", "muted gallery-meta",
      item.kind + " · " + bytes(item.size) + " · " + (item.createdAt || "")
      + (item.source === "chat" ? " · من الشات" : "")));
    if (item.aiGenerated) {
      box.appendChild(el("span", item.aiLabel ? "muted gallery-meta" : "warn gallery-meta",
        item.aiLabel ? "محتوى AI — الملصق مفعّل" : "محتوى AI — محتاج ملصق AI قبل النشر"));
    }

    const page = el("input", "field"); page.placeholder = "الصفحة"; page.value = item.page || "";
    const project = el("input", "field"); project.placeholder = "المشروع"; project.value = item.project || "";
    const rights = el("input", "field"); rights.placeholder = "الحقوق/المصدر"; rights.value = item.rights || "";
    for (const input of [page, project, rights]) box.appendChild(input);
    const flags = el("label", "hint");
    const aiGen = document.createElement("input"); aiGen.type = "checkbox"; aiGen.checked = !!item.aiGenerated;
    const aiLab = document.createElement("input"); aiLab.type = "checkbox"; aiLab.checked = !!item.aiLabel;
    flags.append(aiGen, document.createTextNode(" مولّد بالذكاء الاصطناعي "), aiLab,
      document.createTextNode(" ملصق AI مفعّل"));
    box.appendChild(flags);

    const actions = el("div", "gallery-actions");
    const save = el("button", "mini", "احفظ التنظيم");
    save.addEventListener("click", async () => {
      const result = await api.sidecarCall("/pro-studio/update", "POST", {
        id: item.id, page: page.value, project: project.value, rights: rights.value,
        aiGenerated: aiGen.checked, aiLabel: aiLab.checked,
      });
      toast(result.ok ? "اتحفظ تنظيم " + item.name : result.message, !result.ok);
    });
    actions.appendChild(save);

    if (item.kind === "image") {
      const presetSelect = el("select", "field");
      for (const preset of presets) {
        const option = el("option", "", preset.label);
        option.value = preset.id;
        presetSelect.appendChild(option);
      }
      const caption = el("input", "field"); caption.placeholder = "نص عربي على الصورة (اختياري)";
      const watermark = el("input", "field"); watermark.placeholder = "علامة/شعار نصي (اختياري)";
      const fontSelect = el("select", "field");
      for (const font of studioFonts) {
        const option = el("option", "", font.label);
        option.value = font.id;
        option.style.fontFamily = font.family;
        fontSelect.appendChild(option);
      }
      const fontPreview = el("span", "muted gallery-meta", "معاينة الخط: أوكسجين 🌱 ازرع في الشتا");
      fontSelect.addEventListener("change", () => { fontPreview.style.fontFamily = fontFamily(fontSelect.value); });
      const fontSize = el("input", "field"); fontSize.type = "number"; fontSize.value = "54";
      fontSize.min = "20"; fontSize.max = "140"; fontSize.title = "حجم خط النص";
      const fontColor = el("input", "field"); fontColor.type = "color"; fontColor.value = "#ffffff";
      fontColor.title = "لون النص";
      const boldWrap = el("label", "hint");
      const bold = document.createElement("input"); bold.type = "checkbox"; bold.checked = true;
      const shadow = document.createElement("input"); shadow.type = "checkbox"; shadow.checked = true;
      boldWrap.append(bold, document.createTextNode(" عريض "), shadow, document.createTextNode(" ظل"));
      box.append(presetSelect, caption, watermark, fontSelect, fontPreview, fontSize, fontColor, boldWrap);
      const exp = el("button", "mini primary", "صدّر نسخة جاهزة");
      exp.addEventListener("click", () => {
        const preset = presets.find((p) => p.id === presetSelect.value) || presets[0];
        exportImage(host, item, preset, caption.value.trim(), watermark.value.trim(), toast, {
          font: fontSelect.value, size: Number(fontSize.value) || 54,
          color: fontColor.value, bold: bold.checked, shadow: shadow.checked,
        })
          .catch((error) => toast(error.message, true));
      });
      actions.appendChild(exp);
    }
    if (item.kind === "video") {
      const trim = el("div", "add-row");
      const start = el("input", "field"); start.type = "number"; start.min = "0"; start.step = "0.1";
      start.placeholder = "قص من (ث)"; start.value = item.trimStart ?? "";
      const end = el("input", "field"); end.type = "number"; end.min = "0"; end.step = "0.1";
      end.placeholder = "قص إلى (ث)"; end.value = item.trimEnd ?? "";
      const saveTrim = el("button", "mini", "احفظ نقاط القص");
      saveTrim.addEventListener("click", async () => {
        const result = await api.sidecarCall("/pro-studio/update", "POST", {
          id: item.id, trimStart: start.value === "" ? 0 : Number(start.value),
          trimEnd: end.value === "" ? 0 : Number(end.value),
        });
        toast(result.ok ? "اتحفظت نقاط القص (من غير إعادة ترميز)" : result.message, !result.ok);
      });
      trim.append(start, end, saveTrim);
      box.appendChild(trim);
    }
    const share = el("button", "mini", "شير على منصة");
    share.addEventListener("click", () => window.SCShareTo && window.SCShareTo(item));
    const del = el("button", "mini danger", "احذف");
    del.addEventListener("click", async () => {
      if (!confirm("هيتمسح " + item.name + " من الاستوديو نهائيًا. أكمّل؟")) return;
      const result = await api.sidecarCall("/pro-studio/delete", "POST", { id: item.id });
      toast(result.ok ? "اتمسح " + item.name : result.message, !result.ok);
      if (result.ok) render(host);
    });
    actions.append(share, del);
    box.appendChild(actions);
    return box;
  }

  async function render(host) {
    host.innerHTML = "";
    const head = el("div", "pro-head");
    head.appendChild(el("h2", "", "الاستوديو الاحترافي"));
    head.appendChild(el("p", "hint",
      "حط ملفات خارجية من حاسوبك بالمنتقي أو السحب والإفلات أو اللصق: صور وفيديو وصوت ومستندات. "
      + "كل ملف بيتنسخ لمساحتك المعزولة، وبيتنظم بالصفحة والمشروع مع علامات الحقوق وملصق AI. "
      + "تصدير الصور بمقاسات المنصات بيتنفذ فعليًا؛ الفيديو معاينة ونقاط قص بس من غير إعادة ترميز."));
    host.appendChild(head);

    const toastBox = el("div", "gallery-toast");
    toastBox.hidden = true;
    host.appendChild(toastBox);
    const toast = (text, bad) => {
      toastBox.hidden = false;
      toastBox.className = "gallery-toast" + (bad ? " bad" : "");
      toastBox.textContent = text;
    };

    const bar = el("div", "add-row pro-bar");
    const picker = document.createElement("input");
    picker.type = "file"; picker.multiple = true; picker.accept = ACCEPT; picker.hidden = true;
    const add = el("button", "primary", "＋ أضف ملفات من الحاسوب");
    add.addEventListener("click", () => picker.click());
    const pageFilter = el("input", "field"); pageFilter.placeholder = "صفحة افتراضية/فلتر";
    const projectFilter = el("input", "field"); projectFilter.placeholder = "مشروع افتراضي/فلتر";
    const kindFilter = el("select", "field");
    for (const [value, label] of [["", "كل الأنواع"], ["image", "صور"], ["video", "فيديو"],
                                  ["audio", "صوت"], ["document", "مستندات"]]) {
      const option = el("option", "", label); option.value = value; kindFilter.appendChild(option);
    }
    const search = el("input", "field"); search.placeholder = "ابحث بالاسم";
    bar.append(add, picker, pageFilter, projectFilter, kindFilter, search);
    host.appendChild(bar);

    const logoPanel = el("div", "pro-logo-panel");
    logoPanel.appendChild(el("strong", "", "لوجو المستخدم / الصفحة"));
    logoPanel.appendChild(el("p", "hint",
      "كل مستخدم يحدد لوجوه: اسم نصي أو صورة يرفعها، لكل صفحة أو افتراضي، "
      + "مع الموضع والحجم والشفافية والخط — وبيتطبق تلقائيًا على تصدير الصور."));
    const logoPage = el("input", "field"); logoPage.placeholder = "الصفحة (فاضي = افتراضي)";
    const logoText = el("input", "field"); logoText.placeholder = "اسم اللوجو النصي (مثال: أوكسجين)";
    const logoFile = document.createElement("input");
    logoFile.type = "file"; logoFile.accept = "image/*"; logoFile.hidden = true;
    const logoUpload = el("button", "ghost", "ارفع صورة لوجو");
    let logoImageId = "";
    logoUpload.addEventListener("click", () => logoFile.click());
    logoFile.addEventListener("change", async () => {
      const { saved, errors } = await window.SCImportFiles(logoFile.files, { source: "logo" });
      if (saved.length) { logoImageId = saved[0].id; toast("صورة اللوجو اترفعت: " + saved[0].name); }
      if (errors.length) toast(errors.join("؛ "), true);
      logoFile.value = "";
    });
    const logoPosition = el("select", "field");
    for (const [value, label] of [["top-right", "أعلى يمين"], ["top-left", "أعلى شمال"],
                                  ["bottom-right", "أسفل يمين"], ["bottom-left", "أسفل شمال"],
                                  ["center", "المنتصف"]]) {
      const option = el("option", "", label); option.value = value; logoPosition.appendChild(option);
    }
    const logoSize = el("input", "field"); logoSize.type = "range";
    logoSize.min = "16"; logoSize.max = "240"; logoSize.value = "64"; logoSize.title = "حجم اللوجو";
    const logoOpacity = el("input", "field"); logoOpacity.type = "range";
    logoOpacity.min = "0.1"; logoOpacity.max = "1"; logoOpacity.step = "0.05"; logoOpacity.value = "0.9";
    logoOpacity.title = "شفافية اللوجو";
    const logoFont = el("select", "field");
    const logoColor = el("input", "field"); logoColor.type = "color"; logoColor.value = "#ffffff";
    const logoSave = el("button", "primary", "احفظ اللوجو");
    logoSave.addEventListener("click", async () => {
      const result = await api.sidecarCall("/pro-studio/logo", "POST", {
        page: logoPage.value.trim(), text: logoText.value.trim(), imageId: logoImageId,
        position: logoPosition.value, size: Number(logoSize.value),
        opacity: Number(logoOpacity.value), font: logoFont.value || "Cairo",
        color: logoColor.value,
      });
      if (result.ok) studioLogos = result.logos || studioLogos;
      toast(result.ok ? "اللوجو اتحفظ وهيتطبق على التصدير" : result.message, !result.ok);
    });
    const logoRow = el("div", "add-row pro-bar");
    logoRow.append(logoPage, logoText, logoUpload, logoFile, logoPosition,
      logoSize, logoOpacity, logoFont, logoColor, logoSave);
    logoPanel.appendChild(logoRow);
    host.appendChild(logoPanel);

    const drop = el("div", "pro-drop", "اسحب ملفاتك هنا أو الصقها (Ctrl+V)");
    host.appendChild(drop);
    const grid = el("div", "gallery-grid");
    host.appendChild(grid);

    async function importFiles(files) {
      if (!files || !files.length) return;
      toast("بيتم استيراد " + files.length + " ملف…");
      const { saved, errors } = await window.SCImportFiles(files, {
        page: pageFilter.value.trim(), project: projectFilter.value.trim(), source: "studio",
      });
      toast("اتستورد " + saved.length + " ملف" + (errors.length ? " · اترفض: " + errors.join("؛ ") : ""),
        errors.length > 0);
      await load();
    }
    picker.addEventListener("change", () => { importFiles(picker.files); picker.value = ""; });
    for (const eventName of ["dragover", "dragenter"]) {
      drop.addEventListener(eventName, (event) => { event.preventDefault(); drop.classList.add("over"); });
    }
    drop.addEventListener("dragleave", () => drop.classList.remove("over"));
    drop.addEventListener("drop", (event) => {
      event.preventDefault(); drop.classList.remove("over");
      importFiles(event.dataTransfer.files);
    });
    host.onpaste = (event) => {
      const files = Array.from(event.clipboardData?.files || []);
      if (files.length) { event.preventDefault(); importFiles(files); }
    };

    let presets = [];
    async function load() {
      const query = new URLSearchParams();
      // الفلاتر بتتطبق محليًا عشان الصفحة/المشروع الافتراضيين للاستيراد ما يخفوش الباقي فجأة
      const data = await api.sidecarCall("/pro-studio", "GET");
      const presetData = await api.sidecarCall("/pro-studio/presets", "GET");
      presets = presetData.presets || [];
      studioFonts = presetData.fonts || [];
      studioLogos = data.logos || {};
      if (!logoFont.options.length) {
        for (const font of studioFonts) {
          const option = el("option", "", font.label);
          option.value = font.id;
          option.style.fontFamily = font.family;
          logoFont.appendChild(option);
        }
      }
      grid.innerHTML = "";
      let items = data.items || [];
      if (kindFilter.value) items = items.filter((i) => i.kind === kindFilter.value);
      if (search.value.trim()) {
        const q = search.value.trim().toLowerCase();
        items = items.filter((i) => (i.name || "").toLowerCase().includes(q));
      }
      if (!items.length) {
        grid.appendChild(el("p", "empty", "الاستوديو فاضي — أضف أول ملف من حاسوبك أو من الشات."));
        return;
      }
      for (const item of items) grid.appendChild(card(host, item, presets, toast));
    }
    kindFilter.addEventListener("change", load);
    search.addEventListener("input", load);
    await load();
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.proStudio = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الاستوديو: " + error.message));
    });
  };
})();
