/* لوحة التحكم: كل رقم من المحرك الحقيقي، وأي رقم مش معروف بيظهر «—». */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function value(input) {
    if (input === null || input === undefined || input === "") return "—";
    return String(input);
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/control", "GET");
    if (!data.ok) { host.appendChild(el("p", "empty", "تعذّر تحميل لوحة التحكم")); return; }

    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "▤"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "لوحة التحكم"));
    titles.appendChild(el("span", "muted", "آخر قراءة: " + value(data.generatedAt)));
    head.appendChild(titles);
    const refresh = el("button", "ghost", "تحديث");
    refresh.addEventListener("click", () => render(host));
    head.appendChild(refresh);
    host.appendChild(head);

    /* المهام */
    const tasks = data.tasks || {};
    const counts = tasks.counts || {};
    const tasksCard = el("div", "card");
    const tasksHead = el("div", "card-head");
    tasksHead.appendChild(el("h3", "", "المهام"));
    tasksHead.appendChild(el("span", "muted small", "من " + value(tasks.total) + " مهمة مسجلة"));
    tasksCard.appendChild(tasksHead);
    const tasksBody = el("div", "card-body");
    const grid = el("div", "control-grid");
    const cells = [
      ["جارية", counts.running || 0],
      ["في الانتظار", counts.queued || 0],
      ["مكتملة", counts.done || 0],
      ["فاشلة", counts.failed || 0],
      ["متوقفة", (counts.stopped || 0) + (counts.interrupted || 0)],
      ["خطوات مكتملة", tasks.stepsDone || 0],
    ];
    for (const [label, count] of cells) {
      const cell = el("div", "control-cell");
      cell.appendChild(el("strong", "", String(count)));
      cell.appendChild(el("span", "muted small", label));
      grid.appendChild(cell);
    }
    tasksBody.appendChild(grid);
    tasksCard.appendChild(tasksBody);
    host.appendChild(tasksCard);

    /* المزوّدين والاستهلاك */
    const providers = data.providers || {};
    const usageCard = el("div", "card");
    const usageHead = el("div", "card-head");
    usageHead.appendChild(el("h3", "", "المزوّدين والاستهلاك"));
    usageCard.appendChild(usageHead);
    const usageBody = el("div", "card-body");
    const rows = [
      ["مزوّدين في الكتالوج", value(providers.total)],
      ["عليهم مفتاح (متصل)", value(providers.connected)],
      ["جاهزين للنداء فعلاً", value(providers.live)],
      ["نداءات المزوّدين المستخدمة", value(tasks.calls)],
      ["التكلفة التقديرية", (data.cost && data.cost.value !== null) ? data.cost.value : "—"],
    ];
    for (const [label, val] of rows) {
      const row = el("div", "home-row");
      row.appendChild(el("span", "name", label));
      row.appendChild(el("span", "tail", val));
      usageBody.appendChild(row);
    }
    if (data.cost && data.cost.note) usageBody.appendChild(el("p", "hint", data.cost.note));
    usageCard.appendChild(usageBody);
    host.appendChild(usageCard);

    /* حالة الخدمات */
    const services = data.services || [];
    const svcCard = el("div", "card");
    const svcHead = el("div", "card-head");
    svcHead.appendChild(el("h3", "", "حالة الخدمات"));
    svcHead.appendChild(el("span", "muted small", services.filter((item) => item.ready).length + " جاهز من " + services.length));
    svcCard.appendChild(svcHead);
    const svcBody = el("div", "card-body");
    const svcList = el("div", "svc-list");
    for (const item of services) {
      const row = el("div", "home-row");
      row.appendChild(el("span", "name", item.name || "—"));
      const state = item.ready ? "جاهز" : (item.connected ? "متصل · مش مدعوم للنداء" : "محتاج مفتاح");
      row.appendChild(el("span", "chip small" + (item.ready ? " ok" : ""), state));
      const last = item.lastTest ? (item.lastTest.ok ? "آخر اختبار: نجح" : "آخر اختبار: فشل") : "آخر اختبار: —";
      row.appendChild(el("span", "tail", last));
      svcList.appendChild(row);
    }
    svcBody.appendChild(svcList);
    svcCard.appendChild(svcBody);
    host.appendChild(svcCard);

    /* السجلات */
    const logs = data.logs || {};
    const logsWrap = el("div", "hub-bottom");
    for (const [title, lines] of [["سجل النشاط", logs.activity || []], ["سجل الأخطاء", logs.errors || []]]) {
      const card = el("div", "card");
      const cardHead = el("div", "card-head");
      cardHead.appendChild(el("h3", "", title));
      card.appendChild(cardHead);
      const body = el("div", "card-body");
      if (!lines.length) body.appendChild(el("p", "empty", "مفيش سطور"));
      for (const line of lines) body.appendChild(el("p", "log-line ltr", line));
      card.appendChild(body);
      logsWrap.appendChild(card);
    }
    host.appendChild(logsWrap);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.control = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل لوحة التحكم: " + error.message));
    });
  };
})();
