// Social Counter — واجهة Electron. المتصفح الداخلي كروم حقيقي (WebContentsView).
const { app, BrowserWindow, Notification, WebContentsView, ipcMain, Menu, Tray, dialog, clipboard, nativeImage, shell, session, safeStorage, desktopCapturer, screen } = require("electron");
const updater = require("./updater");
const { createRememberLogin } = require("./remember_login");
const rtmp = require("./rtmp_broadcast");
const montage = require("./montage_export");
const { createBroadcastWs } = require("./broadcast_ws");
const broadcastWs = createBroadcastWs();
const { spawn } = require("node:child_process");
const crypto = require("node:crypto");
const path = require("node:path");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");

const DEFAULT_BOOKMARKS = require("./bookmarks.json");
const BROWSER_BAR_HEIGHT = 92; // شريط العنوان + شريط المفضلة

let win = null;
let view = null;
let browserHost = null; /* النافذة اللي شايلة المتصفح الداخلي (رئيسية أو منفصلة) */
const detachedWindows = new Set();
let viewVisible = false;
let lastBox = null;
let sidecar = null;
let localSession = "";
let browserPartition = "persist:main";
let browserUserKey = "legacy";
let tray = null;
let quitting = false;
let backgroundSettings = { tray: false, startWithWindows: false, paused: false };
function backgroundSettingsPath() {
  return path.join(app.getPath("userData"), "background-settings.json");
}
function loadBackgroundSettings() {
  try {
    const data = JSON.parse(fs.readFileSync(backgroundSettingsPath(), "utf8"));
    backgroundSettings = { tray: !!data.tray, startWithWindows: !!data.startWithWindows,
                           paused: !!data.paused };
  } catch (error) { /* defaults */ }
  return backgroundSettings;
}
function saveBackgroundSettings() {
  try {
    fs.mkdirSync(path.dirname(backgroundSettingsPath()), { recursive: true });
    fs.writeFileSync(backgroundSettingsPath(), JSON.stringify(backgroundSettings, null, 2), "utf8");
  } catch (error) { console.error("background settings", error.message); }
}
function applyBackgroundSettings() {
  try {
    app.setLoginItemSettings({ openAtLogin: !!backgroundSettings.startWithWindows,
                               openAsHidden: !!backgroundSettings.tray });
  } catch (error) { /* غير متاح على المنصة */ }
  if (backgroundSettings.tray && !tray) {
    try {
      const icon = nativeImage.createFromPath(path.join(__dirname, "adham.png"));
      tray = new Tray(icon.isEmpty() ? nativeImage.createEmpty() : icon.resize({ width: 16, height: 16 }));
      tray.setToolTip("Social Counter");
      tray.setContextMenu(Menu.buildFromTemplate([
        { label: "فتح Social Counter", click: () => { if (win) { win.show(); win.focus(); } else createWindow(); } },
        { label: backgroundSettings.paused ? "استئناف الخلفية" : "إيقاف مؤقت للخلفية",
          click: () => { backgroundSettings.paused = !backgroundSettings.paused; saveBackgroundSettings(); applyBackgroundSettings(); } },
        { type: "separator" },
        { label: "خروج", click: () => { quitting = true; app.quit(); } },
      ]));
      tray.on("click", () => { if (win) { win.show(); win.focus(); } });
    } catch (error) { console.error("tray", error.message); }
  }
  if (!backgroundSettings.tray && tray) { tray.destroy(); tray = null; }
}
ipcMain.handle("app:background", async (_e, payload) => {
  if (payload && typeof payload === "object") {
    if ("tray" in payload) backgroundSettings.tray = !!payload.tray;
    if ("startWithWindows" in payload) backgroundSettings.startWithWindows = !!payload.startWithWindows;
    if ("paused" in payload) backgroundSettings.paused = !!payload.paused;
    saveBackgroundSettings();
    applyBackgroundSettings();
  }
  return { ok: true, ...backgroundSettings,
           platform: process.platform,
           note: "الخلفية/التراي وبدء ويندوز حسب دعم Electron/Windows؛ الإيقاف المؤقت يوقف الجدولة من الواجهة." };
});

function sidecarCommand() {
  // في النسخة المبنية: sidecar.exe جوه resources/sidecar (PyInstaller)
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, "sidecar",
                          process.platform === "win32" ? "sidecar.exe" : "sidecar");
    return { command: exe, args: [] };
  }
  const python = process.env.SIDECAR_PYTHON || (process.platform === "win32" ? "python" : "python3");
  return { command: python, args: [path.join(__dirname, "sidecar", "server.py")] };
}

