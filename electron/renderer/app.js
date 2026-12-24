// واجهة الهيكل: سايدبار + تبديل أقسام + شريط مفضلة للمتصفح الداخلي
const SECTIONS = [
  { id: "home", label: "الرئيسية", icon: "⌂" },
  { id: "agents", label: "المساعدين", icon: "☰" },
  { id: "providers", label: "المزوّدين", icon: "⚿" },
  { id: "tools", label: "الأدوات", icon: "✦" },
  { id: "plugins", label: "البلجينات", icon: "⧉" },
  { id: "content", label: "المحتوى والتقارير", icon: "▤" },
  { id: "games", label: "الألعاب والبث", icon: "◈" },
  { id: "studio", label: "استوديو التوليد", icon: "✦" },
  { id: "publish", label: "بنشات النشر", icon: "➤" },
  { id: "browser", label: "المتصفح", icon: "🌐" },
  { id: "media", label: "الاستوديو", icon: "▷" },
  { id: "settings", label: "الإعدادات", icon: "⚙" },
];

const nav = document.getElementById("nav");
const title = document.getElementById("page-title");
const shell = document.getElementById("browser-shell");
const content = document.getElementById("content");
const placeholderTitle = document.getElementById("placeholder-title");
const urlInput = document.getElementById("url");
const list = document.getElementById("bookmarks");
const ctx = document.getElementById("ctx");
const chatPanel = document.getElementById("chat-panel");
const providersPanel = document.getElementById("providers-panel");
const settingsPanel = document.getElementById("settings-panel");
const contentPanel = document.getElementById("content-panel");
const publishPanel = document.getElementById("publish-panel");
const studioPanel = document.getElementById("studio-panel");
const mediaPanel = document.getElementById("media-panel");
const gamesPanel = document.getElementById("games-panel");
const homePanel = document.getElementById("home-panel");
const toolsPanel = document.getElementById("tools-panel");
const pluginsPanel = document.getElementById("plugins-panel");
const chatShell = document.getElementById("chat-shell");
const messagesBox = document.getElementById("messages");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const chatBanner = document.getElementById("chat-banner");
const chatList = document.getElementById("chat-list");
const chatNew = document.getElementById("chat-new");
const assistantSelect = document.getElementById("assistant-select");
const assistantAdd = document.getElementById("assistant-add");
const modelSelect = document.getElementById("model-select");
const chatBannerText = document.getElementById("chat-banner-text");
const providersBox = document.getElementById("providers");

let chatHistory = [];
let chatId = "";
let chatAssistant = "";
let chatProvider = "";

function mountChat(host) {
  if (!host || !chatShell || chatShell.parentElement === host) return;
  host.appendChild(chatShell);
  const head = chatShell.querySelector(".chat-head");
  const side = chatShell.querySelector(".chat-side");
  if (!head || !side || !chatNew) return;
  if (host.id === "home-chat-slot") {
    chatNew.textContent = "＋ جديد";
    chatNew.classList.add("small");
    head.appendChild(chatNew);
  } else {
    chatNew.textContent = "+ محادثة جديدة";
    chatNew.classList.remove("small");
    side.insertBefore(chatNew, side.firstChild);
  }
}
window.SCMountChat = mountChat;

let active = "home";
let ctxUrl = "";

const GROUPS = ["home", "content", "studio", "browser", "settings"];

function renderNav() {
  nav.innerHTML = "";
  let lastGroup = -1;
  for (const section of SECTIONS) {
    const button = document.createElement("button");
    button.dataset.id = section.id;
    const groupIndex = GROUPS.indexOf(section.id);
    if (groupIndex > 0 && groupIndex !== lastGroup) button.classList.add("new-group");
    if (groupIndex >= 0) lastGroup = groupIndex;
    button.className = (section.id === active ? "active " : "") + button.className;
    button.innerHTML = `<span class="ico">${section.icon}</span><span>${section.label}</span>`;
    button.addEventListener("click", () => select(section.id));
    nav.appendChild(button);
  }
}

