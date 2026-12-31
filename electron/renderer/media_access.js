/* وصول موحّد للكاميرا والمايك والشاشة/اللعبة.
   الإصلاح: جهاز محفوظ قديم أو صوت شاشة غير متاح كان يفشل العملية كلها
   من غير بديل، ورسالة الخطأ كانت إنجليزية/غامضة. هنا بدائل متدرجة
   ورسائل عربية عملية، وكل مصدر مستقل عن التاني. */
(function () {
  "use strict";
  function devices() {
    if (!navigator.mediaDevices) throw new Error("mediaDevices unavailable");
    return navigator.mediaDevices;
  }
  function explain(err, kind) {
    var name = (err && err.name) || "";
    var label = kind === "mic" ? "المايك" : kind === "screen" ? "مشاركة الشاشة/اللعبة" : "الكاميرا";
    if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError")
      return label + " مرفوض بالإذن. افتح إعدادات ويندوز ← الخصوصية والأمان ← " +
        (kind === "mic" ? "الميكروفون" : "الكاميرا") +
        " وفعّل السماح لتطبيقات سطح المكتب، وبعدين اقفل التطبيق وافتحه ودوس تاني. (" + name + ")";
    if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError")
      return "مش لاقي " + label + " متاح. وصّله/شغّل اللعبة أو النافذة الأول، ودوس «تحديث الأجهزة» واختار جهاز موجود. (" + name + ")";
    if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError")
      return label + " مشغول أو ويندوز مش قادر يفتحه دلوقتي. اقفل Zoom/Teams/المتصفح أو أي برنامج مستخدمه، وجرّب تاني. (" + name + ")";
    if (name === "TypeError")
      return label + " غير مدعوم في البيئة دي. شغّل نسخة سطح المكتب المثبتة وحدّثها لآخر نسخة. (" + name + ")";
    return label + " ما اشتغلش: " + ((err && err.message) || name || "خطأ غير معروف") +
      " — جرّب «تحديث الأجهزة»، واقفل أي برنامج تاني مستخدمه، واتأكد من إذن ويندوز.";
  }
  async function firstWorking(attempts) {
    var last = null;
    for (var i = 0; i < attempts.length; i++) {
      try { return await attempts[i](); } catch (e) { last = e; }
    }
    throw last || new Error("media unavailable");
  }
  function getCamera(deviceId) {
    var md = devices();
    var attempts = [];
    if (deviceId) attempts.push(function () {
      return md.getUserMedia({ video: { deviceId: { exact: deviceId } }, audio: false });
    });
    if (deviceId) attempts.push(function () {
      return md.getUserMedia({ video: { deviceId: { ideal: deviceId } }, audio: false });
    });
    attempts.push(function () { return md.getUserMedia({ video: true, audio: false }); });
    return firstWorking(attempts);
  }
  function getMic(deviceId) {
    var md = devices();
    var proc = { noiseSuppression: true, echoCancellation: true, autoGainControl: true };
    var attempts = [];
    if (deviceId) attempts.push(function () {
      return md.getUserMedia({ audio: Object.assign({ deviceId: { exact: deviceId } }, proc), video: false });
    });
    if (deviceId) attempts.push(function () {
      return md.getUserMedia({ audio: Object.assign({ deviceId: { ideal: deviceId } }, proc), video: false });
    });
    attempts.push(function () { return md.getUserMedia({ audio: proc, video: false }); });
    attempts.push(function () { return md.getUserMedia({ audio: true, video: false }); });
    return firstWorking(attempts);
  }
  async function getDisplay(api, sourceId) {
    var md = devices();
    if (!md.getDisplayMedia) throw new Error("getDisplayMedia unavailable");
    if (api && api.captureSelect) await api.captureSelect(sourceId || "");
    try {
      return await md.getDisplayMedia({ video: true, audio: true });
    } catch (e) {
      /* إلغاء المستخدم/رفض الإذن: ما نعيدش فتح المنتقي. غير كده صوت
         النظام ممكن يكون سبب الفشل، فنجرّب صورة بس بدل خسارة الشاشة. */
      if (e && (e.name === "NotAllowedError" || e.name === "AbortError")) throw e;
      return md.getDisplayMedia({ video: true, audio: false });
    }
  }
  async function listDevices() {
    var md = devices();
    if (!md.enumerateDevices) return { cameras: [], mics: [], speakers: [] };
    var all = await md.enumerateDevices();
    return {
      cameras: all.filter(function (d) { return d.kind === "videoinput"; }),
      mics: all.filter(function (d) { return d.kind === "audioinput"; }),
      speakers: all.filter(function (d) { return d.kind === "audiooutput"; })
    };
  }
  function stop(stream) {
    if (stream && stream.getTracks) stream.getTracks().forEach(function (t) { try { t.stop(); } catch (e) {} });
  }
  window.SCMedia = { explain: explain, getCamera: getCamera, getMic: getMic,
    getDisplay: getDisplay, listDevices: listDevices, stop: stop };
})();
