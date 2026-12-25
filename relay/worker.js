// The signalling service for Research Desk shared projects, on Cloudflare Workers (a Durable Object holds the
// connections). The same protocol as relay/signal_dev.py; see the description there and COLLABORATION.md.
//
// It forwards short messages between desks that have proved who they are (an Ed25519 signature of a fresh
// challenge) and keeps nothing: no accounts, no files, no keys. What it forwards about a project is signed and
// encrypted by the desks themselves, so it cannot read, change or invent any of it. It does see which desks are
// online and which talk to each other.
//
// Deploy: see COLLABORATION.md (npx wrangler deploy). Optional TURN: set TURN_KEY_ID and TURN_KEY_API_TOKEN
// (Cloudflare Realtime TURN) as secrets; without them desks get STUN only.

const MAX_MSG = 256 * 1024;
const BOX_RATE = 10; // box messages one connection may send per minute (invitation guessing)
const STUN = [{ urls: ["stun:stun.cloudflare.com:3478", "stun:stun.l.google.com:19302"] }];

export default {
  async fetch(request, env) {
    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("Research Desk signalling service. Desks connect here with a WebSocket.\n", { status: 200 });
    }
    const hub = env.HUB.get(env.HUB.idFromName("hub"));
    return hub.fetch(request);
  },
};

const B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
function base32(bytes) {
  let bits = 0, value = 0, out = "";
  for (const b of bytes) {
    value = (value << 8) | b; bits += 8;
    while (bits >= 5) { out += B32[(value >>> (bits - 5)) & 31]; bits -= 5; }
  }
  if (bits > 0) out += B32[(value << (5 - bits)) & 31];
  return out;
}
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64 = (bytes) => btoa(String.fromCharCode(...bytes));

export async function deviceId(pub) {
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", pub));
  return base32(h).toLowerCase().slice(0, 20);
}

export async function verifyAuth(edB64, sigB64, nonce) {
  try {
    const pub = unb64(edB64);
    if (pub.length !== 32) return null;
    const key = await crypto.subtle.importKey("raw", pub, { name: "Ed25519" }, false, ["verify"]);
    const ok = await crypto.subtle.verify({ name: "Ed25519" }, key, unb64(sigB64), new TextEncoder().encode("rd-signal|" + nonce));
    return ok ? await deviceId(pub) : null;
  } catch (_) {
    return null;
  }
}

