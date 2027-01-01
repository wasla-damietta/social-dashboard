/* اختبارات محرر المونتاج: نموذج التايم لاين + مكتبات الخطوط والمؤثرات
 * + تحويل MP4 فعلي بـ ffmpeg لو موجود. */
"use strict";
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const Model = require("./electron/renderer/montage_editor.js");
const montage = require("./electron/montage_export.js");

let passed = 0;
function check(name, fn) {
  fn();
  passed += 1;
  console.log("✓", name);
}

check("مكتبة خطوط فيها عربي مضمّن واختيارات كتير", () => {
  assert.ok(Model.FONTS.length >= 12);
  assert.ok(Model.FONTS.some((f) => f.id === "almarai" && f.bundled));
  assert.ok(Model.FONTS.some((f) => f.id === "cairo" && f.bundled));
});

check("مكتبة مؤثرات وفلاتر وانتقالات وحركات نص", () => {
  assert.ok(Model.FILTERS.length >= 12);
  assert.ok(Model.EFFECTS.length >= 14);
  assert.ok(Model.EFFECTS.some((e) => e.id === "chroma"));
  assert.ok(Model.EFFECTS.some((e) => e.id === "kenburns"));
  assert.ok(Model.TRANSITIONS.length >= 6);
  assert.ok(Model.TEXT_ANIMS.length >= 6);
  assert.ok(Model.STICKERS.length >= 24);
});

check("رجوع وصفحة رئيسية واضحين جوه شريط المونتاج", () => {
  const src = fs.readFileSync(path.join(__dirname, "electron/renderer/montage_editor.js"), "utf8");
  const app = fs.readFileSync(path.join(__dirname, "electron/renderer/app.js"), "utf8");
  assert.ok(src.includes("↩ رجوع") && src.includes("⌂ الصفحة الرئيسية"));
  assert.ok(src.includes("window.SCNavBack") && src.includes("window.SCNavHome"));
  assert.ok(app.includes("window.SCNavBack") && app.includes("window.SCNavHome"));
});

check("قوالب وبلجينات مونتاج داخل التطبيق", () => {
  assert.ok(Model.MONTAGE_TEMPLATES.length >= 8);
  assert.ok(Model.PLUGINS.length >= 10);
  assert.ok(Model.PLUGINS.some((p) => p.id === "capcut" && /يدوي/.test(p.status)));
});

check("مدة الكليب مع القص والسرعة", () => {
  assert.strictEqual(Model.clipDuration({ duration: 10, trimStart: 2, trimEnd: 8, speed: 2 }), 3);
  assert.strictEqual(Model.clipDuration({ duration: 4, trimStart: 0, trimEnd: 4, speed: 0.5 }), 8);
});

check("clipAt بيحدد الكليب والمحلي صح", () => {
  const project = { clips: [
    { id: "a", duration: 3, trimStart: 0, trimEnd: 3, speed: 1 },
    { id: "b", duration: 4, trimStart: 1, trimEnd: 5, speed: 1 },
  ] };
  assert.strictEqual(Model.projectDuration(project), 7);
  const found = Model.clipAt(project, 4.5);
  assert.strictEqual(found.clip.id, "b");
  assert.strictEqual(found.local, 1.5);
});

check("تقسيم كليب عند المؤشر", () => {
  const project = { clips: [{ id: "a", name: "مشهد", duration: 10, trimStart: 0, trimEnd: 10, speed: 1 }] };
  const second = Model.splitClip(project, "a", 4);
  assert.ok(second);
  assert.strictEqual(project.clips.length, 2);
  assert.strictEqual(project.clips[0].trimEnd, 4);
  assert.strictEqual(project.clips[1].trimStart, 4);
  assert.strictEqual(Model.projectDuration(project), 10);
  assert.strictEqual(Model.splitClip(project, "a", 0.05), null);
});

check("ترجمة من سكربت وSRT رايح جاي", () => {
  const caps = Model.scriptToCaptions("أهلًا بيكم\nالخطوة الأولى\nجربها", 9);
  assert.strictEqual(caps.length, 3);
  assert.strictEqual(caps[1].start, 3);
  const srt = Model.captionsToSrt(caps);
  const back = Model.parseSrt(srt);
  assert.strictEqual(back.length, 3);
  assert.strictEqual(back[0].text, "أهلًا بيكم");
  assert.ok(Math.abs(back[2].start - 6) < 0.01);
});

check("اختيار صيغة التسجيل يفضّل MP4", () => {
  assert.match(Model.pickExportMime(() => true), /mp4/);
  assert.match(Model.pickExportMime((m) => m.includes("webm")), /webm/);
  assert.strictEqual(Model.pickExportMime(() => false), "");
});

check("وسائط تصدير MP4: أبعاد زوجية وH.264/AAC وfaststart", () => {
  const args = montage.buildConvertArgs("in.webm", "out.mp4", { width: 1081, height: 1921, fps: 30 });
  assert.ok(args.includes("libx264"));
  assert.ok(args.includes("aac"));
  assert.ok(args.join(" ").includes("scale=1080:1920"));
  assert.ok(args.includes("+faststart"));
  assert.strictEqual(montage.safeName("ريلز/أوكسجين: يناير.mp4"), "ريلز-أوكسجين-يناير");
});

async function ffmpegExport() {
  const probe = spawnSync("ffmpeg", ["-hide_banner", "-version"], { encoding: "utf8" });
  if (probe.error || probe.status !== 0) {
    console.log("… ffmpeg مش موجود هنا — تخطي اختبار التحويل الفعلي");
    return;
  }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sc-montage-test-"));
  const input = path.join(dir, "input.webm");
  const made = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y",
    "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=1.2",
    "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2",
    "-c:v", "libvpx-vp9", "-b:v", "500k", "-c:a", "libopus", "-shortest", input],
    { encoding: "utf8" });
  assert.strictEqual(made.status, 0, made.stderr);
  const session = new montage.MontageExportSession({
    ffmpegPath: "ffmpeg", directory: dir,
    meta: { name: "اختبار مونتاج", mime: "video/webm", width: 360, height: 640, fps: 30 },
  });
  assert.ok(session.start().ok);
  const bytes = fs.readFileSync(input);
  assert.ok((await session.write(bytes.subarray(0, 1000))).ok);
  assert.ok((await session.write(bytes.subarray(1000))).ok);
  const result = await session.finish();
  assert.ok(result.ok, result.message);
  assert.ok(result.size > 1000);
  assert.match(result.dataUrl, /^data:video\/mp4;base64,/);
  const head = fs.readFileSync(result.path).subarray(4, 12).toString("latin1");
  assert.ok(head.includes("ftyp"), "ملف MP4 حقيقي: " + head);
  passed += 1;
  console.log("✓ تحويل تسجيل WebM إلى MP4 فعلي بـ ffmpeg (" + result.size + " بايت)");
  fs.rmSync(dir, { recursive: true, force: true });
}

ffmpegExport().then(() => {
  console.log("\n" + passed + " اختبار مونتاج ناجح");
}).catch((error) => {
  console.error(error);
  process.exit(1);
});
