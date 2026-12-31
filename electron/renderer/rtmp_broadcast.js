/* v0.1.54 — مساعد البث الخارجي في الواجهة (window.SCRtmp).
 * بياخد ستريم البرنامج (كاميرا/شاشة/كانفس المشهد + صوت الميكسر)،
 * يسجّله MediaRecorder (WebM) ويبعت القطع للعملية الرئيسية، وهي
 * اللي معاها ffmpeg والمفاتيح — المفاتيح مش بتوصل هنا أبدًا.
 * الضغط العكسي: كل قطعة بتستنى تأكيد الكتابة؛ لو اتكدّست بنوقف
 * التسجيل مؤقتًا بدل ما الذاكرة تتملي أو الستريم يبوظ. */
(function () {
  "use strict";
  var api = window.api || {};
  var current = null; // { recorder, chain, pendingBytes, onStatus, stopped }

  function pickMimeType() {
    if (typeof MediaRecorder === "undefined") return "";
    var candidates = [
      "video/webm;codecs=vp9,opus",
      "video/webm;codecs=vp8,opus",
      "video/webm",
      "video/mp4",
    ];
    for (var i = 0; i < candidates.length; i++) {
      try {
        if (MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
      } catch (e) { /* جرّب اللي بعده */ }
    }
    return "";
  }

  /* لو مفيش تراك صوت (كاميرا صامتة/كانفس) بنضيف صمت، لأن منصات
   * RTMP بتتوقع صوت AAC دايمًا وffmpeg بيحوّل الصمت عادي. */
  function ensureAudioTrack(stream) {
    if (stream.getAudioTracks().length) return { stream: stream, silentCtx: null };
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      var ctx = new Ctx();
      var dest = ctx.createMediaStreamDestination();
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      gain.gain.value = 0;
      osc.connect(gain); gain.connect(dest); osc.start();
      var mixed = new MediaStream(
        stream.getVideoTracks().concat(dest.stream.getAudioTracks()));
      return { stream: mixed, silentCtx: ctx };
    } catch (e) {
      return { stream: stream, silentCtx: null };
    }
  }

  function liveVideoTrack(stream) {
    if (!stream) return null;
    var tracks = stream.getVideoTracks().filter(function (t) {
      return t.readyState === "live" && t.enabled !== false;
    });
    return tracks[0] || null;
  }

  function isLive() { return Boolean(current && !current.stopped); }

  /* start(stream, { sourceLabel, onStatus }) → نتيجة البدء من الرئيسية.
   * onStatus(state) بيستقبل حالة عربية جاهزة للعرض (من غير مفاتيح). */
  async function start(stream, options) {
    var opts = options || {};
    var onStatus = typeof opts.onStatus === "function" ? opts.onStatus : function () {};
    if (isLive()) return { ok: false, message: "فيه بث خارجي شغال بالفعل — وقّفه الأول." };
    if (!api.rtmpStart || !api.rtmpChunk) {
      return { ok: false, message: "البث الخارجي محتاج نسخة التطبيق المكتبية (Electron) عشان ffmpeg يشتغل." };
    }
    var video = liveVideoTrack(stream);
    if (!video) {
      return { ok: false, code: "no-source",
        message: "مفيش مصدر صورة شغال للبث — شغّل الكاميرا أو شارك الشاشة/اللعبة أو افتح ملف ميديا الأول، وبعدين ابدأ البث." };
    }
    if (typeof MediaRecorder === "undefined") {
      return { ok: false, message: "التسجيل (MediaRecorder) غير مدعوم في البيئة دي — البث الخارجي مش هيبدأ." };
    }
    var settings = {};
    try { settings = video.getSettings() || {}; } catch (e) { /* تجاهل */ }
    var prepared = ensureAudioTrack(stream);
    var meta = {
      sourceLabel: String(opts.sourceLabel || "برنامج البث"),
      width: settings.width || opts.width || 1280,
      height: settings.height || opts.height || 720,
      hasAudio: prepared.stream.getAudioTracks().length > 0,
    };
    onStatus({ state: "starting", message: "بنجهّز البث الخارجي وبنتأكد من المنصات المفعّلة ومفاتيحها…" });
    var started;
    try {
      started = await api.rtmpStart(meta);
    } catch (e) {
      if (prepared.silentCtx) prepared.silentCtx.close().catch(function () {});
      return { ok: false, message: "مقدرناش نبدأ البث الخارجي: " + e.message };
    }
    if (!started || !started.ok) {
      if (prepared.silentCtx) prepared.silentCtx.close().catch(function () {});
      onStatus({ state: "error", code: started && started.code,
        canInstallFfmpeg: Boolean(started && started.canInstallFfmpeg),
        message: (started && started.message) || "البث الخارجي ما بدأش." });
      return started || { ok: false, message: "البث الخارجي ما بدأش." };
    }

    var mimeType = pickMimeType();
    var recorder;
    try {
      recorder = new MediaRecorder(prepared.stream, mimeType ? {
        mimeType: mimeType,
        videoBitsPerSecond: 4500000,
        audioBitsPerSecond: 160000,
      } : { videoBitsPerSecond: 4500000, audioBitsPerSecond: 160000 });
    } catch (e) {
      await api.rtmpStop().catch(function () {});
      if (prepared.silentCtx) prepared.silentCtx.close().catch(function () {});
      return { ok: false, message: "مقدرناش نبدأ ترميز المصدر: " + e.message };
    }

    var session = {
      recorder: recorder,
      silentCtx: prepared.silentCtx,
      onStatus: onStatus,
      chain: Promise.resolve(),
      pendingBytes: 0,
      stopped: false,
      failed: false,
    };
    current = session;

    recorder.ondataavailable = function (ev) {
      if (!ev.data || !ev.data.size || session.stopped) return;
      session.pendingBytes += ev.data.size;
      if (session.pendingBytes > 8 * 1024 * 1024 &&
          recorder.state === "recording" && recorder.pause) {
        try { recorder.pause(); } catch (e) { /* تجاهل */ }
      }
      session.chain = session.chain.then(async function () {
        try {
          var buffer = await ev.data.arrayBuffer();
          var result = await api.rtmpChunk(buffer);
          if (result && !result.ok && !session.failed) {
            session.failed = true;
            onStatus({ state: "error", code: result.code,
              message: result.message || "البث الخارجي وقف." });
            stop().catch(function () {});
          }
        } catch (e) {
          if (!session.failed) {
            session.failed = true;
            onStatus({ state: "error", message: "قطع الاتصال بمحرك البث: " + e.message });
          }
        } finally {
          session.pendingBytes -= ev.data.size;
          if (session.pendingBytes < 2 * 1024 * 1024 &&
              recorder.state === "paused" && recorder.resume && !session.stopped) {
            try { recorder.resume(); } catch (e) { /* تجاهل */ }
          }
        }
      });
    };
    recorder.onerror = function (ev) {
      onStatus({ state: "error",
        message: "ترميز المصدر وقف: " + ((ev && ev.error && ev.error.message) || "خطأ غير معروف") });
      stop().catch(function () {});
    };
    recorder.start(250);
    onStatus({ state: "starting",
      message: started.message || "بنوصّل بمنصات البث…" });
    return started;
  }

  async function stop() {
    var session = current;
    if (!session) {
      if (api.rtmpStop) return api.rtmpStop();
      return { ok: true, state: "stopped" };
    }
    session.stopped = true;
    current = null;
    try {
      if (session.recorder.state !== "inactive") {
        await new Promise(function (resolve) {
          session.recorder.onstop = resolve;
          try { session.recorder.stop(); } catch (e) { resolve(); }
          setTimeout(resolve, 2000);
        });
      }
    } catch (e) { /* كمّل الإيقاف */ }
    await session.chain.catch(function () {});
    if (session.silentCtx) session.silentCtx.close().catch(function () {});
    var result = api.rtmpStop ? await api.rtmpStop() : { ok: true, state: "stopped" };
    session.onStatus({ state: "stopped",
      message: (result && result.message) || "البث الخارجي وقف." });
    return result;
  }

  /* حالة ffmpeg + زر تنزيل صريح لو ناقص. بيرجع عنصر جاهز للتركيب. */
  function ffmpegStatusElement(onStatus) {
    var box = document.createElement("div");
    box.className = "sc-rtmp-ffmpeg";
    box.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px;font-size:13px";
    var label = document.createElement("span");
    label.textContent = "محرك البث الخارجي ffmpeg: بنتحقق…";
    box.appendChild(label);
    var refresh = async function () {
      if (!api.rtmpStatus) {
        label.textContent = "محرك البث الخارجي ffmpeg: محتاج نسخة التطبيق المكتبية.";
        return;
      }
      try {
        var status = await api.rtmpStatus();
        var ff = status && status.ffmpeg;
        if (ff && ff.found) {
          label.textContent = "محرك البث الخارجي ffmpeg: جاهز" +
            (ff.version ? " (إصدار " + ff.version + ")" : "") +
            (ff.source === "userData" ? " — منزّل جوه بيانات التطبيق" :
             ff.source === "system" ? " — من نظام التشغيل" : " — مجمّع مع التطبيق");
        } else {
          label.textContent = "محرك البث الخارجي ffmpeg: مش موجود — البث الفعلي محتاجه.";
          if (status && status.canInstallFfmpeg) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.textContent = "⬇️ تنزيل ffmpeg (مرة واحدة)";
            btn.addEventListener("click", async function () {
              btn.disabled = true;
              label.textContent = "بننزّل ffmpeg من gyan.dev وبنتأكد من بصمته…";
              try {
                var result = await api.rtmpInstallFfmpeg();
                label.textContent = (result && result.message) || "خلصنا.";
                if (onStatus) onStatus({ state: result && result.ok ? "idle" : "error",
                  message: (result && result.message) || "" });
                btn.remove();
                if (result && result.ok) refresh();
              } catch (e) {
                label.textContent = "تنزيل ffmpeg فشل: " + e.message;
                btn.disabled = false;
              }
            });
            box.appendChild(btn);
          }
        }
      } catch (e) {
        label.textContent = "محرك البث الخارجي ffmpeg: مقدرناش نتحقق (" + e.message + ")";
      }
    };
    refresh();
    box.refresh = refresh;
    return box;
  }

  /* أحداث الحالة من العملية الرئيسية (بدء/حي/خطأ/إيقاف + إحصائيات) */
  var listeners = [];
  if (api.onRtmpState) {
    api.onRtmpState(function (state) {
      listeners.slice().forEach(function (fn) {
        try { fn(state); } catch (e) { /* تجاهل */ }
      });
      if (current && state && (state.state === "error" || state.state === "stopped")) {
        var session = current;
        if (state.state === "error" && !session.failed) {
          session.failed = true;
          stop().catch(function () {});
        }
      }
    });
  }
  function onState(fn) {
    listeners.push(fn);
    return function () {
      listeners = listeners.filter(function (x) { return x !== fn; });
    };
  }

  window.SCRtmp = {
    start: start,
    stop: stop,
    isLive: isLive,
    onState: onState,
    ffmpegStatusElement: ffmpegStatusElement,
  };
})();
