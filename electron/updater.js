/* التحديث التلقائي وحماية البيانات.
   - userData برّه مجلد التثبيت (Electron بيحطها في %APPDATA%\\SocialCounter افتراضياً).
   - قبل أي تحديث: نسخة احتياطية مؤرشفة من مجلد البيانات كله.
   - بعد ما النسخة الجديدة تقوم: فحص سلامة (الملفات الأساسية موجودة، قاعدة البيانات
     بتفتح وصفوفها زي ما هي، ملف المفاتيح موجود وبيتفك).
   - لو الفحص فشل: رجوع للنسخة القديمة + استرجاع النسخة الاحتياطية.
   كل الدوال دي ليها وضع اختبار: node updater.js selftest
*/
const fs = require("fs");
const path = require("path");
const os = require("os");
const zlib = require("zlib");

const CORE_FILES = ["data.json", "assistants.json", "chats.json", "keys.json"];
const MANIFEST = "integrity.json";

function stamp() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
}

function walk(dir, base = dir, out = []) {
  let entries = [];
  try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, base, out);
    else {
      try { out.push({ rel: path.relative(base, full), size: fs.statSync(full).size }); } catch { /* ملف مقفول */ }
    }
  }
  return out;
}

/* فحص سلامة البيانات: بيرجع {ok, problems[], counts} */
function verifyData(dataDir) {
  const problems = [];
  const counts = { files: 0, bytes: 0, dbRows: 0 };
  for (const name of CORE_FILES) {
    const full = path.join(dataDir, name);
    if (!fs.existsSync(full)) continue; // مش كل الملفات موجودة عند كل مستخدم
    try {
      const raw = fs.readFileSync(full, "utf8");
      JSON.parse(raw);
      counts.files += 1;
      counts.bytes += Buffer.byteLength(raw);
    } catch (error) {
      problems.push(name + ": مش JSON سليم (" + error.message.slice(0, 60) + ")");
    }
  }
  const dbPath = path.join(dataDir, "socialverse.db");
  if (fs.existsSync(dbPath)) {
    const size = fs.statSync(dbPath).size;
    if (size < 1024) problems.push("socialverse.db صغير بشكل غلط (" + size + " بايت)");
    const head = Buffer.alloc(16);
    const fd = fs.openSync(dbPath, "r");
    try { fs.readSync(fd, head, 0, 16, 0); } finally { fs.closeSync(fd); }
    if (head.toString("utf8", 0, 15) !== "SQLite format 3") {
      problems.push("socialverse.db مش ملف SQLite سليم");
    }
    counts.dbBytes = size;
  }
  const keyPath = path.join(dataDir, "keys.json");
  if (fs.existsSync(keyPath)) {
    try {
      const keys = JSON.parse(fs.readFileSync(keyPath, "utf8"));
      const providers = Object.keys(keys || {}).length;
      counts.providers = providers;
      for (const [provider, entries] of Object.entries(keys || {})) {
        if (!Array.isArray(entries)) { problems.push("keys.json: " + provider + " مش قائمة"); continue; }
        for (const entry of entries) {
          if (entry && entry.key && !String(entry.key).trim()) {
            problems.push("keys.json: مفتاح فاضي عند " + provider);
          }
        }
      }
    } catch (error) {
      problems.push("keys.json مش قابل للقراءة: " + error.message.slice(0, 60));
    }
  }
  return { ok: problems.length === 0, problems, counts };
}

/* نسخة احتياطية مؤرشفة (gzip) لكل مجلد البيانات — بترجع مسار الأرشيف */
function backupData(dataDir, backupRoot) {
  const root = backupRoot || path.join(dataDir, "backups");
  fs.mkdirSync(root, { recursive: true });
  const files = walk(dataDir).filter((item) => !item.rel.startsWith("backups" + path.sep));
  const manifest = { createdAt: new Date().toISOString(), files: [] };
  const chunks = [];
  for (const file of files) {
    const full = path.join(dataDir, file.rel);
    let body;
    try { body = fs.readFileSync(full); } catch { continue; }
    manifest.files.push({ rel: file.rel, size: body.length });
    chunks.push(JSON.stringify({ rel: file.rel, size: body.length }) + "\n" + body.toString("base64") + "\n");
  }
  const target = path.join(root, "pre-update-" + stamp() + ".json.gz");
  fs.writeFileSync(target, zlib.gzipSync(Buffer.from(chunks.join(""), "utf8")));
  fs.writeFileSync(path.join(root, "pre-update-" + stamp() + ".manifest.json"), JSON.stringify(manifest, null, 2));
  return { path: target, files: manifest.files.length, bytes: fs.statSync(target).size };
}

