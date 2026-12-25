# Sharing a project with a code

Write a paper together, like Overleaf, without accounts or a server that holds your files. The owner makes a code;
a collaborator types it into their own Research Desk; the owner approves them; the project comes to the
collaborator's computer and the two copies stay in sync while both desks run. Everything that leaves a desk is
signed and end-to-end encrypted.

This sits beside the other ways to share (a shared folder, Git, a project file). Use it when your collaborators run
Research Desk too.

## Using it

**Owner.** Open the paper in Write → **Share** → **Share with a code**. The sharing panel opens:

- **Make a code**. It looks like `RD-82K9-PQ4M`, works once, for 24 hours, and you can cancel it. Send it any way
  you like (email, chat, aloud).
- When someone types it, **Asking to join** shows their name and key fingerprint. Ask them what their panel shows as
  theirs; if it matches, choose **Viewer** or **Editor** and **Approve**. Nobody gets anything before you approve.
- **People**: change anyone's role, or **Remove** them. **Stop sharing** ends it for everyone; each keeps their copy.
- **Files changed on two computers at once**: open both, then **Keep** one.
- **Activity**: who changed which file, and when.

**Collaborator.** Write → **Open a shared project** → **With a code** → type the code → **Ask to join**. Compare the
fingerprints the panel shows with the owner's. When the owner approves, choose where the project lives (your Write
folder, or any folder) and it arrives. Open **Share** on the paper to see the people, your role, conflicts and activity.

**The bell** (Activity, in the sidebar) collects what happened in all shared projects: changes, people joining,
role changes, conflicts. It shows a count of unread items; click one to open the project. Your computer also shows a
notification when collaborators change files (several changes at once are one notification).

## What syncs, and how

- Every file in the project folder except build files (`.aux`, `.log`, `.synctex.gz`, `.bbl` and the like), hidden
  files, the compile folder and other apps' conflict copies (Dropbox's "conflicted copy"). Figures, data and PDFs you
  put there sync too, up to 1 GB a file.
- A change is noticed within a couple of seconds of a file being saved (a file still being written waits). Changes
  made offline are kept in order and sent when the desks meet again. Each desk keeps every version it has seen, by
  its SHA-256, so nothing sent or overwritten is lost.
- Files are written to a temporary name and moved into place in one step, so a crash never leaves half a file.
  A transfer that is interrupted starts that file again from the beginning.
- **Two people change the same file.** Text files (`.tex`, `.bib`, …) are merged line by line when the changes are in
  different places. When they touch the same lines, the later change stays in the file and the other version is saved
  beside it as `name (conflict, Person, date).tex`, identically on every desk; settling it on one desk settles it on
  all. A file changed on one side and deleted on the other is kept.
- **In the editor.** A collaborator's change to the file you have open appears in it, around your cursor. If you were
  typing in the very lines they changed, your text is kept and theirs is saved as a conflict copy when you save; a
  save never silently overwrites a change that arrived meanwhile.
- **Live typing together** (both cursors in one file, letter by letter) is not built yet: changes arrive a file save
  at a time. It is the planned next phase (Yjs).

## Who may do what

| | Owner | Editor | Viewer |
|---|---|---|---|
| Receive the project and every change | ✓ | ✓ | ✓ |
| Change files (changes go to everyone) | ✓ | ✓ | – |
| Settle conflicts | ✓ | ✓ | – |
| Make and cancel codes, approve or reject people | ✓ | – | – |
| Change roles, remove people, stop sharing | ✓ | – | – |

This is enforced by every desk, not by the page: a change is accepted only if it is signed by a member whose role
in the owner's signed member list allows it. A viewer's edits stay on the viewer's computer (they are not sent, and
other desks would refuse them). People who are removed or made viewers keep the changes they made before; the owner's
list records how far those go, and anything later from them is refused.

## Security

- **Identity.** Each desk makes an Ed25519 key (signing) and an X25519 key (encryption) the first time. The private
  keys are kept in the macOS Keychain (written by Apple's `security` tool, so the desk reads them without a
  dialog), the Windows Credential Manager or the Linux Secret Service; only if none is available, in a file only you
  can read. The desk never waits on the Keychain while starting. Names are labels; a signature is the proof. The fingerprint is the first 96 bits of
  the SHA-256 of the signing key.
- **Codes.** 40 random bits (Crockford base32). The first four characters name a mailbox on the signalling service;
  the whole code is the password of a SPAKE2 exchange, so the signalling service (which sees the mailbox) cannot learn
  or test the code. Each try is one guess; after 5 wrong tries the code is cancelled. Codes expire after 24 hours,
  work once, and the owner approves every person anyway.
