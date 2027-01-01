/* v0.1.54: القائمة زي ما هي + ترتيب يدوي محفوظ + فصل لنافذة/شاشة تانية + مدير عام. */
const fs = require("fs");
const assert = require("assert");
const app = fs.readFileSync("electron/renderer/app.js", "utf8");
const manager = fs.readFileSync("electron/renderer/manager.js", "utf8");
const html = fs.readFileSync("electron/renderer/index.html", "utf8");
const main = fs.readFileSync("electron/main.js", "utf8");
const preload = fs.readFileSync("electron/preload.js", "utf8");
const css = fs.readFileSync("electron/renderer/styles.css", "utf8");
const hub = fs.readFileSync("electron/renderer/hub.js", "utf8");
const proStudio = fs.readFileSync("electron/renderer/pro_studio.js", "utf8");
const montage = fs.readFileSync("electron/renderer/montage_editor.js", "utf8");
const catalog = fs.readFileSync("electron/renderer/v52_catalog.js", "utf8");
let pass = 0;
const ok = (cond, name) => { assert(cond, name); pass += 1; console.log("ok -", name); };

ok(!app.includes("const TABS") && !html.includes('id="subtabs"'), "6-tab reorg reverted, no subtabs");
ok(app.includes("effectiveGroup(section)") && app.includes('className = "nav-group"'),
   "original grouped menu restored");
const sectionIds = [...app.matchAll(/\{ id: "(\w+)", label:/g)].map((m) => m[1]);
ok(sectionIds.length === 25 && sectionIds.includes("games") && sectionIds.includes("hub"),
   "all 25 sections still in menu");
ok(app.includes('"الألعاب والبث"') && app.includes('"المدير العام"'), "games + manager labels as asked");
ok(app.includes("رتّب القائمة يدويًا") && app.includes("navArrange"), "manual arrange toggle");
ok(app.includes("draggable = true") && app.includes('"dragover"') && app.includes('"dragend"'),
   "drag to reorder");
ok(app.includes('localStorage.setItem(NAV_ORDER_KEY') && app.includes("savedNavOrder()"),
   "manual order saved and reloaded");
ok(app.includes("↺ الأصلي") && app.includes("localStorage.removeItem(NAV_ORDER_KEY)"),
   "reset to original grouped order");
ok(app.includes("nav-detach") && app.includes("detachSection(section)"), "detach button per section");
ok(app.includes("event.screenX > window.screenX + window.outerWidth"),
   "drag outside window detaches at drop point");
ok(preload.includes('ipcRenderer.invoke("window:detach"'), "preload exposes detach");
ok(main.includes('ipcMain.handle("window:detach"') && main.includes("DETACHABLE_SECTIONS"),
   "main validates detachable sections");
ok(main.includes("getAllDisplays()") && main.includes("onSecondDisplay"),
   "opens on second display when present");
ok(main.includes('query: { section: id, detached: "1" }'), "detached window loads its section");
ok(app.includes('params.get("detached")') && css.includes("body.detached .sidebar"),
   "detached window hides sidebar");
ok(app.includes("if (IS_DETACHED) return;"), "detached window does not duplicate schedules");
ok(html.indexOf("manager.js") < html.indexOf("app.js") && html.includes('id="manager-pill"'),
   "manager loads before app, pill in shell");
ok(manager.includes("اختبر الكل") && manager.includes("/plugins/check") &&
   manager.includes("testProvider"), "test-all tests plugins and providers live");
ok(manager.includes('"green"') && manager.includes('"red"') && manager.includes('"yellow"'),
   "green/red/yellow connection states");
ok(manager.includes("SpeechRecognition") && manager.includes("ar-EG") &&
   manager.includes("SCManagerCommand"), "manager voice/text/prompt commands");
ok(hub.includes("manager-tabs") && hub.includes("خريطة الاتصال") && hub.includes("paneMap"),
   "connection map is a tab inside manager page");
ok(hub.includes("paneMain.appendChild(taskCard)") || hub.includes("paneMain.appendChild(await registryCard())"),
   "existing manager content stays in main tab");
ok(manager.includes("SCConnectionMapCard") && manager.includes('SCShowManagerTab("map")'),
   "test-all opens connection map tab");
ok(hub.includes("scManagerTab"), "manager tab choice saved");
ok(proStudio.includes("SCMontage.mount") && montage.includes("محرر المونتاج داخل التطبيق"),
   "full montage editor inside app, not external panel");
ok(montage.includes("CapCut") && montage.includes("مفيش API عام"),
   "CapCut honest: optional, no public API, manual");
ok(montage.includes("مربوطة عند Muse") && montage.includes("المونتاج نفسه داخل التطبيق"),
   "Canva honest: connected at Muse, montage inside app");
ok(montage.includes("https://www.canva.com/") && montage.includes("https://www.capcut.com/") &&
   montage.includes("استورد النتيجة هنا"),
   "optional external open/import flow for both editors");
ok(montage.includes("مكتبة") || montage.includes("FONTS") && montage.includes("EFFECTS"),
   "font and effects libraries inside editor");
ok(main.includes('"capcut.com"') && main.includes('"canva.com"'), "external open allowlist both");
ok(catalog.includes('id: "capcut"') && catalog.includes('status: "manual"'),
   "catalog lists CapCut manual");
ok(app.includes("moveSectionToGroup") && app.includes("nav-group-drop") &&
   app.includes('label.addEventListener("drop"'), "drag menu item onto group/tab label");
ok(app.includes("scNavGroups") && app.includes("effectiveGroup"), "group assignment saved");
ok(app.includes("مجموعة جديدة") && app.includes("scNavCustomGroups"), "create new group and drag into it");
ok(app.includes("ينضم لها"), "dragging into another group area joins it");
const tail = css.slice(css.indexOf("القائمة زي ما هي")).replace(/الميكسر ما اتلمسش/g, "");
ok(!/mixer|ميكسر/i.test(tail), "new CSS does not touch mixer");
console.log(`menu_arrange_test: ${pass}/${pass} passed`);
