/* «الحسابات والمنصات» — كارت واحد لكل منصة في الكتالوج كله (مش المشهورة بس):
   الربط + التوكن + حالة القراءة + حالة النشر + آخر منشور + آخر قراءة أرقام. */
(function () {
  const api = window.api;
  const GROUP_ORDER = ["ألعاب", "تواصل", "فيديو", "محتوى", "تجارة وأعمال"];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function num(value) {
    if (value === null || value === undefined || value === "") return "—";
    return Number(value).toLocaleString("en-US");
  }

  const READ_LABEL = { ok: "قراءة شغالة", missing: "ناقص توكن", error: "خطأ قراءة",
                       unsupported: "مش مدعومة", empty: "لسه ما اتقريتش" };

  function toast(host, message, bad) {
    let node = host.querySelector(".toast");
    if (!node) { node = el("div", "toast"); host.prepend(node); }
    node.textContent = message;
    node.className = "toast" + (bad ? " bad" : "");
    clearTimeout(node._timer);
    node._timer = setTimeout(() => node.remove(), 4500);
  }

  let state = { filter: "" };

  /* نافذة حقول القراءة — نفس اللي في «المحتوى والتقارير» */
  function openFields(host, report, platformKey) {
    const fields = report.fields || [];
    if (!fields.length) { toast(host, "المنصة دي مش محتاجة توكن لقراءة الأرقام", true); return; }
    const overlay = el("div", "share-overlay");
    const box = el("div", "share-box");
    const head = el("div", "share-head");
    head.appendChild(el("strong", "", "بيانات قراءة أرقام " + (platformKey || "")));
    const close = el("button", "mini", "✕");
    close.addEventListener("click", () => overlay.remove());
    head.appendChild(close);
    box.appendChild(head);
    if (report.reason) box.appendChild(el("p", "hint", report.reason));
    if (report.help) {
      const where = el("button", "mini", "مكان التوكن");
      where.addEventListener("click", () => window.SCOpenUrl(report.help));
      box.appendChild(where);
    }
    const inputs = {};
    for (const spec of fields) {
      box.appendChild(el("span", "muted small", spec.label));
      const input = el("input");
      input.className = "field";
      input.placeholder = spec.label;
      input.type = spec.secret ? "password" : "text";
      inputs[spec.name] = input;
      box.appendChild(input);
    }
    const actions = el("div", "home-actions");
    const save = el("button", "primary small", "احفظ وجرّب القراءة");
    save.addEventListener("click", async () => {
      const values = {};
      for (const [name, input] of Object.entries(inputs)) if (input.value.trim()) values[name] = input.value.trim();
      if (!Object.keys(values).length) { toast(host, "اكتب البيانات الأول", true); return; }
      const saved = await api.sidecarCall("/accounts/fields", "POST", { key: report.key, fields: values });
      if (!saved.ok) { toast(host, saved.message || "مش قادر أحفظ", true); return; }
      overlay.remove();
      await api.sidecarCall("/reports/refresh", "POST", {});
      render(host);
    });
    const cancel = el("button", "ghost small", "إلغاء");
    cancel.addEventListener("click", () => overlay.remove());
    actions.appendChild(save);
    actions.appendChild(cancel);
    box.appendChild(actions);
    overlay.appendChild(box);
    overlay.addEventListener("click", (event) => { if (event.target === overlay) overlay.remove(); });
    document.body.appendChild(overlay);
  }

  /* تبويب المزوّدين: حالة المفتاح + اختيار الافتراضي للتوليد */
  async function providersTab(host, box) {
    box.innerHTML = "";
    let data = { items: [] }, models = { items: [] };
    try {
      [data, models] = await Promise.all([api.sidecarCall("/providers", "GET"),
                                          api.sidecarCall("/providers/models", "GET")]);
    } catch (error) { /* بنكمل */ }
    const modelOf = new Map();
    for (const item of models.items || []) {
      const list = item.models || item.items || [];
      if (list.length) modelOf.set(item.key, (list[0] || {}).id || (list[0] || {}).key || "");
    }
    const grid = el("div", "platform-grid");
    for (const item of data.items || []) {
      const has = (item.keys || []).length > 0;
      const card = el("div", "platform-card" + (has ? " on" : ""));
      const head = el("div", "pc-head");
      head.appendChild(el("strong", "", item.name || item.key));
      head.appendChild(el("span", "chip small " + (has ? "ok" : "warn"),
        has ? "مفتاح محفوظ" : "محتاج مفتاح"));
      card.appendChild(head);
      card.appendChild(el("span", "pc-meta muted", (item.keys || []).length + " مفتاح · " +
        ((item.models || []).length ? (item.models || []).length + " موديل" : "—")));
      const actions = el("div", "add-row");
      if (has) {
        const test = el("button", "mini", "اختبر");
        test.addEventListener("click", async () => {
          test.disabled = true;
          const result = await api.sidecarCall("/providers/test", "POST", { provider: item.key });
          test.disabled = false;
          toast(host, (result.ok ? "سليم: " : "خطأ: ") + (result.message || ""), !result.ok);
        });
        const makeDefault = el("button", "mini", "خليه الافتراضي");
        makeDefault.addEventListener("click", async () => {
          const model = modelOf.get(item.key);
          if (!model) { toast(host, "المزوّد ده ملوش موديل ظاهر", true); return; }
          const result = await api.sidecarCall("/providers/model", "POST", { provider: item.key, model });
          toast(host, result.ok ? "بقى الافتراضي للتوليد" : (result.message || "مش قادر"), !result.ok);
        });
        actions.appendChild(test);
        actions.appendChild(makeDefault);
      } else {
        const add = el("button", "mini", "حط مفتاح");
        add.addEventListener("click", () => document.querySelector('#nav button[data-id="providers"]')?.click());
        actions.appendChild(add);
      }
      card.appendChild(actions);
      grid.appendChild(card);
    }
    box.appendChild(grid);
  }

  function cardFor(host, item, ctx) {
    const key = (item.key || "").toLowerCase();
    const mine = ctx.linked.get(key) || [];
    const report = ctx.byPlatform.get(key) || {};
    const pub = ctx.pubByKey.get(key) || {};
    const hasReport = !!report.state;
    const supported = hasReport ? report.state !== "unsupported" : false;
    const card = el("div", "platform-card" + (mine.length ? " on" : ""));

    const head = el("div", "pc-head");
    head.appendChild(el("strong", "", item.arabic || item.name));
    head.appendChild(el("span", "muted small", item.name || ""));
    head.appendChild(el("span", "chip small " + (mine.length ? "ok" : ""),
      mine.length ? "مربوط" : "مش مربوط"));
    if (hasReport && !supported) head.appendChild(el("span", "chip small warn", "مش مدعومة"));
    card.appendChild(head);

    if (mine.length) {
      card.appendChild(el("span", "pc-meta muted",
        "الحساب: " + mine.map((row) => row.handle || row.name || "—").join(" · ")));
    }

    const tokenLine = el("div", "pc-row");
    const showToken = hasReport;
    const needsToken = (report.fields || []).some((field) => field.secret);
    tokenLine.appendChild(el("span", "muted small", "التوكن:"));
    tokenLine.appendChild(el("span", "small",
      !hasReport ? "—" : (!supported ? "—" : (pub.configured ? "محفوظ للنشر"
        : (needsToken ? "ناقص" : "مش مطلوب")))));
    if (hasReport && supported) {
      const setToken = el("button", "mini", "حط/غيّر التوكن");
      setToken.addEventListener("click", () => openFields(host, report, key));
      tokenLine.appendChild(setToken);
    }
    if (showToken) card.appendChild(tokenLine);

    const stateRow = el("div", "pc-row");
    stateRow.appendChild(el("span", "chip small " + (report.state === "ok" ? "ok" : "warn"),
      hasReport ? (READ_LABEL[report.state] || "مش مدعومة") : "مش مربوط"));
    stateRow.appendChild(el("span", "chip small " + (pub.configured ? "ok" : "warn"),
      pub.configured ? "نشر جاهز" : (hasReport ? "نشر محتاج بيانات" : "نشر مش جاهز")));
    card.appendChild(stateRow);
    if (report.reason) card.appendChild(el("span", "hint small", report.reason));

    const bits = [];
    if (report.updated) bits.push("آخر قراءة: " + report.updated);
    if (report.followers !== null && report.followers !== undefined) bits.push("المتابعين: " + num(report.followers));
    if (ctx.lastPost && key === "facebook" && ctx.lastPost.created_at) bits.push("آخر منشور: " + ctx.lastPost.created_at);
    if (bits.length) card.appendChild(el("span", "pc-meta muted", bits.join(" · ")));

    if (key === "facebook") {
      const tokenRow = el("div", "pc-row");
      const check = el("button", "mini", "افحص صلاحية النشر");
      const verdict = el("span", "hint small", "");
      check.addEventListener("click", async () => {
        check.disabled = true;
        const info = await api.sidecarCall("/assistant/publish/token", "POST", {});
        check.disabled = false;
        if (!info || info.ok === false) {
          verdict.className = "warn small";
          verdict.textContent = (info && info.message) || "مفيش توكن فيسبوك محفوظ";
          return;
        }
        const parts = ["التوكن موجود (" + (info.source === "accounts" ? "من الحساب المربوط" : "من بيانات المنصة") + ")"];
        parts.push(info.canPost ? "pages_manage_posts موجودة ✓"
          : "التوكن مش مسموح له ينشر — محتاج pages_manage_posts");
        if (info.pageName) parts.push("الصفحة: " + info.pageName);
        if (info.page) parts.push("Page ID: " + info.page);
        verdict.className = info.canPost ? "hint small" : "warn small";
        verdict.textContent = parts.join(" · ");
      });
      tokenRow.appendChild(check);
      tokenRow.appendChild(verdict);
      card.appendChild(tokenRow);
    }


    const actions = el("div", "add-row");
    if (supported) {
      const publishBtn = el("button", "primary small", "انشر");
      publishBtn.addEventListener("click", () => {
        window.SCPublishPlatform = key;
        document.querySelector('#nav button[data-id="assistantPublish"]')?.click();
      });
      const refreshBtn = el("button", "ghost small", "حدّث الأرقام");
      refreshBtn.addEventListener("click", async () => {
        refreshBtn.disabled = true;
        await api.sidecarCall("/reports/refresh", "POST", {});
        refreshBtn.disabled = false;
        render(host);
      });
      const testBtn = el("button", "ghost small", "اختبر");
      testBtn.addEventListener("click", async () => {
        testBtn.disabled = true;
        const result = await api.sidecarCall("/reports/refresh", "POST", {});
        testBtn.disabled = false;
        const failed = (result.results || []).filter((row) => !row.ok);
        toast(host, failed.length ? "فشل: " + failed.map((row) => row.message).join(" · ")
                                  : "كل المنصات اتقرت", failed.length > 0);
        render(host);
      });
      actions.appendChild(publishBtn);
      actions.appendChild(refreshBtn);
      actions.appendChild(testBtn);
    } else {
      const link = el("button", "mini", "اربط الحساب");
      link.addEventListener("click", () => {
        if (window.SCNewAccount) window.SCNewAccount(host, () => render(host));
        else toast(host, "نافذة الربط مش متاحة", true);
      });
      actions.appendChild(link);
    }
    card.appendChild(actions);
    return card;
  }

  async function render(host) {
    host.innerHTML = "";
    const wrap = el("div", "hub-platforms");
    host.appendChild(wrap);

    let platforms = { items: [], categories: [] }, accounts = { items: [] },
        reports = { rows: [] }, publishers = { items: [] }, history = { items: [] };
    try {
      [platforms, accounts, reports, publishers, history] = await Promise.all([
        api.sidecarCall("/platforms", "GET"), api.sidecarCall("/accounts", "GET"),
        api.sidecarCall("/reports", "GET"), api.sidecarCall("/publishers", "GET"),
        api.sidecarCall("/assistant/publish/history", "GET"),
      ]);
    } catch (error) { /* بنكمل باللي معانا */ }

    const linked = new Map();
    for (const item of accounts.items || []) {
      const key = (item.platform || "").toLowerCase();
      if (!linked.has(key)) linked.set(key, []);
      linked.get(key).push(item);
    }
    const byPlatform = new Map();
    for (const row of reports.rows || []) {
      const key = (row.platform || "").toLowerCase();
      if (!byPlatform.has(key)) byPlatform.set(key, row);
    }
    const pubByKey = new Map();
    for (const item of publishers.items || []) pubByKey.set(item.key, item);
    const ctx = { linked, byPlatform, pubByKey, lastPost: (history.items || [])[0] || null };

    const tabs = el("div", "add-row");
    const tabPlatforms = el("button", "primary small", "المنصات");
    const tabProviders = el("button", "ghost small", "المزوّدين");
    tabs.appendChild(tabPlatforms);
    tabs.appendChild(tabProviders);
    wrap.appendChild(tabs);
    const providersBox = el("div");
    tabPlatforms.addEventListener("click", () => {
      tabPlatforms.className = "primary small";
      tabProviders.className = "ghost small";
      providersBox.hidden = true;
      body.hidden = false;
    });
    tabProviders.addEventListener("click", () => {
      tabProviders.className = "primary small";
      tabPlatforms.className = "ghost small";
      body.hidden = true;
      providersBox.hidden = false;
      providersTab(host, providersBox);
    });
    wrap.appendChild(providersBox);
    providersBox.hidden = true;

    const top = el("div", "hub-top");
    top.appendChild(el("h3", "", "الحسابات والمنصات"));
    top.appendChild(el("span", "hint", "كل منصة في الكتالوج — اربطها مرة، والتوكن يخدم النشر وقراءة الأرقام."));
    const search = el("input");
    search.className = "field";
    search.placeholder = "دوّر على منصة…";
    search.value = state.filter;
    search.style.maxWidth = "240px";
    search.addEventListener("input", () => { state.filter = search.value; paint(); });
    top.appendChild(search);
    wrap.appendChild(top);

    const body = el("div");
    wrap.appendChild(body);
    const byKey = new Map((platforms.items || []).map((item) => [item.key, item]));

    function paint() {
      body.innerHTML = "";
      const needle = state.filter.trim().toLowerCase();
      const categories = (platforms.categories || []).slice().sort((a, b) => {
        const ia = GROUP_ORDER.indexOf(a.title);
        const ib = GROUP_ORDER.indexOf(b.title);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
      });
      let shownTotal = 0;
      for (const category of categories) {
        const cards = [];
        for (const key of category.keys || []) {
          const item = byKey.get(key);
          if (!item) continue;
          if (needle && !((item.arabic || "") + " " + (item.name || "")).toLowerCase().includes(needle)) continue;
          cards.push(item);
        }
        if (!cards.length) continue;
        shownTotal += cards.length;
        const section = el("div", "hub-group");
        const title = el("div", "hub-group-head");
        title.appendChild(el("strong", "", category.title));
        title.appendChild(el("span", "muted small", cards.length + " منصة"));
        section.appendChild(title);
        const grid = el("div", "platform-grid");
        for (const item of cards) grid.appendChild(cardFor(host, item, ctx));
        section.appendChild(grid);
        body.appendChild(section);
      }
      if (!shownTotal) body.appendChild(el("p", "empty", "مفيش منصة بالاسم ده"));
    }

    paint();
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.platforms = function (host) { render(host); };
})();