- **The member list** (roster) is signed by the owner and versioned; desks accept only a newer list signed by the
  owner. It carries each member's keys and role, and the project key sealed to each member's X25519 key.
- **A new project key whenever membership changes** (approve, remove, role change): removed people cannot read
  anything sent after their removal.
- **Changes** are signed by their author's device and carry a per-device sequence number and the version they were
  based on. Paths are checked so a change cannot write outside the project folder.
- **Transport.** WebRTC data channels (DTLS) between the desks, directly when the networks allow, through TURN when
  they do not. The offers and answers that set up a channel are signed by the device keys, which binds the DTLS
  fingerprint to the member: neither the signalling service nor a TURN relay can step in between. Inside the channel
  every message is encrypted again with the project key (AES-256-GCM), so a relay only ever forwards ciphertext.
- **What the signalling service sees**: which desks are online, which desks talk to each other, message sizes and
  times. It never sees files, names of files, codes or keys, and stores nothing.

## Setting up the signalling service

Desks find each other through a small signalling service you run yourself. It is free on Cloudflare.

1. Install Node.js, then in a terminal:

   ```bash
   cd "research-desk/relay"
   npx wrangler login
   npx wrangler deploy
   ```

   It prints an address like `https://research-desk-relay.YOU.workers.dev`.
2. In Research Desk, open Write → **Share** → **Share with a code** (or **Open a shared project → With a code**) and
   put `wss://research-desk-relay.YOU.workers.dev` in **Signalling service**, then **Save**. Every collaborator uses
   the same address (send it with the code).
3. Optional, for networks that block direct connections (some universities and companies): create a TURN key in
   Cloudflare's dashboard (Realtime → TURN) and add it:

   ```bash
   npx wrangler secret put TURN_KEY_ID
   ```

   ```bash
   npx wrangler secret put TURN_KEY_API_TOKEN
   ```

   Without TURN, desks get STUN only, which works on most home and office networks.

For a test on one computer or a local network, `relay/signal_dev.py` is the same service in Python:

```bash
~/.research-desk/venv/bin/python relay/signal_dev.py --port 8787
```

and the address is `ws://HOST:8787`.

## How it is built

| File | What it does |
|---|---|
| `collabkeys.py` | The device identity and its storage, signatures, encryption (HKDF, AES-GCM, X25519 envelopes), codes and SPAKE2 |
| `collabnet.py` | The connection to the signalling service and one WebRTC data channel per collaborator online (aiortc, in its own asyncio thread) |
| `collabsync.py` | The project folder: what changed (SHA-256), the version store, applying a change with merges and conflict copies |
| `collab.py` | The engine: projects, codes, requests, the signed member list, change events, sync, notifications, and the `/api/collab/…` routes |
| `relay/worker.js`, `relay/wrangler.toml` | The signalling service on Cloudflare Workers (a Durable Object) |
| `relay/signal_dev.py` | The same service in Python |
| `static/write.html` | Share with a code, the sharing panel, joining, live changes in the editor |
| `static/common.js` | The bell |

Sync is change events plus anti-entropy: each change is broadcast to the desks online; every 15 seconds desks also
compare version vectors and send what the other lacks, so a desk that missed something catches up from any member,
not only the owner. A change waits until the version it was based on has been applied, so desks that receive changes
in a different order end up with the same files. The database tables are `collab_*` in `desk.sqlite3`; file versions
are in `~/.research-desk/collab/blobs`.

Packages: `aiortc`, `websockets`, `spake2`, `cryptography` (and `keyring` on Linux and Windows), installed by
`install.sh` / `install.ps1`. Without them everything else works and sharing with a code says it is not installed.
The browser version of Research Desk cannot share with a code.

## Limits

- Changes arrive a saved file at a time, not letter by letter (live typing is the next phase).
- Both desks must be running at the same time for changes to flow; there is no server that holds them meanwhile.
  Any member who is online passes changes on, so it need not be the owner.
- One computer per person: using the same project from two computers means joining twice, as two members.
- No admin role and no transfer of ownership yet.
- Removing someone stops everything after the removal; it cannot take back files they already have.
- An interrupted transfer starts that file again from the beginning.
- The editor is read-only for viewers; a file a viewer changes outside Research Desk is sent if they are later made
  an editor.
- Any editor can settle a conflict; the other version stays in the version store.
- The project keys are kept in the local database (the device's private keys are in the Keychain).
- Tested on one computer with several desks and a local signalling service; not yet across real networks, through
  TURN, or with the Cloudflare service deployed.
