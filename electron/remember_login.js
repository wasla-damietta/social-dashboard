// «تذكّر بيانات الدخول» — اسم المستخدم + توكن جلسة مشفّر بتخزين نظام
// التشغيل (Electron safeStorage). كلمة السر لا تُحفظ أبدًا، لا نصًا ولا مشفّرة.
// لو التشفير غير متاح على الجهاز نحفظ اسم المستخدم فقط ونقول كده صراحة.
const fs = require("node:fs");
const path = require("node:path");

function createRememberLogin({ filePath, safeStorage }) {
  function read() {
    try {
      const data = JSON.parse(fs.readFileSync(filePath, "utf8"));
      return data && typeof data === "object" ? data : null;
    } catch (error) { return null; }
  }
  function write(data) {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, JSON.stringify(data, null, 2),
                     { encoding: "utf8", mode: 0o600 });
  }
  return {
    // يحفظ اسم المستخدم، والتوكن مشفّرًا لو التشفير متاح.
    save(username, sessionToken) {
      const cleanUser = String(username || "").trim().slice(0, 120);
      if (!cleanUser) return { ok: false, message: "مفيش اسم مستخدم للحفظ" };
      const data = { username: cleanUser, savedAt: new Date().toISOString(),
                     encryptedToken: "" };
      let sessionSaved = false;
      if (sessionToken && safeStorage && safeStorage.isEncryptionAvailable()) {
        data.encryptedToken = safeStorage.encryptString(String(sessionToken))
          .toString("base64");
        sessionSaved = true;
      }
      write(data);
      return { ok: true, username: cleanUser, sessionSaved,
               message: sessionSaved
                 ? "اتحفظ اسم المستخدم والجلسة مشفّرة بتخزين نظام التشغيل"
                 : "اتحفظ اسم المستخدم بس؛ تشفير الجلسة مش متاح على الجهاز ده" };
    },
    // يرجّع اسم المستخدم والتوكن المفكوك للعملية الرئيسية فقط.
    load() {
      const data = read();
      if (!data || !data.username) return { ok: true, username: "", sessionToken: "" };
      let sessionToken = "";
      if (data.encryptedToken && safeStorage &&
          safeStorage.isEncryptionAvailable()) {
        try {
          sessionToken = safeStorage.decryptString(
            Buffer.from(data.encryptedToken, "base64"));
        } catch (error) { sessionToken = ""; }
      }
      return { ok: true, username: String(data.username).slice(0, 120),
               sessionToken };
    },
    // قفل التطبيق: نمسح التوكن ونحتفظ باسم المستخدم للإملاء التلقائي.
    clearSession() {
      const data = read();
      if (data && data.username) {
        write({ username: data.username, savedAt: data.savedAt || "",
                encryptedToken: "" });
      }
      return { ok: true };
    },
    clear() {
      try { fs.unlinkSync(filePath); } catch (error) { /* مش موجود */ }
      return { ok: true };
    },
  };
}

module.exports = { createRememberLogin };
