/* المزوّدين: OAuth / مجاني / مفتاح API / متوافق مع OpenAI — بنفس ترتيب شاشة المستخدم المرجعية. */
(function () {
  const api = window.api;
  const GROUPS = [
    { id: "OAuth Providers", hint: "دخول بحساب المزوّد نفسه" },
    { id: "Free Providers", hint: "خطة مجانية بمفتاح أو بدون" },
    { id: "API Key Providers", hint: "مفتاح API بيتخزن مشفّر على الجهاز" },
    { id: "API Key Compatible Providers", hint: "أي مزوّد متوافق مع OpenAI تضيفه بنفسك" },
  ];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    const box = el("div", "toast" + (bad ? " bad" : ""), message);
    host.appendChild(box);
    setTimeout(() => box.remove(), 3200);
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.providers();
    if (!data.ok) { host.appendChild(el("p", "empty", "تعذر قراءة المزوّدين")); return; }
    const items = data.items || [];

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "⚿"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "المزوّدين"));
    const ready = items.filter((item) => (item.keys || []).length).length;
    titles.appendChild(el("span", "muted", items.length + " مزوّد · " + ready + " عليه مفتاح"));
    head.appendChild(titles);
    host.appendChild(head);

    for (const group of GROUPS) {
      const rows = items.filter((item) => item.group === group.id);
      if (!rows.length && group.id !== "API Key Compatible Providers") continue;

      const section = el("div", "prov-group");
      const bar = el("div", "prov-bar");
      const label = el("div", "prov-label");
      label.appendChild(el("strong", "", group.id));
      label.appendChild(el("span", "muted small", group.hint + " · " + rows.length + " مزوّد"));
      bar.appendChild(label);
      const testAll = el("button", "ghost small", "▶ اختبر الكل");
      testAll.addEventListener("click", async () => {
        testAll.disabled = true;
        testAll.textContent = "بختبر…";
        let ok = 0, bad = 0, skipped = 0;
        for (const item of rows) {
          if (!(item.keys || []).length) { skipped += 1; continue; }
          const result = await api.testProvider({ provider: item.key });
          if (result.ok) ok += 1; else bad += 1;
        }
        testAll.disabled = false;
        testAll.textContent = "▶ اختبر الكل";
        toast(host, "نجح " + ok + " · فشل " + bad + " · من غير مفتاح " + skipped, bad > 0);
        render(host);
      });
      bar.appendChild(testAll);
      section.appendChild(bar);

      const grid = el("div", "prov-grid");
      for (const item of rows) {
        const tile = el("button", "prov-tile");
        const mark = el("span", "prov-mark", item.mark || item.name.slice(0, 2).toUpperCase());
        mark.style.background = item.color || "#2E7BFF";
        tile.appendChild(mark);
        const info = el("span", "prov-info");
        info.appendChild(el("strong", "", item.name));
        const hasKeys = (item.keys || []).length;
        const status = el("span", "prov-status" + (hasKeys ? " on" : ""));
        status.textContent = hasKeys ? "✓ " + item.kind + " · مفتاح محفوظ" : "غير مربوط · " + item.kind;
        info.appendChild(status);
        tile.appendChild(info);
        tile.addEventListener("click", () => openTile(host, item));
        grid.appendChild(tile);
      }
      section.appendChild(grid);

      if (group.id === "API Key Compatible Providers") {
        const actions = el("div", "home-actions");
        const add = el("button", "primary small", "＋ أضف مزوّد");
        add.addEventListener("click", () => addCompatible(host));
        const addCompat = el("button", "ghost small", "＋ أضف مزوّد متوافق");
        addCompat.addEventListener("click", () => addCompatible(host));
        actions.append(add, addCompat);
        section.appendChild(actions);
      }
      host.appendChild(section);
    }
  }

  function openTile(host, item) {
    const box = el("div", "card prov-detail");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", item.name));
    const close = el("button", "link", "إغلاق");
    close.addEventListener("click", () => box.remove());
    head.appendChild(close);
    box.appendChild(head);
    const body = el("div", "card-body");
    if (item.line) body.appendChild(el("p", "small", item.line));
    const meta = el("div", "row");
    meta.appendChild(el("span", "muted small", item.kind + " · " + item.badge));
    if (item.site) {
      const open = el("button", "link", "افتح موقع المزوّد");
      open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(item.site));
      meta.appendChild(open);
    }
    body.appendChild(meta);
    for (const saved of item.keys || []) {
      const row = el("div", "row");
      row.appendChild(el("span", "shape", saved.shape));
      row.appendChild(el("span", "chip small ok", "محفوظ"));
      body.appendChild(row);
    }
    const actions = el("div", "home-actions");
    const add = el("button", "primary small", item.keys && item.keys.length ? "مفتاح جديد" : "أضف مفتاح");
    add.addEventListener("click", async () => {
      const value = window.prompt("الصق مفتاح " + item.name + " (أي كلام معاه بيتشال تلقائياً)");
      if (!value) return;
      const result = await api.addKey({ provider: item.key, value });
      if (result.ok) { toast(host, "اتحفظ: " + result.shape); render(host); }
      else toast(host, result.message || "مش قادر أحفظ", true);
    });
    actions.appendChild(add);
    if (item.testable) {
      const test = el("button", "ghost small", "اختبر");
      test.addEventListener("click", async () => {
        test.textContent = "بختبر…";
        const result = await api.testProvider({ provider: item.key });
        test.textContent = "اختبر";
        toast(host, (result.ok ? "✅ " : "⚠️ ") + result.message, !result.ok);
      });
      actions.appendChild(test);
    }
    body.appendChild(actions);
    box.appendChild(body);
    const existing = host.querySelector(".prov-detail");
    if (existing) existing.remove();
    host.appendChild(box);
  }

  async function addCompatible(host) {
    const name = window.prompt("اسم المزوّد المتوافق");
    if (!name) return;
    const base = window.prompt("رابط الـ API (https://…)");
    if (!base) return;
    const value = window.prompt("المفتاح (تقدر تسيبه فاضي وتحطه بعدين)") || "";
    const result = await api.sidecarCall("/providers/add-compatible", "POST",
      { name, base, key: value });
    if (result.ok) { toast(host, "اتضاف المزوّد"); render(host); }
    else toast(host, result.message || "مش قادر أضيف", true);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.providers = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل المزوّدين: " + error.message));
    });
  };
})();
