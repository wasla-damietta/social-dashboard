/* v0.1.54 — محرك البث الخارجي الفعلي (RTMP) في عملية Electron الرئيسية.
 *
 * خط الأنابيب: الواجهة تسجّل ستريم البرنامج (كاميرا/شاشة/كانفس) بـ
 * MediaRecorder وتبعت القطع IPC هنا، وهنا بنشغّل ffmpeg يحوّلها
 * H.264/AAC داخل FLV ويبعتها بـ tee لكل المنصات المفعّلة المحفوظة.
 *
 * أمان المفاتيح: مفاتيح البث بتيجي هنا بس من الـ sidecar المحلي
 * المصادَق عليه (main-side)، ومش بتطلع للواجهة ولا بتتكتب في أي لوج:
 * أي نص راجع من ffmpeg بيتنقّى من الرابط الكامل والمفتاح قبل عرضه.
 *
 * ffmpeg: بندوّر بالترتيب — مجمّع مع التطبيق (resources/ffmpeg)،
 * مجلد بيانات المستخدم (userData/ffmpeg)، PATH النظام، أماكن ويندوز
 * الشائعة. الحزمة الحالية مش بتضمّن ffmpeg (الـ workflow مش بيجهّزه)،
 * فلو مش موجود بنعرض تنزيلًا صريحًا بضغطة المستخدم من gyan.dev
 * (بناء essentials الرسمي لويندوز) مع تحقق SHA-256، أو رسالة واضحة.
 */
"use strict";
const { spawn, spawnSync } = require("node:child_process");
const crypto = require("node:crypto");
const fs = require("node:fs");
const https = require("node:https");
const path = require("node:path");

const MAX_QUEUE_BYTES = 24 * 1024 * 1024; // سقف الانتظار قبل إيقاف صريح
const FFMPEG_WIN_ZIP = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip";
const FFMPEG_WIN_SHA = FFMPEG_WIN_ZIP + ".sha256";

/* ---------- تنقية الأسرار من أي نص معروض/مسجّل ---------- */
function redactSecrets(text, secrets) {
  let out = String(text || "");
  for (const secret of secrets || []) {
    if (!secret) continue;
    out = out.split(secret).join("••••");
    try { out = out.split(encodeURIComponent(secret)).join("••••"); } catch { /* تجاهل */ }
  }
  // أي رابط RTMP ظهر في رسالة ffmpeg يتشال مساره (فيه المفتاح غالبًا)
  out = out.replace(/rtmps?:\/\/[^\s'"]+/gi, (m) => {
    try { const u = new URL(m); return u.protocol + "//" + u.host + "/••••"; }
    catch { return "rtmp://••••"; }
  });
  return out;
}

/* ---------- التحقق من الهدف وبناء رابط الوجهة ---------- */
function validateTarget(target) {
  const platform = String((target && target.platform) || "").trim().toLowerCase();
  const url = String((target && target.rtmpUrl) || "").trim();
  const key = String((target && target.streamKey) || "").trim();
  if (!platform) return { ok: false, message: "منصة بث من غير اسم" };
  if (!url) return { ok: false, platform, message: "رابط خادم RTMP ناقص لمنصة " + platform };
  let parsed;
  try { parsed = new URL(url); } catch {
    return { ok: false, platform, message: "رابط RTMP غير صالح لمنصة " + platform };
  }
  if (parsed.protocol !== "rtmp:" && parsed.protocol !== "rtmps:") {
    return { ok: false, platform, message: "رابط البث لازم يبدأ بـ rtmp:// أو rtmps:// (" + platform + ")" };
  }
  if (!parsed.hostname) {
    return { ok: false, platform, message: "رابط RTMP من غير خادم لمنصة " + platform };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, platform, message: "رابط RTMP فيه بيانات دخول — شيلها وحط مفتاح البث بس (" + platform + ")" };
  }
  if (!key) {
    return { ok: false, platform, message: "مفتاح البث ناقص لمنصة " + platform + " — حطه من إعدادات البث في المنصة" };
  }
  if (/\s/.test(key) || /[\u0000-\u001f\u007f]/.test(key) || key.includes("://")) {
    return { ok: false, platform, message: "مفتاح البث فيه مسافات أو رموز غير صالحة (" + platform + ") — انسخه من المنصة زي ما هو" };
  }
  // الوجهة = الخادم + المفتاح، من غير تكرار لو المستخدم لصق الرابط كاملًا بالمفتاح
  const base = url.replace(/\/+$/, "");
  const destination = base.endsWith("/" + key) ? base : base + "/" + key;
  return { ok: true, platform, host: parsed.host, destination, key };
}

