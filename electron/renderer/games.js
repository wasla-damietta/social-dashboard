/* الألعاب والبث: حسابات منصات الألعاب (تويتش/كيك/ستيم/شطرنج…) وأرقامها من نفس محرك التقارير. */
(function () {
  const api = window.api;
  const GAME_PLATFORMS = ["twitch", "kick", "steam", "chess.com", "lichess", "codeforces",
                          "youtube gaming", "facebook gaming"];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function num(value) {
    if (value === null || value === undefined || value === "") return "—";
    return Number(value).toLocaleString("en-US");
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/reports", "GET");
    const rows = (data.rows || []).filter((row) => GAME_PLATFORMS.includes(row.platform));

    if (!rows.length) {
      const empty = el("div", "empty-state");
      empty.appendChild(el("span", "ico", "◈"));
      empty.appendChild(el("strong", "", "مفيش منصات ألعاب مربوطة"));
      empty.appendChild(el("p", "", "اربط حساب تويتش أو كيك أو ستيم أو شطرنج، وأرقام المتابعين هتظهر هنا."));
      const go = el("button", "ghost", "روح للمزوّدين");
      go.addEventListener("click", () => document.querySelector('#nav button[data-id="providers"]')?.click());
      empty.appendChild(go);
      host.appendChild(empty);
      return;
    }

    const totals = el("div", "totals");
    const followers = rows.reduce((sum, row) => sum + (Number(row.followers) || 0), 0);
    const card = el("div", "total-card");
    card.appendChild(el("span", "total-label", "متابعو منصات الألعاب"));
    card.appendChild(el("strong", "", num(followers)));
    totals.appendChild(card);
    const countCard = el("div", "total-card");
    countCard.appendChild(el("span", "total-label", "الحسابات"));
    countCard.appendChild(el("strong", "", num(rows.length)));
    totals.appendChild(countCard);
    host.appendChild(totals);

    const table = el("div", "table");
    const head = el("div", "table-row head");
    for (const label of ["المنصة", "الحساب", "المتابعين", "المشاهدات", "آخر تحديث"]) {
      head.appendChild(el("span", "", label));
    }
    table.appendChild(head);
    for (const row of rows) {
      const line = el("div", "table-row");
      line.appendChild(el("span", "platform", row.platform));
      line.appendChild(el("span", "", row.name));
      line.appendChild(el("span", "num", num(row.followers)));
      line.appendChild(el("span", "num", num(row.views)));
      line.appendChild(el("span", "muted", row.updated || "—"));
      table.appendChild(line);
    }
    host.appendChild(table);
    host.appendChild(el("p", "hint", "الأرقام بتتحدّث من قسم المحتوى والتقارير → «حدّث الأرقام من المنصات». حالة البث المباشر محتاجة مفتاح تويتش/كيك، ومش متاحة دلوقتي."));
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.games = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل الألعاب والبث: " + error.message));
    });
  };
})();
