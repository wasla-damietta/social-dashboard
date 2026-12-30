// واجهة الهيكل: سايدبار + تبديل أقسام + شريط مفضلة للمتصفح الداخلي
const SECTIONS = [
  { id: "home", label: "الرئيسية", icon: "⌂", group: "الرئيسية" },
  { id: "hub", label: "Muse — المدير", icon: "✦", group: "مدير Muse" },
  { id: "agents", label: "قائمة المحادثات", icon: "☰", group: "مدير Muse" },
  { id: "control", label: "لوحة التحكم", icon: "▤", group: "مدير Muse" },
  { id: "content", label: "المحتوى والتقارير", icon: "▤", group: "المحتوى والنشر" },
  { id: "studio", label: "استوديو التوليد", icon: "✦", group: "المحتوى والنشر" },
  { id: "publish", label: "بنشات النشر", icon: "➤", group: "المحتوى والنشر" },
  { id: "assistantPublish", label: "مساعد النشر والأتمتة", icon: "✎", group: "الأتمتة" },
  { id: "media", label: "معرض الصور", icon: "▷", group: "المحتوى والنشر" },
  { id: "proStudio", label: "الاستوديو الاحترافي", icon: "🎬", group: "المحتوى والنشر" },
  { id: "games", label: "الألعاب والبث", icon: "◈", group: "المحتوى والنشر" },
  { id: "voiceAssistant", label: "المساعد الصوتي", icon: "🤖", group: "المساعد والبث" },
  { id: "liveStudio", label: "استوديو البث والميكسر", icon: "🎙️", group: "المساعد والبث" },
  { id: "podcast", label: "البودكاست والأصوات", icon: "🎧", group: "المساعد والبث" },
  { id: "linking", label: "ربط المنصات", icon: "⛓", group: "الربط والأدوات" },
  { id: "plugins", label: "البلجينات", icon: "⧉", group: "الربط والأدوات" },
  { id: "providers", label: "المزوّدين", icon: "⚿", group: "الربط والأدوات" },
  { id: "tools", label: "الأدوات", icon: "✦", group: "الربط والأدوات" },
  { id: "meta", label: "أدوات ميتا", icon: "Ⓜ", group: "الربط والأدوات" },
  { id: "platforms", label: "الحسابات والمنصات", icon: "◎", group: "المنصات" },
  { id: "browser", label: "المتصفح الداخلي للإدارة", icon: "🌐", group: "المتصفح" },
  { id: "settings", label: "المستخدمون والإعدادات", icon: "⚙", group: "المستخدمون والإعدادات" },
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
const assistantPublishPanel = document.getElementById("assistant-publish-panel");
const platformsPanel = document.getElementById("platforms-panel");
const studioPanel = document.getElementById("studio-panel");
const mediaPanel = document.getElementById("media-panel");
const proStudioPanel = document.getElementById("pro-studio-panel");
const gamesPanel = document.getElementById("games-panel");
const voiceAssistantPanel = document.getElementById("voice-assistant-panel");
const liveStudioPanel = document.getElementById("live-studio-panel");
const podcastPanel = document.getElementById("podcast-panel");
const homePanel = document.getElementById("home-panel");
const toolsPanel = document.getElementById("tools-panel");
const hubPanel = document.getElementById("hub-panel");
const controlPanel = document.getElementById("control-panel");
const pluginsPanel = document.getElementById("plugins-panel");
const metaPanel = document.getElementById("meta-panel");
const linkingPanel = document.getElementById("linking-panel");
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
let currentLocalUser = null;
let authNeedsSetup = false;
let appBooted = false;
window.SCCurrentUser = () => currentLocalUser;
window.SCSelectSection = (id) => select(id);

function renderNav() {
  nav.innerHTML = "";
  let lastGroup = "";
  for (const section of SECTIONS) {
    if (section.group !== lastGroup) {
      const label = document.createElement("div");
      label.className = "nav-group";
      label.textContent = section.group;
      nav.appendChild(label);
      lastGroup = section.group;
    }
    const button = document.createElement("button");
    button.dataset.id = section.id;
    button.className = section.id === active ? "active" : "";
    button.setAttribute("aria-current", section.id === active ? "page" : "false");
    button.innerHTML = `<span class="ico" aria-hidden="true">${section.icon}</span><span>${section.label}</span>`;
    button.addEventListener("click", () => select(section.id));
    nav.appendChild(button);
    if (section.id === "providers") {
      const muse = document.createElement("button");
      muse.dataset.id = "muse-shortcut";
      muse.innerHTML = '<span class="ico" aria-hidden="true">✦</span><span>Muse</span>';
      muse.addEventListener("click", async () => {
        await select("providers");
        setTimeout(() => {
          if (!(window.SCShowProvider && window.SCShowProvider("Muse"))) {
            title.textContent = "المزوّدين — Muse";
          }
        }, 60);
      });
      nav.appendChild(muse);
    }
  }
}

async function select(id) {
  if (!currentLocalUser) { showAuthGate(); return; }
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
  const isAssistantPublish = id === "assistantPublish";
  const isStudio = id === "studio";
  const isMedia = id === "media";
  const isProStudio = id === "proStudio";
  const isGames = id === "games";
  const isVoiceAssistant = id === "voiceAssistant";
  const isLiveStudio = id === "liveStudio";
  const isPodcast = id === "podcast";
  const isHome = id === "home";
  const isTools = id === "tools";
  const isHub = id === "hub";
  const isControl = id === "control";
  const isPlugins = id === "plugins";
  const isMeta = id === "meta";
  const isLinking = id === "linking";
  const isPlatforms = id === "platforms";
  shell.hidden = !isBrowser;
  chatPanel.hidden = !isChat;
  providersPanel.hidden = !isProviders;
  settingsPanel.hidden = !isSettings;
  contentPanel.hidden = !isContent;
  publishPanel.hidden = !isPublish;
  assistantPublishPanel.hidden = !isAssistantPublish;
  studioPanel.hidden = !isStudio;
  mediaPanel.hidden = !isMedia;
  proStudioPanel.hidden = !isProStudio;
  gamesPanel.hidden = !isGames;
  voiceAssistantPanel.hidden = !isVoiceAssistant;
  liveStudioPanel.hidden = !isLiveStudio;
  podcastPanel.hidden = !isPodcast;
  homePanel.hidden = !isHome;
  toolsPanel.hidden = !isTools;
  hubPanel.hidden = !isHub;
  controlPanel.hidden = !isControl;
  pluginsPanel.hidden = !isPlugins;
  metaPanel.hidden = !isMeta;
  linkingPanel.hidden = !isLinking;
  platformsPanel.hidden = !isPlatforms;
  content.hidden = isBrowser || isChat || isProviders || isSettings || isContent || isPublish || isAssistantPublish || isStudio || isMedia || isProStudio || isGames || isVoiceAssistant || isLiveStudio || isPodcast || isHome || isTools || isPlugins || isHub || isControl || isMeta || isLinking || isPlatforms;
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
  if (isProviders) window.SCSections.providers(providersPanel);
  if (isSettings) window.SCSections.settings(settingsPanel);
  if (isContent) window.SCSections.content(contentPanel);
  if (isPublish) window.SCSections.publish(publishPanel);
  if (isAssistantPublish) window.SCSections.assistantPublish(assistantPublishPanel);
  if (isPlatforms) window.SCSections.platforms(platformsPanel);
  if (isStudio) window.SCSections.studio(studioPanel);
  if (isMedia) window.SCSections.library(mediaPanel);
  if (isProStudio) window.SCSections.proStudio(proStudioPanel);
  if (isGames) window.SCSections.games(gamesPanel);
  if (isVoiceAssistant) window.SCSections.voiceAssistant(voiceAssistantPanel);
  if (isLiveStudio) window.SCSections.liveStudio(liveStudioPanel);
  if (isPodcast) window.SCSections.podcast(podcastPanel);
  if (isHome) window.SCSections.home(homePanel);
  if (isTools) window.SCSections.tools(toolsPanel);
  if (isHub) window.SCSections.hub(hubPanel);
  if (isControl) window.SCSections.control(controlPanel);
  if (isPlugins) window.SCSections.plugins(pluginsPanel);
  if (isMeta) window.SCSections.meta(metaPanel);
  if (isLinking) window.SCSections.linking(linkingPanel);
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

window.SCOpenAssistant = async (id) => {
  await select("agents");
  if (id) {
    chatAssistant = id;
    if (assistantSelect) assistantSelect.value = id;
    await window.api.sidecarCall("/assistants/set", "POST", { id });
    const chats = await window.api.sidecarCall("/chats", "GET");
    const mine = (chats.items || []).find((item) => item.assistant === id);
    if (mine) await openChat(mine.id);
  }
};

/* سجل التصفح وإدارة الجلسة — كل حاجة جوه التطبيق */
const historyBtn = document.getElementById("browser-history-btn");
if (historyBtn) {
  const historyBox = document.getElementById("browser-history");
  historyBtn.addEventListener("click", async () => {
    const items = await window.api.browserHistory();
    historyBox.innerHTML = "";
    if (!(items || []).length) {
      historyBox.appendChild(Object.assign(document.createElement("div"), {
        className: "agent-line", textContent: "مفيش سجل لسه",
      }));
    }
    for (const item of (items || []).slice(0, 40)) {
      const row = document.createElement("div");
      row.className = "agent-line";
      const link = document.createElement("button");
      link.className = "link";
      link.textContent = (item.title || item.url).slice(0, 60);
      link.addEventListener("click", () => open(item.url));
      row.appendChild(link);
      row.appendChild(Object.assign(document.createElement("span"), {
        className: "muted small",
        textContent: " · " + String(item.at || "").slice(0, 16).replace("T", " "),
      }));
      historyBox.appendChild(row);
    }
    historyBox.hidden = !historyBox.hidden;
  });

  document.getElementById("browser-clear-site").addEventListener("click", async () => {
    const url = await window.api.currentUrl();
    if (!url) { showBanner("مفيش صفحة مفتوحة"); return; }
    if (!confirm("هتمسح كوكيز وبيانات الموقع ده بس. تكمّل؟")) return;
    const result = await window.api.clearSiteData({ url });
    showBanner(result.ok ? result.message : ("مش قادر: " + (result.message || "")));
  });

  document.getElementById("browser-clear-all").addEventListener("click", async () => {
    if (!confirm("هتمسح كل الكوكيز والبيانات والسجل — يعني هتسجّل دخول المنصات من الأول. تكمّل؟")) return;
    const result = await window.api.clearAllBrowserData();
    showBanner(result.ok ? result.message : ("مش قادر: " + (result.message || "")));
  });
}

const agentRunBtn = document.getElementById("agent-run");
if (agentRunBtn) {
  agentRunBtn.addEventListener("click", () => { browserAgentRun(); });
  document.getElementById("agent-stop").addEventListener("click", () => { agentRunning = false; });
  document.getElementById("agent-goal").addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); browserAgentRun(); }
  });
}

