/* قسم المحتوى والتقارير: أرقام المنصات + مكتبة المحتوى المحفوظ. */
(function () {
  const api = window.api;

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

  function bytes(size) {
    if (!size) return "0";
    if (size > 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " ميجا";
    if (size > 1024) return Math.round(size / 1024) + " كيلو";
    return size + " بايت";
  }

  function toast(host, message, bad) {
    let node = host.querySelector(".toast");
    if (!node) { node = el("div", "toast"); host.prepend(node); }
    node.textContent = message;
    node.className = "toast" + (bad ? " bad" : "");
    clearTimeout(node._timer);
    node._timer = setTimeout(() => node.remove(), 4500);
  }

  async function renderReports(host) {
    const box = el("div", "reports");
    const bar = el("div", "add-row");
    const refresh = el("button", "primary", "حدّث الأرقام من المنصات");
    const state = el("span", "hint", "");
    bar.appendChild(refresh);
    bar.appendChild(state);
    box.appendChild(bar);

    /* تصدير التقرير: CSV لإكسل، وPDF بنفس خط التطبيق */
    const exportRow = el("div", "add-row");
    const exportCsv = el("button", "ghost small", "تصدير CSV");
    const exportPdf = el("button", "ghost small", "تصدير PDF");
    exportRow.appendChild(exportCsv);
    exportRow.appendChild(exportPdf);
    box.appendChild(exportRow);

    let lastData = { rows: [] };

    function csvText(rows) {
      const head = ["المنصة", "الحساب", "متابعين", "بوستات", "مشاهدات", "لايكات", "كومنتات", "دخل", "آخر تحديث"];
      const lines = [head.join(",")];
      for (const row of rows) {
        const cells = [row.platform, row.name, row.followers, row.posts, row.views,
                       row.likes, row.comments, row.income, row.updated];
        lines.push(cells.map((cell) => {
          const text = cell === null || cell === undefined ? "" : String(cell);
          return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
        }).join(","));
      }
      return lines.join("\n");
    }

    function pdfHtml(rows) {
      const head = ["المنصة", "الحساب", "متابعين", "بوستات", "مشاهدات", "لايكات", "دخل", "آخر تحديث"];
      const body = rows.map((row) => "<tr>" + [row.platform, row.name, row.followers, row.posts,
        row.views, row.likes, row.income, row.updated].map((cell) =>
        "<td>" + (cell === null || cell === undefined ? "—" : String(cell)) + "</td>").join("") + "</tr>").join("");
      return "<!doctype html><html dir=rtl><meta charset=utf-8><style>" +
        "body{font-family:'Almarai','Segoe UI',Tahoma,sans-serif;padding:24px;color:#111}" +
        "h1{font-size:20px;margin:0 0 4px}p{color:#555;font-size:12px;margin:0 0 16px}" +
        "table{width:100%;border-collapse:collapse;font-size:12px}" +
        "th,td{border:1px solid #ccc;padding:6px;text-align:right}" +
        "th{background:#f2f4ff}" +
        "</style><h1>تقرير الأرقام — Social Counter</h1><p>" +
        new Date().toLocaleString("ar-EG") + "</p><table><tr>" +
        head.map((h) => "<th>" + h + "</th>").join("") + "</tr>" + body + "</table></html>";
    }

    exportCsv.addEventListener("click", async () => {
      const result = await window.api.exportReport(
        { kind: "csv", name: "تقرير-الأرقام", csv: csvText(lastData.rows || []) });
      toast(host, result.ok ? ("اتصدّر: " + result.path) : (result.message || "التصدير فشل"), !result.ok);
    });
    exportPdf.addEventListener("click", async () => {
      exportPdf.disabled = true;
      const result = await window.api.exportReport(
        { kind: "pdf", name: "تقرير-الأرقام", html: pdfHtml(lastData.rows || []) });
      exportPdf.disabled = false;
      toast(host, result.ok ? ("اتصدّر: " + result.path) : (result.message || "التصدير فشل"), !result.ok);
    });

    /* التحديث الدوري: كل كام ساعة يقرا الأرقام لوحده، والتغيير بيظهر كفقاعة في الشات. */
    const autoBox = el("div", "add-row");
    const autoLabel = el("span", "path-label", "تحديث دوري");
    const autoToggle = el("button", "ghost small", "…");
    const autoHours = el("input");
    autoHours.type = "number";
    autoHours.min = "1";
    autoHours.max = "168";
    autoHours.style.maxWidth = "80px";
    const autoInfo = el("span", "hint small", "");
    autoBox.appendChild(autoLabel);
    autoBox.appendChild(autoToggle);
    autoBox.appendChild(el("span", "hint small", "كل"));
    autoBox.appendChild(autoHours);
    autoBox.appendChild(el("span", "hint small", "ساعة"));
    autoBox.appendChild(autoInfo);
    box.appendChild(autoBox);

    async function paintAuto() {
      const status = await api.sidecarCall("/reports/auto", "GET");
      if (!status || !status.ok) { autoBox.hidden = true; return; }
      autoToggle.textContent = status.enabled ? "شغال — أوقفه" : "متوقف — شغّله";
      autoHours.value = String(Math.round(status.hours || 6));
      autoInfo.textContent = status.lastRun
        ? "آخر قراءة " + status.lastRun + " · الجاية " + status.nextRun
        : "لسه ما اشتغلش";
    }
    autoToggle.addEventListener("click", async () => {
      const status = await api.sidecarCall("/reports/auto", "GET");
      await api.sidecarCall("/reports/auto", "POST",
        { enabled: !(status && status.enabled), hours: Number(autoHours.value) || 6 });
      paintAuto();
    });
    autoHours.addEventListener("change", async () => {
      await api.sidecarCall("/reports/auto", "POST", { hours: Number(autoHours.value) || 6 });
      paintAuto();
    });
    paintAuto();
    const totalsRow = el("div", "totals");
    const table = el("div", "table");
    box.appendChild(totalsRow);
    box.appendChild(table);
    host.appendChild(box);

    function paint(data) {
      lastData = data || { rows: [] };
      totalsRow.innerHTML = "";
      for (const metric of data.metrics || []) {
        const cell = el("div", "total-card");
        cell.appendChild(el("span", "total-label", metric.label));
        cell.appendChild(el("strong", "", num((data.totals || {})[metric.key])));
        totalsRow.appendChild(cell);
      }
      table.innerHTML = "";
      if (!(data.rows || []).length) {
        table.appendChild(el("p", "empty", "مفيش حسابات متضافة. ضيف حساب من قسم المزوّدين/الحسابات الأول."));
        return;
      }
      const head = el("div", "table-row head");
      for (const label of ["المنصة", "الحساب", "المتابعين", "المنشورات", "المشاهدات", "الدخل", "آخر تحديث"]) {
        head.appendChild(el("span", "", label));
      }
      table.appendChild(head);
      for (const row of data.rows) {
        const line = el("div", "table-row");
        line.appendChild(el("span", "platform", row.platform));
        line.appendChild(el("span", "", row.name));
        line.appendChild(el("span", "num", num(row.followers)));
        line.appendChild(el("span", "num", num(row.posts)));
        line.appendChild(el("span", "num", num(row.views)));
        const incomeCell = el("span", "num income");
        const input = el("input");
        input.type = "number";
        input.className = "income-input";
        input.placeholder = "—";
        input.value = row.income === null || row.income === undefined ? "" : row.income;
        input.title = "دخل يدوي";
        input.addEventListener("change", async () => {
          const data = await api.sidecarCall("/reports/income", "POST", { key: row.key, income: input.value });
          if (data.ok) paint(data);
          else toast(host, data.message || "مش عارف أحفظ الدخل", true);
        });
        incomeCell.appendChild(input);
        if (row.incomeManual) incomeCell.appendChild(el("span", "manual-tag", "يدوي"));
        line.appendChild(incomeCell);
        line.appendChild(el("span", "muted", row.updated || "—"));
        /* حالة قراءة الأرقام: شغال / ناقص بيانات / خطأ / مش متاح رسميًا */
        const statusCell = el("span", "read-state");
        const labels = { ok: "شغال", missing: "ناقص بيانات", error: "خطأ",
                         unsupported: "مش متاح", empty: "لسه ما اتقريتش" };
        statusCell.appendChild(el("span", "chip small " + (row.state === "ok" ? "ok" : "warn"),
          labels[row.state] || row.state || "—"));
        if (row.stale) {
          statusCell.appendChild(el("span", "chip small warn", "قديم"));
          statusCell.title = "آخر تحديث قبل " + Math.round(row.ageHours) + " ساعة";
        }
        if (row.reason) statusCell.appendChild(el("span", "hint small", row.reason));
        if (row.state !== "ok" && (row.fields || []).length) {
          const set = el("button", "mini", "حط البيانات");
          set.addEventListener("click", () => openFields(row));
          statusCell.appendChild(set);
        }
        if (row.help) {
          const where = el("button", "mini", "مكان التوكن");
          where.addEventListener("click", () => window.SCOpenUrl(row.help));
          statusCell.appendChild(where);
        }
        line.appendChild(statusCell);
        table.appendChild(line);
      }
    }

    /* نافذة حقول القراءة (توكن/اسم المستخدم) على الحساب نفسه */
    function openFields(row) {
      const overlay = el("div", "share-overlay");
      const box = el("div", "share-box");
      const head = el("div", "share-head");
      head.appendChild(el("strong", "", "بيانات قراءة أرقام " + row.platform));
      const close = el("button", "mini", "✕");
      close.addEventListener("click", () => overlay.remove());
      head.appendChild(close);
      box.appendChild(head);
      if (row.reason) box.appendChild(el("p", "hint", row.reason));
      const inputs = {};
      for (const spec of row.fields || []) {
        box.appendChild(el("span", "muted small", spec.label));
        const input = el("input");
        input.className = "field";
        input.placeholder = spec.label;
        input.type = spec.secret ? "password" : "text";
        inputs[spec.name] = input;
        box.appendChild(input);
      }
      const actions = el("div", "home-actions");
      const save = el("button", "primary small", "احفظ وجرّب القراءة");
      save.addEventListener("click", async () => {
        const fields = {};
        for (const [name, input] of Object.entries(inputs)) {
          if (input.value.trim()) fields[name] = input.value.trim();
        }
        if (!Object.keys(fields).length) { toast(host, "اكتب البيانات الأول", true); return; }
        const saved = await api.sidecarCall("/accounts/fields", "POST", { key: row.key, fields });
        if (!saved.ok) { toast(host, saved.message || "مش قادر أحفظ", true); return; }
        overlay.remove();
        state.textContent = "بقرا من المنصات…";
        const data = await api.sidecarCall("/reports/refresh", "POST", {});
        paint(data);
        const failed = (data.results || []).filter((item) => !item.ok);
        state.textContent = failed.length
          ? "اتحفظت، بس القراءة لسه فاشلة في " + failed.length + " حساب"
          : "اتحفظت والقراءة نجحت";
      });
      const cancel = el("button", "ghost small", "إلغاء");
      cancel.addEventListener("click", () => overlay.remove());
      actions.appendChild(save);
      actions.appendChild(cancel);
      box.appendChild(actions);
      overlay.appendChild(box);
      overlay.addEventListener("click", (event) => { if (event.target === overlay) overlay.remove(); });
      document.body.appendChild(overlay);
    }

    refresh.addEventListener("click", async () => {
      refresh.disabled = true;
      state.textContent = "بقرا من المنصات…";
      try {
        const data = await api.sidecarCall("/reports/refresh", "POST", {});
        paint(data);
        const failed = (data.results || []).filter((item) => !item.ok);
        state.textContent = failed.length
          ? "خلص، وفشل " + failed.length + " حساب: " + failed.map((item) => item.key + " — " + item.message).join(" · ")
          : "خلص التحديث";
        if (failed.length) toast(host, "بعض الحسابات ما اتقرأتش — شوف السطر تحت الجدول", true);
      } catch (error) {
        state.textContent = "فشل التحديث: " + error.message;
      }
      refresh.disabled = false;
    });

    paint(await api.sidecarCall("/reports", "GET"));
  }

  async function renderLibrary(host) {
    const data = await api.sidecarCall("/content", "GET");
    const box = el("div", "library");
    box.appendChild(el("p", "hint", "المحتوى المحفوظ على الجهاز (" + (data.count || 0) + " عنصر)."));
    if (!(data.items || []).length) {
      box.appendChild(el("p", "empty", "مفيش محتوى محفوظ لسه."));
    }
    const preview = el("div", "card studio-preview");
    preview.hidden = true;
    box.appendChild(preview);

    async function showPreview(item) {
      preview.innerHTML = "";
      preview.hidden = false;
      const head = el("div", "card-head");
      head.appendChild(el("h3", "", item.title));
      head.appendChild(el("span", "muted small",
        item.kind + " · " + bytes(item.size) + " · " + (item.createdAt || "")));
      preview.appendChild(head);
      const body = el("div", "card-body");
      const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(item.path), "GET");
      if (!file.ok) {
        body.appendChild(el("p", "hint", file.message || "مش قادر أقرا الملف"));
      } else if (file.kind === "image") {
        const image = el("img", "studio-image");
        image.src = file.dataUrl;
        body.appendChild(image);
      } else if (file.kind === "audio") {
        const player = el("audio");
        player.controls = true;
        player.src = file.dataUrl;
        body.appendChild(player);
      } else if (file.kind === "video") {
        const player = el("video");
        player.controls = true;
        player.style.maxWidth = "100%";
        player.src = file.dataUrl;
        body.appendChild(player);
      } else if (file.body !== undefined) {
        const pre = el("pre", "small", String(file.body).slice(0, 4000));
        body.appendChild(pre);
      }
      const close = el("button", "ghost small", "إخفاء");
      close.addEventListener("click", () => { preview.hidden = true; });
      body.appendChild(close);
      preview.appendChild(body);
      preview.scrollIntoView({ block: "nearest" });
    }

    const grid = el("div", "media-grid");
    for (const item of data.items || []) {
      const card = el("div", "media-card");
      card.appendChild(el("strong", "", item.title));
      card.appendChild(el("span", "muted", item.kind + " · " + bytes(item.size) + " · " + (item.createdAt || "")));
      if (!item.exists) card.appendChild(el("span", "warn", "الملف مش موجود على الجهاز"));
      const actions = el("div", "add-row");
      const open = el("button", "mini", "اعرض");
      open.addEventListener("click", () => { showPreview(item); });
      const external = el("button", "mini", "افتح في المجلد");
      external.addEventListener("click", () => window.SCOpenFile(item.path));
      const del = el("button", "mini danger", "احذف");
      del.addEventListener("click", async () => {
        if (!confirm("تحذف العنصر من المكتبة؟ (الملف نفسه مش بيتحذف من الجهاز)")) return;
        await api.sidecarCall("/content/delete", "POST", { id: item.id });
        host.innerHTML = "";
        renderLibrary(host);
      });
      actions.appendChild(open);
      actions.appendChild(external);
      actions.appendChild(del);
      card.appendChild(actions);
      grid.appendChild(card);
    }
    box.appendChild(grid);
    host.appendChild(box);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.content = function (host) {
    host.innerHTML = "";
    const tabs = el("div", "tabs");
    const reportsTab = el("button", "tab active", "التقارير");
    const contentTab = el("button", "tab", "المحتوى");
    tabs.appendChild(reportsTab);
    tabs.appendChild(contentTab);
    host.appendChild(tabs);
    const body = el("div", "tab-body");
    host.appendChild(body);
    const showReports = () => {
      reportsTab.classList.add("active");
      contentTab.classList.remove("active");
      body.innerHTML = "";
      renderReports(body).catch((error) => { body.innerHTML = ""; body.appendChild(el("p", "empty", error.message)); });
    };
    const showContent = () => {
      contentTab.classList.add("active");
      reportsTab.classList.remove("active");
      body.innerHTML = "";
      renderLibrary(body).catch((error) => { body.innerHTML = ""; body.appendChild(el("p", "empty", error.message)); });
    };
    reportsTab.addEventListener("click", showReports);
    contentTab.addEventListener("click", showContent);
    showReports();
  };
})();
