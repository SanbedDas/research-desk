"""Shared projects with a code: one owner, collaborators with their own local copies, synced over the internet.

How it fits together (see COLLABORATION.md for the whole design):
* collabkeys.py: this desk's identity and the cryptography. collabnet.py: signalling and WebRTC data channels.
  collabsync.py: the project folder, its manifest, change events and applying them.
* The owner signs the member list (the roster): who is in, with which role, and the project key for each member,
  encrypted to that member. Every desk keeps the newest roster the owner signed and enforces it: changes from a
  viewer, or from someone not in it, are refused on arrival, and only members can open a channel. Each change of
  membership makes a new project key.
* Inviting: the owner makes a code (RD-XXXX-XXXX). The person joining types it; the two desks run SPAKE2 on it through
  the signalling service, which proves both know the code and gives them a key to exchange their identities. The
  owner then sees the request, with the person's name and key fingerprint, and approves it with a role. Wrong codes
  are counted: three, and the invitation is gone. Codes expire and work once.
* Syncing: each change is an event signed by the desk that made it, numbered per desk. When two desks meet they
  exchange what they have (a version vector) and send each other the events and file contents the other lacks, all
  encrypted with the project key inside WebRTC's own encryption. Events are kept in the database, so changes made
  while the other desk is offline wait and go out when it comes back.
* Activity: the same events make the activity list and the notifications, grouped per person and project.

Everything runs on one engine thread; the pages call into it with Engine.call."""
import collections
import json
import os
import queue
import re
import secrets
import struct
import threading
import time
import traceback

import collabkeys as K
import collabsync as CS
import storage
import writer