function validateTargets(targets) {
  const list = Array.isArray(targets) ? targets : [];
  const enabled = list.filter((t) => t && t.enabled !== false);
  if (!list.length) {
    return { ok: false, code: "no-targets",
      message: "مفيش أي منصة بث مربوطة — اربط منصة وحط مفتاح البث من كروت «ربط منصات البث» تحت، وفعّلها، وبعدين ابدأ." };
  }
  if (!enabled.length) {
    return { ok: false, code: "none-enabled",
      message: "فيه منصات مربوطة بس ولا واحدة مفعّلة — فعّل منصة واحدة على الأقل من كروت ربط منصات البث." };
  }
  const checked = [];
  for (const target of enabled) {
    const result = validateTarget(target);
    if (!result.ok) return { ok: false, code: "bad-target", message: result.message };
    checked.push(result);
  }
  return { ok: true, targets: checked };
}

/* هروب tee: الرابط بيعدّي على محلّل خيارات ffmpeg، فالرموز الخاصة
 * (| [ ] \ ') لازم تتهرّب وإلا الرابط يتقطع أو يترفض. */
function escapeTeeUrl(url) {
  return String(url).replace(/([\\'\[\]|])/g, "\\$1");
}

function outputSize(meta) {
  const w = Number(meta && meta.width) || 1280;
  const h = Number(meta && meta.height) || 720;
  return h > w ? { width: 720, height: 1280 } : { width: 1280, height: 720 };
}

function buildFfmpegArgs(targets, meta) {
  const { width, height } = outputSize(meta);
  const hasAudio = !meta || meta.hasAudio !== false;
  const args = [
    "-hide_banner", "-loglevel", "info", "-nostdin",
    "-fflags", "+genpts",
    "-i", "pipe:0",
  ];
  if (!hasAudio) args.push("-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100");
  args.push(
    "-map", "0:v:0",
    "-map", hasAudio ? "0:a:0" : "1:a:0",
    "-vf", "scale=" + width + ":" + height +
      ":force_original_aspect_ratio=decrease,pad=" + width + ":" + height +
      ":(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p",
    "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high",
    "-b:v", "4500k", "-maxrate", "4500k", "-bufsize", "9000k",
    "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
    "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
    "-af", "aresample=async=1:first_pts=0",
  );
  if (targets.length === 1) {
    args.push("-f", "flv", targets[0].destination);
  } else {
    const tee = targets
      .map((t) => "[f=flv:onfail=ignore]" + escapeTeeUrl(t.destination))
      .join("|");
    args.push("-f", "tee", tee);
  }
  return args;
}

/* ---------- العثور على ffmpeg ---------- */
function ffmpegFileName(platform) {
  return (platform || process.platform) === "win32" ? "ffmpeg.exe" : "ffmpeg";
}

function candidatePaths(options) {
  const opts = options || {};
  const platform = opts.platform || process.platform;
  const exe = ffmpegFileName(platform);
  const env = opts.env || process.env;
  const out = [];
  const push = (p) => { if (p && !out.includes(p)) out.push(p); };
  if (env.SOCIAL_COUNTER_FFMPEG) push(env.SOCIAL_COUNTER_FFMPEG);
  if (opts.resourcesPath) {
    push(path.join(opts.resourcesPath, "ffmpeg", exe));
    push(path.join(opts.resourcesPath, exe));
  }
  if (opts.appPath) {
    push(path.join(opts.appPath, "ffmpeg", exe));
    push(path.join(opts.appPath, "..", "ffmpeg", exe));
  }
  if (opts.userDataPath) {
    push(path.join(opts.userDataPath, "ffmpeg", exe));
    push(path.join(opts.userDataPath, exe));
  }
  if (platform === "win32") {
    const roots = [env.ProgramFiles, env["ProgramFiles(x86)"], env.LOCALAPPDATA,
      env.USERPROFILE, "C:\\"];
    for (const root of roots) {
      if (!root) continue;
      push(path.join(root, "ffmpeg", "bin", exe));
      push(path.join(root, "ffmpeg", exe));
    }
    if (env.USERPROFILE) {
      push(path.join(env.USERPROFILE, "scoop", "shims", exe));
      push(path.join(env.USERPROFILE, "scoop", "apps", "ffmpeg", "current", "bin", exe));
    }
    push("C:\\ProgramData\\chocolatey\\bin\\" + exe);
    if (env.LOCALAPPDATA) {
      push(path.join(env.LOCALAPPDATA, "Microsoft", "WinGet", "Links", exe));
    }
  } else {
    push("/usr/bin/ffmpeg"); push("/usr/local/bin/ffmpeg");
    push("/opt/homebrew/bin/ffmpeg");
  }
  // PATH النظام آخر حاجة (الاسم المجرد بيتحلّ من نظام التشغيل)
  push(exe);
  return out;
}

function probeFfmpeg(command) {
  try {
    const version = spawnSync(command, ["-hide_banner", "-version"],
      { encoding: "utf8", timeout: 8000, windowsHide: true });
    if (version.error || version.status !== 0) return null;
    const first = String(version.stdout || "").split("\n")[0].trim();
    const encoders = spawnSync(command, ["-hide_banner", "-encoders"],
      { encoding: "utf8", timeout: 8000, windowsHide: true });
    const enc = String((encoders && encoders.stdout) || "");
    const protocols = spawnSync(command, ["-hide_banner", "-protocols"],
      { encoding: "utf8", timeout: 8000, windowsHide: true });
    const proto = String((protocols && protocols.stdout) || "");
    return {
      path: command,
      version: first.replace(/^ffmpeg version\s*/i, "").split(/\s/)[0] || "",
      hasX264: /\blibx264\b/.test(enc),
      hasAac: /\baac\b/.test(enc),
      hasRtmp: /^\s*rtmps?\s*$/m.test(proto),
    };
  } catch { return null; }
}

function findFfmpeg(options) {
  const opts = options || {};
  for (const candidate of candidatePaths(opts)) {
    const isBareName = !candidate.includes(path.sep) && !candidate.includes("/");
    if (!isBareName) {
      try { if (!fs.statSync(candidate).isFile()) continue; } catch { continue; }
    }
    const probed = probeFfmpeg(candidate);
    if (!probed) continue;
    let source = "system";
    if (opts.userDataPath && candidate.startsWith(opts.userDataPath)) source = "userData";
    else if ((opts.resourcesPath && candidate.startsWith(opts.resourcesPath)) ||
             (opts.appPath && candidate.startsWith(opts.appPath))) source = "bundled";
    return { ...probed, source };
  }
  return null;
}

function ffmpegMissingMessage(platform) {
  if ((platform || process.platform) === "win32") {
    return "محرك البث ffmpeg مش موجود على الجهاز، ومن غيره مفيش إرسال فعلي للمنصات. " +
      "دوس «تنزيل ffmpeg» وهيتنزّل مرة واحدة (حوالي 30 ميجا) من gyan.dev ويتحفظ جوه بيانات التطبيق، " +
      "أو ثبّته بنفسك وخليه في PATH.";
  }
  return "محرك البث ffmpeg مش موجود على الجهاز، ومن غيره مفيش إرسال فعلي للمنصات. " +
    "ثبّته من مدير حزم نظامك (مثلًا: sudo apt install ffmpeg) وبعدين ابدأ البث تاني.";
}

/* ---------- تنزيل ffmpeg لويندوز (بضغطة صريحة من المستخدم) ---------- */
function httpsGet(url, redirects) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { headers: { "user-agent": "SocialCounter" } }, (res) => {
      if ([301, 302, 303, 307, 308].includes(res.statusCode) && res.headers.location) {
        res.resume();
        if ((redirects || 0) >= 5) return reject(new Error("تحويلات كتير أثناء التنزيل"));
        return resolve(httpsGet(new URL(res.headers.location, url).toString(), (redirects || 0) + 1));
      }
      if (res.statusCode !== 200) {
        res.resume();
        return reject(new Error("الخادم رد بـ " + res.statusCode + " أثناء تنزيل ffmpeg"));
      }
      resolve(res);
    });
    req.setTimeout(60000, () => req.destroy(new Error("التنزيل أخد وقت طويل")));
    req.on("error", reject);
  });
}

