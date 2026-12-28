/* الرئيسية — نفس شاشة الرئيسية في التطبيق القديم (home_classic) بنظام التصميم الجديد:
   شريط المستخدمين، سطر حالة المزوّدين، عنوان «عداد المنصات»، بانر الحالة، دوائر المنصات،
   كروت المؤشرات، تفاصيل المنصات، مساعدك الذكي، إجمالي المنشورات، أداء المنصات، مقارنة المنصات. */
(function () {
  const api = window.api;

  const PLATFORMS = {
    youtube: ["يوتيوب", "#FF0000", "YT"], tiktok: ["تيك توك", "#16161F", "TT"],
    instagram: ["انستجرام", "#D6249F", "IG"], telegram: ["تيليجرام", "#229ED9", "TG"],
    facebook: ["فيسبوك", "#1877F2", "FB"], x: ["إكس", "#000000", "X"],
    threads: ["ثريدز", "#222222", "TH"], twitch: ["تويتش", "#9146FF", "TW"],
    google: ["جوجل", "#0A6CFF", "GO"], github: ["GitHub", "#0A6CFF", "GI"],
  };
  const FALLBACK_COLORS = ["#0A6CFF", "#8B2CF5", "#10A86C", "#E58A00", "#D63A5A", "#0E8FA8"];
  const METRICS = [
    ["views", "إجمالي المشاهدات", "👁", ["#5B12B8", "#8B2CF5"]],
    ["followers", "إجمالي المتابعين", "👥", ["#06348F", "#0A6CFF"]],
    ["likes", "إجمالي الإعجابات", "♥", ["#06603F", "#10A86C"]],
    ["comments", "إجمالي التعليقات", "💬", ["#9A5200", "#E58A00"]],
  ];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function plat(key) {
    const base = (key || "").split("#")[0].toLowerCase();
    if (PLATFORMS[base]) return PLATFORMS[base];
    let sum = 0;
    for (const ch of base) sum += ch.charCodeAt(0);
    return [base, FALLBACK_COLORS[sum % FALLBACK_COLORS.length], base.slice(0, 2).toUpperCase()];
  }

  function num(value) {
    if (value === null || value === undefined || value === "") return "—";
    return Number(value).toLocaleString("en-US");
  }

  function badge(key, size) {
    const [, color, letters] = plat(key);
    const box = el("span", "pbadge", letters);
    box.style.width = size + "px";
    box.style.height = size + "px";
    box.style.background = color;
    box.style.fontSize = Math.round(size * 0.34) + "px";
    return box;
  }

  function dotBadge(key, size, problem) {
    const wrap = el("span", "pbadge-wrap");
    wrap.appendChild(badge(key, size));
    const dot = el("span", "pdot" + (problem ? " bad" : ""), problem ? "!" : "✓");
    wrap.appendChild(dot);
    return wrap;
  }

  function card(title, icon) {
    const box = el("div", "card");
    const head = el("div", "card-head");
    const h = el("h3", "", (icon ? icon + " " : "") + title);
    head.appendChild(h);
    box.appendChild(head);
    const body = el("div", "card-body");
    box.appendChild(body);
    return { box, head, body };
  }

  function grid(items, columns) {
    const wrap = el("div", "home-grid");
    wrap.style.gridTemplateColumns = "repeat(" + columns + ", minmax(0, 1fr))";
    for (const item of items) wrap.appendChild(item);
    return wrap;
  }

  function lastUpdate(rows) {
    let latest = "";
    for (const row of rows) if ((row.updated || "") > latest) latest = row.updated;
    return latest || "—";
  }

  async function render(host) {
    host.innerHTML = "";
    const layout = el("div", "home-layout");
    const body = el("div", "home-body");
    const chat = el("div", "home-chat");
    chat.id = "home-chat-slot";
    layout.appendChild(body);
    layout.appendChild(chat);
    host.appendChild(layout);
    if (window.SCMountChat) window.SCMountChat(chat);

    /* ── شات الرئيسية: بيظهر/يختفي بروبوت عايم ثابت في الركن ──
       الحالة محفوظة، وبنخفي العمود نفسه (مش الشريط) عشان المحتوى ياخد العرض كله. */
    const fab = el("button", "chat-fab", "🤖");
    fab.title = "افتح الشات";
    fab.setAttribute("aria-label", "افتح الشات");
    host.appendChild(fab);
    const hideChat = el("button", "chat-hide", "إخفاء الشات");
    hideChat.title = "إخفاء الشات";
    hideChat.setAttribute("aria-label", "إخفاء الشات");
    /* الزرار جوه هيدر الشات نفسه، مش عايم فوق المحتوى.
       الشات عنصر واحد مشترك بين الشاشات، فبنشيل أي زرار قديم قبل ما نضيف. */
    chat.querySelectorAll(".chat-hide").forEach((node) => node.remove());
    (chat.querySelector(".chat-head") || chat).appendChild(hideChat);

    function setChatHidden(hide) {
      chat.style.display = hide ? "none" : "flex";
      chat.hidden = hide;
      layout.classList.toggle("chat-hidden", hide);
      body.style.flex = hide ? "1 1 100%" : "";
      fab.hidden = !hide;
      localStorage.setItem("homeChatHidden", hide ? "1" : "0");
      if (!hide) {
        const input = chat.querySelector("textarea");
        if (input) setTimeout(() => input.focus(), 120);
      }
    }
    fab.addEventListener("click", () => setChatHidden(false));
    hideChat.addEventListener("click", () => setChatHidden(true));
    setChatHidden(localStorage.getItem("homeChatHidden") === "1");

    const [reports, providers, accounts] = await Promise.all([
      api.sidecarCall("/reports", "GET"),
      api.sidecarCall("/providers", "GET"),
      api.sidecarCall("/accounts", "GET"),
    ]);

    const profiles = accounts.profiles || [{ id: "shared", name: "حساباتي" }];
    const active = accounts.profile || "shared";
    const activeName = (profiles.find((item) => item.id === active) || {}).name || active;
    const mine = new Set((accounts.items || []).map((item) => item.key));
    const rows = (reports.rows || []).filter((row) => mine.has(row.key));
    const history = reports.history || {};
    const linked = rows.map((row) => row.key);

    /* 1. المستخدم المحلي الحالي — البروفايل مربوط به ولا يتبدل من الرئيسية */
    const users = el("div", "user-bar");
    const current = window.SCCurrentUser ? window.SCCurrentUser() : null;
    users.appendChild(el("span", "chip user on",
      current ? (current.displayName || current.username) + " · " + current.role : activeName));
    const manageUsers = el("button", "chip user add", "المستخدمون والإعدادات");
    manageUsers.addEventListener("click", () =>
      document.querySelector('#nav button[data-id="settings"]')?.click());
    users.appendChild(manageUsers);
    body.appendChild(users);

    /* 2. سطر حالة المزوّدين */
    const providerItems = providers.items || [];
    const ready = providerItems.filter((item) => (item.keys || []).length).length;
    const need = Math.max(providerItems.length - ready, 0);
    const statusLine = el("div", "status-line");
    statusLine.appendChild(el("span", "", "✦"));
    statusLine.appendChild(el("span", "ok", ready + " مزوّد جاهز · " + need + " محتاج مفتاح"));
    const testAll = el("button", "link", "اختبر الكل");
    testAll.addEventListener("click", () => document.querySelector('#nav button[data-id="providers"]')?.click());
    statusLine.appendChild(testAll);
    body.appendChild(statusLine);

    /* 3. عنوان الرئيسية + تحديث */
    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "▦"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "عداد المنصات"));
    titles.appendChild(el("span", "muted", active === "shared" ? "حسابي" : activeName));
    head.appendChild(titles);
    const refresh = el("button", "ghost", "تحديث");
    refresh.addEventListener("click", async () => {
      refresh.disabled = true;
      refresh.textContent = "جاري التحديث…";
      try {
        await api.sidecarCall("/reports/refresh", "POST", {});
      } finally {
        render(host);
      }
    });
    head.appendChild(refresh);
    body.appendChild(head);

    /* 4. بانر الحالة */
    const staleCount = rows.filter((row) => row.stale).length;
    const banner = el("div", "home-status");
    banner.appendChild(el("span", "check", "✓"));
    const bannerText = el("div", "home-status-text");
    const summary = !linked.length ? "اربط حسابك الأول من «ربط حساب جديد»"
      : (staleCount ? "الأرقام محتاجة تحديث · " + staleCount + " منصات قديمة"
                     : "الأرقام متزامنة · " + linked.length + " منصات");
    bannerText.appendChild(el("strong", "", summary));
    bannerText.appendChild(el("span", "muted", "آخر تحديث: " + lastUpdate(rows)));
    banner.appendChild(bannerText);
    if (staleCount) {
      const fix = el("button", "link", "حدّث الأرقام");
      fix.addEventListener("click", async () => {
        fix.disabled = true;
        try { await api.sidecarCall("/reports/refresh", "POST", {}); } finally { render(host); }
      });
      banner.appendChild(fix);
    }
    body.appendChild(banner);

    /* ملخص تشغيل Muse: موافقات، ربط، أتمتة، أخطاء */
    try {
      const [tasks, registry, automation, alerts] = await Promise.all([
        api.sidecarCall("/tasks", "GET"),
        api.sidecarCall("/manager/registry", "GET"),
        api.sidecarCall("/automation", "GET"),
        api.sidecarCall("/chat/alerts", "GET"),
      ]);
      const ops = card("حالة Muse والتشغيل", "✦");
      const pending = (tasks.items || []).filter((x) => x.status === "awaiting_approval").length;
      const items = registry.items || [];
      const connected = items.filter((x) => ["connected", "configured", "ready", "free_ready"].includes(x.status)).length;
      const problems = items.filter((x) => ["error", "expired", "permission_denied"].includes(x.status)).length;
      const rules = automation.rulesList || (Array.isArray(automation.rules) ? automation.rules : []);
      const activeRules = rules.filter((x) => x.status === "approved" && x.enabled !== false).length;
      const unknown = (automation.runsList || (Array.isArray(automation.runs) ? automation.runs : [])).filter((x) => x.status === "unknown_outcome").length;
      ops.body.appendChild(el("p", "hint",
        "موافقات مهام منتظرة: " + pending + " · أدوات جاهزة: " + connected + "/" + items.length +
        " · مشاكل ربط: " + problems + " · قواعد أتمتة معتمدة: " + activeRules +
        " · نتائج نشر غير مؤكدة: " + unknown + " · تنبيهات: " + ((alerts.items || []).length)));
      const goHub = el("button", "primary small", "افتح مدير Muse والأتمتة");
      goHub.addEventListener("click", () =>
        document.querySelector('#nav button[data-id="hub"]')?.click());
      ops.body.appendChild(goHub);
      body.appendChild(ops.box);
    } catch (error) { /* الملخص اختياري */ }

    /* 5. دوائر المنصات */
    const circles = el("div", "home-circles");
    for (const row of rows) {
      const circle = dotBadge(row.key, 46, Boolean(row.error));
      circle.title = plat(row.key)[0];
      circle.addEventListener("click", () => document.querySelector('#nav button[data-id="content"]')?.click());
      circles.appendChild(circle);
    }
    const addCircle = el("button", "circle-add", "＋");
    addCircle.title = "ربط حساب جديد";
    addCircle.addEventListener("click", () => window.SCNewAccount(host, () => render(host)));
    circles.appendChild(addCircle);
    const addLink = el("button", "link", "ربط حساب جديد");
    addLink.addEventListener("click", () => window.SCNewAccount(host, () => render(host)));
    circles.appendChild(addLink);
    body.appendChild(circles);

    /* 6. كروت المؤشرات — المشاهدات، المتابعين، الإعجابات، التعليقات */
    const totals = reports.totals || {};
    const cards = [];
    for (const [key, label, icon, colors] of METRICS) {
      const value = totals[key];
      const box = el("div", "metric-card");
      box.style.background = "linear-gradient(135deg, " + colors[0] + ", " + colors[1] + ")";
      box.appendChild(el("span", "metric-ico", icon));
      box.appendChild(el("strong", "metric-value", num(value)));
      box.appendChild(el("span", "metric-label", label));
      let note = "غير متاحة";
      if (key === "comments") {
        const withComments = rows.filter((r) => r.comments !== null && r.comments !== undefined);
        const withoutComments = rows.filter((r) => r.comments === null || r.comments === undefined);
        if (value === null) note = "محتاج توكن أو API";
        else if (withoutComments.length) {
          const names = [...new Set(withoutComments.map((r) => plat(r.key)[0]))];
          note = "جزئي — ناقص " + names.slice(0, 2).join("، ") + (names.length > 2 ? " وغيرها" : "");
        } else note = "من " + withComments.length + " حساب";
      }
      else if (key === "followers" && value !== null) note = "مجموع المتابعين";
      else if (value !== null) note = "من " + [...new Set(rows.map((r) => plat(r.key)[0]))].slice(0, 2).join("، ");
      box.appendChild(el("span", "metric-note", note));
      cards.push(box);
    }
    body.appendChild(grid(cards, 2));

    /* 7. تفاصيل المنصات */
    const detail = card("تفاصيل المنصات", "▦");
    const detailTools = el("div", "card-tools");
    if (linked.length > 6) {
      const toggle = el("button", "link", host.dataset.homeAll === "1" ? "عرض أقل" : "عرض الكل");
      toggle.addEventListener("click", () => {
        host.dataset.homeAll = host.dataset.homeAll === "1" ? "0" : "1";
        render(host);
      });
      detailTools.appendChild(toggle);
    }
    const addBtn = el("button", "circle-add small", "＋");
    addBtn.title = "ربط حساب جديد";
    addBtn.addEventListener("click", () => window.SCNewAccount(host, () => render(host)));
    detailTools.appendChild(addBtn);
    const addText = el("button", "link", "ربط حساب جديد");
    addText.addEventListener("click", () => window.SCNewAccount(host, () => render(host)));
    detailTools.appendChild(addText);
    detail.head.appendChild(detailTools);
    const shown = host.dataset.homeAll === "1" ? rows : rows.slice(0, 6);
    if (!shown.length) detail.body.appendChild(el("p", "empty", "مفيش حسابات مربوطة في البروفايل ده."));
    const detailCards = shown.map((row) => {
      const item = el("div", "detail-card");
      const top = el("div", "detail-top");
      top.appendChild(badge(row.key, 34));
      const who = el("div", "detail-who");
      who.appendChild(el("strong", "", plat(row.key)[0]));
      who.appendChild(el("span", "handle ltr", row.handle ? (row.handle.startsWith("@") ? row.handle : "@" + row.handle) : "—"));
      top.appendChild(who);
      item.appendChild(top);
      item.appendChild(el("span", "muted small", activeName));
      const stats = el("div", "detail-stats");
      for (const [key, label] of [["followers", "متابعين"], ["posts", "منشورات"], ["views", "مشاهدات"], ["likes", "إعجابات"], ["comments", "تعليقات"]]) {
        const cell = el("span", "detail-stat");
        cell.appendChild(el("span", "muted small", label));
        cell.appendChild(el("strong", "", num(row[key])));
        stats.appendChild(cell);
      }
      item.appendChild(stats);
      if (row.error) item.appendChild(el("span", "warn small", "غير مباشر · آخر قراءة معروفة: " + (row.updated || "—")));
      if (row.stale) item.appendChild(el("span", "warn small",
        "قديم · آخر تحديث قبل " + Math.round(row.ageHours) + " ساعة"));
      return item;
    });
    if (detailCards.length) detail.body.appendChild(grid(detailCards, 3));
    body.appendChild(detail.box);

    /* 8. مساعدك الذكي */
    const assistant = card("مساعدك الذكي", "✧");
    assistant.body.appendChild(el("p", "", "اسأل عن أرقامك واحصل على خطة ومنشورات جاهزة."));
    const actions = el("div", "home-actions");
    const ask = el("button", "primary", "اسأل مساعدك");
    ask.addEventListener("click", () => document.querySelector('#nav button[data-id="agents"]')?.click());
    const publish = el("button", "primary", "انشر");
    publish.addEventListener("click", () => document.querySelector('#nav button[data-id="publish"]')?.click());
    const ideas = el("button", "ghost", "أفكار منشورات");
    ideas.addEventListener("click", () => document.querySelector('#nav button[data-id="studio"]')?.click());
    const tools = el("button", "ghost", "أدوات الذكاء");
    tools.addEventListener("click", () => document.querySelector('#nav button[data-id="studio"]')?.click());
    for (const button of [ask, publish, ideas, tools]) actions.appendChild(button);
    assistant.body.appendChild(actions);
    body.appendChild(assistant.box);

    /* 9. غير مباشر: المنصات اللي آخر قراءة فشلت */
    const stale = rows.filter((row) => row.error).map((row) => plat(row.key)[0]);
    if (stale.length) {
      const warn = el("div", "home-warn");
      warn.appendChild(el("span", "", "ⓘ"));
      warn.appendChild(el("span", "", "غير مباشر: " + stale.join(" · ")));
      body.appendChild(warn);
    }

    /* 10. إجمالي المنشورات */
    const posts = totals.posts;
    if (posts !== null && posts !== undefined) {
      const box = el("div", "card home-total");
      box.appendChild(el("span", "", "▤ إجمالي المنشورات"));
      box.appendChild(el("strong", "", num(posts)));
      body.appendChild(box);
    }

    /* 11. أداء المنصات — خط المتابعين آخر 30 يوم */
    const perf = card("أداء المنصات", "▥");
    perf.body.appendChild(el("p", "muted small", "المتابعون لكل منصة، آخر 30 يوم"));
    perf.body.appendChild(lineChart(history, linked));
    body.appendChild(perf.box);

    /* 12. مقارنة المنصات */
    const compare = card("مقارنة المنصات", "▥");
    const values = rows.filter((row) => typeof row.followers === "number")
      .sort((a, b) => b.followers - a.followers).slice(0, 5);
    if (!values.length) {
      compare.body.appendChild(el("p", "empty", "لا توجد أرقام للمقارنة بعد"));
    } else {
      const top = Math.max(values[0].followers, 1);
      const bars = el("div", "compare");
      for (const row of values) {
        const col = el("div", "compare-col");
        col.appendChild(el("span", "small", num(row.followers)));
        const bar = el("div", "compare-bar");
        bar.style.height = Math.max(8, Math.round(110 * row.followers / top)) + "px";
        bar.style.background = plat(row.key)[1];
        col.appendChild(bar);
        col.appendChild(el("span", "muted small", plat(row.key)[0]));
        bars.appendChild(col);
      }
      compare.body.appendChild(bars);
    }
    const full = el("button", "ghost", "التقرير الكامل");
    full.addEventListener("click", () => document.querySelector('#nav button[data-id="content"]')?.click());
    compare.body.appendChild(full);
    body.appendChild(compare.box);
  }

  function lineChart(history, keys) {
    const since = new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10);
    const days = Object.keys(history || {}).filter((day) => day >= since).sort();
    if (days.length < 2) {
      return el("div", "chart-empty", "يظهر الرسم بعد تسجيل أرقام يومين مختلفين");
    }
    const width = 900, height = 180, pad = 28;
    const start = Date.parse(days[0]);
    let max = 0;
    for (const day of days) for (const key of keys) {
      const value = (history[day] || {})[key];
      if (typeof value === "number" && value > max) max = value;
    }
    if (!max) return el("div", "chart-empty", "لا توجد أرقام متابعة مسجلة للمنصات دي");
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "line-chart");
    const spanDays = Math.max(1, (Date.parse(days[days.length - 1]) - start) / 86400000);
    const legend = el("div", "legend");
    for (const key of keys) {
      const points = [];
      for (const day of days) {
        const value = (history[day] || {})[key];
        if (typeof value !== "number") continue;
        const x = pad + ((Date.parse(day) - start) / 86400000) / spanDays * (width - pad * 2);
        const y = height - pad - (value / max) * (height - pad * 2);
        points.push(x.toFixed(1) + "," + y.toFixed(1));
      }
      if (!points.length) continue;
      const color = plat(key)[1];
      const line = document.createElementNS(svgNS, "polyline");
      line.setAttribute("points", points.join(" "));
      line.setAttribute("fill", "none");
      line.setAttribute("stroke", color);
      line.setAttribute("stroke-width", "3");
      line.setAttribute("stroke-linejoin", "round");
      svg.appendChild(line);
      for (const point of points) {
        const [cx, cy] = point.split(",");
        const circle = document.createElementNS(svgNS, "circle");
        circle.setAttribute("cx", cx);
        circle.setAttribute("cy", cy);
        circle.setAttribute("r", "3");
        circle.setAttribute("fill", color);
        svg.appendChild(circle);
      }
      const item = el("span", "legend-item");
      const swatch = el("span", "swatch");
      swatch.style.background = color;
      item.appendChild(swatch);
      item.appendChild(el("span", "small", plat(key)[0]));
      legend.appendChild(item);
    }
    const wrap = el("div", "chart-wrap");
    wrap.appendChild(svg);
    const axis = el("div", "chart-axis");
    axis.appendChild(el("span", "small muted", days[0].slice(5)));
    axis.appendChild(el("span", "small muted", days[days.length - 1].slice(5)));
    wrap.appendChild(axis);
    wrap.appendChild(legend);
    return wrap;
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.home = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      body.appendChild(el("p", "empty", "تعذّر تحميل الرئيسية: " + error.message));
    });
  };
})();