window.SCOpenUrl = async (url) => {
  await select("browser");
  await open(url);
};
/* واتساب/ماسنجر الشخصي: إدارة داخل المتصفح الداخلي بجلسة المستخدم المحلي
   المعزولة. الربط يتم على الموقع الرسمي نفسه (QR/كود ربط أو دخول ميتا)،
   والتطبيق لا يقرأ كلمة مرور أو كوداً أو جلسة. */
window.SCOpenWhatsAppPersonal = async () => window.SCOpenUrl("https://web.whatsapp.com/");
window.SCOpenTelegramPersonal = async () => window.SCOpenUrl("https://web.telegram.org/");
window.SCClearTelegramSession = async () =>
  window.api.clearSiteData ? window.api.clearSiteData({ url: "https://web.telegram.org/" }) : { ok: false };
window.SCOpenMessengerPersonal = async () => window.SCOpenUrl("https://www.messenger.com/");
window.SCClearWhatsAppSession = async () =>
  window.api.clearSiteData ? window.api.clearSiteData({ url: "https://web.whatsapp.com/" }) : { ok: false };
window.SCClearMessengerSession = async () => {
  if (!window.api.clearSiteData) return { ok: false };
  await window.api.clearSiteData({ url: "https://www.messenger.com/" });
  return window.api.clearSiteData({ url: "https://www.facebook.com/" });
};

