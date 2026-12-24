/* بنشات النشر: مسودات + إضافات المنصات (نفس منطق النشر في البايثون القديم). */
(function () {
  const api = window.api;
  let currentId = "";
  let publishers = [];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    let node = host.querySelector(".toast");
    if (!node) { node = el("div", "toast"); host.prepend(node); }
    node.textContent = message;
    node.className = "toast" + (bad ? " bad" : "");
    clearTimeout(node._timer);
    node._timer = setTimeout(() => node.remove(), 6000);
  }

  /* نافذة بيانات المنصة: الحقول + (لفيسبوك) مساعد بيجيب رمز الصفحة ومعرّفها
     من Graph API برمز مستخدم واحد، والخطوات مكتوبة جوّه التطبيق. */
  function credsDialog(host, item) {
    const overlay = el("div", "share-overlay");
    const box = el("div", "share-box creds-box");

    const head = el("div", "share-head");
    head.appendChild(el("strong", "", "بيانات " + item.name));
    const close = el("button", "mini", "✕");
    head.appendChild(close);
    box.appendChild(head);
    const isFacebook = item.key === "facebook";
    if (item.help && !isFacebook) box.appendChild(el("p", "hint", item.help));
    let pageSelect = null;
    let userTokenInput = null;

    if (isFacebook) {
      const steps = el("ol", "guide-steps-list");
      for (const text of [
        "اضغط «افتح Graph API Explorer» — هيتفتح جوّه التطبيق، وسجّل دخولك بنفسك.",
        "من فوق اختار تطبيقك، وفي Permissions ضيف pages_show_list و pages_manage_posts، وبعدها Generate Access Token ووافق.",
        "انسخ الرمز اللي ظهر، وارجع هنا والصقه في الخانة تحت.",
        "اضغط «هات صفحاتي» → اختار الصفحة → التطبيق هيحفظ رمز الصفحة ومعرّفها لوحده.",
      ]) steps.appendChild(el("li", "", text));
      box.appendChild(steps);

      const openExplorer = el("button", "ghost small", "افتح Graph API Explorer");
      openExplorer.addEventListener("click", () => {
        window.SCOpenUrl && window.SCOpenUrl("https://developers.facebook.com/tools/explorer/");
      });
      box.appendChild(openExplorer);

      userTokenInput = el("input");
      userTokenInput.className = "field";
      userTokenInput.placeholder = "الصق رمز المستخدم (User Access Token) هنا";
      box.appendChild(userTokenInput);

      const fetchRow = el("div", "add-row");
      const fetchPages = el("button", "primary small", "هات صفحاتي");
      const fetchState = el("span", "hint", "");
      fetchRow.appendChild(fetchPages);
      fetchRow.appendChild(fetchState);
      box.appendChild(fetchRow);

      pageSelect = el("select");
      pageSelect.className = "field";
      pageSelect.hidden = true;
      box.appendChild(pageSelect);

      fetchPages.addEventListener("click", async () => {
        const token = (userTokenInput.value || "").trim();
        if (!token) { fetchState.textContent = "الصق الرمز الأول"; return; }
        fetchPages.disabled = true;
        fetchState.textContent = "بجيب الصفحات…";
        const result = await api.sidecarCall("/publish/facebook/pages", "POST", { userToken: token });
        fetchPages.disabled = false;
        if (!result.ok) {
          fetchState.textContent = result.message || "مش قادر أجيب الصفحات";
          pageSelect.hidden = true;
          return;
        }
        pageSelect.innerHTML = "";
        for (const page of result.pages) {
          const option = el("option", "", page.name + " · " + page.id);
          option.value = page.id;
          option.dataset.token = page.token || "";
          pageSelect.appendChild(option);
        }
        pageSelect.hidden = false;
        fetchState.textContent = result.pages.length + " صفحة — اختار واحدة";
      });
    }

    const inputs = {};
    for (const field of item.fields) {
      const wrap = el("label", "creds-field");
      wrap.appendChild(el("span", "muted small", field.label));
      const input = el("input");
      input.className = "field";
      if (field.secret) input.type = "password";
      input.placeholder = field.label;
      wrap.appendChild(input);
      inputs[field.name] = input;
      box.appendChild(wrap);
    }

    const actions = el("div", "home-actions");
    const save = el("button", "primary small", "حفظ على الجهاز");
    save.addEventListener("click", async () => {
      const values = {};
      for (const [name, input] of Object.entries(inputs)) values[name] = (input.value || "").trim();
      if (isFacebook && pageSelect && !pageSelect.hidden && pageSelect.value) {
        const chosen = pageSelect.options[pageSelect.selectedIndex];
        values.page = pageSelect.value;
        if (chosen && chosen.dataset.token) values.token = chosen.dataset.token;
      }
      save.disabled = true;
      const data = await api.sidecarCall("/publishers/creds", "POST", { key: item.key, values });
      save.disabled = false;
      if (data.ok) {
        overlay.remove();
        toast(host, "اتحفظت بيانات " + item.name + " على جهازك");
        render(host);
      } else {
        toast(host, data.message || "فشل الحفظ", true);
      }
    });
    const cancel = el("button", "ghost small", "إلغاء");
    cancel.addEventListener("click", () => overlay.remove());
    const clear = el("button", "mini danger", "امسح المحفوظ");
    clear.addEventListener("click", async () => {
      if (!confirm("هيتمسح كل اللي محفوظ للمنصة دي على جهازك. أكمّل؟")) return;
      const values = {};
      for (const name of Object.keys(inputs)) values[name] = "";
      if (pageSelect) values.page = "";
      await api.sidecarCall("/publishers/creds", "POST", { key: item.key, values });
      overlay.remove();
      toast(host, "اتمسحت بيانات " + item.name);
      render(host);
    });
    actions.appendChild(save);
    actions.appendChild(cancel);
    actions.appendChild(clear);
    box.appendChild(actions);

    close.addEventListener("click", () => overlay.remove());
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) overlay.remove();
    });
    overlay.appendChild(box);
    document.body.appendChild(overlay);
  }

  async function render(host) {
    host.innerHTML = "";
    const posts = await api.sidecarCall("/posts", "GET");
    const pub = await api.sidecarCall("/publishers", "GET");
    publishers = pub.items || [];

    const layout = el("div", "publish-layout");
    const side = el("aside", "publish-side");
    const newBtn = el("button", "primary small", "+ منشور جديد");
    newBtn.addEventListener("click", () => {
      currentId = "";
      titleInput.value = "";
      textInput.value = "";
      platformSelect.value = "";
      statusLine.textContent = "منشور جديد (مسودة)";
    });
    side.appendChild(newBtn);
    const list = el("div", "chat-list");
    for (const post of posts.items || []) {
      const row = el("div", "chat-item" + (post.id === currentId ? " active" : ""));
      const name = el("span", "", post.title || post.text.slice(0, 30));
      const badge = el("span", "muted", post.status);
      row.appendChild(name);
      row.appendChild(badge);
      row.addEventListener("click", () => {
        currentId = post.id;
        titleInput.value = post.title || "";
        textInput.value = post.text || "";
        platformSelect.value = post.platform || "";
        statusLine.textContent = post.status + (post.createdAt ? " · " + post.createdAt : "");
        list.querySelectorAll(".chat-item").forEach((node) => node.classList.remove("active"));
        row.classList.add("active");
      });
      list.appendChild(row);
    }
    if (!(posts.items || []).length) list.appendChild(el("p", "empty", "مفيش مسودات لسه"));
    side.appendChild(list);
    layout.appendChild(side);

    const main = el("div", "publish-main");
    const share = window.SCShare || null;
    const statusLine = el("p", "hint", share ? "مشاركة مخرج من الاستوديو — اختار المنصة وانشر"
      : "منشور جديد (مسودة)");
    if (share) {
      const chip = el("div", "share-media");
      chip.appendChild(el("span", "chip small", "الميديا: " + String(share.media).split(/[\\/]/).pop()));
      main.appendChild(chip);
    }
    const titleInput = el("input");
    titleInput.placeholder = "العنوان";
    titleInput.className = "field";
    const platformSelect = el("select");
    platformSelect.className = "field";
    const none = el("option", "", "بدون منصة");
    none.value = "";
    platformSelect.appendChild(none);
    for (const item of publishers) {
      const option = el("option", "", item.name);
      option.value = item.key;
      platformSelect.appendChild(option);
    }
    const textInput = el("textarea");
    textInput.rows = 6;
    textInput.placeholder = "النص أو فكرة الفيديو…";
    textInput.className = "field";
    if (share) textInput.value = share.prompt || share.label || "";

    const actions = el("div", "add-row");
    const saveBtn = el("button", "primary", "حفظ المسودة");
    saveBtn.addEventListener("click", async () => {
      const data = await api.sidecarCall("/posts/save", "POST", {
        id: currentId, title: titleInput.value, text: textInput.value, platform: platformSelect.value,
      });
      if (data.ok) { currentId = data.id; toast(host, "اتحفظت المسودة"); render(host); }
      else toast(host, data.message || "مش عارف أحفظ", true);
    });
    const delBtn = el("button", "mini danger", "حذف");
    delBtn.addEventListener("click", async () => {
      if (!currentId) { toast(host, "اختار مسودة الأول", true); return; }
      if (!confirm("تحذف المسودة دي؟")) return;
      await api.sidecarCall("/posts/delete", "POST", { id: currentId });
      currentId = "";
      render(host);
    });
    actions.appendChild(saveBtn);
    actions.appendChild(delBtn);

    const publishRow = el("div", "add-row");
    const publisherSelect = el("select");
    publisherSelect.className = "field";
    for (const item of publishers) {
      const option = el("option", "",
        item.name + (item.kind === "api" ? (item.configured ? " · جاهز" : " · محتاج بيانات") : " · تفتح صفحة النشر"));
      option.value = item.key;
      publisherSelect.appendChild(option);
    }
    const publishBtn = el("button", "primary", "انشر");
    const configBtn = el("button", "mini", "بيانات المنصة");
    const helpLine = el("p", "hint", "");

    function refreshHelp() {
      const item = publishers.find((row) => row.key === publisherSelect.value);
      if (!item) { helpLine.textContent = ""; return; }
      helpLine.textContent = item.help + (item.missing.length ? " · ناقص: " + item.missing.join("، ") : "");
    }
    publisherSelect.addEventListener("change", refreshHelp);

    configBtn.addEventListener("click", async () => {
      const item = publishers.find((row) => row.key === publisherSelect.value);
      if (!item) { toast(host, "اختار منصة الأول", true); return; }
      if (!item.fields.length) { toast(host, "المنصة دي مش محتاجة بيانات — بتفتح صفحة النشر", false); return; }
      credsDialog(host, item);
    });

    publishBtn.addEventListener("click", async () => {
      if (!currentId) {
        const saved = await api.sidecarCall("/posts/save", "POST", {
          title: titleInput.value, text: textInput.value, platform: platformSelect.value,
        });
        if (!saved.ok) { toast(host, saved.message || "اكتب النص الأول", true); return; }
        currentId = saved.id;
      }
      publishBtn.disabled = true;
      const data = await api.sidecarCall("/publish", "POST", {
        postId: currentId, publisher: publisherSelect.value,
        text: textInput.value, media: share ? share.media : "",
      });
      publishBtn.disabled = false;
      if (data.ok) window.SCShare = null;
      if (data.ok && data.share) {
        toast(host, data.message || "اتفتحت صفحة النشر");
        await api.openInBrowser(data.share);
        window.SCSections && window.SCSections.content && document.querySelector('#nav button[data-id="browser"]')?.click();
      } else if (data.ok) {
        toast(host, data.message || "اتنشر");
        render(host);
      } else {
        toast(host, data.message || "فشل النشر", true);
      }
    });

    publishRow.appendChild(publisherSelect);
    publishRow.appendChild(configBtn);
    publishRow.appendChild(publishBtn);

    main.appendChild(statusLine);
    main.appendChild(titleInput);
    main.appendChild(platformSelect);
    main.appendChild(textInput);
    main.appendChild(actions);
    main.appendChild(publishRow);
    main.appendChild(helpLine);
    layout.appendChild(main);
    host.appendChild(layout);
    if (share && share.publisher) publisherSelect.value = share.publisher;
    refreshHelp();
  }

  /* فتح نافذة بيانات منصة نشر من أي مكان في التطبيق (زي «ربط حساب جديد»). */
  window.SCPublisherCreds = async function (key, host) {
    let items = publishers;
    if (!items || !items.length) {
      try {
        const data = await api.sidecarCall("/publishers", "GET");
        items = (data && data.items) || [];
      } catch (error) {
        items = [];
      }
    }
    const item = items.find((row) => row.key === key);
    if (!item) return false;
    credsDialog(host || document.body, item);
    return true;
  };

  window.SCSections = window.SCSections || {};
  window.SCSections.publish = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل بنشات النشر: " + error.message));
    });
  };
})();
