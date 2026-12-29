/* «الحسابات والمنصات» — القائمة الكاملة ظاهرة افتراضيًا بكل أقسامها.
   الحالة والقدرات جاية من platforms_api بصراحة: الكتالوج/اليدوي مش مربوط
   ومش تلقائي، وواتساب الشخصي جهاز مرتبط عبر WhatsApp Web الرسمي فقط. */
(function () {
  const api = window.api;
  const GROUP_ORDER = ["global", "regional", "other", "read_only", "custom"];
  const GROUP_LABELS = {
    global: "منصات عالمية", regional: "منصات إقليمية", other: "منصات أخرى",
    read_only: "قراءة فقط", custom: "إضافات مخصصة",
  };
  const STATUS_LABELS = {
    connected: "مربوط", configured: "مُهيأ", manual: "يدوي",
    catalog: "في الكتالوج فقط", setup_required: "محتاج إعداد",
    read_only: "قراءة فقط", disabled: "متوقف",
  };
  const CAPABILITY_LABELS = {
    publish: "نشر API", read: "قراءة أرقام", share: "فتح صفحة مشاركة",
    manual: "يدوي", live: "بث مباشر", video: "فيديو", image: "صور", text: "نص",
  };
  const WHATSAPP_LABELS = {
    not_linked: "غير مربوط", waiting_pairing: "في انتظار تأكيد الهاتف",
    linked: "مربوط كجهاز مرتبط", expired: "انتهت الجلسة",
    disconnected: "مفصول",
  };
  const READ_LABEL = { ok: "قراءة شغالة", missing: "ناقص توكن", error: "خطأ قراءة",
                       unsupported: "مش مدعومة", empty: "لسه ما اتقريتش" };

  let state = { filter: "", capability: "", status: "", group: "",
                whatsappDraft: "" };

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

  function toast(host, message, bad) {
    let node = host.querySelector(".toast");
    if (!node) { node = el("div", "toast"); host.prepend(node); }
    node.textContent = message;
    node.className = "toast" + (bad ? " bad" : "");
    clearTimeout(node._timer);
    node._timer = setTimeout(() => node.remove(), 4500);
  }

  async function call(path, method, payload) {
    try {
      return await api.sidecarCall(path, method, payload || {});
    } catch (error) {
      return { ok: false, message: "الخدمة مش متاحة دلوقتي" };
    }
  }

  function maskPhone(value) {
    const digits = String(value || "").replace(/\D/g, "");
    if (digits.length < 7 || digits.length > 15) return "";
    return "•••" + digits.slice(-2);
  }

  function platformUrl(item) {
    if (item.login) return item.login;
    if (!item.site) return "";
    return /^https?:\/\//.test(item.site) ? item.site : "https://" + item.site;
  }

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
      where.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(report.help));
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
      for (const [name, input] of Object.entries(inputs)) {
        if (input.value.trim()) values[name] = input.value.trim();
      }
      if (!Object.keys(values).length) { toast(host, "اكتب البيانات الأول", true); return; }
      const saved = await call("/accounts/fields", "POST", { key: report.key, fields: values });
      if (!saved.ok) { toast(host, saved.message || "مش قادر أحفظ", true); return; }
      overlay.remove();
      await call("/reports/refresh", "POST", {});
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
          const result = await call("/providers/test", "POST", { provider: item.key });
          test.disabled = false;
          toast(host, (result.ok ? "سليم: " : "خطأ: ") + (result.message || ""), !result.ok);
        });
        const makeDefault = el("button", "mini", "خليه الافتراضي");
        makeDefault.addEventListener("click", async () => {
          const model = modelOf.get(item.key);
          if (!model) { toast(host, "المزوّد ده ملوش موديل ظاهر", true); return; }
          const result = await call("/providers/model", "POST", { provider: item.key, model });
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

  async function render(host) {
    host.innerHTML = "";
    const wrap = el("div", "hub-platforms");
    wrap.dir = "rtl";
    host.appendChild(wrap);

    let platforms = { items: [], categories: [], groups: [], favorites: [], recent: [] },
        accounts = { items: [] }, reports = { rows: [] },
        publishers = { items: [] }, history = { items: [] };
    try {
      [platforms, accounts, reports, publishers, history] = await Promise.all([
        api.sidecarCall("/platforms", "GET"), api.sidecarCall("/accounts", "GET"),
        api.sidecarCall("/reports", "GET"), api.sidecarCall("/publishers", "GET"),
        api.sidecarCall("/assistant/publish/history", "GET"),
      ]);
    } catch (error) { /* بنكمل باللي معانا */ }

    const items = platforms.items || [];
    const byKey = new Map(items.map((item) => [item.key, item]));
    let favorites = (platforms.favorites || []).filter((key) => byKey.has(key));
    let recent = (platforms.recent || []).filter((key) => byKey.has(key));
    let whatsapp = platforms.whatsappPersonal ||
      { status: "not_linked", updatedAt: "", phoneHint: "" };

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
    const lastPost = (history.items || [])[0] || null;

    const tabs = el("div", "add-row");
    const tabPlatforms = el("button", "primary small", "المنصات");
    const tabProviders = el("button", "ghost small", "المزوّدين");
    tabs.appendChild(tabPlatforms);
    tabs.appendChild(tabProviders);
    wrap.appendChild(tabs);
    const providersBox = el("div");
    providersBox.hidden = true;

    const top = el("div", "hub-top");
    top.appendChild(el("h3", "", "الحسابات والمنصات"));
    top.appendChild(el("span", "hint",
      "القائمة الكاملة ظاهرة كلها (" + items.length + " منصة) — المفضلة والأخيرة فوق، وكل الأقسام تحتها."));
    wrap.appendChild(top);

    const filters = el("div", "add-row");
    const search = el("input");
    search.className = "field";
    search.placeholder = "دوّر على منصة…";
    search.value = state.filter;
    search.style.maxWidth = "240px";
    search.addEventListener("input", () => { state.filter = search.value; paint(); });
    filters.appendChild(search);

    function filterSelect(label, value, options, onChange) {
      const select = el("select");
      select.className = "field";
      select.style.maxWidth = "190px";
      select.setAttribute("aria-label", label);
      const all = el("option", "", label + ": الكل");
      all.value = "";
      select.appendChild(all);
      for (const [key, text] of options) {
        const option = el("option", "", text);
        option.value = key;
        select.appendChild(option);
      }
      select.value = value;
      select.addEventListener("change", () => { onChange(select.value); paint(); });
      return select;
    }
    filters.appendChild(filterSelect("القدرة", state.capability,
      Object.entries(CAPABILITY_LABELS), (value) => { state.capability = value; }));
    filters.appendChild(filterSelect("الحالة", state.status,
      Object.entries(STATUS_LABELS), (value) => { state.status = value; }));
    filters.appendChild(filterSelect("القسم", state.group,
      GROUP_ORDER.map((key) => [key, GROUP_LABELS[key]]),
      (value) => { state.group = value; }));
    const clearFilters = el("button", "ghost small", "اعرض الكل");
    clearFilters.addEventListener("click", () => {
      state = { ...state, filter: "", capability: "", status: "", group: "" };
      render(host);
    });
    filters.appendChild(clearFilters);
    wrap.appendChild(filters);

    if ((platforms.alerts || []).length) {
      const banner = el("div", "banner conn-alerts");
      banner.appendChild(el("strong", "", "تنبيه ربط: "));
      banner.appendChild(el("span", "", platforms.alerts.map(
        (alert) => alert.name + " — " + alert.label).join(" · ")));
      wrap.appendChild(banner);
    }
    const whatsappBox = el("div");
    wrap.appendChild(whatsappBox);
    const body = el("div");
    wrap.appendChild(body);
    wrap.appendChild(providersBox);

    tabPlatforms.addEventListener("click", () => {
      tabPlatforms.className = "primary small";
      tabProviders.className = "ghost small";
      providersBox.hidden = true;
      whatsappBox.hidden = false;
      body.hidden = false;
      filters.hidden = false;
      top.hidden = false;
    });
    tabProviders.addEventListener("click", () => {
      tabProviders.className = "primary small";
      tabPlatforms.className = "ghost small";
      body.hidden = true;
      whatsappBox.hidden = true;
      filters.hidden = true;
      top.hidden = true;
      providersBox.hidden = false;
      providersTab(host, providersBox);
    });

    async function markRecent(key) {
      if (!byKey.has(key)) return;
      recent = [key, ...recent.filter((item) => item !== key)].slice(0, 12);
      const result = await call("/platforms/recent", "POST", { key });
      if (result.ok && Array.isArray(result.recent)) {
        recent = result.recent.filter((item) => byKey.has(item));
      }
      paint();
    }

    async function toggleFavorite(item) {
      const wanted = !favorites.includes(item.key);
      const result = await call("/platforms/favorite", "POST",
        { key: item.key, favorite: wanted });
      if (!result.ok) {
        toast(host, result.message || "مش قادر أحفظ المفضلة", true);
        return;
      }
      favorites = Array.isArray(result.favorites)
        ? result.favorites.filter((key) => byKey.has(key))
        : (wanted ? [item.key, ...favorites] : favorites.filter((key) => key !== item.key));
      item.favorite = favorites.includes(item.key);
      paint();
    }

    function openPlatform(item) {
      const url = platformUrl(item);
      if (!url) { toast(host, item.nextStep || "المنصة دي ملهاش رابط فتح مباشر", true); return; }
      if (window.SCOpenUrl) window.SCOpenUrl(url);
      else toast(host, "المتصفح الداخلي مش متاح", true);
      markRecent(item.key);
    }

    async function connectPlatform(item) {
      await markRecent(item.key);
      if (item.key === "whatsapp") {
        whatsappBox.scrollIntoView({ behavior: "smooth", block: "start" });
        toast(host, "أكمل ربط واتساب الشخصي من قسمه فوق عبر QR أو كود الإقران");
        return;
      }
      if (item.key === "custom_json" || item.group === "custom") {
        document.querySelector('#nav button[data-id="plugins"]')?.click();
        return;
      }
      if (item.key === "youtube") {
        document.querySelector('#nav button[data-id="assistantPublish"]')?.click();
        toast(host, "أكمل Google OAuth لرفع يوتيوب من مركز الربط/مساعد النشر");
        return;
      }
      const pub = pubByKey.get(item.publisherKey || item.key);
      if (pub && (pub.fields || []).length) {
        const made = await call("/secure-link/start", "POST", { platform: pub.key });
        if (made.ok && made.url && window.SCOpenUrl) {
          window.SCOpenUrl(made.url);
          toast(host, "افتح الصفحة الآمنة واكتب بيانات الربط مرة واحدة");
          return;
        }
      }
      if (window.SCNewAccount) {
        window.SCNewAccount(host, () => render(host));
        return;
      }
      openPlatform(item);
    }

    async function testPlatform(item, button) {
      button.disabled = true;
      let result;
      if (item.key === "facebook") {
        result = await call("/assistant/publish/token", "POST", {});
        const message = result && result.ok !== false
          ? (result.canPost ? "توكن فيسبوك يقدر ينشر على الصفحة" :
             "التوكن موجود لكنه لا يملك pages_manage_posts")
          : ((result && result.message) || "مفيش توكن فيسبوك محفوظ");
        toast(host, message, !(result && result.canPost));
      } else if (item.pluginKind === "read") {
        result = await call("/plugins/check", "POST",
          { key: item.publisherKey || item.key, read: true });
        toast(host, (result.ok ? "القراءة شغالة: " : "خطأ: ") +
          (result.message || ""), !result.ok);
      } else if (pubByKey.has(item.publisherKey || item.key)) {
        result = await call("/plugins/check", "POST",
          { key: item.publisherKey || item.key });
        toast(host, (result.ok ? "سليم: " : "خطأ: ") + (result.message || ""), !result.ok);
      } else if ((item.capabilities || []).includes("read")) {
        result = await call("/reports/refresh", "POST", {});
        const failed = (result.results || []).filter((row) => !row.ok);
        toast(host, failed.length ? "فشل قراءة بعض المنصات" : "اتحدثت قراءة الأرقام",
          failed.length > 0);
      } else {
        toast(host, "مفيش اختبار API للمنصة دي — هي يدوية/كتالوج فقط", true);
      }
      button.disabled = false;
      markRecent(item.key);
    }

    async function disconnectPlatform(item) {
      const key = item.publisherKey || item.key;
      if (!confirm("تفصل بيانات ربط " + (item.arabic || item.name) +
                   " من مساحة عملك؟ الحساب نفسه على المنصة مش هيتمسح.")) return;
      const result = await call("/plugins/disconnect", "POST", { key });
      if (!result.ok) {
        toast(host, result.message || "فشل الفصل", true);
        return;
      }
      toast(host, "اتفصلت بيانات الربط من التطبيق");
      render(host);
    }

    function cardFor(item) {
      const key = (item.key || "").toLowerCase();
      const mine = linked.get(key) || [];
      const report = byPlatform.get(key) || {};
      const pub = pubByKey.get(item.publisherKey || key) || {};
      const status = item.status || "catalog";
      const card = el("div", "platform-card" +
        (status === "connected" || status === "configured" ? " on" : ""));

      const head = el("div", "pc-head");
      head.appendChild(el("strong", "", item.arabic || item.name));
      head.appendChild(el("span", "muted small", item.name || ""));
      head.appendChild(el("span", "chip small status-" + status,
        item.statusLabel || STATUS_LABELS[status] || status));
      head.appendChild(el("span", "chip small " + (item.automaticPublish ? "ok" : "warn"),
        item.automaticPublish ? "نشر تلقائي بعد الموافقة" : "مش تلقائي"));
      const favorite = el("button", "mini", favorites.includes(key) ? "★ مفضلة" : "☆ مفضلة");
      favorite.setAttribute("aria-label", "تبديل مفضلة " + (item.arabic || item.name));
      favorite.addEventListener("click", () => toggleFavorite(item));
      head.appendChild(favorite);
      card.appendChild(head);

      if (item.about) card.appendChild(el("span", "pc-meta muted", item.about));
      if (mine.length) {
        card.appendChild(el("span", "pc-meta muted",
          "حساب محفوظ: " + mine.map((row) => row.handle || row.name || "—").join(" · ")));
      } else if (item.handles && item.handles.some(Boolean)) {
        card.appendChild(el("span", "pc-meta muted",
          "حساب محفوظ: " + item.handles.filter(Boolean).join(" · ")));
      }

      const caps = el("div", "pc-row");
      const badges = item.capabilityBadges && item.capabilityBadges.length
        ? item.capabilityBadges
        : (item.capabilities || []).map((cap) => ({ key: cap, label: CAPABILITY_LABELS[cap] || cap }));
      for (const badge of badges) caps.appendChild(el("span", "chip small", badge.label));
      if (badges.length) card.appendChild(caps);

      const details = [
        ["طريقة الربط", item.authLabel || item.authMethod],
        ["التكلفة", item.cost],
        ["الموافقة/App Review", item.approval],
        ["الحدود", item.limits],
        ["الخطوة التالية", item.nextStep],
      ];
      for (const [label, value] of details) {
        if (!value) continue;
        const row = el("div", "pc-row");
        row.appendChild(el("span", "muted small", label + ":"));
        row.appendChild(el("span", "small", value));
        card.appendChild(row);
      }

      if (report.state) {
        const row = el("div", "pc-row");
        row.appendChild(el("span", "chip small " + (report.state === "ok" ? "ok" : "warn"),
          READ_LABEL[report.state] || "مش مدعومة"));
        if (report.followers !== null && report.followers !== undefined) {
          row.appendChild(el("span", "muted small", "المتابعين: " + num(report.followers)));
        }
        if (report.updated) row.appendChild(el("span", "muted small", "آخر قراءة: " + report.updated));
        card.appendChild(row);
        if (report.reason) card.appendChild(el("span", "hint small", report.reason));
      }
      if (key === "facebook" && lastPost && lastPost.created_at) {
        card.appendChild(el("span", "pc-meta muted", "آخر منشور: " + lastPost.created_at));
      }
      if (item.linkGuide) {
        const guide = el("details", "link-guide-box");
        guide.appendChild(el("summary", "", "خطوات الربط: " + item.linkGuide.title));
        const steps = el("ol", "guide-steps-list");
        for (const step of item.linkGuide.steps || []) steps.appendChild(el("li", "", step));
        guide.appendChild(steps);
        if (item.linkGuide.warning) guide.appendChild(el("p", "warn small", item.linkGuide.warning));
        card.appendChild(guide);
      }

      const actions = el("div", "add-row");
      const canDraft = (item.capabilities || []).some((cap) =>
        ["publish", "share"].includes(cap)) && key !== "custom_json";
      if (canDraft) {
        const draft = el("button", "primary small",
          item.automaticPublish ? "جهّز منشور" : "جهّز مسودة يدوية");
        draft.addEventListener("click", async () => {
          await markRecent(key);
          window.SCPublishPlatform = key;
          document.querySelector('#nav button[data-id="assistantPublish"]')?.click();
        });
        actions.appendChild(draft);
      }

      const connectLabel = status === "catalog" ? "افتح يدويًا" :
        status === "manual" ? "إعداد/فتح يدوي" :
        status === "connected" || status === "configured" || status === "read_only"
          ? "تعديل الربط" : "إعداد الربط";
      const connect = el("button", "ghost small", connectLabel);
      connect.addEventListener("click", () => {
        if (status === "catalog") openPlatform(item);
        else connectPlatform(item);
      });
      actions.appendChild(connect);

      if (platformUrl(item) && status !== "catalog") {
        const open = el("button", "ghost small", "افتح المنصة");
        open.addEventListener("click", () => openPlatform(item));
        actions.appendChild(open);
      }

      const canTest = pubByKey.has(item.publisherKey || key) ||
        (item.capabilities || []).includes("read");
      if (canTest) {
        const test = el("button", "ghost small", "اختبر");
        test.addEventListener("click", () => testPlatform(item, test));
        actions.appendChild(test);
      }
      if (report.state && report.state !== "unsupported" && (report.fields || []).length) {
        const fields = el("button", "ghost small", "بيانات القراءة");
        fields.addEventListener("click", () => openFields(host, report, key));
        actions.appendChild(fields);
      }
      if (item.configured && pubByKey.has(item.publisherKey || key)) {
        const disconnect = el("button", "ghost small danger", "فصل الربط");
        disconnect.addEventListener("click", () => disconnectPlatform(item));
        actions.appendChild(disconnect);
      }
      card.appendChild(actions);
      return card;
    }

    function matches(item) {
      const needle = state.filter.trim().toLowerCase();
      const haystack = [item.arabic, item.name, item.key, item.category,
                        item.groupLabel, item.about].join(" ").toLowerCase();
      if (needle && !haystack.includes(needle)) return false;
      if (state.capability && !(item.capabilities || []).includes(state.capability)) return false;
      if (state.status && item.status !== state.status) return false;
      if (state.group && item.group !== state.group) return false;
      return true;
    }

    function section(title, rows, emptyText) {
      const box = el("div", "hub-group");
      const head = el("div", "hub-group-head");
      head.appendChild(el("strong", "", title));
      head.appendChild(el("span", "muted small", rows.length + " منصة"));
      box.appendChild(head);
      if (!rows.length) {
        box.appendChild(el("p", "empty", emptyText));
        return box;
      }
      const grid = el("div", "platform-grid");
      for (const item of rows) grid.appendChild(cardFor(item));
      box.appendChild(grid);
      return box;
    }

    function paint() {
      body.innerHTML = "";
      const favoriteRows = favorites.map((key) => byKey.get(key)).filter(Boolean).filter(matches);
      const recentRows = recent.map((key) => byKey.get(key)).filter(Boolean).filter(matches);
      body.appendChild(section("المفضلة", favoriteRows,
        "لسه مفيش مفضلة مطابقة — دوس ☆ على أي منصة."));
      body.appendChild(section("الأخيرة", recentRows,
        "لسه مفيش منصات أخيرة مطابقة."));

      const fullHead = el("div", "hub-group-head");
      fullHead.appendChild(el("strong", "", "القائمة الكاملة"));
      fullHead.appendChild(el("span", "muted small",
        items.filter(matches).length + " من " + items.length + " منصة ظاهرة بالفلاتر الحالية"));
      body.appendChild(fullHead);
      for (const group of GROUP_ORDER) {
        const rows = items.filter((item) => item.group === group).filter(matches);
        body.appendChild(section(GROUP_LABELS[group], rows,
          "مفيش منصة في القسم ده مطابقة للفلاتر الحالية."));
      }
    }

    async function setWhatsappStatus(status, phoneHint) {
      const payload = { status };
      if (phoneHint) payload.phoneHint = phoneHint;
      const result = await call("/platforms/whatsapp/status", "POST", payload);
      if (result.ok) {
        whatsapp = result.whatsappPersonal || result;
      } else {
        whatsapp = { ...whatsapp, status, phoneHint: phoneHint || whatsapp.phoneHint || "" };
        toast(host, result.message || "اتغيرت الحالة في الواجهة بس؛ حفظها محتاج توصيل الخدمة", true);
      }
      paintWhatsapp();
      return result;
    }

    function paintWhatsapp() {
      whatsappBox.innerHTML = "";
      const personal = el("div", "hub-group");
      const head = el("div", "hub-group-head");
      head.appendChild(el("strong", "", "واتساب الشخصي داخل التطبيق"));
      head.appendChild(el("span", "chip small " +
        (whatsapp.status === "linked" ? "ok" : "warn"),
        WHATSAPP_LABELS[whatsapp.status] || whatsapp.status || "غير مربوط"));
      head.appendChild(el("span", "chip small warn", "يدوي — مش تلقائي"));
      personal.appendChild(head);

      const card = el("div", "platform-card" + (whatsapp.status === "linked" ? " on" : ""));
      card.appendChild(el("p", "hint",
        "رقم الهاتف وحده لا يكفي لربط واتساب الشخصي. الربط الرسمي بيتم من WhatsApp Web " +
        "كجهاز مرتبط، ولازم تأكّد من هاتفك بمسح QR أو إدخال كود الإقران. التطبيق لا يطلب " +
        "كلمة مرور ولا كود إقران ولا يخزن جلسة أو كوكيز."));
      if (whatsapp.phoneHint) {
        card.appendChild(el("span", "pc-meta muted", "تلميح الرقم المحفوظ: " + whatsapp.phoneHint));
      }
      if (whatsapp.updatedAt) {
        card.appendChild(el("span", "pc-meta muted", "آخر تحديث للحالة: " + whatsapp.updatedAt));
      }

      const phoneRow = el("div", "add-row");
      const phone = el("input");
      phone.className = "field";
      phone.type = "tel";
      phone.autocomplete = "off";
      phone.placeholder = "رقمك الدولي للإرشاد فقط — مش هيتخزن كاملًا";
      phone.style.maxWidth = "340px";
      phoneRow.appendChild(phone);
      const hint = el("span", "muted small", "هنحتفظ بتلميح مقنع بس عند الحفظ.");
      phoneRow.appendChild(hint);
      card.appendChild(phoneRow);

      const steps = el("div", "pc-meta muted");
      steps.appendChild(el("span", "", "1) افتح WhatsApp Web الرسمي داخل التطبيق."));
      steps.appendChild(el("span", "", "2) من هاتفك: الإعدادات ← الأجهزة المرتبطة ← ربط جهاز."));
      steps.appendChild(el("span", "", "3) امسح QR، أو اختر الربط برقم الهاتف واكتب كود الإقران في هاتفك نفسه."));
      steps.appendChild(el("span", "", "4) ارجع هنا وعلّم الحالة «مربوط» بعد ما تظهر المحادثات."));
      card.appendChild(steps);

      const actions = el("div", "add-row");
      const open = el("button", "primary small", "افتح WhatsApp Web الرسمي");
      open.addEventListener("click", async () => {
        const maskedHint = maskPhone(phone.value) || whatsapp.phoneHint || "";
        if (phone.value.trim() && !maskedHint) {
          toast(host, "اكتب الرقم بصيغة دولية صحيحة أو سيبه فاضي", true);
          return;
        }
        await setWhatsappStatus("waiting_pairing", maskedHint);
        if (typeof window.SCOpenWhatsAppPersonal === "function") {
          window.SCOpenWhatsAppPersonal(maskedHint);
        } else if (window.SCOpenUrl) {
          window.SCOpenUrl("https://web.whatsapp.com/");
        } else {
          toast(host, "المتصفح الداخلي مش متاح", true);
        }
        phone.value = "";
        markRecent("whatsapp");
      });
      actions.appendChild(open);
      for (const [status, label] of [
        ["waiting_pairing", "في انتظار التأكيد"],
        ["linked", "مربوط"],
        ["expired", "انتهت الجلسة"],
        ["disconnected", "مفصول"],
      ]) {
        const button = el("button", "ghost small", label);
        button.addEventListener("click", () =>
          setWhatsappStatus(status, maskPhone(phone.value) || whatsapp.phoneHint || ""));
        actions.appendChild(button);
      }
      const clear = el("button", "ghost small danger", "مسح جلسة واتساب من التطبيق");
      clear.addEventListener("click", async () => {
        if (!confirm("تمسح جلسة واتساب الشخصي من التطبيق؟ هتحتاج تأكيد QR/كود إقران من هاتفك تاني.")) return;
        const result = await call("/platforms/whatsapp/clear", "POST", {});
        if (typeof window.SCClearWhatsAppSession === "function") {
          await window.SCClearWhatsAppSession();
        }
        whatsapp = result.ok
          ? (result.whatsappPersonal || result)
          : { status: "not_linked", updatedAt: "", phoneHint: "" };
        if (!result.ok) toast(host, result.message || "اتمسحت من الواجهة؛ توصيل الخدمة لسه محتاج تأكيد", true);
        else toast(host, "اتمسحت علامة وجلسة واتساب من التطبيق");
        paintWhatsapp();
      });
      actions.appendChild(clear);
      card.appendChild(actions);

      const draftHead = el("div", "pc-head");
      draftHead.appendChild(el("strong", "", "مسودة إرسال يدوي"));
      draftHead.appendChild(el("span", "chip small warn", "معاينة وموافقة صريحة قبل أي إرسال"));
      card.appendChild(draftHead);
      const draft = el("textarea");
      draft.className = "field";
      draft.rows = 3;
      draft.placeholder = "اكتب مسودة الرسالة هنا…";
      draft.value = state.whatsappDraft;
      draft.addEventListener("input", () => { state.whatsappDraft = draft.value; });
      card.appendChild(draft);
      const preview = el("p", "hint small", "");
      const approvalRow = el("div", "add-row");
      const approval = el("input", "sc-checkbox");
      approval.type = "checkbox";
      const approvalLabel = el("label", "small",
        "راجعت المعاينة وموافق أفتح واتساب وأرسل بنفسي لجهة واحدة");
      approvalLabel.prepend(approval);
      approvalRow.appendChild(approvalLabel);
      const previewButton = el("button", "ghost small", "معاينة المسودة");
      const sendButton = el("button", "primary small", "افتح واتساب للإرسال اليدوي");
      sendButton.disabled = true;
      previewButton.addEventListener("click", () => {
        const text = draft.value.trim();
        preview.textContent = text ? "المعاينة: " + text : "اكتب مسودة الأول.";
        sendButton.disabled = !(text && approval.checked);
      });
      approval.addEventListener("change", () => {
        sendButton.disabled = !(draft.value.trim() && approval.checked);
      });
      sendButton.addEventListener("click", () => {
        const text = draft.value.trim();
        if (!text || !approval.checked) return;
        if (window.SCOpenUrl) {
          window.SCOpenUrl("https://wa.me/?text=" + encodeURIComponent(text));
        }
        toast(host, "اتفتح واتساب — اختر جهة واحدة وراجع الرسالة واضغط إرسال بنفسك");
        markRecent("whatsapp");
      });
      approvalRow.appendChild(previewButton);
      approvalRow.appendChild(sendButton);
      card.appendChild(approvalRow);
      card.appendChild(preview);
      card.appendChild(el("p", "warn small",
        "ممنوع الإرسال الجماعي أو السبام أو أي أتمتة واتساب غير رسمية؛ كل رسالة يدوية وبموافقتك."));
      personal.appendChild(card);
      whatsappBox.appendChild(personal);

      const businessItem = byKey.get("whatsapp business");
      const business = el("div", "hub-group");
      const businessHead = el("div", "hub-group-head");
      businessHead.appendChild(el("strong", "", "WhatsApp Business Cloud API"));
      businessHead.appendChild(el("span", "chip small warn", "محتاج إعداد — منفصل عن الشخصي"));
      business.appendChild(businessHead);
      const businessCard = el("div", "platform-card");
      businessCard.appendChild(el("p", "hint",
        "ده مسار أعمال مستقل برقم مخصص وMeta Business وقوالب معتمدة ورسوم محادثات محتملة. " +
        "مش هو واتسابك الشخصي ومش مربوط تلقائيًا هنا."));
      if (businessItem) {
        businessCard.appendChild(el("span", "pc-meta muted",
          "الخطوة التالية: " + (businessItem.nextStep || "")));
      }
      const businessActions = el("div", "add-row");
      const businessOpen = el("button", "ghost small", "افتح WhatsApp Business");
      businessOpen.addEventListener("click", () => {
        if (window.SCOpenUrl) window.SCOpenUrl("https://business.whatsapp.com/");
        markRecent("whatsapp business");
      });
      businessActions.appendChild(businessOpen);
      businessCard.appendChild(businessActions);
      business.appendChild(businessCard);
      whatsappBox.appendChild(business);
    }

    paintWhatsapp();
    paint();
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.platforms = function (host) { render(host); };
})();
