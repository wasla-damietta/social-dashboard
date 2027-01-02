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

  async function openLinkingGuide(host) {
    const back = el("div", "inst-back");
    const modal = el("div", "inst-modal guide-modal");
    const head = el("div", "inst-head");
    const titles = el("div", "inst-titles");
    titles.appendChild(el("strong", "", "دليل ربط المنصات"));
    titles.appendChild(el("span", "muted small", "كل منصة، طريقة ربطها، خطواتها، والبوابة اللي قبلها"));
    head.appendChild(titles);
    const exportBtn = el("button", "primary small", "نزّل الدليل ملف");
    head.appendChild(exportBtn);
    const close = el("button", "ghost small", "إغلاق");
    close.addEventListener("click", () => back.classList.remove("open"));
    head.appendChild(close);
    modal.appendChild(head);
    back.appendChild(modal);
    document.body.appendChild(back);
    back.classList.add("open");
    back.addEventListener("click", (event) => { if (event.target === back) close.click(); });

    const state = el("p", "hint", "بجيب الدليل…");
    modal.appendChild(state);
    const data = await api.sidecarCall("/linking-guide", "GET");
    if (!data.ok) { state.textContent = "تعذّر تحميل الدليل"; return; }
    state.textContent = data.count + " صف · " + Object.entries(data.marks).map(([k, v]) => k + " " + v).join(" · ");
    const table = el("div", "guide-table");
    const headRow = el("div", "guide-row guide-head");
    for (const label of ["المنصة", "المجموعة", "طريقة الربط", "اللي بتقدمه", "البوابة", "الرابط"]) {
      headRow.appendChild(el("span", "", label));
    }
    table.appendChild(headRow);
    for (const row of data.rows || []) {
      const line = el("div", "guide-row");
      line.appendChild(el("span", "g-name", row.platform));
      line.appendChild(el("span", "muted small", row.group));
      line.appendChild(el("span", "small", row.method));
      line.appendChild(el("span", "small", row.supply));
      line.appendChild(el("span", "small", row.gate));
      const link = el("span", "small");
      if (row.url) {
        const open = el("button", "link", row.urlMark + " " + row.platform);
        open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(row.url));
        link.appendChild(open);
      } else {
        link.appendChild(el("span", "chip small", "بدون رابط"));
      }
      line.appendChild(link);
      table.appendChild(line);
      if ((row.steps || []).length) {
        const steps = el("div", "guide-steps");
        steps.textContent = row.steps.map((step, index) => (index + 1) + ". " + step).join("  ");
        table.appendChild(steps);
      }
    }
    modal.appendChild(table);
    exportBtn.addEventListener("click", async () => {
      exportBtn.disabled = true;
      const result = await api.sidecarCall("/linking-guide/export", "POST", {});
      exportBtn.disabled = false;
      exportBtn.textContent = result.ok ? "اتحفظ: " + result.path.split(/[\\/]/).pop() : "مش قادر أحفظ";
    });
  }
  window.SCOpenLinkingGuide = openLinkingGuide;

  async function render(host) {
    host.innerHTML = "";
    const data = await api.providers();
    if (!data.ok) { host.appendChild(el("p", "empty", "تعذر قراءة المزوّدين")); return; }
    const items = data.items || [];

    /* عدّاد حصة Gemini: كام نداء النهاردة، وإمتى بننبّه قبل ما تخلص. */
    try {
      const quota = await api.sidecarCall("/quota", "GET");
      if (quota && quota.ok) {
        const card = el("div", "card");
        const body = el("div", "card-body");
        const counts = quota.counts || {};
        const limits = quota.limits || {};
        const labels = quota.labels || {};
        const parts = [];
        for (const kind of ["text", "image", "audio"]) {
          const used = counts[kind] || 0;
          const limit = limits[kind];
          parts.push((labels[kind] || kind) + ": " + used + (limit ? " / " + limit : ""));
        }
        const dead = Object.keys(quota.exhausted || {}).filter((k) => quota.exhausted[k]);
        body.appendChild(el("strong", "", "حصة جيمناي النهاردة"));
        body.appendChild(el("p", "muted small", parts.join(" · ") +
          (Object.values(limits).some((x) => x) ? "" : " · الحد اليومي مش معلن في مستندات جوجل — بنعدّ ونسجّل الرقم لما المنصة تقول خلص")));
        body.appendChild(el("p", dead.length ? "warn small" : "hint small", dead.length
          ? "الحصة خلصت النهاردة (" + dead.map((k) => labels[k] || k).join(" · ") + ") — التوليد شغال على Pollinations لحد بكرة"
          : "لو الحصة خلصت، التطبيق بيحوّل لوحده على Pollinations ويقولك في الشات"));
        card.appendChild(body);
        host.appendChild(card);
      }
    } catch (error) { /* العدّاد مش حرج */ }

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "⚿"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "المزوّدين"));
    const ready = items.filter((item) => (item.keys || []).length).length;
    titles.appendChild(el("span", "muted", items.length + " مزوّد · " + ready + " عليه مفتاح"));
    head.appendChild(titles);
    const guide = el("button", "ghost small", "دليل الربط");
    guide.addEventListener("click", () => openLinkingGuide(host));
    head.appendChild(guide);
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
        status.textContent = hasKeys ? "✓ متصل · " + item.kind : "محتاج مفتاح · " + item.kind;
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

  function priceLine(model) {
    const prices = model.prices;
    if (prices && prices.input !== undefined) {
      return "دخل $" + prices.input + " · كاش $" + prices.cached + " · خرج $" + prices.output + " / مليون توكن";
    }
    if (model.cost === 0) return "مجاني";
    if (typeof model.cost === "number") return "$" + model.cost + " للطلب";
    return "السعر مش معلن";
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
    if ((item.keys || []).length) {
      meta.appendChild(el("span", "chip small ok", "متصل"));
    }
    if (item.site) {
      const open = el("button", "link", "افتح موقع المزوّد");
      open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(item.site));
      meta.appendChild(open);
    }
    body.appendChild(meta);
    if (!(item.keys || []).length) {
      body.appendChild(el("p", "warn small",
        "⚠️ محتاج مفتاح " + item.name +
        (item.site ? " — اعمله من موقع المزوّد وارجع الصقه هنا." : " — الصقه هنا بعد ما تعمله.")));
    }
    for (const saved of item.keys || []) {
      const row = el("div", "row");
      row.appendChild(el("span", "shape", saved.shape));
      row.appendChild(el("span", "chip small ok", "محفوظ"));
      body.appendChild(row);
    }
    if (item.key === "muse") {
      body.appendChild(el("p", "hint",
        "Muse خدمة مدفوعة بالاستخدام (pay-as-you-go): لازم وسيلة دفع على حساب ميتا قبل أول نداء، " +
        "وكل طلب بيتحاسب بسعر الموديل اللي بيشتغل."));
      const flow = el("div", "key-flow");
      flow.appendChild(el("span", "path-label", "مفتاح Muse:"));
      const make = el("button", "primary small", "اعمل مفتاح");
      make.addEventListener("click", () => {
        window.SCOpenUrl && window.SCOpenUrl("https://dev.meta.ai/api/auth/login");
        toast(host, "فتحت صفحة Model API جوّه التطبيق — سجّل دخولك بنفسك واعمل المفتاح من API keys");
      });
      flow.appendChild(make);
      const grab = el("button", "ghost small", "التقط المفتاح من الصفحة");
      grab.addEventListener("click", async () => {
        grab.disabled = true;
        grab.textContent = "بقرا الصفحة…";
        const found = await api.captureKey();
        grab.disabled = false;
        grab.textContent = "التقط المفتاح من الصفحة";
        if (!found.ok) { toast(host, found.message || "مش قادر أقرا الصفحة", true); return; }
        if (!(found.keys || []).length) {
          toast(host, "مفيش مفتاح ظاهر في الصفحة — انسخه والصقه من «أضف مفتاح»", true);
          return;
        }
        const value = found.keys[0];
        const saved = await api.addKey({ provider: "muse", value, label: "Muse" });
        if (saved.ok) { toast(host, "المفتاح اتخزن مشفّر: " + saved.shape); render(host); }
        else toast(host, saved.message || "مش قادر أخزن المفتاح", true);
      });
      flow.appendChild(grab);
      body.appendChild(flow);
    }

    const actions = el("div", "home-actions");
    const add = el("button", "primary small", item.keys && item.keys.length ? "مفتاح جديد" : "أضف مفتاح");
    add.addEventListener("click", async () => {
      const value = await window.SCAsk("الصق مفتاح " + item.name,
        { secret: true, hint: "أي كلام مع المفتاح بيتشال تلقائيًا. المفتاح بيتخزن مشفّر على جهازك." });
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

    /* الموديلات والأسعار: كل موديل بسعره الحقيقي، والمختار بيتحدد هنا */
    (async () => {
      try {
        const data = await api.sidecarCall("/providers/models", "GET");
        const mine = (data.items || []).find((row) => row.key === item.key);
        if (!mine || !(mine.models || []).length) return;
        const block = el("div", "models-block");
        block.appendChild(el("strong", "small", "الموديلات والأسعار"));
        for (const model of mine.models) {
          const row = el("div", "model-row" + (mine.picked === model.id ? " picked" : ""));
          row.appendChild(el("span", "model-name", model.label));
          row.appendChild(el("span", "chip small", model.kind));
          row.appendChild(el("span", "model-price", priceLine(model)));
          const pick = el("button", "link", mine.picked === model.id ? "المختار" : "اختار");
          if (mine.picked === model.id) pick.disabled = true;
          pick.addEventListener("click", async () => {
            const res = await api.sidecarCall("/providers/model", "POST",
              { provider: item.key, model: model.id });
            if (res.ok) { toast(host, "الموديل اتظبط: " + model.label); openTile(host, item); }
            else toast(host, res.message || "مش قادر أختار الموديل", true);
          });
          row.appendChild(pick);
          block.appendChild(row);
          if (model.note) block.appendChild(el("p", "hint", model.note));
        }
        body.appendChild(block);
      } catch (error) {
        body.appendChild(el("p", "hint", "تعذّر تحميل الموديلات: " + error.message));
      }
    })();
    box.appendChild(body);
    const existing = host.querySelector(".prov-detail");
    if (existing) existing.remove();
    host.appendChild(box);
  }

  /* إضافة مزوّد: نافذة فيها الاسم والنوع والرابط والمفتاح والموديل الافتراضي. */
  function addCompatible(host) {
    const overlay = el("div", "share-overlay");
    const box = el("div", "share-box creds-box");

    const head = el("div", "share-head");
    head.appendChild(el("strong", "", "إضافة مزوّد"));
    const close = el("button", "mini", "✕");
    head.appendChild(close);
    box.appendChild(head);
    box.appendChild(el("p", "hint", "مزوّد متوافق مع OpenAI: بتحط رابط الـAPI ومفتاحه، "
      + "وبيظهر في القايمة كأنه مزوّد عادي."));

    function field(label, placeholder, secret) {
      const wrap = el("label", "creds-field");
      wrap.appendChild(el("span", "muted small", label));
      const input = el("input");
      input.className = "field";
      if (secret) input.type = "password";
      input.placeholder = placeholder || label;
      wrap.appendChild(input);
      return { wrap, input };
    }

    const nameField = field("اسم المزوّد", "مثلاً: My Gateway");
    const baseField = field("رابط الـ API", "https://api.example.com/v1");
    const modelField = field("الموديل الافتراضي (اختياري)", "gpt-4o-mini");
    const keyField = field("المفتاح (اختياري — تقدر تحطه بعدين)", "sk-…", true);
    const kindWrap = el("label", "creds-field");
    kindWrap.appendChild(el("span", "muted small", "النوع"));
    const kind = el("select");
    kind.className = "field";
    for (const [value, label] of [["text", "نص"], ["image", "صور"], ["video", "فيديو"], ["audio", "صوت"]]) {
      const option = el("option", "", label);
      option.value = value;
      kind.appendChild(option);
    }
    kindWrap.appendChild(kind);

    for (const item of [nameField, baseField, modelField, keyField]) box.appendChild(item.wrap);
    box.appendChild(kindWrap);

    const actions = el("div", "home-actions");
    const save = el("button", "primary small", "أضف");
    const cancel = el("button", "ghost small", "إلغاء");
    actions.appendChild(save);
    actions.appendChild(cancel);
    box.appendChild(actions);

    function done() { overlay.remove(); }
    close.addEventListener("click", done);
    cancel.addEventListener("click", done);
    overlay.addEventListener("click", (event) => { if (event.target === overlay) done(); });

    save.addEventListener("click", async () => {
      const name = (nameField.input.value || "").trim();
      const base = (baseField.input.value || "").trim();
      if (!name) { toast(host, "اكتب اسم المزوّد", true); nameField.input.focus(); return; }
      if (!/^https:\/\//i.test(base)) { toast(host, "رابط الـ API لازم يبدأ بـ https://", true); return; }
      save.disabled = true;
      const result = await api.sidecarCall("/providers/add-compatible", "POST", {
        name, base, key: (keyField.input.value || "").trim(),
        kind: kind.value, model: (modelField.input.value || "").trim(),
      });
      save.disabled = false;
      if (result && result.ok) {
        done();
        toast(host, "اتضاف " + name + " — هتلاقيه في القايمة");
        render(host);
      } else {
        toast(host, (result && result.message) || "مش قادر أضيف", true);
      }
    });

    overlay.appendChild(box);
    document.body.appendChild(overlay);
  }

  /* فتح كارت مزوّد بالاسم من أي مكان في التطبيق (زي اختصار Muse في القايمة). */
  window.SCShowProvider = function (needle) {
    const panel = document.getElementById("providers-panel");
    if (!panel) return false;
    const tiles = [...panel.querySelectorAll(".prov-tile")];
    const tile = tiles.find((node) => (node.textContent || "").includes(needle));
    if (!tile) return false;
    tile.click();
    const detail = panel.querySelector(".prov-detail");
    if (detail) detail.scrollIntoView({ block: "center" });
    return true;
  };

  window.SCSections = window.SCSections || {};
  window.SCSections.providers = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل المزوّدين: " + error.message));
    });
  };
})();
