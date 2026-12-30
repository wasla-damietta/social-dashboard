/* v0.1.50+ — شريط تحديث تلقائي واضح: فحص عند الفتح وفي الخلفية
   من قناة desktop-stable، إشعار عند توفر/اكتمال التنزيل، وتثبيت
   بضغطة واحدة مع إعادة تشغيل. */
(function () {
  const api = window.api || {};
  let bar = null;
  function ensureBar() {
    if (bar) return bar;
    bar = document.createElement("div");
    bar.className = "sc-update-bar";
    bar.hidden = true;
    document.body.appendChild(bar);
    return bar;
  }
  function show(html, actions) {
    const b = ensureBar();
    b.innerHTML = "";
    const span = document.createElement("span");
    span.innerHTML = html;
    b.appendChild(span);
    for (const [label, fn] of actions || []) {
      const btn = document.createElement("button");
      btn.textContent = label;
      btn.addEventListener("click", fn);
      b.appendChild(btn);
    }
    const close = document.createElement("button");
    close.textContent = "✕";
    close.title = "إخفاء";
    close.addEventListener("click", () => { b.hidden = true; });
    b.appendChild(close);
    b.hidden = false;
  }
  function handle(state) {
    if (!state) return;
    if (state.status === "available") {
      show("⬆️ في تحديث جديد <b>" + (state.version || "") +
           "</b> بيتنزّل في الخلفية من قناة desktop-stable…",
           [["نزّله دلوقتي", () => api.updateDownload && api.updateDownload()]]);
    } else if (state.status === "downloading") {
      show("⬇️ بينزّل التحديث… " + (state.percent || 0) + "%");
    } else if (state.status === "ready") {
      show("✅ التحديث <b>" + (state.version || "") +
           "</b> جاهز. التثبيت هيعيد تشغيل التطبيق وبياناتك محفوظة.",
           [["ثبّت وأعد التشغيل", () => api.updateInstall && api.updateInstall()],
            ["بعدين", () => { ensureBar().hidden = true; }]]);
    } else if (state.status === "available-portable") {
      show("⬆️ في تحديث جديد — النسخة المحمولة بتتحدث يدويًا من صفحة الإصدارات.");
    } else if (state.status === "verified") {
      show("✅ التحديث اكتمل وبياناتك سليمة.");
      setTimeout(() => { ensureBar().hidden = true; }, 6000);
    }
  }
  if (api.onUpdateState) api.onUpdateState(handle);
  if (api.updateStatus) api.updateStatus().then(handle).catch(() => {});
})();
