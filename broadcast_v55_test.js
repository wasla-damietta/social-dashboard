/* اختبار إضافات البث v0.1.55: WebSocket حقيقي + فحوص بنية */
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { createBroadcastWs } = require("./electron/broadcast_ws");
let pass = 0;
const ok = (name, cond) => { assert(cond, name); pass++; console.log("ok -", name); };
(async () => {
  const ws = createBroadcastWs();
  const started = await ws.start();
  ok("ws starts with token url", started.ok && /ws:\/\/.+\?t=[0-9a-f]{24}/.test(started.url));
  const client = new WebSocket(started.url.replace(/ws:\/\/[^/]+/, "ws://127.0.0.1:" +
    new URL(started.url.replace("ws://", "http://")).port));
  const messages = [];
  client.addEventListener("message", (e) => messages.push(String(e.data)));
  await new Promise((r) => client.addEventListener("open", r));
  client.send(JSON.stringify({ cmd: "transition-fade" }));
  client.send("alert");
  client.send('{"cmd":"bad cmd!"}');
  await new Promise((r) => setTimeout(r, 300));
  const cmds = ws.poll();
  ok("ws queues json + plain commands", cmds.join(",") === "transition-fade,alert");
  ok("ws hello + ack received", messages.some((m) => m.includes("hello")) &&
     messages.some((m) => m.includes('"queued":"alert"')));
  ok("ws broadcast reaches client", ws.broadcast({ live: true }) === 1);
  await new Promise((r) => setTimeout(r, 200));
  ok("ws state pushed", messages.some((m) => m.includes('"live":true')));
  client.close(); await ws.stop();
  ok("ws stops clean", ws.status().running === false);

  const read = (p) => fs.readFileSync(path.join(__dirname, p), "utf8");
  const panel = read("electron/renderer/broadcast_v55.js");
  for (const s of ["مؤثرات صوتية على الميكسر", "NDI", "Virtual Camera", "WebSocket",
                   "Browser Source", "Scene Transitions", "Multistream", "AI Plugins"])
    ok("panel has " + s, panel.includes(s));
  ok("ndi honest setup-required", panel.includes("محتاج إعداد خارجي"));
  const bb = read("electron/renderer/big_batch.js");
  ok("mixer fx chain wired", bb.includes("fxComp") && bb.includes("SCMixerFx"));
  ok("mixer shape untouched marker", bb.includes("شكل الميكسر ما اتلمسش"));
  const pkg = JSON.parse(read("electron/package.json"));
  ok("version 0.1.55", pkg.version === "0.1.55");
  ok("broadcast_ws packaged", pkg.build.files.includes("broadcast_ws.js"));
  ok("renderer packaged", pkg.build.files.includes("renderer/**"));
  const idx = read("electron/renderer/index.html");
  ok("panel script loaded", idx.includes("broadcast_v55.js"));
  ok("browser source frame-src", idx.includes("frame-src https:"));
  console.log(`broadcast_v55: ${pass}/${pass} passed`);
})().catch((e) => { console.error(e); process.exit(1); });