function startSidecar() {
  const token = crypto.randomBytes(24).toString("hex");
  const { command, args } = sidecarCommand();
  const child = spawn(command, args, {
    env: { ...process.env, SIDECAR_TOKEN: token, SIDECAR_PORT: "0" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  sidecar = { child, token, port: 0 };
  child.stderr.on("data", (data) => console.error("sidecar:", data.toString().slice(0, 400)));
  child.on("exit", (code) => console.error("sidecar exited", code));
  return new Promise((resolve) => {
    let buffer = "";
    child.stdout.on("data", (data) => {
      buffer += data.toString();
      const line = buffer.split("\n")[0];
      try {
        const info = JSON.parse(line);
        if (info.port) { sidecar.port = info.port; resolve(true); }
      } catch (error) { /* لسه مفيش سطر كامل */ }
    });
    setTimeout(() => resolve(Boolean(sidecar.port)), 8000);
  });
}

async function sidecarCall(pathname, options = {}) {
  if (!sidecar || !sidecar.port) throw new Error("المحرك المحلي مش شغال");
  const response = await fetch("http://127.0.0.1:" + sidecar.port + pathname, {
    signal: AbortSignal.timeout(120000),
    ...options,
    headers: { "content-type": "application/json", "x-sidecar-token": sidecar.token,
               ...(localSession ? { "x-local-session": localSession } : {}),
               ...(options.headers || {}) },
  });
  return response.json();
}

ipcMain.handle("sidecar:health", async () => {
  try { return { ok: true, ...(await sidecarCall("/health")) }; }
  catch (error) { return { ok: false, message: error.message }; }
});
ipcMain.handle("sidecar:providers", async () => sidecarCall("/providers"));
ipcMain.handle("sidecar:chat", async (_e, payload) =>
  sidecarCall("/chat", { method: "POST", body: JSON.stringify(payload) }));
ipcMain.handle("sidecar:keyAdd", async (_e, payload) =>
  sidecarCall("/keys", { method: "POST", body: JSON.stringify(payload) }));
ipcMain.handle("sidecar:keyDelete", async (_e, payload) =>
  sidecarCall("/keys/delete", { method: "POST", body: JSON.stringify(payload) }));
ipcMain.handle("sidecar:test", async (_e, payload) =>
  sidecarCall("/test", { method: "POST", body: JSON.stringify(payload) }));
ipcMain.handle("auth:setSession", async (_e, token, user) => {
  localSession = typeof token === "string" ? token : "";
  const legacy = !user || user.legacyWorkspace;
  const rawKey = legacy ? "legacy" : String(user.id || user.profileId || "user");
  const nextKey = rawKey.replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 64) || "user";
  const nextPartition = legacy ? "persist:main" : "persist:user-" + nextKey;
  if (nextKey !== browserUserKey || nextPartition !== browserPartition) {
    browserUserKey = nextKey;
    browserPartition = nextPartition;
    if (view) {
      try { (browserHost || win).contentView.removeChildView(view); } catch (error) { /* ignore */ }
      browserHost = null;
      try { view.webContents.close(); } catch (error) { /* ignore */ }
      view = null;
      viewVisible = false;
    }
  }
  if (!localSession && view) {
    try { view.webContents.loadURL("about:blank"); } catch (error) { /* ignore */ }
    layoutBrowser(false);
  }
  return { ok: true, browserPartition };
});
/* «تذكّر بيانات الدخول»: اسم المستخدم + توكن الجلسة مشفّرًا بـsafeStorage
   (تخزين نظام التشغيل). كلمة السر لا تُحفظ أبدًا، والتوكن لا يرجع للواجهة. */
function rememberStore() {
  return createRememberLogin({
    filePath: path.join(app.getPath("userData"), "remember-login.json"),
    safeStorage,
  });
}
ipcMain.handle("auth:rememberSave", async (_e, username) =>
  rememberStore().save(username, localSession));
ipcMain.handle("auth:rememberLoad", async () => {
  const loaded = rememberStore().load();
  if (loaded.sessionToken && !localSession) localSession = loaded.sessionToken;
  return { ok: true, username: loaded.username,
           hasSession: Boolean(loaded.sessionToken) };
});
ipcMain.handle("auth:rememberClear", async (_e, keepUsername) => {
  if (keepUsername) return rememberStore().clearSession();
  return rememberStore().clear();
});
/* مسارات للعملية الرئيسية بس: مفاتيح البث الكاملة ما تعدّيش على الواجهة
 * أبدًا، حتى لو الواجهة طلبت المسار بالاسم عبر القناة العامة. */
const MAIN_ONLY_SIDECAR_PATHS = new Set(["/big-batch/broadcast-targets"]);
ipcMain.handle("sidecar:call", async (_e, pathname, method, payload) => {
  if (MAIN_ONLY_SIDECAR_PATHS.has(String(pathname || "").split("?")[0])) {
    return { ok: false, code: "main-only",
             message: "المسار ده للعملية الرئيسية بس — مفاتيح البث مش بتطلع للواجهة." };
  }
  const options = method === "POST"
    ? { method: "POST", body: JSON.stringify(payload === undefined ? {} : payload) }
    : {};
  return sidecarCall(pathname, options);
});

/* ---------- v0.1.54: البث الخارجي الفعلي RTMP ----------
 * الواجهة تبعت قطع MediaRecorder لستريم البرنامج، وهنا بنجيب المنصات
 * المفعّلة بمفاتيحها من الـ sidecar المصادَق عليه (main-side بس)،
 * ونشغّل ffmpeg يحوّل H.264/AAC ويبعت FLV بـ tee لكل المنصات.
 * الحالة الراجعة للواجهة عربية ومن غير أي مفتاح أو رابط كامل. */
let rtmpSession = null;
let rtmpFfmpegCache = undefined; // undefined=لسه ما اتفحصش، null=مش موجود
function rtmpSearchOptions() {
  return {
    resourcesPath: process.resourcesPath,
    appPath: app.getAppPath(),
    userDataPath: app.getPath("userData"),
  };
}
function rtmpFfmpeg(refresh) {
  if (refresh || rtmpFfmpegCache === undefined) {
    rtmpFfmpegCache = rtmp.findFfmpeg(rtmpSearchOptions());
  }
  return rtmpFfmpegCache;
}
function sendRtmpState(state) {
  if (win && !win.isDestroyed()) win.webContents.send("rtmp:state", state);
}
function rtmpPublicStatus() {
  const ffmpeg = rtmpFfmpeg(false);
  return {
    ok: true,
    broadcast: rtmpSession ? rtmpSession.publicState()
      : { state: "idle", live: false, platforms: [] },
    ffmpeg: ffmpeg
      ? { found: true, version: ffmpeg.version, source: ffmpeg.source,
          hasX264: ffmpeg.hasX264, hasAac: ffmpeg.hasAac, hasRtmp: ffmpeg.hasRtmp }
      : { found: false },
    canInstallFfmpeg: process.platform === "win32" && !ffmpeg,
  };
}
ipcMain.handle("rtmp:status", async () => rtmpPublicStatus());
ipcMain.handle("rtmp:install-ffmpeg", async () => {
  const existing = rtmpFfmpeg(true);
  if (existing) {
    return { ok: true, message: "ffmpeg موجود أصلًا (إصدار " + existing.version + ") — ابدأ البث." };
  }
  const result = await rtmp.installFfmpeg({
    userDataPath: app.getPath("userData"),
    onProgress: (progress) => sendRtmpState({ state: "installing-ffmpeg", ...progress }),
  });
  if (result.ok) rtmpFfmpegCache = result.ffmpeg;
  return { ok: result.ok, code: result.code, message: result.message,
           ffmpeg: result.ok ? { found: true, version: result.ffmpeg.version,
                                 source: result.ffmpeg.source } : { found: false } };
});
ipcMain.handle("rtmp:start", async (_e, meta) => {
  if (rtmpSession && rtmpSession.child) {
    return { ok: false, code: "already-live", message: "فيه بث خارجي شغال بالفعل — وقّفه الأول." };
  }
  const info = meta && typeof meta === "object" ? meta : {};
  if (!info.width || !info.height) {
    return { ok: false, code: "no-source",
      message: "مفيش مصدر صورة شغال للبث — شغّل الكاميرا أو شارك الشاشة/اللعبة الأول." };
  }
  let targetsResult;
  try {
    targetsResult = await sidecarCall("/big-batch/broadcast-targets",
      { method: "POST", body: "{}" });
  } catch (error) {
    return { ok: false, code: "sidecar",
      message: "المحرك المحلي مش بيرد، فمقدرناش نقرا منصات البث المحفوظة: " + error.message };
  }
  if (!targetsResult || !targetsResult.ok) {
    return { ok: false, code: "targets",
      message: (targetsResult && targetsResult.message) ||
        "مقدرناش نقرا منصات البث المحفوظة — اتأكد إنك داخل التطبيق وجرّب تاني." };
  }
  const validated = rtmp.validateTargets(targetsResult.targets);
  if (!validated.ok) return validated;
  const ffmpeg = rtmpFfmpeg(true);
  if (!ffmpeg) {
    return { ok: false, code: "ffmpeg-missing",
      canInstallFfmpeg: process.platform === "win32",
      message: rtmp.ffmpegMissingMessage(process.platform) };
  }
  if (!ffmpeg.hasX264 || !ffmpeg.hasAac || !ffmpeg.hasRtmp) {
    return { ok: false, code: "ffmpeg-unusable",
      message: "ffmpeg الموجود ناقصه " +
        [!ffmpeg.hasX264 && "ترميز H.264 (libx264)", !ffmpeg.hasAac && "ترميز AAC",
         !ffmpeg.hasRtmp && "بروتوكول RTMP"].filter(Boolean).join(" و") +
        " — ثبّت بناءً كاملًا من ffmpeg وخليه في PATH." };
  }
  rtmpSession = new rtmp.BroadcastSession({
    ffmpegPath: ffmpeg.path,
    targets: validated.targets,
    meta: { width: info.width, height: info.height,
            hasAudio: info.hasAudio !== false },
    onState: sendRtmpState,
  });
  const started = rtmpSession.start();
  if (!started.ok) rtmpSession = null;
  return started;
});
ipcMain.handle("rtmp:chunk", async (_e, chunk) => {
  if (!rtmpSession) {
    return { ok: false, code: "not-live", message: "البث الخارجي مش شغال." };
  }
  const buffer = Buffer.isBuffer(chunk) ? chunk
    : chunk instanceof ArrayBuffer ? Buffer.from(chunk)
    : ArrayBuffer.isView(chunk) ? Buffer.from(chunk.buffer, chunk.byteOffset, chunk.byteLength)
    : null;
  if (!buffer) return { ok: false, code: "bad-chunk", message: "قطعة بث غير صالحة." };
  return rtmpSession.write(buffer);
});
ipcMain.handle("rtmp:stop", async () => {
  if (!rtmpSession) return { ok: true, state: "stopped", live: false,
                              message: "البث الخارجي مش شغال أصلًا." };
  const session = rtmpSession;
  const result = await session.stop();
  if (rtmpSession === session) rtmpSession = null;
  return result;
});
/* ---------- تصدير المونتاج MP4 داخل التطبيق ---------- */
let montageSession = null;
ipcMain.handle("montage:export-status", async () => {
  const ffmpeg = rtmpFfmpeg(false);
  return { ok: true, ffmpeg: ffmpeg ? { found: true, version: ffmpeg.version, hasX264: ffmpeg.hasX264, hasAac: ffmpeg.hasAac } : { found: false },
           canInstallFfmpeg: process.platform === "win32" && !ffmpeg };
});
ipcMain.handle("montage:export-start", async (_e, meta) => {
  if (montageSession) return { ok: false, message: "فيه تصدير شغال بالفعل — استناه يخلص." };
  const ffmpeg = rtmpFfmpeg(true);
  if (!ffmpeg) return { ok: false, code: "ffmpeg-missing", canInstallFfmpeg: process.platform === "win32",
    message: rtmp.ffmpegMissingMessage(process.platform) };
  if (!ffmpeg.hasX264 || !ffmpeg.hasAac) return { ok: false, code: "ffmpeg-unusable",
    message: "ffmpeg الموجود ناقصه ترميز H.264 أو AAC — ثبّت بناءً كاملًا." };
  montageSession = new montage.MontageExportSession({
    ffmpegPath: ffmpeg.path,
    directory: path.join(app.getPath("userData"), "montage-exports"),
    meta: meta && typeof meta === "object" ? meta : {},
  });
  const started = montageSession.start();
  if (!started.ok) montageSession = null;
  return started;
});
ipcMain.handle("montage:export-chunk", async (_e, chunk) => {
  if (!montageSession) return { ok: false, message: "جلسة التصدير مش شغالة." };
  return montageSession.write(chunk);
});
ipcMain.handle("montage:export-finish", async () => {
  if (!montageSession) return { ok: false, message: "جلسة التصدير مش شغالة." };
  const session = montageSession; montageSession = null;
  return session.finish();
});
ipcMain.handle("montage:export-abort", async () => {
  if (!montageSession) return { ok: true };
  const session = montageSession; montageSession = null;
  return session.abort();
});

async function stopRtmpBroadcast() {
  if (!rtmpSession) return;
  const session = rtmpSession;
  rtmpSession = null;
  try { await session.stop(2500); } catch { /* بنقفل التطبيق */ }
}

ipcMain.handle("dialog:pickFolder", async () => {
  const result = await dialog.showOpenDialog(win, { properties: ["openDirectory", "createDirectory"] });
  return result.canceled || !result.filePaths.length ? "" : result.filePaths[0];
});

ipcMain.handle("dialog:pickFile", async () => {
  const result = await dialog.showOpenDialog(win, {
    properties: ["openFile"],
    filters: [{ name: "نسخة احتياطية", extensions: ["zip"] }],
  });
  return result.canceled || !result.filePaths.length ? "" : result.filePaths[0];
});

/* مفيش فتح برّه التطبيق خلاص: أي ملف أو مجلد بيتعرض في العارض الداخلي
   (sidecar /files/read و /files/list). لو حد نادى المسار القديم بيرجع رسالة واضحة. */
ipcMain.handle("shell:openPath", async () => "");

/* الدخول/الموافقة/كلمة المرور/2FA/passkey في متصفح النظام الخارجي.
   الإدارة واللوحات والوثائق بعد الربط في المتصفح الداخلي. الفتح الخارجي
   مقصور على HTTPS لجهات رسمية معروفة (أو mailto للدعم)، من غير بيانات
   دخول في الرابط أو عناوين محلية/خاصة. */
const EXTERNAL_HOST_SUFFIXES = [
  "google.com", "youtube.com", "facebook.com", "instagram.com", "threads.net",
  "threads.com", "meta.com", "tiktok.com", "x.com", "twitter.com",
  "linkedin.com", "reddit.com", "apple.com", "microsoft.com", "github.com",
  "telegram.org", "t.me", "discord.com", "bsky.app", "mastodon.social",
  "openai.com", "anthropic.com", "ai.google.dev", "groq.com", "mistral.ai",
  "cohere.com", "deepseek.com", "x.ai", "huggingface.co", "replicate.com",
  "stability.ai", "elevenlabs.io", "runwayml.com", "canva.com", "capcut.com", "vidiq.com",
  "adobe.com", "cloudflare.com", "openrouter.ai", "together.ai",
  "fireworks.ai", "perplexity.ai", "character.ai", "leonardo.ai",
  "ideogram.ai", "play.ht", "pollinations.ai", "ollama.com", "lmstudio.ai",
  "snapchat.com", "pinterest.com", "twitch.tv", "bsky.app", "tumblr.com",
  "bere.al", "clubhouse.com", "quora.com", "truthsocial.com", "nextdoor.com",
  "lemmy.world", "weibo.com", "kuaishou.com", "naver.com", "zalo.me",
  "kakao.com", "line.me", "wechat.com", "vk.com", "lemon8-app.com",
  "whatsapp.com", "developers.facebook.com", "business.facebook.com",
];
function externalUrlAllowed(raw) {
  let parsed;
  try { parsed = new URL(String(raw || "").trim()); } catch { return null; }
  if (parsed.protocol === "mailto:") return parsed;
  if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
  const host = parsed.hostname.toLowerCase().replace(/\.$/, "");
  if (!host || host === "localhost" || host.endsWith(".local") ||
      host.endsWith(".internal") || /^\d+\.\d+\.\d+\.\d+$/.test(host) ||
      host.includes(":")) return null;
  const allowed = EXTERNAL_HOST_SUFFIXES.some((suffix) =>
    host === suffix || host.endsWith("." + suffix));
  return allowed ? parsed : null;
}
async function openExternalAllowed(raw, purpose) {
  const parsed = externalUrlAllowed(raw);
  if (!parsed) return { ok: false, external: false, message: "اللينك الخارجي ده مش من جهة رسمية مسموحة" };
  await shell.openExternal(parsed.toString());
  return { ok: true, external: true, purpose: purpose || "auth", url: parsed.toString(),
           message: "اتفتح في متصفحك الخارجي للدخول/الموافقة. كمّل هناك وارجع للتطبيق؛ الربط هيتأكد هنا قبل ما يبقى متصل." };
}
ipcMain.handle("shell:openExternal", async (_event, url, purpose) =>
  openExternalAllowed(url, purpose));

/* المشاركة من المعرض: مسار في الحافظة، الصورة نفسها في الحافظة، أو إظهار الملف
   في مجلده. مفيش فتح الملف ببرنامج برّه التطبيق. */
ipcMain.handle("media:copyText", async (_event, value) => {
  const text = String(value || "");
  if (!text) return { ok: false, message: "مفيش نص أنسخه" };
  clipboard.writeText(text);
  return { ok: true, text };
});

ipcMain.handle("media:copyImage", async (_event, filePath) => {
  const target = String(filePath || "");
  if (!target || !fs.existsSync(target)) return { ok: false, message: "الملف مش موجود" };
  const image = nativeImage.createFromPath(target);
  if (image.isEmpty()) return { ok: false, message: "الصورة مش مقروءة" };
  clipboard.writeImage(image);
  return { ok: true, bytes: image.getSize() };
});

ipcMain.handle("media:showInFolder", async (_event, filePath) => {
  const target = String(filePath || "");
  if (!target || !fs.existsSync(target)) return { ok: false, message: "الملف مش موجود" };
  shell.showItemInFolder(target);
  return { ok: true };
});

function bookmarksPath() {
  return path.join(app.getPath("userData"), browserUserKey === "legacy" ? "bookmarks.json" : "bookmarks-" + browserUserKey + ".json");
}

function loadBookmarks() {
  try {
    const data = JSON.parse(fs.readFileSync(bookmarksPath(), "utf8"));
    if (Array.isArray(data)) return data;
  } catch (error) {
    // أول تشغيل: نزرع القائمة المفيدة
  }
  saveBookmarks(DEFAULT_BOOKMARKS);
  return DEFAULT_BOOKMARKS.slice();
}

function saveBookmarks(items) {
  try {
    fs.mkdirSync(path.dirname(bookmarksPath()), { recursive: true });
    fs.writeFileSync(bookmarksPath(), JSON.stringify(items, null, 2), "utf8");
  } catch (error) {
    console.error("bookmarks save failed", error.message);
  }
}

/* المتصفح الداخلي للإدارة بعد الربط، وبيقدّم نفسه بصدق كمتصفح Electron.
   مفيش تزييف User-Agent أو client hints لتجاوز قيود الدخول المدمج؛
   الدخول نفسه بيروح لمتصفح النظام الخارجي. */
/* ── تسجيل الدخول وOAuth: بيتم في متصفح النظام، مش جوه التطبيق ──
   جوجل وميتا بيرفضوا الدخول من أي متصفح مدمج ("This browser or app may not be
   secure")، وتغيير الـUser-Agent لوحده مش بيكفي. فبنحوّل أي صفحة دخول/موافقة
   لمتصفح النظام، والمتصفح الداخلي بيعرض شريط يوضّح إن الدخول بيحصل برّه. */
const AUTH_RULES = [
  [/(^|\.)accounts\.google\.com$/i, "google"],
  [/(^|\.)accounts\.youtube\.com$/i, "google"],
  [/(^|\.)appleid\.apple\.com$/i, "apple"],
  [/(^|\.)facebook\.com$/i, "meta", /(login|oauth|dialog|checkpoint|recover)/i],
  [/(^|\.)instagram\.com$/i, "meta", /(accounts\/login|oauth|accounts\/emailsignup|challenge)/i],
  [/(^|\.)threads\.(net|com)$/i, "meta", /(login|oauth)/i],
  [/(^|\.)tiktok\.com$/i, "tiktok", /(login|oauth|auth|passport)/i],
  [/(^|\.)(twitter|x)\.com$/i, "x", /(login|oauth|i\/flow|i\/oauth)/i],
  [/(^|\.)linkedin\.com$/i, "linkedin", /(login|oauth|uas\/login|checkpoint)/i],
  [/(^|\.)reddit\.com$/i, "reddit", /(login|oauth)/i],
];

const AUTH_LABELS = {
  google: "جوجل", meta: "فيسبوك/إنستجرام", apple: "آبل", tiktok: "تيك توك",
  x: "إكس (تويتر)", linkedin: "لينكدإن", reddit: "ريديت",
};

function authProvider(raw) {
  let parsed;
  try { parsed = new URL(String(raw || "")); } catch { return ""; }
  if (!/^https?:$/.test(parsed.protocol)) return "";
  const host = parsed.hostname.toLowerCase();
  const path = (parsed.pathname || "/").toLowerCase() + (parsed.search || "").toLowerCase();
  for (const [hostRe, provider, pathRe] of AUTH_RULES) {
    if (!hostRe.test(host)) continue;
    if (pathRe && !pathRe.test(path)) continue;
    return provider;
  }
  return "";
}

function notifyAuthPage(url, provider, external) {
  const who = provider || authProvider(url);
  if (win && !win.isDestroyed()) {
    win.webContents.send("browser:auth", { url, provider: who, external: !!external,
      label: AUTH_LABELS[who] || "المنصة",
      message: external
        ? "اتفتح الدخول في متصفحك الخارجي. كمّل الموافقة هناك وارجع هنا؛ Muse هيتحقق قبل ما يقول متصل."
        : "صفحة دخول/موافقة: هتتفتح في متصفحك الخارجي، والإدارة بعد الربط هتفضل جوه التطبيق." });
  }
}
async function routeAuthExternal(url, provider) {
  const result = await openExternalAllowed(url, "auth");
  notifyAuthPage(url, provider, result.ok);
  return result;
}

function browserSession() {
  return session.fromPartition(browserPartition);
}

function createBrowserView() {
  if (view) return view;
  browserSession();
  view = new WebContentsView({
    webPreferences: { sandbox: true, contextIsolation: true, partition: browserPartition },
  });
  /* لو الصفحة اللي وصلناها مش HTML (CSS أو JS أو JSON)، مش بنعرضها كصفحة:
     بنبعت نصها للتطبيق يعرضه في عارض نصي مفهوم. */
  view.webContents.on("did-finish-load", async () => {
    try {
      const info = await view.webContents.executeJavaScript(
        "({ type: document.contentType || '', url: location.href })", true);
      const type = String((info && info.type) || "").toLowerCase();
      if (!type || type.includes("html")) return;
      const text = await view.webContents.executeJavaScript(
        "(document.body ? document.body.innerText : (document.documentElement ? document.documentElement.textContent : '')) || ''", true);
      layoutBrowser(false);
      const host = browserHost && !browserHost.isDestroyed() ? browserHost : win;
      if (host && !host.isDestroyed()) {
        host.webContents.send("browser:document", { url: (info && info.url) || "", type,
          text: String(text || "").slice(0, 200000) });
      }
    } catch (error) {
      // فحص نوع المستند مش حرج
    }
  });
  view.webContents.on("did-fail-load", (_event, code, description, url, isMainFrame) => {
    if (!isMainFrame) return;
    const host = browserHost && !browserHost.isDestroyed() ? browserHost : win;
    if (host && !host.isDestroyed()) {
      host.webContents.send("browser:document", { url: url || "", type: "failed",
        text: description + " (" + code + ")" });
    }
  });
  view.webContents.setWindowOpenHandler(({ url }) => {
    const provider = authProvider(url);
    if (provider) { routeAuthExternal(url, provider); return { action: "deny" }; }
    view.webContents.loadURL(url);
    return { action: "deny" };
  });
  const interceptAuth = (event, url) => {
    const provider = authProvider(url);
    if (!provider) return;
    event.preventDefault();
    routeAuthExternal(url, provider);
  };
  view.webContents.on("will-navigate", interceptAuth);
  view.webContents.on("will-redirect", interceptAuth);
  view.webContents.on("did-start-navigation", (_event, url, _inPlace, isMainFrame) => {
    if (isMainFrame === false || authProvider(url)) return;
    const host = browserHost && !browserHost.isDestroyed() ? browserHost : win;
    if (host && !host.isDestroyed()) host.webContents.send("browser:auth", { clear: true });
  });
  view.webContents.on("did-finish-load", () => {
    try {
      rememberVisit(view.webContents.getURL(), view.webContents.getTitle());
    } catch (error) {
      // مش حرج
    }
  });
  browserHost = browserHost && !browserHost.isDestroyed() ? browserHost : win;
  if (browserHost) browserHost.contentView.addChildView(view);  // لازم يتضاف لنافذة وإلا مش بيترسم
  return view;
}

function layoutBrowser(visible, box, host) {
  if (!view) return;
  if (host && !host.isDestroyed() && host !== browserHost) {
    if (browserHost && !browserHost.isDestroyed()) {
      try { browserHost.contentView.removeChildView(view); } catch (error) { /* ignore */ }
    }
    browserHost = host;
    browserHost.contentView.addChildView(view);
  }
  const target = browserHost && !browserHost.isDestroyed() ? browserHost : win;
  if (!target || target.isDestroyed()) return;
  viewVisible = visible;
  if (box) lastBox = box;
  if (!visible) {
    view.setBounds({ x: 0, y: 0, width: 0, height: 0 });
    return;
  }
  const [width, height] = target.getContentSize();
  const rect = box || {};
  const left = Number.isFinite(rect.left) ? rect.left : 0;
  const offset = Number.isFinite(rect.top) ? rect.top : BROWSER_BAR_HEIGHT;
  const width_ = Number.isFinite(rect.width) ? Math.min(rect.width, width) : width;
  view.setBounds({ x: left, y: offset, width: width_, height: Math.max(0, height - offset) });
}

function createWindow() {
  win = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: "#070B2A",
    title: "Social Counter",
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true },
  });
  win.loadFile(path.join(__dirname, "renderer", "index.html"),
               (process.env.SHOT_SECTION || process.env.SHOT_DEMO)
                 ? { query: { section: process.env.SHOT_SECTION || "", demo: process.env.SHOT_DEMO || "" } }
                 : undefined);
  win.on("resize", () => layoutBrowser(viewVisible));
  win.on("close", (event) => {
    if (backgroundSettings.tray && !quitting) { event.preventDefault(); win.hide(); }
  });
  win.on("closed", () => {
    win = null;
    view = null;
  });
}

