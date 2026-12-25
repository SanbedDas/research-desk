"""The signalling service for shared projects, as a small local server (the same protocol as relay/worker.js, which
runs it on Cloudflare). Use it for testing, or on a machine both desks can reach.

  python3 relay/signal_dev.py [--port 8787]        then set "collab": {"signal": "ws://HOST:8787"} in config.json

It forwards short messages between desks that have proved who they are, and keeps nothing: no accounts, no files, no
keys. Everything it forwards about a project is signed and encrypted by the desks themselves.

Protocol (JSON text frames):
  server  {"t":"challenge","nonce":B64}
  client  {"t":"auth","ed":B64 Ed25519 public key,"sig":B64 signature of "rd-signal|"+nonce}
  server  {"t":"ready","device":ID}                ID = first 20 chars of base32(sha256(public key)), lower case
  client  {"t":"send","to":ID,"body":{...}}        -> {"t":"msg","from":ID,"body":{...}}   or {"t":"undelivered","to":ID}
  client  {"t":"watch","devices":[ID...]}          -> {"t":"presence","online":[ID...]}, later {"t":"online"|"offline","device":ID}
  client  {"t":"listen"|"unlisten","box":BOX}      an owner waits for answers to an invitation
  client  {"t":"box","box":BOX,"body":{...}}       -> to the listener {"t":"boxmsg","box":BOX,"from":ID,"body":{...}} or {"t":"nobox","box":BOX}
  client  {"t":"ice"}                              -> {"t":"ice","servers":[...]}  (STUN, and TURN when configured)
  client  {"t":"ping"}                             -> {"t":"pong"}
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import time

import websockets
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

MAX_MSG = 256 * 1024
BOX_RATE = 10  # box messages a connection may send per minute (invitation guessing)
ICE = [{"urls": ["stun:stun.cloudflare.com:3478", "stun:stun.l.google.com:19302"]}]

CONNS = {}     # device -> websocket
WATCHERS = {}  # device -> set of devices watching it
BOXES = {}     # box -> device listening


def device_id(pub):
    return base64.b32encode(hashlib.sha256(pub).digest()).decode().lower()[:20]


async def send(ws, obj):
    try:
        await ws.send(json.dumps(obj))
    except websockets.ConnectionClosed:
        pass


async def tell_watchers(dev, online):
    for w in list(WATCHERS.get(dev, ())):
        if w in CONNS:
            await send(CONNS[w], {"t": "online" if online else "offline", "device": dev})


async def handle(ws, ice):
    nonce = base64.b64encode(os.urandom(32)).decode()
    await send(ws, {"t": "challenge", "nonce": nonce})
    try:
        m = json.loads(await asyncio.wait_for(ws.recv(), 20))
        pub = base64.b64decode(m["ed"])
        ed25519.Ed25519PublicKey.from_public_bytes(pub).verify(base64.b64decode(m["sig"]), ("rd-signal|" + nonce).encode())
    except (asyncio.TimeoutError, ValueError, KeyError, TypeError, InvalidSignature, websockets.ConnectionClosed):
        await ws.close(4001, "not authenticated")
        return
    dev = device_id(pub)
    if dev in CONNS:
        await CONNS[dev].close(4002, "connected elsewhere")
    CONNS[dev] = ws
    watching, boxes, sent = set(), set(), []
    await send(ws, {"t": "ready", "device": dev})
    await tell_watchers(dev, True)
    try:
        async for raw in ws:
            if len(raw) > MAX_MSG:
                continue
            try:
                m = json.loads(raw)
            except ValueError:
                continue
            t = m.get("t")
            if t == "send":
                to = str(m.get("to"))
                if to in CONNS:
                    await send(CONNS[to], {"t": "msg", "from": dev, "body": m.get("body")})
                else:
                    await send(ws, {"t": "undelivered", "to": to, "body": m.get("body")})
            elif t == "watch":
                for d in watching:
                    WATCHERS.get(d, set()).discard(dev)
                watching = set(str(d) for d in (m.get("devices") or [])[:500])
                for d in watching:
                    WATCHERS.setdefault(d, set()).add(dev)
                await send(ws, {"t": "presence", "online": [d for d in watching if d in CONNS]})
            elif t == "listen" and len(boxes) < 20:
                box = str(m.get("box"))[:40]
                BOXES[box] = dev
                boxes.add(box)
            elif t == "unlisten":
                box = str(m.get("box"))
                if BOXES.get(box) == dev:
                    BOXES.pop(box, None)
                boxes.discard(box)
            elif t == "box":
                now = time.time()
                sent[:] = [x for x in sent if now - x < 60]
                if len(sent) >= BOX_RATE:
                    await send(ws, {"t": "error", "error": "Too many tries. Wait a minute."})
                    continue
                sent.append(now)
                box = str(m.get("box"))
                owner = BOXES.get(box)
                if owner in CONNS:
                    await send(CONNS[owner], {"t": "boxmsg", "box": box, "from": dev, "body": m.get("body")})
                else:
                    await send(ws, {"t": "nobox", "box": box})
            elif t == "ice":
                await send(ws, {"t": "ice", "servers": ice})
            elif t == "ping":
                await send(ws, {"t": "pong"})
    except websockets.ConnectionClosed:
        pass
    finally:
        if CONNS.get(dev) is ws:
            del CONNS[dev]
            await tell_watchers(dev, False)
        for d in watching:
            WATCHERS.get(d, set()).discard(dev)
        for b in boxes:
            if BOXES.get(b) == dev:
                BOXES.pop(b, None)


async def main(host, port, ice):
    async with websockets.serve(lambda ws: handle(ws, ice), host, port, max_size=MAX_MSG):
        print("signalling on ws://%s:%d" % (host, port), flush=True)
        await asyncio.Future()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--no-stun", action="store_true", help="offer no STUN servers (tests on one machine, offline)")
    a = ap.parse_args()
    asyncio.run(main(a.host, a.port, [] if a.no_stun else ICE))