export class Hub {
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
  }

  async fetch(request) {
    const [client, server] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(server); // hibernation: the object may sleep between messages
    const nonce = b64(crypto.getRandomValues(new Uint8Array(32)));
    server.serializeAttachment({ nonce, dev: null, watching: [], boxes: [], sent: [], at: Date.now() });
    server.send(JSON.stringify({ t: "challenge", nonce }));
    return new Response(null, { status: 101, webSocket: client });
  }

  // ---------------------------------------------------------------- who is connected (kept on the sockets)
  sockets() {
    return this.ctx.getWebSockets().map((ws) => ({ ws, a: ws.deserializeAttachment() || {} }));
  }
  byDevice(dev) {
    const s = this.sockets().find((x) => x.a.dev === dev);
    return s ? s.ws : null;
  }
  boxOwner(box) {
    const s = this.sockets().find((x) => x.a.dev && (x.a.boxes || []).includes(box));
    return s ? s.ws : null;
  }
  send(ws, obj) {
    try { ws.send(JSON.stringify(obj)); } catch (_) { /* gone */ }
  }
  tellWatchers(dev, online) {
    for (const { ws, a } of this.sockets()) {
      if (a.dev && a.dev !== dev && (a.watching || []).includes(dev)) this.send(ws, { t: online ? "online" : "offline", device: dev });
    }
  }

  async ice() {
    const id = this.env.TURN_KEY_ID, token = this.env.TURN_KEY_API_TOKEN;
    if (!id || !token) return STUN;
    if (this.turn && this.turn.until > Date.now()) return this.turn.servers;
    try {
      const r = await fetch(`https://rtc.live.cloudflare.com/v1/turn/keys/${id}/credentials/generate-ice-servers`, {
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ ttl: 86400 }),
      });
      const j = await r.json();
      const list = Array.isArray(j.iceServers) ? j.iceServers : j.iceServers ? [j.iceServers] : [];
      const servers = STUN.concat(list.filter((s) => s && s.urls));
      this.turn = { servers, until: Date.now() + 12 * 3600 * 1000 };
      return servers;
    } catch (_) {
      return STUN;
    }
  }

  // ---------------------------------------------------------------- messages
  async webSocketMessage(ws, raw) {
    if (typeof raw !== "string" || raw.length > MAX_MSG) return;
    let m;
    try { m = JSON.parse(raw); } catch (_) { return; }
    const a = ws.deserializeAttachment() || {};
    if (!a.dev) {
      if (m.t !== "auth" || Date.now() - a.at > 20000) { ws.close(4001, "not authenticated"); return; }
      const dev = await verifyAuth(String(m.ed || ""), String(m.sig || ""), a.nonce);
      if (!dev) { ws.close(4001, "not authenticated"); return; }
      const old = this.byDevice(dev);
      if (old && old !== ws) {
        const oa = old.deserializeAttachment() || {};
        old.serializeAttachment({ ...oa, dev: null, replaced: true }); // its close must not report the device offline
        try { old.close(4002, "connected elsewhere"); } catch (_) { /* gone */ }
      }
      a.dev = dev;
      ws.serializeAttachment(a);
      this.send(ws, { t: "ready", device: dev });
      this.tellWatchers(dev, true);
      return;
    }
    const dev = a.dev;
    switch (m.t) {
      case "send": {
        const to = String(m.to);
        const peer = this.byDevice(to);
        if (peer) this.send(peer, { t: "msg", from: dev, body: m.body });
        else this.send(ws, { t: "undelivered", to, body: m.body });
        break;
      }
      case "watch": {
        a.watching = (Array.isArray(m.devices) ? m.devices : []).slice(0, 500).map(String);
        ws.serializeAttachment(a);
        const online = new Set(this.sockets().filter((x) => x.a.dev).map((x) => x.a.dev));
        this.send(ws, { t: "presence", online: a.watching.filter((d) => online.has(d)) });
        break;
      }
      case "listen": {
        const box = String(m.box).slice(0, 40);
        if ((a.boxes || []).length < 20 && !a.boxes.includes(box)) {
          for (const { ws: o, a: oa } of this.sockets()) { // one listener per box: the latest
            if (o !== ws && (oa.boxes || []).includes(box)) { oa.boxes = oa.boxes.filter((b) => b !== box); o.serializeAttachment(oa); }
          }
          a.boxes.push(box);
          ws.serializeAttachment(a);
        }
        break;
      }
      case "unlisten": {
        a.boxes = (a.boxes || []).filter((b) => b !== String(m.box));
        ws.serializeAttachment(a);
        break;
      }
      case "box": {
        const now = Date.now();
        a.sent = (a.sent || []).filter((x) => now - x < 60000);
        if (a.sent.length >= BOX_RATE) { this.send(ws, { t: "error", error: "Too many tries. Wait a minute." }); ws.serializeAttachment(a); break; }
        a.sent.push(now);
        ws.serializeAttachment(a);
        const box = String(m.box);
        const owner = this.boxOwner(box);
        if (owner && owner !== ws) this.send(owner, { t: "boxmsg", box, from: dev, body: m.body });
        else this.send(ws, { t: "nobox", box });
        break;
      }
      case "ice":
        this.send(ws, { t: "ice", servers: await this.ice() });
        break;
      case "ping":
        this.send(ws, { t: "pong" });
        break;
    }
  }

  async webSocketClose(ws, code, reason) {
    const a = ws.deserializeAttachment() || {};
    if (a.dev && !this.sockets().some((x) => x.ws !== ws && x.a.dev === a.dev)) this.tellWatchers(a.dev, false);
    try { ws.close(code, reason); } catch (_) { /* already closed */ }
  }

  async webSocketError(ws) {
    await this.webSocketClose(ws, 1011, "error");
  }
}
