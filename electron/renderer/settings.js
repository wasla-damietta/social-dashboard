/* قسم الإعدادات: المسارات، المفاتيح، النسخ الاحتياطي، التشخيص، البروفايل. */
(function () {
  const api = window.api;

  /* بيانات «عن التطبيق» — كل حاجة قابلة للتغيير من هنا بس. */
  const ABOUT_COPY = "Mohamed ELSHARKAWY 2026\u00a9";
  const SUPPORT_EMAIL = "agayb.elbahr@gmail.com";
  const SUPPORT_SUBJECT = "\u062f\u0639\u0645 Socialverse";
  const TELEGRAM_HANDLE = "@username"; /* ← بدّلها لما يوزر تليجرام يبان */

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function card(title, note) {
    const box = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", title));
    if (note) head.appendChild(el("p", "hint", note));
    box.appendChild(head);
    const body = el("div", "card-body");
    box.appendChild(body);
    return { box, body };
  }

  function bytes(size) {
    if (!size) return "0";
    if (size > 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " ميجا";
    if (size > 1024) return Math.round(size / 1024) + " كيلو";
    return size + " بايت";
  }

  function toast(host, message, bad) {
    let node = host.querySelector(".toast");
    if (!node) {
      node = el("div", "toast");
      host.prepend(node);
    }
    node.textContent = message;
    node.className = "toast" + (bad ? " bad" : "");
    clearTimeout(node._timer);
    node._timer = setTimeout(() => node.remove(), 4000);
  }

  async function call(path, body) {
    return api.sidecarCall(path, body === undefined ? "GET" : "POST", body);
  }

  async function render(host) {
    host.innerHTML = "";
    const state = await call("/settings");
    const providers = await call("/providers");
    host.appendChild(el("p", "hint", "كل حاجة هنا بتتحفظ على جهازك في " + state.dataDir + " — مفيش أي حاجة بتطلع لسيرفر."));

    /* ---------- المفاتيح ---------- */
    const keysCard = card("المفاتيح", "المفتاح بيتخزن مشفّر على الجهاز، وبيتعرض آخر ٤ حروف بس.");
    const withKeys = (providers.items || []).filter((item) => (item.keys || []).length);
    if (!withKeys.length) {
      keysCard.body.appendChild(el("p", "empty", "مفيش مفاتيح محفوظة. ضيف مفتاح من هنا أو من قسم المزوّدين."));
    }
    for (const provider of withKeys) {
      const row = el("div", "key-row");
      row.appendChild(el("span", "key-name", provider.name));
      const list = el("div", "key-list");
      provider.keys.forEach((entry, index) => {
        const chip = el("span", "key-chip");
        chip.appendChild(el("span", "", entry.label + " · " + entry.shape));
        const test = el("button", "mini", "اختبر");
        test.addEventListener("click", async () => {
          toast(host, "بختبر " + provider.name + "…");
          const result = await call("/test", { provider: provider.key });
          toast(host, provider.name + ": " + (result.message || (result.ok ? "شغال" : "فشل")), !result.ok);
        });
        const del = el("button", "mini danger", "احذف");
        del.addEventListener("click", async () => {
          if (!confirm("تحذف المفتاح ده؟")) return;
          await call("/keys/delete", { provider: provider.key, index });
          render(host);
        });
        chip.appendChild(test);
        chip.appendChild(del);
        list.appendChild(chip);
      });
      row.appendChild(list);
      keysCard.body.appendChild(row);
    }

    const addRow = el("div", "add-row");
    const select = el("select");
    for (const provider of providers.items || []) {
      const option = el("option", "", provider.name);
      option.value = provider.key;
      select.appendChild(option);
    }
    const input = el("input");
    input.type = "password";
    input.placeholder = "الصق المفتاح هنا";
    input.dir = "ltr";
    const addButton = el("button", "primary", "ضيف المفتاح");
    addButton.addEventListener("click", async () => {
      if (!input.value.trim()) { toast(host, "الصق المفتاح الأول", true); return; }
      const result = await call("/keys", { provider: select.value, value: input.value, label: "مفتاح" });
      if (result.ok) { input.value = ""; toast(host, "اتحفظ المفتاح"); render(host); }
      else toast(host, result.message || "المفتاح مرفوض", true);
    });
    addRow.appendChild(select);
    addRow.appendChild(input);
    addRow.appendChild(addButton);
    keysCard.body.appendChild(addRow);
    host.appendChild(keysCard.box);

    /* ---------- المسارات ---------- */
    const pathCard = card("المسارات", "مجلد البيانات ثابت. مجلد التنزيل بيتغير من هنا.");
    const dataRow = el("div", "path-row");
    dataRow.appendChild(el("span", "path-label", "مجلد البيانات"));
    dataRow.appendChild(el("code", "", state.dataDir));
    pathCard.body.appendChild(dataRow);

    const dlRow = el("div", "path-row");
    dlRow.appendChild(el("span", "path-label", "مجلد التنزيل"));
    dlRow.appendChild(el("code", "", state.downloadDir));
    const pick = el("button", "mini", "غيّر");
    pick.addEventListener("click", async () => {
      const chosen = await api.pickFolder();
      if (!chosen) return;
      const result = await call("/settings/downloadDir", { path: chosen });
      if (result.ok) { toast(host, "اتغير مجلد التنزيل"); render(host); }
      else toast(host, result.message || "مش عارف أغير المجلد", true);
    });
    dlRow.appendChild(pick);
    pathCard.body.appendChild(dlRow);

    const openData = el("button", "mini", "افتح مجلد البيانات");
    openData.addEventListener("click", () => window.SCOpenFolder(state.dataDir));
    pathCard.body.appendChild(openData);
    host.appendChild(pathCard.box);

    /* ---------- التشغيل المحلي مع الويندوز ---------- */
    const startupCard = card("التشغيل المحلي",
      "اختصار واحد (أيقونة التطبيق) بيشغّل التطبيق والمحرك مع بعض، ولما تقفله بيقفل الاتنين. مفيش سيرفر ولا دومين.");
    const sidecar = await api.sidecarStatus();
    const engineRow = el("div", "path-row");
    engineRow.appendChild(el("span", "path-label", "حالة المحرك"));
    engineRow.appendChild(el("span", "chip small " + (sidecar.running ? "ok" : "bad"),
      sidecar.running ? "شغال محلياً" : "واقف"));
    engineRow.appendChild(el("span", "muted small", sidecar.note || ""));
    startupCard.body.appendChild(engineRow);

    startupCard.body.appendChild(el("p", "hint",
      "مفيش تشغيل تلقائي مع ويندوز: إنت اللي بتفتح التطبيق، وهو بيقوم بالمحرك معاه، ولما تقفله بيقفل المحرك كمان — الاتنين مع بعض."));
    host.appendChild(startupCard.box);

    /* ---------- النسخ الاحتياطي ---------- */
    const backupCard = card("النسخ الاحتياطي", "ملف zip واحد فيه البيانات وملفات الميديا. المفاتيح مش بتتحفظ جوه النسخة.");
    const backups = await call("/backups");
    if (!(backups.items || []).length) {
      backupCard.body.appendChild(el("p", "empty", "مفيش نسخ احتياطية لسه."));
    }
    for (const item of backups.items || []) {
      const row = el("div", "backup-row");
      row.appendChild(el("span", "", item.name));
      row.appendChild(el("span", "muted", item.createdAt + " · " + bytes(item.size) + " · " + item.media + " ملف"));
      const restore = el("button", "mini", "استرجاع");
      restore.addEventListener("click", async () => {
        if (!confirm("هيتم استرجاع البيانات من النسخة دي. متأكد؟")) return;
        const result = await call("/backup/restore", { path: item.path });
        toast(host, result.message || (result.ok ? "تم" : "فشل"), !result.ok);
        if (result.ok) render(host);
      });
      row.appendChild(restore);
      backupCard.body.appendChild(row);
    }
    const backupActions = el("div", "add-row");
    const createButton = el("button", "primary", "اعمل نسخة دلوقتي");
    createButton.addEventListener("click", async () => {
      toast(host, "بجهّز النسخة…");
      const result = await call("/backup/create", {});
      if (result.ok) { toast(host, result.message || "اتعملت النسخة"); render(host); }
      else toast(host, result.message || "فشلت النسخة", true);
    });
    const fromFile = el("button", "mini", "استرجاع من ملف");
    fromFile.addEventListener("click", async () => {
      const chosen = await api.pickFile();
      if (!chosen) return;
      const result = await call("/backup/restore", { path: chosen });
      toast(host, result.message || (result.ok ? "تم" : "فشل"), !result.ok);
      if (result.ok) render(host);
    });
    backupActions.appendChild(createButton);
    backupActions.appendChild(fromFile);
    backupCard.body.appendChild(backupActions);
    host.appendChild(backupCard.box);

    /* ---------- البروفايل ---------- */
    const profileCard = card("البروفايل", "كل بروفايل بحساباته ومفاتيحه — تقدر تفصل شغل عن شخصي.");
    const profileRow = el("div", "add-row");
    const profileSelect = el("select");
    for (const item of state.profiles) {
      const option = el("option", "", item.name);
      option.value = item.id;
      if (item.id === state.profile) option.selected = true;
      profileSelect.appendChild(option);
    }
    profileSelect.addEventListener("change", async () => {
      const result = await call("/settings/profile", { id: profileSelect.value });
      toast(host, result.ok ? "اتبدل البروفايل" : (result.message || "فشل"), !result.ok);
    });
    const newProfile = el("button", "mini", "بروفايل جديد");
    newProfile.addEventListener("click", async () => {
      const name = await window.SCAsk("اسم البروفايل", { placeholder: "مثلاً: بروفايل العمل" });
      if (!name) return;
      const result = await call("/settings/profile/add", { name });
      if (result.ok) { toast(host, "اتعمل البروفايل"); render(host); }
      else toast(host, result.message || "فشل", true);
    });
    profileRow.appendChild(profileSelect);
    profileRow.appendChild(newProfile);
    profileCard.body.appendChild(profileRow);
    host.appendChild(profileCard.box);

    /* ---------- الحسابات ---------- */
    const LOGIN_URLS = {
      google: "https://accounts.google.com/ServiceLogin",
      youtube: "https://accounts.google.com/ServiceLogin",
      instagram: "https://www.instagram.com/accounts/login/",
      facebook: "https://www.facebook.com/login",
      tiktok: "https://www.tiktok.com/login",
      x: "https://x.com/i/flow/login",
      telegram: "https://web.telegram.org/a/",
      github: "https://github.com/login",
      bluesky: "https://bsky.app/",
    };
    const accountsCard = card("الحسابات في البروفايل",
      "التطبيق بيفتح صفحة المنصة الحقيقية في المتصفح الداخلي، وأنت اللي بتسجّل دخولك بنفسك. مفيش باسورد بيتخزن — بنحفظ هوية الحساب بس.");
    const accounts = await call("/accounts/list", {});
    const profileName = (state.profiles.find((item) => item.id === accounts.profile) || {}).name
                        || accounts.profile;
    accountsCard.body.appendChild(el("p", "hint", "البروفايل الحالي: " + profileName));
    if (!(accounts.items || []).length) {
      accountsCard.body.appendChild(el("p", "empty", "مفيش حسابات مربوطة في البروفايل ده."));
    }
    for (const account of accounts.items || []) {
      const row = el("div", "backup-row");
      row.appendChild(el("span", "", account.platform));
      row.appendChild(el("span", "", account.handle || account.name || "—"));
      row.appendChild(el("span", "muted", account.linkedAt || ""));
      const del = el("button", "mini danger", "احذف");
      del.addEventListener("click", async () => {
        if (!confirm("تحذف الحساب من البروفايل؟")) return;
        await call("/accounts/delete", { key: account.key });
        render(host);
      });
      row.appendChild(del);
      accountsCard.body.appendChild(row);
    }

    const linkRow = el("div", "add-row");
    const platformSelect = el("select");
    for (const name of Object.keys(LOGIN_URLS)) {
      const option = el("option", "", name);
      option.value = name;
      platformSelect.appendChild(option);
    }
    const openLogin = el("button", "primary", "افتح صفحة الدخول");
    openLogin.addEventListener("click", async () => {
      const platform = platformSelect.value;
      await api.openInBrowser(LOGIN_URLS[platform]);
      document.querySelector('#nav button[data-id="browser"]')?.click();
      toast(host, "سجّل دخولك في المتصفح الداخلي، وبعد ما تخلص ارجع هنا واضغط «احفظ الحساب من الصفحة»");
    });
    const capture = el("button", "mini", "احفظ الحساب من الصفحة");
    capture.addEventListener("click", async () => {
      const info = await api.browserIdentity();
      if (!info.ok) { toast(host, info.message || "مش قادر أقرا الصفحة", true); return; }
      const handle = info.email || await window.SCAsk("هوية الحساب",
        { placeholder: "@اسم_الحساب", hint: "مفيش إيميل ظاهر في الصفحة، اكتب اسم أو هوية الحساب." });
      if (!handle) return;
      const saved = await call("/accounts/add", {
        platform: platformSelect.value, handle, name: handle, url: info.url,
        email: info.email || "",
      });
      if (saved.ok) { toast(host, "اتحفظ الحساب في البروفايل"); render(host); }
      else toast(host, saved.message || "مش عارف أحفظ الحساب", true);
    });
    linkRow.appendChild(platformSelect);
    linkRow.appendChild(openLogin);
    linkRow.appendChild(capture);
    accountsCard.box.id = "accounts-card";
    accountsCard.body.appendChild(linkRow);
    host.appendChild(accountsCard.box);

    /* ---------- التشخيص ---------- */
    /* التحديثات: الفحص التلقائي مقفول، والتحديث يدوي من صفحة الإصدارات. */
    const updCard = card("التحديثات",
      "الفحص التلقائي مقفول. بنزّل النسخة الجديدة بإيدينا من صفحة الإصدارات، وبياناتك بتفضل زي ما هي.");
    const updInfo = await (api.updateReleases ? api.updateReleases().catch(() => null) : Promise.resolve(null));
    const versionLine = el("p", "hint", "إنت على الإصدار " + ((updInfo && updInfo.version) || "؟"));
    updCard.body.appendChild(versionLine);
    const updActions = el("div", "add-row");
    const releases = el("button", "primary", "افتح صفحة الإصدارات");
    releases.addEventListener("click", () => {
      const url = (updInfo && updInfo.url) || "https://github.com/wasla-damietta/social-dashboard/releases";
      window.SCOpenUrl && window.SCOpenUrl(url);
    });
    const copyLink = el("button", "mini", "انسخ اللينك");
    copyLink.addEventListener("click", async () => {
      const url = (updInfo && updInfo.url) || "https://github.com/wasla-damietta/social-dashboard/releases";
      try { await navigator.clipboard.writeText(url); toast(host, "اتنسخ لينك الإصدارات"); }
      catch (error) { toast(host, "مش قادر أنسخ: " + error.message, true); }
    });
    updActions.appendChild(releases);
    updActions.appendChild(copyLink);
    updCard.body.appendChild(updActions);
    updCard.body.appendChild(el("p", "hint",
      "قبل أي تحديث بيدوي: خد نسخة احتياطية من نفس الشاشة (قسم النسخ الاحتياطي)."));
    host.appendChild(updCard.box);

    /* ---------- عن التطبيق ---------- */
    const aboutCard = card("عن التطبيق", "حقوق النشر وطرق التواصل مع الدعم.");
    aboutCard.body.appendChild(el("p", "about-copy", ABOUT_COPY));
    aboutCard.body.appendChild(el("p", "hint",
      "الإصدار " + ((updInfo && updInfo.version) || "؟") + " · الإيميل: " + SUPPORT_EMAIL +
      " · تليجرام: " + TELEGRAM_HANDLE));
    const aboutRow = el("div", "add-row");
    const mailBtn = el("button", "primary", "راسل الدعم بالإيميل");
    mailBtn.addEventListener("click", async () => {
      const link = "mailto:" + SUPPORT_EMAIL + "?subject=" + encodeURIComponent(SUPPORT_SUBJECT);
      const sent = await (api.openExternal ? api.openExternal(link) : Promise.resolve({ ok: false }));
      if (sent && sent.ok) toast(host, "فتحتلك البريد بموضوع: " + SUPPORT_SUBJECT);
      else toast(host, (sent && sent.message) || "مش قادر أفتح برنامج البريد", true);
    });
    const tgBtn = el("button", "mini", "افتح تليجرام " + TELEGRAM_HANDLE);
    if (TELEGRAM_HANDLE.replace(/^@/, "") === "username") {
      tgBtn.disabled = true;
      tgBtn.title = "هيتفعّل لما يوزر تليجرام يتحط";
    } else {
      tgBtn.addEventListener("click", async () => {
        const link = "https://t.me/" + TELEGRAM_HANDLE.replace(/^@/, "");
        const sent = await (api.openExternal ? api.openExternal(link) : Promise.resolve({ ok: false }));
        if (!(sent && sent.ok)) toast(host, (sent && sent.message) || "مش قادر أفتح اللينك", true);
      });
    }
    aboutRow.appendChild(mailBtn);
    aboutRow.appendChild(tgBtn);
    aboutCard.body.appendChild(aboutRow);
    host.appendChild(aboutCard.box);

    const diagCard = card("التشخيص", "آخر سطور من app.log + تقرير جاهز للنسخ.");    const diag = await call("/diagnostics");
    const pre = el("pre", "log");
    pre.textContent = diag.tail || "(السجل فاضي)";
    diagCard.body.appendChild(pre);
    const diagActions = el("div", "add-row");
    const copy = el("button", "primary", "انسخ التقرير");
    copy.addEventListener("click", async () => {
      const text = JSON.stringify({ report: diag.report, tail: diag.tail }, null, 1);
      try { await navigator.clipboard.writeText(text); toast(host, "اتنسخ التقرير"); }
      catch (error) { toast(host, "مش قادر أنسخ: " + error.message, true); }
    });
    const openLog = el("button", "mini", "افتح مجلد السجل");
    openLog.addEventListener("click", () => window.SCOpenFolder(diag.logPath.replace(/[\\/][^\\/]+$/, "")));
    diagActions.appendChild(copy);
    diagActions.appendChild(openLog);
    diagCard.body.appendChild(diagActions);
    host.appendChild(diagCard.box);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.settings = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الإعدادات: " + error.message));
    });
  };
})();
