/* ربط المنصات: قسم مستقل في القائمة الجانبية، بيعرض نفس دليل الربط اللي في شاشة المزوّدين. */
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
    setTimeout(() => box.remove(), 3600);
  }

  async function render(host) {
    host.innerHTML = "";
    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "⛓"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "ربط المنصات"));
    titles.appendChild(el("span", "muted",
      "كل منصة، طريقة ربطها، الخطوات، اللي بتقدمه، وأي بوابة قبل الاستخدام — والروابط متحققة واحدة واحدة"));
    head.appendChild(titles);
    host.appendChild(head);

    const state = el("p", "hint", "بجيب الدليل…");
    host.appendChild(state);
    let data;
    try {
      data = await api.sidecarCall("/linking-guide", "GET");
    } catch (error) {
      state.textContent = "تعذّر تحميل الدليل: " + error.message;
      return;
    }
    if (!data.ok) { state.textContent = "تعذّر تحميل الدليل"; return; }

    const actions = el("div", "home-actions");
    const exportBtn = el("button", "primary small", "نزّل الدليل ملف");
    exportBtn.addEventListener("click", async () => {
      exportBtn.disabled = true;
      const result = await api.sidecarCall("/linking-guide/export", "POST", {});
      exportBtn.disabled = false;
      if (result.ok) {
        exportBtn.textContent = "اتحفظ: " + String(result.path).split(/[\\/]/).pop();
        toast(host, "الدليل اتحفظ: " + result.path);
      } else {
        toast(host, result.message || "مش قادر أحفظ", true);
      }
    });
    actions.appendChild(exportBtn);
    host.appendChild(actions);

    state.textContent = data.count + " صف · " + Object.entries(data.marks || {})
      .map(([mark, label]) => mark + " " + label).join(" · ");

    const table = el("div", "guide-table");
    const headRow = el("div", "guide-row guide-head");
    for (const label of ["المنصة", "المجموعة", "طريقة الربط", "اللي بتقدمه", "البوابة", "الرابط"]) {
      headRow.appendChild(el("span", "", label));
    }
    table.appendChild(headRow);
    for (const row of data.rows || []) {
      const line = el("div", "guide-row");
      line.appendChild(el("span", "g-name", row.platform));
      line.appendChild(el("span", "muted small", row.group));
      line.appendChild(el("span", "small", row.method));
      line.appendChild(el("span", "small", row.supply));
      line.appendChild(el("span", "small", row.gate));
      const link = el("span", "small");
      if (row.url) {
        const open = el("button", "link", row.urlMark + " " + row.platform);
        open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(row.url));
        link.appendChild(open);
      } else {
        link.appendChild(el("span", "chip small", "بدون رابط"));
      }
      line.appendChild(link);
      table.appendChild(line);
      if ((row.steps || []).length) {
        const steps = el("div", "guide-steps");
        steps.textContent = row.steps.map((step, index) => (index + 1) + ". " + step).join("  ");
        table.appendChild(steps);
      }
    }
    host.appendChild(table);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.linking = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل دليل الربط: " + error.message));
    });
  };
})();
