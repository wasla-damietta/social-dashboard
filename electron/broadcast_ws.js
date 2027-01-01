/* v0.1.55 — خادم WebSocket للتحكم في البث من تطبيق/ريموت آخر على
   نفس الشبكة، من غير أي مكتبات خارجية. البروتوكول بسيط وموثق في
   الواجهة: اتصال ws://IP:PORT/?t=TOKEN ثم رسائل نصية JSON زي
   {"cmd":"scene-camera"} أو نص عادي scene-camera. الأوامر بتتجمع
   والواجهة بتسحبها وتنفذها، وحالة البث بتتبعت لكل المتصلين.
   ده مش بروتوكول obs-websocket نفسه؛ التحكم في OBS الخارجي محتاج
   obs-websocket شغال عنده وكلمة سره. */
const http = require("node:http");
const crypto = require("node:crypto");
const os = require("node:os");

function lanAddress() {
  for (const list of Object.values(os.networkInterfaces()))
    for (const n of list || []) if (n.family === "IPv4" && !n.internal) return n.address;
  return "127.0.0.1";
}
function encodeFrame(text) {
  const data = Buffer.from(text, "utf8");
  let head;
  if (data.length < 126) { head = Buffer.from([0x81, data.length]); }
  else if (data.length < 65536) { head = Buffer.alloc(4); head[0] = 0x81; head[1] = 126; head.writeUInt16BE(data.length, 2); }
  else { head = Buffer.alloc(10); head[0] = 0x81; head[1] = 127; head.writeBigUInt64BE(BigInt(data.length), 2); }
  return Buffer.concat([head, data]);
}
function createBroadcastWs() {
  let server = null, token = "", queue = [];
  const clients = new Set();
  function handleData(socket, buf) {
    let off = 0;
    while (off + 2 <= buf.length) {
      const op = buf[off] & 0x0f;
      const masked = (buf[off + 1] & 0x80) !== 0;
      let len = buf[off + 1] & 0x7f, pos = off + 2;
      if (len === 126) { if (pos + 2 > buf.length) return; len = buf.readUInt16BE(pos); pos += 2; }
      else if (len === 127) { if (pos + 8 > buf.length) return; len = Number(buf.readBigUInt64BE(pos)); pos += 8; }
      let mask = null;
      if (masked) { if (pos + 4 > buf.length) return; mask = buf.subarray(pos, pos + 4); pos += 4; }
      if (pos + len > buf.length) return;
      const payload = Buffer.from(buf.subarray(pos, pos + len));
      if (mask) for (let i = 0; i < payload.length; i++) payload[i] ^= mask[i % 4];
      off = pos + len;
      if (op === 8) { socket.end(); return; }
      if (op === 9) { socket.write(Buffer.from([0x8a, 0])); continue; }
      if (op !== 1) continue;
      const text = payload.toString("utf8").slice(0, 500);
      let cmd = text.trim();
      try { const j = JSON.parse(text); cmd = String(j.cmd || j.command || "").trim(); } catch (e) {}
      if (/^[a-z0-9:_-]{1,60}$/i.test(cmd)) {
        queue.push(cmd);
        socket.write(encodeFrame(JSON.stringify({ ok: true, queued: cmd })));
      } else socket.write(encodeFrame(JSON.stringify({ ok: false, error: "unknown command format" })));
    }
  }
  return {
    async start() {
      if (server) return { ok: true, url: `ws://${lanAddress()}:${server.address().port}/?t=${token}`, token, clients: clients.size };
      token = crypto.randomBytes(12).toString("hex"); queue = [];
      server = http.createServer((req, res) => { res.writeHead(426); res.end("websocket only"); });
      server.on("upgrade", (req, socket) => {
        const u = new URL(req.url, "http://x");
        const key = req.headers["sec-websocket-key"];
        if (u.searchParams.get("t") !== token || !key) { socket.write("HTTP/1.1 403 Forbidden\r\n\r\n"); socket.destroy(); return; }
        const accept = crypto.createHash("sha1")
          .update(key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64");
        socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n" +
          `Sec-WebSocket-Accept: ${accept}\r\n\r\n`);
        clients.add(socket);
        socket.write(encodeFrame(JSON.stringify({ ok: true, hello: "Social Counter broadcast control",
          commands: ["scene-camera", "scene-media", "scene-both", "scene-break", "alert", "mute", "transition-fade", "transition-slide", "transition-zoom", "transition-wipe"] })));
        let rest = Buffer.alloc(0);
        socket.on("data", (chunk) => { rest = Buffer.concat([rest, chunk]); const before = rest.length; handleData(socket, rest); rest = Buffer.alloc(0); void before; });
        const drop = () => clients.delete(socket);
        socket.on("close", drop); socket.on("error", drop);
      });
      await new Promise((resolve) => server.listen(0, "0.0.0.0", resolve));
      return { ok: true, url: `ws://${lanAddress()}:${server.address().port}/?t=${token}`, token, clients: 0 };
    },
    poll() { const q = queue; queue = []; return q; },
    broadcast(state) {
      const frame = encodeFrame(JSON.stringify({ state }));
      for (const c of clients) try { c.write(frame); } catch (e) {}
      return clients.size;
    },
    status() { return { running: Boolean(server), clients: clients.size,
      url: server ? `ws://${lanAddress()}:${server.address().port}/?t=${token}` : "" }; },
    async stop() {
      for (const c of clients) try { c.destroy(); } catch (e) {}
      clients.clear();
      if (server) await new Promise((r) => server.close(r));
      server = null; token = ""; queue = [];
      return { ok: true };
    },
  };
}
module.exports = { createBroadcastWs, encodeFrame };