async function select(id) {
  active = id;
  const section = SECTIONS.find((item) => item.id === id);
  title.textContent = section.label;
  placeholderTitle.textContent = section.label;
  renderNav();
  const isBrowser = id === "browser";
  const isChat = id === "agents";
  const isProviders = id === "providers";
  const isSettings = id === "settings";
  const isContent = id === "content";
  const isPublish = id === "publish";
  const isStudio = id === "studio";
  const isMedia = id === "media";
  const isGames = id === "games";
  const isHome = id === "home";
  const isTools = id === "tools";
  const isPlugins = id === "plugins";
  shell.hidden = !isBrowser;
  chatPanel.hidden = !isChat;
  providersPanel.hidden = !isProviders;
  settingsPanel.hidden = !isSettings;
  contentPanel.hidden = !isContent;
  publishPanel.hidden = !isPublish;
  studioPanel.hidden = !isStudio;
  mediaPanel.hidden = !isMedia;
  gamesPanel.hidden = !isGames;
  homePanel.hidden = !isHome;
  toolsPanel.hidden = !isTools;
  pluginsPanel.hidden = !isPlugins;
  content.hidden = isBrowser || isChat || isProviders || isSettings || isContent || isPublish || isStudio || isMedia || isGames || isHome || isTools || isPlugins;
  const rect = shell.getBoundingClientRect();
  window.api.showBrowser(isBrowser, {
    left: Math.round(rect.left),
    top: Math.round(rect.bottom),
    width: Math.round(rect.width),
  });
  if (isChat) {
    mountChat(chatPanel);
    refreshHealth();
    loadSelectors().then(loadChatList).catch((error) => console.error(error));
  }
  if (isHome) { refreshHealth(); loadSelectors().then(loadChatList).catch((error) => console.error(error)); }
  if (isProviders) renderProviders();
  if (isSettings) window.SCSections.settings(settingsPanel);
  if (isContent) window.SCSections.content(contentPanel);
  if (isPublish) window.SCSections.publish(publishPanel);
  if (isStudio) window.SCSections.studio(studioPanel);
  if (isMedia) window.SCSections.library(mediaPanel);
  if (isGames) window.SCSections.games(gamesPanel);
  if (isHome) window.SCSections.home(homePanel);
  if (isTools) window.SCSections.tools(toolsPanel);
  if (isPlugins) window.SCSections.plugins(pluginsPanel);
  if (isBrowser) {
    if (!urlInput.value) urlInput.value = "https://example.com";
    requestAnimationFrame(() => {
      const box = shell.getBoundingClientRect();
      window.api.showBrowser(true, {
        left: Math.round(box.left), top: Math.round(box.bottom), width: Math.round(box.width),
      });
    });
    const current = await window.api.currentUrl();
    if (!current) open(urlInput.value);  // أول مرة: نحمّل الصفحة فعلاً
  }
}

async function renderBookmarks(items) {
  list.innerHTML = "";
  for (const item of items) {
    const button = document.createElement("button");
    button.textContent = item.name;
    button.title = item.url;
    button.addEventListener("click", () => open(item.url));
    button.addEventListener("contextmenu", (event) => {
      event.preventDefault();
      ctxUrl = item.url;
      ctx.hidden = false;
      ctx.style.left = event.clientX + "px";
      ctx.style.top = event.clientY + "px";
    });
    list.appendChild(button);
  }
}

window.SCOpenUrl = async (url) => {
  await select("browser");
  await open(url);
};

async function open(url) {
  if (!/^https?:\/\//i.test(url)) url = "https://" + url;
  urlInput.value = url;
  await window.api.openInBrowser(url);
}

async function refreshBookmarks() {
  renderBookmarks(await window.api.bookmarks());
}

// الشريط بيكبر لما المفضلة تترسم — نعيد ضبط حدود المتصفح مع كل تغيير حجم
new ResizeObserver(() => {
  if (active !== "browser") return;
  const rect = shell.getBoundingClientRect();
  window.api.showBrowser(true, {
    left: Math.round(rect.left),
    top: Math.round(rect.bottom),
    width: Math.round(rect.width),
  });
}).observe(shell);

document.getElementById("go").addEventListener("click", () => open(urlInput.value));
urlInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") open(urlInput.value);
});
document.getElementById("go-back").addEventListener("click", () => window.history.back());
document.getElementById("add-bookmark").addEventListener("click", async () => {
  const url = urlInput.value || (await window.api.currentUrl());
  if (!url) return;
  await window.api.addBookmark(new URL(url).hostname.replace("www.", ""), url);
  refreshBookmarks();
});
ctx.addEventListener("click", async (event) => {
  const act = event.target.dataset.act;
  if (!act || !ctxUrl) return;
  if (act === "remove") await window.api.removeBookmark(ctxUrl);
  if (act === "rename") {
    const name = window.prompt("اسم المفضلة", "");
    if (name) await window.api.renameBookmark(ctxUrl, name);
  }
  ctx.hidden = true;
  refreshBookmarks();
});
document.addEventListener("click", (event) => {
  if (!ctx.contains(event.target)) ctx.hidden = true;
});

