/* مساعد النشر: تجهيز منشور (كابشن + صورة + أول كومنت + وقت) → معاينة → نشر/جدولة،
   وشاشة الجدول فيها القادم والمنشور مع إعادة محاولة آمنة. */
(function () {
  const api = window.api;
  let tab = "compose";
  let draft = null;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(host, message, bad) {
    let box = host.querySelector(".gallery-toast");
    if (!box) {
      box = el("div", "gallery-toast");
      host.insertBefore(box, host.firstChild);
    }
    box.className = "gallery-toast" + (bad ? " bad" : "");
    box.textContent = message;
    clearTimeout(box._timer);
    box._timer = setTimeout(() => box.remove(), 5000);
  }

  function whenLabel(row) {
    const every = row.repeat === "daily" ? " · كل يوم" : "";
    if (row.published_at) return "اتنشر " + row.published_at + every;
    if (row.scheduled_at) return "مجدول " + row.scheduled_at + every;
    return (row.created_at || "") + every;
  }

  async function statusBar(host) {
    const status = await api.sidecarCall("/assistant/publish/status", "GET");
    const bar = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "مساعد النشر"));
    head.appendChild(el("p", "hint", "بينشر اللي إنت بتحضّره على صفحتك، بمعاينة وتأكيد قبل أي نشر."));
    bar.appendChild(head);
    const body = el("div", "card-body");
    const line = el("div", "row");
    const state = el("span", "chip small" + (status.ready ? " ok" : " bad"),
      status.ready ? "جاهز · صفحة " + status.page : "ناقص توكن أو معرّف صفحة");
    line.appendChild(state);
    const fix = el("button", "ghost small", "بيانات المنصة");
    fix.addEventListener("click", async () => {
      const ok = window.SCPublisherCreds ? await window.SCPublisherCreds("facebook", host) : false;
      if (!ok) toast(host, "مفيش بيانات منصة معرّفة", true);
    });
    line.appendChild(fix);
    body.appendChild(line);
    if (!status.ready) {
      body.appendChild(el("p", "hint", "من غير توكن الصفحة ومعرّفها مفيش نشر — اضغط «بيانات المنصة» وحطهم."));
    }
    bar.appendChild(body);
    return bar;
  }

  async function composeView(host, rerender) {
    const box = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "منشور جديد"));
    box.appendChild(head);
    const body = el("div", "card-body");

    const wanted = window.SCPublishPlatform || "";
    window.SCPublishPlatform = null;
    if (wanted && wanted !== "facebook") {
      const note = el("p", "hint", "المنصة المختارة: " + wanted
        + " — النشر المدعوم حاليًا على صفحة فيسبوك بس، ولسه محتاج ربط " + wanted + ".");
      body.appendChild(note);
    }
    /* ── اختيار المنصة: بيغيّر الحقول اللي تحته وزرار النشر ── */
    const PLATFORMS = [
      { key: "facebook", name: "فيسبوك" }, { key: "youtube", name: "يوتيوب" },
      { key: "telegram", name: "تليجرام" }, { key: "instagram", name: "إنستجرام" },
      { key: "tiktok", name: "تيك توك" }, { key: "x", name: "إكس" },
    ];
    const platRow = el("div", "add-row");
    platRow.appendChild(el("span", "muted small", "المنصة:"));
    const platSelect = el("select");
    platSelect.className = "field";
    platSelect.style.maxWidth = "220px";
    const platState = el("span", "hint small", "");
    let readiness = {};
    for (const item of PLATFORMS) {
      const option = el("option", "", item.name);
      option.value = item.key;
      platSelect.appendChild(option);
    }
    platRow.appendChild(platSelect);
    platRow.appendChild(platState);
    body.appendChild(platRow);
    try {
      const [accountsData, telegramData] = await Promise.all([
        api.sidecarCall("/accounts", "GET"), api.sidecarCall("/telegram/status", "POST", {}),
      ]);
      const linked = new Set((accountsData.items || []).map((row) => (row.platform || "").toLowerCase()));
      for (const item of PLATFORMS) {
        readiness[item.key] = linked.has(item.key);
      }
      if (telegramData && telegramData.hasToken) readiness.telegram = true;
    } catch (error) { /* بنكمل بالافتراضي */ }

    const caption = el("textarea");
    caption.rows = 4;
    caption.className = "field";
    caption.placeholder = "اكتب الكابشن… (أو اطلب: انشر الصورة دي على صفحتي بالكابشن ده)";
    body.appendChild(caption);

    /* توليد الوصف: اختياري — زرار، وبيشتغل تلقائي لما الصورة تيجي من «شير» */
    let captionSource = "manual";
    const genRow = el("div", "add-row");
    const genBtn = el("button", "ghost small", "اكتب الوصف بالمساعد");
    const genNote = el("span", "hint", "بيستخدم أول مزوّد شغال من «المزوّدين»");
    genRow.appendChild(genBtn);
    genRow.appendChild(genNote);

    const mediaRow = el("div", "add-row");
    const fbRows = [];
    const media = el("select");
    media.className = "field";
    media.appendChild(el("option", "", "بدون صورة (نص فقط)"));
    media.firstChild.value = "";
    try {
      const gallery = await api.sidecarCall("/gallery", "GET");
      for (const item of (gallery.items || [])) {
        if (item.kind !== "image" || !item.valid) continue;
        const option = el("option", "", item.title);
        option.value = item.path;
        media.appendChild(option);
      }
    } catch (error) {
      mediaRow.appendChild(el("span", "hint", "مش قادر أقرا المعرض"));
    }
    mediaRow.appendChild(el("span", "muted small", "الصورة:"));
    mediaRow.appendChild(media);
    body.appendChild(mediaRow);
    body.appendChild(genRow);  /* التوليد بعد اختيار الصورة */

    async function generateCaption() {
      genBtn.disabled = true;
      genBtn.textContent = "بيكتب…";
      genNote.className = "hint";
      genNote.textContent = "بيكتب وصف مناسب للصورة…";
      let result = null;
      try {
        result = await api.sidecarCall("/assistant/publish/caption", "POST",
          { media: media.value, hint: caption.value.trim(), platform: "facebook" });
      } catch (error) {
        result = { ok: false, message: String(error) };
      }
      genBtn.disabled = false;
      genBtn.textContent = "اكتب تاني";
      if (!result || result.ok === false) {
        genNote.className = "warn small";
        genNote.textContent = "مفيش مزوّد شغال (" + ((result && result.message) || "مش معروف")
          + ") — اكتب الوصف بنفسك، الوضع اليدوي شغال عادي.";
        return;
      }
      caption.value = result.caption || "";
      captionSource = "ai";
      genNote.className = "hint";
      genNote.textContent = "اتكتب بواسطة " + (result.provider || "المزوّد")
        + " — عدّله قبل النشر، أو اضغط «اكتب تاني».";
    }
    genBtn.addEventListener("click", generateCaption);

    const comment = el("input");
    comment.className = "field";
    comment.placeholder = "أول كومنت بعد النشر (اختياري)";
    body.appendChild(comment);

    const whenRow = el("div", "add-row");
    whenRow.appendChild(el("span", "muted small", "وقت النشر:"));
    const when = el("input");
    when.type = "datetime-local";
    when.className = "field";
    whenRow.appendChild(when);
    whenRow.appendChild(el("span", "hint", "سيبه فاضي للنشر الفوري · أقل من ١٠ دقايق = جدولة محلية، أكتر = جدولة عند ميتا"));
    body.appendChild(whenRow);

    const actions = el("div", "home-actions");
    const preview = el("button", "primary small", "معاينة");
    const gateNote = el("span", "hint small", "");
    actions.appendChild(preview);
    actions.appendChild(gateNote);
    body.appendChild(actions);

    function applyPlatform() {
      const key = platSelect.value;
      const ready = readiness[key] !== false && (key === "facebook" || readiness[key]);
      const label = (PLATFORMS.find((row) => row.key === key) || {}).name || key;
      platState.textContent = ready ? "جاهز" : "محتاج ربط";
      platState.className = ready ? "hint small" : "warn small";
      preview.textContent = "انشر على " + label;
      preview.disabled = !ready;
      gateNote.textContent = ready ? "" : "اربطها الأول من «الحسابات والمنصات»";
      ytCard.hidden = key !== "youtube";
      mediaRow.hidden = key !== "facebook" && key !== "instagram";
    }

    const previewBox = el("div", "card-body");
    body.appendChild(previewBox);

    preview.addEventListener("click", async () => {
      previewBox.innerHTML = "";
      const whenValue = when.value ? String(Math.floor(new Date(when.value).getTime() / 1000)) : "";
      const payload = { caption: caption.value, media: media.value, firstComment: comment.value,
                        when: whenValue, captionSource };
      const result = await api.sidecarCall("/assistant/publish/preview", "POST", payload);
      draft = payload;
      const card = el("div", "card");
      const cardHead = el("div", "card-head");
      cardHead.appendChild(el("h3", "", "معاينة قبل النشر"));
      card.appendChild(cardHead);
      const inner = el("div", "card-body");
      inner.appendChild(el("span", "chip small", result.mode));
      inner.appendChild(el("p", "small", "الصفحة: " + (result.page || "—")));
      if (result.media) {
        const file = String(result.media).split(/[\\/]/).pop();
        inner.appendChild(el("p", "small", "الصورة: " + file));
      }
      inner.appendChild(el("p", "small", "الكابشن: " + (result.caption || "—")));
      if (result.firstComment) inner.appendChild(el("p", "small", "أول كومنت: " + result.firstComment));
      for (const problem of result.problems || []) {
        inner.appendChild(el("p", "warn small", "• " + problem));
      }
      const buttons = el("div", "home-actions");
      const now = el("button", "primary small", result.delay > 0 ? "جدول المنشور" : "انشر الآن");
      const cancel = el("button", "ghost small", "إلغاء");
      cancel.addEventListener("click", () => { previewBox.innerHTML = ""; });
      now.addEventListener("click", async () => {
        if (!result.ok) { toast(host, (result.problems || []).join(" · ") || "في مشكلة", true); return; }
        if (!confirm(result.delay > 0
          ? "هيتم جدولة المنشور على الصفحة. أكمّل؟"
          : "هيتم النشر على الصفحة فعليًا. أكمّل؟")) return;
        now.disabled = true;
        const created = await api.sidecarCall("/assistant/publish/create", "POST", payload);
        if (!created.ok) { now.disabled = false; toast(host, created.message || "مش قادر أحفظ المنشور", true); return; }
        if (created.item.status === "scheduled" && (result.delay || 0) < 600) {
          toast(host, "اتحفظ في الجدول — هينشر محليًا في ميعاده");
          rerender();
          return;
        }
        const done = await api.sidecarCall("/assistant/publish/go", "POST",
          { id: created.item.id, confirm: true });
        now.disabled = false;
        if (!done.ok) {
          toast(host, done.message || "النشر فشل", true);
          rerender();
          return;
        }
        toast(host, done.item.permalink ? "اتنشر: " + done.item.permalink : "اتنشر على الصفحة");
        rerender();
      });
      buttons.appendChild(now);
      buttons.appendChild(cancel);
      inner.appendChild(buttons);
      card.appendChild(inner);
      previewBox.appendChild(card);
    });

    /* ── يوتيوب: رفع فيديو Unlisted من التطبيق ── */
    const ytCard = el("div", "card");
    const ytHead = el("div", "card-head");
    ytHead.appendChild(el("h3", "", "يوتيوب — رفع Unlisted"));
    ytCard.appendChild(ytHead);
    const ytBody = el("div", "card-body");
    const ytVideo = el("select");
    ytVideo.className = "field";
    ytVideo.appendChild(el("option", "", "اختار فيديو من المعرض"));
    ytVideo.firstChild.value = "";
    try {
      const gallery = await api.sidecarCall("/gallery", "GET");
      for (const item of (gallery.items || [])) {
        if (item.kind !== "video" || !item.valid) continue;
        const option = el("option", "", item.title);
        option.value = item.path;
        ytVideo.appendChild(option);
      }
    } catch (error) { /* المعرض مش متاح */ }
    ytBody.appendChild(ytVideo);
    const ytTitle = el("input");
    ytTitle.className = "field";
    ytTitle.placeholder = "عنوان الفيديو على يوتيوب";
    ytBody.appendChild(ytTitle);
    const ytRow = el("div", "add-row");
    const ytLink = el("button", "ghost small", "اربط يوتيوب للرفع");
    const ytDone = el("button", "ghost small", "خلصت الموافقة");
    const ytGo = el("button", "primary small", "ارفع على يوتيوب (Unlisted)");
    ytRow.appendChild(ytLink); ytRow.appendChild(ytDone); ytRow.appendChild(ytGo);
    ytBody.appendChild(ytRow);
    const ytState = el("p", "hint", "");
    ytBody.appendChild(ytState);
    ytCard.appendChild(ytBody);
    body.appendChild(ytCard);
    platSelect.addEventListener("change", applyPlatform);
    applyPlatform();

    ytLink.addEventListener("click", async () => {
      const started = await api.sidecarCall("/youtube/upload/start", "POST", {});
      if (!started || started.ok === false) { ytState.textContent = (started && started.message) || "مش قادر أبدأ"; return; }
      ytState.textContent = "اتفتحت صفحة موافقة جوجل — وافق وبعدها اضغط «خلصت الموافقة»";
      window.SCOpenUrl && window.SCOpenUrl(started.authUrl);
    });
    ytDone.addEventListener("click", async () => {
      ytState.textContent = "بتأكد من جوجل…";
      const done = await api.sidecarCall("/youtube/upload/finish", "POST", {});
      ytState.textContent = done && done.ok ? "يوتيوب مربوط للرفع ✓" : ((done && done.message) || "الموافقة مكملتش");
    });
    ytGo.addEventListener("click", async () => {
      if (!ytVideo.value) { ytState.textContent = "اختار فيديو الأول"; return; }
      ytGo.disabled = true;
      ytState.textContent = "بنرفع على يوتيوب…";
      const result = await api.sidecarCall("/youtube/upload/go", "POST",
        { media: ytVideo.value, title: ytTitle.value || caption.value.slice(0, 80) || "فيديو",
          caption: caption.value, privacy: "unlisted" });
      ytGo.disabled = false;
      if (!result || result.ok === false) {
        ytState.textContent = (result && result.message) || "الرفع فشل";
        return;
      }
      ytState.textContent = "اترفع Unlisted ✓ " + (result.url || "");
    });

    box.appendChild(body);

    /* جاي من «شير لمساعد النشر»؟ نختار الصورة ونكتب الوصف على طول */
    const shared = window.SCPublishShare || null;
    if (shared) {
      window.SCPublishShare = null;
      const match = shared.media
        ? Array.prototype.find.call(media.options, (option) => option.value === shared.media)
        : null;
      if (match) {
        media.value = shared.media;
        generateCaption();
      } else if (shared.media) {
        genNote.className = "warn small";
        genNote.textContent = "الصورة اللي اتشاركت مش موجودة في المعرض — اختارها من القايمة.";
      }
    }
    return box;
  }

  async function scheduleView(host, rerender) {
    const data = await api.sidecarCall("/assistant/publish/history", "GET");
    const box = el("div", "card");
    const head = el("div", "card-head");
    head.appendChild(el("h3", "", "الجدول"));
    head.appendChild(el("p", "hint", "القادم والمنشور، وكل محاولة فاشلة بسببها."));
    box.appendChild(head);
    const body = el("div", "card-body");

    const groups = [["القادم", data.upcoming || []],
                    ["المنشور", data.done || []],
                    ["فشل", (data.items || []).filter((row) => row.status === "failed")]];
    for (const [label, rows] of groups) {
      if (!rows.length) continue;
      body.appendChild(el("strong", "", label + " (" + rows.length + ")"));
      for (const row of rows) {
        const line = el("div", "sched-row");
        const info = el("div", "sched-info");
        info.appendChild(el("span", "small", (row.caption || "بدون كابشن").slice(0, 80)));
        info.appendChild(el("span", "muted small", whenLabel(row) + (row.media ? " · صورة" : " · نص")));
        if (row.last_error) info.appendChild(el("span", "warn small", row.last_error));
        line.appendChild(info);
        const acts = el("div", "add-row");
        if (row.permalink) {
          const open = el("button", "mini", "افتح البوست");
          open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(row.permalink));
          acts.appendChild(open);
        }
        if (row.status === "failed" || (row.status === "scheduled" && !row.post_id)) {
          const retry = el("button", "mini", "إعادة محاولة");
          retry.addEventListener("click", async () => {
            if (!confirm("هيتأكد الأول إن المنشور مش موجود على الصفحة قبل أي محاولة جديدة. أكمّل؟")) return;
            retry.disabled = true;
            const result = await api.sidecarCall("/assistant/publish/retry", "POST", { id: row.id });
            retry.disabled = false;
            toast(host, result.ok
              ? (result.recovered ? result.message : "اتنشر: " + (result.item.permalink || "تم"))
              : (result.message || "المحاولة فشلت"), !result.ok);
            rerender();
          });
          acts.appendChild(retry);
        }
        const drop = el("button", "mini danger", "احذف");
        drop.addEventListener("click", async () => {
          if (!confirm("تشيل المنشور من الجدول؟ (لو منشور على الصفحة مش هيتشال منها)")) return;
          await api.sidecarCall("/assistant/publish/remove", "POST", { id: row.id });
          rerender();
        });
        acts.appendChild(drop);
        line.appendChild(acts);
        body.appendChild(line);
      }
    }
    if (!(data.items || []).length) body.appendChild(el("p", "empty", "مفيش منشورات لسه"));
    box.appendChild(body);
    return box;
  }

  async function render(host) {
    host.innerHTML = "";
    const rerender = () => render(host);

    const bar = el("div", "home-actions");
    const composeTab = el("button", (tab === "compose" ? "primary" : "ghost") + " small", "تجهيز منشور");
    const schedTab = el("button", (tab === "schedule" ? "primary" : "ghost") + " small", "الجدول");
    composeTab.addEventListener("click", () => { tab = "compose"; rerender(); });
    schedTab.addEventListener("click", () => { tab = "schedule"; rerender(); });
    bar.appendChild(composeTab);
    bar.appendChild(schedTab);
    host.appendChild(bar);
    host.appendChild(await statusBar(host));
    host.appendChild(tab === "compose" ? await composeView(host, rerender) : await scheduleView(host, rerender));
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.assistantPublish = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل مساعد النشر: " + error.message));
    });
  };
})();