/* فصل قسم في نافذة منفصلة تنفع تتحط على شاشة تانية:
   بالسحب لبرّه النافذة بتفتح عند نقطة الإفلات، وبزر ⧉ بتفتح على
   الشاشة اللي مش عليها النافذة الحالية لو فيه شاشة تانية. */
const DETACHABLE_SECTIONS = ["home", "hub", "agents", "control", "content", "studio",
  "publish", "assistantPublish", "media", "proStudio", "games", "voiceAssistant",
  "liveStudio", "podcast", "linking", "chatApps", "aiAuto", "livePro", "plugins",
  "providers", "tools", "meta", "platforms", "browser", "settings"];
ipcMain.handle("window:detach", (event, sectionId, label, point) => {
  const id = String(sectionId || "");
  if (!DETACHABLE_SECTIONS.includes(id)) return { ok: false, message: "قسم غير معروف" };
  const sender = BrowserWindow.fromWebContents(event.sender) || win;
  const width = 1100, height = 780;
  let x, y, onSecondDisplay = false;
  if (point && Number.isFinite(point.x) && Number.isFinite(point.y)) {
    const area = screen.getDisplayNearestPoint({ x: point.x, y: point.y }).workArea;
    x = Math.min(Math.max(Math.round(point.x - width / 2), area.x), area.x + Math.max(0, area.width - width));
    y = Math.min(Math.max(Math.round(point.y - 40), area.y), area.y + Math.max(0, area.height - height));
    onSecondDisplay = screen.getAllDisplays().length > 1 &&
      screen.getDisplayNearestPoint({ x: point.x, y: point.y }).id !== screen.getPrimaryDisplay().id;
  } else {
    const displays = screen.getAllDisplays();
    const senderBounds = sender && !sender.isDestroyed() ? sender.getBounds() : null;
    const senderDisplay = senderBounds
      ? screen.getDisplayNearestPoint({ x: senderBounds.x + senderBounds.width / 2,
                                        y: senderBounds.y + senderBounds.height / 2 })
      : screen.getPrimaryDisplay();
    const other = displays.find((d) => d.id !== senderDisplay.id);
    if (other) {
      onSecondDisplay = true;
      x = other.workArea.x + Math.max(0, Math.round((other.workArea.width - width) / 2));
      y = other.workArea.y + Math.max(0, Math.round((other.workArea.height - height) / 2));
    } else if (senderBounds) {
      x = senderBounds.x + 40; y = senderBounds.y + 40;
    }
  }
  const child = new BrowserWindow({
    width, height, x, y, minWidth: 720, minHeight: 520,
    backgroundColor: "#070B2A",
    title: "Social Counter — " + String(label || id).slice(0, 60),
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true },
  });
  detachedWindows.add(child);
  child.loadFile(path.join(__dirname, "renderer", "index.html"),
                 { query: { section: id, detached: "1" } });
  child.on("resize", () => { if (browserHost === child) layoutBrowser(viewVisible); });
  child.on("closed", () => {
    detachedWindows.delete(child);
    if (browserHost === child) { browserHost = win; layoutBrowser(false); }
  });
  return { ok: true, section: id, onSecondDisplay,
           displays: screen.getAllDisplays().length };
});


