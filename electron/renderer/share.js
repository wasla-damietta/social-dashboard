/* مشاركة مخرج مولّد: اختيار منصة النشر ثم الانتقال لصفحة النشر بالملف محمّل.
   نفس مسار النشر الموجود (/publishers و/publish) — مفيش مسار جديد. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /* المشاركة المعلّقة: صفحة النشر بتقراها أول ما تفتح. */
  window.SCShare = null;

  async function pick(item) {
    let publishers = [];
    try {
      const data = await api.sidecarCall("/publishers", "GET");
      publishers = (data && data.items) || [];
    } catch (error) {
      publishers = [];
    }

    const overlay = el("div", "share-overlay");
    const box = el("div", "share-box");
    const head = el("div", "share-head");
    head.appendChild(el("strong", "", "شارك على منصة"));
    const close = el("button", "mini", "✕");
    close.addEventListener("click", () => overlay.remove());
    head.appendChild(close);
    box.appendChild(head);

    const file = String(item.path || "").split(/[\\/]/).pop();
    box.appendChild(el("span", "muted small", (item.title || file) + " · " + (item.kind === "video" ? "فيديو" : "صورة")));

    if (!publishers.length) {
      box.appendChild(el("p", "empty", "مفيش منصات نشر متاحة — بص على صفحة بنشات النشر"));
    }

    const grid = el("div", "share-grid");
    /* مساعد النشر: بيكتب الوصف تلقائي ويستأذن قبل النشر */
    if (item.kind !== "video") {
      const assistantCard = el("button", "share-option");
      assistantCard.appendChild(el("strong", "", "مساعد النشر"));
      assistantCard.appendChild(el("span", "muted small", "يكتب الوصف تلقائي ويستأذن قبل النشر"));
      assistantCard.addEventListener("click", () => {
        window.SCPublishShare = { media: item.path || "", label: item.title || file || "" };
        overlay.remove();
        document.querySelector('#nav button[data-id="assistantPublish"]')?.click();
      });
      grid.appendChild(assistantCard);
    }
    for (const publisher of publishers) {
      const card = el("button", "share-option");
      card.appendChild(el("strong", "", publisher.name));
      const state = publisher.kind === "api"
        ? (publisher.configured ? "جاهز للنشر" : "محتاج بيانات")
        : "تفتح صفحة النشر";
      card.appendChild(el("span", "muted small", state));
      card.addEventListener("click", () => {
        window.SCShare = {
          media: item.path || "",
          label: item.title || file || "",
          prompt: item.prompt || "",
          publisher: publisher.key,
        };
        overlay.remove();
        document.querySelector('#nav button[data-id="publish"]')?.click();
      });
      grid.appendChild(card);
    }
    box.appendChild(grid);

    const cancel = el("button", "ghost small", "إلغاء");
    cancel.addEventListener("click", () => overlay.remove());
    box.appendChild(cancel);
    overlay.appendChild(box);
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) overlay.remove();
    });
    document.body.appendChild(overlay);
  }

  window.SCShareTo = pick;
})();