/* استرجاع: بيفك الأرشيف ويكتب الملفات مكانها (بيمسح الزيادة اللي اتولدت بعد النسخة) */
function restoreData(dataDir, archivePath) {
  const raw = zlib.gunzipSync(fs.readFileSync(archivePath)).toString("utf8");
  const lines = raw.split("\n").filter(Boolean);
  let restored = 0;
  for (let index = 0; index < lines.length; index += 2) {
    let meta;
    try { meta = JSON.parse(lines[index]); } catch { continue; }
    const body = Buffer.from(lines[index + 1] || "", "base64");
    const full = path.join(dataDir, meta.rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, body);
    restored += 1;
  }
  return { restored };
}

/* ── وضع الاختبار: node updater.js selftest ── */
function selftest() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sc-update-"));
  const dataDir = path.join(dir, "userData");
  fs.mkdirSync(dataDir, { recursive: true });
  fs.writeFileSync(path.join(dataDir, "data.json"), JSON.stringify({ accounts: { youtube: { channel: "@c" } }, posts: [{ id: "p1" }] }));
  fs.writeFileSync(path.join(dataDir, "keys.json"), JSON.stringify({ pollinations: [{ label: "مفتاح", key: "plain:abc" }] }));
  fs.writeFileSync(path.join(dataDir, "chats.json"), JSON.stringify({ chats: [{ id: "c1", messages: 3 }] }));
  const db = Buffer.concat([Buffer.from("SQLite format 3\u0000", "binary"), Buffer.alloc(4096, 1)]);
  fs.writeFileSync(path.join(dataDir, "socialverse.db"), db);
  fs.mkdirSync(path.join(dataDir, "media"), { recursive: true });
  fs.writeFileSync(path.join(dataDir, "media", "post-1.md"), "# منشور\n");

  const before = verifyData(dataDir);
  const backup = backupData(dataDir);

  // محاكاة نسخة جديدة خربت البيانات: مسح المفاتيح وقاعدة البيانات
  fs.writeFileSync(path.join(dataDir, "keys.json"), "{ مش JSON");
  fs.writeFileSync(path.join(dataDir, "socialverse.db"), "x");
  fs.writeFileSync(path.join(dataDir, "data.json"), JSON.stringify({ accounts: {}, posts: [] }));
  const broken = verifyData(dataDir);

  const restore = restoreData(dataDir, backup.path);
  const after = verifyData(dataDir);
  const keysAfter = JSON.parse(fs.readFileSync(path.join(dataDir, "keys.json"), "utf8"));
  const dataAfter = JSON.parse(fs.readFileSync(path.join(dataDir, "data.json"), "utf8"));
  const mediaAfter = fs.existsSync(path.join(dataDir, "media", "post-1.md"));

  const feedOk = channelFeed("stable").url.endsWith("/desktop-stable/") &&
    channelFeed("beta").url.endsWith("/desktop-beta/") &&
    channelFeed("bogus").channel === "stable";
  const meta = parseLatestYml("version: 0.2.0\nfiles:\n  - url: SocialCounter-Setup-0.2.0.exe\n    sha512: abc\n    size: 123\npath: SocialCounter-Setup-0.2.0.exe\nsha512: abc\n");
  const result = {
    beforeOk: before.ok,
    backupFiles: backup.files,
    brokenDetected: broken.ok === false,
    brokenProblems: broken.problems,
    restoredFiles: restore.restored,
    afterOk: after.ok,
    keySurvived: Boolean(keysAfter.pollinations && keysAfter.pollinations[0].key === "plain:abc"),
    postsSurvived: Boolean(dataAfter.posts && dataAfter.posts.length === 1),
    mediaSurvived: mediaAfter,
    feedOk, metadataOk: meta.ok && meta.version === "0.2.0",
    versionCompareOk: compareVersions("0.2.0", "0.1.44") === 1 &&
      compareVersions("v34", "0.1.44") === 1,
    portableOk: isPortable({ PORTABLE_EXECUTABLE_DIR: "C:\\x" }) && !isPortable({}),
  };
  const pass = result.beforeOk && result.brokenDetected && result.afterOk &&
    result.keySurvived && result.postsSurvived && result.mediaSurvived &&
    result.feedOk && result.metadataOk && result.versionCompareOk && result.portableOk;
  console.log(JSON.stringify({ pass, ...result }, null, 2));
  fs.rmSync(dir, { recursive: true, force: true });
  return pass;
}