const params = new URLSearchParams(location.search);
const startSection = params.get("section") || "home";
renderNav();
select(SECTIONS.some((item) => item.id === startSection) ? startSection : "home");
refreshBookmarks();
if (params.get("demo") === "chat") {
  // لقطة للمراجعة فقط: نبعت رسالة حقيقية للمحرك ونصوّر الرد
  setTimeout(async () => {
    chatInput.value = "السلام عليكم، عرّفني بنفسك في سطر";
    await sendChat();
  }, 1500);
}


/* ---------- الشات ---------- */

function bubble(text, mine, meta) {
  const node = document.createElement("div");
  node.className = "msg " + (mine ? "mine" : "theirs");
  node.textContent = text;
  if (meta) {
    const span = document.createElement("span");
    span.className = "meta";
    span.textContent = meta;
    node.appendChild(span);
  }
  messagesBox.appendChild(node);
  messagesBox.scrollTop = messagesBox.scrollHeight;
}

function showBanner(message) {
  chatBanner.hidden = false;
  chatBannerText.textContent = message;
}

function hideBanner() {
  chatBanner.hidden = true;
}

async function refreshHealth() {
  let health;
  try {
    health = await window.api.health();
  } catch (error) {
    health = { ok: false, message: error.message };
  }
  console.log("health:", JSON.stringify(health));
  document.getElementById("engine-pill").textContent = health.ok
    ? "المحرك: شغال · " + (health.keys || 0) + " مفتاح"
    : "المحرك: متوقف — " + (health.message || "بدون سبب");
  if (!health.ok && health.message) showBanner("المحرك المحلي مش شغال: " + health.message);
}

async function loadChatList() {
  const data = await window.api.sidecarCall("/chats", "GET");
  chatList.innerHTML = "";
  if (!(data.items || []).length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "مفيش محادثات لسه";
    chatList.appendChild(empty);
  }
  for (const item of data.items || []) {
    const row = document.createElement("div");
    row.className = "chat-item" + (item.id === chatId ? " active" : "");
    const name = document.createElement("span");
    name.textContent = item.title;
    const del = document.createElement("button");
    del.className = "mini danger";
    del.textContent = "×";
    del.title = "حذف المحادثة";
    del.addEventListener("click", async (event) => {
      event.stopPropagation();
      await window.api.sidecarCall("/chats/delete", "POST", { id: item.id });
      if (item.id === chatId) { chatId = ""; messagesBox.innerHTML = ""; }
      await loadChatList();
    });
    row.appendChild(name);
    row.appendChild(del);
    row.addEventListener("click", () => openChat(item.id));
    chatList.appendChild(row);
  }
  if (!chatId && data.active) await openChat(data.active);
}

async function openChat(id) {
  const data = await window.api.sidecarCall("/chats/get", "POST", { id });
  if (!data.ok) return;
  chatId = data.chat.id;
  chatAssistant = data.chat.assistant || chatAssistant;
  if (chatAssistant) assistantSelect.value = chatAssistant;
  messagesBox.innerHTML = "";
  for (const message of data.chat.messages || []) {
    bubble(message.content, message.role === "user",
           message.role === "assistant" && message.provider ? message.provider + " · " + (message.model || "") : "");
  }
  await loadChatList();
}

async function newChat() {
  const data = await window.api.sidecarCall("/chats/new", "POST", { assistant: chatAssistant });
  if (data.ok) {
    chatId = data.chat.id;
    messagesBox.innerHTML = "";
    await loadChatList();
  }
}

async function loadSelectors() {
  const assistants = await window.api.sidecarCall("/assistants", "GET");
  assistantSelect.innerHTML = "";
  for (const item of assistants.items || []) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = item.name;
    assistantSelect.appendChild(option);
  }
  chatAssistant = assistants.active || (assistants.items || [])[0]?.id || "";
  if (chatAssistant) assistantSelect.value = chatAssistant;

  const models = await window.api.sidecarCall("/models", "GET");
  modelSelect.innerHTML = "";
  const auto = document.createElement("option");
  auto.value = "";
  auto.textContent = "تلقائي (الأرخص المتاح)";
  modelSelect.appendChild(auto);
  for (const item of models.items || []) {
    const option = document.createElement("option");
    option.value = item.key;
    option.textContent = item.name + (item.hasKey ? "" : " (بدون مفتاح)");
    modelSelect.appendChild(option);
  }
  modelSelect.value = chatProvider;
}

