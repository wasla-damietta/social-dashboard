// Social Counter — واجهة Electron. المتصفح الداخلي كروم حقيقي (WebContentsView).
const { app, BrowserWindow, WebContentsView, ipcMain, Menu, shell, dialog } = require("electron");
const { spawn } = require("node:child_process");
const crypto = require("node:crypto");
const path = require("node:path");
const fs = require("node:fs");

const DEFAULT_BOOKMARKS = require("./bookmarks.json");
const BROWSER_BAR_HEIGHT = 92; // شريط العنوان + شريط المفضلة

let win = null;
let view = null;
let viewVisible = false;
let lastBox = null;
let sidecar = null;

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
ipcMain.handle("sidecar:call", async (_e, pathname, method, payload) => {
  const options = method === "POST"
    ? { method: "POST", body: JSON.stringify(payload === undefined ? {} : payload) }
    : {};
  return sidecarCall(pathname, options);
});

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

ipcMain.handle("shell:openPath", async (_e, target) => {
  if (!target) return "";
  return shell.openPath(target);
});

function bookmarksPath() {
  return path.join(app.getPath("userData"), "bookmarks.json");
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

function createBrowserView() {
  if (view) return view;
  view = new WebContentsView({
    webPreferences: { sandbox: true, contextIsolation: true, partition: "persist:main" },
  });
  view.webContents.setWindowOpenHandler(({ url }) => {
    view.webContents.loadURL(url);
    return { action: "deny" };
  });
  if (win) win.contentView.addChildView(view);  // لازم يتضاف للنافذة وإلا مش بيترسم
  return view;
}

function layoutBrowser(visible, box) {
  if (!win || !view) return;
  viewVisible = visible;
  if (box) lastBox = box;
  if (!visible) {
    view.setBounds({ x: 0, y: 0, width: 0, height: 0 });
    return;
  }
  const [width, height] = win.getContentSize();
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
  win.on("closed", () => {
    win = null;
    view = null;
  });
}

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

ipcMain.handle("browser:open", (_event, url) => {
  if (!view) createBrowserView();
  view.webContents.loadURL(url);
  return view.webContents.getURL() || url;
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


ipcMain.on("browser:show", (_event, visible, box) => {
  if (visible && !view) createBrowserView();
  layoutBrowser(visible, box);
});

app.whenReady().then(async () => {
  await startSidecar();
  createWindow();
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

app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => {
  if (sidecar && sidecar.child) sidecar.child.kill();
});
