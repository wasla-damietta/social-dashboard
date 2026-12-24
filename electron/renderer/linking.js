/* ربط المنصات: كروت منصات السوشيال بس — اسم، نوع المحتوى، حالة الربط، وزرار ربط.
   دليل الربط التفصيلي بقى زرار جوه الصفحة مش الصفحة نفسها. */
(function () {
  const api = window.api;

  /* المنصات الاجتماعية: العالمية الأول بترتيب الاستخدام، وبعدها الإقليمية،
     وأي منصة سوشيال تانية بتقع في مجموعة «منصات تانية» عشان مفيش حاجة تختفي. */
  const GLOBAL = [
    ["facebook", "فيسبوك", ["نص", "صور", "فيديو", "بث مباشر", "قنوات ومجموعات"]],
    ["instagram", "إنستجرام", ["صور", "فيديو قصير"]],
    ["tiktok", "تيك توك", ["فيديو قصير"]],
    ["youtube", "يوتيوب", ["فيديو", "فيديو قصير", "بث مباشر"]],
    ["x", "إكس", ["نص", "صور", "فيديو"]],
    ["threads", "ثريدز", ["نص", "صور", "فيديو"]],
    ["telegram", "تيليجرام", ["نص", "صور", "فيديو", "قنوات ومجموعات"]],
    ["whatsapp", "واتساب", ["نص", "صور", "فيديو", "قنوات ومجموعات"]],
    ["linkedin", "لينكد إن", ["نص", "صور", "فيديو"]],
    ["snapchat", "سناب شات", ["صور", "فيديو قصير"]],
    ["pinterest", "بينترست", ["صور", "فيديو قصير"]],
    ["reddit", "ريديت", ["نص", "صور", "فيديو", "قنوات ومجموعات"]],
    ["discord", "ديسكورد", ["نص", "صور", "فيديو", "قنوات ومجموعات"]],
    ["twitch", "تويتش", ["بث مباشر", "فيديو"]],
  ];

  const REGIONAL = [
    ["weibo", "ويبو", ["نص", "صور", "فيديو قصير"]],
    ["kuaishou", "كوايشو", ["فيديو قصير", "بث مباشر"]],
    ["naver", "نيفر", ["نص", "صور"]],
    ["zalo", "زالو", ["نص", "صور", "قنوات ومجموعات"]],
    ["kakao talk", "كاكاو", ["نص", "صور", "قنوات ومجموعات"]],
    ["line", "لاين", ["نص", "صور", "فيديو قصير"]],
    ["wechat", "وي تشات", ["نص", "صور", "فيديو قصير", "قنوات ومجموعات"]],
    ["vk", "في كيه", ["نص", "صور", "فيديو"]],
    ["lemon8", "ليمون ٨", ["صور", "فيديو قصير"]],
  ];

  const OTHERS = [
    ["bluesky", "Bluesky", ["نص", "صور"]],
    ["mastodon", "Mastodon", ["نص", "صور", "فيديو"]],
    ["tumblr", "Tumblr", ["نص", "صور"]],
    ["bereal", "BeReal", ["صور"]],
    ["clubhouse", "Clubhouse", ["بث مباشر"]],
    ["quora", "Quora", ["نص"]],
    ["truth social", "Truth Social", ["نص", "صور", "فيديو"]],
    ["nextdoor", "Nextdoor", ["نص", "صور"]],
    ["hive", "Hive", ["نص", "صور"]],
    ["lemmy", "Lemmy", ["نص", "صور", "قنوات ومجموعات"]],
    ["douyin", "Douyin", ["فيديو قصير"]],
    ["likee", "Likee", ["فيديو قصير"]],
    ["bigo live", "Bigo Live", ["بث مباشر"]],
    ["periscope", "Periscope", ["بث مباشر"]],
    ["xiaohongshu", "Xiaohongshu", ["صور", "فيديو قصير"]],
    ["whatsapp business", "WhatsApp Business", ["نص", "صور", "قنوات ومجموعات"]],
  ];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    let box = host.querySelector(".link-toast");
    if (!box) {
      box = el("div", "gallery-toast");
      box.classList.add("link-toast");
      host.insertBefore(box, host.firstChild);
    }
    box.className = "gallery-toast link-toast" + (bad ? " bad" : "");
    box.textContent = message;
    clearTimeout(box._timer);
    box._timer = setTimeout(() => box.remove(), 4200);
  }

  function card(host, entry, state) {
    const [key, name, tags] = entry;
    const info = state.get(key) || {};
    const box = el("div", "social-card");

    const top = el("div", "social-top");
    const who = el("div", "social-id");
    /* نفس أيقونة فهرس المنصات: مربع بلون المنصة وحروفها الأولى. */
    const badge = el("span", "social-badge", info.letters || name.slice(0, 2));
    if (info.color) {
      badge.style.background = info.color;
      badge.style.borderColor = info.color;
    }
    who.appendChild(badge);
    who.appendChild(el("strong", "social-name", name));
    top.appendChild(who);
    top.appendChild(el("span", "chip small" + (info.connected ? " ok" : ""),
      info.connected ? "مربوط" : "ربط حساب"));
    box.appendChild(top);

    const chips = el("div", "social-tags");
    for (const tag of tags) chips.appendChild(el("span", "tag", tag));
    box.appendChild(chips);

    if (info.connected && (info.names || []).length) {
      const names = el("span", "muted small");
      names.appendChild(el("span", "ltr", info.names.join(" · ")));
      box.appendChild(names);
    }

    const actions = el("div", "social-actions");
    const connect = el("button", info.connected ? "mini" : "mini primary",
      info.connected ? "افتح المنصة" : "ربط");
    connect.addEventListener("click", async () => {
      if (!info.login) {
        toast(host, "مفيش صفحة دخول معروفة لـ" + name + " — دوّر عليها من المتصفح جوه التطبيق", true);
        return;
      }
      await window.SCOpenUrl(info.login);
      toast(host, "فتحت صفحة " + name + " جوّه التطبيق — سجّل دخولك بنفسك وأنا مش بدخل بحسابك");
    });
    actions.appendChild(connect);
    box.appendChild(actions);
    return box;
  }

  async function guide(host) {
    let data;
    try {
      data = await api.sidecarCall("/linking-guide", "GET");
    } catch (error) {
      host.appendChild(el("p", "empty", "تعذّر تحميل الدليل: " + error.message));
      return;
    }
    if (!data.ok) {
      host.appendChild(el("p", "empty", "تعذّر تحميل الدليل"));
      return;
    }
    const bar = el("div", "home-actions");
    const exportBtn = el("button", "ghost small", "نزّل الدليل ملف");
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
    bar.appendChild(exportBtn);
    bar.appendChild(el("span", "hint", data.count + " صف في الدليل"));
    host.appendChild(bar);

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

  async function render(host) {
    host.innerHTML = "";
    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "⛓"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "ربط المنصات"));
    titles.appendChild(el("span", "muted",
      "منصات السوشيال بس: نوع المحتوى اللي تنفع له وحالة الربط. زرار الربط بيفتح صفحة المنصة جوّه التطبيق."));
    head.appendChild(titles);
    host.appendChild(head);

    /* الأيقونة (لون + حروف) وحالة الربط من فهرس المنصات نفسه — نفس مصدر صفحة المزوّدين. */
    const state = new Map();
    let index = [];
    try {
      const platforms = await api.sidecarCall("/platforms", "GET");
      index = (platforms && platforms.items) || [];
    } catch (error) {
      toast(host, "مش قادر أقرا فهرس المنصات: " + error.message, true);
    }
    for (const row of index) {
      state.set((row.key || "").toLowerCase(), {
        connected: Boolean(row.linked),
        names: row.handles || [],
        color: row.color || "",
        letters: row.letters || "",
        login: row.login || LOGIN[(row.key || "").toLowerCase()] || "",
      });
    }
    for (const [key] of GLOBAL.concat(REGIONAL, OTHERS)) {
      const entry = state.get(key) || { connected: false, names: [] };
      if (!entry.login) entry.login = LOGIN[key] || "";
      state.set(key, entry);
    }

    const socialKeys = GLOBAL.concat(REGIONAL, OTHERS).map((entry) => entry[0]);
    const connected = socialKeys.filter((key) => (state.get(key) || {}).connected).length;
    const total = socialKeys.length;
    const bar = el("div", "home-actions");
    bar.appendChild(el("span", "hint", connected + " مربوط من " + total + " منصة"));
    const toggle = el("button", "ghost small", "دليل الربط الكامل");
    bar.appendChild(toggle);
    host.appendChild(bar);

    const guideHost = el("div", "link-guide");
    guideHost.hidden = true;
    toggle.addEventListener("click", async () => {
      guideHost.hidden = !guideHost.hidden;
      toggle.textContent = guideHost.hidden ? "دليل الربط الكامل" : "إخفاء الدليل";
      if (!guideHost.hidden && !guideHost.dataset.loaded) {
        guideHost.dataset.loaded = "1";
        await guide(guideHost);
      }
    });
    host.appendChild(guideHost);

    const blocks = [["المنصات العالمية", GLOBAL], ["منصات إقليمية", REGIONAL],
      ["منصات تانية", OTHERS]];
    for (const [label, list] of blocks) {
      const section = el("div", "link-group");
      section.appendChild(el("h3", "link-group-title", label));
      const grid = el("div", "social-grid");
      for (const entry of list) grid.appendChild(card(host, entry, state));
      section.appendChild(grid);
      host.appendChild(section);
    }
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.linking = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل صفحة الربط: " + error.message));
    });
  };

  /* صفحات الدخول — من فهرس المنصات (providers/platforms.py) اللي فيه رابط دخول لكل منصة. */
  const LOGIN = {
    youtube: "https://accounts.google.com/ServiceLogin?service=youtube",
    tiktok: "https://www.tiktok.com/login",
    instagram: "https://www.instagram.com/accounts/login/",
    telegram: "https://web.telegram.org/",
    facebook: "https://www.facebook.com/login",
    x: "https://x.com/i/flow/login",
    threads: "https://www.threads.net/login",
    twitch: "https://www.twitch.tv/login",
    snapchat: "https://accounts.snapchat.com/",
    linkedin: "https://www.linkedin.com/login",
    pinterest: "https://www.pinterest.com/login/",
    reddit: "https://www.reddit.com/login/",
    discord: "https://discord.com/login",
    weibo: "https://weibo.com/login.php",
    kuaishou: "https://www.kuaishou.com/",
    naver: "https://nid.naver.com/nidlogin.login",
    zalo: "https://id.zalo.me/account?continue=https%3A%2F%2Fchat.zalo.me%2F",
    "kakao talk": "https://accounts.kakao.com/login",
    line: "https://access.line.me/",
    wechat: "https://web.wechat.com/",
    vk: "https://vk.com/login",
    lemon8: "https://www.lemon8-app.com/",
    bluesky: "https://bsky.app/",
    mastodon: "https://mastodon.social/auth/sign_in",
    tumblr: "https://www.tumblr.com/login",
    bereal: "https://bere.al/",
    clubhouse: "https://www.clubhouse.com/",
    quora: "https://www.quora.com/login",
    "truth social": "https://truthsocial.com/login",
    nextdoor: "https://nextdoor.com/login/",
    hive: "https://hive.social/",
    lemmy: "https://lemmy.world/login",
    douyin: "https://www.douyin.com/",
    likee: "https://likee.video/",
    "bigo live": "https://www.bigo.tv/",
    periscope: "https://www.periscope.tv/",
    xiaohongshu: "https://www.xiaohongshu.com/",
    "whatsapp business": "https://business.whatsapp.com/",
  };
})();
