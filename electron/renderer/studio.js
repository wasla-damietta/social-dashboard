/* استوديو التوليد: صور/فيديو من المحرك، والمخرج بيتحفظ في المكتبة فورًا. */
(function () {
  const api = window.api;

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
    node._timer = setTimeout(() => node.remove(), 8000);
  }

  async function render(host) {
    host.innerHTML = "";
    const caps = await api.sidecarCall("/studio", "GET");

    const card = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "توليد جديد"));
    head.appendChild(el("p", "hint", "اكتب وصف واضح، اختار النوع والمقاس، والمخرج بيتحفظ في المكتبة على طول."));
    card.appendChild(head);
    const body = el("div", "card-body");

    const needsBox = el("p", "warn small");
    const refreshNeeds = () => {
      const names = ((caps.needsKey || {})[kindSelect.value] || []);
      const ready = ((caps[kindSelect.value] || []).length > 0);
      needsBox.textContent = names.length
        ? "⚠️ محتاج مفتاح " + names[0] + " لتوليد بلا حدود — لحد ما تحطه، التوليد بيمشي على المتاح المجاني."
        : (ready ? "" : "⚠️ مفيش مزوّد جاهز للنوع ده — حط مفتاح من «المزوّدين».");
      needsBox.hidden = !needsBox.textContent;
    };
    const kindRow = el("div", "add-row");
    const kindSelect = el("select");
    const imageOption = el("option", "", "صورة");
    imageOption.value = "image";
    const videoOption = el("option", "", "فيديو");
    videoOption.value = "video";
    const audioOption = el("option", "", "صوت (كلام منطوق)");
    audioOption.value = "audio";
    kindSelect.appendChild(imageOption);
    kindSelect.appendChild(videoOption);
    kindSelect.appendChild(audioOption);   /* ظاهر دايمًا: لو مفيش مفتاح البانر بيقول كده */
    kindRow.appendChild(el("span", "path-label", "النوع"));
    kindRow.appendChild(kindSelect);

    const sizeSelect = el("select");
    for (const size of caps.sizes || []) {
      const option = el("option", "", size.label);
      option.value = size.key;
      sizeSelect.appendChild(option);
    }
    kindRow.appendChild(el("span", "path-label", "المقاس"));
    kindRow.appendChild(sizeSelect);
    body.appendChild(kindRow);

    /* المزوّدين المتصلين: نفس المفاتيح المحفوظة في شاشة المزوّدين — والتوليد تلقائي
       لو مفيش اختيار، فمفيش قائمة بتقف في طريق الوصف */
    let pinned = "";
    const strip = el("div", "studio-providers");
    const renderStrip = () => {
      strip.innerHTML = "";
      strip.appendChild(el("span", "path-label", "المزوّدين المتصلين"));
      const autoChip = el("button", "chip user" + (pinned ? "" : " on"), "تلقائي");
      autoChip.addEventListener("click", () => { pinned = ""; renderStrip(); });
      strip.appendChild(autoChip);
      const kind = kindSelect.value;
      for (const row of caps.providers || []) {
        if (!(row[kind] || []).length || !row.ready) continue;
        const chip = el("button", "chip user" + (pinned === row.key ? " on" : ""),
          row.name + (row.connected ? "" : " · مجاني"));
        chip.addEventListener("click", () => { pinned = row.key; renderStrip(); });
        strip.appendChild(chip);
      }
      const add = el("button", "link", "أضف مزوّد");
      add.addEventListener("click", () => document.querySelector('#nav button[data-id="providers"]')?.click());
      strip.appendChild(add);
    };
    renderStrip();
    kindSelect.addEventListener("change", () => { pinned = ""; renderStrip(); refreshNeeds(); });
    refreshNeeds();
    body.appendChild(needsBox);
    const testBtn = el("button", "ghost small", "اختبر التوليد (صورة + صوت)");
    testBtn.addEventListener("click", async () => {
      if (!confirm("الاختبار بيولّد صورة صغيرة ومقطع صوت قصير فعليًا — بيستهلك نداء من حصة كل نوع. أكمّل؟")) return;
      testBtn.disabled = true;
      testBtn.textContent = "بختبر…";
      const result = await api.sidecarCall("/studio/test", "POST", {});
      testBtn.disabled = false;
      testBtn.textContent = "اختبر التوليد (صورة + صوت)";
      const lines = [];
      for (const kind of ["image", "audio"]) {
        const item = (result.results || {})[kind] || {};
        lines.push((item.ok ? "✅ " : "❌ ") + (kind === "image" ? "صورة" : "صوت") + ": " +
          (item.ok ? (item.provider + " · " + item.model + " · " + item.bytes + " بايت")
                   : (item.message || "فشل")));
      }
      alert(lines.join("\n"));
    });
    body.appendChild(testBtn);
    body.appendChild(strip);

    const prompt = el("textarea");
    prompt.className = "field";
    prompt.rows = 4;
    prompt.placeholder = "مثال: قبة الصخرة وقت الغروب، ألوان دافئة، تصوير واقعي";
    body.appendChild(prompt);

    /* النسختان: عربي وإنجليزي — بيتكتبوا تلقائي من نفس السطر، وكل واحدة قابلة للتعديل */
    const pair = el("div", "prompt-pair");
    const arCard = el("div", "prompt-pane");
    arCard.appendChild(el("div", "prompt-label", "العربية — اللي بتقراها وتعدّلها"));
    const arBox = el("textarea");
    arBox.className = "field prompt-edit";
    arBox.rows = 3;
    arBox.placeholder = "النسخة العربية هتظهر هنا";
    arCard.appendChild(arBox);
    const enCard = el("div", "prompt-pane");
    enCard.appendChild(el("div", "prompt-label", "English — بيتبعت للمزوّدين اللي مش بتفهم عربي"));
    const enBox = el("textarea");
    enBox.className = "field prompt-edit ltr";
    enBox.rows = 3;
    enBox.placeholder = "English version appears here";
    enCard.appendChild(enBox);
    pair.append(arCard, enCard);
    body.appendChild(pair);
    const pairState = el("span", "hint", "");
    body.appendChild(pairState);

    let arValue = "";
    let enValue = "";
    let editingAr = false;
    let timer = null;
    let seq = 0;
    const sync = async (source) => {
      const text = (source === "ar" ? arBox.value : prompt.value).trim();
      if (text.length < 3) { pairState.textContent = ""; return; }
      const mine = ++seq;
      pairState.textContent = "بيكتب النسختين…";
      try {
        const data = await api.sidecarCall("/studio/translate", "POST", { text });
        if (mine !== seq) return;
        if (!data.ok) { pairState.textContent = data.message || "تعذّر تجهيز النسختين"; return; }
        arValue = data.ar || text;
        enValue = data.en || text;
        if (!editingAr) arBox.value = arValue;
        enBox.value = enValue;
        pairState.textContent = data.fallback
          ? "المساعد مش متاح — عدّل النسختين بنفسك"
          : "جاهز: العربية والإنجليزية";
      } catch (error) {
        if (mine === seq) pairState.textContent = "تعذّر تجهيز النسختين: " + error.message;
      }
    };
    prompt.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => sync("input"), 1100);
    });
    arBox.addEventListener("input", () => {
      editingAr = true;
      arValue = arBox.value;
      clearTimeout(timer);
      timer = setTimeout(() => sync("ar"), 1100);
    });
    arBox.addEventListener("blur", () => { editingAr = false; });
    enBox.addEventListener("input", () => { enValue = enBox.value; });

    const actions = el("div", "add-row");
    const go = el("button", "primary", "ولّد");
    const state = el("span", "hint", "");
    actions.appendChild(go);
    actions.appendChild(state);
    body.appendChild(actions);
    card.appendChild(body);
    host.appendChild(card);

    const info = el("div", "card");
    const infoHead = el("div", "card-head");
    infoHead.appendChild(el("h3", "", "الإمكانيات"));
    info.appendChild(infoHead);
    const infoBody = el("div", "card-body");
    infoBody.appendChild(el("p", "", "صور: " + ((caps.image || []).join("، ") || "مفيش")));
    infoBody.appendChild(el("p", "", "فيديو: " + ((caps.video || []).join("، ") || "مفيش")));
    infoBody.appendChild(el("p", "", caps.note || ""));
    info.appendChild(infoBody);
    host.appendChild(info);

    if (caps.last && caps.last.path) {
      await preview(host, Object.assign({ bytes: 0, seconds: 0 }, caps.last));
    }

    go.addEventListener("click", async () => {
      if (!prompt.value.trim()) { toast(host, "اكتب وصف الأول", true); return; }
      go.disabled = true;
      state.textContent = "بولّد… (ممكن ياخد دقيقة)";
      try {
        const data = await api.sidecarCall("/studio/generate", "POST", {
          kind: kindSelect.value, prompt: prompt.value, size: sizeSelect.value,
          provider: pinned, promptAr: arBox.value || arValue, promptEn: enBox.value || enValue,
        });
        if (data.ok) {
          state.textContent = "اتحفظ: " + data.title + " · " + data.provider + " · " + data.model +
            " · " + data.seconds + " ثانية · " + (data.arabicOk ? "اتبعت العربي" : "اتبعت الإنجليزي");
          toast(host, "المخرج اتحفظ في المكتبة");
          await preview(host, data);
        } else {
          state.textContent = "";
          toast(host, "المحرك رفض: " + (data.message || "سبب غير معروف"), true);
        }
      } catch (error) {
        toast(host, "فشل: " + error.message, true);
      }
      go.disabled = false;
    });
  }

  async function preview(host, data) {
    let box = host.querySelector(".studio-preview");
    if (!box) {
      box = el("div", "card studio-preview");
      host.appendChild(box);
    }
    box.innerHTML = "";
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "آخر مخرج"));
    head.appendChild(el("span", "muted small", data.provider + " · " + data.model + " · " + data.bytes + " بايت"));
    box.appendChild(head);
    const body = el("div", "card-body");
    if (data.kind === "audio") {
      const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(data.path), "GET");
      if (file.ok && file.dataUrl) {
        const player = el("audio");
        player.controls = true;
        player.src = file.dataUrl;
        body.appendChild(player);
      } else {
        body.appendChild(el("p", "hint", "الصوت اتحفظ في المكتبة — اسمعه من هناك."));
      }
    } else if (data.kind === "image") {
      const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(data.path), "GET");
      if (file.ok && file.kind === "image") {
        const image = el("img", "studio-image");
        image.src = file.dataUrl;
        body.appendChild(image);
      } else {
        body.appendChild(el("p", "hint", file.message || "مش قادر أعرض الصورة"));
      }
    } else {
      body.appendChild(el("p", "hint", "الفيديو اتحفظ في المكتبة — بيتعرض من هناك جوّه التطبيق."));
    }
    const actions = el("div", "add-row");
    const open = el("button", "ghost small", "افتح في المكتبة");
    open.addEventListener("click", () => document.querySelector('#nav button[data-id="media"]')?.click());
    actions.appendChild(open);
    const share = el("button", "primary small", "شير على منصة");
    share.addEventListener("click", () => window.SCShareTo && window.SCShareTo({
      path: data.path, title: data.title, kind: data.kind, prompt: data.prompt,
    }));
    actions.appendChild(share);
    body.appendChild(actions);
    box.appendChild(body);
    box.scrollIntoView({ block: "center" });
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.studio = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الاستوديو: " + error.message));
    });
  };
})();