/* الدخول/الموافقة في متصفح النظام الخارجي، والإدارة بعد الربط جوه التطبيق. */
const authBar = document.getElementById("browser-auth-bar");
const authBarText = document.getElementById("browser-auth-text");
let authBarUrl = "";
function showAuthBar(payload) {
  if (!authBar) return;
  if (payload && payload.clear) { authBar.hidden = true; return; }
  authBarUrl = (payload && payload.url) || "";
  const who = (payload && payload.label) || "المنصة";
  if (authBarText) {
    authBarText.textContent = (payload && payload.message) ||
      ("صفحة دخول " + who + " هتتفتح في متصفحك الخارجي. كمّل هناك وارجع هنا؛ "
       + "الإدارة بعد الربط هتفضل في المتصفح الداخلي، وكلمة المرور/الكود ما يتبعتوش في الشات.");
  }
  authBar.hidden = false;
}
function hideAuthBar() { if (authBar) authBar.hidden = true; }
if (authBar) {
  const openBtn = document.getElementById("browser-auth-copy");
  const closeBtn = document.getElementById("browser-auth-close");
  if (openBtn) openBtn.addEventListener("click", async () => {
    if (!authBarUrl) return;
    try { await navigator.clipboard.writeText(authBarUrl); openBtn.textContent = "اتنسخ"; }
    catch (error) { openBtn.textContent = "مش قادر أنسخ"; }
  });
  if (closeBtn) closeBtn.addEventListener("click", hideAuthBar);
}
if (window.api && window.api.onBrowserAuth) {
  window.api.onBrowserAuth((payload) => { showAuthBar(payload); });
}

async function open(url) {
  if (!/^https?:\/\//i.test(url)) url = "https://" + url;
  urlInput.value = url;
  const result = await window.api.openInBrowser(url);
  if (result && result.external) { showAuthBar(result); return; }
  hideAuthBar();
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
document.getElementById("go-back").addEventListener("click", () => window.api.browserAct({ kind: "back" }));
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
    const name = await window.SCAsk("اسم المفضلة", { placeholder: "اسم المفضلة" });
    if (name) await window.api.renameBookmark(ctxUrl, name);
  }
  ctx.hidden = true;
  refreshBookmarks();
});
document.addEventListener("click", (event) => {
  if (!ctx.contains(event.target)) ctx.hidden = true;
});

const commandSearch = document.getElementById("command-search");
if (commandSearch) {
  commandSearch.addEventListener("keydown", async (event) => {
    if (event.key !== "Enter") return;
    const query = commandSearch.value.trim();
    if (!query) return;
    const section = SECTIONS.find((item) => item.label.includes(query) || item.id === query.toLowerCase());
    if (section) { await select(section.id); commandSearch.value = ""; return; }
    await select("hub");
    /* «اربط يوتيوب» من بحث الأوامر لازم يشتغل فعلاً: يروح لحقل الربط
       ويتنفّذ، مش يتعبّى في حقل مهمة المدير ويقف. */
    const linkInput = document.querySelector(".connection-intent-input");
    const linkBtn = document.querySelector(".connection-intent-btn");
    if (linkInput && /(اربط|ربط|connect|link|اكتشف|ابحث عن أدوات)/i.test(query)) {
      linkInput.value = query;
      if (linkBtn) linkBtn.click(); else linkInput.focus();
    } else {
      const input = document.querySelector(".task-card input");
      if (input) { input.value = query; input.focus(); }
    }
    commandSearch.value = "";
  });
}
const themeToggle = document.getElementById("theme-toggle");
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
  localStorage.setItem("scTheme", document.documentElement.dataset.theme);
  if (themeToggle) themeToggle.textContent = document.documentElement.dataset.theme === "light" ? "داكن" : "فاتح";
}
applyTheme(localStorage.getItem("scTheme") || "dark");
if (themeToggle) themeToggle.addEventListener("click", () =>
  applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));
const approvalsPill = document.getElementById("approvals-pill");
async function refreshApprovals() {
  if (!approvalsPill || !currentLocalUser) return;
  try {
    const [tasks, automation] = await Promise.all([
      window.api.sidecarCall("/tasks", "GET"),
      window.api.sidecarCall("/automation", "GET"),
    ]);
    const taskCount = (tasks.items || []).filter((x) => x.status === "awaiting_approval").length;
    const runCount = (automation.runs || []).filter((x) =>
      ["awaiting_approval", "needs_approval", "unknown_outcome"].includes(x.status)).length;
    const total = taskCount + runCount;
    approvalsPill.hidden = !total;
    approvalsPill.textContent = "موافقات منتظرة: " + total;
  } catch (error) { approvalsPill.hidden = true; }
}
if (approvalsPill) approvalsPill.addEventListener("click", () => select("hub"));
setInterval(refreshApprovals, 30000);

const params = new URLSearchParams(location.search);
const startSection = params.get("section") || "home";
renderNav();

function roleLabel(role) {
  return { owner: "مالك", admin: "مدير", editor: "محرر", viewer: "مشاهد" }[role] || role || "";
}