async function downloadToFile(url, filePath, onProgress) {
  const res = await httpsGet(url);
  const total = Number(res.headers["content-length"]) || 0;
  let received = 0;
  await new Promise((resolve, reject) => {
    const out = fs.createWriteStream(filePath);
    res.on("data", (chunk) => {
      received += chunk.length;
      if (onProgress && total) onProgress(Math.round(received * 100 / total));
    });
    res.pipe(out);
    out.on("finish", resolve);
    out.on("error", reject);
    res.on("error", reject);
  });
  return received;
}

async function fetchText(url) {
  const res = await httpsGet(url);
  const chunks = [];
  for await (const chunk of res) chunks.push(chunk);
  return Buffer.concat(chunks).toString("utf8");
}

function findFileRecursive(dir, name, depth) {
  if ((depth || 0) > 5) return "";
  let entries = [];
  try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return ""; }
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isFile() && entry.name.toLowerCase() === name.toLowerCase()) return full;
  }
  for (const entry of entries) {
    if (entry.isDirectory()) {
      const found = findFileRecursive(path.join(dir, entry.name), name, (depth || 0) + 1);
      if (found) return found;
    }
  }
  return "";
}

/* التنزيل والفك والتحقق — ويندوز بس؛ باقي الأنظمة رسالة تثبيت واضحة. */
async function installFfmpeg(options) {
  const opts = options || {};
  const platform = opts.platform || process.platform;
  if (platform !== "win32") {
    return { ok: false, code: "ffmpeg-install-unsupported",
      message: ffmpegMissingMessage(platform) };
  }
  if (!opts.userDataPath) return { ok: false, message: "مجلد بيانات التطبيق غير معروف" };
  const onProgress = typeof opts.onProgress === "function" ? opts.onProgress : null;
  const destDir = path.join(opts.userDataPath, "ffmpeg");
  const workDir = path.join(opts.userDataPath, "ffmpeg-download");
  fs.mkdirSync(destDir, { recursive: true });
  fs.rmSync(workDir, { recursive: true, force: true });
  fs.mkdirSync(workDir, { recursive: true });
  const zipPath = path.join(workDir, "ffmpeg-release-essentials.zip");
  try {
    if (onProgress) onProgress({ stage: "download", percent: 0,
      message: "بننزّل ffmpeg من gyan.dev…" });
    await downloadToFile(FFMPEG_WIN_ZIP, zipPath, (percent) => {
      if (onProgress) onProgress({ stage: "download", percent,
        message: "بننزّل ffmpeg… " + percent + "٪" });
    });
    if (onProgress) onProgress({ stage: "verify", percent: 100,
      message: "بنتأكد من سلامة الملف (SHA-256)…" });
    const expected = (await fetchText(FFMPEG_WIN_SHA)).trim().split(/\s+/)[0].toLowerCase();
    const actual = crypto.createHash("sha256")
      .update(fs.readFileSync(zipPath)).digest("hex");
    if (!/^[0-9a-f]{64}$/.test(expected) || expected !== actual) {
      return { ok: false, code: "ffmpeg-checksum",
        message: "ملف ffmpeg المنزّل مش مطابق لبصمة SHA-256 الرسمية — اتوقف التثبيت. جرّب تاني." };
    }
    if (onProgress) onProgress({ stage: "extract", percent: 100,
      message: "بنفك ضغط ffmpeg…" });
    const extract = spawnSync("powershell.exe",
      ["-NoProfile", "-NonInteractive", "-Command",
        "Expand-Archive -LiteralPath '" + zipPath.replace(/'/g, "''") +
        "' -DestinationPath '" + workDir.replace(/'/g, "''") + "' -Force"],
      { encoding: "utf8", timeout: 180000, windowsHide: true });
    if (extract.error || extract.status !== 0) {
      return { ok: false, code: "ffmpeg-extract",
        message: "مقدرناش نفك ضغط ffmpeg على الجهاز ده. ثبّته يدويًا وخليه في PATH وبعدين ابدأ البث." };
    }
    const found = findFileRecursive(workDir, "ffmpeg.exe");
    if (!found) {
      return { ok: false, code: "ffmpeg-not-in-zip",
        message: "الملف المنزّل مفيهوش ffmpeg.exe — اتوقف التثبيت." };
    }
    const dest = path.join(destDir, "ffmpeg.exe");
    fs.copyFileSync(found, dest);
    const probed = probeFfmpeg(dest);
    if (!probed || !probed.hasX264 || !probed.hasAac || !probed.hasRtmp) {
      return { ok: false, code: "ffmpeg-unusable",
        message: "ffmpeg اتنزّل بس مش بيشتغل صح على الجهاز ده (ناقصه ترميز H.264/AAC أو RTMP)." };
    }
    return { ok: true, ffmpeg: { ...probed, source: "userData" },
      message: "ffmpeg جاهز (إصدار " + probed.version + ") — ابدأ البث دلوقتي." };
  } catch (error) {
    return { ok: false, code: "ffmpeg-download",
      message: "تنزيل ffmpeg فشل: " + String(error && error.message || error).slice(0, 160) +
        " — راجع النت وجرّب تاني، أو ثبّته يدويًا وخليه في PATH." };
  } finally {
    try { fs.rmSync(workDir, { recursive: true, force: true }); } catch { /* تجاهل */ }
  }
}

/* ---------- جلسة بث واحدة ---------- */
class BroadcastSession {
  constructor(options) {
    const opts = options || {};
    this.ffmpegPath = opts.ffmpegPath;
    this.targets = opts.targets || []; // ناتج validateTargets (فيه الوجهات سرًا)
    this.meta = opts.meta || {};
    this.onState = typeof opts.onState === "function" ? opts.onState : () => {};
    this.spawnImpl = opts.spawnImpl || spawn;
    this.child = null;
    this.state = "idle"; // idle|starting|live|stopping|stopped|error
    this.startedAt = 0;
    this.bytesIn = 0;
    this.queuedBytes = 0;
    this.queue = [];
    this.writing = false;
    this.stderrTail = "";
    this.stats = { fps: 0, bitrateKbps: 0, frame: 0, speed: 0 };
    this.secrets = [];
    for (const t of this.targets) this.secrets.push(t.destination, t.key);
    this._exitWaiters = [];
    this._sawOutput = false;
  }

  publicState(extra) {
    return {
      state: this.state,
      live: this.state === "live" || this.state === "starting",
      platforms: this.targets.map((t) => t.platform),
      hosts: this.targets.map((t) => t.host),
      startedAt: this.startedAt || null,
      durationSec: this.startedAt
        ? Math.max(0, Math.round((Date.now() - this.startedAt) / 1000)) : 0,
      bytesIn: this.bytesIn,
      fps: this.stats.fps,
      bitrateKbps: this.stats.bitrateKbps,
      ...(extra || {}),
    };
  }

  _emit(extra) {
    try { this.onState(this.publicState(extra)); } catch { /* الواجهة قفلت */ }
  }

  start() {
    if (this.child) return { ok: false, message: "فيه بث شغال بالفعل" };
    const args = buildFfmpegArgs(this.targets, this.meta);
    this.state = "starting";
    this.startedAt = Date.now();
    let child;
    try {
      child = this.spawnImpl(this.ffmpegPath, args,
        { stdio: ["pipe", "ignore", "pipe"], windowsHide: true });
    } catch (error) {
      this.state = "error";
      return { ok: false, code: "ffmpeg-spawn",
        message: "مقدرناش نشغّل ffmpeg: " + redactSecrets(error.message, this.secrets) };
    }
    this.child = child;
    child.stdin.on("error", () => { /* EPIPE لما ffmpeg يقفل — الخروج بيعالجه */ });
    child.stderr.on("data", (data) => this._onStderr(data));
    child.on("error", (error) => this._onExit(null, error));
    child.on("exit", (code, signal) => this._onExit(code, null, signal));
    this._emit({ message: "بنوصّل بمنصات البث: " +
      this.targets.map((t) => t.platform).join("، ") + "…" });
    return { ok: true, ...this.publicState() };
  }

  _onStderr(data) {
    const text = redactSecrets(data.toString("utf8"), this.secrets);
    this.stderrTail = (this.stderrTail + text).slice(-4000);
    const frame = /frame=\s*(\d+)/.exec(text);
    if (frame) {
      this.stats.frame = Number(frame[1]);
      const fps = /fps=\s*([\d.]+)/.exec(text);
      const bitrate = /bitrate=\s*([\d.]+)kbits\/s/.exec(text);
      const speed = /speed=\s*([\d.]+)x/.exec(text);
      if (fps) this.stats.fps = Math.round(Number(fps[1]));
      if (bitrate) this.stats.bitrateKbps = Math.round(Number(bitrate[1]));
      if (speed) this.stats.speed = Number(speed[1]);
      if (!this._sawOutput && this.state === "starting") {
        this._sawOutput = true;
        this.state = "live";
        this._emit({ message: "🔴 البث الخارجي شغال فعليًا على: " +
          this.targets.map((t) => t.platform).join("، ") });
      } else if (this.state === "live") {
        this._emit({});
      }
    }
  }

  _onExit(code, error, signal) {
    if (!this.child && this.state !== "starting") return;
    const wasStopping = this.state === "stopping";
    this.child = null;
    this.queue = [];
    this.queuedBytes = 0;
    const waiters = this._exitWaiters.splice(0);
    if (wasStopping) {
      this.state = "stopped";
      this._emit({ message: "البث الخارجي وقف. المنصات هتقفل البث من عندها خلال ثواني." });
    } else {
      this.state = "error";
      const tail = this.stderrTail.trim().split("\n").filter(Boolean).slice(-3).join(" · ");
      this._emit({
        code: "ffmpeg-exit",
        message: "البث الخارجي وقف فجأة" +
          (error ? " (" + redactSecrets(error.message, this.secrets) + ")"
            : code !== null && code !== undefined ? " (ffmpeg خرج بكود " + code + ")"
            : signal ? " (إشارة " + signal + ")" : "") +
          ". غالبًا مفتاح بث غلط/منتهي أو النت قطع. حدّث المفتاح من المنصة وجرّب تاني." +
          (tail ? " آخر رسالة: " + tail.slice(0, 300) : ""),
      });
    }
    for (const resolve of waiters) resolve(this.publicState());
  }

  /* قطعة من MediaRecorder. بترجع وعدًا بيتحل لما تتكتب فعليًا،
   * فالواجهة تقدر تضغط عكسيًا (backpressure) من غير ما نخزّن بلا حد. */
  write(chunk) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk || []);
    if (!buffer.length) return Promise.resolve({ ok: true, queuedBytes: this.queuedBytes });
    if (!this.child || this.state === "stopping" || this.state === "stopped" ||
        this.state === "error") {
      return Promise.resolve({ ok: false, code: "not-live",
        message: "البث الخارجي مش شغال — القطعة ما اتبعتتش." });
    }
    if (this.queuedBytes + buffer.length > MAX_QUEUE_BYTES) {
      const message = "الترميز/النت أبطأ من مصدر البث والبيانات اتكدّست — " +
        "وقفنا البث بدل ما يبوظ. قلّل جودة المصدر أو راجع سرعة الرفع وجرّب تاني.";
      this.state = "error";
      this._emit({ code: "backpressure", message });
      this._kill("SIGTERM");
      return Promise.resolve({ ok: false, code: "backpressure", message });
    }
    this.bytesIn += buffer.length;
    this.queuedBytes += buffer.length;
    return new Promise((resolve) => {
      this.queue.push({ buffer, resolve });
      this._pump();
    });
  }

  _pump() {
    if (this.writing || !this.child) return;
    const item = this.queue.shift();
    if (!item) return;
    this.writing = true;
    let flushed = true;
    try {
      flushed = this.child.stdin.write(item.buffer, () => {
        this.queuedBytes -= item.buffer.length;
        this.writing = false;
        item.resolve({ ok: true, queuedBytes: this.queuedBytes });
        this._pump();
      });
    } catch {
      this.queuedBytes -= item.buffer.length;
      this.writing = false;
      item.resolve({ ok: false, code: "stdin-closed",
        message: "قناة ffmpeg قفلت — البث وقف." });
      this._pump();
    }
    void flushed; // الانتظار على callback الكتابة هو الضغط العكسي نفسه
  }

  _kill(signal) {
    if (!this.child) return;
    try { this.child.kill(signal); } catch { /* قفل خلاص */ }
  }

  async stop(timeoutMs) {
    if (!this.child) {
      this.state = this.state === "error" ? "error" : "stopped";
      return { ok: true, ...this.publicState() };
    }
    this.state = "stopping";
    this._emit({ message: "بنوقف البث الخارجي وبنقفل الاتصال بالمنصات…" });
    const exited = new Promise((resolve) => this._exitWaiters.push(resolve));
    try { this.child.stdin.end(); } catch { /* تجاهل */ }
    const limit = timeoutMs || 6000;
    const timers = [
      setTimeout(() => this._kill("SIGTERM"), Math.min(3000, limit)),
      setTimeout(() => this._kill("SIGKILL"), limit),
    ];
    const result = await exited;
    timers.forEach(clearTimeout);
    return { ok: true, ...result };
  }
}

module.exports = {
  MAX_QUEUE_BYTES,
  FFMPEG_WIN_ZIP,
  redactSecrets,
  validateTarget,
  validateTargets,
  escapeTeeUrl,
  buildFfmpegArgs,
  candidatePaths,
  probeFfmpeg,
  findFfmpeg,
  ffmpegMissingMessage,
  installFfmpeg,
  BroadcastSession,
};