ROLES = ("viewer", "editor")
WRITERS = ("owner", "editor")
INVITE_HOURS = 24
MAX_TRIES = 5  # attempts on one invitation code; then it is cancelled (each attempt is one guess, at most)
CHUNK = 48 * 1024
SCHEMA = CS.SCHEMA + """
CREATE TABLE IF NOT EXISTS collab_projects(id TEXT PRIMARY KEY, pid TEXT DEFAULT '', name TEXT, owner TEXT, owner_ed TEXT,
  roster TEXT, keys TEXT DEFAULT '{}', state TEXT DEFAULT 'active', created TEXT, last_sync TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS collab_invites(code TEXT PRIMARY KEY, project TEXT, box TEXT, created TEXT, expires REAL,
  used TEXT DEFAULT '', revoked INTEGER DEFAULT 0, fails INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS collab_requests(id TEXT PRIMARY KEY, project TEXT, code TEXT, info TEXT, at TEXT,
  status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS collab_joins(id TEXT PRIMARY KEY, code TEXT, box TEXT, owner TEXT DEFAULT '{}',
  status TEXT, at TEXT, project TEXT DEFAULT '', error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS collab_events(project TEXT, device TEXT, seq INTEGER, data TEXT, applied INTEGER DEFAULT 0,
  at TEXT, PRIMARY KEY(project, device, seq));
CREATE TABLE IF NOT EXISTS collab_peers(project TEXT, device TEXT, vv TEXT DEFAULT '{}', seen TEXT DEFAULT '',
  synced TEXT DEFAULT '', PRIMARY KEY(project, device));
CREATE TABLE IF NOT EXISTS collab_outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, body TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS collab_activity(id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, at TEXT, device TEXT,
  who TEXT, kind TEXT, path TEXT DEFAULT '', n INTEGER DEFAULT 1, extra TEXT DEFAULT '', read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS collab_conflicts(id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, path TEXT, copy TEXT,
  at TEXT, resolved INTEGER DEFAULT 0);
"""
ENGINE = None


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _j(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def available():
    try:
        import aiortc  # noqa: F401,PLC0415
        import websockets  # noqa: F401,PLC0415
        return K.available()
    except ImportError:
        return False


class Engine:
    def __init__(self, db, data_dir, load_config, who, log=print, notify=None):
        self.db, self.data_dir, self.load_config, self.who, self.log = db, data_dir, load_config, who, log
        self.notify = notify or (lambda t, b: None)
        self.ident = K.identity(data_dir)
        self.q = queue.Queue()
        self.net = None
        self.online = set()
        self.pakes = {}      # owner: (box, device) -> (Pake, code, time); joiner: join id -> Pake
        self.watcher = CS.Watcher()
        self.wants = {}      # sha -> (time, device asked)
        self.incoming = {}   # (device, sha) -> {"f": file, "next": i, "n": n, "path": tmp, "project": id}
        self.uploads = []    # [device, project, sha, offset, size]
        self.sent_vv = set()
        self.batch = {}      # (project, device) -> [time, kinds...] for one desktop notification
        self.fresh = {}      # project -> events made here or received, still to pass on to the peers online
        self.changed = []    # [(n, Write project id, path)] files changed by collaborators, for the open editor
        self.change_n = 0
        self.refused = set()  # (project, device) whose refused changes were already logged
        self.thread = threading.Thread(target=self._run, daemon=True, name="collab")
        self.con = None
        self.allowed = {}

    # ------------------------------------------------------------ the engine thread
    def start(self):
        self.thread.start()

    def call(self, fn, *a, timeout=90):
        if threading.current_thread() is self.thread:
            return fn(*a)
        box = {"done": threading.Event()}

        def job():
            try:
                box["r"] = fn(*a)
                self.con.commit()
            except Exception as e:  # noqa: BLE001  (handed back to the caller)
                self.con.rollback()
                box["e"] = e
            box["done"].set()
        self.q.put(job)
        if not box["done"].wait(timeout):
            raise TimeoutError("Sharing is busy. Try again in a moment.")
        if "e" in box:
            raise box["e"]
        return box["r"]

    def _run(self):
        self.con = self.db()
        init(self.con)
        self._refresh_allowed()
        self.restart_net()
        last_scan = last_slow = 0
        while True:
            try:
                job = self.q.get(timeout=0.02 if self.uploads else 0.5)
            except queue.Empty:
                job = None
            try:
                if job:
                    job()
                    self._refresh_allowed()
                if self.uploads:
                    self._pump_uploads()
                t = time.time()
                if t - last_scan > 2:
                    last_scan = t
                    self._scan_all()
                if t - last_slow > 15:
                    last_slow = t
                    self._slow_tick()
                if self.fresh:
                    self._broadcast()
                self.con.commit()
            except Exception:  # noqa: BLE001  (one bad message must not stop sharing)
                self.log("collab: " + traceback.format_exc().strip().replace("\n", " | ")[-1500:])
                try:
                    self.con.rollback()
                except Exception:  # noqa: BLE001
                    pass

    def _on_net(self, kind, **kw):
        self.q.put(lambda: self._net_event(kind, kw))

    def restart_net(self):
        if self.net:
            self.net.stop()
            self.net = None
        cfg = (self.load_config().get("collab") or {})
        url = (cfg.get("signal") or "").strip()
        if url:
            import collabnet  # noqa: PLC0415
            self.net = collabnet.Net(self.ident, url, self.key_for, self._on_net, cfg.get("ice") or [], self.log)
            self.net.start()

    # ------------------------------------------------------------ rosters
    def projects(self, states=("active",)):
        return [dict(r) for r in self.con.execute("SELECT * FROM collab_projects WHERE state IN (%s)" % ",".join("?" * len(states)), states)]

    def project(self, cid):
        r = self.con.execute("SELECT * FROM collab_projects WHERE id=?", (cid,)).fetchone()
        if not r:
            raise ValueError("No such shared project.")
        return dict(r)

    @staticmethod
    def people(roster):
        return [dict(roster["owner"], role="owner")] + list(roster.get("members") or [])

    def member(self, roster, device):
        return next((m for m in self.people(roster) if m["device"] == device), None)

    def role(self, roster, device):
        m = self.member(roster, device)
        return m["role"] if m else None

    def name_of(self, p, device):
        if device == "me":
            device = self.ident.device
        roster = _j(p["roster"], {})
        m = self.member(roster, device) or (roster.get("past") or {}).get(device)
        return (m or {}).get("name") or device[:8]

    def author(self, roster, ev):
        """The Ed25519 key a change must be signed with, or None if its author may not change files. Someone removed
        or made a viewer keeps the changes they made before: the owner's signed list records how far those went."""
        m = self.member(roster, ev.get("d"))
        if m and m["role"] in WRITERS:
            return m["ed"]
        past = (roster.get("past") or {}).get(ev.get("d"))
        if past and int(ev.get("s") or 0) <= int(past.get("upto") or 0):
            return past["ed"]
        return None

    def _end_writing(self, cid, roster, m):
        """Note in the member list how far a member's accepted changes go, before they stop being able to write."""
        if m["role"] not in WRITERS:
            return
        upto = self.con.execute("SELECT MAX(seq) FROM collab_events WHERE project=? AND device=?", (cid, m["device"])).fetchone()[0] or 0
        prev = (roster.get("past") or {}).get(m["device"]) or {}
        roster.setdefault("past", {})[m["device"]] = {"ed": m["ed"], "name": m["name"], "upto": max(upto, int(prev.get("upto") or 0))}

    def key_for(self, device):
        """The Ed25519 key of a desk this one may connect to: a member of a project both are in. The network thread
        asks too, so it reads a table the engine thread keeps up to date."""
        if threading.current_thread() is self.thread:
            self._refresh_allowed()
        return self.allowed.get(device)

    def _refresh_allowed(self):
        allowed = {}
        for p in self.projects():
            r = _j(p["roster"], {})
            if self.member(r, self.ident.device):
                for m in self.people(r):
                    if m["device"] != self.ident.device:
                        allowed[m["device"]] = m["ed"]
        self.allowed = allowed

    def _keys(self, p):
        return {int(k): K.unb64(v) for k, v in (_j(p["keys"], {}) or {}).items()}

    def _sign_roster(self, p, roster, rotate=True):
        """Owner: a new roster version, with a new project key sealed to each member."""
        keys = _j(p["keys"], {}) if p else {}
        roster["v"] = int(roster.get("v", 0)) + 1
        if rotate or not keys:
            roster["epoch"] = int(roster.get("epoch", 0)) + 1
            keys[str(roster["epoch"])] = K.b64(K.new_key())
        key = K.unb64(keys[str(roster["epoch"])])
        roster["keys"] = {m["device"]: K.envelope(m["x"], key, "rd-key|%s|%d" % (roster["project"], roster["epoch"]))
                          for m in self.people(roster)}
        roster["at"] = now()
        roster = self.ident.sign({k: v for k, v in roster.items() if k != "sig"})
        return roster, keys

    def _store_roster(self, cid, roster, keys):
        self.con.execute("UPDATE collab_projects SET roster=?, keys=?, name=? WHERE id=?",
                         (json.dumps(roster), json.dumps(keys), roster["name"], cid))

    def _publish(self, p, roster, extra=None):
        """Owner: send the new roster to every member (through the durable outbox)."""
        for m in roster.get("members") or []:
            env = K.envelope(m["x"], K.canon(roster), "rd-roster|" + roster["project"])
            self._deliver(m["device"], {"k": "roster", "p": roster["project"], "env": env})
        for d in extra or ():
            pass

    def _adopt_roster(self, p, roster):
        """A roster from someone: kept if the pinned owner signed it and it is newer. Returns True if adopted."""
        old = _j(p["roster"], {})
        if roster.get("project") != p["id"] or not K.verify(roster, p["owner_ed"]) or int(roster.get("v", 0)) <= int(old.get("v", 0)):
            return False
        keys = _j(p["keys"], {}) or {}
        env = (roster.get("keys") or {}).get(self.ident.device)
        if env:
            keys[str(roster["epoch"])] = K.b64(K.unenvelope(self.ident, env, "rd-key|%s|%d" % (p["id"], roster["epoch"])))
        self._store_roster(p["id"], roster, keys)
        me = self.member(roster, self.ident.device)
        if roster.get("closed"):
            self.con.execute("UPDATE collab_projects SET state='stopped' WHERE id=?", (p["id"],))
            self._activity(p["id"], roster["owner"]["device"], "stopped", extra="The owner stopped sharing this project.")
        elif not me:
            self.con.execute("UPDATE collab_projects SET state='removed' WHERE id=?", (p["id"],))
            self._activity(p["id"], roster["owner"]["device"], "removed-you", extra="Your access was removed.")
        else:
            was = self.role(old, self.ident.device)
            if was and was != me["role"]:
                self._activity(p["id"], roster["owner"]["device"], "role", extra="Your role is now %s." % me["role"])
        self._refresh_watch()
        return True

    # ------------------------------------------------------------ owner: sharing, invitations, requests
    def share(self, wpid):
        proj = writer.get(self.con, wpid)
        writer.pdir(self.data_dir, wpid)
        r = self.con.execute("SELECT id FROM collab_projects WHERE pid=? AND state IN ('active','choose')", (wpid,)).fetchone()
        if r:
            return r["id"]
        cid = "cp-" + secrets.token_hex(8)
        me = self.ident.public(self.who(), _device_name())
        roster, keys = self._sign_roster(None, {"project": cid, "name": proj["name"], "owner": me, "members": [], "v": 0, "epoch": 0})
        self.con.execute("INSERT INTO collab_projects(id,pid,name,owner,owner_ed,roster,keys,state,created) VALUES(?,?,?,?,?,?,?,?,?)",
                         (cid, wpid, proj["name"], self.ident.device, K.b64(self.ident.ed_pub), json.dumps(roster),
                          json.dumps(keys), "active", now()))
        self._activity(cid, self.ident.device, "shared", extra="You started sharing this project.")
        return cid

    def _owned(self, cid):
        p = self.project(cid)
        if p["owner"] != self.ident.device:
            raise ValueError("Only the project's owner can do that.")
        if p["state"] != "active":
            raise ValueError("This project is not being shared.")
        return p

    def invite(self, cid, hours=INVITE_HOURS):
        self._owned(cid)
        self._need_net()
        code = K.new_code()
        box = K.mailbox(code)
        self.con.execute("INSERT INTO collab_invites(code,project,box,created,expires) VALUES(?,?,?,?,?)",
                         (code, cid, box, now(), time.time() + max(1, min(int(hours), 24 * 14)) * 3600))
        self.net.listen(box)
        return code

    def revoke_invite(self, code):
        r = self.con.execute("SELECT * FROM collab_invites WHERE code=?", (code,)).fetchone()
        if not r:
            raise ValueError("No such invitation.")
        self._owned(r["project"])
        self.con.execute("UPDATE collab_invites SET revoked=1 WHERE code=?", (code,))
        if self.net:
            self.net.unlisten(r["box"])

    def _invite_for_box(self, box):
        r = self.con.execute("SELECT * FROM collab_invites WHERE box=? AND revoked=0 AND used='' AND expires>? ORDER BY created DESC",
                             (box, time.time())).fetchone()
        return dict(r) if r else None

    def _owner_pake1(self, box, frm, body):
        inv = self._invite_for_box(box)
        if not inv:
            return
        tries = inv["fails"] + 1  # every attempt counts: a wrong guess never reaches the join step
        self.con.execute("UPDATE collab_invites SET fails=?, revoked=? WHERE code=?", (tries, int(tries >= MAX_TRIES), inv["code"]))
        if tries >= MAX_TRIES:
            self.net.unlisten(box)
            self._activity(inv["project"], self.ident.device, "invite-burned",
                           extra="Invitation %s was cancelled after %d tries. Make a new one." % (inv["code"], tries))
        P = K.Pake(inv["code"], "B")
        key = P.finish(K.unb64(body["msg"]))
        self.pakes[(box, frm)] = (P, inv["code"], time.time())
        p = self.project(inv["project"])
        info = {"owner": self.ident.public(self.who(), _device_name()), "project": p["name"]}
        self.net.send(frm, {"k": "pake2", "jid": body.get("jid"), "box": box, "msg": K.b64(P.msg), "confirm": P.confirm("B"),
                            "enc": K.b64(K.seal(key, K.canon(info), b"rd-invite"))})

    def _owner_join(self, frm, body):
        box = body.get("box")
        hit = self.pakes.pop((box, frm), None)
        inv = self.con.execute("SELECT * FROM collab_invites WHERE box=? AND used='' AND expires>? AND (revoked=0 OR fails>=?) "
                               "ORDER BY created DESC", (box, time.time(), MAX_TRIES)).fetchone()  # the last allowed try may still finish
        if not hit or not inv or hit[1] != inv["code"]:
            return
        P = hit[0]
        if not P.check("A", body.get("confirm")):
            return
        info = _j(K.open_(P.key, K.unb64(body["enc"]), b"rd-invite").decode(), {})
        me = info.get("me") or {}
        if K.device_id(K.unb64(me.get("ed", ""))) != frm or not me.get("x"):
            return
        self.con.execute("UPDATE collab_invites SET used=? WHERE code=?", (frm, inv["code"]))
        self.net.unlisten(box)
        rid = "rq-" + secrets.token_hex(6)
        me["fingerprint"] = K.fingerprint(K.unb64(me["ed"]))
        me["name"] = " ".join(str(me.get("name") or "").split())[:80] or "Someone"
        me["device_name"] = " ".join(str(me.get("device_name") or "").split())[:80]
        self.con.execute("INSERT INTO collab_requests(id,project,code,info,at) VALUES(?,?,?,?,?)",
                         (rid, inv["project"], inv["code"], json.dumps(me), now()))
        self._activity(inv["project"], frm, "request", extra="%s asks to join." % me["name"], who=me["name"])
        p = self.project(inv["project"])
        self.notify("Research Desk", "%s asks to join %s." % (me["name"], p["name"]))

    def approve(self, rid, role):
        if role not in ROLES:
            raise ValueError("Choose viewer or editor.")
        r = self.con.execute("SELECT * FROM collab_requests WHERE id=? AND status='pending'", (rid,)).fetchone()
        if not r:
            raise ValueError("No such request.")
        p = self._owned(r["project"])
        info = _j(r["info"], {})
        roster = _j(p["roster"])
        roster["members"] = [m for m in roster.get("members") or [] if m["device"] != info["device"]] + [
            {k: info.get(k, "") for k in ("user", "device", "ed", "x", "name", "device_name")} | {"role": role, "added": now()}]
        roster, keys = self._sign_roster(p, roster)
        self._store_roster(p["id"], roster, keys)
        self.con.execute("UPDATE collab_requests SET status='approved' WHERE id=?", (rid,))
        env = K.envelope(info["x"], K.canon(roster), "rd-roster|" + roster["project"])
        self._deliver(info["device"], {"k": "welcome", "p": roster["project"], "env": env})
        self._publish(p, roster)
        self._activity(p["id"], info["device"], "added", extra="%s was added as %s." % (info["name"], role), who=info["name"])
        self._refresh_watch()

    def reject(self, rid):
        r = self.con.execute("SELECT * FROM collab_requests WHERE id=? AND status='pending'", (rid,)).fetchone()
        if not r:
            raise ValueError("No such request.")
        self._owned(r["project"])
        self.con.execute("UPDATE collab_requests SET status='rejected' WHERE id=?", (rid,))
        info = _j(r["info"], {})
        self._deliver(info["device"], {"k": "rejected", "p": r["project"]})

    def set_role(self, cid, device, role):
        if role not in ROLES:
            raise ValueError("Choose viewer or editor.")
        p = self._owned(cid)
        roster = _j(p["roster"])
        m = next((m for m in roster.get("members") or [] if m["device"] == device), None)
        if not m:
            raise ValueError("That person is not in this project.")
        if m["role"] == role:
            return
        if role not in WRITERS:
            self._end_writing(cid, roster, m)
        m["role"] = role
        roster, keys = self._sign_roster(p, roster)
        self._store_roster(cid, roster, keys)
        self._publish(p, roster)
        self._activity(cid, device, "role", extra="%s is now %s." % (m["name"], role), who=m["name"])

    def remove(self, cid, device):
        p = self._owned(cid)
        if device == self.ident.device:
            raise ValueError("The owner cannot be removed.")
        roster = _j(p["roster"])
        m = next((m for m in roster.get("members") or [] if m["device"] == device), None)
        if not m:
            raise ValueError("That person is not in this project.")
        self._end_writing(cid, roster, m)
        roster["members"] = [x for x in roster["members"] if x["device"] != device]
        roster, keys = self._sign_roster(p, roster)
        self._store_roster(cid, roster, keys)
        self._publish(p, roster)
        self._deliver(device, {"k": "removed", "p": cid})
        self._activity(cid, device, "removed", extra="%s's access was removed." % m["name"], who=m["name"])
        if self.net and not self.key_for(device):
            self.net.close_peer(device)
        self._refresh_watch()

    def stop(self, cid):
        p = self._owned(cid)
        roster = _j(p["roster"])
        roster["closed"] = True
        roster, keys = self._sign_roster(p, roster, rotate=False)
        self._store_roster(cid, roster, keys)
        self._publish(p, roster)
        self.con.execute("UPDATE collab_projects SET state='stopped' WHERE id=?", (cid,))
        self.con.execute("UPDATE collab_invites SET revoked=1 WHERE project=?", (cid,))
        self._activity(cid, self.ident.device, "stopped", extra="You stopped sharing this project. Everyone keeps their copy.")
        self._refresh_watch()

    def leave(self, cid):
        p = self.project(cid)
        if p["owner"] == self.ident.device:
            raise ValueError("You own this project: stop sharing it instead.")
        self.con.execute("UPDATE collab_projects SET state='left' WHERE id=?", (cid,))
        self._deliver(p["owner"], {"k": "left", "p": cid})
        self._activity(cid, self.ident.device, "left", extra="You left this project. Your copy stays on this computer.")
        self._refresh_watch()

    # ------------------------------------------------------------ joining
    def _need_net(self):
        if not self.net:
            raise ValueError("Set up the signalling service first (the address is in Share → Settings).")
        if not self.net.connected:
            raise ValueError("Not connected to the signalling service: %s" % (self.net.error or "connecting…"))

    def join(self, code):
        code = K.norm_code(code)
        self._need_net()
        jid = "jn-" + secrets.token_hex(6)
        P = K.Pake(code, "A")
        self.pakes[jid] = P
        box = K.mailbox(code)
        self.con.execute("INSERT INTO collab_joins(id,code,box,status,at) VALUES(?,?,?,?,?)", (jid, code, box, "asking", now()))
        self.net.box(box, {"k": "pake1", "jid": jid, "msg": K.b64(P.msg)})
        return jid

    def _joiner_pake2(self, frm, body):
        j = self.con.execute("SELECT * FROM collab_joins WHERE id=? AND status='asking'", (str(body.get("jid")),)).fetchone()
        P = self.pakes.pop(str(body.get("jid")), None)
        if not j or not P:
            return
        try:
            P.finish(K.unb64(body["msg"]))
            ok = P.check("B", body.get("confirm"))
            info = _j(K.open_(P.key, K.unb64(body["enc"]), b"rd-invite").decode(), {}) if ok else {}
        except Exception:  # noqa: BLE001  (a wrong code makes the decryption fail)
            ok, info = False, {}
        owner = info.get("owner") or {}
        if not ok or K.device_id(K.unb64(owner.get("ed", ""))) != frm:
            self.con.execute("UPDATE collab_joins SET status='failed', error=? WHERE id=?",
                             ("The code is wrong, used or expired. Ask the owner for a new one.", j["id"]))
            return
        owner["fingerprint"] = K.fingerprint(K.unb64(owner["ed"]))
        owner["project"] = str(info.get("project") or "")[:200]
        self.con.execute("UPDATE collab_joins SET status='waiting', owner=? WHERE id=?", (json.dumps(owner), j["id"]))
        me = self.ident.public(self.who(), _device_name())
        self.net.send(frm, {"k": "join", "box": j["box"], "jid": j["id"], "confirm": P.confirm("A"),
                            "enc": K.b64(K.seal(P.key, K.canon({"me": me}), b"rd-invite"))})
        self._refresh_watch()

    def _joiner_welcome(self, frm, body):
        j = self.con.execute("SELECT * FROM collab_joins WHERE status='waiting' AND owner LIKE ?", ('%"device": "' + frm + '"%',)).fetchone()
        if not j:
            return
        owner = _j(j["owner"], {})
        if not K.verify(body, owner["ed"]):
            return
        roster = _j(K.unenvelope(self.ident, body["env"], "rd-roster|" + body["p"]).decode(), {})
        if not K.verify(roster, owner["ed"]) or roster.get("owner", {}).get("device") != frm or not self.member(roster, self.ident.device):
            return
        cid = roster["project"]
        key = K.unenvelope(self.ident, roster["keys"][self.ident.device], "rd-key|%s|%d" % (cid, roster["epoch"]))
        self.con.execute("INSERT OR REPLACE INTO collab_projects(id,pid,name,owner,owner_ed,roster,keys,state,created) VALUES(?,?,?,?,?,?,?,?,?)",
                         (cid, "", roster["name"], frm, owner["ed"], json.dumps(roster),
                          json.dumps({str(roster["epoch"]): K.b64(key)}), "choose", now()))
        self.con.execute("UPDATE collab_joins SET status='approved', project=? WHERE id=?", (cid, j["id"]))
        self._activity(cid, frm, "approved", extra="%s approved your request. Choose where to keep the project." % owner.get("name"),
                       who=owner.get("name"))
        self.notify("Research Desk", "%s let you into %s. Choose where to keep it." % (owner.get("name"), roster["name"]))

    def accept(self, cid, parent=""):
        """After approval: make the local copy, in the Write folder or a folder you chose."""
        p = self.project(cid)
        if p["state"] != "choose":
            raise ValueError("This project is already on this computer.")
        wpid = writer.new_id()
        if parent:
            parent = os.path.abspath(os.path.expanduser(parent))
            if not os.path.isdir(parent):
                raise ValueError("That folder does not exist.")
            d = storage.unique_dir(parent, storage.safe_name(p["name"]))
            os.makedirs(d)
            storage.register(self.data_dir, "write", wpid, d)
        else:
            d = writer.new_dir(self.data_dir, wpid, p["name"])
        self.con.execute("INSERT INTO tex_projects(id,name,main,created,updated) VALUES(?,?,?,?,?)", (wpid, p["name"], "main.tex", now(), now()))
        self.con.execute("UPDATE collab_projects SET pid=?, state='active' WHERE id=?", (wpid, cid))
        self._refresh_watch()
        return {"pid": wpid, "path": d}

    # ------------------------------------------------------------ durable messages through signalling
    def _deliver(self, device, body):
        body = dict(body, oid=secrets.token_hex(6), frm=self.ident.device, ts=int(time.time()))
        body = self.ident.sign(body)
        self.con.execute("INSERT INTO collab_outbox(device,body,created) VALUES(?,?,?)", (device, json.dumps(body), now()))
        if self.net and device in self.online:
            self.net.send(device, body)

    def _flush_outbox(self):
        if not self.net or not self.net.connected:
            return
        for r in self.con.execute("SELECT * FROM collab_outbox ORDER BY id").fetchall():
            if r["device"] in self.online:
                self.net.send(r["device"], _j(r["body"]))

    # ------------------------------------------------------------ network events
    def _net_event(self, kind, kw):
        if kind == "ready":
            for inv in self.con.execute("SELECT box FROM collab_invites WHERE revoked=0 AND used='' AND expires>?", (time.time(),)):
                self.net.listen(inv["box"])
            self._refresh_watch(force=True)
        elif kind == "presence":
            d = kw["device"]
            if kw["online"]:
                self.online.add(d)
                self._flush_outbox()
                if self.key_for(d):
                    self.net.connect_peer(d)
            else:
                self.online.discard(d)
            for p in self.projects():
                if self.member(_j(p["roster"], {}), d):
                    self.con.execute("INSERT INTO collab_peers(project,device,seen) VALUES(?,?,?) ON CONFLICT(project,device) DO UPDATE SET seen=excluded.seen",
                                     (p["id"], d, now()))
        elif kind == "boxmsg":
            if (kw["body"] or {}).get("k") == "pake1":
                self._owner_pake1(kw["box"], kw["frm"], kw["body"])
        elif kind == "msg":
            self._on_msg(kw["frm"], kw["body"] or {})
        elif kind == "peer-open":
            self._peer_open(kw["device"])
        elif kind == "peer-closed":
            self.sent_vv = {x for x in self.sent_vv if x[0] != kw["device"]}
            self.uploads = [u for u in self.uploads if u[0] != kw["device"]]
            for key in [k for k in self.incoming if k[0] == kw["device"]]:
                inc = self.incoming.pop(key)
                inc["f"].close()
        elif kind == "frame":
            self._on_frame(kw["device"], kw["data"])
        elif kind == "nobox":
            self.con.execute("UPDATE collab_joins SET status='failed', error=? WHERE box=? AND status='asking'",
                             ("No invitation with that code is waiting. It may have expired, been used or cancelled, or the "
                              "owner's Research Desk is not running. Ask the owner for a new code.", kw["box"]))

    def _on_msg(self, frm, body):
        k = body.get("k")
        if k == "pake2":
            return self._joiner_pake2(frm, body)
        if k == "join":
            return self._owner_join(frm, body)
        if k == "ack":
            self.con.execute("DELETE FROM collab_outbox WHERE device=? AND body LIKE ?", (frm, '%"oid": "' + str(body.get("oid")) + '"%'))
            return
        if not body.get("oid"):
            return
        ack = lambda: self.net.send(frm, {"k": "ack", "oid": body["oid"]})  # noqa: E731
        if k == "welcome":
            self._joiner_welcome(frm, body)
            return ack()
        r = self.con.execute("SELECT * FROM collab_projects WHERE id=?", (str(body.get("p")),)).fetchone()
        if k == "rejected":
            j = self.con.execute("SELECT * FROM collab_joins WHERE status='waiting' AND owner LIKE ?", ('%"device": "' + frm + '"%',)).fetchone()
            if j and K.verify(body, _j(j["owner"], {}).get("ed", "")):
                self.con.execute("UPDATE collab_joins SET status='rejected' WHERE id=?", (j["id"],))
            return ack()
        if not r:
            return ack()
        p = dict(r)
        if k in ("roster", "removed"):
            if frm != p["owner"] or not K.verify(body, p["owner_ed"]):
                return
            if k == "roster":
                roster = _j(K.unenvelope(self.ident, body["env"], "rd-roster|" + p["id"]).decode(), {})
                self._adopt_roster(p, roster)
            elif p["state"] in ("active", "choose"):
                self.con.execute("UPDATE collab_projects SET state='removed' WHERE id=?", (p["id"],))
                self._activity(p["id"], frm, "removed-you", extra="Your access to this project was removed. Your copy stays on this computer.")
                self.notify("Research Desk", "Your access to %s was removed." % p["name"])
                self._refresh_watch()
            return ack()
        if k == "left" and p["owner"] == self.ident.device:
            roster = _j(p["roster"])
            m = self.member(roster, frm)
            if m and m["role"] != "owner" and K.verify(body, m["ed"]):
                self.remove(p["id"], frm)
                self._activity(p["id"], frm, "left", extra="%s left the project." % m["name"], who=m["name"])
            return ack()

    def _refresh_watch(self, force=False):
        if not self.net:
            return
        devs = set()
        for p in self.projects(("active", "choose")):
            devs |= {m["device"] for m in self.people(_j(p["roster"], {}))}
        for j in self.con.execute("SELECT owner FROM collab_joins WHERE status='waiting'"):
            devs.add(_j(j["owner"], {}).get("device", ""))
        for r in self.con.execute("SELECT DISTINCT device FROM collab_outbox"):
            devs.add(r["device"])
        devs.discard("")
        if force:
            self.net.watching = set()
        self.net.watch(devs)
        for d in list(self.online):
            if self.net.peer_open(d) and not self.key_for(d):
                self.net.close_peer(d)

    # ------------------------------------------------------------ frames on the data channel
    def _send0(self, device, obj):
        self.net.send_peer(device, b"RD0" + json.dumps(obj).encode())

    def _send1(self, device, p, header, raw=b""):
        keys = self._keys(p)
        if not keys:
            return
        epoch = max(keys)
        hb = json.dumps(header).encode()
        payload = struct.pack(">I", len(hb)) + hb + raw
        pid = p["id"].encode()
        aad = pid + struct.pack(">I", epoch)
        self.net.send_peer(device, b"RD1" + bytes([len(pid)]) + pid + struct.pack(">I", epoch) + K.seal(keys[epoch], payload, aad))

    def _shared_with(self, device):
        out = []
        for p in self.projects():
            r = _j(p["roster"], {})
            if self.member(r, device) and self.member(r, self.ident.device):
                out.append(p)
        return out

    def _peer_open(self, device):
        for p in self._shared_with(device):
            self._send0(device, {"k": "hello", "p": p["id"], "rv": _j(p["roster"])["v"]})

    def _on_frame(self, device, data):
        tag = data[:3]
        if tag == b"RD0":
            m = _j(data[3:].decode("utf-8", "replace"), {})
            r = self.con.execute("SELECT * FROM collab_projects WHERE id=? AND state='active'", (str(m.get("p")),)).fetchone()
            if not r:
                return
            p = dict(r)
            roster = _j(p["roster"])
            if m.get("k") == "hello":
                if not self.member(roster, device):
                    return
                if int(m.get("rv") or 0) < roster["v"]:
                    env = K.envelope(self.member(roster, device)["x"], K.canon(roster), "rd-roster|" + p["id"])
                    self._send0(device, {"k": "roster", "p": p["id"], "env": env})
                elif int(m.get("rv") or 0) == roster["v"]:
                    self._send_vv(device, p)
            elif m.get("k") == "roster":
                new = _j(K.unenvelope(self.ident, m["env"], "rd-roster|" + p["id"]).decode(), {})
                if self._adopt_roster(p, new):
                    p = self.project(p["id"])
                    if p["state"] == "active":
                        self._send0(device, {"k": "hello", "p": p["id"], "rv": new["v"]})
            return
        if tag != b"RD1":
            return
        n = data[3]
        cid = data[4:4 + n].decode()
        epoch = struct.unpack(">I", data[4 + n:8 + n])[0]
        r = self.con.execute("SELECT * FROM collab_projects WHERE id=? AND state='active'", (cid,)).fetchone()
        if not r:
            return
        p = dict(r)
        roster = _j(p["roster"])
        if not self.member(roster, device) or not self.member(roster, self.ident.device):
            return  # not (or no longer) a member: nothing it sends is taken
        key = self._keys(p).get(epoch)
        if not key:
            return
        try:
            payload = K.open_(key, data[8 + n:], data[4:8 + n])
        except Exception:  # noqa: BLE001  (tampered or wrong key)
            return
        hl = struct.unpack(">I", payload[:4])[0]
        h = json.loads(payload[4:4 + hl])
        raw = payload[4 + hl:]
        k = h.get("k")
        if k == "vv":
            self.con.execute("INSERT INTO collab_peers(project,device,vv,synced) VALUES(?,?,?,?) ON CONFLICT(project,device) DO UPDATE SET vv=excluded.vv, synced=excluded.synced",
                             (cid, device, json.dumps(h.get("vv") or {}), now()))
            self._send_missing(device, p, h.get("vv") or {})
            if (device, cid) not in self.sent_vv:
                self._send_vv(device, p)
        elif k == "events":
            self._receive_events(device, p, h.get("events") or [])
        elif k == "want":
            for sha in (h.get("shas") or [])[:400]:
                try:
                    size = os.path.getsize(CS.blob_path(self.data_dir, sha))
                    self.uploads.append([device, cid, sha, 0, size])
                except (OSError, ValueError):
                    self._send1(device, p, {"k": "nohave", "sha": sha})
        elif k == "blob":
            self._receive_chunk(device, p, h, raw)
        elif k == "nohave":
            self.wants.pop(h.get("sha"), None)

    def _send_vv(self, device, p):
        vv = {r["device"]: r["m"] for r in self.con.execute("SELECT device, MAX(seq) m FROM collab_events WHERE project=? GROUP BY device", (p["id"],))}
        self.sent_vv.add((device, p["id"]))
        self._send1(device, p, {"k": "vv", "vv": vv})

    def _send_missing(self, device, p, their):
        rows = self.con.execute("SELECT device, seq, data FROM collab_events WHERE project=? ORDER BY device, seq", (p["id"],)).fetchall()
        out = [_j(r["data"]) for r in rows if r["seq"] > int(their.get(r["device"]) or 0)]
        for i in range(0, len(out), 200):
            self._send1(device, p, {"k": "events", "events": out[i:i + 200]})

    def _pump_uploads(self):
        budget = 4 * 1024 * 1024
        while self.uploads and budget > 0:
            u = self.uploads[0]
            device, cid, sha, off, size = u
            if not self.net.peer_open(device):
                self.uploads.pop(0)
                continue
            p = self.project(cid)
            n = max(1, -(-size // CHUNK))
            with open(CS.blob_path(self.data_dir, sha), "rb") as f:
                f.seek(off)
                chunk = f.read(CHUNK)
            self._send1(device, p, {"k": "blob", "sha": sha, "i": off // CHUNK, "n": n, "size": size}, chunk)
            budget -= len(chunk) or 1
            u[3] = off + CHUNK
            if u[3] >= size:
                self.uploads.pop(0)

    def _receive_chunk(self, device, p, h, raw):
        sha = str(h.get("sha"))
        key = (device, sha)
        if CS.has_blob(self.data_dir, sha):
            return
        inc = self.incoming.get(key)
        if h.get("i") == 0:
            if inc:
                inc["f"].close()
            tmp = CS.blob_path(self.data_dir, sha) + ".rd-part-" + device[:6]
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            inc = self.incoming[key] = {"f": open(tmp, "wb"), "next": 0, "n": int(h.get("n") or 1), "path": tmp, "project": p["id"]}
        if not inc or h.get("i") != inc["next"]:
            return
        inc["f"].write(raw)
        inc["next"] += 1
        if inc["next"] >= inc["n"]:
            inc["f"].close()
            self.incoming.pop(key, None)
            if CS.sha256_file(inc["path"]) == sha:
                os.replace(inc["path"], CS.blob_path(self.data_dir, sha))
                self.wants.pop(sha, None)
                self._apply_pending(p["id"])
            else:
                os.remove(inc["path"])
                self.log("collab: a file from %s did not match its hash; asking again" % device)
                self.wants.pop(sha, None)

    # ------------------------------------------------------------ change events
    def _receive_events(self, device, p, events):
        roster = _j(p["roster"])
        new = 0
        for ev in sorted(events, key=lambda e: (str(e.get("d")), int(e.get("s") or 0))):
            if ev.get("p") != p["id"] or ev.get("k") not in ("put", "del"):
                continue
            ed = self.author(roster, ev)
            if not ed or not K.verify(ev, ed):
                if (p["id"], ev.get("d")) in self.refused:
                    continue
                self.refused.add((p["id"], ev.get("d")))
                self.log("collab: refused a change to %s from %s (not allowed or not signed)" % (p["name"], ev.get("d")))
                continue
            if not isinstance(ev.get("path"), str) or CS.skip(ev["path"]):
                continue
            try:
                writer.safe("/x", ev["path"])
            except ValueError:
                continue
            cur = self.con.execute("INSERT OR IGNORE INTO collab_events(project,device,seq,data,applied,at) VALUES(?,?,?,?,0,?)",
                                   (p["id"], ev["d"], int(ev["s"]), json.dumps(ev), ev.get("at", "")))
            if cur.rowcount:
                new += 1
                self.fresh.setdefault(p["id"], []).append(dict(ev, _from=device))
        if new:
            self._apply_pending(p["id"])

    def _dir(self, p):
        try:
            return writer.pdir(self.data_dir, p["pid"])
        except ValueError:
            return None

    def _apply_pending(self, cid):
        p = self.project(cid)
        d = self._dir(p)
        if not d or p["state"] != "active":
            return
        writable = self.role(_j(p["roster"]), self.ident.device) in WRITERS
        rows = self.con.execute("SELECT * FROM collab_events WHERE project=? AND applied=0 ORDER BY at, device, seq", (cid,)).fetchall()
        missing = set()
        joined = p["created"] or ""  # changes from before this desk joined are history, not news
        todo, strict = [(r, _j(r["data"])) for r in rows], True
        while todo:  # passes: a change waits for the change it was based on, even one from another desk
            heads = collections.Counter((e["path"], e.get("sha")) for _, e in todo)  # versions still to be applied
            man = CS.manifest(self.con, cid)
            progress, blocked, rest = False, set(), []
            for r, ev in todo:
                if r["device"] in blocked:
                    rest.append((r, ev))
                    continue
                if strict and ev.get("base") and (man.get(ev["path"]) or {}).get("sha") != ev["base"] \
                        and heads[(ev["path"], ev["base"])] > 0:
                    blocked.add(r["device"])  # the version it was based on is still to be applied here
                    rest.append((r, ev))
                    continue
                if self._apply_one(p, d, cid, r, ev, writable, joined) == "missing":
                    blocked.add(r["device"])
                    missing.add(ev["sha"])
                    rest.append((r, ev))
                else:
                    progress = True
                    heads[(ev["path"], ev.get("sha"))] -= 1
                    man[ev["path"]] = (CS.manifest(self.con, cid).get(ev["path"])) or {}
            if not progress:
                if not strict or any(e["k"] == "put" and not CS.has_blob(self.data_dir, e["sha"]) for _, e in rest):
                    break  # files still to arrive: their arrival starts this again
                strict = False  # changes that wait on each other (an edit undone and redone): take them in time order
            todo = rest
        if missing:  # ask for every file still to come at once, not one at a time
            for _, ev in todo:
                if ev["k"] == "put" and ev.get("sha") and not CS.has_blob(self.data_dir, ev["sha"]):
                    missing.add(ev["sha"])
            self._want(p, sorted(missing)[:400])
        self.con.execute("UPDATE collab_projects SET last_sync=? WHERE id=?", (now(), cid))

    def _apply_one(self, p, d, cid, r, ev, writable, joined):
        if writable:
            self._scan(p, d, only=ev["path"])  # a change made here first becomes an event of its own
        out, extra = CS.apply(self.data_dir, self.con, cid, d, ev, lambda dev: self.name_of(p, dev), self.watcher)
        if out == "missing":
            return out
        self.con.execute("UPDATE collab_events SET applied=1 WHERE project=? AND device=? AND seq=?", (cid, r["device"], r["seq"]))
        if out == "applied" and ev["k"] == "put":
            self._note_copy(cid, ev["path"])  # another desk's conflict copy: settle it here or there
        if out in ("applied", "merged", "conflict"):
            for path in (ev["path"], extra) if out == "conflict" else (ev["path"],):
                self.change_n += 1
                self.changed = self.changed[-500:] + [(self.change_n, p["pid"], path)]
        who = self.name_of(p, ev["d"])
        news = (ev.get("at") or "") >= joined  # history from before this desk joined is applied quietly
        if out == "conflict":
            self.con.execute("INSERT INTO collab_conflicts(project,path,copy,at) VALUES(?,?,?,?)", (cid, ev["path"], extra, now()))
            if news:
                self._activity(cid, ev["d"], "conflict", ev["path"],
                               extra="You and %s both changed it. Both versions are kept: the other one is %s." % (who, extra))
        elif not news:
            pass
        elif out in ("applied", "merged", "same") and ev["d"] != self.ident.device:
            kind = ("renamed" if ev.get("mv") else "added" if not ev.get("base") else "modified") if ev["k"] == "put" else "deleted"
            if not (kind == "deleted" and self._was_rename(cid, ev)):
                self._activity(cid, ev["d"], kind, ev["path"], extra=("from " + ev["mv"]) if ev.get("mv") else "", group=True)
        elif out == "kept":
            self._activity(cid, ev["d"], "kept", ev["path"], extra="%s deleted it, but it had changed here, so it was kept." % who)
        if ev["k"] == "put" and ev["path"].lower().endswith((".tex", ".typ")):
            self._fix_main(p, d)
        return out

    def _was_rename(self, cid, ev):
        return bool(self.con.execute("SELECT 1 FROM collab_events WHERE project=? AND device=? AND data LIKE ?",
                                     (cid, ev["d"], '%"mv": ' + json.dumps(ev["path"]) + '%')).fetchone())

    def _fix_main(self, p, d):
        proj = writer.get(self.con, p["pid"])
        if not os.path.isfile(os.path.join(d, proj["main"])):
            self.con.execute("UPDATE tex_projects SET main=? WHERE id=?", (writer.find_main(d), p["pid"]))

    def _want(self, p, shas):
        shas = [s for s in shas if not (self.wants.get(s) and time.time() - self.wants[s][0] < 60)
                and not any(k[1] == s for k in self.incoming)]
        roster = _j(p["roster"])
        peers = [d for d in self.online if self.net and self.net.peer_open(d) and self.member(roster, d)]
        if not shas or not peers:
            return
        dev = secrets.choice(peers)
        for s in shas:
            self.wants[s] = (time.time(), dev)
        self._send1(dev, p, {"k": "want", "shas": shas})

    def _emit(self, p, kind, path, sha, size, base, moved=None):
        seq = (self.con.execute("SELECT MAX(seq) FROM collab_events WHERE project=? AND device=?", (p["id"], self.ident.device)).fetchone()[0] or 0) + 1
        ev = {"p": p["id"], "d": self.ident.device, "s": seq, "k": kind, "path": path, "sha": sha, "size": size, "base": base,
              "at": now()}
        if moved:
            ev["mv"] = moved
        ev = self.ident.sign(ev)
        self.con.execute("INSERT INTO collab_events(project,device,seq,data,applied,at) VALUES(?,?,?,?,1,?)",
                         (p["id"], self.ident.device, seq, json.dumps(ev), ev["at"]))
        CS.set_file(self.con, p["id"], path, sha, size, self.ident.device, ev["at"])
        self.fresh.setdefault(p["id"], []).append(ev)
        return ev

    def _scan(self, p, d, only=None):
        out = []
        for kind, path, sha, size, base, moved in self.watcher.changes(self.data_dir, self.con, p["id"], d, only):
            out.append(self._emit(p, kind, path, sha, size, base, moved))
        return out

    def _scan_all(self):
        for p in self.projects():
            if self.role(_j(p["roster"]), self.ident.device) not in WRITERS:
                continue
            d = self._dir(p)
            if d:
                self._scan(p, d)

    def _broadcast(self, skip=None):
        """Pass new events on to every member online: the ones made here and the ones received (gossip, so two
        collaborators sync through each other while the owner is away). Duplicates are ignored on arrival."""
        fresh, self.fresh = self.fresh, {}
        if not self.net:
            return
        for cid, evs in fresh.items():
            try:
                p = self.project(cid)
            except ValueError:
                continue
            roster = _j(p["roster"])
            for dev in self.online:
                if self.net.peer_open(dev) and self.member(roster, dev):
                    for i in range(0, len(evs), 200):
                        part = [e for e in evs[i:i + 200] if e.get("_from") != dev]
                        if part:
                            self._send1(dev, p, {"k": "events", "events": [{k: v for k, v in e.items() if k != "_from"} for e in part]})

    def _slow_tick(self):
        if not self.net:
            return
        self._refresh_watch()
        self._flush_outbox()
        for d in list(self.online):
            if self.key_for(d) and not self.net.peer_open(d):
                self.net.connect_peer(d)
        for r in self.con.execute("SELECT box FROM collab_invites WHERE revoked=0 AND used='' AND expires<=?", (time.time(),)):
            self.net.unlisten(r["box"])
        for k in [k for k, v in self.pakes.items() if isinstance(v, tuple) and time.time() - v[2] > 600]:
            self.pakes.pop(k, None)
        for p in self.projects():
            pend = self.con.execute("SELECT COUNT(*) FROM collab_events WHERE project=? AND applied=0", (p["id"],)).fetchone()[0]
            if pend:
                self._apply_pending(p["id"])
            roster = _j(p["roster"])
            for d in self.online:  # anti-entropy: tell each member online what this desk has; it sends what is missing
                if self.net.peer_open(d) and self.member(roster, d):
                    self._send_vv(d, p)
        self._flush_notifications()

    # ------------------------------------------------------------ activity and notifications
    def _activity(self, cid, device, kind, path="", extra="", who=None, group=False):
        p = self.con.execute("SELECT * FROM collab_projects WHERE id=?", (cid,)).fetchone()
        who = who or (self.name_of(dict(p), device) if p else device[:8])
        if device == self.ident.device:
            who = self.who()
        if group:  # the same person changing the same file again: one line, counted
            last = self.con.execute("SELECT * FROM collab_activity WHERE project=? AND device=? AND kind=? AND path=? AND read=0 "
                                    "ORDER BY id DESC LIMIT 1", (cid, device, kind, path)).fetchone()
            if last and time.time() - time.mktime(time.strptime(last["at"], "%Y-%m-%dT%H:%M:%S")) < 1800:
                self.con.execute("UPDATE collab_activity SET n=n+1, at=? WHERE id=?", (now(), last["id"]))
                return
            b = self.batch.setdefault((cid, device), [time.time(), who, []])
            b[2].append(path)
        self.con.execute("INSERT INTO collab_activity(project,at,device,who,kind,path,extra) VALUES(?,?,?,?,?,?,?)",
                         (cid, now(), device, who, kind, path, extra))

    def _flush_notifications(self):
        for (cid, device), (t, who, paths) in list(self.batch.items()):
            if time.time() - t < 10:
                continue
            del self.batch[(cid, device)]
            p = self.con.execute("SELECT name FROM collab_projects WHERE id=?", (cid,)).fetchone()
            names = sorted(set(paths))
            what = names[0] if len(names) == 1 else "%d files" % len(names)
            self.notify("Research Desk", "%s changed %s in %s." % (who, what, p["name"] if p else "a shared project"))

    # ------------------------------------------------------------ what the pages see
    def status(self):
        cfg = self.load_config().get("collab") or {}
        joins = [dict(r) | {"owner": _j(r["owner"], {})} for r in self.con.execute(
            "SELECT * FROM collab_joins WHERE status IN ('asking','waiting','failed','rejected','approved') ORDER BY at DESC LIMIT 10")]
        return {"available": True, "signal": cfg.get("signal", ""), "connected": bool(self.net and self.net.connected),
                "error": (self.net.error if self.net else ""),
                "me": {"name": self.who(), "device": self.ident.device, "user": self.ident.user_id,
                       "fingerprint": self.ident.fingerprint, "store": self.ident.store, "device_name": _device_name()},
                "projects": [self._summary(p) for p in self.projects(("active", "choose", "removed", "stopped", "left"))],
                "joins": joins, "unread": self.con.execute("SELECT COUNT(*) FROM collab_activity WHERE read=0").fetchone()[0]}

    def _summary(self, p):
        roster = _j(p["roster"], {})
        mine = self.role(roster, self.ident.device)
        pend_in = self.con.execute("SELECT COUNT(*) FROM collab_events WHERE project=? AND applied=0", (p["id"],)).fetchone()[0]
        return {"id": p["id"], "pid": p["pid"], "name": p["name"], "state": p["state"], "role": mine,
                "owner": {k: roster.get("owner", {}).get(k) for k in ("name", "device", "device_name")},
                "members": len(roster.get("members") or []), "last_sync": p["last_sync"], "waiting": pend_in,
                "online": [m["device"] for m in self.people(roster) if m["device"] in self.online]}

    def detail(self, cid=None, wpid=None):
        if wpid:
            r = self.con.execute("SELECT id FROM collab_projects WHERE pid=? ORDER BY state='active' DESC LIMIT 1", (wpid,)).fetchone()
            if not r:
                return {"shared": False, "me": self.status()["me"], "connected": bool(self.net and self.net.connected),
                        "signal": (self.load_config().get("collab") or {}).get("signal", "")}
            cid = r["id"]
        p = self.project(cid)
        roster = _j(p["roster"], {})
        mine = self.role(roster, self.ident.device)
        peers = {r["device"]: dict(r) for r in self.con.execute("SELECT * FROM collab_peers WHERE project=?", (cid,))}
        my_max = self.con.execute("SELECT MAX(seq) FROM collab_events WHERE project=? AND device=?", (cid, self.ident.device)).fetchone()[0] or 0
        people = []
        for m in self.people(roster):
            pr = peers.get(m["device"], {})
            last = self.con.execute("SELECT MAX(at) FROM collab_events WHERE project=? AND device=?", (cid, m["device"])).fetchone()[0]
            behind = max(0, my_max - int((_j(pr.get("vv"), {}) or {}).get(self.ident.device) or 0)) if m["device"] != self.ident.device else 0
            people.append({"name": m.get("name"), "device": m["device"], "user": m.get("user"), "device_name": m.get("device_name"),
                           "role": m["role"], "me": m["device"] == self.ident.device,
                           "online": m["device"] in self.online or m["device"] == self.ident.device,
                           "connected": bool(self.net and self.net.peer_open(m["device"])),
                           "fingerprint": K.fingerprint(K.unb64(m["ed"])), "last_change": last, "seen": pr.get("seen", ""),
                           "synced": pr.get("synced", ""), "to_send": behind})
        out = {"shared": True, "id": cid, "pid": p["pid"], "name": p["name"], "state": p["state"], "role": mine,
               "owner": mine == "owner", "people": people, "path": self._dir(p) or "", "last_sync": p["last_sync"],
               "connected": bool(self.net and self.net.connected), "signal": (self.load_config().get("collab") or {}).get("signal", ""),
               "waiting": self.con.execute("SELECT COUNT(*) FROM collab_events WHERE project=? AND applied=0", (cid,)).fetchone()[0],
               "conflicts": self._open_conflicts(p),
               "activity": [dict(r) for r in self.con.execute("SELECT * FROM collab_activity WHERE project=? ORDER BY id DESC LIMIT 60", (cid,))],
               "me": self.status()["me"]}
        if mine == "owner":
            out["invites"] = [{"code": r["code"], "created": r["created"], "expires": time.strftime("%Y-%m-%dT%H:%M", time.localtime(r["expires"])),
                               "fails": r["fails"]} for r in self.con.execute(
                "SELECT * FROM collab_invites WHERE project=? AND revoked=0 AND used='' AND expires>? ORDER BY created DESC", (cid, time.time()))]
            out["requests"] = [dict(r) | {"info": _j(r["info"], {})} for r in self.con.execute(
                "SELECT * FROM collab_requests WHERE project=? AND status='pending' ORDER BY at", (cid,))]
        return out

    def activity(self, limit=80, unread=False):
        rows = self.con.execute("SELECT a.*, p.name AS project_name, p.pid FROM collab_activity a LEFT JOIN collab_projects p ON p.id=a.project "
                                + ("WHERE a.read=0 " if unread else "") + "ORDER BY a.id DESC LIMIT ?", (limit,))
        return {"items": [dict(r) for r in rows], "unread": self.con.execute("SELECT COUNT(*) FROM collab_activity WHERE read=0").fetchone()[0]}

    def mark_read(self, ids=None):
        if ids:
            self.con.execute("UPDATE collab_activity SET read=1 WHERE id IN (%s)" % ",".join("?" * len(ids)), [int(i) for i in ids])
        else:
            self.con.execute("UPDATE collab_activity SET read=1")

    def _open_conflicts(self, p):
        d, out = self._dir(p), []
        for r in self.con.execute("SELECT * FROM collab_conflicts WHERE project=? AND resolved=0", (p["id"],)).fetchall():
            try:
                gone = not d or not os.path.isfile(writer.safe(d, r["copy"]))
            except ValueError:
                gone = True
            if gone:  # someone settled it already (the copy was deleted or used)
                self.con.execute("UPDATE collab_conflicts SET resolved=1 WHERE id=?", (r["id"],))
            else:
                out.append(dict(r))
        return out

    def _note_copy(self, cid, copy):
        """Record a conflict copy (made here when saving, or arrived from another desk) so the page offers to settle it."""
        head, _, name = copy.rpartition("/")
        if not CS.OUR_COPY.search(name):
            return
        orig = (head + "/" if head else "") + CS.COPY_TAG.sub("", name)
        if not self.con.execute("SELECT 1 FROM collab_conflicts WHERE project=? AND copy=? AND resolved=0", (cid, copy)).fetchone():
            self.con.execute("INSERT INTO collab_conflicts(project,path,copy,at) VALUES(?,?,?,?)", (cid, orig, copy, now()))

    def saved_copy(self, wpid, copy):
        r = self.con.execute("SELECT id FROM collab_projects WHERE pid=? AND state='active'", (wpid,)).fetchone()
        if r:
            self._note_copy(r["id"], copy)

    def changes(self, wpid, since):
        """Files collaborators changed in this Write project since change number `since`, for the open editor."""
        r = self.con.execute("SELECT roster FROM collab_projects WHERE pid=? AND state='active'", (wpid,)).fetchone()
        return {"n": self.change_n, "paths": sorted({x[2] for x in self.changed if x[0] > since and x[1] == wpid}),
                "role": self.role(_j(r["roster"], {}), self.ident.device) if r else None}

    def conflict_copy(self, wpid, rel):
        """The name for the collaborator's version of a file you edited at the same moment (desk.py's save)."""
        r = self.con.execute("SELECT * FROM collab_projects WHERE pid=? AND state='active'", (wpid,)).fetchone()
        m = r and self.con.execute("SELECT by, at FROM collab_files WHERE project=? AND path=?", (r["id"], rel)).fetchone()
        who = self.name_of(dict(r), m["by"]) if m and m["by"] else "collaborator"
        return CS.conflict_name(rel, who, time.strftime("%Y-%m-%dT%H:%M"))

    def resolve(self, conflict_id, keep):
        """keep 'mine': the file stays, the other version's copy goes. 'theirs': the copy replaces the file."""
        r = self.con.execute("SELECT * FROM collab_conflicts WHERE id=?", (int(conflict_id),)).fetchone()
        if not r:
            raise ValueError("No such conflict.")
        p = self.project(r["project"])
        if self.role(_j(p["roster"]), self.ident.device) not in WRITERS:
            raise ValueError("Viewers cannot change shared files.")
        d = self._dir(p)
        src, dst = writer.safe(d, r["copy"]), writer.safe(d, r["path"])
        if keep == "theirs" and os.path.isfile(src):
            os.replace(src, dst)
        elif os.path.isfile(src):
            CS.put_blob_file(self.data_dir, src, CS.sha256_file(src))  # still in the version store
            os.remove(src)
        self.con.execute("UPDATE collab_conflicts SET resolved=1 WHERE id=?", (r["id"],))


def write_deleted(wpid):
    """A shared Write project was deleted here: the owner stops sharing it, a member leaves it."""
    if not ENGINE:
        return
    e = ENGINE

    def go():
        for r in e.con.execute("SELECT id, owner, state FROM collab_projects WHERE pid=?", (wpid,)).fetchall():
            if r["state"] == "active":
                (e.stop if r["owner"] == e.ident.device else e.leave)(r["id"])
    e.call(go)


def conflict_copy(wpid, rel):
    if ENGINE:
        try:
            return ENGINE.call(ENGINE.conflict_copy, wpid, rel)
        except Exception:  # noqa: BLE001
            pass
    return CS.conflict_name(rel, "collaborator", time.strftime("%Y-%m-%dT%H:%M"))


def saved_copy(wpid, copy):
    if ENGINE:
        ENGINE.call(ENGINE.saved_copy, wpid, copy)


def _device_name():
    try:
        import socket  # noqa: PLC0415
        return socket.gethostname().split(".")[0][:60]
    except OSError:
        return ""


# ---------------------------------------------------------------- the HTTP API (desk.py routes /api/collab/...)
WEB = False  # desk.py sets this in the browser version, which has no network of its own


def load_config_web():
    return WEB


STARTING = False


def start(db, data_dir, load_config, who, log, notify):
    """Start the engine in the background: loading the device keys may wait on the Keychain, the desk must not."""
    global STARTING
    if ENGINE or STARTING or not available():
        return

    def go():
        global ENGINE, STARTING
        try:
            e = Engine(db, data_dir, load_config, who, log, notify)
            e.start()
            ENGINE = e
        except Exception:  # noqa: BLE001
            log("collab: could not start: " + traceback.format_exc(limit=3))
        finally:
            STARTING = False
    STARTING = True
    threading.Thread(target=go, daemon=True, name="collab-start").start()


def api_get(parts, query):
    if not ENGINE and STARTING:
        return 200, {"available": False, "starting": True, "why": "Sharing with a code is starting (reading this desk's key)."}
    if not ENGINE:
        return 200, {"available": False, "why": "Sharing with a code needs the desktop Research Desk." if (load_config_web()) else
                     "Install the sharing packages (aiortc, websockets, spake2, cryptography): run install.sh again."}
    e = ENGINE
    if parts == ["status"]:
        return 200, e.call(e.status)
    if parts == ["project"]:
        return 200, e.call(e.detail, query.get("id"), query.get("pid"))
    if parts == ["changes"]:
        return 200, e.call(e.changes, str(query.get("pid") or ""), int(query.get("since") or 0))
    if parts == ["activity"]:
        return 200, e.call(e.activity, int(query.get("limit") or 80), query.get("unread") == "1")
    return 404, {"error": "not found"}


def api_post(parts, body, write_config):
    if not ENGINE and STARTING:
        return 400, {"error": "Sharing with a code is still starting. Try again in a moment."}
    if not ENGINE:
        return 400, {"error": "Sharing with a code needs the sharing packages: run install.sh again."}
    e = ENGINE
    a = parts[0] if parts else ""
    if a == "settings":
        url = str(body.get("signal") or "").strip()
        if url and not re.match(r"^wss?://[^\s]+$", url):
            return 400, {"error": "The signalling address starts with wss:// (or ws:// for a test on this computer)."}
        cfg = dict(e.load_config().get("collab") or {})
        cfg["signal"] = url
        if isinstance(body.get("ice"), list):
            cfg["ice"] = body["ice"][:6]
        write_config({"collab": cfg})
        e.call(e.restart_net)
        return 200, {"ok": True}
    fns = {"share": lambda: {"id": e.share(str(body.get("pid") or ""))},
           "invite": lambda: {"code": e.invite(str(body.get("id") or ""), body.get("hours") or INVITE_HOURS)},
           "revoke-invite": lambda: e.revoke_invite(str(body.get("code") or "")),
           "approve": lambda: e.approve(str(body.get("request") or ""), str(body.get("role") or "editor")),
           "reject": lambda: e.reject(str(body.get("request") or "")),
           "role": lambda: e.set_role(str(body.get("id") or ""), str(body.get("device") or ""), str(body.get("role") or "")),
           "remove": lambda: e.remove(str(body.get("id") or ""), str(body.get("device") or "")),
           "stop": lambda: e.stop(str(body.get("id") or "")),
           "leave": lambda: e.leave(str(body.get("id") or "")),
           "join": lambda: {"join": e.join(str(body.get("code") or ""))},
           "accept": lambda: e.accept(str(body.get("id") or ""), str(body.get("folder") or "")),
           "read": lambda: e.mark_read(body.get("ids")),
           "resolve": lambda: e.resolve(body.get("conflict"), str(body.get("keep") or "mine"))}
    if a not in fns:
        return 404, {"error": "not found"}
    out = e.call(fns[a])
    return 200, dict(out or {}, ok=True)
