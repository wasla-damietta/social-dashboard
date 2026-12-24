/* المكتبة: ملفات الميديا المحفوظة على الجهاز — عرض، فتح، فتح المجلد، حذف. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function bytes(size) {
    if (!size) return "0";
    if (size > 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " ميجا";
    if (size > 1024) return Math.round(size / 1024) + " كيلو";
    return size + " بايت";
  }

  async function render(host) {
    host.innerHTML = "";
    const data = await api.sidecarCall("/content", "GET");

    const bar = el("div", "add-row");
    const openFolder = el("button", "ghost", "افتح مجلد المكتبة");
    openFolder.addEventListener("click", async () => {
      const settings = await api.sidecarCall("/settings", "GET");
      window.SCOpenFolder(settings.dataDir + "/media");
    });
    bar.appendChild(openFolder);
    bar.appendChild(el("span", "hint", (data.count || 0) + " عنصر في المكتبة"));
    host.appendChild(bar);

    if (!(data.items || []).length) {
      const empty = el("div", "empty-state");
      empty.appendChild(el("span", "ico", "▣"));
      empty.appendChild(el("strong", "", "المكتبة فاضية"));
      empty.appendChild(el("p", "", "أي صورة أو فيديو تولّده من الاستوديو بيتحفظ هنا تلقائيًا."));
      const go = el("button", "ghost", "روح للاستوديو");
      go.addEventListener("click", () => document.querySelector('#nav button[data-id="studio"]')?.click());
      empty.appendChild(go);
      host.appendChild(empty);
      return;
    }

    const grid = el("div", "media-grid");
    for (const item of data.items) {
      const card = el("div", "media-card");
      card.appendChild(el("strong", "", item.title));
      card.appendChild(el("span", "muted", item.kind + " · " + bytes(item.size) + " · " + (item.createdAt || "")));
      if (!item.exists) card.appendChild(el("span", "warn", "الملف مش موجود على الجهاز"));
      const actions = el("div", "add-row");
      const open = el("button", "mini", "افتح");
      open.addEventListener("click", () => window.SCOpenFile(item.path));
      const del = el("button", "mini danger", "احذف من المكتبة");
      del.addEventListener("click", async () => {
        if (!confirm("تحذف العنصر من المكتبة؟ (الملف نفسه مش بيتحذف)")) return;
        await api.sidecarCall("/content/delete", "POST", { id: item.id });
        render(host);
      });
      actions.appendChild(open);
      actions.appendChild(del);
      card.appendChild(actions);
      grid.appendChild(card);
    }
    host.appendChild(grid);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.library = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل المكتبة: " + error.message));
    });
  };
})();