/* ---------- v0.1.50: كاميرا/لعبة/شاشة + ريموت موبايل ----------
   سبب «الكاميرا وبث اللعبة لا يعمل»: Electron لا يفتح منتقي مشاركة
   الشاشة ولا يمنح إذن الوسائط افتراضيًا؛ getDisplayMedia كان يفشل.
   هنا: أذونات media/display-capture لواجهة التطبيق فقط، ومعالج
   مشاركة يعرض منتقي النظام على ويندوز أو المصدر الذي اختاره
   المستخدم من قائمة المصادر داخل الاستوديو (شاشة/نافذة لعبة). */
let selectedCaptureSourceId = "";
function setupMediaPermissions() {
  const allowed = ["media", "display-capture", "notifications", "speaker-selection"];
  const own = (url) => !url || url.startsWith("file://");
  const install = (ses) => {
    ses.setPermissionRequestHandler((wc, permission, callback, details) => {
      const url = (details && details.requestingUrl) || (wc && wc.getURL()) || "";
      callback(own(url) && allowed.includes(permission));
    });
    ses.setPermissionCheckHandler((wc, permission, requestingOrigin) =>
      own(requestingOrigin || (wc && wc.getURL())) && allowed.includes(permission));
    ses.setDisplayMediaRequestHandler(async (request, callback) => {
      try {
        const sources = await desktopCapturer.getSources({
          types: ["screen", "window"], thumbnailSize: { width: 320, height: 180 },
          fetchWindowIcons: false,
        });
        const picked = sources.find((x) => x.id === selectedCaptureSourceId) ||
          sources.find((x) => x.id.startsWith("screen:")) || sources[0];
        if (!picked) { callback({}); return; }
        const out = {};
        if (!request || request.video !== false) out.video = picked;
        /* loopback صوت نظام ويندوز بس، وفقط لو الصفحة طلبت صوت؛
           طلبه دايمًا كان ممكن يفشل مشاركة الصورة كلها. */
        if (process.platform === "win32" && request && request.audio) out.audio = "loopback";
        callback(out);
      } catch (error) {
        console.error("display capture failed", error && error.message);
        callback({});
      }
    /* منتقي النظام مدعوم macOS؛ تفعيله على ويندوز كان بلا فايدة/مخاطرة. */
    }, { useSystemPicker: process.platform === "darwin" });
  };
  install(session.defaultSession);
  install(session.fromPartition(browserPartition));
}
ipcMain.handle("capture:sources", async () => {
  let sources;
  try { sources = await desktopCapturer.getSources({
    types: ["screen", "window"], thumbnailSize: { width: 320, height: 180 },
    fetchWindowIcons: false,
  }); } catch (error) {
    throw new Error("مش قادر أعرض الشاشات والنوافذ: " + (error.message || error));
  }
  return sources.map((x) => ({ id: x.id, name: x.name,
    kind: x.id.startsWith("screen:") ? "screen" : "window",
    thumbnail: x.thumbnail && !x.thumbnail.isEmpty() ? x.thumbnail.toDataURL() : "" }));
});
ipcMain.handle("capture:select", async (_e, id) => {
  selectedCaptureSourceId = String(id || ""); return { ok: true, id: selectedCaptureSourceId };
});

