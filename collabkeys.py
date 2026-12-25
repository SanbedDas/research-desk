"""Who this desk is, and the cryptography for shared projects (collab.py). Built on established libraries only:
`cryptography` (Ed25519 signatures, X25519 key agreement, HKDF, AES-GCM) and `spake2` (password-authenticated key
exchange for invitation codes).

Each desk has a device identity: an Ed25519 key that signs everything it says, and an X25519 key that others encrypt
to. The private keys stay on this computer, in the macOS Keychain (Windows Credential Manager, Linux Secret Service
through `keyring`); only if neither exists do they go in a file only you can read. A name or an id is never proof of
who someone is: a signature by the device key is."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys

SERVICE = "research-desk-collab"
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford base32: no I, L, O or U to misread
_CACHE = {}


def available():
    try:
        import cryptography  # noqa: F401,PLC0415
        import spake2  # noqa: F401,PLC0415
        return True
    except ImportError:
        return False


def b64(b):
    return base64.b64encode(b).decode()


def unb64(s):
    return base64.b64decode(s)


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def device_id(ed_pub):
    return base64.b32encode(hashlib.sha256(ed_pub).digest()).decode().lower()[:20]


def fingerprint(ed_pub):
    h = hashlib.sha256(ed_pub).hexdigest()[:24].upper()
    return " ".join(h[i:i + 4] for i in range(0, 24, 4))


# ---------------------------------------------------------------- where the private keys are kept
def _account(data_dir):
    return "device-" + hashlib.sha1(os.path.realpath(data_dir).encode()).hexdigest()[:10]


def _file_store(data_dir):
    return os.path.join(data_dir, "collab", "identity.key")


MAC_SERVICE = "research-desk-device-key"  # macOS: an item made by Apple's security tool, which reads it without asking


def _mac(args, stdin=None):
    """Apple's security tool, with a time limit: the Keychain must never hold up the desk (a dialog nobody answers)."""
    try:
        return subprocess.run(["security"] + args, input=stdin, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _secret_get(data_dir):
    acct = _account(data_dir)
    if os.environ.get("RESEARCH_DESK_KEYSTORE") != "file":
        if sys.platform == "darwin":
            r = _mac(["find-generic-password", "-s", MAC_SERVICE, "-a", acct, "-w"])
            if r and r.returncode == 0 and r.stdout.strip().startswith("b64:"):
                return base64.b64decode(r.stdout.strip()[4:]).decode(), "keychain"
        else:
            try:
                import keyring  # noqa: PLC0415
                v = keyring.get_password(SERVICE, acct)
                if v:
                    return v, "keychain"
            except Exception:  # noqa: BLE001  (no keyring, or no backend)
                pass
    try:
        with open(_file_store(data_dir), encoding="utf-8") as f:
            return f.read().strip(), "file"
    except OSError:
        return None, None


def _secret_put(data_dir, value):
    acct = _account(data_dir)
    if os.environ.get("RESEARCH_DESK_KEYSTORE") != "file":
        if sys.platform == "darwin":
            # security's interactive mode reads the command from a pipe: the key never appears on a command line
            r = _mac(["-i"], "add-generic-password -U -s %s -a %s -l \"Research Desk device key\" -w b64:%s\n"
                     % (MAC_SERVICE, acct, base64.b64encode(value.encode()).decode()))
            if r and r.returncode == 0 and _secret_get(data_dir) == (value, "keychain"):
                return "keychain"
        else:
            try:
                import keyring  # noqa: PLC0415
                keyring.set_password(SERVICE, acct, value)
                if keyring.get_password(SERVICE, acct) == value:
                    return "keychain"
            except Exception:  # noqa: BLE001
                pass
    path = _file_store(data_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value)
    os.replace(path + ".tmp", path)
    return "file"


class Identity:
    def __init__(self, ed_priv, x_priv, user_id, store):
        from cryptography.hazmat.primitives import serialization as ser  # noqa: PLC0415
        self.ed, self.x, self.user_id, self.store = ed_priv, x_priv, user_id, store
        raw = (ser.Encoding.Raw, ser.PublicFormat.Raw)
        self.ed_pub = ed_priv.public_key().public_bytes(*raw)
        self.x_pub = x_priv.public_key().public_bytes(*raw)
        self.device = device_id(self.ed_pub)
        self.fingerprint = fingerprint(self.ed_pub)

    def public(self, name="", device_name=""):
        return {"user": self.user_id, "device": self.device, "ed": b64(self.ed_pub), "x": b64(self.x_pub),
                "name": name, "device_name": device_name}

    def sign(self, obj):
        body = {k: v for k, v in obj.items() if k != "sig"}
        return dict(body, sig=b64(self.ed.sign(canon(body))))


def identity(data_dir):
    """This desk's identity, made the first time it is needed."""
    if data_dir in _CACHE:
        return _CACHE[data_dir]
    from cryptography.hazmat.primitives.asymmetric import ed25519, x25519  # noqa: PLC0415
    from cryptography.hazmat.primitives import serialization as ser  # noqa: PLC0415
    secret, store = _secret_get(data_dir)
    if secret and store == "file" and os.environ.get("RESEARCH_DESK_KEYSTORE") != "file":
        # kept in a file because no secure store worked before: move it there now if one does
        if _secret_put(data_dir, secret) == "keychain":
            try:
                os.remove(_file_store(data_dir))
            except OSError:
                pass
            store = "keychain"
    if secret:
        d = json.loads(secret)
        ed = ed25519.Ed25519PrivateKey.from_private_bytes(unb64(d["ed"]))
        x = x25519.X25519PrivateKey.from_private_bytes(unb64(d["x"]))
        user = d["user"]
    else:
        ed, x = ed25519.Ed25519PrivateKey.generate(), x25519.X25519PrivateKey.generate()
        user = "rd-" + base64.b32encode(secrets.token_bytes(10)).decode().lower()
        raw = (ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
        store = _secret_put(data_dir, json.dumps({"ed": b64(ed.private_bytes(*raw)), "x": b64(x.private_bytes(*raw)),
                                                  "user": user}))
    _CACHE[data_dir] = Identity(ed, x, user, store)
    return _CACHE[data_dir]


def forget(data_dir):
    _CACHE.pop(data_dir, None)


# ---------------------------------------------------------------- signatures
def verify(obj, ed_pub_b64):
    """True if obj["sig"] is a valid signature of the rest of obj by this Ed25519 key."""
    from cryptography.exceptions import InvalidSignature  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: PLC0415
    try:
        sig = unb64(obj["sig"])
        body = {k: v for k, v in obj.items() if k != "sig"}
        ed25519.Ed25519PublicKey.from_public_bytes(unb64(ed_pub_b64)).verify(sig, canon(body))
        return True
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False


# ---------------------------------------------------------------- encryption
def hkdf(secret, info, length=32, salt=None):
    from cryptography.hazmat.primitives import hashes  # noqa: PLC0415
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: PLC0415
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info.encode() if isinstance(info, str) else info).derive(secret)


def seal(key, data, aad=b""):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: PLC0415
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad)


