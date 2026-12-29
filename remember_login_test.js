// اختبار «تذكّر بيانات الدخول»: لا كلمة سر، توكن مشفّر فقط، مسح يعمل.
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createRememberLogin } = require("./electron/remember_login");

const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sc-remember-"));
const filePath = path.join(dir, "remember-login.json");
// محاكاة safeStorage: تشفير قابل للعكس للاختبار فقط (مش تشفير حقيقي).
const fakeSafe = {
  isEncryptionAvailable: () => true,
  encryptString: (text) => Buffer.from("enc:" + text.split("").reverse().join("")),
  decryptString: (buf) => buf.toString().slice(4).split("").reverse().join(""),
};
const store = createRememberLogin({ filePath, safeStorage: fakeSafe });

const saved = store.save("mohamed", "SESSION_TOKEN_123");
assert.strictEqual(saved.ok, true);
assert.strictEqual(saved.sessionSaved, true);
const raw = fs.readFileSync(filePath, "utf8");
assert.ok(!raw.includes("SESSION_TOKEN_123"), "التوكن ما يتخزنش نصًا واضحًا");
assert.ok(!/password/i.test(raw), "مفيش كلمة سر في الملف أصلًا");

const loaded = store.load();
assert.strictEqual(loaded.username, "mohamed");
assert.strictEqual(loaded.sessionToken, "SESSION_TOKEN_123");

store.clearSession();
const afterLock = store.load();
assert.strictEqual(afterLock.username, "mohamed", "القفل يحتفظ باسم المستخدم");
assert.strictEqual(afterLock.sessionToken, "", "القفل يمسح التوكن");

store.save("mohamed", "SESSION_TOKEN_123");
store.clear();
assert.strictEqual(store.load().username, "");
assert.ok(!fs.existsSync(filePath));

// من غير تشفير متاح: اسم المستخدم بس، وبصراحة في الرسالة.
const noEnc = createRememberLogin({
  filePath,
  safeStorage: { isEncryptionAvailable: () => false },
});
const saved2 = noEnc.save("mohamed", "SESSION_TOKEN_123");
assert.strictEqual(saved2.sessionSaved, false);
assert.strictEqual(noEnc.load().sessionToken, "");
assert.strictEqual(noEnc.load().username, "mohamed");
assert.ok(!fs.readFileSync(filePath, "utf8").includes("SESSION_TOKEN_123"));

console.log("remember_login_test: OK");