/* ريموت الموبايل: خادم محلي على الشبكة المنزلية برمز مؤقت، أوامر
   ميديا/مشاهد فقط، والواجهة تسحب الأوامر بالاستطلاع. */
let remoteServer = null, remoteToken = "", remoteQueue = [];
function lanAddress() {
  for (const list of Object.values(os.networkInterfaces()))
    for (const n of list || []) if (n.family === "IPv4" && !n.internal) return n.address;
  return "127.0.0.1";
}
ipcMain.handle("remote:start", async () => {
  if (remoteServer) return { ok: true, url: `http://${lanAddress()}:${remoteServer.address().port}/?t=${remoteToken}` };
  remoteToken = crypto.randomBytes(12).toString("hex"); remoteQueue = [];
  remoteServer = http.createServer((req, res) => {
    const u = new URL(req.url, "http://x");
    if (u.searchParams.get("t") !== remoteToken) { res.writeHead(403); res.end("forbidden"); return; }
    if (u.pathname === "/cmd") {
      const cmd = (u.searchParams.get("c") || "").slice(0, 40);
      if (cmd) remoteQueue.push(cmd);
      res.writeHead(200, { "Content-Type": "text/plain; charset=utf-8" }); res.end("ok"); return;
    }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(`<!doctype html><html lang="ar" dir="rtl"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ريموت البث</title><style>body{font-family:sans-serif;background:#0b1220;color:#fff;padding:16px}
button{display:block;width:100%;padding:18px;margin:10px 0;font-size:20px;border-radius:14px;border:0;background:#1e3a5f;color:#fff}</style>
<h2>🎛️ ريموت بث Social Counter</h2>
${[["play","▶️ تشغيل الميديا"],["pause","⏸️ إيقاف مؤقت"],["next","⏭️ اللي بعده"],["prev","⏮️ اللي قبله"],
["scene-camera","📷 مشهد الكاميرا"],["scene-media","🎬 مشهد الميديا"],["scene-both","🖼️ ميديا + كاميرا"],
["scene-break","☕ استراحة"],["mute","🔇 كتم/تشغيل المايك"],["alert","🔔 تنبيه متابع"]]
.map(([c,l])=>`<button onclick="fetch('/cmd?t=${remoteToken}&c=${c}')">${l}</button>`).join("")}</html>`);
  });
  await new Promise((resolve) => remoteServer.listen(0, "0.0.0.0", resolve));
  return { ok: true, url: `http://${lanAddress()}:${remoteServer.address().port}/?t=${remoteToken}` };
});
ipcMain.handle("remote:poll", async () => { const q = remoteQueue; remoteQueue = []; return q; });
ipcMain.handle("remote:stop", async () => {
  if (remoteServer) { remoteServer.close(); remoteServer = null; remoteToken = ""; }
  return { ok: true };
});

ipcMain.handle("ws:start", () => broadcastWs.start());
ipcMain.handle("ws:poll", () => broadcastWs.poll());
ipcMain.handle("ws:status", () => broadcastWs.status());
ipcMain.handle("ws:send", (_e, state) => ({ ok: true, clients: broadcastWs.broadcast(state || {}) }));
ipcMain.handle("ws:stop", () => broadcastWs.stop());
ipcMain.handle("bookmarks:list", () => loadBookmarks());

ipcMain.handle("bookmarks:add", (_event, name, url) => {
  const items = loadBookmarks();
  items.push({ name: (name || url || "").slice(0, 40), url });
  saveBookmarks(items);
  return items;
});

ipcMain.handle("bookmarks:remove", (_event, url) => {
  const items = loadBookmarks().filter((item) => item.url !== url);
  saveBookmarks(items);
  return items;
});

ipcMain.handle("bookmarks:rename", (_event, url, name) => {
  const items = loadBookmarks().map((item) =>
    item.url === url ? { ...item, name: (name || item.name).slice(0, 40) } : item);
  saveBookmarks(items);
  return items;
});

ipcMain.handle("browser:open", async (_event, url) => {
  const provider = authProvider(url);
  if (provider) {
    const result = await routeAuthExternal(url, provider);
    return { ...result, provider, label: AUTH_LABELS[provider] || "المنصة" };
  }
  if (!view) createBrowserView();
  await view.webContents.loadURL(url);
  return { ok: true, external: false, internal: true, url: view.webContents.getURL() || url,
           message: "اتفتح في المتصفح الداخلي للإدارة." };
});

