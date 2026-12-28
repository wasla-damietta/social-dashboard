/* قسم الإعدادات: المسارات، المفاتيح، النسخ الاحتياطي، التشخيص، البروفايل. */
(function () {
  const api = window.api;

  /* بيانات «عن التطبيق» — كل حاجة قابلة للتغيير من هنا بس. */
  const ABOUT_COPY = "Mohamed ELSHARKAWY 2026\u00a9";
  const SUPPORT_EMAIL = "agayb.elbahr@gmail.com";
  const SUPPORT_SUBJECT = "\u062f\u0639\u0645 Socialverse";
  const TELEGRAM_HANDLE = "@SocialvSupportBot"; /* ← يوزر بوت الدعم */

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


  function roleLabel(role) {
    return { owner: "مالك", admin: "مدير", editor: "محرر", viewer: "مشاهد" }[role] || role || "";
  }

  async function usersCard(host) {
    const current = window.SCCurrentUser ? window.SCCurrentUser() : null;
    const boxCard = card("المستخدمين المحليين",
      "حسابات على الجهاز ده بس. كل مستخدم له مساحة منفصلة للحسابات والمفاتيح والمهام والمحادثات.");
    if (!current) {
      boxCard.body.appendChild(el("p", "empty", "سجّل دخولك الأول."));
      return boxCard.box;
    }
    boxCard.body.appendChild(el("p", "hint",
      "إنت داخل كـ " + (current.displayName || current.username) + " · " + roleLabel(current.role)));
    if (current.role !== "owner" && current.role !== "admin") {
      boxCard.body.appendChild(el("p", "hint", "إدارة المستخدمين للمالك والمدير بس."));
      return boxCard.box;
    }
    const data = await call("/auth/users", {});
    if (!data.ok) {
      boxCard.body.appendChild(el("p", "empty", data.message || "مش قادر أجيب المستخدمين"));
      return boxCard.box;
    }
    for (const user of data.items || data.users || []) {
      const row = el("div", "user-row");
      const grow = el("div", "grow");
      grow.appendChild(el("strong", "", user.displayName || user.username));
      grow.appendChild(el("div", "muted small",
        user.username + (user.email ? " · " + user.email : "") + " · " + roleLabel(user.role) +
        (user.disabled ? " · موقوف" : "")));
      row.appendChild(grow);
      const role = el("select");
      role.setAttribute("aria-label", "دور " + user.username);
      for (const value of ["owner", "admin", "editor", "viewer"]) {
        const option = el("option", "", roleLabel(value));
        option.value = value;
        option.selected = value === user.role;
        role.appendChild(option);
      }
      role.addEventListener("change", async () => {
        const result = await call("/auth/users/update", { id: user.id, role: role.value });
        toast(host, result.ok ? "اتغير الدور" : (result.message || "فشل تغيير الدور"), !result.ok);
        if (result.ok) render(host); else role.value = user.role;
      });
      row.appendChild(role);
      const toggle = el("button", "mini", user.disabled ? "تفعيل" : "إيقاف");
      toggle.addEventListener("click", async () => {
        const result = await call("/auth/users/update", { id: user.id, disabled: !user.disabled });
        toast(host, result.ok ? "اتحفظ" : (result.message || "فشل"), !result.ok);
        if (result.ok) render(host);
      });
      row.appendChild(toggle);
      const resetInput = el("input");
      resetInput.type = "password";
      resetInput.placeholder = "كلمة سر جديدة";
      resetInput.autocomplete = "new-password";
      resetInput.hidden = true;
      const reset = el("button", "mini", "تعيين كلمة سر");
      reset.addEventListener("click", async () => {
        if (resetInput.hidden) { resetInput.hidden = false; resetInput.focus(); return; }
        const result = await call("/auth/users/reset-password",
          { id: user.id, password: resetInput.value });
        toast(host, result.ok ? "اتعينت كلمة السر" : (result.message || "فشل"), !result.ok);
        if (result.ok) render(host);
      });
      row.append(resetInput, reset);
      const del = el("button", "mini danger", "حذف");
      del.addEventListener("click", async () => {
        if (!confirm("تحذف المستخدم " + user.username + "؟ مساحته مش هتتمسح تلقائيًا.")) return;
        const result = await call("/auth/users/delete", { id: user.id });
        toast(host, result.ok ? "اتحذف المستخدم" : (result.message || "فشل الحذف"), !result.ok);
        if (result.ok) render(host);
      });
      row.appendChild(del);
      boxCard.body.appendChild(row);
    }

    const form = el("div", "add-row");
    const name = el("input"); name.placeholder = "الاسم الظاهر"; name.autocomplete = "name";
    const username = el("input"); username.placeholder = "اسم المستخدم"; username.autocomplete = "username";
    const email = el("input"); email.placeholder = "الإيميل (اختياري)"; email.type = "email"; email.dir = "ltr";
    const password = el("input"); password.placeholder = "كلمة سر مؤقتة"; password.type = "password";
    password.autocomplete = "new-password";
    const role = el("select");
    for (const value of ["editor", "viewer", "admin", "owner"]) {
      const option = el("option", "", roleLabel(value)); option.value = value; role.appendChild(option);
    }
    const add = el("button", "primary", "إنشاء مستخدم");
    add.addEventListener("click", async () => {
      const result = await call("/auth/users/create", {
        displayName: name.value.trim(), username: username.value.trim(),
        email: email.value.trim(), password: password.value, role: role.value,
      });
      toast(host, result.ok ? "اتعمل المستخدم" : (result.message || "فشل الإنشاء"), !result.ok);
      if (result.ok) render(host);
    });
    form.append(name, username, email, password, role, add);
    boxCard.body.appendChild(form);

    const audit = await call("/auth/audit", {});
    if (audit.ok && (audit.items || []).length) {
      boxCard.body.appendChild(el("h4", "", "آخر نشاط دخول وإدارة"));
      for (const item of (audit.items || []).slice(0, 8)) {
        boxCard.body.appendChild(el("p", "log-line",
          (item.at || item.createdAt || "") + " · " + (item.actor || item.username || "") +
          " · " + (item.action || "") + (item.target ? " · " + item.target : "")));
      }
    }
    return boxCard.box;
  }

  async function facebookCard(host) {
    const current = window.SCCurrentUser ? window.SCCurrentUser() : null;
    const boxCard = card("دخول فيسبوك وربط صفحة",
      "موافقة رسمية من Meta، وبعدها تختار الصفحة. التوكنات بتتخزن مشفّرة في مساحة المستخدم الحالي.");
    const status = await call("/facebook/status", {});
    if (!status.ok) {
      boxCard.body.appendChild(el("p", "empty", status.message || "حالة فيسبوك مش متاحة"));
      return boxCard.box;
    }
    const redirect = status.redirectUri || "http://127.0.0.1:53682/facebook/callback";
    const steps = el("ol", "setup-steps");
    for (const text of [
      "اعمل تطبيق Meta من developers.facebook.com وضيف Facebook Login.",
      "في Valid OAuth Redirect URIs حط العنوان ده بالحرف: " + redirect,
      "فعّل صلاحيات الصفحات المطلوبة. لو التطبيق لسه Development، الدخول بيشتغل لحسابات الأدمن/المختبرين بس؛ للناس العامة محتاج App Review.",
      "حط App ID وApp Secret هنا مرة واحدة، وبعدين اضغط «الدخول بفيسبوك». متبعتش السر في الشات.",
    ]) steps.appendChild(el("li", "", text));
    boxCard.body.appendChild(steps);
    const connection = status.connection || {};
    const pendingData = await call("/facebook/pending", {});
    const declined = pendingData.declinedScopes || status.declinedScopes || [];
    boxCard.body.appendChild(el("p", "hint", status.linked || status.connected
      ? "مربوط: " + (connection.pageName || connection.pageId || status.pageName || "صفحة فيسبوك") +
        (connection.userName ? " · حساب " + connection.userName : "")
      : "لسه مفيش صفحة مربوطة بدخول فيسبوك. الربط اليدوي بتوكن الصفحة والهاندل العام لسه شغالين."));
    if (declined.length) {
      boxCard.body.appendChild(el("p", "auth-error",
        "صلاحيات اترفضت: " + declined.join(", ") +
        ". بعض النشر/التعليقات/الإحصائيات ممكن ما يشتغلش لحد ما توافق عليها."));
    }
    if (pendingData.warning) boxCard.body.appendChild(el("p", "hint", pendingData.warning));
    const canManage = current && (current.role === "owner" || current.role === "admin");
    if (!canManage) {
      boxCard.body.appendChild(el("p", "hint", "تغيير ربط فيسبوك للمالك والمدير بس."));
      return boxCard.box;
    }
    const appRow = el("div", "add-row");
    const appId = el("input"); appId.placeholder = "Meta App ID"; appId.dir = "ltr";
    appId.value = (status.app && status.app.id) || status.appId || "";
    const appSecret = el("input"); appSecret.placeholder = ((status.app && status.app.hasSecret) || status.hasSecret) ? "App Secret محفوظ — سيبه فاضي لو مش هتغيره" : "Meta App Secret";
    appSecret.type = "password"; appSecret.dir = "ltr"; appSecret.autocomplete = "new-password";
    const saveApp = el("button", "mini", "احفظ بيانات التطبيق");
    saveApp.addEventListener("click", async () => {
      const result = await call("/facebook/app", { appId: appId.value.trim(), appSecret: appSecret.value });
      toast(host, result.ok ? "اتحفظت بيانات تطبيق Meta" : (result.message || "فشل الحفظ"), !result.ok);
      if (result.ok) render(host);
    });
    appRow.append(appId, appSecret, saveApp);
    boxCard.body.appendChild(appRow);

    const actions = el("div", "add-row");
    const connect = el("button", "primary", (status.linked || status.connected) ? "إعادة الدخول بفيسبوك" : "الدخول بفيسبوك");
    connect.addEventListener("click", async () => {
      const started = await call("/facebook/start", {});
      if (!started.ok) { toast(host, started.message || "مش قادر أبدأ دخول فيسبوك", true); return; }
      const url = started.authUrl || started.url;
      if (url && window.SCOpenUrl) window.SCOpenUrl(url);
      toast(host, "وافق في صفحة Meta، وبعدين ارجع هنا واختار الصفحة.");
      let tries = 0;
      const timer = setInterval(async () => {
        tries += 1;
        const pending = await call("/facebook/pending", {});
        if ((pending.pages || []).length || tries >= 60) {
          clearInterval(timer);
          render(host);
        }
      }, 2000);
    });
    actions.appendChild(connect);
    if (status.linked || status.connected) {
      const disconnect = el("button", "mini danger", "فصل ربط فيسبوك");
      disconnect.addEventListener("click", async () => {
        if (!confirm("تفصل ربط فيسبوك؟ الربط اليدوي مش هيتأثر.")) return;
        const result = await call("/facebook/disconnect", {});
        toast(host, result.ok ? "اتفصل الربط" : (result.message || "فشل الفصل"), !result.ok);
        if (result.ok) render(host);
      });
      actions.appendChild(disconnect);
    }
    boxCard.body.appendChild(actions);

    const pages = pendingData.pages || status.pages || [];
    if (pages.length) {
      const picker = el("div", "add-row");
      const select = el("select");
      select.setAttribute("aria-label", "اختيار صفحة فيسبوك");
      for (const page of pages) {
        const option = el("option", "", page.name || page.id);
        option.value = page.id;
        select.appendChild(option);
      }
      const choose = el("button", "primary", "ربط الصفحة المختارة");
      choose.addEventListener("click", async () => {
        const result = await call("/facebook/select-page", { pageId: select.value });
        toast(host, result.ok ? "اتربطت الصفحة" : (result.message || "فشل ربط الصفحة"), !result.ok);
        if (result.ok) render(host);
      });
      picker.append(select, choose);
      boxCard.body.appendChild(picker);
    }
    return boxCard.box;
  }

  async function render(host) {
    host.innerHTML = "";
    const state = await call("/settings");
    const providers = await call("/providers");
    host.appendChild(el("p", "hint", "كل حاجة هنا بتتحفظ على جهازك في " + state.dataDir + " — مفيش أي حاجة بتطلع لسيرفر."));
    host.appendChild(await usersCard(host));
    host.appendChild(await facebookCard(host));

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

    /* ---------- نسخة مشفرة + خلفية ---------- */
    const encCard = card("نسخة احتياطية مشفرة والتشغيل في الخلفية",
      "النسخة المشفرة من غير أسرار نصية ومحتاجة كلمة سر 10 أحرف على الأقل وتأكيد صريح. الخلفية: صينية نظام وبدء مع ويندوز وإيقاف مؤقت.");
    const encPass = el("input"); encPass.type = "password";
    encPass.placeholder = "كلمة سر النسخة المشفرة";
    encPass.setAttribute("aria-label", "كلمة سر النسخة المشفرة");
    const encActions = el("div", "add-row");
    const encCreate = el("button", "mini", "اعمل نسخة مشفرة");
    encCreate.addEventListener("click", async () => {
      if (!confirm("دي نسخة حساسة مشفرة. احفظ كلمة السر برّه التطبيق؛ من غيرها مفيش استرجاع. أكمل؟")) return;
      const result = await call("/backup/encrypted/create",
        { password: encPass.value, confirmSensitive: true });
      encPass.value = "";
      toast(host, result.message || (result.ok ? "اتعملت النسخة المشفرة" : "فشلت"), !result.ok);
    });
    const encRestore = el("button", "mini", "استرجاع نسخة مشفرة من ملف");
    encRestore.addEventListener("click", async () => {
      const chosen = await api.pickFile();
      if (!chosen) return;
      if (!confirm("هيتم استرجاع مساحتك من النسخة المشفرة. متأكد؟")) return;
      const result = await call("/backup/encrypted/restore",
        { path: chosen, password: encPass.value, confirmSensitive: true });
      encPass.value = "";
      toast(host, result.message || (result.ok ? "تم الاسترجاع" : "فشل"), !result.ok);
      if (result.ok) render(host);
    });
    encActions.append(encCreate, encRestore);
    encCard.body.append(encPass, encActions);
    if (api.backgroundSettings) {
      const bg = await api.backgroundSettings().catch(() => null);
      const bgState = (bg && (bg.settings || bg)) || {};
      const bgRow = el("div", "add-row");
      const mkBg = (label, key) => {
        const btn = el("button", "mini", label + ": " + (bgState[key] ? "شغال" : "مقفول"));
        btn.addEventListener("click", async () => {
          await api.backgroundSettings({ [key]: !bgState[key] }); render(host);
        });
        return btn;
      };
      bgRow.append(mkBg("صينية النظام", "tray"),
                   mkBg("بدء مع ويندوز", "startWithWindows"),
                   mkBg("إيقاف الخلفية مؤقتاً", "paused"));
      encCard.body.appendChild(bgRow);
      if (bg && bg.note) encCard.body.appendChild(el("p", "hint", bg.note));
    }
    host.appendChild(encCard.box);

    /* ---------- البروفايل ---------- */
    const profileCard = card("مساحة المستخدم", "المساحة مربوطة بالمستخدم اللي داخل دلوقتي، والتبديل بيكون بتسجيل الخروج والدخول بحساب تاني.");
    const currentUser = window.SCCurrentUser ? window.SCCurrentUser() : null;
    profileCard.body.appendChild(el("p", "hint",
      "المستخدم الحالي: " + ((currentUser && (currentUser.displayName || currentUser.username)) || "—") +
      " · المساحة: " + (state.profile || "—")));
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
      if (api.openExternal) await api.openExternal(LOGIN_URLS[platform]);
      toast(host, "الدخول في متصفحك الخارجي؛ المتصفح الداخلي للإدارة بعد الربط. ارجع هنا واحفظ هوية الحساب.");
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
    /* التحديثات التلقائية: قناة سطح مكتب منفصلة desktop-stable/beta */
    const updCard = card("التحديثات التلقائية",
      "قناة سطح مكتب منفصلة عن ريلز الأندرويد. المثبت NSIS يحدّث تلقائياً؛ المحمول إشعار وتنزيل يدوي. النسخة غير موقعة رقمياً وSmartScreen قد يحذر.");
    const updInfo = await (api.updateReleases ? api.updateReleases().catch(() => null) : Promise.resolve(null));
    const updSettings = await (api.updateSettings ? api.updateSettings().catch(() => null) : Promise.resolve(null));
    const updStatus = await (api.updateStatus ? api.updateStatus().catch(() => null) : Promise.resolve(null));
    const currentSettings = (updSettings && updSettings.settings) || {};
    updCard.body.appendChild(el("p", "hint",
      "إنت على الإصدار " + ((updInfo && updInfo.version) || "؟") +
      ((updInfo && updInfo.portable) ? " · نسخة محمولة (تنزيل يدوي)" : " · مثبت") +
      " · القناة: " + (currentSettings.channel || "stable") +
      (updStatus && updStatus.status ? " · الحالة: " + updStatus.status : "")));
    if (updStatus && updStatus.releaseNotes) {
      updCard.body.appendChild(el("pre", "log", String(updStatus.releaseNotes).slice(0, 2000)));
    }
    const toggles = el("div", "add-row");
    const mkToggle = (label, key) => {
      const btn = el("button", "mini", label + ": " + (currentSettings[key] ? "شغال" : "مقفول"));
      btn.addEventListener("click", async () => {
        await api.updateSettings({ [key]: !currentSettings[key] });
        render(host);
      });
      return btn;
    };
    toggles.append(mkToggle("فحص تلقائي", "autoCheck"), mkToggle("تنزيل تلقائي", "autoDownload"),
                   mkToggle("تثبيت عند الخروج", "installOnQuit"));
    const channelBtn = el("button", "mini", "القناة: " + (currentSettings.channel || "stable"));
    channelBtn.addEventListener("click", async () => {
      await api.updateSettings({ channel: currentSettings.channel === "beta" ? "stable" : "beta" });
      render(host);
    });
    toggles.appendChild(channelBtn);
    updCard.body.appendChild(toggles);
    const updActions = el("div", "add-row");
    const checkNow = el("button", "primary", "افحص التحديث دلوقتي");
    checkNow.addEventListener("click", async () => {
      const result = api.updateCheck ? await api.updateCheck() : { ok: false };
      toast(host, result.ok ? "بدأ فحص التحديث" : (result.message || "تعذر الفحص"), !result.ok);
    });
    const downloadNow = el("button", "mini", "نزّل التحديث");
    downloadNow.addEventListener("click", async () => {
      const result = api.updateDownload ? await api.updateDownload() : { ok: false };
      toast(host, result.ok ? "بدأ التنزيل" : (result.message || "مفيش تحديث للتنزيل"), !result.ok);
    });
    const installNow = el("button", "mini", "ثبّت واعمل إعادة تشغيل");
    installNow.addEventListener("click", async () => {
      if (!confirm("قبل التثبيت هنعمل نسخة احتياطية وفحص سلامة. أكمل؟")) return;
      const result = api.updateInstall ? await api.updateInstall() : { ok: false };
      if (!result.ok) toast(host, result.message || "مفيش تحديث جاهز للتثبيت", true);
    });
    const skipBtn = el("button", "mini", "تخطي الإصدار الحالي المعلن");
    skipBtn.addEventListener("click", async () => {
      const version = (updStatus && updStatus.version) || "";
      await api.updateSettings({ skipVersion: version });
      toast(host, version ? "هنتخطى " + version : "مفيش إصدار معلن لتخطيه");
    });
    const releases = el("button", "ghost", "صفحة الإصدارات");
    releases.addEventListener("click", () => {
      window.SCOpenUrl && window.SCOpenUrl((updInfo && updInfo.url) ||
        "https://github.com/wasla-damietta/social-dashboard/releases");
    });
    updActions.append(checkNow, downloadNow, installNow, skipBtn, releases);
    updCard.body.appendChild(updActions);
    updCard.body.appendChild(el("p", "hint",
      "قبل التثبيت: نسخة احتياطية + فحص سلامة؛ بعد التحديث فحص بيانات واسترجاع/إرشاد رجوع لو فشل. بياناتك وجلساتك في userData برّه مجلد التثبيت."));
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
    const tgBtn = el("button", "mini", "تليجرام " + TELEGRAM_HANDLE);
    tgBtn.addEventListener("click", async () => {
      const link = "https://t.me/" + TELEGRAM_HANDLE.replace(/^@/, "");
      const sent = await (api.openExternal ? api.openExternal(link) : Promise.resolve({ ok: false }));
      if (sent && sent.ok) toast(host, "فتحتلك تليجرام على " + TELEGRAM_HANDLE);
      else toast(host, (sent && sent.message) || "مش قادر أفتح اللينك", true);
    });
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
