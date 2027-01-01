/* تصدير المونتاج داخل التطبيق: الواجهة ترسم المشروع على Canvas وتسجّله،
 * وهنا نحوّل التسجيل (WebM/MP4 من MediaRecorder) إلى MP4 H.264/AAC فعلي
 * بـ ffmpeg. مفيش تنفيذ لملفات المستخدم ولا مسارات من الواجهة: الملفات
 * بتتكتب بأسماء مولّدة داخل مجلد بيانات التطبيق بس. */
"use strict";
const { spawn } = require("node:child_process");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const MAX_EXPORT_BYTES = 900 * 1024 * 1024;

function safeName(name) {
  const base = String(name || "montage").replace(/\.[^.]+$/, "")
    .replace(/[^\p{L}\p{N}_-]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  return base || "montage";
}

function buildConvertArgs(inputPath, outputPath, meta) {
  const info = meta && typeof meta === "object" ? meta : {};
  const width = Math.max(144, Math.min(3840, Math.round(Number(info.width) || 1080)));
  const height = Math.max(144, Math.min(3840, Math.round(Number(info.height) || 1920)));
  const fps = Math.max(12, Math.min(60, Math.round(Number(info.fps) || 30)));
  const even = (n) => (n % 2 ? n - 1 : n);
  return [
    "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
    "-i", inputPath,
    "-map", "0:v:0", "-map", "0:a?",
    "-vf", "scale=" + even(width) + ":" + even(height) +
      ":force_original_aspect_ratio=decrease,pad=" + even(width) + ":" + even(height) +
      ":(ow-iw)/2:(oh-ih)/2,setsar=1,fps=" + fps + ",format=yuv420p",
    "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high",
    "-crf", "20", "-maxrate", "12000k", "-bufsize", "24000k",
    "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
    "-movflags", "+faststart",
    outputPath,
  ];
}

class MontageExportSession {
  constructor(options) {
    const opts = options || {};
    this.ffmpegPath = opts.ffmpegPath;
    this.directory = opts.directory;
    this.meta = opts.meta || {};
    this.id = crypto.randomBytes(8).toString("hex");
    this.bytes = 0;
    this.stream = null;
    this.inputPath = "";
    this.outputPath = "";
    this.failed = "";
  }

  start() {
    if (!this.ffmpegPath) {
      return { ok: false, code: "ffmpeg-missing",
        message: "ffmpeg مش موجود، فمش قادر أحوّل التصدير لـ MP4. ثبّته من زر البث أو حطه في PATH." };
    }
    try {
      fs.mkdirSync(this.directory, { recursive: true });
      const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
      const stem = safeName(this.meta.name) + "-" + stamp + "-" + this.id;
      const ext = /mp4/i.test(String(this.meta.mime || "")) ? ".mp4" : ".webm";
      this.inputPath = path.join(this.directory, stem + ".input" + ext);
      this.outputPath = path.join(this.directory, stem + ".mp4");
      this.stream = fs.createWriteStream(this.inputPath);
      this.stream.on("error", (error) => { this.failed = error.message; });
      return { ok: true, id: this.id };
    } catch (error) {
      return { ok: false, code: "io", message: "مش قادر أجهّز ملف التصدير: " + error.message };
    }
  }

  write(chunk) {
    if (!this.stream) return { ok: false, message: "جلسة التصدير مش شغالة." };
    const buffer = Buffer.isBuffer(chunk) ? chunk
      : chunk instanceof ArrayBuffer ? Buffer.from(chunk)
      : ArrayBuffer.isView(chunk) ? Buffer.from(chunk.buffer, chunk.byteOffset, chunk.byteLength)
      : null;
    if (!buffer) return { ok: false, message: "قطعة تصدير غير صالحة." };
    this.bytes += buffer.length;
    if (this.bytes > MAX_EXPORT_BYTES) {
      this.failed = "التصدير أكبر من الحد الآمن (900 ميجا). قصّر المشروع أو قلّل الجودة.";
      this.stream.destroy();
      return { ok: false, code: "too-large", message: this.failed };
    }
    return new Promise((resolve) => {
      const done = () => resolve(this.failed
        ? { ok: false, message: this.failed }
        : { ok: true, bytes: this.bytes });
      if (this.stream.write(buffer)) done();
      else this.stream.once("drain", done);
    });
  }

  async finish() {
    if (!this.stream) return { ok: false, message: "جلسة التصدير مش شغالة." };
    const stream = this.stream;
    this.stream = null;
    await new Promise((resolve) => stream.end(resolve));
    if (this.failed) return { ok: false, message: this.failed };
    if (!this.bytes) return { ok: false, message: "مفيش بيانات وصلت للتصدير — جرّب تاني." };
    const args = buildConvertArgs(this.inputPath, this.outputPath, this.meta);
    const result = await new Promise((resolve) => {
      let stderr = "";
      const child = spawn(this.ffmpegPath, args, { windowsHide: true });
      const timer = setTimeout(() => { try { child.kill("SIGKILL"); } catch {} }, 30 * 60 * 1000);
      child.stderr.on("data", (d) => { stderr = (stderr + d).slice(-4000); });
      child.on("error", (error) => { clearTimeout(timer); resolve({ ok: false, message: error.message }); });
      child.on("close", (code) => {
        clearTimeout(timer);
        resolve(code === 0 ? { ok: true } : { ok: false, message: stderr.trim().split("\n").slice(-3).join(" ") || ("ffmpeg خرج بكود " + code) });
      });
    });
    try { fs.unlinkSync(this.inputPath); } catch {}
    if (!result.ok) return { ok: false, code: "ffmpeg", message: "تحويل MP4 فشل: " + result.message };
    let size = 0;
    try { size = fs.statSync(this.outputPath).size; } catch {}
    if (!size) return { ok: false, message: "ffmpeg ما طلّعش ملف MP4." };
    /* نرجّع المحتوى للواجهة عشان تستورده للاستوديو وتنزّله، بسقف واضح. */
    let dataUrl = "";
    if (size <= 220 * 1024 * 1024) {
      dataUrl = "data:video/mp4;base64," + fs.readFileSync(this.outputPath).toString("base64");
    }
    return { ok: true, path: this.outputPath, name: path.basename(this.outputPath),
      size, dataUrl,
      message: "اتصدّر MP4 فعليًا (" + (size / (1024 * 1024)).toFixed(1) + " ميجا)." +
        (dataUrl ? "" : " الملف كبير، فمحفوظ على الجهاز بس من غير استيراد تلقائي للاستوديو.") };
  }

  abort() {
    if (this.stream) { try { this.stream.destroy(); } catch {} this.stream = null; }
    for (const file of [this.inputPath, this.outputPath]) {
      if (file) { try { fs.unlinkSync(file); } catch {} }
    }
    return { ok: true };
  }
}

module.exports = { MAX_EXPORT_BYTES, safeName, buildConvertArgs, MontageExportSession };
