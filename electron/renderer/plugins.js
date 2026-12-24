/* البلجينات: إضافات النشر الحقيقية من plugins/ + الإضافة الوصفية (JSON) + تشغيل/إيقاف. */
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
    setTimeout(() => box.remove(), 3500);
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/plugins", "GET");
    const items = data.items || [];

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "⧉"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "البلجينات"));
    titles.appendChild(el("span", "muted",
      items.length + " إضافة · " + data.enabled + " مفعّلة · " + data.configured + " جاهزة للنشر"));
    head.appendChild(titles);
    host.appendChild(head);

    host.appendChild(el("p", "hint",
      "كل إضافة هنا من مجلد plugins/ في المشروع نفسه. الإضافة الوصفية بتتحقق قبل الحفظ ومش بتنفّذ كود."));

    const grid = el("div", "home-grid");
    grid.style.gridTemplateColumns = "repeat(2, minmax(0, 1fr))";
    host.appendChild(grid);

    for (const item of items) {
      const card = el("div", "card plugin-card" + (item.enabled ? "" : " off"));
      const cardHead = el("div", "card-head");
      cardHead.appendChild(el("h3", "", item.name));
      cardHead.appendChild(el("span", "chip small" + (item.configured ? " ok" : ""), item.configured ? "جاهز" : "محتاج بيانات"));
      if (item.custom) cardHead.appendChild(el("span", "chip small", "وصفية"));
      if (!item.enabled) cardHead.appendChild(el("span", "chip small warn", "متوقفة"));
      card.appendChild(cardHead);

      const body = el("div", "card-body");
      const meta = el("div", "row");
      meta.appendChild(el("span", "muted small",
        [item.kind, item.media ? "ميديا" : "نص", item.limit ? "حد " + item.limit : ""].filter(Boolean).join(" · ")));
      body.appendChild(meta);
      if (item.help) body.appendChild(el("p", "small", item.help));

      for (const field of item.fields || []) {
        const row = el("div", "row");
        const input = el("input");
        input.type = field.secret ? "password" : "text";
        input.placeholder = field.label;
        input.value = "";
        row.appendChild(input);
        const saved = !(item.missing || []).includes(field.label);
        row.appendChild(el("span", "chip small" + (saved ? " ok" : ""), saved ? "محفوظ" : "ناقص"));
        body.appendChild(row);
      }

      const actions = el("div", "home-actions");
      const save = el("button", "primary small", "احفظ البيانات");
      save.addEventListener("click", async () => {
        const payload = { key: item.key };
        const inputs = body.querySelectorAll("input");
        let index = 0;
        for (const field of item.fields || []) {
          payload[field.name] = inputs[index] ? inputs[index].value.trim() : "";
          index += 1;
        }
        const result = await api.sidecarCall("/publishers/creds", "POST", payload);
        if (result.ok) { toast(host, "تم الحفظ"); render(host); }
        else toast(host, result.message || "مش قادر أحفظ", true);
      });
      actions.appendChild(save);

      const toggle = el("button", "ghost small", item.enabled ? "وقّفها" : "شغّلها");
      toggle.addEventListener("click", async () => {
        await api.sidecarCall("/plugins/toggle", "POST", { key: item.key, enabled: !item.enabled });
        render(host);
      });
      actions.appendChild(toggle);

      if (item.custom) {
        const remove = el("button", "ghost small danger", "احذف");
        remove.addEventListener("click", async () => {
          await api.sidecarCall("/plugins/delete", "POST", { key: item.key });
          render(host);
        });
        actions.appendChild(remove);
      }
      body.appendChild(actions);
      card.appendChild(body);
      grid.appendChild(card);
    }

    /* إضافة وصفية جديدة */
    const addCard = el("div", "card");
    const addHead = el("div", "card-head");
    addHead.appendChild(el("h3", "", "أضف إضافة وصفية"));
    addCard.appendChild(addHead);
    const addBody = el("div", "card-body");
    addBody.appendChild(el("p", "hint", "ملف JSON بيوصف طلب نشر واحد (https فقط). عدّل القالب وبعدها «أضف»."));
    const area = el("textarea", "spec");
    area.rows = 14;
    area.dir = "ltr";
    area.value = JSON.stringify(data.template || {}, null, 2);
    addBody.appendChild(area);
    const addBtn = el("button", "primary small", "أضف الإضافة");
    addBtn.addEventListener("click", async () => {
      const result = await api.sidecarCall("/plugins/add", "POST", { spec: area.value });
      if (result.ok) { toast(host, "اتضافت: " + (result.key || "")); render(host); }
      else toast(host, result.message || "المواصفة مش مظبوطة", true);
    });
    addBody.appendChild(addBtn);
    addCard.appendChild(addBody);
    host.appendChild(addCard);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.plugins = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل البلجينات: " + error.message));
    });
  };
})();
