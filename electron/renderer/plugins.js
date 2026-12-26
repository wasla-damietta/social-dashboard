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
      cardHead.appendChild(el("h3", "", (item.icon || "◆") + " " + item.name));
      cardHead.appendChild(el("span", "chip small" + (item.configured ? " ok" : ""), item.configured ? "جاهز" : "محتاج بيانات"));
      if (item.mode) cardHead.appendChild(el("span", "chip small", item.mode));
      if (item.state === "wip") cardHead.appendChild(el("span", "chip small warn", "قيد التنفيذ"));
      if (item.custom) cardHead.appendChild(el("span", "chip small", "وصفية"));
      if (!item.enabled) cardHead.appendChild(el("span", "chip small warn", "متوقفة"));
      card.appendChild(cardHead);

      const body = el("div", "card-body");
      const meta = el("div", "row");
      meta.appendChild(el("span", "muted small",
        [item.kind, item.media ? "ميديا" : "نص", item.limit ? "حد " + item.limit : ""].filter(Boolean).join(" · ")));
      body.appendChild(meta);
      if (item.help) body.appendChild(el("p", "small", item.help));
      if (item.permission && item.permission.message) {
        body.appendChild(el("p", item.permission.ok ? "hint small" : "warn small",
          item.permission.ok ? "✅ " + item.permission.message : "⚠️ " + item.permission.message));
      }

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
      /* الربط بيمر باللينك الآمن: الصفحة بتفتح جوه التطبيق، والقيمة بتتخزن مشفّرة
         ومش بتمر في الشات ولا في أي ملف نصي. */
      if ((item.fields || []).length) {
        const secure = el("button", "ghost small", "اربط بلينك آمن");
        secure.addEventListener("click", async () => {
          secure.disabled = true;
          const made = await api.sidecarCall("/secure-link/start", "POST", { platform: item.key });
          secure.disabled = false;
          if (made.ok && made.url) {
            window.SCOpenUrl && window.SCOpenUrl(made.url);
            toast(host, "افتح الصفحة الآمنة واكتب البيانات مرة واحدة");
          } else {
            toast(host, made.message || "مش قادر أفتح اللينك الآمن", true);
          }
        });
        actions.appendChild(secure);
      }
      if (item.canProbe) {
        const probe = el("button", "ghost small", "افحص الصلاحية");
        probe.addEventListener("click", async () => {
          probe.disabled = true;
          const result = await api.sidecarCall("/plugins/check", "POST", { key: item.key });
          probe.disabled = false;
          toast(host, (result.ok ? "✅ " : "⚠️ ") + (result.message || ""), !result.ok);
        });
        actions.appendChild(probe);
      }
      if (item.canRead) {
        const probe = el("button", "ghost small", "افحص واقرا الأرقام");
        probe.addEventListener("click", async () => {
          probe.disabled = true;
          const result = await api.sidecarCall("/plugins/check", "POST", { key: item.key, read: true });
          probe.disabled = false;
          if (!result.ok) { toast(host, result.message || "الفحص فشل", true); return; }
          const data = result.data || {};
          const bits = [];
          for (const row of data.rows || []) bits.push(row.name + " · صرف " + row.spend + " · وصول " + row.reach);
          for (const file of data.files || []) bits.push("ملف: " + file.name);
          for (const event of data.events || []) bits.push("حدث: " + event.title);
          toast(host, bits.length ? bits.slice(0, 4).join(" | ") : (result.message || "تمام"));
        });
        actions.appendChild(probe);
      }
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
    /* كارت تليجرام: ربط + فحص البوت + اختيار القناة + إرسال تجريبي */
    const tgCard = el("div", "card");
    const tgHead = el("div", "card-head");
    tgHead.appendChild(el("h3", "", "✈ تليجرام — ربط وإرسال تجريبي"));
    tgCard.appendChild(tgHead);
    const tgBody = el("div", "card-body");
    const tgState = el("p", "hint small", "");
    const tgChatInput = el("input");
    tgChatInput.placeholder = "@channel أو معرّف القناة";
    const tgChats = el("select");
    tgBody.appendChild(tgState);
    tgBody.appendChild(tgChatInput);
    tgBody.appendChild(tgChats);
    const tgActions = el("div", "home-actions");
    const tgTest = el("button", "ghost small", "افحص البوت");
    const tgChannels = el("button", "ghost small", "هات القنوات");
    const tgSend = el("button", "primary small", "إرسال تجريبي");
    tgActions.appendChild(tgTest);
    tgActions.appendChild(tgChannels);
    tgActions.appendChild(tgSend);
    tgBody.appendChild(tgActions);
    tgCard.appendChild(tgBody);
    host.appendChild(tgCard);

    async function paintTelegram() {
      const status = await api.sidecarCall("/telegram/status", "GET");
      tgState.textContent = status.hasToken
        ? "البوت محفوظ" + (status.chat ? " · القناة: " + status.chat : " · لسه مفيش قناة محددة")
        : "مفيش توكن بوت — اضغط «اربط بلينك آمن» في كارت تليجرام تحت، أو الصق التوكن في الحقل.";
      tgChatInput.value = status.chat || "";
    }
    tgTest.addEventListener("click", async () => {
      tgTest.disabled = true;
      const result = await api.sidecarCall("/telegram/test", "POST", {});
      tgTest.disabled = false;
      toast(host, result.ok ? ("البوت شغال: " + result.bot) : (result.message || "الفحص فشل"), !result.ok);
    });
    tgChannels.addEventListener("click", async () => {
      const result = await api.sidecarCall("/telegram/chats", "POST", {});
      tgChats.innerHTML = "";
      for (const item of result.items || []) {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = item.title;
        tgChats.appendChild(option);
      }
      if (!(result.items || []).length) toast(host, result.message || "مفيش قنوات ظاهرة — ابعت رسالة في القناة الأول", true);
    });
    tgChats.addEventListener("change", () => { tgChatInput.value = tgChats.value; });
    tgSend.addEventListener("click", async () => {
      const chat = (tgChatInput.value || "").trim();
      if (chat) await api.sidecarCall("/telegram/save", "POST", { chat });
      tgSend.disabled = true;
      const result = await api.sidecarCall("/telegram/post", "POST",
        { caption: "اختبار من Social Counter ✅", media: "" });
      tgSend.disabled = false;
      toast(host, result.ok ? ("اتبعت: " + (result.url || "تمام")) : (result.message || "الإرسال فشل"), !result.ok);
      paintTelegram();
    });
    paintTelegram();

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