def open_(key, blob, aad=b""):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: PLC0415
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad)


def envelope(x_pub_b64, data, context):
    """data encrypted so only the holder of this X25519 key can read it (ephemeral key agreement, HKDF, AES-GCM)."""
    from cryptography.hazmat.primitives import serialization as ser  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import x25519  # noqa: PLC0415
    eph = x25519.X25519PrivateKey.generate()
    epk = eph.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    shared = eph.exchange(x25519.X25519PublicKey.from_public_bytes(unb64(x_pub_b64)))
    key = hkdf(shared, "rd-envelope|" + context, salt=epk + unb64(x_pub_b64))
    return b64(epk + seal(key, data, context.encode()))


def unenvelope(ident, blob_b64, context):
    from cryptography.hazmat.primitives.asymmetric import x25519  # noqa: PLC0415
    blob = unb64(blob_b64)
    epk = blob[:32]
    shared = ident.x.exchange(x25519.X25519PublicKey.from_public_bytes(epk))
    key = hkdf(shared, "rd-envelope|" + context, salt=epk + ident.x_pub)
    return open_(key, blob[32:], context.encode())


def new_key():
    return os.urandom(32)


# ---------------------------------------------------------------- invitation codes
def new_code():
    """RD-XXXX-XXXX: 40 random bits. The first four characters name the mailbox on the signalling service; the whole
    code is the SPAKE2 password, so the service (which sees the mailbox) still cannot guess the rest offline."""
    chars = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return "RD-%s-%s" % (chars[:4], chars[4:])


def norm_code(code):
    c = re.sub(r"[\s\-_]", "", str(code or "").upper())
    if c.startswith("RD"):
        c = c[2:]
    c = c.replace("O", "0").replace("I", "1").replace("L", "1").replace("U", "V")
    if len(c) != 8 or any(ch not in CODE_ALPHABET for ch in c):
        raise ValueError("That is not a Research Desk code. It looks like RD-82K9-PQ4M.")
    return "RD-%s-%s" % (c[:4], c[4:])


def mailbox(code):
    return "inv-" + hashlib.sha256(("rd-mailbox|" + code[3:7]).encode()).hexdigest()[:16]


class Pake:
    """One side of SPAKE2 on an invitation code. side 'A' joins, 'B' is the owner."""

    def __init__(self, code, side):
        from spake2 import SPAKE2_A, SPAKE2_B  # noqa: PLC0415
        cls = SPAKE2_A if side == "A" else SPAKE2_B
        self.side = side
        self.s = cls(code.encode(), idA=b"rd-joiner", idB=b"rd-owner")
        self.msg = self.s.start()
        self.key = None

    def finish(self, other_msg):
        k = self.s.finish(other_msg)
        self.key = hkdf(k, "rd-invite-enc")
        self.confirm_key = hkdf(k, "rd-invite-confirm")
        return self.key

    def confirm(self, side):
        return hmac.new(self.confirm_key, ("confirm|" + side).encode(), hashlib.sha256).hexdigest()

    def check(self, side, value):
        return hmac.compare_digest(self.confirm(side), str(value or ""))
