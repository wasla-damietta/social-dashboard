/* المدير العام: عقدة في النص، والمزوّدين والمساعدين حواليها بخطوط حقيقية،
   وكل عقدة بتفتح اللوحة الأصلية بتاعتها. مفيش canvas — SVG بيتحسب مع كل رسم. */
(function () {
  const api = window.api;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function stateOf(item) {
    if ((item.keys || []).length) return { cls: "on", text: "مربوط" };
    if (item.auth === "free" || item.badge === "مجاني") return { cls: "free", text: "مجاني" };
    return { cls: "off", text: "محتاج مفتاح" };
  }

  function verticalCurve(x1, y1, x2, y2) {
    const mid = (y1 + y2) / 2;
    return "M " + x1 + " " + y1 + " C " + x1 + " " + mid + ", " + x2 + " " + mid + ", " + x2 + " " + y2;
  }

  function curve(x1, y1, x2, y2) {
    const mid = (x1 + x2) / 2;
    return "M " + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2;
  }

  async function render(host) {
    host.innerHTML = "";
    const head = el("div", "home-head");
    head.appendChild(el("span", "home-ico", "◉"));
    const titles = el("div", "home-titles");
    titles.appendChild(el("strong", "", "المدير العام"));
    titles.appendChild(el("span", "muted", "كل المزوّدين والمساعدين في مكان واحد — اضغط أي عقدة تفتح لوحتها"));
    head.appendChild(titles);
    host.appendChild(head);

    /* مهمة جديدة — الأوركستريتور المحلي */
    const taskCard = el("div", "card task-card");
    const taskHead = el("div", "card-head");
    taskHead.appendChild(el("h3", "", "مهمة جديدة للمدير العام"));
    taskCard.appendChild(taskHead);
    const taskBody = el("div", "card-body");
    taskBody.appendChild(el("p", "hint", "اكتب الأمر، والمدير العام يقسّمه على مساعدين وينفّذ ويجمع النتيجة في ملف واحد في المكتبة."));
    const taskRow = el("div", "row");
    const taskInput = el("input");
    taskInput.placeholder = "مثال: اكتب بحث مختصر عن القهوة المصرية واعمل منه منشور إنستجرام";
    const runBtn = el("button", "primary small", "نفّذ");
    taskRow.append(taskInput, runBtn);
    taskBody.appendChild(taskRow);
    const taskList = el("div", "task-list");
    taskBody.appendChild(taskList);
    taskCard.appendChild(taskBody);
    host.appendChild(taskCard);

    const map = el("div", "hub-map");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "hub-lines");
    map.appendChild(svg);

    const top = el("div", "hub-top");
    const mid = el("div", "hub-mid");
    const left = el("div", "hub-col hub-col-prov");
    const right = el("div", "hub-col hub-col-prov");
    const centre = el("div", "hub-centre");
    const core = el("div", "hub-core");
    core.appendChild(el("strong", "", "المدير العام"));
    core.appendChild(el("span", "small", "المزوّدين والمساعدين"));
    centre.appendChild(core);
    mid.append(left, centre, right);
    map.append(top, mid);

    const nodes = [];
    host.appendChild(map);

    const loading = el("p", "empty", "بجيب المزوّدين والمساعدين…");
    left.appendChild(loading);

    const draw = () => {
      const box = map.getBoundingClientRect();
      if (!box.width) return;
      const cx = box.width / 2;
      const cy = box.height / 2;
      svg.setAttribute("viewBox", "0 0 " + box.width + " " + box.height);
      svg.innerHTML = "";
      const coreBox = core.getBoundingClientRect();
      const coreTop = coreBox.top - box.top;
      const coreBottom = coreBox.bottom - box.top;
      const coreMid = coreTop + coreBox.height / 2;
      for (const entry of nodes) {
        const rect = entry.node.getBoundingClientRect();
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        if (entry.side === "top") {
          const x = rect.left - box.left + rect.width / 2;
          const y = rect.bottom - box.top;
          path.setAttribute("d", verticalCurve(x, y, cx, coreTop));
        } else {
          const x = (entry.side === "left" ? rect.right : rect.left) - box.left;
          const y = rect.top - box.top + rect.height / 2;
          path.setAttribute("d", curve(x, y, entry.side === "left" ? cx - 46 : cx + 46, coreMid));
        }
        path.setAttribute("class", "hub-line " + (entry.node.className.indexOf("asst") !== -1 ? "asst" : "prov"));
        svg.appendChild(path);
      }
    };
    const observer = new ResizeObserver(() => draw());
    observer.observe(map);
    left.addEventListener("scroll", draw, { passive: true });
    right.addEventListener("scroll", draw, { passive: true });

    /* بطاقات تحت: سجل النشاط + الأعداد */
    const bottom = el("div", "hub-bottom");
    const logCard = el("div", "card");
    const logHead = el("div", "card-head");
    logHead.appendChild(el("h3", "", "سجل النشاط"));
    logCard.appendChild(logHead);
    const logBody = el("div", "card-body");
    logCard.appendChild(logBody);
    bottom.appendChild(logCard);

    const statsCard = el("div", "card");
    const statsHead = el("div", "card-head");
    statsHead.appendChild(el("h3", "", "الأعداد"));
    statsCard.appendChild(statsHead);
    const statsBody = el("div", "card-body");
    statsCard.appendChild(statsBody);
    bottom.appendChild(statsCard);
    host.appendChild(bottom);

    /* الذاكرة المشتركة ومساحة العمل */
    const memoryCard = el("div", "card");
    const memHead = el("div", "card-head");
    memHead.appendChild(el("h3", "", "الذاكرة المشتركة ومساحة العمل"));
    memoryCard.appendChild(memHead);
    const memBody = el("div", "card-body");
    const memRow = el("div", "row");
    const memSearch = el("input");
    memSearch.placeholder = "دوّر في الذاكرة…";
    const projectName = el("input");
    projectName.placeholder = "اسم مشروع جديد";
    const projectAdd = el("button", "ghost small", "أضف مشروع");
    memRow.append(memSearch, projectName, projectAdd);
    memBody.appendChild(memRow);
    const transcriptBox = el("div", "task-transcript");
    memBody.appendChild(transcriptBox);
    const memList = el("div", "task-list");
    const fileList = el("div", "task-list");
    memBody.append(memList, fileList);
    memoryCard.appendChild(memBody);
    host.appendChild(memoryCard);

    const drawMemory = async (query) => {
      const [found, workspace] = await Promise.all([
        api.sidecarCall("/memory/search", "POST", { q: query || "" }),
        api.sidecarCall("/projects", "GET"),
      ]);
      memList.innerHTML = "";
      const notes = found.items || [];
      if (!notes.length) memList.appendChild(el("p", "empty", "الذاكرة فاضية — أي مهمة تخلص بتتحفظ هنا"));
      for (const note of notes.slice(0, 6)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small", note.kind || "note"));
        line.appendChild(el("span", "t", note.title || (note.body || "").slice(0, 60)));
        line.appendChild(el("span", "muted small", note.created_at || ""));
        memList.appendChild(line);
      }
      fileList.innerHTML = "";
      for (const file of (workspace.files || []).slice(0, 5)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small ok", "ملف"));
        line.appendChild(el("span", "t", file.title || file.path));
        line.appendChild(el("span", "muted small", file.project_id || "بدون مشروع"));
        fileList.appendChild(line);
      }
      for (const project of (workspace.items || []).slice(0, 4)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "chip small", "مشروع"));
        line.appendChild(el("span", "t", project.name));
        line.appendChild(el("span", "muted small", project.created_at || ""));
        fileList.appendChild(line);
      }
    };
    memSearch.addEventListener("input", () => drawMemory(memSearch.value));
    projectAdd.addEventListener("click", async () => {
      const name = (projectName.value || "").trim();
      if (!name) return;
      await api.sidecarCall("/projects/add", "POST", { name });
      projectName.value = "";
      drawMemory(memSearch.value);
    });
    drawMemory("");

    /* المساعدين: الدور والأدوات والموديل */
    const asstCard = el("div", "card");
    const asstHead = el("div", "card-head");
    asstHead.appendChild(el("h3", "", "المساعدين — الدور والأدوات والموديل"));
    asstCard.appendChild(asstHead);
    const asstBody = el("div", "card-body");
    asstCard.appendChild(asstBody);
    host.appendChild(asstCard);

    const drawAssistants = async () => {
      const data = await api.sidecarCall("/assistants", "GET");
      asstBody.innerHTML = "";
      const roles = data.roles || [];
      for (const assistant of data.items || []) {
        const row = el("div", "asst-row");
        row.appendChild(el("strong", "asst-name", assistant.name || assistant.id));
        const roleSelect = el("select");
        for (const role of roles) {
          const option = el("option", "", role.name);
          option.value = role.id;
          if (role.id === assistant.role) option.selected = true;
          roleSelect.appendChild(option);
        }
        const toolsInput = el("input");
        toolsInput.placeholder = "الأدوات: chat,image,publish";
        toolsInput.value = (assistant.tools || ["chat"]).join(",");
        const modelInput = el("input");
        modelInput.placeholder = "الموديل";
        modelInput.value = assistant.model || "";
        const save = el("button", "ghost small", "احفظ");
        save.addEventListener("click", async () => {
          await api.sidecarCall("/assistants/update", "POST", {
            id: assistant.id, role: roleSelect.value, model: modelInput.value,
            tools: toolsInput.value.split(",").map((item) => item.trim()).filter(Boolean),
          });
          save.textContent = "اتحفظ";
          setTimeout(() => { save.textContent = "احفظ"; }, 1500);
        });
        row.append(roleSelect, toolsInput, modelInput, save);
        asstBody.appendChild(row);
      }
    };
    drawAssistants();

    const drawTasks = (items) => {
      taskList.innerHTML = "";
      if (!items || !items.length) { taskList.appendChild(el("p", "empty", "مفيش مهام لسه")); return; }
      for (const task of items.slice(0, 6)) {
        const line = el("div", "task-line");
        line.appendChild(el("span", "st " + task.status, task.status));
        line.appendChild(el("span", "t", task.command));
        const progress = task.progress || {};
        line.appendChild(el("span", "muted small",
          (progress.done || 0) + "/" + (progress.total || (task.steps || []).length)));
        if (task.status === "running" || task.status === "queued") {
          const stop = el("button", "link", "إيقاف");
          stop.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/stop", "POST", { id: task.id });
            refreshTasks();
          });
          line.appendChild(stop);
        } else if (["stopped", "failed", "interrupted"].indexOf(task.status) !== -1) {
          const resume = el("button", "link", "استئناف");
          resume.addEventListener("click", async () => {
            await api.sidecarCall("/tasks/resume", "POST", { id: task.id });
            refreshTasks();
          });
          line.appendChild(resume);
        }
        if (task.resultPath) line.appendChild(el("span", "chip small ok", "في المكتبة"));
        const show = el("button", "link", "السجل");
        show.addEventListener("click", () => {
          transcriptBox.innerHTML = "";
          transcriptBox.appendChild(el("strong", "", "تبادل المساعدين — " + task.command.slice(0, 60)));
          const events = task.transcript || [];
          if (!events.length) transcriptBox.appendChild(el("p", "empty", "مفيش تبادل مسجل"));
          for (const event of events) {
            const row = el("div", "log-line");
            row.textContent = event.at + " · " + event.from + " → " + event.to + " · " + event.kind + " · " + (event.text || "").slice(0, 90);
            transcriptBox.appendChild(row);
          }
        });
        line.appendChild(show);
        taskList.appendChild(line);
      }
    };
    const refreshTasks = async () => {
      const data = await api.sidecarCall("/tasks", "GET");
      drawTasks(data.items || []);
      const busy = (data.items || []).some((task) => task.status === "running" || task.status === "queued");
      if (busy) runBtn.textContent = "شغالة…";
      if (busy) setTimeout(refreshTasks, 4000);
    };
    runBtn.addEventListener("click", async () => {
      const command = (taskInput.value || "").trim();
      if (!command) return;
      runBtn.disabled = true;
      runBtn.textContent = "بدأت…";
      await api.sidecarCall("/orchestrate", "POST", { command });
      taskInput.value = "";
      runBtn.disabled = false;
      runBtn.textContent = "نفّذ";
      refreshTasks();
    });
    refreshTasks();

    const [providers, assistants, diag] = await Promise.all([
      api.providers(),
      api.sidecarCall("/assistants", "GET"),
      api.sidecarCall("/diagnostics", "GET"),
    ]);
    const provItems = providers.items || [];
    const asstItems = assistants.items || [];
    const ready = provItems.filter((item) => (item.keys || []).length).length;
    loading.remove();

    const half = Math.ceil(provItems.length / 2);
    provItems.forEach((item, index) => {
      const state = stateOf(item);
      const node = el("button", "hub-node prov");
      const mark = el("span", "hub-mark", item.mark || item.name.slice(0, 2).toUpperCase());
      mark.style.background = item.color || "#2E7BFF";
      node.appendChild(mark);
      node.appendChild(el("span", "hub-name", item.name));
      node.appendChild(el("span", "hub-state " + state.cls, state.text));
      node.addEventListener("click", () => openProvider(item));
      const side = index < half ? "right" : "left";
      (side === "right" ? right : left).appendChild(node);
      nodes.push({ node, side });
    });
    for (const item of asstItems) {
      const node = el("button", "hub-node asst");
      node.appendChild(el("span", "hub-mark asst", "✧"));
      node.appendChild(el("span", "hub-name", item.name || item.id));
      node.appendChild(el("span", "hub-state on", item.id === assistants.active ? "الحالي" : "متاح"));
      node.addEventListener("click", () => {
        if (window.SCOpenAssistant) window.SCOpenAssistant(item.id);
        else document.querySelector('#nav button[data-id="agents"]')?.click();
      });
      top.appendChild(node);
      nodes.push({ node, side: "top" });
    }
    requestAnimationFrame(draw);
    setTimeout(draw, 150);

    const logBody2 = logBody;
    const lines = String(diag.tail || "").split("\n").filter(Boolean).slice(-10).reverse();
    logBody2.innerHTML = "";
    if (!lines.length) logBody2.appendChild(el("p", "empty", "مفيش سجل لسه"));
    for (const line of lines) logBody2.appendChild(el("p", "log-line ltr", line));

    statsBody.innerHTML = "";
    const rows2 = [
      ["عدد المزوّدين", String(provItems.length)],
      ["الجاهز منهم (عليه مفتاح)", String(ready)],
      ["عدد المساعدين", String(asstItems.length)],
      ["المساعد الحالي", (asstItems.find((item) => item.id === assistants.active) || {}).name || "—"],
    ];
    for (const [label, value] of rows2) {
      const row = el("div", "home-row");
      row.appendChild(el("span", "name", label));
      row.appendChild(el("span", "tail", value));
      statsBody.appendChild(row);
    }
  }

  function openProvider(item) {
    document.querySelector('#nav button[data-id="providers"]')?.click();
    setTimeout(() => {
      const tiles = document.querySelectorAll(".prov-tile");
      for (const tile of tiles) {
        if (tile.textContent.indexOf(item.name) !== -1) { tile.click(); tile.scrollIntoView({ block: "center" }); return; }
      }
    }, 350);
  }

  window.SCSections = window.SCSections || {};
  window.SCSections.hub = function (host) {
    render(host).catch((error) => {
      host.innerHTML = "";
      host.appendChild(el("p", "empty", "تعذّر تحميل المدير العام: " + error.message));
    });
  };
})();
