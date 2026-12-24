/* نافذة إدخال جوّه التطبيق — بديل window.prompt اللي Electron مش بيدعمه
   (بترمي استثناء، فكل زرار كان بيستخدمها كان بيقف). */
(function () {
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  window.SCAsk = function (title, options) {
    const opts = options || {};
    return new Promise((resolve) => {
      const overlay = el("div", "share-overlay");
      const box = el("div", "share-box ask-box");

      const head = el("div", "share-head");
      head.appendChild(el("strong", "", title));
      const close = el("button", "mini", "✕");
      head.appendChild(close);
      box.appendChild(head);

      if (opts.hint) box.appendChild(el("p", "hint", opts.hint));

      let input;
      if (opts.multiline) {
        input = el("textarea");
        input.rows = 4;
      } else {
        input = el("input");
        if (opts.secret) input.type = "password";
      }
      input.className = "field";
      if (opts.placeholder) input.placeholder = opts.placeholder;
      if (opts.value) input.value = opts.value;
      box.appendChild(input);

      const actions = el("div", "home-actions");
      const ok = el("button", "primary small", opts.okLabel || "موافق");
      const cancel = el("button", "ghost small", "إلغاء");
      actions.appendChild(ok);
      actions.appendChild(cancel);
      box.appendChild(actions);

      function done(value) {
        overlay.remove();
        resolve(value);
      }

      ok.addEventListener("click", () => done((input.value || "").trim()));
      cancel.addEventListener("click", () => done(null));
      close.addEventListener("click", () => done(null));
      overlay.addEventListener("click", (event) => {
        if (event.target === overlay) done(null);
      });
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !opts.multiline) done((input.value || "").trim());
        if (event.key === "Escape") done(null);
      });

      overlay.appendChild(box);
      document.body.appendChild(overlay);
      setTimeout(() => input.focus(), 30);
    });
  };
})();
