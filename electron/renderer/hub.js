/* Muse المدير: عقدة في النص، والمزوّدين والمساعدين حواليها بخطوط حقيقية،
   وكل عقدة بتفتح اللوحة الأصلية بتاعتها. مفيش canvas — SVG بيتحسب مع كل رسم. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function stateOf(item) {
    if ((item.keys || []).length) return { cls: "on", text: "مربوط" };
    if (item.auth === "free" || item.badge === "مجاني") return { cls: "free", text: "مجاني" };
    return { cls: "off", text: "محتاج مفتاح" };
  }

  function verticalCurve(x1, y1, x2, y2) {
    const mid = (y1 + y2) / 2;
    return "M " + x1 + " " + y1 + " C " + x1 + " " + mid + ", " + x2 + " " + mid + ", " + x2 + " " + y2;
  }

  function curve(x1, y1, x2, y2) {
    const mid = (x1 + x2) / 2;
    return "M " + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2;
  }


  function registryStatus(item) {
    return item.status || (item.connected ? "connected" : item.configured ? "configured" : "missing");
  }
  function registryStatusLabel(status) {
    return {
      connected: "مربوط", configured: "مُعدّ", missing: "محتاج ربط",
      setup_required: "محتاج إعداد", not_connected: "مش مربوط جوه التطبيق",
      share_only: "يدوي/مشاركة", manual: "يدوي", read_only: "قراءة بس",
      disabled: "موقوف", wip: "قيد التنفيذ", catalog: "كتالوج فقط",
    }[status] || status || "غير معروف";
  }
  async function registryCard() {
    const boxCard = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "مركز البلجينات والأدوات المربوطة"));
    head.appendChild(el("p", "hint",
      "الحالة دي خاصة بالمستخدم الحالي. الدخول/الموافقة في متصفحك الخارجي، والإدارة بعد الربط جوه التطبيق. روابط الكتالوج مش معناها إن الأداة مربوطة، وClaude مش هيختار أداة مش جاهزة."));
    boxCard.appendChild(head);
    const body = el("div", "card-body");
    const controls = el("div", "registry-controls");
    const search = el("input");
    search.type = "search"; search.placeholder = "دوّر باسم البلجن أو الأداة…";
    search.setAttribute("aria-label", "بحث البلجينات والأدوات");
    const category = el("select"); category.setAttribute("aria-label", "تصنيف الأدوات");
    const statusFilter = el("select"); statusFilter.setAttribute("aria-label", "حالة الأدوات");
    controls.append(search, category, statusFilter);
    body.appendChild(controls);
    const grid = el("div", "registry-grid");
    body.appendChild(grid);
    boxCard.appendChild(body);

    const [data, connections] = await Promise.all([
      api.sidecarCall("/manager/registry", "GET"),
      api.sidecarCall("/connections", "GET").catch(() => ({ items: [], alerts: [] })),
    ]);
    const items = data.items || data.tools || [];
    const connById = new Map((connections.items || []).map((row) => [row.id, row]));
    const connByKey = new Map((connections.items || []).map(
      (row) => [(row.category || "") + ":" + (row.key || ""), row]));
    if ((connections.alerts || []).length) {
      const banner = el("div", "banner conn-alerts");
      banner.appendChild(el("strong", "", "تنبيهات ربط محتاجة تدخلك: "));
      banner.appendChild(el("span", "", connections.alerts.map(
        (alert) => alert.name + " — " + alert.label).join(" · ")));
      body.insertBefore(banner, controls);
    }
    const categories = [...new Set(items.map((item) => item.category || item.group || "أدوات"))];
    category.appendChild(el("option", "", "كل التصنيفات"));
    category.children[0].value = "";
    for (const value of categories) {
      const option = el("option", "", value); option.value = value; category.appendChild(option);
    }
    const statuses = [...new Set(items.map(registryStatus))];
    statusFilter.appendChild(el("option", "", "كل الحالات"));
    statusFilter.children[0].value = "";
    for (const value of statuses) {
      const option = el("option", "", registryStatusLabel(value)); option.value = value;
      statusFilter.appendChild(option);
    }

    const draw = () => {
      const query = search.value.trim().toLowerCase();
      grid.innerHTML = "";
      const shown = items.filter((item) => {
        const hay = [item.name, item.id, item.key, item.category, item.group, item.description, item.line]
          .filter(Boolean).join(" ").toLowerCase();
        return (!query || hay.includes(query)) &&
          (!category.value || (item.category || item.group || "أدوات") === category.value) &&
          (!statusFilter.value || registryStatus(item) === statusFilter.value);
      });
      if (!shown.length) grid.appendChild(el("p", "empty", "مفيش نتائج مطابقة."));
      for (const item of shown) {
        const status = registryStatus(item);
        const cardNode = el("article", "registry-card");
        const titleRow = el("div", "pc-head");
        titleRow.appendChild(el("strong", "", item.name || item.id || item.key));
        titleRow.appendChild(el("span", "chip small status-" + status, item.statusLabel || registryStatusLabel(status)));
        cardNode.appendChild(titleRow);
        cardNode.appendChild(el("span", "muted small", item.category || item.group || "أدوات"));
        if (item.description || item.line) cardNode.appendChild(el("p", "hint small", item.description || item.line));
        const caps = item.capabilities || item.access || [];
        if (caps.length) cardNode.appendChild(el("p", "small", "القدرات: " + caps.join(" · ")));
        const meta = [];
        if (item.requiredRole) meta.push("الدور: " + item.requiredRole);
        if (item.approvalRequired) meta.push("محتاج موافقة قبل التنفيذ");
        if (item.costRisk) meta.push("تكلفة/رصيد: " + item.costRisk);
        if (item.lastVerifiedAt || item.lastVerified) meta.push("آخر تحقق: " + (item.lastVerifiedAt || item.lastVerified));
        if (meta.length) cardNode.appendChild(el("p", "muted small", meta.join(" · ")));
        if (item.lastError) cardNode.appendChild(el("p", "auth-error", item.lastError));
        if (item.setupStep || item.nextStep || (item.linking && item.linking.nextStep)) {
          cardNode.appendChild(el("p", "hint small", "الخطوة الجاية: " +
            (item.setupStep || item.nextStep || item.linking.nextStep)));
        }
        if (item.linking) {
          cardNode.appendChild(el("p", "muted small",
            item.linking.loginBrowser === "external"
              ? "الدخول/الموافقة: متصفح خارجي · الإدارة: متصفح داخلي"
              : "الإعداد/الإدارة: جوه التطبيق بحقول آمنة"));
        }
        const conn = connById.get(item.id) ||
          connByKey.get((item.category || "") + ":" + (item.key || ""));
        if (conn && conn.health) {
          const healthRow = el("div", "pc-row");
          healthRow.appendChild(el("span",
            "chip small health-" + (conn.health.severity || "muted"),
            "الصحة: " + (conn.health.label || conn.health.state)));
          if (conn.health.expiresAt) {
            healthRow.appendChild(el("span", "muted small",
              "الانتهاء: " + conn.health.expiresAt));
          }
          cardNode.appendChild(healthRow);
        }
        if (conn && conn.linkGuide) {
          const guide = el("details", "link-guide-box");
          guide.appendChild(el("summary", "", "خطوات الربط: " + conn.linkGuide.title));
          const steps = el("ol", "guide-steps-list");
          for (const step of conn.linkGuide.steps || []) steps.appendChild(el("li", "", step));
          guide.appendChild(steps);
          if (conn.linkGuide.warning) guide.appendChild(el("p", "warn small", conn.linkGuide.warning));
          cardNode.appendChild(guide);
        }
        const actions = el("div", "actions");
        const go = (section) => window.SCSelectSection && window.SCSelectSection(section);
        const connect = el("button", "mini", status === "connected" || status === "configured" ? "إدارة الربط" : "ربط/إعداد");
        connect.addEventListener("click", async () => {
          connect.disabled = true;
          try {
            const plan = await api.sidecarCall("/connections/action", "POST",
              { id: item.id, action: "connect", approved: true });
            const descriptor = plan.descriptor || plan.action || plan;
            if (descriptor && (plan.externalUrl || descriptor.externalUrl) && api.openExternal) {
              await api.openExternal((plan.externalUrl || descriptor.externalUrl), "auth");
              alert(descriptor.message || "اتفتح الدخول في متصفحك الخارجي. كمّل وارجع هنا للتحقق.");
              return;
            }
            if (descriptor && (plan.section || descriptor.section)) { go((plan.section || descriptor.section)); return; }
          } catch (error) { /* fallback below */ }
          finally { connect.disabled = false; }
          if (item.key === "facebook") go("settings");
          else if (item.category === "ai_providers") go("providers");
          else if (item.category === "meta_tools") go("meta");
          else if (item.category === "plugins") go("plugins");
          else if (item.category === "internal") go((item.metadata && item.metadata.section) || "hub");
          else if (item.url) window.SCOpenUrl && window.SCOpenUrl(item.url);
          else go("plugins");
        });
        actions.appendChild(connect);
        if (item.category === "plugins") {
          const test = el("button", "mini", "إعادة اختبار الربط");
          test.addEventListener("click", async () => {
            test.disabled = true; test.textContent = "بيختبر…";
            try {
              const result = await api.sidecarCall("/plugins/check", "POST", { key: item.key || item.id });
              test.textContent = result.ok ? "شغال ✓ إعادة اختبار" : "فيه مشكلة — أعد الربط";
              test.title = result.message || "";
            } catch (error) {
              test.textContent = "تعذر الاختبار — حاول تاني";
              test.title = error.message || "";
            } finally { test.disabled = false; }
          });
          actions.appendChild(test);
          if (status === "connected" || status === "configured") {
            const disconnect = el("button", "mini danger", "فصل");
            disconnect.addEventListener("click", async () => {
              if (!confirm("تفصل بيانات ربط " + (item.name || item.key) + " من مساحتك؟")) return;
              const result = await api.sidecarCall("/plugins/disconnect", "POST", { key: item.key || item.id });
              if (result.ok) render(document.getElementById("hub-panel"));
              else alert(result.message || "فشل الفصل");
            });
            actions.appendChild(disconnect);
          }
        }
        cardNode.appendChild(actions);
        grid.appendChild(cardNode);
      }
    };
    search.addEventListener("input", draw);
    category.addEventListener("change", draw);
    statusFilter.addEventListener("change", draw);
    draw();
    return boxCard;
  }


  async function connectionCard() {
    const boxCard = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "اربط بالشات واكتشف أدوات جديدة"));
    head.appendChild(el("p", "hint",
      "قول لـ Muse: «اربط يوتيوب» أو «اربط فيسبوك». هيتحقق من الحالة ويجهّز الطريق الرسمي؛ الدخول/الموافقة خارجي، والإدارة داخلي، والمفاتيح في حقول آمنة مش في الشات."));
    boxCard.appendChild(head);
    const body = el("div", "card-body");
    const row = el("div", "row");
    const input = el("input", "connection-intent-input");
    input.placeholder = "مثال: اربط تيك توك / ابحث عن أدوات جديدة للنشر";
    input.setAttribute("aria-label", "طلب ربط أو اكتشاف أدوات");
    const btn = el("button", "primary small connection-intent-btn", "جهّز الربط");
    const out = el("div", "hint");
    row.append(input, btn); body.append(row, out);
    btn.addEventListener("click", async () => {
      if (!input.value.trim()) return;
      btn.disabled = true; out.textContent = "Muse بيتحقق من الحالة والطريق الرسمي…";
      try {
        const result = await api.sidecarCall("/connections/intent", "POST", { message: input.value.trim(), approved: true });
        out.textContent = result.reply || result.nextStep || result.message || "اتجهزت خطة الربط.";
        const descriptor = result.descriptor || result.action || result;
        if ((result.externalUrl || descriptor.externalUrl) && api.openExternal) {
          const opened = await api.openExternal((result.externalUrl || descriptor.externalUrl), "auth");
          out.textContent += " " + (opened.message || "اتفتح الدخول خارجيًا؛ ارجع هنا بعد الموافقة للتحقق.");
        } else if (result.internalUrl && window.SCOpenUrl) {
          window.SCOpenUrl(result.internalUrl);
        } else if ((result.section || descriptor.section)) {
          window.SCSelectSection && window.SCSelectSection(result.section || descriptor.section);
        }
      } catch (error) { out.textContent = "تعذر تجهيز الربط: " + error.message; }
      finally { btn.disabled = false; }
    });
    const discoverRow = el("div", "row");
    const spec = el("textarea");
    spec.placeholder = "اختياري: الصق رابط وثائق رسمي أو مواصفة Custom JSON لفحصها بأمان قبل أي تثبيت";
    spec.setAttribute("aria-label", "رابط أو مواصفة أداة جديدة");
    const validate = el("button", "mini", "افحص كمسودة");
    const specOut = el("p", "hint small");
    validate.addEventListener("click", async () => {
      validate.disabled = true;
      try {
        const result = await api.sidecarCall("/connections/discovery/validate", "POST",
          { input: spec.value.trim() });
        specOut.textContent = result.message || result.summary ||
          (result.ok ? "المسودة صالحة وموقوفة لحد موافقة الأدمن على التثبيت/التفعيل." : "المسودة مرفوضة.");
      } catch (error) { specOut.textContent = error.message; }
      finally { validate.disabled = false; }
    });
    discoverRow.append(spec, validate); body.append(discoverRow, specOut);
    boxCard.appendChild(body);
    return boxCard;
  }

  async function automationCard() {
    const boxCard = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "توليد ونشر تلقائي داخل قواعد معتمدة"));
    head.appendChild(el("p", "hint",
      "الأتمتة ما تشتغلش إلا داخل قاعدة وحدود توافق عليها: موضوع/منصة/حساب/معدل/ميزانية/مصدر/ملصق AI. أي خروج عن القاعدة أو نتيجة غير مؤكدة بيوقف للموافقة والتحقق."));
    boxCard.appendChild(head);
    const body = el("div", "card-body");
    const status = el("div", "hint", "بجيب قواعد الأتمتة…");
    body.appendChild(status);
    const form = el("div", "registry-controls");
    const name = el("input"); name.placeholder = "اسم القاعدة";
    const topic = el("input"); topic.placeholder = "الموضوعات (بفاصلة)";
    const platform = el("input"); platform.placeholder = "المنصات (facebook, telegram…)";
    const maxDay = el("input"); maxDay.type = "number"; maxDay.min = "1"; maxDay.value = "3";
    maxDay.setAttribute("aria-label", "أقصى منشورات في اليوم");
    const budget = el("input"); budget.type = "number"; budget.min = "0"; budget.step = "0.01"; budget.value = "0";
    budget.setAttribute("aria-label", "حد الميزانية اليومي");
    form.append(name, topic, platform, maxDay, budget);
    body.appendChild(form);
    const actions = el("div", "actions");
    const save = el("button", "mini", "احفظ مسودة قاعدة");
    const dry = el("button", "mini", "معاينة Dry-run");
    const out = el("p", "hint small");
    const payload = () => ({ rule: {
      name: name.value.trim() || "قاعدة أتمتة",
      topics: topic.value.split(",").map((x) => x.trim()).filter(Boolean),
      platforms: platform.value.split(",").map((x) => x.trim()).filter(Boolean),
      maxPostsPerDay: Number(maxDay.value || 3),
      budgetCapPerDay: Number(budget.value || 0),
      requireSourceLink: true, requireAiLabel: true, storyCompanion: false, contentTypes: ["post"],
      accounts: platform.value.split(",").map((x) => x.trim()).filter(Boolean),
      allowedPlugins: platform.value.split(",").map((x) => x.trim()).filter(Boolean),
      allowedTools: ["chat", "publish"], budgetCapPerRun: Number(budget.value || 0),
      hashtags: ["#أوكسجين"],
      language: "ar-EG", duplicateCheck: true,
    }});
    save.addEventListener("click", async () => {
      const result = await api.sidecarCall("/automation/rules/save", "POST", payload());
      out.textContent = result.message || (result.ok
        ? "اتحفظت مسودة. لازم مالك/أدمن يعتمدها قبل أي تشغيل تلقائي."
        : "تعذر الحفظ.");
      load();
    });
    dry.addEventListener("click", async () => {
      const result = await api.sidecarCall("/automation/dry-run", "POST", payload());
      out.textContent = result.message || result.summary ||
        (result.ok ? "المعاينة جاهزة من غير نشر أو صرف." : "المعاينة وقفت عند بوابة سياسة.");
    });
    actions.append(save, dry); body.append(actions, out);
    async function load() {
      try {
        const data = await api.sidecarCall("/automation", "GET");
        const rules = data.rulesList || (Array.isArray(data.rules) ? data.rules : []) || data.items || [];
        status.innerHTML = "";
        if (!rules.length) status.textContent = "مفيش قواعد أتمتة لسه في مساحتك.";
        for (const rule of rules) {
          const line = el("div", "row");
          line.appendChild(el("span", "", (rule.name || rule.id) + " · " + (rule.status || "draft") +
            " · حد يومي " + (rule.maxPostsPerDay || "—")));
          const approve = el("button", "mini", "اعتماد");
          approve.addEventListener("click", async () => {
            const result = await api.sidecarCall("/automation/rules/approve", "POST", { id: rule.id });
            out.textContent = result.message || (result.ok ? "اتعتمدت القاعدة." : "تعذر الاعتماد.");
            load();
          });
          const pause = el("button", "mini", rule.status === "paused" ? "استئناف" : "إيقاف مؤقت");
          pause.addEventListener("click", async () => {
            const route = rule.status === "paused" ? "/automation/rules/resume" : "/automation/rules/pause";
            const result = await api.sidecarCall(route, "POST", { id: rule.id });
            out.textContent = result.message || (result.ok ? "اتحدثت حالة القاعدة." : "تعذر التحديث.");
            load();
          });
          const kill = el("button", "mini danger", "Kill switch");
          kill.addEventListener("click", async () => {
            if (!confirm("توقف القاعدة فورًا؟")) return;
            const result = await api.sidecarCall("/automation/rules/kill", "POST", { id: rule.id });
            out.textContent = result.message || (result.ok ? "اتوقفت القاعدة." : "تعذر الإيقاف.");
            load();
          });
          line.append(approve, pause, kill);
          status.appendChild(line);
        }
        const runs = data.runsList || (Array.isArray(data.runs) ? data.runs : []);
        if (runs.length) status.appendChild(el("p", "muted small",
          "آخر تشغيلات: " + runs.slice(0, 5).map((r) => r.status || r.id).join(" · ")));
      } catch (error) { status.textContent = "تعذر تحميل الأتمتة: " + error.message; }
    }
    load();
    boxCard.appendChild(body);
    return boxCard;
  }

  async function replyCard() {
    const boxCard = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "رد المساعد حسب الصفحة ونوع الرسالة"));
    head.appendChild(el("p", "hint",
      "تعليقات الصفحة: auto داخل قاعدة معتمدة فقط. رسائل الصفحة: auto لFAQ/نية معتمدة وغير كده مسودة. واتساب/ماسنجر/تليجرام الشخصي: مسودة وموافقة دائماً. التصعيد يلغي auto."));
    boxCard.appendChild(head);
    const body = el("div", "card-body");
    const status = el("div", "hint", "بجيب قواعد وطابور الردود…");
    const out = el("p", "hint small");
    const form = el("div", "registry-controls");
    const platform = el("input"); platform.placeholder = "المنصة (facebook/telegram)";
    const pageId = el("input"); pageId.placeholder = "معرف الصفحة/الحساب";
    const modeComment = el("select");
    const modeMessage = el("select");
    for (const [sel, label] of [[modeComment, "تعليقات"], [modeMessage, "رسائل"]]) {
      for (const value of ["off", "draft", "auto"]) {
        const opt = el("option", "", label + ": " + value); opt.value = value; sel.appendChild(opt);
      }
      sel.value = "draft";
    }
    const keywords = el("input"); keywords.placeholder = "كلمات/نوايا (بفاصلة)";
    form.append(platform, pageId, modeComment, modeMessage, keywords);
    const actions = el("div", "actions");
    const save = el("button", "mini", "احفظ مسودة قاعدة رد");
    save.addEventListener("click", async () => {
      const result = await api.sidecarCall("/reply/save_rule", "POST", {
        name: "قاعدة رد " + (platform.value || "صفحة"),
        sources: [{ platform: platform.value.trim() || "facebook",
                    pageId: pageId.value.trim(),
                    modes: { comment: modeComment.value, message: modeMessage.value } }],
        keywords: keywords.value.split(",").map((x) => x.trim()).filter(Boolean),
        language: "ar-EG",
      });
      out.textContent = result.message || (result.ok
        ? "اتحفظت مسودة؛ اعتماد مالك/أدمن قبل auto." : "تعذر الحفظ.");
      load();
    });
    actions.appendChild(save);
    body.append(status, form, actions, out);
    async function load() {
      try {
        const [st, rules, queue] = await Promise.all([
          api.sidecarCall("/reply/status", "GET"),
          api.sidecarCall("/reply/list_rules", "POST", {}),
          api.sidecarCall("/reply/list_queue", "POST", { limit: 20 }),
        ]);
        status.innerHTML = "";
        status.appendChild(el("p", "", "قواعد: " + ((st.rules || {}).total || 0) +
          " · معتمدة: " + ((st.rules || {}).approved || 0) +
          " · طابور: " + ((st.queue || {}).total || 0)));
        for (const rule of rules.items || []) {
          const line = el("div", "row");
          line.appendChild(el("span", "", (rule.name || rule.id) + " · " + (rule.status || "draft")));
          const approve = el("button", "mini", "اعتماد القاعدة");
          approve.addEventListener("click", async () => {
            const r = await api.sidecarCall("/reply/approve_rule", "POST", { id: rule.id });
            out.textContent = r.message || (r.ok ? "اتعتمدت." : "تعذر الاعتماد."); load();
          });
          const pause = el("button", "mini", rule.paused ? "استئناف" : "إيقاف");
          pause.addEventListener("click", async () => {
            const r = await api.sidecarCall("/reply/pause_rule", "POST",
              { id: rule.id, paused: !rule.paused });
            out.textContent = r.message || "اتحدثت."; load();
          });
          line.append(approve, pause); status.appendChild(line);
        }
        for (const item of queue.items || []) {
          const line = el("div", "row");
          line.appendChild(el("span", "", (item.platform || "") + " " + (item.type || "") +
            " · " + (item.decision || "") + "/" + (item.status || "") +
            " · " + String(item.originalText || "").slice(0, 60) +
            " ← " + String(item.proposedReply || "").slice(0, 60)));
          if (item.status === "pending" || item.status === "approved") {
            const send = el("button", "mini", item.manualOnly ? "معاينة يدوية" : "اعتماد وإرسال");
            send.addEventListener("click", async () => {
              if (!confirm("إرسال الرد ده؟\n" + (item.proposedReply || ""))) return;
              const r = await api.sidecarCall("/reply/send", "POST",
                { id: item.id, approved: true });
              out.textContent = r.message || (r.ok ? "اتبعت الرد." : "تعذر الإرسال.");
              if (r.draft) out.textContent += " المسودة: " + r.draft;
              load();
            });
            const reject = el("button", "mini danger", "رفض");
            reject.addEventListener("click", async () => {
              await api.sidecarCall("/reply/reject_item", "POST", { id: item.id }); load();
            });
            line.append(send, reject);
          }
          status.appendChild(line);
        }
      } catch (error) { status.textContent = "تعذر تحميل الردود: " + error.message; }
    }
    load();
    boxCard.appendChild(body);
    return boxCard;
  }

  async function modulesCard() {
    const boxCard = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "الوحدات: وارد موحد · تقويم · تحليلات · معرفة · ميديا · تنبيهات · CRM · تكاليف"));
    head.appendChild(el("p", "hint",
      "أساسات شغالة داخل مساحتك؛ المزامنة الحية من المنصات setup-required/API-limited حسب المنصة، والمجهول يظهر مجهول من غير اختراع أرقام أو أسعار."));
    boxCard.appendChild(head);
    const body = el("div", "card-body");
    const status = el("div", "hint", "بجيب حالة الوحدات…");
    const out = el("p", "hint small");
    body.append(status, out);
    const sections = [
      ["الوارد الموحد", "/modules/list_inbox", "items"],
      ["التقويم والحملات", "/modules/list_calendar", "items"],
      ["المهام الأسبوعية", "/modules/weekly_tasks", null],
      ["التحليلات", "/modules/analytics_summary", null],
      ["معرفة العلامة", "/modules/list_brands", "items"],
      ["المكتبة الذكية", "/modules/list_media", "items"],
      ["التنبيهات", "/modules/list_alerts", "items"],
      ["CRM / طلبات", "/modules/list_leads", "items"],
      ["التكاليف والأرباح", "/modules/costs_summary", null],
      ["طابور الخلفية", "/modules/queue_status", null],
    ];
    const actions = el("div", "actions");
    for (const [label, route, key] of sections) {
      const btn = el("button", "mini", label);
      btn.addEventListener("click", async () => {
        const r = await api.sidecarCall(route, "POST", {});
        const value = key ? (r[key] || []).length + " عنصر" :
          JSON.stringify(r).slice(0, 300);
        out.textContent = label + ": " + (r.message || value);
      });
      actions.appendChild(btn);
    }
    const evaluate = el("button", "mini", "قيّم التنبيهات");
    evaluate.addEventListener("click", async () => {
      const r = await api.sidecarCall("/modules/evaluate_alerts", "POST", {});
      out.textContent = r.message || "اتقيّمت التنبيهات من الإشارات المتاحة.";
    });
    const pauseQ = el("button", "mini", "إيقاف/استئناف طابور الخلفية");
    pauseQ.addEventListener("click", async () => {
      const st = await api.sidecarCall("/modules/queue_status", "POST", {});
      const paused = !!(st.control && st.control.paused);
      const r = await api.sidecarCall(
        paused ? "/modules/resume_queue" : "/modules/pause_queue", "POST", {});
      out.textContent = r.message || (r.ok ? "اتحدث الطابور." : "محتاج أدمن/مالك.");
    });
    actions.append(evaluate, pauseQ);
    body.appendChild(actions);
    (async () => {
      try {
        const st = await api.sidecarCall("/modules/status", "GET");
        const counts = st.counts || st;
        status.textContent = "وارد مفتوح: " + (counts.inboxOpen ?? "—") +
          " · تنبيهات مفتوحة: " + (counts.alertsOpen ?? "—") +
          " · متابعات CRM: " + (counts.crmFollowUpDue ?? "—") +
          " · " + (st.note || "الوحدات جاهزة داخل مساحتك.");
      } catch (error) { status.textContent = "تعذر تحميل الوحدات: " + error.message; }
    })();
    boxCard.appendChild(body);
    return boxCard;
  }

  async function render(host) {
    host.innerHTML = "";
    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "◉"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "المدير العام — تحكم كامل في التطبيق"));
    titles.appendChild(el("span", "muted", "أوامر صوتية أو كتابية أو برومبت: بث ونشر وربط وبلجينات ومزوّدين ومنصات — والنشر والصرف والحذف بموافقتك"));
    head.appendChild(titles);
    host.appendChild(head);
    /* تبويبات جوه صفحة المدير: المحتوى الموجود زي ما هو + خريطة الاتصال */
    const tabBar = el("div", "manager-tabs");
    tabBar.setAttribute("role", "tablist");
    const paneMain = el("div", "manager-pane");
    const paneMap = el("div", "manager-pane");
    paneMap.hidden = true;
    const tabDefs = [
      { id: "main", label: "🧠 المدير العام" },
      { id: "map", label: "🟢 خريطة الاتصال" },
    ];
    const tabBtns = {};
    const showManagerTab = (id) => {
      const activeTab = id === "map" ? "map" : "main";
      paneMain.hidden = activeTab !== "main";
      paneMap.hidden = activeTab !== "map";
      for (const def of tabDefs) {
        tabBtns[def.id].className = "manager-tab" + (def.id === activeTab ? " active" : "");
        tabBtns[def.id].setAttribute("aria-selected", def.id === activeTab ? "true" : "false");
      }
      try { localStorage.setItem("scManagerTab", activeTab); } catch (error) {}
      if (activeTab === "main") requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
    };
    for (const def of tabDefs) {
      const btn = el("button", "manager-tab", def.label);
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.dataset.tab = def.id;
      btn.addEventListener("click", () => showManagerTab(def.id));
      tabBtns[def.id] = btn;
      tabBar.appendChild(btn);
    }
    host.appendChild(tabBar);
    host.appendChild(paneMain);
    host.appendChild(paneMap);
    if (window.SCConnectionMapCard) {
      try { paneMap.appendChild(window.SCConnectionMapCard()); } catch (e) {}
    }
    window.SCShowManagerTab = showManagerTab;
    let savedTab = "main";
    try { savedTab = localStorage.getItem("scManagerTab") || "main"; } catch (error) {}
    showManagerTab(savedTab);
    if (window.SCManagerExtras) { try { paneMain.appendChild(window.SCManagerExtras()); } catch (e) {} }

    /* مهمة جديدة — الأوركستريتور المحلي */
    const taskCard = el("div", "card task-card");
    const taskHead = el("div", "card-head");
    taskHead.appendChild(el("h3", "", "مهمة جديدة لـ Muse"));
    taskCard.appendChild(taskHead);
    const taskBody = el("div", "card-body");
    taskBody.appendChild(el("p", "hint", "اكتب الأمر، وClaude يخطط ويوزّع على المساعدين والأدوات المتاحة. النشر والصرف والحذف وتغيير الحسابات محتاج موافقتك."));
    const taskRow = el("div", "row");
    const taskInput = el("input");
    taskInput.placeholder = "مثال: اكتب بحث مختصر عن القهوة المصرية واعمل منه منشور إنستجرام";
    const runBtn = el("button", "primary small", "نفّذ");
    taskRow.append(taskInput, runBtn);
    taskBody.appendChild(taskRow);
    const taskList = el("div", "task-list");
    taskBody.appendChild(taskList);
    taskCard.appendChild(taskBody);
    paneMain.appendChild(taskCard);
    try { paneMain.appendChild(await registryCard()); }
    catch (error) { paneMain.appendChild(el("p", "empty", "تعذّر تحميل مركز البلجينات والأدوات: " + error.message)); }
    try { paneMain.appendChild(await connectionCard()); } catch (error) { /* optional */ }
    try { paneMain.appendChild(await automationCard()); } catch (error) { /* optional */ }
    try { paneMain.appendChild(await replyCard()); } catch (error) { /* optional */ }
    try { paneMain.appendChild(await modulesCard()); } catch (error) { /* optional */ }

    const map = el("div", "hub-map");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "hub-lines");
    map.appendChild(svg);

    const mid = el("div", "hub-mid");
    const edgeRight = el("div", "hub-col hub-edge");
    const edgeLeft = el("div", "hub-col hub-edge");
    const left = el("div", "hub-col hub-col-prov");
    const right = el("div", "hub-col hub-col-prov");
    const centre = el("div", "hub-centre");
    const core = el("div", "hub-core");
    core.appendChild(el("strong", "", "Muse — مدير أدوات الذكاء والمهام"));
    core.appendChild(el("span", "small", "المزوّدين والمساعدين"));
    centre.appendChild(core);
    mid.append(edgeRight, right, centre, left, edgeLeft);
    const manager = el("button", "hub-manager");
    manager.appendChild(el("span", "hub-manager-ico", "◉"));
    const mgrText = el("span", "hub-manager-text");
    mgrText.appendChild(el("strong", "", "Muse"));
    mgrText.appendChild(el("span", "small", "مسؤول أدوات الذكاء وتوزيع المهام — يخطط، يسلّم، يتابع، ويجمّع النتيجة"));
    manager.appendChild(mgrText);
    manager.addEventListener("click", () => openInstinct());
    map.append(manager, mid);

    const nodes = [];
    paneMain.appendChild(map);

    const loading = el("p", "empty", "بجيب المزوّدين والمساعدين…");
    left.appendChild(loading);

    const draw = () => {
      const box = map.getBoundingClientRect();
      if (!box.width) return;
      const cx = box.width / 2;
      const cy = box.height / 2;
      svg.setAttribute("viewBox", "0 0 " + box.width + " " + box.height);
      svg.innerHTML = "";
      const mgrBox = manager.getBoundingClientRect();
      const mgrPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
      mgrPath.setAttribute("d", verticalCurve(mgrBox.left - box.left + mgrBox.width / 2,
        mgrBox.bottom - box.top, cx, core.getBoundingClientRect().top - box.top));
      mgrPath.setAttribute("class", "hub-line mgr");
      svg.appendChild(mgrPath);
      const coreBox = core.getBoundingClientRect();
      const coreTop = coreBox.top - box.top;
      const coreBottom = coreBox.bottom - box.top;
      const coreMid = coreTop + coreBox.height / 2;
      for (const entry of nodes) {
        const rect = entry.node.getBoundingClientRect();
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        if (entry.side === "top") {
          const x = rect.left - box.left + rect.width / 2;
          const y = rect.bottom - box.top;
          path.setAttribute("d", verticalCurve(x, y, cx, coreTop));
        } else {
          const x = (entry.side === "left" ? rect.right : rect.left) - box.left;
          const y = rect.top - box.top + rect.height / 2;
          path.setAttribute("d", curve(x, y, entry.side === "left" ? cx - 46 : cx + 46, coreMid));
        }
        path.setAttribute("class", "hub-line " + (entry.node.className.indexOf("asst") !== -1 ? "asst" : "prov"));
        svg.appendChild(path);
      }
    };
    const observer = new ResizeObserver(() => draw());
    observer.observe(map);
    left.addEventListener("scroll", draw, { passive: true });
    right.addEventListener("scroll", draw, { passive: true });

    /* بطاقات تحت: سجل النشاط + الأعداد */
    const bottom = el("div", "hub-bottom");
    const logCard = el("div", "card");
    const logHead = el("div", "card-head");
    logHead.appendChild(el("h3", "", "سجل النشاط"));
    logCard.appendChild(logHead);
    const logBody = el("div", "card-body");
    logCard.appendChild(logBody);
    bottom.appendChild(logCard);

    const statsCard = el("div", "card");
    const statsHead = el("div", "card-head");
    statsHead.appendChild(el("h3", "", "الأعداد"));
    statsCard.appendChild(statsHead);
    const statsBody = el("div", "card-body");
    statsCard.appendChild(statsBody);
    bottom.appendChild(statsCard);
    paneMain.appendChild(bottom);

    /* الذاكرة المشتركة ومساحة العمل */
    const memoryCard = el("div", "card");
    const memHead = el("div", "card-head");
    memHead.appendChild(el("h3", "", "الذاكرة المشتركة ومساحة العمل"));
    memoryCard.appendChild(memHead);
    const memBody = el("div", "card-body");
    const memRow = el("div", "row");
    const memSearch = el("input");
    memSearch.placeholder = "دوّر في الذاكرة…";
    const projectName = el("input");
    projectName.placeholder = "اسم مشروع جديد";
    const projectAdd = el("button", "ghost small", "أضف مشروع");
    memRow.append(memSearch, projectName, projectAdd);
    memBody.appendChild(memRow);
    const transcriptBox = el("div", "task-transcript");
    memBody.appendChild(transcriptBox);
    const memList = el("div", "task-list");
    const fileList = el("div", "task-list");
    memBody.append(memList, fileList);
    memoryCard.appendChild(memBody);
    paneMain.appendChild(memoryCard);

    const drawMemory = async (query) => {
      const [found, workspace] = await Promise.all([
        api.sidecarCall("/memory/search", "POST", { q: query || "" }),
        api.sidecarCall("/projects", "GET"),
      ]);
      memList.innerHTML = "";
      const notes = found.items || [];
      if (!notes.length) memList.appendChild(el("p", "empty", "الذاكرة فاضية — أي مهمة تخلص بتتحفظ هنا"));
      for (const note of notes.slice(0, 6)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small", note.kind || "note"));
        line.appendChild(el("span", "t", note.title || (note.body || "").slice(0, 60)));
        line.appendChild(el("span", "muted small", note.created_at || ""));
        memList.appendChild(line);
      }
      fileList.innerHTML = "";
      for (const file of (workspace.files || []).slice(0, 5)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small ok", "ملف"));
        line.appendChild(el("span", "t", file.title || file.path));
        line.appendChild(el("span", "muted small", file.project_id || "بدون مشروع"));
        fileList.appendChild(line);
      }
      for (const project of (workspace.items || []).slice(0, 4)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small", "مشروع"));
        line.appendChild(el("span", "t", project.name));
        line.appendChild(el("span", "muted small", project.created_at || ""));
        fileList.appendChild(line);
      }
    };
    memSearch.addEventListener("input", () => drawMemory(memSearch.value));
    projectAdd.addEventListener("click", async () => {
      const name = (projectName.value || "").trim();
      if (!name) return;
      await api.sidecarCall("/projects/add", "POST", { name });
      projectName.value = "";
      drawMemory(memSearch.value);
    });
    drawMemory("");

    /* المساعدين: الدور والأدوات والموديل */
    const asstCard = el("div", "card");
    const asstHead = el("div", "card-head");
    asstHead.appendChild(el("h3", "", "المساعدين — الدور والأدوات والموديل"));
    asstCard.appendChild(asstHead);
    const asstBody = el("div", "card-body");
    asstCard.appendChild(asstBody);
    paneMain.appendChild(asstCard);

    const drawAssistants = async () => {
      const data = await api.sidecarCall("/assistants", "GET");
      asstBody.innerHTML = "";
      const roles = data.roles || [];
      for (const assistant of data.items || []) {
        const row = el("div", "asst-row");
        row.appendChild(el("strong", "asst-name", assistant.name || assistant.id));
        const roleSelect = el("select");
        for (const role of roles) {
          const option = el("option", "", role.name);
          option.value = role.id;
          if (role.id === assistant.role) option.selected = true;
          roleSelect.appendChild(option);
        }
        const toolsInput = el("input");
        toolsInput.placeholder = "الأدوات: chat,image,publish";
        toolsInput.value = (assistant.tools || ["chat"]).join(",");
        const modelInput = el("input");
        modelInput.placeholder = "الموديل";
        modelInput.value = assistant.model || "";
        const save = el("button", "ghost small", "احفظ");
        save.addEventListener("click", async () => {
          await api.sidecarCall("/assistants/update", "POST", {
            id: assistant.id, role: roleSelect.value, model: modelInput.value,
            tools: toolsInput.value.split(",").map((item) => item.trim()).filter(Boolean),
          });
          save.textContent = "اتحفظ";
          setTimeout(() => { save.textContent = "احفظ"; }, 1500);
        });
        row.append(roleSelect, toolsInput, modelInput, save);
        asstBody.appendChild(row);
      }
    };
    drawAssistants();

    const drawTasks = (items) => {
      taskList.innerHTML = "";
      if (!items || !items.length) { taskList.appendChild(el("p", "empty", "مفيش مهام لسه")); return; }
      for (const task of items.slice(0, 6)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "st " + task.status, task.status));
        line.appendChild(el("span", "t", task.command));
        const progress = task.progress || {};
        line.appendChild(el("span", "muted small",
          (progress.done || 0) + "/" + (progress.total || (task.steps || []).length)));
        if (task.status === "awaiting_approval") {
          const approve = el("button", "primary small", "موافقة وتنفيذ");
          approve.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/approve", "POST", { id: task.id, step: task.pendingStep });
            refreshTasks();
          });
          const reject = el("button", "mini danger", "رفض الخطوة");
          reject.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/reject", "POST", { id: task.id, step: task.pendingStep });
            refreshTasks();
          });
          line.append(approve, reject);
        }
        if (task.status === "running" || task.status === "queued") {
          const stop = el("button", "link", "إيقاف");
          stop.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/stop", "POST", { id: task.id });
            refreshTasks();
          });
          line.appendChild(stop);
        } else if (["stopped", "failed", "interrupted"].indexOf(task.status) !== -1) {
          const resume = el("button", "link", "استئناف");
          resume.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/resume", "POST", { id: task.id });
            refreshTasks();
          });
          line.appendChild(resume);
        }
        if (task.resultPath) line.appendChild(el("span", "chip small ok", "في المكتبة"));
        const show = el("button", "link", "السجل");
        show.addEventListener("click", () => {
          transcriptBox.innerHTML = "";
          transcriptBox.appendChild(el("strong", "", "تبادل المساعدين — " + task.command.slice(0, 60)));
          const events = task.transcript || [];
          if (!events.length) transcriptBox.appendChild(el("p", "empty", "مفيش تبادل مسجل"));
          for (const event of events) {
            const row = el("div", "log-line");
            row.textContent = event.at + " · " + event.from + " → " + event.to + " · " + event.kind + " · " + (event.text || "").slice(0, 90);
            transcriptBox.appendChild(row);
          }
        });
        line.appendChild(show);
        taskList.appendChild(line);
      }
    };
    const refreshTasks = async () => {
      const data = await api.sidecarCall("/tasks", "GET");
      drawTasks(data.items || []);
      const busy = (data.items || []).some((task) => ["running", "queued", "awaiting_approval"].includes(task.status));
      if (busy) runBtn.textContent = "شغالة…";
      if (busy) setTimeout(refreshTasks, 4000);
    };
    runBtn.addEventListener("click", async () => {
      const command = (taskInput.value || "").trim();
      if (!command) return;
      runBtn.disabled = true;
      runBtn.textContent = "بدأت…";
      await api.sidecarCall("/orchestrate", "POST", { command });
      taskInput.value = "";
      runBtn.disabled = false;
      runBtn.textContent = "نفّذ";
      refreshTasks();
    });
    refreshTasks();

    const [providers, assistants, diag] = await Promise.all([
      api.providers(),
      api.sidecarCall("/assistants", "GET"),
      api.sidecarCall("/diagnostics", "GET"),
    ]);
    const provItems = providers.items || [];
    const asstItems = assistants.items || [];
    const ready = provItems.filter((item) => (item.keys || []).length).length;
    loading.remove();

    const half = Math.ceil(provItems.length / 2);
    provItems.forEach((item, index) => {
      const state = stateOf(item);
      const node = el("button", "hub-node prov");
      const mark = el("span", "hub-mark", item.mark || item.name.slice(0, 2).toUpperCase());
      mark.style.background = item.color || "#2E7BFF";
      node.appendChild(mark);
      node.appendChild(el("span", "hub-name", item.name));
      node.appendChild(el("span", "hub-state " + state.cls, state.text));
      node.addEventListener("click", () => openProvider(item));
      const side = index < half ? "right" : "left";
      (side === "right" ? right : left).appendChild(node);
      nodes.push({ node, side });
    });
    for (const item of asstItems) {
      const node = el("button", "hub-node asst");
      node.appendChild(el("span", "hub-mark asst", "✧"));
      node.appendChild(el("span", "hub-name", item.name || item.id));
      node.appendChild(el("span", "hub-state on", item.id === assistants.active ? "الحالي" : "متاح"));
      node.addEventListener("click", () => {
        if (window.SCOpenAssistant) window.SCOpenAssistant(item.id);
        else window.SCSelectSection && window.SCSelectSection("agents");
      });
      const edge = asstItems.indexOf(item) < Math.ceil(asstItems.length / 2) ? edgeRight : edgeLeft;
      edge.appendChild(node);
      nodes.push({ node, side: edge === edgeRight ? "right" : "left" });
    }
    edgeRight.style.justifyContent = "space-around";
    edgeLeft.style.justifyContent = "space-around";
    requestAnimationFrame(draw);
    setTimeout(draw, 150);

    const logBody2 = logBody;
    const lines = String(diag.tail || "").split("\n").filter(Boolean).slice(-10).reverse();
    logBody2.innerHTML = "";
    if (!lines.length) logBody2.appendChild(el("p", "empty", "مفيش سجل لسه"));
    for (const line of lines) logBody2.appendChild(el("p", "log-line ltr", line));

    statsBody.innerHTML = "";
    const rows2 = [
      ["عدد المزوّدين", String(provItems.length)],
      ["الجاهز منهم (عليه مفتاح)", String(ready)],
      ["عدد المساعدين", String(asstItems.length)],
      ["المساعد الحالي", (asstItems.find((item) => item.id === assistants.active) || {}).name || "—"],
    ];
    for (const [label, value] of rows2) {
      const row = el("div", "home-row");
      row.appendChild(el("span", "name", label));
      row.appendChild(el("span", "tail", value));
      statsBody.appendChild(row);
    }
  }

  /* ── Muse: كونسول مدير المهام ── */
  let instPoll = null;
  let instTaskId = "";
  let instNames = {};

  function instById(id) { return document.getElementById(id); }

  function openInstinct(taskId) {
    if (taskId) instTaskId = taskId;
    let back = instById("instinct-overlay");
    if (back) { back.classList.add("open"); pollInstinct(); return; }
    back = el("div", "inst-back");
    back.id = "instinct-overlay";
    const modal = el("div", "inst-modal");

    const head = el("div", "inst-head");
    head.appendChild(el("span", "hub-manager-ico", "◉"));
    const titles = el("div", "inst-titles");
    titles.appendChild(el("strong", "", "المدير العام — تحكم كامل في التطبيق"));
    titles.appendChild(el("span", "muted small", "ياخد طلبك، يخطط، يوزّع على المساعدين، يتابع كل خطوة، ويجمّع النتيجة النهائية"));
    head.appendChild(titles);
    const status = el("span", "chip", "جاهز");
    status.id = "inst-status";
    head.appendChild(status);
    const stopBtn = el("button", "ghost small", "إيقاف");
    stopBtn.id = "inst-stop";
    stopBtn.style.display = "none";
    stopBtn.addEventListener("click", async () => {
      if (!instTaskId) return;
      await api.sidecarCall("/tasks/stop", "POST", { id: instTaskId });
      pollInstinct();
    });
    head.appendChild(stopBtn);
    const resumeBtn = el("button", "ghost small", "استئناف");
    resumeBtn.id = "inst-resume";
    resumeBtn.style.display = "none";
    resumeBtn.addEventListener("click", async () => {
      if (!instTaskId) return;
      await api.sidecarCall("/tasks/resume", "POST", { id: instTaskId });
      pollInstinct();
    });
    head.appendChild(resumeBtn);
    const close = el("button", "ghost small", "إغلاق");
    head.appendChild(close);
    modal.appendChild(head);

    const row = el("div", "inst-row");
    const input = el("input");
    input.id = "inst-input";
    input.placeholder = "اكتب طلبك في سطر… مثال: اكتب منشور إنستجرام قصير عن القهوة المصرية";
    const run = el("button", "primary small", "نفّذ");
    run.id = "inst-run";
    row.append(input, run);
    modal.appendChild(row);

    const stepsBox = el("div", "inst-steps");
    stepsBox.id = "inst-steps";
    stepsBox.appendChild(el("p", "empty", "مفيش مهمة شغالة — اكتب طلبك فوق واضغط نفّذ"));
    modal.appendChild(stepsBox);

    const resultBox = el("div", "inst-result");
    resultBox.id = "inst-result";
    modal.appendChild(resultBox);

    const logBox = el("div", "inst-log");
    logBox.id = "inst-log";
    modal.appendChild(logBox);

    back.appendChild(modal);
    document.body.appendChild(back);
    back.classList.add("open");

    close.addEventListener("click", () => {
      back.classList.remove("open");
      if (instPoll) { clearTimeout(instPoll); instPoll = null; }
    });
    back.addEventListener("click", (event) => { if (event.target === back) close.click(); });

    const start = async () => {
      const command = (input.value || "").trim();
      if (!command) return;
      run.disabled = true;
      run.textContent = "بدأت…";
      const data = await api.sidecarCall("/orchestrate", "POST", { command });
      if (data && data.task) instTaskId = data.task.id;
      input.value = "";
      run.disabled = false;
      run.textContent = "نفّذ";
      pollInstinct();
    };
    run.addEventListener("click", start);
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") start(); });

    if (!Object.keys(instNames).length) {
      api.sidecarCall("/assistants", "GET").then((data) => {
        for (const item of data.items || []) instNames[item.role || ""] = item.name || item.id;
        pollInstinct();
      }).catch(() => {});
    }
    pollInstinct();
  }

  function nameOfRole(role) {
    return instNames[role] || role || "مساعد";
  }

  async function pollInstinct() {
    if (instPoll) { clearTimeout(instPoll); instPoll = null; }
    const back = instById("instinct-overlay");
    if (!back || !back.classList.contains("open")) return;
    let data;
    try {
      data = await api.sidecarCall("/tasks", "GET");
    } catch (error) {
      instById("inst-status").textContent = "تعذّر قراءة الحالة";
      return;
    }
    const items = data.items || [];
    const task = items.find((item) => item.id === instTaskId) || items[0];
    const status = instById("inst-status");
    const stepsBox = instById("inst-steps");
    const resultBox = instById("inst-result");
    const logBox = instById("inst-log");
    if (!task) {
      status.textContent = "جاهز";
      status.className = "chip";
      stepsBox.innerHTML = "";
      stepsBox.appendChild(el("p", "empty", "مفيش مهمة شغالة — اكتب طلبك فوق واضغط نفّذ"));
      resultBox.innerHTML = "";
      logBox.innerHTML = "";
      return;
    }
    instTaskId = task.id;
    const live = ["queued", "running", "stopping", "awaiting_approval"].indexOf(task.status) !== -1;
    status.textContent = task.status;
    const stopBtn = instById("inst-stop");
    const resumeBtn = instById("inst-resume");
    if (stopBtn) stopBtn.style.display = live ? "" : "none";
    if (resumeBtn) resumeBtn.style.display = ["stopped", "failed", "interrupted"].indexOf(task.status) !== -1 ? "" : "none";
    status.className = "chip " + (task.status === "done" ? "ok" : live ? "warn" : task.status === "failed" ? "bad" : "");

    const progress = task.progress || {};
    stepsBox.innerHTML = "";
    const title = el("div", "inst-task");
    title.appendChild(el("span", "inst-command", task.command));
    title.appendChild(el("span", "muted small",
      " · " + (progress.done || 0) + "/" + (progress.total || (task.steps || []).length) + " خطوة · " + (task.createdAt || "")));
    stepsBox.appendChild(title);
    const steps = task.steps || [];
    if (!steps.length) {
      stepsBox.appendChild(el("p", "empty", live ? "بخطط الخطوات…" : "مفيش خطة لسه"));
    }
    steps.forEach((step, index) => {
      const card = el("div", "inst-step " + (step.status || "pending"));
      const line = el("div", "inst-step-head");
      line.appendChild(el("span", "inst-num", String(index + 1)));
      line.appendChild(el("strong", "", nameOfRole(step.role)));
      line.appendChild(el("span", "chip small " + (step.status === "done" ? "ok" : step.status === "failed" ? "bad" : step.status === "running" ? "warn" : ""), step.status || "pending"));
      if (step.provider) line.appendChild(el("span", "muted small", step.provider + (step.model ? " · " + step.model : "")));
      card.appendChild(line);
      const meta = [step.tool, step.plugin, step.cost !== undefined && step.cost !== null ? "التكلفة $" + step.cost : "",
        step.estimatedCost !== undefined && step.estimatedCost !== null ? "تقدير $" + step.estimatedCost : ""]
        .filter(Boolean).join(" · ");
      if (meta) card.appendChild(el("div", "muted small", meta));
      if (task.status === "awaiting_approval" && task.pendingStep === index) {
        const approval = el("div", "approval-box");
        approval.appendChild(el("strong", "", "محتاجة موافقتك قبل التنفيذ"));
        if (step.approvalReason) approval.appendChild(el("span", "small", step.approvalReason));
        const approve = el("button", "primary small", "موافقة");
        approve.addEventListener("click", async () => {
          await api.sidecarCall("/tasks/approve", "POST", { id: task.id, step: index });
          pollInstinct();
        });
        const reject = el("button", "mini danger", "رفض");
        reject.addEventListener("click", async () => {
          await api.sidecarCall("/tasks/reject", "POST", { id: task.id, step: index });
          pollInstinct();
        });
        approval.append(approve, reject);
        card.appendChild(approval);
      }
      if (step.task) card.appendChild(el("div", "inst-brief", step.task.slice(0, 220)));
      if (step.output) card.appendChild(el("div", "inst-out", step.output.slice(0, 900)));
      if (step.error) card.appendChild(el("div", "inst-err", step.error));
      stepsBox.appendChild(card);
    });

    resultBox.innerHTML = "";
    if (task.status === "done") {
      resultBox.appendChild(el("strong", "", "النتيجة النهائية"));
      const body = el("div", "inst-final");
      for (const step of steps) {
        body.appendChild(el("div", "inst-final-step", "— " + nameOfRole(step.role) + " —"));
        body.appendChild(el("div", "inst-out", (step.output || "—").slice(0, 1200)));
      }
      resultBox.appendChild(body);
      if (task.resultPath) {
        resultBox.appendChild(el("span", "chip small ok", "محفوظة في المكتبة: " + String(task.resultPath).split(/[\\/]/).pop()));
      }
    } else if (task.error) {
      resultBox.appendChild(el("div", "inst-err", task.error));
    }

    logBox.innerHTML = "";
    const events = (task.transcript || []).slice(-8);
    if (events.length) logBox.appendChild(el("strong", "small", "تبادل المدير والمساعدين"));
    for (const event of events) {
      logBox.appendChild(el("div", "log-line", event.at + " · " + nameOfRole(event.from) + " → " + nameOfRole(event.to) + " · " + (event.text || "").slice(0, 110)));
    }

    if (live) instPoll = setTimeout(pollInstinct, 2500);
  }

  window.SCOpenInstinct = openInstinct;
  window.SCOpenClaudeManager = openInstinct;

  function openProvider(item) {
    window.SCSelectSection && window.SCSelectSection("providers");
    setTimeout(() => {
      const tiles = document.querySelectorAll(".prov-tile");
      for (const tile of tiles) {
        if (tile.textContent.indexOf(item.name) !== -1) { tile.click(); tile.scrollIntoView({ block: "center" }); return; }
      }
    }, 350);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.hub = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      paneMain.appendChild(el("p", "empty", "تعذّر تحميل Muse المدير: " + error.message));
    });
  };
})();