async function sendChat() {
  const text = (chatInput.value || "").trim();
  if (!text) return;
  if (!chatId) await newChat();
  if (!chatId) { showBanner("مش قادر أفتح محادثة جديدة"); return; }
  chatInput.value = "";
  bubble(text, true);
  chatSend.disabled = true;
  const result = await window.api.sidecarCall("/chat", "POST", {
    chatId, message: text, assistantId: chatAssistant, provider: chatProvider,
  });
  chatSend.disabled = false;
  if (result.ok) {
    hideBanner();
    bubble(result.reply, false, "المزوّد: " + result.provider + " · " + result.model);
    await loadChatList();
  } else {
    // رسالة واحدة بس فوق الشات — مش فقاعة خطأ مع كل رسالة
    showBanner(result.message || "مفيش رد");
  }
}

chatSend.addEventListener("click", sendChat);
chatNew.addEventListener("click", newChat);
assistantSelect.addEventListener("change", async () => {
  chatAssistant = assistantSelect.value;
  await window.api.sidecarCall("/assistants/set", "POST", { id: chatAssistant });
});
assistantAdd.addEventListener("click", async () => {
  const name = window.prompt("اسم المساعد", "");
  if (!name) return;
  const system = window.prompt("تعليماته (System prompt)", "أنت مساعد مصري موجز وواضح.") || "";
  const data = await window.api.sidecarCall("/assistants/add", "POST", { name, system });
  if (data.ok) await loadSelectors();
});
modelSelect.addEventListener("change", () => { chatProvider = modelSelect.value; });
chatInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendChat(); }
});
document.getElementById("chat-banner-action").addEventListener("click", () => select("providers"));
document.getElementById("placeholder-action").addEventListener("click", () => select("providers"));

/* ---------- المزوّدين ---------- */

const BADGE_COLOR = { "مجاني": "#22E58A", "مفتاح": "#19D3FF", "مدفوع": "#FFB020" };

async function renderProviders() {
  providersBox.innerHTML = "<p class='hint'>بجيب القايمة من المحرك…</p>";
  const data = await window.api.providers();
  providersBox.innerHTML = "";
  if (!data.ok) { providersBox.innerHTML = "<p class='hint'>تعذر قراءة المزوّدين</p>"; return; }
  for (const item of data.items) {
    const card = document.createElement("div");
    card.className = "card";
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = item.badge;
    badge.style.background = BADGE_COLOR[item.badge] || "#9AA6D8";
    const title = document.createElement("h3");
    title.textContent = item.name;
    title.appendChild(badge);
    const line = document.createElement("p");
    line.textContent = item.line;
    card.append(title, line);

    const row = document.createElement("div");
    row.className = "row";
    if (item.keys.length) {
      const shape = document.createElement("span");
      shape.className = "shape";
      shape.textContent = item.keys[item.keys.length - 1].shape;
      row.appendChild(shape);
    }
    const add = document.createElement("button");
    add.className = "ghost";
    add.textContent = item.keys.length ? "مفتاح جديد" : "أضف مفتاح";
    add.addEventListener("click", async () => {
      const value = window.prompt("الصق مفتاح " + item.name + " (أي كلام معاه بيتشال تلقائياً)");
      if (!value) return;
      const result = await window.api.addKey({ provider: item.key, value });
      window.alert(result.ok ? "اتحفظ: " + result.shape : result.message);
      renderProviders();
    });
    row.appendChild(add);

    if (item.testable && item.keys.length) {
      const test = document.createElement("button");
      test.className = "ghost";
      test.textContent = "اختبر";
      const out = document.createElement("div");
      out.className = "test";
      test.addEventListener("click", async () => {
        out.textContent = "بختبر…";
        const result = await window.api.testProvider({ provider: item.key });
        out.textContent = (result.ok ? "✅ " : "⚠️ ") + result.message;
      });
      row.appendChild(test);
      card.append(row, out);
    } else {
      card.appendChild(row);
    }
    providersBox.appendChild(card);
  }
}

refreshHealth();
setInterval(refreshHealth, 5000);  // المحرك ممكن ياخد ثانية يشتغل