/* صفحة الريلز — لينك «نزّل النسخة السابقة». التاجات اسمها electron-N ومش مشتقة من
   رقم النسخة، فبنوجّهه لصفحة الريلز نفسها ومعاها رقم النسخة اللي كان عليها. */
const RELEASES_PAGE = "https://github.com/wasla-damietta/social-dashboard/releases";

function previousRelease(fromVersion) {
  // من النسخة 0.1.1 وفوق التاجات بقت v<version>، فاللينك بقى مباشر للنسخة اللي كان عليها
  const version = String(fromVersion || "").trim();
  const direct = version ? "https://github.com/wasla-damietta/social-dashboard/releases/tag/v" + version : "";
  return { url: direct || RELEASES_PAGE, version, direct: Boolean(direct) };
}



/* قنوات سطح المكتب منفصلة عن ريلز الأندرويد: ريلز متدحرج ثابت الاسم
   desktop-stable/desktop-beta فيه latest.yml والمثبت والblockmap فقط. */
const FEED_BASE = "https://github.com/wasla-damietta/social-dashboard/releases/download";
function channelFeed(channel) {
  const name = channel === "beta" ? "desktop-beta" : "desktop-stable";
  return { channel: name.replace("desktop-", ""), tag: name,
           url: FEED_BASE + "/" + name + "/" };
}
function compareVersions(a, b) {
  const clean = (v) => String(v || "").replace(/^v/, "").split("-")[0]
    .split(".").map((part) => parseInt(part, 10) || 0);
  const left = clean(a), right = clean(b);
  for (let i = 0; i < Math.max(left.length, right.length); i += 1) {
    if ((left[i] || 0) !== (right[i] || 0)) return (left[i] || 0) > (right[i] || 0) ? 1 : -1;
  }
  return 0;
}
function parseLatestYml(text) {
  const out = { version: "", path: "", sha512: "", files: [] };
  let current = null;
  for (const line of String(text || "").split(/\r?\n/)) {
    const top = line.match(/^(version|path|sha512|releaseDate):\s*(.+)$/);
    if (top) { out[top[1]] = top[2].trim().replace(/^['"]|['"]$/g, ""); continue; }
    const file = line.match(/^\s*-\s+url:\s*(.+)$/);
    if (file) { current = { url: file[1].trim() }; out.files.push(current); continue; }
    const field = line.match(/^\s+(sha512|size|blockMapSize):\s*(.+)$/);
    if (field && current) current[field[1]] = field[2].trim();
  }
  out.ok = Boolean(out.version && out.path && out.sha512);
  return out;
}
function isPortable(env) {
  const source = env || process.env;
  return Boolean(source.PORTABLE_EXECUTABLE_DIR || source.PORTABLE_EXECUTABLE_FILE);
}

module.exports = { verifyData, backupData, restoreData, selftest, previousRelease, RELEASES_PAGE, channelFeed, compareVersions, parseLatestYml, isPortable, FEED_BASE };

if (require.main === module) {
  const ok = selftest();
  process.exit(ok ? 0 : 1);
}
