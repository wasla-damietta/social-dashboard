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
      if (!item) return;
      if (!item.fields.length) { toast(host, "المنصة دي مش محتاجة بيانات — بتفتح صفحة النشر", false); return; }
      const values = {};
      for (const field of item.fields) {
        const answer = window.prompt(field.label, "");
        if (answer === null) return;
        values[field.name] = answer;
      }
      const data = await api.sidecarCall("/publishers/creds", "POST", { key: item.key, values });
      if (data.ok) { toast(host, "اتحفظت بيانات المنصة على جهازك"); render(host); }
      else toast(host, data.message || "فشل الحفظ", true);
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

  window.SCSections = window.SCSections || {};
  window.SCSections.publish = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل بنشات النشر: " + error.message));
    });
  };
})();