function showAuthGate(message) {
  const gate = document.getElementById("auth-gate");
  const error = document.getElementById("auth-error");
  document.getElementById("auth-title").textContent = authNeedsSetup ? "إنشاء حساب المالك" : "تسجيل الدخول";
  document.getElementById("auth-note").textContent = authNeedsSetup
    ? "أول حساب هيبقى المالك وهيستلم البيانات والحسابات الموجودة حاليًا على الجهاز."
    : "حسابات محلية على الجهاز ده بس. كل مستخدم له مساحته وحساباته وأدواته منفصلة.";
  document.getElementById("auth-name-wrap").hidden = !authNeedsSetup;
  document.getElementById("auth-email-wrap").hidden = !authNeedsSetup;
  document.getElementById("auth-password").autocomplete = authNeedsSetup ? "new-password" : "current-password";
  document.getElementById("auth-submit").textContent = authNeedsSetup ? "إنشاء الحساب والدخول" : "دخول";
  error.hidden = !message;
  error.textContent = message || "";
  gate.hidden = false;
  setTimeout(() => document.getElementById(authNeedsSetup ? "auth-name" : "auth-identity").focus(), 30);
}
window.SCShowAuthGate = showAuthGate;

function setCurrentUser(user) {
  currentLocalUser = user || null;
  const slot = document.getElementById("current-user");
  const lock = document.getElementById("lock-app");
  const logout = document.getElementById("logout-app");
  slot.hidden = !currentLocalUser;
  lock.hidden = !currentLocalUser;
  logout.hidden = !currentLocalUser;
  if (currentLocalUser) {
    slot.textContent = (currentLocalUser.displayName || currentLocalUser.username || "مستخدم") +
      " · " + roleLabel(currentLocalUser.role);
  }
}

async function bootAuthenticated(user) {
  setCurrentUser(user);
  document.getElementById("auth-gate").hidden = true;
  document.getElementById("auth-password").value = "";
  refreshHealth();
  refreshBookmarks();
  await select(SECTIONS.some((item) => item.id === startSection) ? startSection : "home");
  if (!appBooted && params.get("demo") === "chat") {
    setTimeout(async () => {
      chatInput.value = "السلام عليكم، عرّفني بنفسك في سطر";
      await sendChat();
    }, 1500);
  }
  appBooted = true;
}

async function initAuth() {
  try {
    if (window.api.rememberLoginLoad) {
      const remembered = await window.api.rememberLoginLoad();
      if (remembered && remembered.username) {
        document.getElementById("auth-identity").value = remembered.username;
        document.getElementById("auth-remember").checked = true;
        document.getElementById("auth-remember-clear").hidden = false;
      }
    }
  } catch (error) { /* التذكّر اختياري */ }
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      const status = await window.api.sidecarCall("/auth/status", "GET");
      if (status && status.ok) {
        authNeedsSetup = Boolean(status.needsSetup || status.setupRequired);
        if (status.authenticated && status.user) {
          // البوابة مقفولة: جلسة محلية تلقائية من السيرفر.
          if (status.sessionToken && window.api.setLocalSession) {
            await window.api.setLocalSession(status.sessionToken, status.user);
          }
          await bootAuthenticated(status.user);
        } else showAuthGate();
        return;
      }
    } catch (error) { /* المحرك لسه بيقوم */ }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  showAuthGate("المحرك المحلي مش بيرد. اقفل التطبيق وافتحه تاني.");
}

document.getElementById("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = document.getElementById("auth-submit");
  submit.disabled = true;
  try {
    const identity = document.getElementById("auth-identity").value.trim();
    const payload = authNeedsSetup ? {
      displayName: document.getElementById("auth-name").value.trim(),
      username: identity,
      email: document.getElementById("auth-email").value.trim(),
      password: document.getElementById("auth-password").value,
    } : { identity, username: identity, password: document.getElementById("auth-password").value };
    const result = await window.api.sidecarCall(authNeedsSetup ? "/auth/setup" : "/auth/login", "POST", payload);
    if (!result.ok) { showAuthGate(result.message || "الدخول فشل"); return; }
    if (result.sessionToken && window.api.setLocalSession) await window.api.setLocalSession(result.sessionToken, result.user || null);
    try {
      if (document.getElementById("auth-remember").checked && window.api.rememberLoginSave) {
        await window.api.rememberLoginSave(identity);
      } else if (window.api.rememberLoginClear) {
        await window.api.rememberLoginClear(false);
      }
    } catch (error) { /* التذكّر اختياري ومش بيوقف الدخول */ }
    authNeedsSetup = false;
    await bootAuthenticated(result.user);
  } catch (error) {
    showAuthGate("تعذّر تسجيل الدخول: " + error.message);
  } finally {
    submit.disabled = false;
  }
});

async function endLocalSession(pathname) {
  try { await window.api.sidecarCall(pathname, "POST", {}); } catch (error) { /* نقفل محليًا برضه */ }
  try {
    if (window.api.rememberLoginClear) {
      // القفل يمسح الجلسة المحفوظة ويحتفظ باسم المستخدم؛ الخروج يمسح الكل.
      await window.api.rememberLoginClear(pathname === "/auth/lock");
    }
  } catch (error) { /* اختياري */ }
  if (window.api.setLocalSession) await window.api.setLocalSession("");
  setCurrentUser(null);
  window.api.showBrowser(false, { left: 0, top: 0, width: 0 });
  showAuthGate();
}
document.getElementById("auth-remember-clear").addEventListener("click", async () => {
  try { if (window.api.rememberLoginClear) await window.api.rememberLoginClear(false); } catch (error) { /* اختياري */ }
  document.getElementById("auth-identity").value = "";
  document.getElementById("auth-remember").checked = false;
  document.getElementById("auth-remember-clear").hidden = true;
});
document.getElementById("lock-app").addEventListener("click", () => endLocalSession("/auth/lock"));
document.getElementById("logout-app").addEventListener("click", () => endLocalSession("/auth/logout"));
initAuth();


