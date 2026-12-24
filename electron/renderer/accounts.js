/* ربط حساب جديد: اختيار المنصة → (موجّه خطوة بخطوة) أو (يدوي) → حفظ،
   والحساب يظهر في عدّاد المنصات. لو المنصة محتاجة توكن نشر، بنفتح نفس نافذة
   بيانات المنصة بتاعة صفحة النشر، أو بنكتب الحقول بإيدينا في الوضع اليدوي. */
(function () {
  const api = window.api;

  const PLATFORMS = [
    { key: "youtube", name: "يوتيوب", color: "#FF0000", letters: "YT", login: "https://accounts.google.com/ServiceLogin?service=youtube", publisher: "youtube" },
    { key: "facebook", name: "فيسبوك (صفحة)", color: "#1877F2", letters: "FB", login: "https://www.facebook.com/login", publisher: "facebook" },
    { key: "instagram", name: "إنستجرام", color: "#D6249F", letters: "IG", login: "https://www.instagram.com/accounts/login/", publisher: "instagram" },
    { key: "tiktok", name: "تيك توك", color: "#16161F", letters: "TT", login: "https://www.tiktok.com/login", publisher: "tiktok" },
    { key: "telegram", name: "تيليجرام", color: "#229ED9", letters: "TG", login: "https://web.telegram.org/", publisher: "telegram" },
    { key: "threads", name: "ثريدز", color: "#222222", letters: "TH", login: "https://www.threads.net/login", publisher: "threads" },
    { key: "x", name: "إكس", color: "#000000", letters: "X", login: "https://x.com/i/flow/login", publisher: "x" },
    { key: "discord", name: "ديسكورد", color: "#5865F2", letters: "DI", login: "https://discord.com/login", publisher: "discord" },
    { key: "bluesky", name: "Bluesky", color: "#1185FE", letters: "BS", login: "https://bsky.app/", publisher: "bluesky" },
    { key: "mastodon", name: "Mastodon", color: "#6364FF", letters: "MA", login: "https://mastodon.social/auth/sign_in", publisher: "mastodon" },
    { key: "reddit", name: "ريديت", color: "#FF4500", letters: "RE", login: "https://www.reddit.com/login/", publisher: "reddit" },
    { key: "linkedin", name: "لينكد إن", color: "#0A66C2", letters: "LI", login: "https://www.linkedin.com/login", publisher: "" },
  ];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    let box = host.querySelector(".gallery-toast");
    if (!box) {
      box = el("div", "gallery-toast");
      host.insertBefore(box, host.firstChild);
    }
    box.className = "gallery-toast" + (bad ? " bad" : "");
    box.textContent = message;
    clearTimeout(box._timer);
    box._timer = setTimeout(() => box.remove(), 4500);
  }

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

  window.SCNewAccount = function (host, done) {
    host = host || document.body;
    const overlay = el("div", "share-overlay");
    const box = el("div", "share-box creds-box");
    let mode = "guided";

    function close() { overlay.remove(); }

    function head(title) {
      const bar = el("div", "share-head");
      bar.appendChild(el("strong", "", title));
      const x = el("button", "mini", "✕");
      x.addEventListener("click", close);
      bar.appendChild(x);
      return bar;
    }

    function stepPick() {
      box.innerHTML = "";
      box.appendChild(head("ربط حساب جديد"));

      const modes = el("div", "home-actions");
      const guided = el("button", (mode === "guided" ? "primary" : "ghost") + " small", "ربط موجّه خطوة بخطوة");
      const manual = el("button", (mode === "manual" ? "primary" : "ghost") + " small", "ربط يدوي");
      guided.addEventListener("click", () => { mode = "guided"; stepPick(); });
      manual.addEventListener("click", () => { mode = "manual"; stepPick(); });
      modes.appendChild(guided);
      modes.appendChild(manual);
      box.appendChild(modes);

      box.appendChild(el("p", "hint", mode === "guided"
        ? "الموجّه: بيفتح صفحة المنصة جوّه التطبيق، إنت بتسجّل دخولك، والتطبيق بيحفظ الحساب وبيانات النشر."
        : "اليدوي: بتكتب اسم الحساب واليوزر واللينك بنفسك، ولو المنصة محتاجة توكن أو معرّف بتكتبهم هنا. التطبيق بيتحقق ويحفظ."));

      const grid = el("div", "acct-grid");
      for (const platform of PLATFORMS) {
        const tile = el("button", "acct-tile");
        const badge = el("span", "social-badge", platform.letters);
        badge.style.background = platform.color;
        badge.style.borderColor = platform.color;
        tile.appendChild(badge);
        tile.appendChild(el("strong", "", platform.name));
        tile.addEventListener("click", () => stepForm(platform));
        grid.appendChild(tile);
      }
      box.appendChild(grid);
    }

    function stepForm(platform) {
      box.innerHTML = "";
      box.appendChild(head((mode === "manual" ? "ربط يدوي — " : "ربط حساب — ") + platform.name));

      if (mode === "guided") {
        box.appendChild(el("p", "hint", "سجّل دخولك بنفسك في صفحة المنصة، وبعدها اكتب اسم الحساب واحفظ. "
          + "مفيش أي تسجيل دخول بالنيابة عنك."));
        const actions = el("div", "home-actions");
        const openPage = el("button", "ghost small", "افتح صفحة " + platform.name);
        openPage.addEventListener("click", () => {
          window.SCOpenUrl && window.SCOpenUrl(platform.login);
          toast(host, "اتفتحت صفحة " + platform.name + " جوّه التطبيق — سجّل دخولك وارجع");
        });
        actions.appendChild(openPage);
        if (platform.publisher) {
          const creds = el("button", "ghost small", "بيانات النشر (توكن/معرّف)");
          creds.addEventListener("click", async () => {
            const ok = window.SCPublisherCreds ? await window.SCPublisherCreds(platform.publisher, host) : false;
            if (!ok) toast(host, "مفيش بيانات نشر معرّفة للمنصة دي", true);
          });
          actions.appendChild(creds);
        }
        box.appendChild(actions);
      } else {
        box.appendChild(el("p", "hint", "كل حقل مطلوب مكتوب جنبه. لو المنصة مش محتاجة توكن، سيبه فاضي."));
      }

      const handleField = field("اسم الحساب أو اليوزر (زي @my_channel)", "@اسم_الحساب");
      box.appendChild(handleField.wrap);
      const nameField = field("اسم يظهر لك في التطبيق (اختياري)", "مثلاً: قناة الأعمال");
      box.appendChild(nameField.wrap);
      const urlField = field("لينك الحساب أو الصفحة (اختياري)", "https://…");
      if (mode === "manual") box.appendChild(urlField.wrap);

      /* الربط بجوجل: OAuth Desktop (loopback) — بيخدم يوتيوب دلوقتي، وجاهز لدرايف/جيميل بعدين. */
      if (platform.key === "youtube") {
        const gWrap = el("div", "creds-extra");
        gWrap.appendChild(el("strong", "", "الربط بجوجل (بيجيب القناة لوحده)"));
        gWrap.appendChild(el("p", "hint", "محتاج Client ID و Client secret من Google Cloud Console، "
          + "نوع OAuth client = Desktop app، ومع تفعيل YouTube Data API v3. "
          + "جوجل بتسمح بالمسار ده لتطبيقات سطح المكتب من غير دومين."));
        const openConsole = el("button", "ghost small", "افتح Google Cloud Console");
        openConsole.addEventListener("click", () => {
          window.SCOpenUrl && window.SCOpenUrl("https://console.cloud.google.com/apis/credentials");
          toast(host, "اتفتحت صفحة بيانات الاعتماد جوّه التطبيق — اعمل OAuth client نوع Desktop");
        });
        gWrap.appendChild(openConsole);

        const cid = field("Client ID", "…apps.googleusercontent.com");
        const csecret = field("Client secret", "GOCSPX-…", true);
        gWrap.appendChild(cid.wrap);
        gWrap.appendChild(csecret.wrap);

        const gActions = el("div", "home-actions");
        const saveClient = el("button", "ghost small", "احفظ بيانات العميل");
        const startLink = el("button", "primary small", "افتح صفحة موافقة جوجل");
        const finishLink = el("button", "ghost small", "خلصت الموافقة");
        gActions.appendChild(saveClient);
        gActions.appendChild(startLink);
        gActions.appendChild(finishLink);
        gWrap.appendChild(gActions);
        const gState = el("p", "hint", "");
        gWrap.appendChild(gState);

        saveClient.addEventListener("click", async () => {
          const id = (cid.input.value || "").trim();
          const secret = (csecret.input.value || "").trim();
          if (!id || !secret) { gState.textContent = "اكتب Client ID و Client secret الاتنين"; return; }
          const saved = await api.sidecarCall("/google/client", "POST", { id, secret });
          gState.textContent = saved && saved.ok ? "اتحفظت بيانات العميل (مشفّرة على جهازك)" : "مش قادر أحفظ";
        });

        startLink.addEventListener("click", async () => {
          const id = (cid.input.value || "").trim();
          const secret = (csecret.input.value || "").trim();
          if (id && secret) {
            await api.sidecarCall("/google/client", "POST", { id, secret });
          }
          const started = await api.sidecarCall("/google/link/start", "POST", {});
          if (!started || started.ok === false) {
            gState.textContent = (started && started.message) || "مش قادر أبدأ الربط";
            return;
          }
          /* مفيش فتح خارجي: الرابط بيظهر في الشاشة مع زرار نسخ */
          gState.textContent = "صفحة الموافقة على جوجل جاهزة. لو المتصفح الداخلي رفض الدخول: "
            + "افتح الرابط ده في متصفحك بنفسك، وافق، وبعدها ارجع واضغط «خلصت الموافقة».";
          if (!gWrap.querySelector(".google-auth-url")) {
            const linkBox = el("p", "hint ltr google-auth-url", started.authUrl);
            const copyBtn = el("button", "mini", "انسخ رابط الموافقة");
            copyBtn.addEventListener("click", async () => {
              try { await navigator.clipboard.writeText(started.authUrl); copyBtn.textContent = "اتنسخ"; }
              catch (error) { copyBtn.textContent = "مش قادر أنسخ"; }
            });
            gWrap.insertBefore(linkBox, gState);
            gWrap.insertBefore(copyBtn, gState);
          }
        });

        finishLink.addEventListener("click", async () => {
          gState.textContent = "بتأكد من جوجل…";
          const done = await api.sidecarCall("/google/link/finish", "POST", {});
          if (!done || done.ok === false) {
            gState.textContent = (done && done.message) || "الربط مكملش";
            return;
          }
          close();
          toast(host, "اتربطت قناة «" + (done.channel || "يوتيوب") + "» بجوجل — هتلاقيها في عدّاد المنصات");
          if (typeof done === "function") done();
        });

        box.insertBefore(gWrap, box.querySelector(".home-actions"));
      }

      const publisherFields = {};
      const extra = el("div", "creds-extra");
      box.appendChild(extra);

      if (mode === "manual" && platform.publisher) {
        extra.appendChild(el("p", "hint", "بجيب حقول النشر للمنصة…"));
        api.sidecarCall("/publishers", "GET").then((data) => {
          extra.innerHTML = "";
          const item = ((data && data.items) || []).find((row) => row.key === platform.publisher);
          if (!item) return;
          extra.appendChild(el("span", "muted small", "حقول النشر (" + item.name + ") — اختيارية لو مش هتنشر بالـAPI:"));
          for (const spec of item.fields || []) {
            const f = field(spec.label + (spec.secret ? " (سرّي)" : ""), spec.label, spec.secret);
            publisherFields[spec.name] = f.input;
            extra.appendChild(f.wrap);
          }
        }).catch(() => {
          extra.innerHTML = "";
        });
      }

      const foot = el("div", "home-actions");
      const back = el("button", "ghost small", "رجوع");
      back.addEventListener("click", stepPick);
      const save = el("button", "primary small", "تحقق واحفظ");
      save.addEventListener("click", async () => {
        const handle = (handleField.input.value || "").trim();
        const name = (nameField.input.value || "").trim();
        const url = (urlField.input.value || "").trim();

        if (!handle && !name) {
          toast(host, "اكتب اسم الحساب أو اليوزر الأول", true);
          handleField.input.focus();
          return;
        }
        if (url && !/^https?:\/\//i.test(url)) {
          toast(host, "اللينك لازم يبدأ بـ https://", true);
          return;
        }

        const values = {};
        let filled = 0;
        for (const [key, input] of Object.entries(publisherFields)) {
          const value = (input.value || "").trim();
          if (value) { values[key] = value; filled += 1; }
        }
        if (filled && filled < Object.keys(publisherFields).length) {
          const missing = Object.entries(publisherFields)
            .filter(([, input]) => !(input.value || "").trim())
            .map(([key]) => key);
          toast(host, "بيانات النشر ناقصة: " + missing.join("، ") + " — كمّلها أو سيبها كلها فاضية", true);
          return;
        }

        save.disabled = true;
        if (filled) {
          const creds = await api.sidecarCall("/publishers/creds", "POST", { key: platform.publisher, values });
          if (!creds || creds.ok === false) {
            save.disabled = false;
            toast(host, (creds && creds.message) || "مش قادر أحفظ بيانات النشر", true);
            return;
          }
        }
        const result = await api.sidecarCall("/accounts/add", "POST", {
          platform: platform.key, handle, name: name || handle, url,
        });
        save.disabled = false;
        if (!result || result.ok === false) {
          toast(host, (result && result.message) || "مش قادر أحفظ الحساب", true);
          return;
        }
        close();
        toast(host, "اتربط " + platform.name + (filled ? " مع بيانات النشر" : "") + " — هتلاقيه في عدّاد المنصات");
        if (typeof done === "function") done();
      });
      foot.appendChild(save);
      foot.appendChild(back);
      box.appendChild(foot);
    }

    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) close();
    });
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    stepPick();
  };
})();