ipcMain.handle("browser:current", () => (view ? view.webContents.getURL() : ""));
ipcMain.handle("browser:identity", async () => {
  if (!view) return { ok: false, message: "المتصفح الداخلي مش مفتوح" };
  const currentUrl = view.webContents.getURL();
  try {
    const info = await view.webContents.executeJavaScript(`(() => {
      const text = document.body ? document.body.innerText : "";
      const email = (text.match(/[\w.+-]+@[\w-]+\.[\w.]{2,}/) || [""])[0];
      return { url: location.href, title: document.title, email,
               snippet: text.replace(/\s+/g, " ").slice(0, 300) };
    })()`, true);
    return { ok: true, ...info };
  } catch (error) {
    return { ok: false, message: error.message, url: currentUrl };
  }
});


/* تنفيذ خطوة في المتصفح الداخلي (ضغط زر/قراءة) — نفس الصفحة اللي قدام المستخدم،
   مفيش نافذة تانية ولا متصفح برّه. */
ipcMain.handle("browser:eval", async (_e, script) => {
  if (!view) return { ok: false, message: "المتصفح الداخلي مش مفتوح" };
  try {
    const result = await view.webContents.executeJavaScript(String(script || ""), true);
    return { ok: true, result };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

/* التقاط مفتاح من الصفحة اللي فاتحة في المتصفح الداخلي (بعد ما المستخدم يعمل المفتاح بنفسه).
   مش بيسجّل دخول ولا بيملأ نماذج — بيقرا نص الصفحة بس. */
ipcMain.handle("browser:capture", async () => {
  if (!view) return { ok: false, message: "المتصفح الداخلي مش مفتوح" };
  try {
    const found = await view.webContents.executeJavaScript(`(() => {
      const parts = [];
      if (document.body) parts.push(document.body.innerText || "");
      for (const node of document.querySelectorAll("input, textarea, code, pre, span, div")) {
        const value = node.value || node.textContent || "";
        if (value && value.length < 400) parts.push(value);
      }
      const blob = parts.join("\n");
      const hits = new Set();
      const labelled = blob.matchAll(/(?:MODEL_API_KEY|api[ _-]?key|secret|token)\s*[:=]\s*["']?([A-Za-z0-9_\-\.]{20,})/gi);
      for (const match of labelled) hits.add(match[1]);
      if (!hits.size) {
        const loose = blob.match(/\b(?=[A-Za-z0-9_\-]{32,}\b)(?=[^\s]*[0-9])(?=[^\s]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b/g) || [];
        for (const hit of loose.slice(0, 5)) hits.add(hit);
      }
      return { url: location.href, title: document.title, keys: [...hits].slice(0, 5) };
    })()`, true);
    return { ok: true, ...found };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

/* ── مساعد المتصفح: بيقرا الصفحة اللي قدام المستخدم وينفّذ خطوة واحدة في المرة ── */
const SNAPSHOT_SCRIPT = `(() => {
  const clean = (t) => String(t || "").replace(/\\s+/g, " ").trim();
  const fields = [];
  document.querySelectorAll("input, textarea, select").forEach((el) => {
    if (el.type === "hidden" || el.disabled) return;
    const i = fields.length;
    el.setAttribute("data-sc-i", String(i));
    fields.push({ i, tag: el.tagName.toLowerCase(), type: el.type || "", name: el.name || "",
                  placeholder: el.placeholder || "", label: el.getAttribute("aria-label") || "",
                  value: String(el.value || "").slice(0, 80) });
  });
  const buttons = [];
  document.querySelectorAll("button, a, [role=button], input[type=submit]").forEach((el) => {
    const text = clean(el.innerText || el.value || el.getAttribute("aria-label")).slice(0, 60);
    if (!text) return;
    const i = buttons.length;
    el.setAttribute("data-sc-b", String(i));
    buttons.push({ i, text });
  });
  const body = document.body ? document.body.innerText : "";
  return { url: location.href, title: document.title,
           text: body.replace(/\\n{3,}/g, "\\n\\n").slice(0, 6000),
           fields: fields.slice(0, 40), buttons: buttons.slice(0, 60) };
})()`;

ipcMain.handle("browser:snapshot", async () => {
  if (!view) return { ok: false, message: "المتصفح الداخلي مش مفتوح" };
  try {
    const info = await view.webContents.executeJavaScript(SNAPSHOT_SCRIPT, true);
    return { ok: true, ...info };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

ipcMain.handle("browser:act", async (_e, action) => {
  if (!view) return { ok: false, message: "المتصفح الداخلي مش مفتوح" };
  const kind = String((action && action.kind) || "");
  const index = Number((action && action.i) || 0);
  try {
    if (kind === "fill") {
      const value = String((action && action.value) || "");
      const done = await view.webContents.executeJavaScript(`(() => {
        const el = document.querySelector('[data-sc-i="${index}"]');
        if (!el) return false;
        el.focus();
        el.value = ${JSON.stringify(value)};
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`, true);
      return { ok: !!done, kind, i: index, url: view.webContents.getURL() };
    }
    if (kind === "click") {
      const done = await view.webContents.executeJavaScript(`(() => {
        const el = document.querySelector('[data-sc-b="${index}"]');
        if (!el) return false;
        el.scrollIntoView({ block: "center" });
        el.click();
        return true;
      })()`, true);
      return { ok: !!done, kind, i: index, url: view.webContents.getURL() };
    }
    if (kind === "back") { view.webContents.navigationHistory.goBack(); return { ok: true, kind }; }
    if (kind === "forward") { view.webContents.navigationHistory.goForward(); return { ok: true, kind }; }
    if (kind === "reload") { view.webContents.reload(); return { ok: true, kind }; }
    return { ok: false, message: "خطوة مش معروفة: " + kind };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

/* ── سجل التصفح الداخلي وإدارة الجلسة لكل مستخدم محلي ── */
function historyPath() {
  return path.join(app.getPath("userData"), browserUserKey === "legacy" ? "browser-history.json" : "browser-history-" + browserUserKey + ".json");
}

function loadHistory() {
  try {
    const raw = fs.readFileSync(historyPath(), "utf8");
    const items = JSON.parse(raw);
    return Array.isArray(items) ? items : [];
  } catch (error) {
    return [];
  }
}

function saveHistory(items) {
  try {
    fs.writeFileSync(historyPath(), JSON.stringify(items.slice(-300), null, 1), "utf8");
  } catch (error) {
    // السجل مش حرج
  }
}

function rememberVisit(url, title) {
  if (!url || !/^https?:/i.test(url)) return;
  const items = loadHistory().filter((item) => item.url !== url);
  const now = new Date();
  const pad = (value) => String(value).padStart(2, "0");
  const at = now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate()) +
    " " + pad(now.getHours()) + ":" + pad(now.getMinutes());
  items.push({ url, title: title || "", at });
  saveHistory(items);
}

ipcMain.handle("browser:history", () => loadHistory().slice().reverse());

ipcMain.handle("browser:history/clear", (_event, payload) => {
  const wanted = String((payload && payload.url) || "");
  if (!wanted) {
    saveHistory([]);
    return { ok: true, count: 0 };
  }
  const items = loadHistory().filter((item) => item.url !== wanted);
  saveHistory(items);
  return { ok: true, count: items.length };
});

ipcMain.handle("browser:clear-site", async (_event, payload) => {
  const raw = String((payload && payload.url) || (view ? view.webContents.getURL() : ""));
  if (!raw) return { ok: false, message: "مفيش صفحة مفتوحة" };
  let origin = "";
  try {
    origin = new URL(raw).origin;
  } catch (error) {
    return { ok: false, message: "رابط غير مفهوم" };
  }
  try {
    await browserSession().clearStorageData({ origin });
    await browserSession().clearCache();
    if (view) view.webContents.reload();
    return { ok: true, origin, message: "اتمسحت بيانات " + origin };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

ipcMain.handle("browser:clear-all", async () => {
  try {
    await browserSession().clearStorageData();
    await browserSession().clearCache();
    await browserSession().clearAuthCache();
    saveHistory([]);
    if (view) view.webContents.loadURL("about:blank");
    return { ok: true, message: "اتمسحت كل الكوكيز والبيانات والسجل" };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

/* ── تصدير التقارير: CSV بالعربي، وPDF من نفس كروم التطبيق (خط عربي مظبوط) ── */
ipcMain.handle("report:export", async (_event, payload) => {
  const kind = String((payload && payload.kind) || "csv");
  const name = String((payload && payload.name) || "تقرير").replace(/[\\/:*?"<>|]/g, "-").slice(0, 60);
  const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-");
  const folder = path.join(app.getPath("userData"), "exports");
  try {
    fs.mkdirSync(folder, { recursive: true });
  } catch (error) {
    return { ok: false, message: "مش قادر أعمل مجلد التصدير" };
  }
  if (kind === "csv") {
    const target = path.join(folder, name + "-" + stamp + ".csv");
    try {
      // BOM عشان إكسل يفتح العربي صح
      fs.writeFileSync(target, "\ufeff" + String((payload && payload.csv) || ""), "utf8");
      return { ok: true, path: target, message: "اتصدّر CSV" };
    } catch (error) {
      return { ok: false, message: error.message };
    }
  }
  if (kind === "pdf") {
    const target = path.join(folder, name + "-" + stamp + ".pdf");
    const html = String((payload && payload.html) || "");
    let printer = null;
    try {
      printer = new BrowserWindow({ show: false, webPreferences: { sandbox: true } });
      await printer.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html));
      await new Promise((resolve) => setTimeout(resolve, 600));
      const pdf = await printer.webContents.printToPDF({
        printBackground: true, pageSize: "A4", margins: { marginType: "custom",
          top: 0.5, bottom: 0.5, left: 0.4, right: 0.4 },
      });
      fs.writeFileSync(target, pdf);
      return { ok: true, path: target, message: "اتصدّر PDF" };
    } catch (error) {
      return { ok: false, message: error.message };
    } finally {
      if (printer && !printer.isDestroyed()) printer.destroy();
    }
  }
  return { ok: false, message: "نوع تصدير مش معروف" };
});

ipcMain.on("browser:show", (event, visible, box) => {
  const host = BrowserWindow.fromWebContents(event.sender) || win;
  if (visible && !view) { browserHost = host; createBrowserView(); }
  layoutBrowser(visible, box, visible ? host : null);
});

/* ── التحديث التلقائي: يفحص، ينزّل في الخلفية، ويثبّت بعد نسخة احتياطية ── */
const updateState = { status: "idle", version: "", percent: 0, message: "", backup: "" };

function updaterModule() {
  try { return require("electron-updater").autoUpdater; } catch { return null; }
}

function sendUpdateState() {
  if (win && !win.isDestroyed()) win.webContents.send("update:state", updateState);
}

function dataDirPath() {
  return app.getPath("userData");
}

function checkIntegrityAfterUpdate() {
  const marker = path.join(dataDirPath(), "update-pending.json");
  if (!fs.existsSync(marker)) return;
  let info = {};
  try { info = JSON.parse(fs.readFileSync(marker, "utf8")); } catch { info = {}; }
  const check = updater.verifyData(dataDirPath());
  fs.writeFileSync(path.join(dataDirPath(), "update-last-check.json"),
    JSON.stringify({ at: new Date().toISOString(), ok: check.ok, problems: check.problems,
                     counts: check.counts, from: info.from || "", to: app.getVersion() }, null, 2));
  if (!check.ok) {
    let restored = null;
    if (info.backup && fs.existsSync(info.backup)) restored = updater.restoreData(dataDirPath(), info.backup);
    const previous = updater.previousRelease(info.from || "");
    updateState.status = "rolled-back";
    updateState.fromVersion = info.from || "";
    updateState.previousUrl = previous.url;
    updateState.message = "بيانات النسخة الجديدة مش سليمة، فرجّعنا النسخة الاحتياطية" +
      (restored ? " (" + restored.restored + " ملف)" : " (مفيش أرشيف)") +
      ". إنت دلوقتي على النسخة " + (info.from || "السابقة") +
      " — نزّل النسخة السابقة من الرابط ده وكمّل شغلك، ومش هنعمل تحديث تاني لحد ما نصلّح.";
    fs.writeFileSync(path.join(dataDirPath(), "update-blocked.json"),
      JSON.stringify({ at: new Date().toISOString(), problems: check.problems }, null, 2));
  } else {
    updateState.status = "verified";
    updateState.message = "البيانات سليمة بعد التحديث";
  }
  fs.unlinkSync(marker);
  sendUpdateState();
}

let updateSettings = { autoCheck: true, autoDownload: true, channel: "stable",
                       installOnQuit: true, skipVersion: "" };
function updateSettingsPath() { return path.join(app.getPath("userData"), "update-settings.json"); }
function loadUpdateSettings() {
  try {
    const data = JSON.parse(fs.readFileSync(updateSettingsPath(), "utf8"));
    updateSettings = { autoCheck: data.autoCheck !== false,
      autoDownload: data.autoDownload !== false,
      channel: data.channel === "beta" ? "beta" : "stable",
      installOnQuit: !!data.installOnQuit,
      skipVersion: String(data.skipVersion || "") };
  } catch (error) { /* defaults */ }
  return updateSettings;
}
function saveUpdateSettings() {
  try { fs.writeFileSync(updateSettingsPath(), JSON.stringify(updateSettings, null, 2), "utf8"); }
  catch (error) { console.error("update settings", error.message); }
}
function applyUpdateSettings(autoUpdater) {
  const feed = updater.channelFeed(updateSettings.channel);
  autoUpdater.setFeedURL({ provider: "generic", url: feed.url, channel: "latest" });
  autoUpdater.autoDownload = !!updateSettings.autoDownload && !updater.isPortable();
  autoUpdater.autoInstallOnAppQuit = !!updateSettings.installOnQuit && !updater.isPortable();
  autoUpdater.allowPrerelease = updateSettings.channel === "beta";
  updateState.channel = feed.channel;
  updateState.feed = feed.url;
  updateState.portable = updater.isPortable();
  return feed;
}
let updateTimer = null;
function scheduleUpdateChecks(autoUpdater) {
  if (updateTimer) clearInterval(updateTimer);
  if (!app.isPackaged || !updateSettings.autoCheck) return;
  const check = () => autoUpdater.checkForUpdates().catch((error) => {
    updateState.status = "error"; updateState.message = error.message; sendUpdateState();
  });
  setTimeout(check, 5000); /* فحص عند الفتح */
  updateTimer = setInterval(check, 4 * 60 * 60 * 1000); /* فحص في الخلفية */
}
function setupUpdater() {
  loadUpdateSettings();
  const autoUpdater = updaterModule();
  if (!autoUpdater) return null;
  applyUpdateSettings(autoUpdater);
  autoUpdater.on("checking-for-update", () => { updateState.status = "checking"; sendUpdateState(); });
  autoUpdater.on("update-available", (info) => {
    updateState.version = info.version;
    updateState.releaseNotes = typeof info.releaseNotes === "string" ? info.releaseNotes.slice(0, 4000) : "";
    if (updateSettings.skipVersion && info.version === updateSettings.skipVersion) {
      updateState.status = "skipped";
      updateState.message = "تخطيت الإصدار " + info.version;
    } else if (updater.isPortable()) {
      updateState.status = "available-portable";
      updateState.message = "نسخة محمولة: نزّل المثبت الجديد يدوياً من صفحة الإصدارات؛ التثبيت التلقائي للمثبت NSIS فقط";
    } else {
      updateState.status = "available";
    }
    sendUpdateState();
  });
  autoUpdater.on("update-not-available", () => { updateState.status = "current"; sendUpdateState(); });
  autoUpdater.on("download-progress", (progress) => {
    updateState.status = "downloading"; updateState.percent = Math.round(progress.percent || 0); sendUpdateState();
  });
  autoUpdater.on("update-downloaded", (info) => {
    updateState.status = "ready"; updateState.version = info.version; sendUpdateState();
    try {
      if (Notification.isSupported()) new Notification({
        title: "Social Counter — تحديث جاهز",
        body: "الإصدار " + info.version + " اتنزّل وجاهز للتثبيت من داخل التطبيق.",
      }).show();
    } catch (error) { /* الإشعار اختياري */ }
  });
  autoUpdater.on("error", (error) => {
    updateState.status = "error"; updateState.message = (error && error.message) || "خطأ تحديث"; sendUpdateState();
  });
  /* قناة سطح مكتب منفصلة desktop-stable/beta؛ ريلز الأندرويد لا تتدخل. */
  scheduleUpdateChecks(autoUpdater);
  return autoUpdater;
}

ipcMain.handle("update:status", () => ({ ...updateState, version: app.getVersion(),
  packaged: app.isPackaged, portable: updater.isPortable(),
  settings: { ...updateSettings }, dataDir: dataDirPath(),
  signingNote: "النسخة غير موقعة رقمياً حالياً؛ ويندوز SmartScreen قد يحذر عند التثبيت" }));
ipcMain.handle("update:settings", async (_e, payload) => {
  loadUpdateSettings();
  if (payload && typeof payload === "object") {
    if ("autoCheck" in payload) updateSettings.autoCheck = !!payload.autoCheck;
    if ("autoDownload" in payload) updateSettings.autoDownload = !!payload.autoDownload;
    if ("installOnQuit" in payload) updateSettings.installOnQuit = !!payload.installOnQuit;
    if (payload.channel) updateSettings.channel = payload.channel === "beta" ? "beta" : "stable";
    if ("skipVersion" in payload) updateSettings.skipVersion = String(payload.skipVersion || "");
    saveUpdateSettings();
    const autoUpdater = updaterModule();
    if (autoUpdater) { applyUpdateSettings(autoUpdater); scheduleUpdateChecks(autoUpdater); }
  }
  return { ok: true, settings: { ...updateSettings }, portable: updater.isPortable(),
           feed: updater.channelFeed(updateSettings.channel) };
});
ipcMain.handle("update:download", async () => {
  const autoUpdater = updaterModule();
  if (!autoUpdater || !app.isPackaged) return { ok: false, message: "التنزيل التلقائي في النسخة المثبتة فقط" };
  if (updater.isPortable()) return { ok: false, portable: true, message: "نسخة محمولة: نزّل يدوياً من الإصدارات" };
  try { await autoUpdater.downloadUpdate(); return { ok: true }; }
  catch (error) { return { ok: false, message: error.message }; }
});

ipcMain.handle("update:releases", () => ({
  ok: true,
  version: versionInfo().version,
  url: updater.RELEASES_PAGE,
  autoCheck: updateSettings.autoCheck,
  channel: updateSettings.channel,
  portable: updater.isPortable(),
  note: updater.isPortable()
    ? "نسخة محمولة: إشعار وتنزيل يدوي؛ التثبيت التلقائي للمثبت NSIS فقط"
    : "قناة سطح مكتب منفصلة desktop-" + updateSettings.channel,
}));

/* قناة التحديث: بنسأل GitHub عن الـrelease المعلّم «latest» ونقارنه بالنسخة اللي شغالة.
   القراءة من غير توكن، ومرة واحدة في كل تشغيل. */
function compareVersions(a, b) {
  const left = String(a || "").split(".").map((part) => parseInt(part, 10) || 0);
  const right = String(b || "").split(".").map((part) => parseInt(part, 10) || 0);
  for (let i = 0; i < Math.max(left.length, right.length); i += 1) {
    const one = left[i] || 0;
    const two = right[i] || 0;
    if (one !== two) return one > two ? 1 : -1;
  }
  return 0;
}

ipcMain.handle("update:latest", async () => {
  const current = versionInfo().version || app.getVersion();
  try {
    const response = await fetch(
      "https://api.github.com/repos/wasla-damietta/social-dashboard/releases/latest",
      { headers: { "User-Agent": "socialcounter-desktop", Accept: "application/vnd.github+json" } });
    if (!response.ok) return { ok: false, current, message: "GitHub رد " + response.status };
    const data = await response.json();
    const latest = String(data.tag_name || "").replace(/^v/, "");
    return { ok: true, current, latest, newer: compareVersions(latest, current) > 0,
             url: data.html_url || updater.RELEASES_PAGE };
  } catch (error) {
    return { ok: false, current, message: error.message };
  }
});

ipcMain.handle("update:check", async () => {
  const autoUpdater = updaterModule();
  if (!autoUpdater) return { ok: false, message: "مكتبة التحديث مش مثبتة في النسخة دي" };
  if (!app.isPackaged) return { ok: false, message: "التحديث بيشتغل في النسخة المثبتة بس" };
  loadUpdateSettings(); applyUpdateSettings(autoUpdater);
  try { await autoUpdater.checkForUpdates(); return { ok: true, channel: updateSettings.channel }; }
  catch (error) { return { ok: false, message: error.message }; }
});

ipcMain.handle("update:install", async () => {
  const autoUpdater = updaterModule();
  if (!autoUpdater) return { ok: false, message: "مكتبة التحديث مش مثبتة" };
  if (updateState.status !== "ready") return { ok: false, message: "مفيش تحديث منزّل جاهز" };
  try {
    const backup = updater.backupData(dataDirPath());
    updateState.backup = backup.path;
    fs.writeFileSync(path.join(dataDirPath(), "update-pending.json"),
      JSON.stringify({ at: new Date().toISOString(), from: app.getVersion(),
                       to: updateState.version, backup: backup.path }, null, 2));
    const before = updater.verifyData(dataDirPath());
    if (!before.ok) {
      return { ok: false, message: "البيانات الحالية مش سليمة — التحديث اتوقف: " + before.problems.join(" · ") };
    }
    setImmediate(() => autoUpdater.quitAndInstall(false, true));
    return { ok: true, backup: backup.path, files: backup.files };
  } catch (error) {
    return { ok: false, message: error.message };
  }
});

app.whenReady().then(async () => {
  setupMediaPermissions();
  loadBackgroundSettings();
  applyBackgroundSettings();
  await startSidecar();
  createWindow();
  setupUpdater();
  try { checkIntegrityAfterUpdate(); } catch (error) { console.error("integrity check failed", error.message); }
  if (process.env.SHOT_PATH) {
    // لقطة للمراجعة فقط (dev): نفتح المتصفح ونصوّر النافذة
    win.webContents.once("did-finish-load", () => {
      setTimeout(async () => {
        if (!view) createBrowserView();
        layoutBrowser(true);
        await view.webContents.loadURL("https://example.com").catch(() => {});
        setTimeout(async () => {
          const image = await win.webContents.capturePage();
          fs.writeFileSync(process.env.SHOT_PATH, image.toPNG());
          app.quit();
        }, 2500);
      }, 2500);
    });
  }
});

/* ── الباك اند المحلي: بيقوم مع التطبيق وبيقفل معاه ──
   على ويندوز بنقتل الشجرة كلها (PyInstaller بيعمل عملية فرعية)، وبعد مهلة قصيرة
   بنضرب قتل قسري لو لسه عايش. مفيش سيرفر ولا دومين: العملية على 127.0.0.1 بورت عشوائي
   وتوكن عشوائي لكل تشغيل. */
let sidecarStopped = false;

function stopSidecar() {
  if (sidecarStopped || !sidecar || !sidecar.child || !sidecar.child.pid) return;
  sidecarStopped = true;
  const pid = sidecar.child.pid;
  try {
    if (process.platform === "win32") {
      spawn("taskkill", ["/pid", String(pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      sidecar.child.kill("SIGTERM");
      setTimeout(() => { try { sidecar.child.kill("SIGKILL"); } catch { /* قفل خلاص */ } }, 1500);
    }
  } catch (error) {
    console.error("sidecar stop failed", error.message);
  }
}

app.on("window-all-closed", () => { if (!backgroundSettings.tray) app.quit(); });
app.on("before-quit", () => { quitting = true; stopRtmpBroadcast(); stopSidecar(); });
app.on("will-quit", stopSidecar);
process.on("exit", stopSidecar);
process.on("SIGINT", () => { stopSidecar(); app.quit(); });
process.on("SIGTERM", () => { stopSidecar(); app.quit(); });

/* رقم الإصدار: بنقراه من package.json اللي جوه الحزمة نفسها، وبنرجّع
   app.getVersion() كمان للمقارنة. لو الاتنين اختلفوا، اللي بيتعرض هو
   رقم الحزمة (اللي هو نفس رقم الريليز)، ورقم إلكترون يبقى في التشخيص بس. */
function packageVersion() {
  try {
    const raw = fs.readFileSync(path.join(app.getAppPath(), "package.json"), "utf8");
    const parsed = JSON.parse(raw);
    if (parsed && parsed.version) return String(parsed.version);
  } catch (error) {
    // لو الملف مش مقروء بنرجع لرقم إلكترون
  }
  return "";
}

function versionInfo() {
  const fromPackage = packageVersion();
  return {
    version: fromPackage || app.getVersion(),
    getVersion: app.getVersion(),
    packageVersion: fromPackage,
    packaged: app.isPackaged,
    electron: process.versions.electron,
  };
}

ipcMain.handle("app:version", () => versionInfo());

ipcMain.handle("sidecar:status", () => ({
  running: Boolean(sidecar && sidecar.port),
  local: true,
  note: "المحرك شغال جوّه جهازك على 127.0.0.1 — مفيش سيرفر برّه",
}));