/* ---------- الشات ---------- */

function bubble(text, mine, meta, attachments) {
  const node = document.createElement("div");
  node.className = "msg " + (mine ? "mine" : "theirs");
  node.textContent = text;
  for (const item of attachments || []) {
    const chip = document.createElement("span");
    chip.className = "attach-chip";
    chip.textContent = "📎 " + item.name + " (" + item.kind + ")";
    node.appendChild(chip);
    if (item.kind === "image" && item.path) {
      const img = document.createElement("img");
      img.className = "attach-thumb";
      img.alt = item.name;
      window.api.sidecarCall("/files/read?path=" + encodeURIComponent(item.path), "GET")
        .then((file) => { if (file.ok) img.src = file.dataUrl; })
        .catch(() => {});
      node.appendChild(img);
    }
  }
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
           message.role === "assistant" && message.provider ? message.provider + " · " + (message.model || "") : "",
           message.attachments);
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

let pendingAttachments = [];
function renderPendingAttachments() {
  const box = document.getElementById("chat-attachments");
  if (!box) return;
  box.innerHTML = "";
  box.hidden = !pendingAttachments.length;
  pendingAttachments.forEach((item, index) => {
    const chip = document.createElement("span");
    chip.className = "attach-chip";
    chip.textContent = "📎 " + item.name + " ";
    const remove = document.createElement("button");
    remove.className = "mini danger";
    remove.textContent = "×";
    remove.title = "شيل المرفق";
    remove.addEventListener("click", () => {
      pendingAttachments.splice(index, 1);
      renderPendingAttachments();
    });
    chip.appendChild(remove);
    box.appendChild(chip);
  });
}
async function attachChatFiles(files) {
  if (!files || !files.length || !window.SCImportFiles) return;
  const { saved, errors } = await window.SCImportFiles(files, { source: "chat" });
  pendingAttachments = pendingAttachments.concat(saved);
  renderPendingAttachments();
  if (errors.length) showBanner("اترفض: " + errors.join("؛ "));
  chatInput.focus();
}
(function wireChatAttachments() {
  const button = document.getElementById("chat-attach");
  const picker = document.getElementById("chat-file-picker");
  if (button && picker) {
    button.addEventListener("click", () => picker.click());
    picker.addEventListener("change", () => { attachChatFiles(picker.files); picker.value = ""; });
  }
  chatInput.addEventListener("paste", (event) => {
    const files = Array.from(event.clipboardData?.files || []);
    if (files.length) { event.preventDefault(); attachChatFiles(files); }
  });
  for (const eventName of ["dragover", "dragenter"]) {
    chatShell.addEventListener(eventName, (event) => event.preventDefault());
  }
  chatShell.addEventListener("drop", (event) => {
    const files = Array.from(event.dataTransfer?.files || []);
    if (files.length) { event.preventDefault(); attachChatFiles(files); }
  });
})();

