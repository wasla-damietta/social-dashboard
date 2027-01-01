/* v0.1.54 reorg: 6 tabs cover all sections, games in broadcast, manager present. */
const fs = require("fs");
const assert = require("assert");
const app = fs.readFileSync("electron/renderer/app.js", "utf8");
const reorg = fs.readFileSync("electron/renderer/reorg.js", "utf8");
const html = fs.readFileSync("electron/renderer/index.html", "utf8");
let pass = 0;
const ok = (cond, name) => { assert(cond, name); pass += 1; console.log("ok -", name); };

const sectionIds = [...app.matchAll(/\{ id: "(\w+)", label:/g)].map((m) => m[1]);
const tabsBlock = app.slice(app.indexOf("const TABS"), app.indexOf("const tabOf"));
const tabIds = [...tabsBlock.matchAll(/id: "(tab-[\w-]+)"/g)].map((m) => m[1]);
ok(tabIds.length === 6, "exactly 6 main tabs");
const covered = [...tabsBlock.matchAll(/sections: \[([^\]]+)\]/g)]
  .flatMap((m) => [...m[1].matchAll(/"(\w+)"/g)].map((x) => x[1]));
ok(new Set(covered).size === covered.length, "no section in two tabs");
const missing = sectionIds.filter((id) => id !== "hub" && !covered.includes(id));
ok(missing.length === 0, "all sections covered by tabs: " + missing.join(","));
const liveTab = tabsBlock.slice(tabsBlock.indexOf("tab-live"), tabsBlock.indexOf("tab-link"));
ok(liveTab.includes('"games"'), "games inside broadcast tab");
ok(app.includes("المدير العام") && app.includes("nav-manager"), "manager in menu");
ok(html.includes('id="subtabs"') && html.includes('id="manager-pill"'), "subtabs + manager pill in shell");
ok(html.indexOf("reorg.js") < html.indexOf("app.js"), "reorg loads before app");
ok(reorg.includes("اختبر الكل") && reorg.includes("/plugins/check") &&
   reorg.includes("testProvider"), "test-all tests plugins and providers live");
ok(reorg.includes('"green"') && reorg.includes('"red"') && reorg.includes('"yellow"'),
   "green/red/yellow connection states");
ok(reorg.includes("SpeechRecognition") && reorg.includes("ar-EG"), "voice commands Arabic");
ok(reorg.includes("SCManagerCommand"), "manager command router exposed");
const mixerTouched = /mixer|ميكسر/i.test(
  fs.readFileSync("electron/renderer/styles.css", "utf8")
    .slice(fs.readFileSync("electron/renderer/styles.css", "utf8").indexOf("إعادة التنظيم"))
    .replace(/الميكسر ما اتلمسش/g, ""));
ok(!mixerTouched, "reorg CSS does not touch mixer");
console.log(`reorg_test: ${pass}/${pass} passed`);
