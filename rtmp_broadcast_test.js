/* اختبارات البث الخارجي RTMP v0.1.55.
 * وحدات: التحقق/الهروب/التنقية/العثور على ffmpeg.
 * تكامل (لو ffmpeg موجود): مصدر WebM صناعي → BroadcastSession →
 * خادم RTMP محلي (ffmpeg -listen) → ملف FLV يتحقق منه بـ ffprobe
 * إنه H.264/AAC فعلًا. وكمان tee لمنصتين محليتين في نفس الوقت. */
"use strict";
const assert = require("node:assert");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const rtmp = require("./electron/rtmp_broadcast");

let passed = 0, failed = 0;
function t(name, fn) {
  try { fn(); passed++; console.log("ok -", name); }
  catch (e) { failed++; console.log("FAIL -", name, ":", e.message); }
}
async function ta(name, fn) {
  try { await fn(); passed++; console.log("ok -", name); }
  catch (e) { failed++; console.log("FAIL -", name, ":", e.message); }
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- وحدات ---------- */
t("validate: join url + key", () => {
  const r = rtmp.validateTarget({ platform: "youtube",
    rtmpUrl: "rtmp://a.rtmp.youtube.com/live2", streamKey: "abcd-1234" });
  assert(r.ok && r.destination === "rtmp://a.rtmp.youtube.com/live2/abcd-1234");
  assert(r.host === "a.rtmp.youtube.com");
});
t("validate: trailing slash + full url with key not duplicated", () => {
  const a = rtmp.validateTarget({ platform: "facebook",
    rtmpUrl: "rtmps://live-api-s.facebook.com:443/rtmp/", streamKey: "k1" });
  assert(a.destination === "rtmps://live-api-s.facebook.com:443/rtmp/k1");
  const b = rtmp.validateTarget({ platform: "twitch",
    rtmpUrl: "rtmp://live.twitch.tv/app/live_key", streamKey: "live_key" });
  assert(b.destination === "rtmp://live.twitch.tv/app/live_key");
});
t("validate: rejects bad url/key", () => {
  assert(!rtmp.validateTarget({ platform: "x", rtmpUrl: "https://e.com", streamKey: "k" }).ok);
  assert(!rtmp.validateTarget({ platform: "x", rtmpUrl: "rtmp://h/app", streamKey: "" }).ok);
  assert(!rtmp.validateTarget({ platform: "x", rtmpUrl: "rtmp://h/app", streamKey: "a b" }).ok);
  assert(!rtmp.validateTarget({ platform: "x", rtmpUrl: "rtmp://u:p@h/app", streamKey: "k" }).ok);
  assert(!rtmp.validateTarget({ platform: "x", rtmpUrl: "مش رابط", streamKey: "k" }).ok);
});
t("validateTargets: none / none enabled / one bad", () => {
  assert(rtmp.validateTargets([]).code === "no-targets");
  assert(rtmp.validateTargets([{ platform: "youtube", rtmpUrl: "rtmp://h/a",
    streamKey: "k", enabled: false }]).code === "none-enabled");
  const bad = rtmp.validateTargets([
    { platform: "youtube", rtmpUrl: "rtmp://h/a", streamKey: "k", enabled: true },
    { platform: "kick", rtmpUrl: "rtmps://h", streamKey: "", enabled: true }]);
  assert(!bad.ok && bad.message.includes("kick"));
  const good = rtmp.validateTargets([
    { platform: "youtube", rtmpUrl: "rtmp://h/a", streamKey: "k", enabled: true },
    { platform: "kick", rtmpUrl: "rtmps://h", streamKey: "", enabled: false }]);
  assert(good.ok && good.targets.length === 1);
});
t("tee escaping", () => {
  assert(rtmp.escapeTeeUrl("rtmp://h/app/a|b[c]") === "rtmp://h/app/a\\|b\\[c\\]");
});
t("args: single flv, multi tee, vertical size, silent audio input", () => {
  const one = rtmp.buildFfmpegArgs(
    [{ destination: "rtmp://h/app/k" }], { width: 1280, height: 720, hasAudio: true });
  assert(one.includes("libx264") && one.includes("aac"));
  assert(one[one.length - 2] === "flv" && one[one.length - 1] === "rtmp://h/app/k");
  const two = rtmp.buildFfmpegArgs(
    [{ destination: "rtmp://h/app/k1" }, { destination: "rtmps://h2/app/k|2" }],
    { width: 720, height: 1280, hasAudio: false });
  const teeArg = two[two.length - 1];
  assert(two[two.length - 2] === "tee");
  assert(teeArg.includes("[f=flv:onfail=ignore]rtmp://h/app/k1|"));
  assert(teeArg.includes("k\\|2"));
  assert(two.some((a) => a.includes("scale=720:1280")));
  assert(two.some((a) => a.includes("anullsrc")));
});
t("redact: destination, key and bare rtmp urls never survive", () => {
  const dest = "rtmp://a.rtmp.youtube.com/live2/SECRETKEY99";
  const out = rtmp.redactSecrets(
    "Opening '" + dest + "' failed key=SECRETKEY99 see rtmps://h/app/SECRETKEY99",
    [dest, "SECRETKEY99"]);
  assert(!out.includes("SECRETKEY99"), out);
  assert(out.includes("••••"));
});
t("candidate paths: bundled/userData before PATH, windows commons", () => {
  const list = rtmp.candidatePaths({ platform: "win32",
    resourcesPath: "C:\\app\\resources", userDataPath: "C:\\Users\\u\\AppData\\Roaming\\SocialCounter",
    env: { ProgramFiles: "C:\\Program Files", USERPROFILE: "C:\\Users\\u" } });
  assert(list[0].endsWith(path.join("resources", "ffmpeg", "ffmpeg.exe")) ||
         list[0].includes("resources"));
  assert(list.some((p) => p.includes("SocialCounter") && p.endsWith("ffmpeg.exe")));
  assert(list[list.length - 1] === "ffmpeg.exe");
});
t("missing ffmpeg message is Arabic and honest", () => {
  assert(rtmp.ffmpegMissingMessage("win32").includes("ffmpeg"));
  assert(rtmp.ffmpegMissingMessage("linux").includes("apt install ffmpeg"));
});
t("packaging: engine in build.files, renderer helper loaded, version", () => {
  const pkg = require("./electron/package.json");
  assert(pkg.version === "0.1.55");
  assert(pkg.build.files.includes("rtmp_broadcast.js"));
  const idx = fs.readFileSync("electron/renderer/index.html", "utf8");
  assert(idx.indexOf("rtmp_broadcast.js") < idx.indexOf("big_batch.js"));
  assert(idx.indexOf("rtmp_broadcast.js") < idx.indexOf("v52_live.js"));
  const main = fs.readFileSync("electron/main.js", "utf8");
  assert(main.includes("MAIN_ONLY_SIDECAR_PATHS"));
  assert(main.includes('"/big-batch/broadcast-targets"'));
  const preload = fs.readFileSync("electron/preload.js", "utf8");
  assert(!preload.includes("broadcast-targets"), "preload must not expose key path");
});

/* ---------- تكامل محلي ---------- */
function makeSyntheticWebm(ffmpeg, file) {
  const r = spawnSync(ffmpeg, ["-hide_banner", "-loglevel", "error", "-y",
    "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=4",
    "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
    "-c:v", "libvpx", "-b:v", "800k", "-c:a", "libopus", "-b:a", "64k",
    "-shortest", file], { encoding: "utf8", timeout: 60000 });
  assert(r.status === 0, "synthetic webm: " + r.stderr);
}
function startRtmpListener(ffmpeg, port, outFile) {
  const child = spawn(ffmpeg, ["-hide_banner", "-loglevel", "error", "-y",
    "-listen", "1", "-timeout", "15000000",
    "-i", "rtmp://127.0.0.1:" + port + "/live/testkey",
    "-c", "copy", outFile], { stdio: ["ignore", "ignore", "pipe"] });
  child.stderr.on("data", () => {});
  return child;
}
function probeCodecs(file) {
  const r = spawnSync("ffprobe", ["-v", "error", "-show_entries",
    "stream=codec_name,codec_type", "-of", "csv", file],
    { encoding: "utf8", timeout: 30000 });
  return String(r.stdout || "");
}
async function feedFile(session, file) {
  const data = fs.readFileSync(file);
  const chunkSize = 64 * 1024;
  for (let i = 0; i < data.length; i += chunkSize) {
    const res = await session.write(data.subarray(i, i + chunkSize));
    assert(res.ok, "write: " + JSON.stringify(res));
    await sleep(120); // إيقاع قريب من الزمن الحقيقي
  }
}

(async () => {
  const found = rtmp.findFfmpeg({});
  if (!found) {
    console.log("skip - integration: ffmpeg not available on this machine");
  } else {
    t("findFfmpeg: system ffmpeg with x264/aac/rtmp", () => {
      assert(found.hasX264 && found.hasAac && found.hasRtmp, JSON.stringify(found));
    });
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sc-rtmp-test-"));
    const webm = path.join(tmp, "synthetic.webm");
    makeSyntheticWebm(found.path, webm);

    await ta("integration: synthetic source → local RTMP → H.264/AAC FLV", async () => {
      const out = path.join(tmp, "received.flv");
      const listener = startRtmpListener(found.path, 19361, out);
      await sleep(700);
      const states = [];
      const validated = rtmp.validateTargets([{ platform: "custom",
        rtmpUrl: "rtmp://127.0.0.1:19361/live", streamKey: "testkey", enabled: true }]);
      assert(validated.ok);
      const session = new rtmp.BroadcastSession({ ffmpegPath: found.path,
        targets: validated.targets, meta: { width: 640, height: 360, hasAudio: true },
        onState: (s) => states.push(s) });
      assert(session.start().ok);
      await feedFile(session, webm);
      const stopped = await session.stop();
      assert(stopped.state === "stopped", JSON.stringify(stopped));
      await sleep(800);
      try { listener.kill("SIGKILL"); } catch { /* خلص */ }
      assert(fs.existsSync(out) && fs.statSync(out).size > 20000,
        "received FLV size " + (fs.existsSync(out) ? fs.statSync(out).size : 0));
      const codecs = probeCodecs(out);
      assert(codecs.includes("h264"), codecs);
      assert(codecs.includes("aac"), codecs);
      assert(states.some((s) => s.state === "live"), "live state emitted");
      assert(!JSON.stringify(states).includes("testkey"), "key leaked in state");
    });

    await ta("integration: tee to two local RTMP targets at once", async () => {
      const out1 = path.join(tmp, "tee1.flv");
      const out2 = path.join(tmp, "tee2.flv");
      const l1 = startRtmpListener(found.path, 19362, out1);
      const l2 = startRtmpListener(found.path, 19363, out2);
      await sleep(700);
      const validated = rtmp.validateTargets([
        { platform: "custom", rtmpUrl: "rtmp://127.0.0.1:19362/live", streamKey: "testkey", enabled: true },
        { platform: "youtube", rtmpUrl: "rtmp://127.0.0.1:19363/live", streamKey: "testkey", enabled: true }]);
      const session = new rtmp.BroadcastSession({ ffmpegPath: found.path,
        targets: validated.targets, meta: { width: 640, height: 360, hasAudio: true },
        onState: () => {} });
      assert(session.start().ok);
      await feedFile(session, webm);
      await session.stop();
      await sleep(800);
      for (const l of [l1, l2]) { try { l.kill("SIGKILL"); } catch { /* خلص */ } }
      for (const out of [out1, out2]) {
        assert(fs.existsSync(out) && fs.statSync(out).size > 20000,
          out + " size " + (fs.existsSync(out) ? fs.statSync(out).size : 0));
        assert(probeCodecs(out).includes("h264"));
      }
    });

    await ta("integration: unreachable target surfaces Arabic error, no key leak", async () => {
      const states = [];
      const validated = rtmp.validateTargets([{ platform: "custom",
        rtmpUrl: "rtmp://127.0.0.1:19399/live", streamKey: "SECRETKEY99", enabled: true }]);
      const session = new rtmp.BroadcastSession({ ffmpegPath: found.path,
        targets: validated.targets, meta: { width: 640, height: 360, hasAudio: true },
        onState: (s) => states.push(s) });
      assert(session.start().ok);
      const data = fs.readFileSync(webm);
      for (let i = 0; i < data.length && session.child; i += 65536) {
        await session.write(data.subarray(i, i + 65536)).catch(() => {});
        await sleep(60);
      }
      for (let i = 0; i < 40 && session.child; i++) await sleep(250);
      if (session.child) await session.stop(1500);
      const err = states.find((s) => s.state === "error");
      assert(err, "expected error state: " + JSON.stringify(states.map((s) => s.state)));
      assert(!JSON.stringify(states).includes("SECRETKEY99"), "key leaked");
    });
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log("rtmp broadcast: " + passed + " passed, " + failed + " failed");
  process.exit(failed ? 1 : 0);
})();
