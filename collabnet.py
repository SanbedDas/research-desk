"""The network side of shared projects: one connection to the signalling service, and a WebRTC data channel to each
collaborator's desk that is online. Runs its own asyncio loop in a background thread.

* Signalling (relay/worker.js on Cloudflare, or relay/signal_dev.py): the desk proves its device key, then exchanges
  short messages: invitations, the owner's signed member list, and WebRTC offers and answers.
* Every offer and answer is signed by the sending device and checked against the key the member list gives for it.
  The offer carries the DTLS fingerprint, so the encrypted channel that follows is bound to that device: neither
  the signalling service nor a TURN relay can step in between.
* The data channel is DTLS-encrypted by WebRTC; collab.py encrypts again with the project key, so a relay only ever
  forwards ciphertext.

collab.py decides who may connect (key_for) and handles what arrives (on_event); this module only moves bytes."""
import asyncio
import json
import threading
import time

RTC_MAX_AGE = 300  # seconds an offer or answer stays valid
CHUNK = 32 * 1024


class Net:
    def __init__(self, ident, url, key_for, on_event, ice_extra=None, log=print):
        self.ident, self.url, self.key_for, self.on_event, self.log = ident, url, key_for, on_event, log
        self.ice_extra = ice_extra or []
        self.ice = []
        self.loop = None
        self.ws = None
        self.connected = False
        self.peers = {}  # device -> Peer
        self.watching = set()
        self.boxes = set()
        self.stopped = False
        self.thread = None
        self.error = ""

    # ------------------------------------------------------------ from other threads
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True, name="collab-net")
        self.thread.start()

    def stop(self):
        self.stopped = True
        if self.loop:
            self.loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self._shutdown()))

    def _call(self, coro_fn, *a):
        if self.loop and not self.stopped:
            self.loop.call_soon_threadsafe(lambda: asyncio.ensure_future(coro_fn(*a)))

    def send(self, to, body):
        self._call(self._send_ws, {"t": "send", "to": to, "body": body})

    def box(self, box, body):
        self._call(self._send_ws, {"t": "box", "box": box, "body": body})

    def listen(self, box):
        self.boxes.add(box)
        self._call(self._send_ws, {"t": "listen", "box": box})

    def unlisten(self, box):
        self.boxes.discard(box)
        self._call(self._send_ws, {"t": "unlisten", "box": box})

    def watch(self, devices):
        devices = set(devices) - {self.ident.device}
        if devices != self.watching:
            self.watching = devices
            self._call(self._send_ws, {"t": "watch", "devices": sorted(devices)})

    def connect_peer(self, device):
        self._call(self._connect_peer, device)

    def close_peer(self, device):
        self._call(self._close_peer, device)

    def send_peer(self, device, data):
        """Queue bytes for a collaborator's desk. False if there is no open channel to it."""
        p = self.peers.get(device)
        if not p or not p.open:
            return False
        self.loop.call_soon_threadsafe(p.queue.put_nowait, data)
        return True

    def peer_open(self, device):
        p = self.peers.get(device)
        return bool(p and p.open)

    # ------------------------------------------------------------ the loop
    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._main())

    async def _main(self):
        from websockets.asyncio.client import connect  # noqa: PLC0415
        delay = 2
        while not self.stopped:
            try:
                async with connect(self.url, max_size=256 * 1024, open_timeout=20, ping_interval=25) as ws:
                    m = json.loads(await ws.recv())
                    sig = self.ident.ed.sign(("rd-signal|" + m["nonce"]).encode())
                    from collabkeys import b64  # noqa: PLC0415
                    await ws.send(json.dumps({"t": "auth", "ed": b64(self.ident.ed_pub), "sig": b64(sig)}))
                    m = json.loads(await ws.recv())
                    if m.get("t") != "ready":
                        raise ConnectionError("The signalling service did not accept this desk.")
                    self.ws, self.connected, self.error, delay = ws, True, "", 2
                    await ws.send(json.dumps({"t": "ice"}))
                    if self.watching:
                        await ws.send(json.dumps({"t": "watch", "devices": sorted(self.watching)}))
                    for b in self.boxes:
                        await ws.send(json.dumps({"t": "listen", "box": b}))
                    self.on_event("ready")
                    async for raw in ws:
                        await self._on_ws(json.loads(raw))
            except Exception as e:  # noqa: BLE001  (network trouble of any kind: wait and try again)
                self.error = str(e) or type(e).__name__
            self.ws, self.connected = None, False
            if self.stopped:
                break
            self.on_event("signal-lost")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    async def _shutdown(self):
        for d in list(self.peers):
            await self._close_peer(d)
        if self.ws:
            await self.ws.close()

    async def _send_ws(self, obj):
        if self.ws is not None:
            try:
                await self.ws.send(json.dumps(obj))
            except Exception:  # noqa: BLE001  (the reconnect loop takes over)
                pass

    async def _on_ws(self, m):
        t = m.get("t")
        if t == "ice":
            self.ice = (m.get("servers") or []) + self.ice_extra
        elif t == "msg":
            body = m.get("body") or {}
            if isinstance(body, dict) and body.get("k") == "rtc":
                await self._on_rtc(m.get("from"), body)
            else:
                self.on_event("msg", frm=m.get("from"), body=body)
        elif t == "boxmsg":
            self.on_event("boxmsg", box=m.get("box"), frm=m.get("from"), body=m.get("body") or {})
        elif t == "presence":
            for d in m.get("online") or []:
                self.on_event("presence", device=d, online=True)
        elif t in ("online", "offline"):
            self.on_event("presence", device=m.get("device"), online=t == "online")
            if t == "offline":
                p = self.peers.get(m.get("device"))
                if p and not p.open:
                    await self._close_peer(m.get("device"))
        elif t == "undelivered":
            self.on_event("undelivered", to=m.get("to"), body=m.get("body"))
        elif t == "nobox":
            self.on_event("nobox", box=m.get("box"))

    # ------------------------------------------------------------ WebRTC
    def _config(self):
        from aiortc import RTCConfiguration, RTCIceServer  # noqa: PLC0415
        servers = []
        for s in self.ice:
            urls = s.get("urls")
            if urls:
                servers.append(RTCIceServer(urls=urls, username=s.get("username"), credential=s.get("credential")))
        return RTCConfiguration(iceServers=servers)

    def _signed(self, kind, to, sdp=""):
        return self.ident.sign({"k": "rtc", "kind": kind, "from": self.ident.device, "to": to, "sdp": sdp, "ts": int(time.time())})

    async def _connect_peer(self, device):
        if device == self.ident.device or not self.key_for(device):
            return
        p = self.peers.get(device)
        if p and (p.open or time.time() - p.started < 45):
            return
        if p:
            await self._close_peer(device)
        if self.ident.device > device:  # the smaller id makes the offer; ask it to
            await self._send_ws({"t": "send", "to": device, "body": self._signed("want", device)})
            return
        p = self.peers[device] = Peer(self, device)
        p.dc = p.pc.createDataChannel("rd", ordered=True)
        p.wire()
        await p.pc.setLocalDescription(await p.pc.createOffer())
        await self._send_ws({"t": "send", "to": device, "body": self._signed("offer", device, p.pc.localDescription.sdp)})

    async def _on_rtc(self, frm, body):
        from aiortc import RTCSessionDescription  # noqa: PLC0415
        from collabkeys import verify  # noqa: PLC0415
        key = self.key_for(frm)
        if not key or body.get("from") != frm or body.get("to") != self.ident.device or not verify(body, key) \
                or abs(time.time() - int(body.get("ts") or 0)) > RTC_MAX_AGE:
            self.log("collab: refused a connection offer from %s" % frm)
            return
        kind = body.get("kind")
        if kind == "want":
            await self._connect_peer(frm)
        elif kind == "offer":
            if frm in self.peers:
                await self._close_peer(frm)
            p = self.peers[frm] = Peer(self, frm)

            @p.pc.on("datachannel")
            def on_dc(dc):
                p.dc = dc
                p.wire()
            await p.pc.setRemoteDescription(RTCSessionDescription(body["sdp"], "offer"))
            await p.pc.setLocalDescription(await p.pc.createAnswer())
            await self._send_ws({"t": "send", "to": frm, "body": self._signed("answer", frm, p.pc.localDescription.sdp)})
        elif kind == "answer":
            p = self.peers.get(frm)
            if p and p.pc.signalingState == "have-local-offer":
                await p.pc.setRemoteDescription(RTCSessionDescription(body["sdp"], "answer"))

    async def _close_peer(self, device):
        p = self.peers.pop(device, None)
        if p:
            was = p.open
            p.open = False
            if p.sender:
                p.sender.cancel()
            try:
                await p.pc.close()
            except Exception:  # noqa: BLE001
                pass
            if was:
                self.on_event("peer-closed", device=device)


class Peer:
    def __init__(self, net, device):
        from aiortc import RTCPeerConnection  # noqa: PLC0415
        self.net, self.device = net, device
        self.pc = RTCPeerConnection(net._config())
        self.dc = None
        self.open = False
        self.queue = asyncio.Queue()
        self.sender = None
        self.started = time.time()

        @self.pc.on("connectionstatechange")
        async def changed():
            if self.pc.connectionState in ("failed", "closed") and net.peers.get(device) is self:
                await net._close_peer(device)

    def wire(self):
        dc = self.dc

        @dc.on("open")
        def opened():
            self.open = True
            self.sender = asyncio.ensure_future(self._drain())
            self.net.on_event("peer-open", device=self.device)

        @dc.on("message")
        def message(msg):
            if isinstance(msg, (bytes, bytearray)):
                self.net.on_event("frame", device=self.device, data=bytes(msg))

        @dc.on("close")
        def closed():
            asyncio.ensure_future(self.net._close_peer(self.device))
        if dc.readyState == "open":
            opened()

    async def _drain(self):
        while True:
            data = await self.queue.get()
            while self.dc.bufferedAmount > 2 * 1024 * 1024:
                await asyncio.sleep(0.02)
            self.dc.send(data)
