/* الأدوات: كتالوج أدوات الذكاء الاصطناعي (133 أداة في 11 مجموعة) + حالة مزوّد الذكاء. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function openUrl(url) {
    if (window.SCOpenUrl) window.SCOpenUrl(url);
  }

  function badgeClass(badge) {
    if (!badge) return "chip";
    if (badge.indexOf("مجاني +") === 0) return "chip warn";
    if (badge === "مجاني") return "chip ok";
    return "chip";
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/tools", "GET");

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "✦"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "الأدوات"));
    titles.appendChild(el("span", "muted",
      data.count + " أداة · " + (data.withUrl || 0) + " برابط متحقق · " + (data.noUrl || 0) + " بدون رابط"));
    head.appendChild(titles);
    host.appendChild(head);

    const summary = el("div", "home-status");
    summary.appendChild(el("span", "check", "✓"));
    const text = el("div", "home-status-text");
    text.appendChild(el("strong", "", data.providersReady + " مزوّد جاهز · " + data.providersNeed + " محتاج مفتاح"));
    text.appendChild(el("span", "muted", "المزوّدين هنا هم مزوّدو الذكاء اللي التطبيق بيتكلم معاهم فعلاً"));
    summary.appendChild(text);
    const go = el("button", "ghost", "روح للمزوّدين");
    go.addEventListener("click", () => document.querySelector('#nav button[data-id="providers"]')?.click());
    summary.appendChild(go);
    host.appendChild(summary);

    const search = el("input", "search");
    search.placeholder = "دوّر على أداة…";
    host.appendChild(search);

    const groups = el("div", "tools-groups");
    host.appendChild(groups);

    function draw(query) {
      groups.innerHTML = "";
      const needle = (query || "").trim().toLowerCase();
      let shown = 0;
      for (const group of data.groups || []) {
        const items = (group.items || []).filter((item) =>
          !needle || item.name.toLowerCase().includes(needle) || (item.line || "").toLowerCase().includes(needle));
        if (!items.length) continue;
        shown += items.length;
        const card = el("div", "card");
        const cardHead = el("div", "card-head");
        cardHead.appendChild(el("h3", "", group.title));
        cardHead.appendChild(el("span", "muted small", items.length + " أداة"));
        card.appendChild(cardHead);
        const body = el("div", "card-body");
        for (const item of items) {
          const row = el("div", "tool-row");
          row.appendChild(el("span", "tool-num", String(item.number)));
          const info = el("div", "tool-info");
          info.appendChild(el("strong", "", item.name));
          row.appendChild(info);
          if (item.url) {
            const open = el("button", "link", "افتح");
            open.addEventListener("click", () => openUrl(item.url));
            row.appendChild(open);
          } else {
            row.appendChild(el("span", "chip small warn", "بدون رابط"));
          }
          body.appendChild(row);
        }
        card.appendChild(body);
        groups.appendChild(card);
      }
      if (!shown) groups.appendChild(el("p", "empty", "مفيش أداة بالاسم ده"));
    }

    search.addEventListener("input", () => draw(search.value));
    draw("");
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.tools = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الأدوات: " + error.message));
    });
  };
})();