async function sendChat() {
  const text = (chatInput.value || "").trim();
  const attachments = pendingAttachments;
  if (!text && !attachments.length) return;
  if (!chatId) await newChat();
  if (!chatId) { showBanner("مش قادر أفتح محادثة جديدة"); return; }
  chatInput.value = "";
  pendingAttachments = [];
  renderPendingAttachments();
  bubble(text || "📎 مرفقات", true, "", attachments);
  chatSend.disabled = true;
  /* الشات التنفيذي: لو الطلب أمر (انشر/حدّث أرقام/اكتب كابشن) بيتنفّذ فعلًا،
     ولو مش أمر بيروح للشات العادي. */
  let acted = null;
  try {
    acted = await window.api.sidecarCall("/chat/execute", "POST",
      { message: text, chatId, caption: window.SCPublishCaption || "", media: window.SCPublishMedia || "" });
  } catch (error) { acted = null; }
  if (acted && acted.handled) {
    chatSend.disabled = false;
    bubble(acted.report || "اتنفّذ", false, "تنفيذ: " + (acted.kind || ""));
    if (acted.secureLink) {
      bubble("فتحتلك صفحة آمنة على جهازك — اكتب البيانات مرة واحدة وهتتقفل لوحدها.", false, "لينك آمن");
      window.SCOpenUrl && window.SCOpenUrl(acted.secureLink);
    }
    if (acted.caption) window.SCPublishCaption = acted.caption;
    await loadChatList();
    return;
  }
  const result = await window.api.sidecarCall("/chat", "POST", {
    chatId, message: text, assistantId: chatAssistant, provider: chatProvider,
    attachments: attachments.map((item) => item.id),
  });
  chatSend.disabled = false;
  if (result.ok) {
    hideBanner();
    bubble(result.reply, false, "المزوّد: " + result.provider + " · " + result.model);
    if (result.linking) {
      /* الخادم بيحط externalUrl/section/internalUrl على كائن linking نفسه،
         مش على الرد ولا على descriptor — قراءتها من مكان غلط كانت بتخلي
         الربط الآلي من الشات ما يفتحش أي حاجة. */
      const linking = result.linking;
      const descriptor = linking.descriptor || {};
      const externalUrl = result.externalUrl || linking.externalUrl || descriptor.externalUrl;
      const section = result.section || linking.section || descriptor.section;
      if (externalUrl && window.api.openExternal) {
        const opened = await window.api.openExternal(externalUrl, "auth");
        bubble(opened.message || "اتفتح الدخول في متصفحك الخارجي؛ كمّل وارجع هنا للتحقق.", false, "ربط خارجي للدخول");
      } else if (linking.internalUrl) {
        bubble("فتحت الموقع الرسمي في المتصفح الداخلي بجلسة مستخدمك المعزولة.", false, "إدارة داخلية");
        window.SCOpenUrl(linking.internalUrl);
      } else if (section) {
        bubble("فتحتلك قسم الإعداد/الإدارة جوه التطبيق. المفاتيح تتحط في الحقول الآمنة هناك، مش في الشات.", false, "ربط داخلي للإدارة");
        select(section);
      }
    }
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
  const name = await window.SCAsk("اسم المساعد", { placeholder: "مثلاً: مساعد التسويق" });
  if (!name) return;
  const system = (await window.SCAsk("تعليماته (System prompt)",
    { multiline: true, value: "أنت مساعد مصري موجز وواضح." })) || "";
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

setInterval(() => { if (currentLocalUser) refreshHealth(); }, 5000);

/* الجدولة: كل دقيقة بنسأل المحرك لو فيه منشور مجدول ميعاده جه.
   والإنذارات (فشل نشر / جدولة فاتت / توكن منصة بايظ) بتظهر فقاعة في الشات مرة واحدة. */
const seenAlerts = new Set();

async function runDueSchedules() {
  if (!currentLocalUser || currentLocalUser.role === "viewer") return;
  try {
    const result = await window.api.sidecarCall("/assistant/publish/run-due", "POST", {});
    for (const item of (result && result.results) || []) {
      if (item.ok) {
        bubble("⏰ اتنشر مجدول: " + (((item.item || {}).permalink) || "تم"), false, "الجدولة");
      } else {
        bubble("❌ جدولة فشلت: " + (item.message || "سبب غير معروف"), false, "الجدولة");
      }
    }
  } catch (error) { /* المحرك لسه بيقوم */ }
}

async function loadAlerts() {
  if (!currentLocalUser) return;
  try {
    const data = await window.api.sidecarCall("/chat/alerts", "GET");
    for (const item of (data && data.items) || []) {
      if (seenAlerts.has(item.key)) continue;
      seenAlerts.add(item.key);
      bubble(item.text + (item.hint ? "\n" + item.hint : ""), false,
             item.level === "bad" ? "إنذار" : "تنبيه");
    }
  } catch (error) { /* المحرك لسه بيقوم */ }
}

setInterval(runDueSchedules, 60000);
setInterval(loadAlerts, 300000);
setTimeout(runDueSchedules, 10000);
setTimeout(loadAlerts, 12000);

/* ── العارض الداخلي: ملفات ومجلدات جوّه التطبيق، مفيش برنامج أو متصفح برّه ── */
function viewerShell() {
  let back = document.getElementById("viewer-back");
  if (back) return back;
  back = document.createElement("div");
  back.id = "viewer-back";
  back.className = "inst-back";
  const modal = document.createElement("div");
  modal.className = "inst-modal viewer-modal";
  modal.id = "viewer-body";
  back.appendChild(modal);
  back.addEventListener("click", (event) => { if (event.target === back) back.classList.remove("open"); });
  document.body.appendChild(back);
  return back;
}

function viewerHead(title, sub) {
  const head = document.createElement("div");
  head.className = "inst-head";
  const titles = document.createElement("div");
  titles.className = "inst-titles";
  const strong = document.createElement("strong");
  strong.textContent = title;
  titles.appendChild(strong);
  if (sub) {
    const small = document.createElement("span");
    small.className = "muted small";
    small.textContent = sub;
    titles.appendChild(small);
  }
  head.appendChild(titles);
  const close = document.createElement("button");
  close.className = "ghost small";
  close.textContent = "إغلاق";
  close.addEventListener("click", () => document.getElementById("viewer-back").classList.remove("open"));
  head.appendChild(close);
  return head;
}

window.SCOpenFile = async (path) => {
  const back = viewerShell();
  const body = document.getElementById("viewer-body");
  body.innerHTML = "";
  body.appendChild(viewerHead(String(path).split(/[\\/]/).pop() || "ملف", String(path)));
  const data = await window.api.sidecarCall("/files/read?path=" + encodeURIComponent(path), "GET");
  back.classList.add("open");
  if (!data.ok) {
    const error = document.createElement("p");
    error.className = "empty";
    error.textContent = data.message || "مش قادر أفتح الملف";
    body.appendChild(error);
    return;
  }
  if (data.kind === "image") {
    const image = document.createElement("img");
    image.className = "viewer-image";
    image.src = data.dataUrl;
    body.appendChild(image);
    return;
  }
  const pre = document.createElement("pre");
  pre.className = "viewer-text";
  pre.textContent = data.body || "";
  body.appendChild(pre);
  if (data.truncated) {
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = "الملف طويل — بيعرض أول ٤٠٠ ألف حرف.";
    body.appendChild(note);
  }
};

window.SCOpenFolder = async (path) => {
  const back = viewerShell();
  const body = document.getElementById("viewer-body");
  body.innerHTML = "";
  const data = await window.api.sidecarCall("/files/list?path=" + encodeURIComponent(path || ""), "GET");
  body.appendChild(viewerHead("مجلد التطبيق", data.path || path || ""));
  back.classList.add("open");
  if (!data.ok) {
    const error = document.createElement("p");
    error.className = "empty";
    error.textContent = data.message || "مش قادر أفتح المجلد";
    body.appendChild(error);
    return;
  }
  const list = document.createElement("div");
  list.className = "viewer-list";
  for (const item of data.items || []) {
    const row = document.createElement("button");
    row.className = "viewer-row";
    row.appendChild(Object.assign(document.createElement("span"), { className: "viewer-ico", textContent: item.dir ? "▸" : "·" }));
    row.appendChild(Object.assign(document.createElement("span"), { className: "viewer-name", textContent: item.name }));
    row.appendChild(Object.assign(document.createElement("span"), { className: "muted small", textContent: item.dir ? "مجلد" : Math.max(1, Math.round(item.size / 1024)) + " ك.ب" }));
    row.addEventListener("click", () => (item.dir ? window.SCOpenFolder(item.path) : window.SCOpenFile(item.path)));
    list.appendChild(row);
  }
  if (!(data.items || []).length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "المجلد فاضي";
    list.appendChild(empty);
  }
  body.appendChild(list);
};

/* ── مساعد المتصفح: هدف واحد → خطوات صغيرة على الصفحة اللي قدام المستخدم ──
   بيقرا الصفحة (نص + حقول + أزرار) ويسأل المزوّد خطوة واحدة، ينفّذها، ويكرر.
   مفيش متصفح برّه ومفيش تسجيل دخول بالنيابة: بيملأ ويكليك على نفس الصفحة المفتوحة. */
const AGENT_STEPS = 6;
let agentRunning = false;

function agentLog(host, text, bad) {
  host.hidden = false;
  const line = document.createElement("div");
  line.className = "agent-line" + (bad ? " bad" : "");
  line.textContent = text;
  host.appendChild(line);
  host.scrollTop = host.scrollHeight;
}

function agentPrompt(goal, snap, history) {
  return [
    "أنت مساعد بيتحكم في صفحة ويب مفتوحة جوه تطبيق. هدف المستخدم: " + goal,
    "الصفحة الحالية: " + (snap.title || "") + " — " + (snap.url || ""),
    "الحقول المتاحة (i = رقم الحقل): " + JSON.stringify((snap.fields || []).slice(0, 25)),
    "الأزرار المتاحة (i = رقم الزر): " + JSON.stringify((snap.buttons || []).slice(0, 40)),
    "نص الصفحة: " + String(snap.text || "").slice(0, 2500),
    history.length ? "الخطوات اللي عملتها: " + history.join(" | ") : "",
    "ردّ بـ JSON بس، من غير أي كلام تاني، بالشكل ده:",
    '{"action":"fill","i":0,"value":"...","why":"سبب قصير"} أو {"action":"click","i":0,"why":"..."}',
    'أو {"action":"done","why":"..."} لو الهدف اتحقق، أو {"action":"fail","why":"..."} لو مش ممكن.',
    "قواعد: خطوة واحدة في الرد. متخترعش أرقام مش موجودة. متبعتش بيانات دخول ولا أرقام كروت.",
  ].filter(Boolean).join("\n");
}

function parseAgentReply(text) {
  const raw = String(text || "");
  const start = raw.indexOf("{");
  const end = raw.lastIndexOf("}");
  if (start === -1 || end <= start) return null;
  try { return JSON.parse(raw.slice(start, end + 1)); } catch (error) { return null; }
}

async function browserAgentRun() {
  if (agentRunning) return;
  const goalInput = document.getElementById("agent-goal");
  const log = document.getElementById("agent-log");
  const goal = (goalInput.value || "").trim();
  if (!goal) { showBanner("اكتب الهدف الأول (مثلاً: املأ خانة البحث وابحث عن قهوة)"); return; }
  agentRunning = true;
  log.innerHTML = "";
  const history = [];
  try {
    for (let step = 1; step <= AGENT_STEPS && agentRunning; step++) {
      const snap = await window.api.browserSnapshot();
      if (!snap || !snap.ok) { agentLog(log, "مش قادر أقرا الصفحة: " + ((snap && snap.message) || ""), true); break; }
      const prompt = agentPrompt(goal, snap, history);
      let reply = await window.api.sidecarCall("/chat", "POST",
        { message: prompt, assistantId: chatAssistant, provider: chatProvider });
      for (let attempt = 1; !reply.ok && attempt <= 3 && agentRunning; attempt++) {
        agentLog(log, "المزوّد مشغول — محاولة " + attempt + " بعد ٤ ثواني");
        await new Promise((r) => setTimeout(r, 4000));
        reply = await window.api.sidecarCall("/chat", "POST",
          { message: prompt, assistantId: chatAssistant, provider: chatProvider });
      }
      if (!reply.ok) { agentLog(log, "المزوّد مش راضي يرد: " + (reply.message || ""), true); break; }
      const plan = parseAgentReply(reply.reply);
      if (!plan) { agentLog(log, "رد الموديل مش مفهوم: " + String(reply.reply || "").slice(0, 120), true); break; }
      if (plan.action === "done") { agentLog(log, "✅ خلصت: " + (plan.why || "")); break; }
      if (plan.action === "fail") { agentLog(log, "❌ مش ممكن: " + (plan.why || ""), true); break; }
      const acted = await window.api.browserAct({ kind: plan.action, i: plan.i, value: plan.value });
      const label = plan.action === "fill" ? ("كتبت في الحقل " + plan.i + ": " + String(plan.value || "").slice(0, 40))
                                          : ("دوست على الزر " + plan.i);
      agentLog(log, "خطوة " + step + ": " + label + (plan.why ? " — " + plan.why : ""), !acted || !acted.ok);
      if (!acted || !acted.ok) { agentLog(log, "الخطوة فشلت: " + ((acted && acted.message) || "العنصر مش موجود"), true); break; }
      history.push(plan.action + ":" + (plan.i ?? ""));
      await new Promise((r) => setTimeout(r, 1200));
    }
  } catch (error) {
    agentLog(log, "وقفت بسبب خطأ: " + error.message, true);
  } finally {
    agentRunning = false;
  }
}

/* شريط التحديث: بيوضّح الحالة، ولو الفحص بعد التحديث فشل بيدي لينك النسخة السابقة */
function updateBanner(state) {
  if (!state) return;
  let bar = document.getElementById("update-banner");
  const interesting = ["rolled-back", "ready", "error", "available"];
  if (interesting.indexOf(state.status) === -1) {
    if (bar) bar.remove();
    return;
  }
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "update-banner";
    bar.className = "update-banner";
    document.body.appendChild(bar);
  }
  bar.innerHTML = "";
  const text = document.createElement("span");
  const label = {
    "rolled-back": state.message || "رجعنا النسخة الاحتياطية",
    ready: "فيه تحديث " + (state.version || "") + " منزّل — يتثبّت بعد ما توافق",
    available: "فيه تحديث " + (state.version || "") + " بينزل في الخلفية",
    error: "التحديث فيه مشكلة: " + (state.message || ""),
  }[state.status] || state.message || "";
  text.textContent = label;
  bar.appendChild(text);
  if (state.status === "rolled-back") {
    const link = document.createElement("button");
    link.className = "link";
    link.textContent = "نزّل النسخة السابقة" + (state.fromVersion ? " (" + state.fromVersion + ")" : "");
    link.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(state.previousUrl ||
      "https://github.com/wasla-damietta/social-dashboard/releases"));
    bar.appendChild(link);
  }
  if (state.status === "ready") {
    const install = document.createElement("button");
    install.className = "primary small";
    install.textContent = "حدّث وأعد التشغيل";
    install.addEventListener("click", async () => {
      const result = await window.api.updateInstall();
      if (!result.ok) {
        text.textContent = result.message || "مش قادر أثبّت التحديث";
        return;
      }
      text.textContent = "بنعمل نسخة احتياطية وتثبّت… هيفتح لوحده";
    });
    bar.appendChild(install);
  }
  const close = document.createElement("button");
  close.className = "link";
  close.textContent = "إخفاء";
  close.addEventListener("click", () => bar.remove());
  bar.appendChild(close);
}

