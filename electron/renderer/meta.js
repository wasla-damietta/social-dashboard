/* أدوات ميتا: كل أداة بتتنفّذ على Graph API جوّه التطبيق، ومش بتفتح متصفح برّه. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    const box = el("div", "toast" + (bad ? " bad" : ""), message);
    host.appendChild(box);
    setTimeout(() => box.remove(), 3600);
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/meta", "GET");
    if (!data.ok) {
      host.appendChild(el("p", "empty", "تعذّر تحميل أدوات ميتا"));
      return;
    }
    const status = data.status || {};

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "Ⓜ"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "أدوات ميتا"));
    titles.appendChild(el("span", "muted",
      "كل أداة بتضرب Graph API من جوّه التطبيق · الرمز بيتخزن مشفّر على الجهاز · مفيش فتح برّه"));
    head.appendChild(titles);
    host.appendChild(head);


    /* ماسنجر: شخصي وصفحات منفصلين */
    try {
      const ms = await api.sidecarCall("/messenger/status", "GET");
      const msCard = el("div", "card");
      const msHead = el("div", "card-head");
      msHead.appendChild(el("h3", "", "ماسنجر: شخصي وصفحاتي"));
      msCard.appendChild(msHead);
      const msBody = el("div", "card-body");
      const personal = ms.personal || {};
      const page = ms.page || {};
      msBody.appendChild(el("p", "hint",
        "الشخصي: " + (personal.status || "not_linked") + " — messenger.com في المتصفح الداخلي بجلسة معزولة، إرسال بموافقتك. " +
        "الصفحات: " + (page.status || "setup_required") + (page.pageName ? " · " + page.pageName : "") +
        " — Graph بتوكن الصفحة وpages_messaging داخل قواعد ميتا."));
      const msActions = el("div", "home-actions");
      const openPersonal = el("button", "primary small", "افتح ماسنجر الشخصي");
      openPersonal.addEventListener("click", async () => {
        await api.sidecarCall("/messenger/personal/status", "POST", { status: "waiting_login" });
        if (window.SCOpenMessengerPersonal) window.SCOpenMessengerPersonal();
      });
      const markLinked = el("button", "ghost small", "أنا دخلت — علّم مرتبط");
      markLinked.addEventListener("click", async () => {
        await api.sidecarCall("/messenger/personal/status", "POST", { status: "linked" });
        render(host);
      });
      const clearPersonal = el("button", "ghost small", "افصل وامسح الجلسة");
      clearPersonal.addEventListener("click", async () => {
        await api.sidecarCall("/messenger/personal/clear", "POST", {});
        if (window.SCClearMessengerSession) await window.SCClearMessengerSession();
        render(host);
      });
      const inbox = el("button", "ghost small", "محادثات الصفحة");
      const inboxOut = el("pre", "meta-out");
      inbox.addEventListener("click", async () => {
        const result = await api.sidecarCall("/messenger/page/conversations", "POST", { limit: 20 });
        inboxOut.textContent = result.ok
          ? (result.items || []).map((x) => (x.participants || []).map((p) => p.name).join("، ") + " — " + (x.snippet || "")).join("\n") || "مفيش محادثات"
          : (result.message || "تعذر القراءة");
      });
      msActions.append(openPersonal, markLinked, clearPersonal, inbox);
      msBody.append(msActions, inboxOut);
      msCard.appendChild(msBody);
      host.appendChild(msCard);
    } catch (error) { /* اختياري */ }

    /* حالة البيانات: الرمز والمعرّفات */
    const credsCard = el("div", "card");
    const credsHead = el("div", "card-head");
    credsHead.appendChild(el("h3", "", "بيانات ميتا"));
    const state = el("span", "chip small " + (status.ready ? "ok" : "warn"),
      status.ready ? "رمز وصول محفوظ" : "مفيش رمز وصول");
    credsHead.appendChild(state);
    credsCard.appendChild(credsHead);
    const credsBody = el("div", "card-body");
    credsBody.appendChild(el("p", "hint",
      "التسجيل بيتم جوّه التطبيق: افتح المتصفح الداخلي، سجّل دخولك بنفسك، وبعدها الصق رمز الوصول هنا. " +
      "الرمز مشفّر على الجهاز وبيُستخدم في نفس عملية التطبيق."));
    const form = el("div", "meta-form");
    const tokenInput = el("input");
    tokenInput.type = "password";
    tokenInput.placeholder = "رمز وصول ميتا (Access Token)";
    const platform = el("select");
    for (const [key, label] of [["facebook", "فيسبوك/ماسنجر"], ["instagram", "إنستجرام"],
                                ["threads", "ثريدز"], ["whatsapp", "واتساب"]]) {
      const option = el("option", "", label);
      option.value = key;
      platform.appendChild(option);
    }
    form.append(platform, tokenInput);
    credsBody.appendChild(form);
    const idForm = el("div", "meta-form");
    const idInputs = {};
    for (const field of ["page_id", "ig_user_id", "threads_user_id", "wa_phone_id",
                         "wa_business_id", "ad_account_id", "pixel_id"]) {
      const input = el("input");
      input.placeholder = (status.idLabels || {})[field] || field;
      input.value = (status.ids || {})[field] || "";
      idInputs[field] = input;
      idForm.appendChild(input);
    }
    credsBody.appendChild(idForm);
    const actions = el("div", "home-actions");
    const save = el("button", "primary small", "احفظ");
    save.addEventListener("click", async () => {
      const payload = { platform: platform.value, token: tokenInput.value || "" };
      for (const [field, input] of Object.entries(idInputs)) payload[field] = input.value || "";
      const result = await api.sidecarCall("/meta/creds", "POST", payload);
      if (result.ok) { toast(host, "اتحفظت بيانات ميتا"); render(host); }
      else toast(host, result.message || "مش قادر أحفظ", true);
    });
    const ping = el("button", "ghost small", "اختبر الاتصال بـ Graph API");
    const pingOut = el("pre", "meta-out");
    ping.addEventListener("click", async () => {
      ping.disabled = true;
      ping.textContent = "بختبر…";
      const result = await api.sidecarCall("/meta/test", "GET");
      ping.disabled = false;
      ping.textContent = "اختبر الاتصال بـ Graph API";
      pingOut.className = "meta-out " + (result.ok ? "ok" : "bad");
      pingOut.textContent = "HTTP " + (result.http || "?") + " · " + (result.graph || "graph.facebook.com") +
        "\n" + JSON.stringify(result.body || result, null, 2).slice(0, 1200);
    });
    const browser = el("button", "ghost small", "افتح Graph API Explorer جوّه التطبيق");
    browser.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl("https://developers.facebook.com/tools/explorer/"));
    actions.append(save, ping, browser);
    credsBody.appendChild(actions);
    credsBody.appendChild(pingOut);
    credsCard.appendChild(credsBody);
    host.appendChild(credsCard);

    /* المجموعات والأدوات */
    for (const group of data.groups || []) {
      const section = el("div", "prov-group");
      const bar = el("div", "prov-bar");
      const label = el("div", "prov-label");
      label.appendChild(el("strong", "", group.name));
      label.appendChild(el("span", "muted small", (group.tools || []).length + " أداة"));
      bar.appendChild(label);
      section.appendChild(bar);
      const grid = el("div", "meta-grid");
      for (const tool of group.tools || []) grid.appendChild(card(host, tool));
      section.appendChild(grid);
      host.appendChild(section);
    }
  }

  function card(host, tool) {
    const box = el("div", "meta-card");
    const head = el("div", "meta-card-head");
    head.appendChild(el("strong", "", tool.name));
    head.appendChild(el("span", "chip small", tool.method === "CONSOLE" ? "ويب" : tool.method));
    box.appendChild(head);
    box.appendChild(el("p", "hint", tool.line));

    const access = el("span", "chip small " + (tool.access === "own" ? "ok" : "warn"), tool.accessText);
    box.appendChild(access);

    const link = el("div", "meta-links");
    if (tool.noLink) {
      link.appendChild(el("span", "chip small", "بدون رابط"));
    } else {
      const docs = el("button", "link", "التوثيق الرسمي");
      docs.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(tool.url));
      link.appendChild(docs);
    }
    if (tool.console) {
      const open = el("button", "link", "افتح جوّه التطبيق");
      open.addEventListener("click", () => window.SCOpenUrl &&
        window.SCOpenUrl(tool.id === "business_suite" ? "https://business.facebook.com/" : tool.url));
      link.appendChild(open);
    }
    box.appendChild(link);

    const inputs = {};
    if (!tool.console && (tool.fields || []).length) {
      const form = el("div", "meta-form");
      (tool.fields || []).forEach((field, index) => {
        const input = el("input");
        input.placeholder = (tool.fieldLabels || [])[index] || field;
        inputs[field] = input;
        form.appendChild(input);
      });
      box.appendChild(form);
      const run = el("button", "primary small", "نفّذ");
      const out = el("pre", "meta-out");
      run.addEventListener("click", async () => {
        run.disabled = true;
        run.textContent = "بينفّذ…";
        const values = {};
        for (const [field, input] of Object.entries(inputs)) values[field] = input.value || "";
        const result = await api.sidecarCall("/meta/run", "POST", { tool: tool.id, values });
        run.disabled = false;
        run.textContent = "نفّذ";
        out.className = "meta-out " + (result.ok ? "ok" : "bad");
        if (result.ok) {
          out.textContent = (result.summary || "تم") + "\n\n" +
            JSON.stringify(result.data, null, 2).slice(0, 4000);
        } else {
          out.textContent = "⚠ " + (result.message || "فشلت") +
            (result.hint ? "\n" + result.hint : "") +
            (result.code ? "\nكود ميتا: " + result.code : "") +
            (result.type ? " · " + result.type : "");
        }
      });
      box.appendChild(run);
      box.appendChild(out);
    }
    return box;
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.meta = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل أدوات ميتا: " + error.message));
    });
  };
})();
