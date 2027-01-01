/* محرر مونتاج كامل داخل Social Counter — من غير CapCut أو أي برنامج خارجي.
 * تايم لاين بتراكات (فيديو/صور، نص وملصقات، ترجمة، موسيقى، تعليق صوتي)،
 * قص وتقسيم وانتقالات وفلاتر ومؤثرات وخطوط وقوالب وبلجينات وأدوات،
 * ومعاينة Canvas حية وتصدير MP4 فعلي (تسجيل المشروع ثم تحويله بـ ffmpeg
 * في العملية الرئيسية). CapCut/Canva موجودين كبلجينات خارجية اختيارية بس،
 * والمونتاج نفسه بيتم هنا. الميكسر والقائمة ما اتلمسوش. */
(function () {
  "use strict";
  const api = (typeof window !== "undefined" && window.api) || {};

  /* ---------------- كتالوجات: خطوط / مؤثرات / انتقالات / ملصقات ---------------- */
  const FONTS = [
    { id: "almarai", name: "المراعي — عربي واضح", family: "Almarai, Tahoma, sans-serif", cat: "عربي", bundled: true },
    { id: "cairo", name: "القاهرة — عربي عصري", family: "Cairo, Almarai, sans-serif", cat: "عربي", bundled: true },
    { id: "tahoma", name: "Tahoma — نظامي", family: "Tahoma, Arial, sans-serif", cat: "عربي" },
    { id: "arial", name: "Arial — نظيف", family: "Arial, Tahoma, sans-serif", cat: "عام" },
    { id: "segoe", name: "Segoe UI — ويندوز", family: "'Segoe UI', Tahoma, sans-serif", cat: "عام" },
    { id: "georgia", name: "Georgia — كلاسيكي", family: "Georgia, 'Times New Roman', serif", cat: "كلاسيكي" },
    { id: "times", name: "Times — صحفي", family: "'Times New Roman', Georgia, serif", cat: "كلاسيكي" },
    { id: "verdana", name: "Verdana — عريض", family: "Verdana, Geneva, sans-serif", cat: "عام" },
    { id: "trebuchet", name: "Trebuchet — ودود", family: "'Trebuchet MS', Verdana, sans-serif", cat: "عام" },
    { id: "impact", name: "Impact — عناوين صاخبة", family: "Impact, 'Arial Black', sans-serif", cat: "عناوين" },
    { id: "arialblack", name: "Arial Black — عنوان تقيل", family: "'Arial Black', Arial, sans-serif", cat: "عناوين" },
    { id: "comic", name: "Comic Sans — أطفال", family: "'Comic Sans MS', 'Comic Neue', cursive", cat: "أطفال" },
    { id: "courier", name: "Courier — آلة كاتبة", family: "'Courier New', monospace", cat: "كلاسيكي" },
    { id: "consolas", name: "Consolas — تقني", family: "Consolas, 'Courier New', monospace", cat: "تقني" },
  ];
  const FILTERS = [
    { id: "none", name: "طبيعي", css: "none", cat: "أساسي" },
    { id: "vivid", name: "ألوان حية", css: "saturate(1.45) contrast(1.12)", cat: "أساسي" },
    { id: "warm", name: "دافئ", css: "sepia(.28) saturate(1.25) hue-rotate(-8deg)", cat: "أساسي" },
    { id: "cool", name: "بارد", css: "saturate(1.1) hue-rotate(12deg) brightness(1.03)", cat: "أساسي" },
    { id: "bw", name: "أبيض وأسود", css: "grayscale(1) contrast(1.15)", cat: "سينمائي" },
    { id: "sepia", name: "سيبيا قديم", css: "sepia(.75) contrast(1.05) brightness(.96)", cat: "سينمائي" },
    { id: "cinema", name: "سينمائي", css: "contrast(1.22) saturate(.82) brightness(.94)", cat: "سينمائي" },
    { id: "fade", name: "باهت ناعم", css: "contrast(.88) brightness(1.12) saturate(.75)", cat: "سينمائي" },
    { id: "bright", name: "إضاءة عالية", css: "brightness(1.22) contrast(1.02) saturate(1.08)", cat: "إصلاح" },
    { id: "dark", name: "ليلي", css: "brightness(.78) contrast(1.18) saturate(.9)", cat: "إصلاح" },
    { id: "sharp", name: "حدة ووضوح", css: "contrast(1.28) saturate(1.18)", cat: "إصلاح" },
    { id: "soft", name: "ناعم/ضبابي", css: "blur(1.2px) brightness(1.06) saturate(1.05)", cat: "فني" },
    { id: "hue", name: "تدوير ألوان", css: "hue-rotate(90deg) saturate(1.3)", cat: "فني" },
    { id: "invert", name: "عكس الألوان", css: "invert(1) hue-rotate(180deg)", cat: "فني" },
  ];
  const EFFECTS = [
    { id: "none", name: "من غير مؤثر", cat: "حركة", desc: "الكليب زي ما هو" },
    { id: "kenburns", name: "زووم سينمائي (Ken Burns)", cat: "حركة", desc: "زووم وحركة ناعمة على الصورة" },
    { id: "zoom-in", name: "زووم للداخل", cat: "حركة", desc: "اقتراب تدريجي" },
    { id: "zoom-out", name: "زووم للخارج", cat: "حركة", desc: "ابتعاد تدريجي" },
    { id: "pan", name: "بانوراما", cat: "حركة", desc: "تحريك أفقي ناعم" },
    { id: "shake", name: "اهتزاز", cat: "حركة", desc: "اهتزاز خفيف للطاقة" },
    { id: "vignette", name: "تظليل أطراف", cat: "إضاءة", desc: "تركيز على المنتصف" },
    { id: "lightleak", name: "تسرب ضوء", cat: "إضاءة", desc: "وهج دافئ من الجنب" },
    { id: "grain", name: "حبيبات فيلم", cat: "فني", desc: "ملمس سينمائي قديم" },
    { id: "glitch", name: "جليتش", cat: "فني", desc: "تقطيع رقمي لحظي" },
    { id: "sparkle", name: "بريق ونجوم", cat: "فني", desc: "جسيمات لامعة متحركة" },
    { id: "letterbox", name: "أشرطة سينمائية", cat: "إضاءة", desc: "شريطين سود فوق وتحت" },
    { id: "blurbg", name: "خلفية ضبابية", cat: "إصلاح", desc: "ملء الفراغ بنسخة ضبابية بدل الأسود" },
    { id: "chroma", name: "شاشة خضراء (كروما)", cat: "إصلاح", desc: "إزالة الأخضر تقريبيًا فوق الخلفية" },
    { id: "mirror", name: "مرآة", cat: "فني", desc: "قلب أفقي" },
  ];
  const TRANSITIONS = [
    { id: "none", name: "قطع مباشر" }, { id: "fade", name: "تلاشي" },
    { id: "slide", name: "انزلاق" }, { id: "zoom", name: "زووم" },
    { id: "wipe", name: "مسح" }, { id: "spin", name: "دوران خفيف" },
  ];
  const TEXT_ANIMS = [
    { id: "none", name: "ثابت" }, { id: "fade", name: "ظهور ناعم" },
    { id: "slide-up", name: "صعود" }, { id: "pop", name: "نطّة" },
    { id: "typewriter", name: "آلة كاتبة" }, { id: "bounce", name: "ارتداد" },
    { id: "glow", name: "توهج" },
  ];
  const STICKERS = ["🌱", "🌿", "🍅", "🌻", "⭐", "🔥", "💧", "☀️", "🐟", "🌊", "⚽", "🏆",
    "📚", "✏️", "🎓", "❤️", "👍", "👏", "🎉", "⚠️", "✅", "❌", "➡️", "⬆️", "💡", "🎬", "🎙️", "🛒"];
  const PRESETS = [
    { id: "reel", name: "ريلز/قصة 9:16", width: 1080, height: 1920 },
    { id: "wide", name: "يوتيوب 16:9", width: 1920, height: 1080 },
    { id: "square", name: "مربع 1:1", width: 1080, height: 1080 },
    { id: "portrait", name: "منشور 4:5", width: 1080, height: 1350 },
  ];
  const MONTAGE_TEMPLATES = [
    { id: "hook-reel", name: "ريلز هوك سريع", desc: "عنوان كبير أول 3 ثواني + خطوات + سؤال ختامي",
      preset: "reel", colors: ["#14532d", "#22c55e"], title: "سرّ بسيط هيفرق معاك!", subtitle: "شوف للآخر 👀",
      captions: ["أهلًا بيكم!", "الخطوة الأولى", "الخطوة التانية", "جربها وقولنا رأيك في التعليقات"] },
    { id: "lesson", name: "شرح سريع 30 ثانية", desc: "قاعدة واحدة + مثال + سؤال للطلاب",
      preset: "reel", colors: ["#1e40af", "#facc15"], title: "شرح سريع في 30 ثانية 📚", subtitle: "قاعدة النهاردة",
      captions: ["ركز معايا", "القاعدة ببساطة", "مثال يوضحها", "جاوب في التعليقات"] },
    { id: "news", name: "خبر عاجل", desc: "شريط عاجل + عنوان + مصدر",
      preset: "square", colors: ["#7f1d1d", "#ef4444"], title: "عاجل", subtitle: "تابع التفاصيل والمصدر",
      captions: ["خبر جديد النهاردة", "التفاصيل كاملة", "المصدر في الوصف"] },
    { id: "product", name: "عرض منتج", desc: "منتج + مميزات + سعر ودعوة شراء",
      preset: "portrait", colors: ["#9a3412", "#fdba74"], title: "وصل حديثًا 🛒", subtitle: "متوفر الآن — الكمية محدودة",
      captions: ["منتج جديد وصل", "جودة تستاهل", "اطلبه النهاردة"] },
    { id: "kids", name: "حلقة أطفال", desc: "ألوان مبهجة + شخصية + سؤال",
      preset: "reel", colors: ["#15803d", "#fde047"], title: "برعوم يزرع 🌱", subtitle: "حلقة جديدة للأطفال",
      captions: ["أهلًا يا أصحابي!", "هنزرع مع بعض", "شوفوا النتيجة", "تحبوا نزرع إيه المرة الجاية؟"] },
    { id: "before-after", name: "قبل / بعد", desc: "مقارنة نتيجتين بانتقال مسح",
      preset: "reel", colors: ["#111827", "#f472b6"], title: "قبل ➡️ بعد", subtitle: "الفرق واضح!",
      captions: ["دي البداية", "وبعد الشغل", "إيه رأيكم؟"] },
    { id: "sports", name: "نتيجة مباراة", desc: "نتيجة كبيرة + نجم المباراة",
      preset: "square", colors: ["#065f46", "#34d399"], title: "انتهت المباراة ⚽", subtitle: "النتيجة والتفاصيل",
      captions: ["مباراة قوية", "النتيجة النهائية", "توقعاتك للماتش الجاي؟"] },
    { id: "sea", name: "حالة البحر", desc: "تنبيه صيادين + طقس وموج",
      preset: "square", colors: ["#0c4a6e", "#38bdf8"], title: "حالة البحر النهاردة 🌊", subtitle: "تنبيه للصيادين قبل الخروج",
      captions: ["حالة البحر النهاردة", "خدوا بالكم قبل الخروج", "ربنا يرزق الجميع"] },
  ];
  const PLUGINS = [
    { id: "auto-captions", name: "ترجمة مصاحبة من نص", cat: "أدوات ذكية", status: "داخلي — شغال",
      desc: "يقسّم سكربتك لجمل موقوتة على التايم لاين، وتراجعها بنفسك." },
    { id: "cover", name: "غلاف فاتح من فريم", cat: "أدوات", status: "داخلي — شغال",
      desc: "يلتقط فريم المعاينة الحالي كصورة غلاف واضحة مش سودا." },
    { id: "beat", name: "علامات إيقاع", cat: "أدوات", status: "داخلي — شغال",
      desc: "علامات كل ثانية/نبضة تساعدك تقص على الإيقاع." },
    { id: "loudness", name: "تطبيع مستوى الصوت", cat: "صوت", status: "داخلي — تقريبي",
      desc: "يوازن مستويات الموسيقى والتعليق والفيديو بقيم آمنة." },
    { id: "ducking", name: "خفض الموسيقى تحت الكلام", cat: "صوت", status: "داخلي — شغال",
      desc: "يقلل الموسيقى تلقائيًا وقت التعليق الصوتي في التصدير." },
    { id: "chroma-tool", name: "كروما شاشة خضراء", cat: "مؤثرات", status: "داخلي — تقريبي",
      desc: "إزالة أخضر بسيطة؛ النتيجة حسب إضاءة التصوير." },
    { id: "bg-blur", name: "خلفية ضبابية للمقاسات", cat: "مؤثرات", status: "داخلي — شغال",
      desc: "ملء 9:16 من فيديو عريض من غير قصّ المحتوى." },
    { id: "tts", name: "تعليق صوتي ذكاء اصطناعي", cat: "أدوات ذكية", status: "محتاج مزوّد/مفتاح",
      desc: "التوليد بخدمة صوت خارجية مربوطة؛ التسجيل بالمايك والاستيراد شغالين هنا." },
    { id: "stt", name: "تفريغ كلام تلقائي", cat: "أدوات ذكية", status: "محتاج مزوّد/مفتاح",
      desc: "تفريغ فعلي محتاج خدمة؛ استيراد SRT وكتابة الترجمة شغالين هنا." },
    { id: "canva", name: "Canva — تصميم", cat: "خارجي اختياري", status: "مربوطة عند Muse · يدوي هنا",
      desc: "افتح/صدّر/استورد يدويًا؛ المونتاج نفسه داخل التطبيق." },
    { id: "capcut", name: "CapCut — مونتاج خارجي", cat: "خارجي اختياري", status: "يدوي — مفيش API عام",
      desc: "اختياري بس: افتح وعدّل وصدّر واستورد النتيجة هنا." },
    { id: "runway", name: "Runway / Krea / FLUX — توليد فيديو", cat: "خارجي اختياري", status: "محتاج حساب/رصيد",
      desc: "ولّد مشهد برّه واستورده كليب هنا للمونتاج." },
  ];

  /* ---------------- نموذج المشروع (قابل للاختبار) ---------------- */
  let uidSeq = 1;
  const uid = (p) => (p || "id") + "-" + (uidSeq++) + "-" + Math.random().toString(36).slice(2, 7);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, Number(v) || 0));
  function clipDuration(clip) {
    const raw = Math.max(0.1, (Number(clip.trimEnd) || Number(clip.duration) || 3) -
      (Number(clip.trimStart) || 0));
    return raw / clamp(clip.speed || 1, 0.25, 4);
  }
  function projectDuration(project) {
    return (project.clips || []).reduce((sum, c) => sum + clipDuration(c), 0);
  }
  function clipAt(project, time) {
    let acc = 0;
    const clips = project.clips || [];
    for (let i = 0; i < clips.length; i++) {
      const dur = clipDuration(clips[i]);
      if (time < acc + dur || i === clips.length - 1) {
        return { clip: clips[i], index: i, start: acc, local: clamp(time - acc, 0, dur), duration: dur };
      }
      acc += dur;
    }
    return null;
  }
  function splitClip(project, clipId, atTime) {
    const index = project.clips.findIndex((c) => c.id === clipId);
    if (index < 0) return null;
    const clip = project.clips[index];
    let start = 0;
    for (let i = 0; i < index; i++) start += clipDuration(project.clips[i]);
    const local = atTime - start;
    const dur = clipDuration(clip);
    if (local <= 0.15 || local >= dur - 0.15) return null;
    const speed = clamp(clip.speed || 1, 0.25, 4);
    const cutSource = (Number(clip.trimStart) || 0) + local * speed;
    const first = Object.assign({}, clip, { trimEnd: cutSource });
    const second = Object.assign({}, clip, { id: uid("clip"), trimStart: cutSource,
      transition: "none", name: clip.name + " (2)" });
    project.clips.splice(index, 1, first, second);
    return second;
  }
  function parseSrt(text) {
    const out = [];
    const blocks = String(text || "").replace(/\r/g, "").split(/\n\n+/);
    const toSec = (s) => {
      const m = String(s).trim().match(/(\d+):(\d+):(\d+)[,.](\d+)/);
      return m ? (+m[1]) * 3600 + (+m[2]) * 60 + (+m[3]) + (+m[4]) / 1000 : 0;
    };
    for (const block of blocks) {
      const lines = block.split("\n").filter(Boolean);
      const timeLine = lines.find((l) => l.includes("-->"));
      if (!timeLine) continue;
      const [a, b] = timeLine.split("-->");
      const body = lines.slice(lines.indexOf(timeLine) + 1).join(" ").trim();
      if (body) out.push({ id: uid("cap"), text: body, start: toSec(a),
        duration: Math.max(0.4, toSec(b) - toSec(a)) });
    }
    return out;
  }
  function captionsToSrt(captions) {
    const fmt = (s) => {
      s = Math.max(0, s);
      const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60),
        sec = Math.floor(s % 60), ms = Math.round((s - Math.floor(s)) * 1000);
      const p = (n, l) => String(n).padStart(l || 2, "0");
      return p(h) + ":" + p(m) + ":" + p(sec) + "," + p(ms, 3);
    };
    return (captions || []).map((c, i) =>
      (i + 1) + "\n" + fmt(c.start) + " --> " + fmt(c.start + c.duration) + "\n" + c.text + "\n").join("\n");
  }
  function scriptToCaptions(script, totalDuration) {
    const lines = String(script || "").split(/\n|(?<=[.!؟?])\s+/)
      .map((x) => x.trim()).filter(Boolean);
    if (!lines.length) return [];
    const each = Math.max(1.2, (totalDuration || lines.length * 2.5) / lines.length);
    return lines.map((text, i) => ({ id: uid("cap"), text, start: i * each, duration: each }));
  }
  function pickExportMime(supported) {
    const list = ["video/mp4;codecs=avc1.640028,mp4a.40.2", "video/mp4",
      "video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
    return list.find((m) => { try { return supported(m); } catch { return false; } }) || "";
  }
  const Model = { FONTS, FILTERS, EFFECTS, TRANSITIONS, TEXT_ANIMS, STICKERS, PRESETS,
    MONTAGE_TEMPLATES, PLUGINS, clipDuration, projectDuration, clipAt, splitClip,
    parseSrt, captionsToSrt, scriptToCaptions, pickExportMime, uid };
  if (typeof module !== "undefined" && module.exports) module.exports = Model;
  if (typeof window === "undefined") return;
  window.SCMontageModel = Model;

  /* ---------------- أدوات واجهة ---------------- */
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  const fmtTime = (s) => {
    s = Math.max(0, Number(s) || 0);
    return Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0") +
      "." + Math.floor((s % 1) * 10);
  };
  function download(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }
  function generatedMusic(name, notes, seconds) {
    /* حلقة موسيقية مولّدة محليًا (WAV) — من غير حقوق ولا ملفات خارجية. */
    const rate = 22050, total = Math.floor(rate * (seconds || 12));
    const data = new Int16Array(total);
    const beat = Math.floor(rate * 0.5);
    for (let i = 0; i < total; i++) {
      const step = Math.floor(i / beat) % notes.length;
      const freq = notes[step];
      const t = i / rate;
      const env = 0.55 + 0.45 * Math.sin(2 * Math.PI * t / (seconds || 12));
      const v = (Math.sin(2 * Math.PI * freq * t) * 0.5 +
        Math.sin(2 * Math.PI * freq * 2 * t) * 0.18 +
        Math.sin(2 * Math.PI * (freq / 2) * t) * 0.3) * env;
      data[i] = clamp(v, -1, 1) * 12000;
    }
    const buffer = new ArrayBuffer(44 + data.length * 2);
    const view = new DataView(buffer);
    const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
    writeStr(0, "RIFF"); view.setUint32(4, 36 + data.length * 2, true); writeStr(8, "WAVEfmt ");
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
    view.setUint16(32, 2, true); view.setUint16(34, 16, true); writeStr(36, "data");
    view.setUint32(40, data.length * 2, true);
    data.forEach((v, i) => view.setInt16(44 + i * 2, v, true));
    let binary = "";
    const bytes = new Uint8Array(buffer);
    for (let i = 0; i < bytes.length; i += 8192) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
    }
    return { name, src: "data:audio/wav;base64," + btoa(binary), duration: seconds || 12 };
  }
  const MUSIC = [
    () => generatedMusic("هادية — بيانو مولّد محليًا", [261.6, 329.6, 392, 329.6, 293.7, 349.2, 440, 349.2]),
    () => generatedMusic("مبهجة — إيقاع خفيف مولّد", [329.6, 392, 493.9, 587.3, 493.9, 392, 440, 523.3]),
    () => generatedMusic("شرقية هادية — مولّدة", [293.7, 311.1, 370, 440, 370, 311.1, 293.7, 261.6]),
    () => generatedMusic("أطفال — مرحة مولّدة", [523.3, 587.3, 659.3, 784, 659.3, 587.3, 523.3, 440]),
  ];

  function demoProject() {
    return {
      name: "مشروعي الأول — ريلز", preset: "reel", bg: "#07130c",
      clips: [
        { id: uid("clip"), kind: "color", name: "مشهد افتتاحي", colors: ["#14532d", "#22c55e"],
          duration: 3, trimStart: 0, trimEnd: 3, speed: 1, volume: 0, transition: "none",
          transitionDur: 0.5, filter: "vivid", effect: "kenburns", fit: "cover", zoom: 1 },
        { id: uid("clip"), kind: "color", name: "مشهد الشرح", colors: ["#1e3a8a", "#38bdf8"],
          duration: 4, trimStart: 0, trimEnd: 4, speed: 1, volume: 0, transition: "fade",
          transitionDur: 0.6, filter: "none", effect: "sparkle", fit: "cover", zoom: 1 },
        { id: uid("clip"), kind: "color", name: "مشهد الختام", colors: ["#7c2d12", "#f59e0b"],
          duration: 3, trimStart: 0, trimEnd: 3, speed: 1, volume: 0, transition: "slide",
          transitionDur: 0.6, filter: "warm", effect: "vignette", fit: "cover", zoom: 1 },
      ],
      overlays: [
        { id: uid("ov"), type: "text", text: "ازرع في الشتا 🌱", start: 0, duration: 3,
          x: 50, y: 24, size: 78, color: "#ffffff", bg: "rgba(0,0,0,.45)", font: "cairo", anim: "pop" },
        { id: uid("ov"), type: "sticker", text: "🌻", start: 3, duration: 4,
          x: 84, y: 18, size: 72, color: "#ffffff", bg: "", font: "almarai", anim: "bounce" },
        { id: uid("ov"), type: "text", text: "جربها وقولنا رأيك 👇", start: 7, duration: 3,
          x: 50, y: 78, size: 46, color: "#fde047", bg: "rgba(0,0,0,.5)", font: "cairo", anim: "slide-up" },
      ],
      captions: scriptToCaptions("أهلًا بيكم في أوكسجين\nالنهاردة هنزرع خطوة بخطوة\nتابع للآخر وجرب بنفسك", 10),
      audios: [],
      captionStyle: { font: "almarai", size: 48, color: "#ffffff", bg: "rgba(0,0,0,.62)", y: 88 },
      templateCaption: "",
    };
  }

  /* ---------------- المحرر ---------------- */
  function mount(host, ctx) {
    const toast = (ctx && ctx.toast) || (() => {});
    let project = demoProject();
    try {
      const saved = JSON.parse(localStorage.getItem("scMontageProject") || "null");
      if (saved && Array.isArray(saved.clips) && saved.clips.length) project = saved;
    } catch (error) { /* مشروع تجريبي */ }
    let selected = { type: "clip", id: project.clips[0] && project.clips[0].id };
    let playhead = 0, playing = false, lastTick = 0, zoomPx = 46;
    let undoStack = [], redoStack = [];
    let libraryTab = "media";
    const mediaCache = new Map(); /* id -> {el, kind, ready} */
    const audioCtxRef = { ctx: null, dest: null, gains: new Map() };
    let exporting = false, recording = null;
    let previewRate = 1, masterVolume = 0.9;

    host.innerHTML = "";
    const root = el("div", "montage");
    host.appendChild(root);

    /* شريط علوي */
    const top = el("div", "montage-top");
    /* رجوع ورئيسية جوه المونتاج نفسه، واضحين دايمًا مهما نزلت بالسكرول */
    const backBtn = el("button", "montage-nav-btn montage-back", "↩ رجوع");
    backBtn.type = "button"; backBtn.title = "رجوع للشاشة اللي قبلها";
    backBtn.addEventListener("click", () => {
      if (window.SCNavBack) window.SCNavBack();
      else if (window.SCSelectSection) window.SCSelectSection("home");
    });
    const homeBtn = el("button", "montage-nav-btn montage-home", "⌂ الصفحة الرئيسية");
    homeBtn.type = "button"; homeBtn.title = "الرجوع للصفحة الرئيسية والقائمة الرئيسية";
    homeBtn.addEventListener("click", () => {
      if (window.SCNavHome) window.SCNavHome();
      else if (window.SCSelectSection) window.SCSelectSection("home");
    });
    top.append(backBtn, homeBtn);
    top.appendChild(el("strong", "montage-title", "🎬 محرر المونتاج"));
    const nameInput = el("input", "field montage-name"); nameInput.value = project.name;
    nameInput.title = "اسم المشروع";
    const presetSelect = el("select", "field");
    for (const p of PRESETS) { const o = el("option", "", p.name); o.value = p.id; presetSelect.appendChild(o); }
    presetSelect.value = project.preset;
    const undoBtn = el("button", "mini", "↩ تراجع");
    const redoBtn = el("button", "mini", "↪ إعادة");
    const saveBtn = el("button", "mini", "💾 احفظ المشروع");
    const newBtn = el("button", "mini", "مشروع جديد");
    const importBtn = el("button", "mini", "＋ استيراد وسائط");
    const importInput = el("input", ""); importInput.type = "file"; importInput.multiple = true;
    importInput.accept = "video/*,image/*,audio/*"; importInput.hidden = true;
    importBtn.addEventListener("click", () => importInput.click());
    importInput.addEventListener("change", () => { addFiles(importInput.files); importInput.value = ""; });
    const fitBtn = el("button", "mini", "⛶ ملاءمة المعاينة");
    fitBtn.addEventListener("click", () => {
      canvas.classList.toggle("montage-canvas-fit");
      setStatus(canvas.classList.contains("montage-canvas-fit")
        ? "المعاينة بقت ملائمة لعرض منطقة العمل." : "المعاينة رجعت لحجمها العادي.");
    });
    const exportBtn = el("button", "primary montage-export", "⬇ تصدير MP4");
    top.append(nameInput, presetSelect, importBtn, undoBtn, redoBtn, saveBtn, newBtn, fitBtn, exportBtn, importInput);
    root.appendChild(top);
    const status = el("div", "montage-status",
      "مونتاج كامل هنا: استورد فيديو/صور/صوت، قصّ وقسّم ورتّب على التايم لاين، ضيف نص وملصقات وترجمة وموسيقى وتعليق، وصدّر MP4 — من غير أي برنامج خارجي.");
    root.appendChild(status);
    const setStatus = (text, bad) => {
      status.textContent = text;
      status.className = "montage-status" + (bad ? " bad" : "");
    };

    const main = el("div", "montage-main");
    const library = el("div", "montage-library");
    const stageBox = el("div", "montage-stagebox");
    const inspector = el("div", "montage-inspector");
    main.append(library, stageBox, inspector);
    root.appendChild(main);

    /* المعاينة */
    const canvas = document.createElement("canvas");
    canvas.className = "montage-canvas";
    stageBox.appendChild(canvas);
    const transport = el("div", "montage-transport");
    const playBtn = el("button", "primary small", "▶ تشغيل");
    const stopBtn = el("button", "mini", "⏮ البداية");
    const timeLabel = el("span", "montage-time", "0:00.0 / 0:10.0");
    const seek = el("input", "montage-seek"); seek.type = "range"; seek.min = "0"; seek.max = "10"; seek.step = "0.01";
    const splitBtn = el("button", "mini", "✂ قسّم عند المؤشر");
    const coverBtn = el("button", "mini", "🖼 غلاف من الفريم");
    const volumeLabel = el("label", "montage-quick", "🔊 الصوت");
    const volumeInput = el("input", "montage-volume"); volumeInput.type = "range";
    volumeInput.min = "0"; volumeInput.max = "1"; volumeInput.step = "0.05"; volumeInput.value = "0.9";
    volumeInput.title = "مستوى صوت المعاينة";
    volumeInput.addEventListener("input", () => { masterVolume = Number(volumeInput.value) || 0; syncMedia(); });
    volumeLabel.appendChild(volumeInput);
    const rateLabel = el("label", "montage-quick", "السرعة");
    const rateSelect = el("select", "field montage-rate");
    for (const rate of [0.5, 0.75, 1, 1.25, 1.5, 2]) {
      const option = el("option", "", rate + "×"); option.value = String(rate); rateSelect.appendChild(option);
    }
    rateSelect.value = "1"; rateSelect.title = "سرعة تشغيل المعاينة";
    rateSelect.addEventListener("change", () => { previewRate = Number(rateSelect.value) || 1; syncMedia(); });
    rateLabel.appendChild(rateSelect);
    transport.append(playBtn, stopBtn, timeLabel, seek, volumeLabel, rateLabel, splitBtn, coverBtn);
    stageBox.appendChild(transport);
    const exportProgress = el("div", "montage-progress"); exportProgress.hidden = true;
    const exportBar = el("div", "montage-progress-bar");
    exportProgress.appendChild(exportBar);
    stageBox.appendChild(exportProgress);

    /* التايم لاين */
    const timelineBox = el("div", "montage-timelinebox");
    const tlBar = el("div", "montage-tlbar");
    tlBar.appendChild(el("strong", "", "التايم لاين"));
    const zoomOut = el("button", "mini", "−");
    const zoomIn = el("button", "mini", "＋");
    const beatBtn = el("button", "mini", "علامات إيقاع");
    tlBar.append(zoomOut, zoomIn, beatBtn,
      el("span", "hint", "اسحب الكليب للترتيب · اسحب الطرف للقصّ · دوس على المسطرة للتنقل"));
    timelineBox.appendChild(tlBar);
    const timeline = el("div", "montage-timeline");
    timelineBox.appendChild(timeline);
    root.appendChild(timelineBox);

    function snapshot() {
      undoStack.push(JSON.stringify(project));
      if (undoStack.length > 60) undoStack.shift();
      redoStack = [];
    }
    function restore(json) {
      project = JSON.parse(json);
      nameInput.value = project.name; presetSelect.value = project.preset;
      playhead = clamp(playhead, 0, projectDuration(project));
      refreshAll();
    }
    undoBtn.addEventListener("click", () => {
      if (!undoStack.length) return;
      redoStack.push(JSON.stringify(project));
      restore(undoStack.pop());
    });
    redoBtn.addEventListener("click", () => {
      if (!redoStack.length) return;
      undoStack.push(JSON.stringify(project));
      restore(redoStack.pop());
    });
    nameInput.addEventListener("change", () => { project.name = nameInput.value.trim() || "مونتاج"; });
    presetSelect.addEventListener("change", () => {
      snapshot(); project.preset = presetSelect.value; refreshAll();
    });
    saveBtn.addEventListener("click", () => {
      project.name = nameInput.value.trim() || project.name;
      try {
        localStorage.setItem("scMontageProject", JSON.stringify(project));
        setStatus("المشروع اتحفظ على جهازك — هيفتح زي ما هو المرة الجاية.");
      } catch (error) {
        setStatus("الحفظ المحلي مليان (الوسائط كبيرة) — المشروع لسه مفتوح، صدّره MP4 أو احفظ نسخة JSON من الأدوات.", true);
      }
    });
    newBtn.addEventListener("click", () => {
      if (!confirm("مشروع جديد؟ المشروع الحالي هيتستبدل (احفظه الأول لو محتاجه).")) return;
      snapshot();
      project = { name: "مشروع جديد", preset: "reel", bg: "#05081c", clips: [],
        overlays: [], captions: [], audios: [],
        captionStyle: { font: "almarai", size: 48, color: "#ffffff", bg: "rgba(0,0,0,.62)", y: 88 },
        templateCaption: "" };
      nameInput.value = project.name; playhead = 0; selected = { type: "", id: "" };
      refreshAll();
    });

    /* ---------- تحميل الوسائط ---------- */
    async function assetUrl(item) {
      if (item.src) return item.src;
      if (item.studioPath && api.sidecarCall) {
        const file = await api.sidecarCall("/files/read?path=" + encodeURIComponent(item.studioPath), "GET");
        if (file.ok) { item.src = file.dataUrl; return item.src; }
        throw new Error(file.message || "مش قادر أقرا الملف من الاستوديو");
      }
      return "";
    }
    function mediaElement(item) {
      if (mediaCache.has(item.id)) return mediaCache.get(item.id);
      const entry = { el: null, ready: false };
      mediaCache.set(item.id, entry);
      assetUrl(item).then((url) => {
        if (!url) return;
        if (item.kind === "image") {
          const img = new Image();
          img.onload = () => { entry.ready = true; draw(); };
          img.src = url; entry.el = img;
        } else if (item.kind === "video" || item.kind === "music" || item.kind === "voice") {
          const media = document.createElement(item.kind === "video" ? "video" : "audio");
          media.src = url; media.preload = "auto"; media.playsInline = true;
          media.crossOrigin = "anonymous";
          media.addEventListener("loadedmetadata", () => {
            entry.ready = true;
            if (Number.isFinite(media.duration) && media.duration > 0 &&
                (!item.duration || item.duration === 3)) {
              item.duration = media.duration;
              if (!item.trimEnd || item.trimEnd === 3) item.trimEnd = media.duration;
              refreshTimeline(); refreshInspector();
            }
            draw();
          });
          entry.el = media;
        }
      }).catch((error) => setStatus(error.message, true));
      return entry;
    }

    /* ---------- رسم المعاينة ---------- */
    function preset() { return PRESETS.find((p) => p.id === project.preset) || PRESETS[0]; }
    function drawCover(ctx, source, sw, sh, clip, progress, alpha, offsetX) {
      const W = canvas.width, H = canvas.height;
      ctx.save();
      ctx.globalAlpha = alpha === undefined ? 1 : alpha;
      const filter = (FILTERS.find((f) => f.id === clip.filter) || FILTERS[0]).css;
      ctx.filter = filter === "none" ? "none" : filter;
      let scale = clip.fit === "contain"
        ? Math.min(W / sw, H / sh) : Math.max(W / sw, H / sh);
      let zoom = Number(clip.zoom) || 1;
      let panX = 0, panY = 0;
      if (clip.effect === "kenburns") { zoom *= 1 + progress * 0.16; panX = (progress - 0.5) * W * 0.05; }
      if (clip.effect === "zoom-in") zoom *= 1 + progress * 0.28;
      if (clip.effect === "zoom-out") zoom *= 1.28 - progress * 0.28;
      if (clip.effect === "pan") { zoom *= 1.12; panX = (0.5 - progress) * W * 0.12; }
      if (clip.effect === "shake") {
        panX = Math.sin(playhead * 55) * 5; panY = Math.cos(playhead * 47) * 4;
      }
      scale *= zoom;
      const w = sw * scale, h = sh * scale;
      ctx.translate(W / 2 + panX + (offsetX || 0), H / 2 + panY);
      if (clip.rotate) ctx.rotate((Number(clip.rotate) || 0) * Math.PI / 180);
      if (clip.flip || clip.effect === "mirror") ctx.scale(-1, 1);
      if (clip.effect === "chroma") {
        const off = drawCover.off || (drawCover.off = document.createElement("canvas"));
        off.width = Math.max(2, Math.round(w / 2)); off.height = Math.max(2, Math.round(h / 2));
        const octx = off.getContext("2d", { willReadFrequently: true });
        octx.drawImage(source, 0, 0, off.width, off.height);
        try {
          const img = octx.getImageData(0, 0, off.width, off.height);
          const d = img.data;
          for (let i = 0; i < d.length; i += 4) {
            if (d[i + 1] > 90 && d[i + 1] > d[i] * 1.35 && d[i + 1] > d[i + 2] * 1.35) d[i + 3] = 0;
          }
          octx.putImageData(img, 0, 0);
        } catch (error) { /* مصدر محمي — بنرسمه زي ما هو */ }
        ctx.drawImage(off, -w / 2, -h / 2, w, h);
      } else {
        ctx.drawImage(source, -w / 2, -h / 2, w, h);
      }
      ctx.restore();
    }
    function drawClip(ctx, clip, local, alpha, offsetX) {
      const W = canvas.width, H = canvas.height;
      const dur = Math.max(0.1, clipDuration(clip));
      const progress = clamp(local / dur, 0, 1);
      if (clip.kind === "color" || !clip.src && !clip.studioPath) {
        const colors = clip.colors || ["#14532d", "#22c55e"];
        const grad = ctx.createLinearGradient(0, 0, W, H);
        grad.addColorStop(0, colors[0]); grad.addColorStop(1, colors[1] || colors[0]);
        ctx.save(); ctx.globalAlpha = alpha === undefined ? 1 : alpha;
        ctx.fillStyle = grad;
        ctx.fillRect(offsetX || 0, 0, W, H);
        ctx.globalAlpha *= 0.16; ctx.fillStyle = "#ffffff";
        for (let i = 0; i < 5; i++) {
          ctx.beginPath();
          ctx.arc(W * (0.15 + i * 0.18) + Math.sin(playhead + i) * 18,
            H * (0.22 + (i % 3) * 0.24), 70 + i * 22, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
        return;
      }
      const entry = mediaElement(clip);
      const media = entry.el;
      if (!media || !entry.ready) {
        ctx.save(); ctx.fillStyle = "#111a44"; ctx.fillRect(0, 0, W, H);
        ctx.fillStyle = "#eaf0ff"; ctx.font = "bold 42px Almarai, sans-serif";
        ctx.textAlign = "center"; ctx.fillText("بيتحمّل: " + clip.name, W / 2, H / 2, W - 80);
        ctx.restore();
        return;
      }
      const sw = media.videoWidth || media.naturalWidth || W;
      const sh = media.videoHeight || media.naturalHeight || H;
      if (clip.effect === "blurbg" && clip.fit !== "cover") {
        ctx.save(); ctx.filter = "blur(28px) brightness(.75)";
        const s = Math.max(W / sw, H / sh) * 1.15;
        ctx.drawImage(media, (W - sw * s) / 2, (H - sh * s) / 2, sw * s, sh * s);
        ctx.restore();
      }
      drawCover(ctx, media, sw, sh, clip, progress, alpha, offsetX);
    }
    function applyEffectOverlay(ctx, clip) {
      const W = canvas.width, H = canvas.height;
      if (!clip) return;
      if (clip.effect === "vignette" || clip.effect === "letterbox") {
        if (clip.effect === "vignette") {
          const g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35, W / 2, H / 2, Math.max(W, H) * 0.75);
          g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, "rgba(0,0,0,.55)");
          ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
        } else {
          ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H * 0.09); ctx.fillRect(0, H * 0.91, W, H * 0.09);
        }
      }
      if (clip.effect === "lightleak") {
        const g = ctx.createLinearGradient(0, 0, W, 0);
        g.addColorStop(0, "rgba(255,160,60,.38)"); g.addColorStop(0.5, "rgba(255,80,120,.12)");
        g.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      }
      if (clip.effect === "grain") {
        ctx.save(); ctx.globalAlpha = 0.1; ctx.fillStyle = "#fff";
        for (let i = 0; i < 500; i++) ctx.fillRect(Math.random() * W, Math.random() * H, 2, 2);
        ctx.restore();
      }
      if (clip.effect === "sparkle") {
        ctx.save(); ctx.fillStyle = "#fde047";
        for (let i = 0; i < 36; i++) {
          const x = ((i * 173 + playhead * 60) % W), y = ((i * 271 + Math.sin(playhead * 2 + i) * 30) % H + H) % H;
          const r = 2 + (i % 4);
          ctx.globalAlpha = 0.45 + 0.55 * Math.abs(Math.sin(playhead * 3 + i));
          ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
        }
        ctx.restore();
      }
      if (clip.effect === "glitch" && Math.random() < 0.35) {
        for (let i = 0; i < 7; i++) {
          const y = Math.random() * H, h = 8 + Math.random() * 36;
          ctx.drawImage(canvas, 0, y, W, h, (Math.random() - 0.5) * 46, y, W, h);
        }
      }
    }
    function fontOf(id) {
      const custom = (project.customFonts || []).find((f) => f.id === id);
      if (custom) return "'" + custom.family + "', Almarai, sans-serif";
      return (FONTS.find((f) => f.id === id) || FONTS[0]).family;
    }
    function drawTextBox(ctx, item, style) {
      const W = canvas.width, H = canvas.height;
      const local = playhead - item.start;
      const progress = clamp(local / Math.max(0.1, item.duration), 0, 1);
      let alpha = 1, dy = 0, scale = 1, text = item.text;
      if (item.anim === "fade") alpha = clamp(local / 0.4, 0, 1) * clamp((item.duration - local) / 0.4, 0, 1);
      if (item.anim === "slide-up") { dy = (1 - clamp(local / 0.45, 0, 1)) * 60; alpha = clamp(local / 0.45, 0, 1); }
      if (item.anim === "pop") scale = 0.6 + 0.4 * clamp(local / 0.35, 0, 1);
      if (item.anim === "bounce") dy = -Math.abs(Math.sin(progress * Math.PI * 3)) * 22;
      if (item.anim === "typewriter") text = item.text.slice(0, Math.ceil(item.text.length * clamp(local / Math.min(1.6, item.duration), 0, 1)));
      const size = (Number(style.size) || 48) * (W / 1080) * scale;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.direction = "rtl";
      ctx.font = "bold " + size + "px " + fontOf(style.font);
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      const x = W * (Number(item.x === undefined ? 50 : item.x) / 100);
      const y = H * (Number(item.y === undefined ? style.y || 88 : item.y) / 100) + dy;
      const lines = String(text).split("\n");
      const widths = lines.map((l) => ctx.measureText(l).width);
      const boxW = Math.min(W - 40, Math.max(...widths, 10) + size * 0.9);
      const boxH = lines.length * size * 1.35 + size * 0.45;
      if (style.bg) {
        ctx.fillStyle = style.bg;
        const r = Math.min(26, boxH / 3);
        ctx.beginPath();
        ctx.roundRect(x - boxW / 2, y - boxH / 2, boxW, boxH, r);
        ctx.fill();
      }
      if (item.anim === "glow") { ctx.shadowColor = style.color || "#fff"; ctx.shadowBlur = 26; }
      else { ctx.shadowColor = "rgba(0,0,0,.65)"; ctx.shadowBlur = 7; }
      ctx.fillStyle = style.color || "#ffffff";
      lines.forEach((line, i) => {
        ctx.fillText(line, x, y + (i - (lines.length - 1) / 2) * size * 1.35, W - 70);
      });
      ctx.restore();
    }
    function draw() {
      const p = preset();
      if (canvas.width !== p.width || canvas.height !== p.height) {
        canvas.width = p.width; canvas.height = p.height;
      }
      canvas.style.aspectRatio = p.width + " / " + p.height;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = project.bg || "#05081c";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const found = clipAt(project, playhead);
      if (!found) {
        ctx.fillStyle = "#94a1d0"; ctx.direction = "rtl";
        ctx.font = "bold 46px Almarai, sans-serif"; ctx.textAlign = "center";
        ctx.fillText("استورد فيديو أو صورة من مكتبة الوسائط", canvas.width / 2, canvas.height / 2, canvas.width - 80);
      } else {
        const clip = found.clip;
        const transDur = Math.min(Number(clip.transitionDur) || 0.5, found.duration / 2);
        if (found.index > 0 && clip.transition !== "none" && found.local < transDur) {
          const prev = project.clips[found.index - 1];
          const t = found.local / transDur;
          drawClip(ctx, prev, clipDuration(prev), 1, 0);
          if (clip.transition === "fade") drawClip(ctx, clip, found.local, t, 0);
          else if (clip.transition === "slide") drawClip(ctx, clip, found.local, 1, (1 - t) * canvas.width);
          else if (clip.transition === "wipe") {
            ctx.save(); ctx.beginPath(); ctx.rect(0, 0, canvas.width * t, canvas.height); ctx.clip();
            drawClip(ctx, clip, found.local, 1, 0); ctx.restore();
          } else if (clip.transition === "zoom" || clip.transition === "spin") {
            ctx.save();
            ctx.translate(canvas.width / 2, canvas.height / 2);
            const s = 0.75 + t * 0.25;
            ctx.scale(s, s);
            if (clip.transition === "spin") ctx.rotate((1 - t) * 0.12);
            ctx.translate(-canvas.width / 2, -canvas.height / 2);
            drawClip(ctx, clip, found.local, t, 0);
            ctx.restore();
          } else drawClip(ctx, clip, found.local, 1, 0);
        } else {
          drawClip(ctx, clip, found.local, 1, 0);
        }
        applyEffectOverlay(ctx, clip);
      }
      for (const ov of project.overlays || []) {
        if (playhead >= ov.start && playhead <= ov.start + ov.duration) drawTextBox(ctx, ov, ov);
      }
      for (const cap of project.captions || []) {
        if (playhead >= cap.start && playhead <= cap.start + cap.duration) {
          drawTextBox(ctx, Object.assign({ x: 50, anim: "fade" }, cap),
            Object.assign({}, project.captionStyle, cap.style || {}));
        }
      }
      const total = projectDuration(project);
      timeLabel.textContent = fmtTime(playhead) + " / " + fmtTime(total);
      seek.max = String(Math.max(0.1, total));
      if (document.activeElement !== seek) seek.value = String(playhead);
      const playheadEl = timeline.querySelector(".montage-playhead");
      if (playheadEl) playheadEl.style.insetInlineStart = (118 + playhead * zoomPx) + "px";
    }

    /* ---------- مزامنة الصوت والفيديو ---------- */
    function ensureAudioGraph() {
      if (audioCtxRef.ctx) return audioCtxRef;
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        audioCtxRef.ctx = new AC();
        audioCtxRef.dest = audioCtxRef.ctx.createMediaStreamDestination();
      } catch (error) { /* المعاينة من غير خلط */ }
      return audioCtxRef;
    }
    function gainFor(media, volume) {
      const graph = ensureAudioGraph();
      if (!graph.ctx) { media.volume = clamp(volume, 0, 1); return null; }
      if (!audioCtxRef.gains.has(media)) {
        try {
          const source = graph.ctx.createMediaElementSource(media);
          const gain = graph.ctx.createGain();
          source.connect(gain);
          gain.connect(graph.ctx.destination);
          gain.connect(graph.dest);
          audioCtxRef.gains.set(media, gain);
        } catch (error) { media.volume = clamp(volume, 0, 1); return null; }
      }
      const gain = audioCtxRef.gains.get(media);
      gain.gain.value = clamp(volume, 0, 1.5);
      return gain;
    }
    function syncMedia() {
      const found = clipAt(project, playhead);
      for (const clip of project.clips) {
        if (clip.kind !== "video") continue;
        const entry = mediaElement(clip);
        const media = entry.el;
        if (!media) continue;
        const active = found && found.clip.id === clip.id;
        if (active) {
          const sourceTime = (Number(clip.trimStart) || 0) + found.local * clamp(clip.speed || 1, 0.25, 4);
          if (Math.abs(media.currentTime - sourceTime) > 0.35) {
            try { media.currentTime = sourceTime; } catch (error) {}
          }
          media.playbackRate = clamp((clip.speed || 1) * previewRate, 0.1, 8);
          gainFor(media, (clip.muted ? 0 : (clip.volume === undefined ? 0.9 : clip.volume)) * masterVolume);
          if (playing && media.paused) media.play().catch(() => {});
          if (!playing && !media.paused) media.pause();
        } else if (!media.paused) media.pause();
      }
      const voiceActive = (project.audios || []).some((a) => a.kind === "voice" &&
        playhead >= a.start && playhead <= a.start + a.duration);
      for (const audio of project.audios || []) {
        const entry = mediaElement(audio);
        const media = entry.el;
        if (!media) continue;
        const active = playhead >= audio.start && playhead <= audio.start + audio.duration;
        if (active) {
          const local = playhead - audio.start;
          let sourceTime = (Number(audio.trimStart) || 0) + local;
          if (audio.loop && media.duration) sourceTime %= media.duration;
          if (Math.abs(media.currentTime - sourceTime) > 0.4) {
            try { media.currentTime = sourceTime; } catch (error) {}
          }
          let volume = audio.volume === undefined ? 0.5 : audio.volume;
          const fadeIn = Number(audio.fadeIn) || 0, fadeOut = Number(audio.fadeOut) || 0;
          if (fadeIn && local < fadeIn) volume *= local / fadeIn;
          if (fadeOut && audio.duration - local < fadeOut) volume *= Math.max(0, (audio.duration - local) / fadeOut);
          if (audio.kind === "music" && voiceActive && pluginEnabled("ducking")) volume *= 0.32;
          gainFor(media, volume * masterVolume);
          if (playing && media.paused) media.play().catch(() => {});
          if (!playing && !media.paused) media.pause();
        } else if (!media.paused) media.pause();
      }
    }
    function tick(now) {
      if (!playing) return;
      const dt = Math.min(0.1, (now - lastTick) / 1000 || 0);
      lastTick = now;
      playhead += dt * previewRate;
      const total = projectDuration(project);
      if (playhead >= total) {
        playhead = total;
        if (!exporting) setPlaying(false);
      }
      syncMedia(); draw();
      if (playing) requestAnimationFrame(tick);
    }
    function setPlaying(value) {
      playing = value;
      playBtn.textContent = playing ? "⏸ إيقاف مؤقت" : "▶ تشغيل";
      if (playing) {
        if (playhead >= projectDuration(project) - 0.02) playhead = 0;
        ensureAudioGraph();
        if (audioCtxRef.ctx && audioCtxRef.ctx.state === "suspended") audioCtxRef.ctx.resume();
        lastTick = performance.now();
        requestAnimationFrame(tick);
      }
      syncMedia(); draw();
    }
    playBtn.addEventListener("click", () => setPlaying(!playing));
    stopBtn.addEventListener("click", () => { setPlaying(false); playhead = 0; syncMedia(); draw(); });
    seek.addEventListener("input", () => {
      playhead = Number(seek.value) || 0; syncMedia(); draw();
    });
    coverBtn.addEventListener("click", async () => {
      draw();
      canvas.toBlob(async (blob) => {
        if (!blob) return;
        download(blob, (project.name || "montage") + "-cover.png");
        if (window.SCImportFiles) {
          const file = new File([blob], (project.name || "montage") + "-cover.png", { type: "image/png" });
          const result = await window.SCImportFiles([file], { source: "montage-cover" });
          setStatus(result.saved.length
            ? "الغلاف اتحفظ في الاستوديو واتنزّل كمان — غلاف فاتح واضح."
            : "الغلاف اتنزّل على جهازك.");
          if (ctx.refreshStudio) ctx.refreshStudio();
        }
      }, "image/png");
    });

    /* ---------- عمليات التحرير ---------- */
    function selectedItem() {
      const pools = { clip: project.clips, overlay: project.overlays,
        caption: project.captions, audio: project.audios };
      return (pools[selected.type] || []).find((x) => x.id === selected.id) || null;
    }
    function select(type, id) {
      selected = { type, id };
      refreshTimeline(); refreshInspector();
    }
    splitBtn.addEventListener("click", () => {
      snapshot();
      let done = null;
      const found = clipAt(project, playhead);
      if (selected.type === "clip" && found && found.clip.id === selected.id) {
        done = splitClip(project, selected.id, playhead);
      } else if (found) done = splitClip(project, found.clip.id, playhead);
      if (!done) {
        for (const pool of [project.overlays, project.captions, project.audios]) {
          const item = pool.find((x) => playhead > x.start + 0.15 &&
            playhead < x.start + x.duration - 0.15 &&
            (selected.id === x.id || !selected.id));
          if (item) {
            const second = Object.assign({}, item, { id: uid("part"),
              start: playhead, duration: item.start + item.duration - playhead,
              trimStart: (Number(item.trimStart) || 0) + (playhead - item.start) });
            item.duration = playhead - item.start;
            pool.push(second); done = second; break;
          }
        }
      }
      if (done) { setStatus("اتقسّم عند " + fmtTime(playhead) + " ✂"); refreshAll(); }
      else { undoStack.pop(); setStatus("حرّك المؤشر لجوه كليب (مش عند الطرف) عشان تقسّمه.", true); }
    });

    async function addFiles(files, target) {
      const list = Array.from(files || []);
      if (!list.length) return;
      snapshot();
      let savedItems = [];
      if (window.SCImportFiles) {
        setStatus("بيتم استيراد " + list.length + " ملف للاستوديو والمونتاج…");
        const result = await window.SCImportFiles(list, { source: "montage" });
        savedItems = result.saved;
        if (result.errors.length) setStatus("اترفض: " + result.errors.join("؛ "), true);
      }
      for (let i = 0; i < list.length; i++) {
        const file = list[i];
        const saved = savedItems[i];
        const kind = file.type.startsWith("video") ? "video"
          : file.type.startsWith("image") ? "image"
          : file.type.startsWith("audio") ? "audio" : "";
        if (!kind) continue;
        const url = URL.createObjectURL(file);
        if (kind === "audio") {
          const audio = { id: uid("audio"), kind: target === "voice" ? "voice" : "music",
            name: file.name, src: url, studioPath: saved && saved.path,
            start: playhead, duration: 8, trimStart: 0,
            volume: target === "voice" ? 0.95 : 0.35, fadeIn: 0.4, fadeOut: 0.8, loop: false };
          project.audios.push(audio); mediaElement(audio); select("audio", audio.id);
        } else {
          const clip = { id: uid("clip"), kind, name: file.name, src: url,
            studioPath: saved && saved.path, duration: kind === "image" ? 3.5 : 5,
            trimStart: 0, trimEnd: kind === "image" ? 3.5 : 5, speed: 1, volume: 0.9,
            transition: project.clips.length ? "fade" : "none", transitionDur: 0.5,
            filter: "none", effect: kind === "image" ? "kenburns" : "none",
            fit: "cover", zoom: 1 };
          project.clips.push(clip); mediaElement(clip); select("clip", clip.id);
        }
      }
      setStatus("اتضاف للمونتاج — رتّب وقصّ من التايم لاين تحت.");
      refreshAll();
      if (ctx.refreshStudio) ctx.refreshStudio();
    }
    function addStudioItem(item) {
      snapshot();
      if (item.kind === "audio") {
        const audio = { id: uid("audio"), kind: "music", name: item.name,
          studioPath: item.path, start: playhead, duration: 8, trimStart: 0,
          volume: 0.35, fadeIn: 0.4, fadeOut: 0.8, loop: true };
        project.audios.push(audio); mediaElement(audio); select("audio", audio.id);
      } else {
        const clip = { id: uid("clip"), kind: item.kind, name: item.name,
          studioPath: item.path, duration: item.kind === "image" ? 3.5 : 5,
          trimStart: 0, trimEnd: item.kind === "image" ? 3.5 : 5, speed: 1, volume: 0.9,
          transition: project.clips.length ? "fade" : "none", transitionDur: 0.5,
          filter: "none", effect: item.kind === "image" ? "kenburns" : "none", fit: "cover", zoom: 1 };
        project.clips.push(clip); mediaElement(clip); select("clip", clip.id);
      }
      refreshAll();
    }
    function addText(text, type) {
      snapshot();
      const ov = { id: uid("ov"), type: type || "text", text: text || "نص جديد",
        start: playhead, duration: 3, x: 50, y: type === "sticker" ? 30 : 24,
        size: type === "sticker" ? 80 : 56, color: "#ffffff",
        bg: type === "sticker" ? "" : "rgba(0,0,0,.45)", font: "cairo", anim: "pop" };
      project.overlays.push(ov); select("overlay", ov.id); refreshAll();
    }
    function applyTemplate(tpl) {
      snapshot();
      project.preset = tpl.preset || project.preset;
      presetSelect.value = project.preset;
      if (!project.clips.length) {
        project.clips = tpl.captions.map((line, i) => ({
          id: uid("clip"), kind: "color", name: "مشهد " + (i + 1),
          colors: [tpl.colors[0], tpl.colors[1]], duration: 2.8, trimStart: 0, trimEnd: 2.8,
          speed: 1, volume: 0, transition: i ? "fade" : "none", transitionDur: 0.5,
          filter: "none", effect: i % 2 ? "sparkle" : "kenburns", fit: "cover", zoom: 1 }));
      }
      project.overlays = project.overlays.filter((o) => !o.fromTemplate);
      project.overlays.push(
        { id: uid("ov"), type: "text", text: tpl.title, start: 0, duration: 3, x: 50, y: 22,
          size: 62, color: "#ffffff", bg: tpl.colors[0] + "dd", font: "cairo", anim: "pop", fromTemplate: true },
        { id: uid("ov"), type: "text", text: tpl.subtitle, start: 0, duration: 3, x: 50, y: 34,
          size: 38, color: tpl.colors[1], bg: "rgba(0,0,0,.45)", font: "almarai", anim: "fade", fromTemplate: true });
      project.captions = scriptToCaptions(tpl.captions.join("\n"), projectDuration(project));
      project.templateCaption = (tpl.caption || (tpl.title + " — " + tpl.subtitle + "\n" + (tpl.hashtags || "")));
      playhead = 0;
      setStatus("القالب «" + tpl.name + "» اتطبق على المونتاج — عدّل النصوص والكليبات براحتك.");
      refreshAll();
    }
    function pluginEnabled(id) {
      try {
        const state = JSON.parse(localStorage.getItem("scMontagePlugins") || "{}");
        return state[id] !== false;
      } catch (error) { return true; }
    }
    function setPluginEnabled(id, value) {
      let state = {};
      try { state = JSON.parse(localStorage.getItem("scMontagePlugins") || "{}"); } catch (error) {}
      state[id] = value;
      try { localStorage.setItem("scMontagePlugins", JSON.stringify(state)); } catch (error) {}
    }

    /* ---------- المكتبة: وسائط/قوالب/خطوط/مؤثرات/صوت/بلجينات/ترجمة ---------- */
    const LIB_TABS = [
      ["media", "🗂 وسائط"], ["templates", "🧩 قوالب"], ["fonts", "🔤 خطوط"],
      ["effects", "✨ مؤثرات"], ["text", "T نص وملصقات"], ["audio", "🎵 صوت"],
      ["captions", "💬 ترجمة"], ["plugins", "⧉ بلجينات وأدوات"],
    ];
    function renderLibrary() {
      library.innerHTML = "";
      const tabs = el("div", "montage-lib-tabs");
      for (const [id, label] of LIB_TABS) {
        const btn = el("button", "montage-lib-tab" + (libraryTab === id ? " active" : ""), label);
        btn.addEventListener("click", () => { libraryTab = id; renderLibrary(); });
        tabs.appendChild(btn);
      }
      library.appendChild(tabs);
      const body = el("div", "montage-lib-body");
      library.appendChild(body);
      if (libraryTab === "media") renderMediaTab(body);
      else if (libraryTab === "templates") renderTemplatesTab(body);
      else if (libraryTab === "fonts") renderFontsTab(body);
      else if (libraryTab === "effects") renderEffectsTab(body);
      else if (libraryTab === "text") renderTextTab(body);
      else if (libraryTab === "audio") renderAudioTab(body);
      else if (libraryTab === "captions") renderCaptionsTab(body);
      else renderPluginsTab(body);
    }
    function filePicker(accept, label, target) {
      const wrap = el("div", "");
      const input = document.createElement("input");
      input.type = "file"; input.multiple = true; input.accept = accept; input.hidden = true;
      const btn = el("button", "primary small montage-wide", label);
      btn.addEventListener("click", () => input.click());
      input.addEventListener("change", () => { addFiles(input.files, target); input.value = ""; });
      wrap.append(btn, input);
      return wrap;
    }
    async function renderMediaTab(body) {
      body.appendChild(filePicker("video/*,image/*,audio/*", "＋ استورد فيديو/صورة/صوت من الحاسوب"));
      const colorBtn = el("button", "mini montage-wide", "＋ مشهد ملون/خلفية متدرجة");
      colorBtn.addEventListener("click", () => {
        snapshot();
        const palettes = [["#14532d", "#22c55e"], ["#1e3a8a", "#38bdf8"],
          ["#7c2d12", "#f59e0b"], ["#581c87", "#d8b4fe"], ["#0c4a6e", "#2dd4bf"]];
        const clip = { id: uid("clip"), kind: "color", name: "مشهد ملون",
          colors: palettes[project.clips.length % palettes.length], duration: 3,
          trimStart: 0, trimEnd: 3, speed: 1, volume: 0, transition: "fade",
          transitionDur: 0.5, filter: "none", effect: "kenburns", fit: "cover", zoom: 1 };
        project.clips.push(clip); select("clip", clip.id); refreshAll();
      });
      body.appendChild(colorBtn);
      body.appendChild(el("strong", "montage-lib-head", "من مكتبة الاستوديو"));
      const list = el("div", "montage-media-list", "بيتحمّل…");
      body.appendChild(list);
      if (!api.sidecarCall) { list.textContent = "الاستوديو غير متاح هنا."; return; }
      try {
        const data = await api.sidecarCall("/pro-studio", "GET");
        const items = (data.items || []).filter((i) => ["video", "image", "audio"].includes(i.kind));
        list.innerHTML = "";
        if (!items.length) list.appendChild(el("p", "hint", "الاستوديو فاضي — استورد ملفاتك من فوق."));
        for (const item of items.slice(0, 60)) {
          const row = el("div", "montage-media-row");
          row.appendChild(el("span", "", (item.kind === "video" ? "🎞 " : item.kind === "image" ? "🖼 " : "🎵 ") + item.name));
          const add = el("button", "mini", "＋ للتايم لاين");
          add.addEventListener("click", () => addStudioItem(item));
          row.appendChild(add);
          list.appendChild(row);
        }
      } catch (error) { list.textContent = "تعذّر تحميل الاستوديو: " + error.message; }
    }
    async function renderTemplatesTab(body) {
      body.appendChild(el("strong", "montage-lib-head", "قوالب مونتاج جاهزة"));
      const grid = el("div", "montage-card-grid");
      for (const tpl of MONTAGE_TEMPLATES) {
        const card = el("button", "montage-template-card");
        card.style.background = "linear-gradient(135deg," + tpl.colors[0] + "," + tpl.colors[1] + ")";
        card.appendChild(el("strong", "", tpl.name));
        card.appendChild(el("small", "", tpl.desc));
        card.addEventListener("click", () => applyTemplate(tpl));
        grid.appendChild(card);
      }
      body.appendChild(grid);
      body.appendChild(el("strong", "montage-lib-head", "مكتبة قوالب الاستوديو (كل المجالات)"));
      const search = el("input", "field"); search.placeholder = "ابحث في القوالب…";
      body.appendChild(search);
      const list = el("div", "montage-card-grid", "بيتحمّل…");
      body.appendChild(list);
      if (!api.sidecarCall) { list.textContent = ""; return; }
      try {
        const data = await api.sidecarCall("/pro-studio/templates", "GET");
        const drawList = () => {
          list.innerHTML = "";
          const q = search.value.trim();
          const templates = (data.templates || []).filter((t) =>
            !q || (t.name + t.title + t.subtitle).includes(q));
          for (const tpl of templates.slice(0, 51)) {
            const card = el("button", "montage-template-card");
            card.style.background = "linear-gradient(135deg," + tpl.colors.primary + "," + tpl.colors.accent + ")";
            card.appendChild(el("strong", "", (tpl.favorite ? "⭐ " : "") + tpl.name));
            card.appendChild(el("small", "", tpl.title + " — " + tpl.subtitle));
            card.addEventListener("click", () => applyTemplate({
              name: tpl.name, preset: tpl.preset, colors: [tpl.colors.primary, tpl.colors.accent],
              title: tpl.title, subtitle: tpl.subtitle, caption: tpl.caption, hashtags: tpl.hashtags,
              captions: [tpl.title, tpl.subtitle, "تابع للآخر"] }));
            list.appendChild(card);
          }
          if (!templates.length) list.appendChild(el("p", "hint", "مفيش قالب مطابق."));
        };
        search.addEventListener("input", drawList);
        drawList();
      } catch (error) { list.textContent = "تعذّر تحميل القوالب: " + error.message; }
    }
    function renderFontsTab(body) {
      body.appendChild(el("p", "hint",
        "دوس على خط يطبّقه على النص/الترجمة المختارة، أو على كل النصوص لو مفيش اختيار. " +
        "المراعي والقاهرة مضمّنين في التطبيق، والباقي خطوط نظام، وتقدر ترفع خطك."));
      const preview = el("input", "field"); preview.value = "ازرع في الشتا 🌱 شرح سريع 123";
      body.appendChild(preview);
      const applyAll = el("label", "hint");
      const applyAllBox = document.createElement("input"); applyAllBox.type = "checkbox";
      applyAll.append(applyAllBox, document.createTextNode(" طبّق على كل النصوص والترجمة"));
      body.appendChild(applyAll);
      const grid = el("div", "montage-font-grid");
      const allFonts = FONTS.concat(project.customFonts || []);
      for (const font of allFonts) {
        const card = el("button", "montage-font-card");
        const sample = el("span", "montage-font-sample", preview.value);
        sample.style.fontFamily = font.family || ("'" + font.familyName + "', sans-serif");
        card.append(sample, el("small", "", font.name + " · " + font.cat + (font.bundled ? " · مضمّن" : "")));
        card.addEventListener("click", () => {
          snapshot();
          const item = selectedItem();
          if (applyAllBox.checked || !item || (selected.type !== "overlay" && selected.type !== "caption")) {
            project.overlays.forEach((o) => { o.font = font.id; });
            project.captionStyle.font = font.id;
            setStatus("الخط «" + font.name + "» اتطبق على كل النصوص والترجمة.");
          } else if (selected.type === "caption") {
            item.style = Object.assign({}, item.style, { font: font.id });
            setStatus("الخط اتطبق على الترجمة المختارة.");
          } else {
            item.font = font.id;
            setStatus("الخط «" + font.name + "» اتطبق على النص المختار.");
          }
          refreshAll();
        });
        grid.appendChild(card);
      }
      body.appendChild(grid);
      preview.addEventListener("input", () => {
        grid.querySelectorAll(".montage-font-sample").forEach((s) => { s.textContent = preview.value; });
      });
      const fontFile = document.createElement("input");
      fontFile.type = "file"; fontFile.accept = ".ttf,.otf,.woff,.woff2"; fontFile.hidden = true;
      const upload = el("button", "mini montage-wide", "⬆ ارفع خط من جهازك (TTF/OTF/WOFF)");
      upload.addEventListener("click", () => fontFile.click());
      fontFile.addEventListener("change", async () => {
        const file = fontFile.files[0];
        if (!file) return;
        try {
          const familyName = "SCustom-" + Date.now();
          const face = new FontFace(familyName, await file.arrayBuffer());
          await face.load(); document.fonts.add(face);
          project.customFonts = project.customFonts || [];
          project.customFonts.push({ id: uid("font"), name: file.name.replace(/\.[^.]+$/, ""),
            family: "'" + familyName + "', Almarai, sans-serif", familyName, cat: "خطك" });
          setStatus("الخط اترفع وبقى في المكتبة (للجلسة دي؛ احفظ ملفه عندك لإعادة رفعه).");
          renderLibrary();
        } catch (error) { setStatus("مش قادر أقرا الخط: " + error.message, true); }
        fontFile.value = "";
      });
      body.append(upload, fontFile);
    }
    function renderEffectsTab(body) {
      const item = selectedItem();
      body.appendChild(el("p", "hint", item && selected.type === "clip"
        ? "بيتطبق على الكليب المختار: " + item.name
        : "اختار كليب من التايم لاين الأول، وبعدين دوس على المؤثر."));
      const section = (title, items, key, previewCss) => {
        body.appendChild(el("strong", "montage-lib-head", title));
        const grid = el("div", "montage-effect-grid");
        for (const fx of items) {
          const card = el("button", "montage-effect-card" +
            (item && item[key] === fx.id ? " active" : ""));
          const swatch = el("span", "montage-effect-swatch");
          if (previewCss) swatch.style.filter = previewCss(fx);
          card.append(swatch, el("small", "", fx.name));
          if (fx.desc) card.title = fx.desc;
          card.addEventListener("click", () => {
            if (!item || selected.type !== "clip") {
              setStatus("اختار كليب من التايم لاين الأول.", true); return;
            }
            snapshot(); item[key] = fx.id;
            setStatus("اتطبق: " + fx.name + " على " + item.name);
            refreshAll(); renderLibrary();
          });
          grid.appendChild(card);
        }
        body.appendChild(grid);
      };
      section("فلاتر ألوان", FILTERS, "filter", (fx) => fx.css);
      section("مؤثرات وحركة", EFFECTS, "effect", null);
      section("انتقالات (عند بداية الكليب)", TRANSITIONS, "transition", null);
      body.appendChild(el("strong", "montage-lib-head", "حركة النص"));
      const animGrid = el("div", "montage-effect-grid");
      for (const anim of TEXT_ANIMS) {
        const card = el("button", "montage-effect-card", anim.name);
        card.addEventListener("click", () => {
          const target = selectedItem();
          if (!target || selected.type !== "overlay") {
            setStatus("اختار نص/ملصق من التايم لاين الأول.", true); return;
          }
          snapshot(); target.anim = anim.id; refreshAll();
        });
        animGrid.appendChild(card);
      }
      body.appendChild(animGrid);
    }
    function renderTextTab(body) {
      const text = el("input", "field"); text.placeholder = "اكتب النص…"; text.value = "عنوان جديد";
      const add = el("button", "primary small montage-wide", "＋ ضيف نص عند المؤشر");
      add.addEventListener("click", () => addText(text.value.trim() || "نص جديد", "text"));
      body.append(text, add);
      body.appendChild(el("strong", "montage-lib-head", "عناوين جاهزة"));
      const titles = ["شوف للآخر 👀", "سرّ بسيط!", "خطوة بخطوة", "قبل ➡️ بعد",
        "جربها بنفسك", "سؤال النهاردة؟", "وصل حديثًا 🛒", "عاجل", "شرح سريع 📚", "برعوم يزرع 🌱"];
      const grid = el("div", "montage-effect-grid");
      for (const title of titles) {
        const card = el("button", "montage-effect-card", title);
        card.addEventListener("click", () => addText(title, "text"));
        grid.appendChild(card);
      }
      body.appendChild(grid);
      body.appendChild(el("strong", "montage-lib-head", "ملصقات"));
      const stickers = el("div", "montage-sticker-grid");
      for (const sticker of STICKERS) {
        const btn = el("button", "montage-sticker", sticker);
        btn.addEventListener("click", () => addText(sticker, "sticker"));
        stickers.appendChild(btn);
      }
      body.appendChild(stickers);
    }
    function renderAudioTab(body) {
      body.appendChild(el("strong", "montage-lib-head", "موسيقى مولّدة محليًا (من غير حقوق)"));
      MUSIC.forEach((make, i) => {
        const btn = el("button", "mini montage-wide", "🎵 " + ["هادية", "مبهجة", "شرقية هادية", "أطفال مرحة"][i]);
        btn.addEventListener("click", () => {
          snapshot();
          const music = make();
          const audio = { id: uid("audio"), kind: "music", name: music.name, src: music.src,
            start: 0, duration: Math.max(music.duration, projectDuration(project)),
            trimStart: 0, volume: 0.32, fadeIn: 0.6, fadeOut: 1.2, loop: true };
          project.audios.push(audio); mediaElement(audio); select("audio", audio.id);
          setStatus("الموسيقى اتضافت على تراك الموسيقى — هتوطى لوحدها تحت التعليق.");
          refreshAll();
        });
        body.appendChild(btn);
      });
      body.appendChild(filePicker("audio/*", "＋ استورد موسيقى من الحاسوب", "music"));
      body.appendChild(el("strong", "montage-lib-head", "تعليق صوتي"));
      const recordBtn = el("button", "primary small montage-wide",
        recording ? "⏹ وقّف التسجيل" : "🎙 سجّل تعليق بالمايك عند المؤشر");
      recordBtn.addEventListener("click", async () => {
        if (recording) { recording.stop(); return; }
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          const recorder = new MediaRecorder(stream);
          const chunks = [];
          const startedAt = playhead;
          recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
          recorder.onstop = async () => {
            stream.getTracks().forEach((t) => t.stop());
            recording = null;
            const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
            const file = new File([blob], "تعليق-صوتي.webm", { type: blob.type });
            snapshot();
            let saved = null;
            if (window.SCImportFiles) {
              const result = await window.SCImportFiles([file], { source: "montage-voice" });
              saved = result.saved[0];
            }
            const audio = { id: uid("audio"), kind: "voice", name: "تعليق صوتي مسجل",
              src: URL.createObjectURL(blob), studioPath: saved && saved.path,
              start: startedAt, duration: 5, trimStart: 0, volume: 0.95,
              fadeIn: 0.05, fadeOut: 0.2, loop: false };
            project.audios.push(audio); mediaElement(audio); select("audio", audio.id);
            setStatus("التعليق اتسجل واتضاف على تراك التعليق الصوتي.");
            refreshAll(); renderLibrary();
          };
          recording = recorder;
          recorder.start();
          setStatus("بيسجّل… دوس وقّف لما تخلص. شغّل المعاينة لو عايز تسمع وانت بتعلّق.");
          renderLibrary();
        } catch (error) {
          setStatus("المايك مش متاح: " + error.message + " — اسمح للمايك من ويندوز وجرّب تاني.", true);
        }
      });
      body.appendChild(recordBtn);
      body.appendChild(filePicker("audio/*", "＋ استورد تعليق صوتي جاهز", "voice"));
      body.appendChild(el("p", "hint",
        "تعليق ذكاء اصطناعي (نص لصوت) محتاج مزوّد صوت مربوط بمفتاح — من تبويب البلجينات. " +
        "التسجيل بالمايك والاستيراد شغالين هنا دلوقتي."));
    }
    function renderCaptionsTab(body) {
      body.appendChild(el("p", "hint",
        "اكتب السكربت سطر لكل جملة، وهنوزّعه على مدة المشروع كترجمة مصاحبة تراجعها وتعدّل توقيتها."));
      const script = el("textarea", "field montage-script");
      script.rows = 6;
      script.placeholder = "أهلًا بيكم\nالخطوة الأولى\nالخطوة التانية\nجربها وقولنا رأيك";
      body.appendChild(script);
      const auto = el("button", "primary small montage-wide", "💬 اعمل ترجمة من السكربت");
      auto.addEventListener("click", () => {
        if (!script.value.trim()) { setStatus("اكتب السكربت الأول.", true); return; }
        snapshot();
        project.captions = scriptToCaptions(script.value, projectDuration(project));
        setStatus("اتعملت " + project.captions.length + " جملة ترجمة — عدّل أي جملة من التايم لاين.");
        refreshAll();
      });
      body.appendChild(auto);
      const addOne = el("button", "mini montage-wide", "＋ جملة ترجمة عند المؤشر");
      addOne.addEventListener("click", () => {
        snapshot();
        const cap = { id: uid("cap"), text: "جملة جديدة", start: playhead, duration: 2.5 };
        project.captions.push(cap); select("caption", cap.id); refreshAll();
      });
      body.appendChild(addOne);
      const srtInput = document.createElement("input");
      srtInput.type = "file"; srtInput.accept = ".srt,.txt"; srtInput.hidden = true;
      const importSrt = el("button", "mini montage-wide", "⬆ استورد ملف ترجمة SRT");
      importSrt.addEventListener("click", () => srtInput.click());
      srtInput.addEventListener("change", async () => {
        const file = srtInput.files[0];
        if (!file) return;
        snapshot();
        project.captions = parseSrt(await file.text());
        setStatus("اتستوردت " + project.captions.length + " جملة من SRT.");
        refreshAll(); srtInput.value = "";
      });
      const exportSrt = el("button", "mini montage-wide", "⬇ صدّر الترجمة SRT");
      exportSrt.addEventListener("click", () => {
        download(new Blob([captionsToSrt(project.captions)], { type: "text/plain" }),
          (project.name || "montage") + ".srt");
      });
      body.append(importSrt, srtInput, exportSrt);
      body.appendChild(el("strong", "montage-lib-head", "شكل الترجمة"));
      const styleRow = el("div", "montage-form");
      const size = numberField("حجم الخط", project.captionStyle.size, (v) => { project.captionStyle.size = v; draw(); });
      const color = colorField("لون النص", project.captionStyle.color, (v) => { project.captionStyle.color = v; draw(); });
      styleRow.append(size.wrap, color.wrap);
      body.appendChild(styleRow);
    }
    async function renderPluginsTab(body) {
      body.appendChild(el("p", "hint",
        "بلجينات وأدوات المونتاج جوه التطبيق — فعّل/وقّف اللي تحبه. الخارجي اختياري وبصراحة عن حدوده."));
      for (const plugin of PLUGINS) {
        const card = el("div", "montage-plugin-card");
        const head = el("div", "montage-plugin-head");
        head.appendChild(el("strong", "", plugin.name));
        head.appendChild(el("span", "chip small", plugin.status));
        card.appendChild(head);
        card.appendChild(el("p", "hint", plugin.cat + " — " + plugin.desc));
        const row = el("div", "actions");
        const toggle = el("button", "mini", pluginEnabled(plugin.id) ? "✓ مفعّل" : "وقّف/فعّل");
        toggle.addEventListener("click", () => {
          setPluginEnabled(plugin.id, !pluginEnabled(plugin.id));
          renderLibrary();
        });
        row.appendChild(toggle);
        if (plugin.id === "auto-captions") {
          const go = el("button", "mini primary", "افتح الترجمة");
          go.addEventListener("click", () => { libraryTab = "captions"; renderLibrary(); });
          row.appendChild(go);
        }
        if (plugin.id === "cover") {
          const go = el("button", "mini primary", "التقط غلاف");
          go.addEventListener("click", () => coverBtn.click());
          row.appendChild(go);
        }
        if (plugin.id === "beat") {
          const go = el("button", "mini primary", "علامات إيقاع");
          go.addEventListener("click", () => beatBtn.click());
          row.appendChild(go);
        }
        if (plugin.id === "loudness") {
          const go = el("button", "mini primary", "وازِن الصوت");
          go.addEventListener("click", () => {
            snapshot();
            project.clips.forEach((c) => { if (!c.muted) c.volume = 0.85; });
            project.audios.forEach((a) => { a.volume = a.kind === "voice" ? 0.95 : 0.3; });
            setStatus("اتظبطت مستويات الصوت: تعليق واضح وموسيقى هادية تحته.");
            refreshAll();
          });
          row.appendChild(go);
        }
        if (plugin.id === "chroma-tool" || plugin.id === "bg-blur") {
          const go = el("button", "mini primary", "طبّق على الكليب المختار");
          go.addEventListener("click", () => {
            const item = selectedItem();
            if (!item || selected.type !== "clip") { setStatus("اختار كليب الأول.", true); return; }
            snapshot();
            item.effect = plugin.id === "chroma-tool" ? "chroma" : "blurbg";
            if (plugin.id === "bg-blur") item.fit = "contain";
            refreshAll();
          });
          row.appendChild(go);
        }
        if (["canva", "capcut", "runway"].includes(plugin.id)) {
          const urls = { canva: "https://www.canva.com/", capcut: "https://www.capcut.com/",
            runway: "https://runwayml.com/" };
          const open = el("button", "mini", "افتح خارجيًا (اختياري)");
          open.addEventListener("click", async () => {
            if (api.openExternal) await api.openExternal(urls[plugin.id], "editor");
          });
          row.appendChild(open);
          row.appendChild(filePicker("video/*,image/*", "⬇ استورد النتيجة هنا"));
        }
        card.appendChild(row);
        body.appendChild(card);
      }
      body.appendChild(el("strong", "montage-lib-head", "بلجينات النشر المربوطة"));
      const list = el("div", "", "بيتحمّل…");
      body.appendChild(list);
      if (api.sidecarCall) {
        try {
          const data = await api.sidecarCall("/plugins", "GET");
          list.innerHTML = "";
          list.appendChild(el("p", "hint",
            (data.items || []).length + " بلجن نشر · " + (data.enabled || 0) +
            " مفعّلة · " + (data.configured || 0) + " جاهزة — إدارتها من قائمة البلجينات، وبعد التصدير انشر من بنشات النشر."));
        } catch (error) { list.textContent = "تعذّر تحميل بلجينات النشر."; }
      }
      body.appendChild(el("strong", "montage-lib-head", "مشروع JSON"));
      const exportJson = el("button", "mini montage-wide", "⬇ صدّر نسخة مشروع JSON");
      exportJson.addEventListener("click", () => {
        download(new Blob([JSON.stringify(project, null, 2)], { type: "application/json" }),
          (project.name || "montage") + ".json");
      });
      body.appendChild(exportJson);
    }

    /* ---------- المفتش ---------- */
    function numberField(label, value, onChange, step) {
      const wrap = el("label", "montage-field");
      wrap.appendChild(el("span", "", label));
      const input = el("input", "field"); input.type = "number";
      input.step = step || "0.1"; input.value = value === undefined ? "" : value;
      input.addEventListener("change", () => { snapshot(); onChange(Number(input.value) || 0); refreshAll(); });
      wrap.appendChild(input);
      return { wrap, input };
    }
    function rangeField(label, value, min, max, step, onChange) {
      const wrap = el("label", "montage-field");
      wrap.appendChild(el("span", "", label + " (" + value + ")"));
      const input = el("input", "field"); input.type = "range";
      input.min = min; input.max = max; input.step = step; input.value = value;
      input.addEventListener("input", () => { onChange(Number(input.value)); draw(); });
      input.addEventListener("change", () => refreshInspector());
      wrap.appendChild(input);
      return { wrap, input };
    }
    function colorField(label, value, onChange) {
      const wrap = el("label", "montage-field");
      wrap.appendChild(el("span", "", label));
      const input = el("input", "field"); input.type = "color";
      input.value = /^#[0-9a-f]{6}$/i.test(value || "") ? value : "#ffffff";
      input.addEventListener("input", () => onChange(input.value));
      wrap.appendChild(input);
      return { wrap, input };
    }
    function selectField(label, value, options, onChange) {
      const wrap = el("label", "montage-field");
      wrap.appendChild(el("span", "", label));
      const select = el("select", "field");
      for (const [v, text] of options) {
        const o = el("option", "", text); o.value = v; select.appendChild(o);
      }
      select.value = value;
      select.addEventListener("change", () => { snapshot(); onChange(select.value); refreshAll(); });
      wrap.appendChild(select);
      return { wrap, input: select };
    }
    function refreshInspector() {
      inspector.innerHTML = "";
      inspector.appendChild(el("strong", "montage-lib-head", "خصائص المختار"));
      const item = selectedItem();
      if (!item) {
        inspector.appendChild(el("p", "hint",
          "اختار كليب أو نص أو ترجمة أو صوت من التايم لاين عشان تعدّل خصائصه هنا."));
        const info = el("div", "montage-project-info");
        info.appendChild(el("p", "hint",
          "المشروع: " + project.clips.length + " كليب · " + project.overlays.length +
          " نص/ملصق · " + project.captions.length + " ترجمة · " +
          project.audios.length + " صوت · المدة " + fmtTime(projectDuration(project))));
        if (project.templateCaption) {
          info.appendChild(el("strong", "", "كابشن النشر الجاهز"));
          info.appendChild(el("p", "hint", project.templateCaption));
        }
        inspector.appendChild(info);
        return;
      }
      inspector.appendChild(el("strong", "", item.name || item.text || selected.type));
      const form = el("div", "montage-form");
      if (selected.type === "clip") {
        form.append(
          numberField("قص من (ث)", item.trimStart || 0, (v) => { item.trimStart = clamp(v, 0, item.duration - 0.1); }).wrap,
          numberField("قص إلى (ث)", item.trimEnd || item.duration, (v) => { item.trimEnd = clamp(v, (item.trimStart || 0) + 0.1, item.duration || v); }).wrap,
          numberField("المدة الأصلية (ث)", item.duration, (v) => { item.duration = Math.max(0.2, v); }).wrap,
          selectField("السرعة", String(item.speed || 1),
            [["0.5", "0.5× بطيء"], ["0.75", "0.75×"], ["1", "1× طبيعي"], ["1.25", "1.25×"], ["1.5", "1.5×"], ["2", "2× سريع"]],
            (v) => { item.speed = Number(v); }).wrap,
          selectField("الملاءمة", item.fit || "cover",
            [["cover", "ملء الشاشة (قص)"], ["contain", "احتواء كامل"]],
            (v) => { item.fit = v; }).wrap,
          rangeField("زووم", item.zoom || 1, 0.5, 2.5, 0.05, (v) => { item.zoom = v; }).wrap,
          selectField("تدوير", String(item.rotate || 0),
            [["0", "0°"], ["90", "90°"], ["180", "180°"], ["270", "270°"]],
            (v) => { item.rotate = Number(v); }).wrap,
          selectField("فلتر", item.filter || "none", FILTERS.map((f) => [f.id, f.name]),
            (v) => { item.filter = v; }).wrap,
          selectField("مؤثر", item.effect || "none", EFFECTS.map((f) => [f.id, f.name]),
            (v) => { item.effect = v; }).wrap,
          selectField("انتقال الدخول", item.transition || "none",
            TRANSITIONS.map((f) => [f.id, f.name]), (v) => { item.transition = v; }).wrap,
          numberField("مدة الانتقال (ث)", item.transitionDur || 0.5,
            (v) => { item.transitionDur = clamp(v, 0.1, 2); }).wrap,
          rangeField("صوت الكليب", item.volume === undefined ? 0.9 : item.volume, 0, 1.5, 0.05,
            (v) => { item.volume = v; }).wrap);
        const mute = el("label", "hint");
        const muteBox = document.createElement("input"); muteBox.type = "checkbox"; muteBox.checked = !!item.muted;
        muteBox.addEventListener("change", () => { item.muted = muteBox.checked; syncMedia(); });
        mute.append(muteBox, document.createTextNode(" كتم صوت الكليب"));
        form.appendChild(mute);
        if (item.kind === "color") {
          form.append(
            colorField("لون البداية", (item.colors || [])[0], (v) => { item.colors[0] = v; draw(); }).wrap,
            colorField("لون النهاية", (item.colors || [])[1], (v) => { item.colors[1] = v; draw(); }).wrap);
        }
        const moveRow = el("div", "actions");
        const idx = project.clips.findIndex((c) => c.id === item.id);
        const left = el("button", "mini", "حرّك قبل");
        const right = el("button", "mini", "حرّك بعد");
        left.disabled = idx <= 0; right.disabled = idx >= project.clips.length - 1;
        left.addEventListener("click", () => {
          snapshot();
          [project.clips[idx - 1], project.clips[idx]] = [project.clips[idx], project.clips[idx - 1]];
          refreshAll();
        });
        right.addEventListener("click", () => {
          snapshot();
          [project.clips[idx + 1], project.clips[idx]] = [project.clips[idx], project.clips[idx + 1]];
          refreshAll();
        });
        moveRow.append(left, right);
        form.appendChild(moveRow);
      } else if (selected.type === "overlay" || selected.type === "caption") {
        const text = el("textarea", "field"); text.rows = 2; text.value = item.text;
        text.addEventListener("change", () => { snapshot(); item.text = text.value; refreshAll(); });
        form.appendChild(text);
        form.append(
          numberField("البداية (ث)", item.start, (v) => { item.start = Math.max(0, v); }).wrap,
          numberField("المدة (ث)", item.duration, (v) => { item.duration = Math.max(0.2, v); }).wrap);
        if (selected.type === "overlay") {
          form.append(
            rangeField("المكان أفقي %", item.x, 5, 95, 1, (v) => { item.x = v; }).wrap,
            rangeField("المكان رأسي %", item.y, 5, 95, 1, (v) => { item.y = v; }).wrap,
            numberField("حجم الخط", item.size, (v) => { item.size = clamp(v, 16, 160); }, "1").wrap,
            colorField("لون النص", item.color, (v) => { item.color = v; draw(); }).wrap,
            selectField("الخط", item.font || "almarai",
              FONTS.concat(project.customFonts || []).map((f) => [f.id, f.name]),
              (v) => { item.font = v; }).wrap,
            selectField("حركة الظهور", item.anim || "none",
              TEXT_ANIMS.map((a) => [a.id, a.name]), (v) => { item.anim = v; }).wrap);
        }
      } else if (selected.type === "audio") {
        form.append(
          numberField("البداية (ث)", item.start, (v) => { item.start = Math.max(0, v); }).wrap,
          numberField("المدة (ث)", item.duration, (v) => { item.duration = Math.max(0.2, v); }).wrap,
          numberField("قص من (ث)", item.trimStart || 0, (v) => { item.trimStart = Math.max(0, v); }).wrap,
          rangeField("مستوى الصوت", item.volume === undefined ? 0.5 : item.volume, 0, 1.5, 0.05,
            (v) => { item.volume = v; }).wrap,
          numberField("ظهور تدريجي (ث)", item.fadeIn || 0, (v) => { item.fadeIn = Math.max(0, v); }).wrap,
          numberField("اختفاء تدريجي (ث)", item.fadeOut || 0, (v) => { item.fadeOut = Math.max(0, v); }).wrap);
        const loop = el("label", "hint");
        const loopBox = document.createElement("input"); loopBox.type = "checkbox"; loopBox.checked = !!item.loop;
        loopBox.addEventListener("change", () => { item.loop = loopBox.checked; });
        loop.append(loopBox, document.createTextNode(" تكرار لحد آخر المشروع"));
        form.appendChild(loop);
      }
      inspector.appendChild(form);
      const actions = el("div", "actions");
      const dup = el("button", "mini", "نسخ");
      dup.addEventListener("click", () => {
        snapshot();
        const copy = JSON.parse(JSON.stringify(item));
        copy.id = uid(selected.type);
        if (copy.name) copy.name += " (نسخة)";
        if (copy.start !== undefined) copy.start += copy.duration || 1;
        const pools = { clip: project.clips, overlay: project.overlays,
          caption: project.captions, audio: project.audios };
        const pool = pools[selected.type];
        pool.splice(pool.findIndex((x) => x.id === item.id) + 1, 0, copy);
        select(selected.type, copy.id); refreshAll();
      });
      const del = el("button", "mini danger", "احذف");
      del.addEventListener("click", () => {
        snapshot();
        const pools = { clip: project.clips, overlay: project.overlays,
          caption: project.captions, audio: project.audios };
        const pool = pools[selected.type];
        pool.splice(pool.findIndex((x) => x.id === item.id), 1);
        selected = { type: "", id: "" };
        refreshAll();
      });
      actions.append(dup, del);
      inspector.appendChild(actions);
    }

    /* ---------- التايم لاين ---------- */
    let showBeats = false;
    beatBtn.addEventListener("click", () => {
      showBeats = !showBeats;
      beatBtn.textContent = showBeats ? "علامات إيقاع ✓" : "علامات إيقاع";
      refreshTimeline();
    });
    zoomIn.addEventListener("click", () => { zoomPx = clamp(zoomPx * 1.3, 14, 180); refreshTimeline(); draw(); });
    zoomOut.addEventListener("click", () => { zoomPx = clamp(zoomPx / 1.3, 14, 180); refreshTimeline(); draw(); });
    function trackRow(label, items, type, startOf, durOf, className) {
      const row = el("div", "montage-track");
      row.appendChild(el("div", "montage-track-label", label));
      const lane = el("div", "montage-lane");
      const total = Math.max(10, projectDuration(project) + 2);
      lane.style.width = (total * zoomPx) + "px";
      for (const item of items) {
        const block = el("div", "montage-clip " + className +
          (selected.type === type && selected.id === item.id ? " selected" : ""));
        block.style.insetInlineStart = (startOf(item) * zoomPx) + "px";
        block.style.width = Math.max(34, durOf(item) * zoomPx - 3) + "px";
        block.title = (item.name || item.text || "") + " · " + fmtTime(durOf(item));
        block.appendChild(el("span", "montage-clip-name", item.name || item.text || ""));
        const trimL = el("span", "montage-trim start");
        const trimR = el("span", "montage-trim end");
        block.append(trimL, trimR);
        block.addEventListener("click", () => select(type, item.id));
        block.addEventListener("pointerdown", (event) => {
          select(type, item.id);
          const mode = event.target === trimL ? "trim-start"
            : event.target === trimR ? "trim-end" : "move";
          const startX = event.clientX;
          const orig = JSON.parse(JSON.stringify(item));
          const origIndex = type === "clip" ? project.clips.findIndex((c) => c.id === item.id) : -1;
          let moved = false;
          const onMove = (moveEvent) => {
            const dx = (moveEvent.clientX - startX) / zoomPx *
              (document.dir === "rtl" ? -1 : 1);
            if (Math.abs(moveEvent.clientX - startX) < 4) return;
            if (!moved) { snapshot(); moved = true; }
            if (type === "clip") {
              if (mode === "trim-start") {
                item.trimStart = clamp((orig.trimStart || 0) + dx * (item.speed || 1),
                  0, (item.trimEnd || item.duration) - 0.2);
              } else if (mode === "trim-end") {
                item.trimEnd = clamp((orig.trimEnd || orig.duration) + dx * (item.speed || 1),
                  (item.trimStart || 0) + 0.2, item.duration || 999);
                if (item.kind === "color" || item.kind === "image") {
                  item.duration = Math.max(item.duration, item.trimEnd);
                }
              } else {
                let acc = 0, target = origIndex;
                const center = startOf(orig) + dx + durOf(orig) / 2;
                for (let i = 0; i < project.clips.length; i++) {
                  const d = clipDuration(project.clips[i]);
                  if (center >= acc && center < acc + d) target = i;
                  acc += d;
                }
                if (target !== project.clips.findIndex((c) => c.id === item.id)) {
                  const [movedClip] = project.clips.splice(
                    project.clips.findIndex((c) => c.id === item.id), 1);
                  project.clips.splice(target, 0, movedClip);
                }
              }
            } else {
              if (mode === "trim-start") {
                const newStart = clamp(orig.start + dx, 0, orig.start + orig.duration - 0.2);
                item.duration = orig.duration - (newStart - orig.start);
                item.start = newStart;
              } else if (mode === "trim-end") {
                item.duration = Math.max(0.2, orig.duration + dx);
              } else {
                item.start = Math.max(0, orig.start + dx);
              }
            }
            refreshTimeline(); draw();
          };
          const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            if (moved) { refreshAll(); }
          };
          window.addEventListener("pointermove", onMove);
          window.addEventListener("pointerup", onUp);
        });
        lane.appendChild(block);
      }
      row.appendChild(lane);
      return row;
    }
    function refreshTimeline() {
      timeline.innerHTML = "";
      const total = Math.max(10, projectDuration(project) + 2);
      const ruler = el("div", "montage-ruler");
      ruler.appendChild(el("div", "montage-track-label", "الوقت"));
      const rulerLane = el("div", "montage-lane montage-ruler-lane");
      rulerLane.style.width = (total * zoomPx) + "px";
      for (let s = 0; s <= total; s += zoomPx < 30 ? 5 : 1) {
        const tick = el("span", "montage-tick", fmtTime(s));
        tick.style.insetInlineStart = (s * zoomPx) + "px";
        rulerLane.appendChild(tick);
      }
      if (showBeats) {
        for (let s = 0.5; s < total; s += 0.5) {
          const beat = el("span", "montage-beat");
          beat.style.insetInlineStart = (s * zoomPx) + "px";
          rulerLane.appendChild(beat);
        }
      }
      rulerLane.addEventListener("pointerdown", (event) => {
        const rect = rulerLane.getBoundingClientRect();
        const ratio = document.dir === "rtl"
          ? (rect.right - event.clientX) / rect.width
          : (event.clientX - rect.left) / rect.width;
        playhead = clamp(ratio * total, 0, projectDuration(project));
        syncMedia(); draw();
      });
      ruler.appendChild(rulerLane);
      timeline.appendChild(ruler);
      let acc = 0;
      const starts = new Map();
      for (const clip of project.clips) { starts.set(clip.id, acc); acc += clipDuration(clip); }
      timeline.appendChild(trackRow("🎞 فيديو/صور", project.clips, "clip",
        (c) => starts.get(c.id) || 0, (c) => clipDuration(c), "video"));
      timeline.appendChild(trackRow("T نص/ملصقات", project.overlays, "overlay",
        (o) => o.start, (o) => o.duration, "overlay"));
      timeline.appendChild(trackRow("💬 ترجمة", project.captions, "caption",
        (c) => c.start, (c) => c.duration, "caption"));
      timeline.appendChild(trackRow("🎵 موسيقى",
        project.audios.filter((a) => a.kind === "music"), "audio",
        (a) => a.start, (a) => a.duration, "music"));
      timeline.appendChild(trackRow("🎙 تعليق",
        project.audios.filter((a) => a.kind === "voice"), "audio",
        (a) => a.start, (a) => a.duration, "voice"));
      const playheadEl = el("div", "montage-playhead");
      playheadEl.style.insetInlineStart = (118 + playhead * zoomPx) + "px";
      timeline.appendChild(playheadEl);
    }
    function refreshAll() {
      refreshTimeline(); refreshInspector(); syncMedia(); draw();
    }

    /* ---------- تصدير MP4 ---------- */
    async function exportMp4() {
      if (exporting) return;
      if (!project.clips.length) { setStatus("ضيف كليب واحد على الأقل قبل التصدير.", true); return; }
      if (typeof MediaRecorder === "undefined" || !canvas.captureStream) {
        setStatus("متصفح التطبيق مش داعم تسجيل الكانفس — حدّث التطبيق وجرّب تاني.", true);
        return;
      }
      exporting = true;
      exportBtn.disabled = true;
      exportProgress.hidden = false;
      const total = projectDuration(project);
      const p = preset();
      const mime = pickExportMime((m) => MediaRecorder.isTypeSupported(m));
      const useMain = !!(api.montageExportStart && api.montageExportChunk && api.montageExportFinish);
      let mainReady = false;
      const chunks = [];
      let sendQueue = Promise.resolve();
      let sendError = "";
      try {
        if (useMain) {
          const statusResult = api.montageExportStatus ? await api.montageExportStatus() : null;
          if (statusResult && statusResult.ffmpeg && !statusResult.ffmpeg.found &&
              statusResult.canInstallFfmpeg && api.rtmpInstallFfmpeg) {
            setStatus("ffmpeg مش موجود — بينزّل بضغطة واحدة عشان التصدير يبقى MP4…");
            const installed = await api.rtmpInstallFfmpeg();
            if (!installed.ok) throw new Error(installed.message || "تنزيل ffmpeg فشل");
          }
          const started = await api.montageExportStart({
            name: project.name, mime, width: p.width, height: p.height, fps: 30 });
          if (!started.ok) throw new Error(started.message || "بدء التصدير فشل");
          mainReady = true;
        }
        setPlaying(false);
        playhead = 0; syncMedia(); draw();
        await new Promise((r) => setTimeout(r, 250));
        const stream = canvas.captureStream(30);
        const graph = ensureAudioGraph();
        if (graph.ctx) {
          if (graph.ctx.state === "suspended") await graph.ctx.resume();
          /* وصّل كل مصادر الصوت بالمخلّط قبل التسجيل */
          syncMedia();
          graph.dest.stream.getAudioTracks().forEach((track) => stream.addTrack(track));
        }
        const recorder = new MediaRecorder(stream, mime
          ? { mimeType: mime, videoBitsPerSecond: 9000000, audioBitsPerSecond: 160000 }
          : { videoBitsPerSecond: 9000000 });
        recorder.ondataavailable = (event) => {
          if (!event.data || !event.data.size) return;
          if (mainReady) {
            sendQueue = sendQueue.then(async () => {
              const buffer = await event.data.arrayBuffer();
              const result = await api.montageExportChunk(buffer);
              if (!result.ok) sendError = result.message || "إرسال قطعة التصدير فشل";
            });
          } else chunks.push(event.data);
        };
        const stopped = new Promise((resolve) => { recorder.onstop = resolve; });
        setStatus("بيصدّر MP4… المشروع بيتلعب ويتسجل (" + fmtTime(total) + ") — ما تقفلش الشاشة.");
        recorder.start(500);
        setPlaying(true);
        const progressTimer = setInterval(() => {
          exportBar.style.width = clamp(playhead / Math.max(0.1, total) * 100, 0, 100) + "%";
        }, 200);
        await new Promise((resolve) => {
          const check = setInterval(() => {
            if (playhead >= total - 0.02) { clearInterval(check); resolve(); }
          }, 150);
        });
        await new Promise((r) => setTimeout(r, 350));
        setPlaying(false);
        recorder.stop();
        await stopped;
        clearInterval(progressTimer);
        exportBar.style.width = "100%";
        await sendQueue;
        if (sendError) throw new Error(sendError);
        if (mainReady) {
          setStatus("التسجيل خلص — بيتحول لـ MP4 H.264/AAC…");
          const result = await api.montageExportFinish();
          if (!result.ok) throw new Error(result.message || "تحويل MP4 فشل");
          setStatus(result.message + " محفوظ في: " + result.path);
          if (result.dataUrl) {
            const blob = await (await fetch(result.dataUrl)).blob();
            download(blob, result.name);
            if (window.SCImportFiles) {
              const file = new File([blob], result.name, { type: "video/mp4" });
              const imported = await window.SCImportFiles([file],
                { source: "montage", project: project.name });
              if (imported.saved.length) {
                setStatus("✅ اتصدّر MP4 واتحفظ في الاستوديو جاهز للنشر: " + result.name);
                if (ctx.refreshStudio) ctx.refreshStudio();
              }
            }
          }
        } else {
          const blob = new Blob(chunks, { type: mime || "video/webm" });
          const ext = /mp4/.test(mime) ? "mp4" : "webm";
          download(blob, (project.name || "montage") + "." + ext);
          setStatus(ext === "mp4"
            ? "✅ اتصدّر MP4 واتنزّل على جهازك."
            : "اتصدّر WebM لأن تحويل MP4 مش متاح في البيئة دي — في تطبيق ويندوز بيتحول MP4 بـ ffmpeg.", ext !== "mp4");
        }
      } catch (error) {
        if (mainReady && api.montageExportAbort) api.montageExportAbort().catch(() => {});
        setStatus("التصدير وقف: " + error.message, true);
      } finally {
        exporting = false;
        exportBtn.disabled = false;
        setTimeout(() => { exportProgress.hidden = true; exportBar.style.width = "0"; }, 1200);
        setPlaying(false);
      }
    }
    exportBtn.addEventListener("click", exportMp4);

    renderLibrary();
    refreshAll();
    return { getProject: () => project, draw, exportMp4 };
  }

  window.SCMontage = { mount, Model };
})();
