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

    const kindRow = el("div", "add-row");
    const kindSelect = el("select");
    const imageOption = el("option", "", "صورة");
    imageOption.value = "image";
    const videoOption = el("option", "", "فيديو");
    videoOption.value = "video";
    kindSelect.appendChild(imageOption);
    kindSelect.appendChild(videoOption);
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

    const providerSelect = el("select");
    const auto = el("option", "", "تلقائي");
    auto.value = "";
    providerSelect.appendChild(auto);
    const fillProviders = (kind) => {
      while (providerSelect.options.length > 1) providerSelect.remove(1);
      for (const name of caps[kind] || []) {
        const option = el("option", "", name);
        option.value = name;
        providerSelect.appendChild(option);
      }
    };
    fillProviders("image");
    kindSelect.addEventListener("change", () => fillProviders(kindSelect.value));
    kindRow.appendChild(el("span", "path-label", "المزوّد"));
    kindRow.appendChild(providerSelect);

    const prompt = el("textarea");
    prompt.className = "field";
    prompt.rows = 4;
    prompt.placeholder = "مثال: قبة الصخرة وقت الغروب، ألوان دافئة، تصوير واقعي";
    body.appendChild(prompt);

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

    go.addEventListener("click", async () => {
      if (!prompt.value.trim()) { toast(host, "اكتب وصف الأول", true); return; }
      go.disabled = true;
      state.textContent = "بولّد… (ممكن ياخد دقيقة)";
      try {
        const data = await api.sidecarCall("/studio/generate", "POST", {
          kind: kindSelect.value, prompt: prompt.value, size: sizeSelect.value,
          provider: providerSelect.value,
        });
        if (data.ok) {
          state.textContent = "اتحفظ: " + data.title + " · " + data.provider + " · " + data.seconds + " ثانية";
          toast(host, "المخرج اتحفظ في المكتبة");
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

  window.SCSections = window.SCSections || {};
  window.SCSections.studio = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الاستوديو: " + error.message));
    });
  };
})();
