// واجهة الهيكل: سايدبار + تبديل أقسام + شريط مفضلة للمتصفح الداخلي
const SECTIONS = [
  { id: "home", label: "الرئيسية", icon: "⌂" },
  { id: "agents", label: "المساعدين", icon: "☰" },
  { id: "providers", label: "المزوّدين", icon: "⚿" },
  { id: "content", label: "المحتوى والتقارير", icon: "▤" },
  { id: "games", label: "الألعاب والبث", icon: "◈" },
  { id: "studio", label: "استوديو التوليد", icon: "✦" },
  { id: "library", label: "مكتبة البحوث", icon: "▣" },
  { id: "publish", label: "بنشات النشر", icon: "➤" },
  { id: "academy", label: "الأكاديمية", icon: "◎" },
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
const messagesBox = document.getElementById("messages");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const chatBanner = document.getElementById("chat-banner");
const chatBannerText = document.getElementById("chat-banner-text");
const providersBox = document.getElementById("providers");

let chatHistory = [];

let active = "home";
let ctxUrl = "";

function renderNav() {
  nav.innerHTML = "";
  for (const section of SECTIONS) {
    const button = document.createElement("button");
    button.dataset.id = section.id;
    button.className = section.id === active ? "active" : "";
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
  shell.hidden = !isBrowser;
  chatPanel.hidden = !isChat;
  providersPanel.hidden = !isProviders;
  content.hidden = isBrowser || isChat || isProviders;
  const rect = shell.getBoundingClientRect();
  window.api.showBrowser(isBrowser, {
    left: Math.round(rect.left),
    top: Math.round(rect.bottom),
    width: Math.round(rect.width),
  });
  if (isChat) refreshHealth();
  if (isProviders) renderProviders();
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

async function sendChat() {
  const text = (chatInput.value || "").trim();
  if (!text) return;
  chatInput.value = "";
  bubble(text, true);
  chatHistory.push({ role: "user", content: text });
  chatSend.disabled = true;
  const result = await window.api.chat({ messages: chatHistory.slice(-12) });
  chatSend.disabled = false;
  if (result.ok) {
    hideBanner();
    chatHistory.push({ role: "assistant", content: result.reply });
    bubble(result.reply, false, "المزوّد: " + result.provider + " · " + result.model);
  } else {
    // رسالة واحدة بس فوق الشات — مش فقاعة خطأ مع كل رسالة
    showBanner(result.message || "مفيش رد");
    chatHistory.pop();
  }
}

chatSend.addEventListener("click", sendChat);
chatInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendChat(); }
});
document.getElementById("chat-banner-action").addEventListener("click", () => select("providers"));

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

    if (item.website) {
      const site = document.createElement("button");
      site.className = "ghost";
      site.textContent = "احصل على مفتاح";
      site.title = item.website;
      site.addEventListener("click", () => window.api.openExternal(item.website));
      row.appendChild(site);
    }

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