/* لو الصفحة اللي في المتصفح الداخلي مش HTML (CSS/JS/JSON) أو فشل التحميل:
   مش بنعرضها كصفحة، بنعرض نصها في لوحة مفهومة جوه التطبيق. */
function showBrowserDocument(payload) {
  if (!payload) return;
  let panel = document.getElementById("browser-doc");
  if (!panel) {
    panel = document.createElement("div");
    panel.id = "browser-doc";
    panel.className = "browser-doc";
    document.body.appendChild(panel);
  }
  panel.innerHTML = "";
  const head = document.createElement("div");
  head.className = "browser-doc-head";
  const title = document.createElement("strong");
  const failed = payload.type === "failed";
  title.textContent = failed ? "الصفحة مش راضية تفتح" : "المحتوى ده ملف مش صفحة (" + (payload.type || "غير معروف") + ")";
  head.appendChild(title);
  const close = document.createElement("button");
  close.className = "mini";
  close.textContent = "✕";
  close.addEventListener("click", () => panel.remove());
  head.appendChild(close);
  panel.appendChild(head);
  const url = document.createElement("p");
  url.className = "hint ltr";
  url.textContent = payload.url || "";
  panel.appendChild(url);
  const note = document.createElement("p");
  note.className = "hint";
  note.textContent = failed
    ? "جرّب تفتحها تاني، أو من رابط تاني لنفس الصفحة."
    : "ده مش رابط صفحة ويب، ده ملف (زي CSS أو JavaScript). الرابط اللي بيفتح صفحة المنصة هو صفحة الموقع نفسها، مش ملف الستايل.";
  panel.appendChild(note);
  const pre = document.createElement("pre");
  pre.className = "log";
  pre.textContent = (payload.text || "").slice(0, 20000);
  panel.appendChild(pre);
  const actions = document.createElement("div");
  actions.className = "add-row";
  const copy = document.createElement("button");
  copy.className = "mini";
  copy.textContent = "انسخ المحتوى";
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(payload.text || ""); copy.textContent = "اتنسخ"; }
    catch (error) { copy.textContent = "مش قادر أنسخ"; }
  });
  actions.appendChild(copy);
  panel.appendChild(actions);
}

