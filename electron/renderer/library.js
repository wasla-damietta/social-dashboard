/* معرض الصور: شبكة مصغّرات لكل صورة مولّدة، الاسم من البرومبت + التاريخ،
   وأربع حركات على كل صورة (نسخ المسار، فتح جوّه التطبيق، إظهار في المجلد،
   نسخ الصورة للحافظة). مفيش فتح ببرنامج برّه التطبيق. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function bytes(size) {
    if (!size) return "0";
    if (size > 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " ميجا";
    if (size > 1024) return Math.round(size / 1024) + " كيلو";
    return size + " بايت";
  }

  function toast(host, text, bad) {
    let box = host.querySelector(".gallery-toast");
    if (!box) {
      box = el("div", "gallery-toast");
      host.insertBefore(box, host.firstChild);
    }
    box.className = "gallery-toast" + (bad ? " bad" : "");
    box.textContent = text;
    clearTimeout(box._timer);
    box._timer = setTimeout(() => box.remove(), 4000);
  }

  /* المصغّر بيتحمّل أول ما الكارت يظهر في الشاشة، مش كله مرة واحدة. */
  const watcher = "IntersectionObserver" in window
    ? new IntersectionObserver((entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const img = entry.target;
          watcher.unobserve(img);
          loadThumb(img);
        }
      }, { rootMargin: "200px" })
    : null;

  async function loadThumb(img) {
    const path = img.dataset.path;
    if (!path) return;
    try {
      const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(path), "GET");
      if (file.ok && file.kind === "image") {
        img.src = file.dataUrl;
        img.classList.add("ready");
        return;
      }
      img.classList.add("failed");
      img.alt = file.message || "مش قادر أعرض الصورة";
    } catch (error) {
      img.classList.add("failed");
      img.alt = error.message || "";
    }
  }

  function card(host, item) {
    const box = el("div", "gallery-card");
    const frame = el("div", "gallery-thumb");
    if (item.kind === "video") {
      frame.appendChild(el("span", "gallery-kind", "▶ فيديو"));
    } else if (!item.valid) {
      frame.appendChild(el("span", "gallery-kind bad", "ملف تالف"));
    } else {
      const img = el("img", "gallery-img");
      img.alt = item.title;
      img.loading = "lazy";
      img.dataset.path = item.path;
      frame.appendChild(img);
      if (watcher) watcher.observe(img);
      else loadThumb(img);
    }
    box.appendChild(frame);

    box.appendChild(el("strong", "gallery-name", item.title));
    const meta = el("span", "muted gallery-meta");
    const when = el("span", "ltr", item.createdAt || "");
    meta.appendChild(when);
    meta.appendChild(document.createTextNode(" · " + bytes(item.size)));
    box.appendChild(meta);
    if (item.provider) {
      box.appendChild(el("span", "muted gallery-meta",
        item.provider + (item.model ? " · " + item.model : "")));
    }
    if (!item.valid && item.reason) box.appendChild(el("span", "warn gallery-meta", item.reason));

    const actions = el("div", "gallery-actions");
    const copyPath = el("button", "mini", "نسخ المسار");
    copyPath.addEventListener("click", async () => {
      const done = await api.copyText(item.path);
      toast(host, done && done.ok ? "المسار اتنسخ: " + item.file : "مش قادر أنسخ المسار",
        !(done && done.ok));
    });
    const open = el("button", "mini", "افتح");
    open.addEventListener("click", () => window.SCOpenFile(item.path));
    const reveal = el("button", "mini", "إظهار في المجلد");
    reveal.addEventListener("click", async () => {
      const done = await api.showInFolder(item.path);
      toast(host, done && done.ok ? "اتفتح مكان الملف جوّه التطبيق" : "مش قادر أوصل للملف",
        !(done && done.ok));
    });
    const copyImage = el("button", "mini", "نسخ الصورة");
    copyImage.addEventListener("click", async () => {
      const done = await api.copyImage(item.path);
      toast(host, done && done.ok ? "الصورة اتنسخت للحافظة" : (done && done.message) || "مش قادر أنسخ الصورة",
        !(done && done.ok));
    });
    const share = el("button", "mini primary", "شير على منصة");
    share.addEventListener("click", () => window.SCShareTo && window.SCShareTo(item));
    for (const button of [share, copyPath, open, reveal, copyImage]) actions.appendChild(button);
    box.appendChild(actions);
    return box;
  }

  async function render(host) {
    host.innerHTML = "";
    let data;
    try {
      data = await api.sidecarCall("/gallery", "GET");
    } catch (error) {
      host.appendChild(el("p", "empty", "تعذّر تحميل المعرض: " + error.message));
      return;
    }
    if (!data || data.ok === false) {
      host.appendChild(el("p", "empty", (data && data.message) || "تعذّر تحميل المعرض"));
      return;
    }

    const bar = el("div", "add-row");
    const folder = el("button", "ghost", "مجلد المكتبة");
    folder.addEventListener("click", async () => {
      const settings = await api.sidecarCall("/settings", "GET");
      window.SCOpenFolder(settings.dataDir + "/media");
    });
    bar.appendChild(folder);

    if (data.broken) {
      const clean = el("button", "ghost danger", "نظّف التالف (" + data.broken + ")");
      clean.addEventListener("click", async () => {
        if (!confirm("هيتمسح " + data.broken + " ملف تالف من المكتبة نهائيًا. أكمّل؟")) return;
        const result = await api.sidecarCall("/gallery/clean", "POST", {});
        await render(host);
        toast(host, "اتشال " + (result.removedFiles || 0) + " ملف تالف من "
          + (result.removedEntries || 0) + " مدخل في الفهرس");
      });
      bar.appendChild(clean);
    }
    bar.appendChild(el("span", "hint", (data.usable || 0) + " صورة في المعرض"
      + (data.broken ? " · " + data.broken + " تالف" : "")));
    host.appendChild(bar);

    if (!(data.items || []).length) {
      const empty = el("div", "empty-state");
      empty.appendChild(el("span", "ico", "▣"));
      empty.appendChild(el("strong", "", "المعرض فاضي"));
      empty.appendChild(el("p", "", "أي صورة تولّدها من استوديو التوليد بتتحفظ هنا باسم من البرومبت + التاريخ."));
      const go = el("button", "ghost", "روح للاستوديو");
      go.addEventListener("click", () => document.querySelector('#nav button[data-id="studio"]')?.click());
      empty.appendChild(go);
      host.appendChild(empty);
      return;
    }

    const grid = el("div", "gallery-grid");
    for (const item of data.items) grid.appendChild(card(host, item));
    host.appendChild(grid);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.library = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل المعرض: " + error.message));
    });
  };
})();