if (window.api && window.api.onBrowserDocument) window.api.onBrowserDocument(showBrowserDocument);

if (window.api && window.api.onUpdateState) window.api.onUpdateState(updateBanner);
if (window.api && window.api.updateStatus) {
  window.api.updateStatus().then((state) => {
    if (state && (state.status === "rolled-back" || state.status === "ready")) updateBanner(state);
  }).catch(() => {});
}

/* رقم الإصدار الحقيقي في الفوتر — من app.getVersion() مش نص ثابت */
if (window.api && window.api.appVersion) {
  window.api.appVersion().then((info) => {
    const slot = document.getElementById("app-version");
    if (!slot || !info) return;
    slot.textContent = "الإصدار " + (info.version || "?") + (info.packaged ? "" : " · تطوير");
    slot.title = "Electron " + (info.electron || "");
  }).catch(() => {});
}

/* قناة التحديث: بعد ما التطبيق يفتح، بنسأل عن آخر إصدار معلّم latest ونعرض
   شريط لو فيه أحدث من اللي شغال. مرة واحدة في التشغيل، ومش بيوقف أي حاجة. */
function newVersionBanner(info) {
  if (!info || !info.newer) return;
  if (document.getElementById("update-banner")) return;
  const bar = document.createElement("div");
  bar.id = "update-banner";
  bar.className = "update-banner";
  const text = document.createElement("span");
  text.textContent = "فيه نسخة جديدة " + info.latest + " (إنت على " + info.current + ")";
  const open = document.createElement("button");
  open.className = "primary";
  open.textContent = "افتح صفحة الإصدارات";
  open.addEventListener("click", () => window.SCOpenUrl && window.SCOpenUrl(info.url));
  const close = document.createElement("button");
  close.className = "mini";
  close.textContent = "✕";
  close.title = "اقفل التنبيه";
  close.addEventListener("click", () => bar.remove());
  bar.appendChild(text);
  bar.appendChild(open);
  bar.appendChild(close);
  document.body.appendChild(bar);
}

if (window.api && window.api.latestRelease) {
  setTimeout(() => {
    window.api.latestRelease().then(newVersionBanner).catch(() => {});
  }, 5000);
}
