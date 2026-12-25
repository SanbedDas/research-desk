"""Chat bridge for Research Desk: Feynman and local Ollama chats.

Each open conversation runs a Pi agent process in RPC mode (see Pi's docs/rpc.md). Feynman chats run
`feynman --mode rpc`, the research agent with its tools, on whatever model is chosen (a cloud model through the
user's own Feynman set-up, or a local Ollama model). Ollama chats run the Pi runtime bundled with Feynman directly, in
one of two modes, picked from what the model can do:
- "tools": the model can call tools, so it gets web search and page fetching (pi-web-access, which ships with Feynman
  and needs no key) and the desk's read-only research tools (deskmcp.py: library, notes, equations, OpenAlex, Semantic
  Scholar, PubMed, Europe PMC, INSPIRE, Crossref, citation checks). Nothing else: no shell, no file edits.
- "grounded": the model cannot call tools, so the desk searches OpenAlex and the user's library for each message and
  attaches what it found (grounding.py); the model is told to cite only those.
Ollama chats use their own Pi settings folder (<data>/agent-local) holding only the local models, these tools and no
sign-ins, so a local chat can never reach a cloud model or a tool the user did not see listed.
Commands go to the child's stdin as JSON lines; responses and session events come back on stdout. Events are kept
in a numbered buffer that the browser reads through Server-Sent Events. Conversations are Pi session files: Feynman's
in ~/.feynman/sessions (shared with the `feynman` terminal REPL), Claude's and ChatGPT's in the desk's data folder.
"""
import calendar
import glob
import itertools
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
import uuid

import platforms

SESSIONS_DIR = os.path.expanduser(os.environ.get("FEYNMAN_SESSIONS_DIR", "~/.feynman/sessions"))
# sessions from the desk's own background calls and from scratch folders are not conversations worth listing
HIDDEN_CWD = ("/feynman/calls", "/private/var/folders/", "/var/folders/", "/tmp/", "/private/tmp/")
KEEP_EVENTS = 5000
MAX_LIVE = 5
IDLE_SECONDS = 30 * 60
DIALOGS = {"select", "confirm", "input", "editor"}

# Where a new chat starts: Feynman (the research agent, on the model set up in Feynman itself) or a plain chat with a
# local Ollama model. A Feynman chat can switch between the models Feynman is signed in to and keep its history.
ASSISTANTS = {
    "feynman": {"label": "Feynman", "providers": None},
    "feynman-local": {"label": "Feynman on a local model", "providers": None, "login": "ollama pull qwen3:14b"},
    "ollama": {"label": "Ollama", "providers": ("ollama",), "login": "ollama pull qwen3:8b"},
}
PROVIDER_LABEL = {"anthropic": "Claude", "openai-codex": "ChatGPT", "openai": "ChatGPT", "google": "Gemini", "ollama": "Ollama"}
TOOLS_PROMPT = ("You are a research assistant chatting with a researcher inside their Research Desk app, running on a local "
                "model. You have tools, called by these exact names: web_search and fetch_content for the web; "
                "mcp__research_desk__scholarly_search (OpenAlex, Semantic Scholar, PubMed, Europe PMC, INSPIRE), "
                "mcp__research_desk__paper_details, mcp__research_desk__citations and mcp__research_desk__verify_citation for "
                "papers; mcp__research_desk__library_search, mcp__research_desk__notes_search, "
                "mcp__research_desk__equations_search, mcp__research_desk__write_projects, mcp__research_desk__research_projects and "
                "mcp__research_desk__research_project (the user's research projects: question, claims, results, links) for the user's own desk. "
                "Use them whenever a question depends on papers, facts or anything recent; do not answer from memory when "
                "a source is needed. Cite what you found with its DOI or URL, and never invent a paper, DOI or quote. Be "
                "direct, rigorous and concise. Use Markdown, and LaTeX between $...$ or $$...$$ for equations. The "
                "conversation may have been started by a different model; carry it on seamlessly.")
GROUNDED_PROMPT = ("You are an AI assistant chatting with a researcher inside their Research Desk app, running on a local model "
                   "without tools. Before each message the desk may search OpenAlex and the user's library and attach the "
                   "results in a <desk-sources> block. Use them when they are relevant and cite them as [1], [2] with their "
                   "DOIs; if they do not answer the question, say so. Never invent a paper, DOI or quote. You cannot "
                   "browse. Be direct, rigorous and concise. Use Markdown, and LaTeX between $...$ or $$...$$ for "
                   "equations. The conversation may have been started by a different model; carry it on seamlessly.")
PLAIN_PROMPT = ("You are an AI assistant chatting with a researcher inside their Research Desk app. Be direct, rigorous and "
                "concise. Use Markdown, and LaTeX between $...$ or $$...$$ for equations. In this chat you cannot browse, "
                "search papers or run code: when a question needs sources, say so and suggest asking Feynman, the desk's "
                "research agent. The conversation may have been started by a different model; carry it on seamlessly.")
OLLAMA = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
AGENT_DIR = platforms.feynman_agent_dir()
DIRS = {"feynman": SESSIONS_DIR}
PI_FLAGS = ["--no-tools", "--no-extensions", "--no-skills", "--no-prompt-templates", "--no-context-files", "--no-mcp"]
# the desk tools a local model may use: reading and searching only (adding to the library, notes or a paper stays
# with Feynman, where the user can follow every step in the Activity panel)
DESK_READ_TOOLS = ("library_search", "notes_search", "equations_search", "write_projects", "research_projects", "research_project", "scholarly_search",
                   "paper_details", "citations", "verify_citation")
WEB_TOOLS = ("web_search", "fetch_content", "get_search_content")
LOCAL = {"dir": "", "app": os.path.dirname(os.path.abspath(__file__))}
OLLAMA_CAPS = {}  # model name -> Ollama's capabilities ("completion", "tools", "vision", "thinking")

CHATS = {}
CHATS_LOCK = threading.Lock()
CACHE = {"commands": None}
MODEL_CACHE = {}


class NeedsLogin(Exception):
    def __init__(self, assistant):
        info = ASSISTANTS[assistant]
        if assistant == "ollama":
            msg = ("Ollama has no models available. Open the Ollama app (or run `ollama serve`), and pull a model "
                   "with `ollama pull <model>`.")
        elif assistant == "feynman-local":
            msg = ("Feynman needs a local model that can use tools, and Ollama has none. Pull one, for example "
                   "Qwen 3 or Llama 3.1, and keep the Ollama app open.")
        else:
            msg = "%s is not connected yet." % info["label"]
        super().__init__(msg)
        self.command = info["login"]


def configure(data_dir):
    DIRS["chat"] = os.path.join(data_dir, "chats", "all")       # plain chats, whatever model they use
    DIRS["claude"] = os.path.join(data_dir, "chats", "claude")  # older plain chats, still listed and openable
    DIRS["chatgpt"] = os.path.join(data_dir, "chats", "chatgpt")
    for d in DIRS.values():
        os.makedirs(d, exist_ok=True)
    LOCAL["dir"] = os.path.join(data_dir, "agent-local")
    os.makedirs(LOCAL["dir"], exist_ok=True)


def prepare_local_agent(cfg):
    """The Pi settings folder for Ollama chats: the research tools and quiet web search, no sign-ins."""
    d = LOCAL["dir"]
    env = {"RESEARCH_DESK_URL": "http://127.0.0.1:%d" % int(cfg.get("port") or 8780)}
    if cfg.get("share_email"):
        env["RESEARCH_DESK_EMAIL"] = cfg["share_email"]  # polite-pool contact for OpenAlex and Crossref, if the user gave one
    python = re.sub(r"pythonw(\.exe)?$", lambda m: "python" + (m.group(1) or ""), __import__("sys").executable, flags=re.I)
    want = {"mcpServers": {"research-desk": {
        "command": python, "args": [os.path.join(LOCAL["app"], "deskmcp.py")], "env": env, "exposure": "direct", "timeout": 60,
        "description": "Research Desk: the user's library, notes, equations and LaTeX papers, and scholarly databases."}}}
    _write_json(os.path.join(d, "mcp.json"), want)
    # raw results only: no browser "curator" window and no summary model call
    _write_json(os.path.join(d, "web-search.json"), {"workflow": "none"}, keep_existing=True)


def _write_json(path, data, keep_existing=False):
    try:
        cur = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cur = None
    if cur == data or (keep_existing and isinstance(cur, dict)):
        return
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(path + ".tmp", path)


def web_access_path(cfg):
    """pi-web-access, the web search package that ships with Feynman."""
    pi = platforms.pi_argv(cfg)
    if not pi:
        return ""
    app = pi[1].split(os.sep + "node_modules" + os.sep)[0]
    path = os.path.join(app, "node_modules", "pi-web-access")
    return path if os.path.isdir(path) else ""


def local_mode(model_id, cfg):
    """'tools' when this Ollama model can call tools (and the user allows it), else 'grounded'."""
    name = model_id.split("/", 1)[-1]
    if cfg.get("ollama_tools", True) and "tools" in OLLAMA_CAPS.get(name, ()):
        return "tools"
    return "grounded"


def sync_ollama():
    """Mirror the models Ollama has pulled into Pi's models.json (shared with Feynman), so they appear as choices."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=1.5) as r:
            tags = json.loads(r.read()).get("models", [])
    except Exception:
        tags = None  # Ollama not running: leave whatever is configured
    path = os.path.join(AGENT_DIR, "models.json")
    try:
        cfg = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if tags is None:
        return bool(cfg.get("providers", {}).get("ollama", {}).get("models"))
    models = []
    OLLAMA_CAPS.clear()
    for t in tags:
        caps, d = t.get("capabilities") or [], t.get("details") or {}
        OLLAMA_CAPS[t["name"]] = tuple(caps)
        if "completion" not in caps and caps:
            continue  # embedding-only models cannot chat
        models.append({"id": t["name"], "name": "%s (local)" % t["name"], "reasoning": "thinking" in caps,
                       "input": ["text", "image"] if "vision" in caps else ["text"],
                       "contextWindow": int(d.get("context_length") or 32768), "maxTokens": 8192,
                       "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}})
    providers = cfg.setdefault("providers", {})
    want = {"baseUrl": OLLAMA + "/v1", "api": "openai-completions", "apiKey": "ollama", "models": models}
    if models and providers.get("ollama") != want:
        providers["ollama"] = want
        os.makedirs(AGENT_DIR, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        os.replace(path + ".tmp", path)
        MODEL_CACHE.clear()
    elif not models and "ollama" in providers:
        providers.pop("ollama")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        MODEL_CACHE.clear()
    if LOCAL["dir"]:  # Ollama chats see the local models only
        _write_json(os.path.join(LOCAL["dir"], "models.json"), {"providers": {"ollama": want}} if models else {"providers": {}})
    return bool(models)


def command_for(kind, cfg, env, mode=None):
    """argv and environment for a chat process: Feynman itself; an Ollama chat with tools ("tools") or with the desk's
    searches attached ("grounded"); or an older cloud plain chat, every tool off."""
    if kind == "feynman":
        return platforms.feynman_argv(cfg) + ["--mode", "rpc"], env
    pi = platforms.pi_argv(cfg)
    if not pi:
        raise RuntimeError("Could not find the Pi runtime inside Feynman's install. Run `desk.py doctor` to see why.")
    base = pi + ["--mode", "rpc", "--session-dir", DIRS["chat"]]
    if mode in ("tools", "grounded"):
        prepare_local_agent(cfg)
        env = dict(env, PI_CODING_AGENT_DIR=LOCAL["dir"], PI_SKIP_VERSION_CHECK="1")
        web = web_access_path(cfg)
        if mode == "tools":
            allowed = ([*WEB_TOOLS] if web else []) + ["mcp__research_desk__" + t for t in DESK_READ_TOOLS]
            # no extension is discovered; only Pi's built-in MCP client (for the desk tools) and web access are loaded
            return base + ["--no-extensions", "-e", "builtin:mcp", *(["-e", web] if web else []), "--no-skills", "--no-prompt-templates",
                           "--no-context-files", "--tools", ",".join(allowed), "--system-prompt", TOOLS_PROMPT], env
        prompt = GROUNDED_PROMPT if cfg.get("ollama_ground", True) else PLAIN_PROMPT
        return base + [*PI_FLAGS, "--system-prompt", prompt], env
    env = dict(env, PI_CODING_AGENT_DIR=platforms.feynman_agent_dir(), PI_SKIP_VERSION_CHECK="1")
    return base + [*PI_FLAGS, "--system-prompt", PLAIN_PROMPT], env


def kind_of(path):
    """'feynman' for Feynman's research sessions, 'chat' for plain chats (any model)."""
    real = os.path.realpath(path)
    return "feynman" if real.startswith(os.path.realpath(DIRS["feynman"]) + os.sep) else "chat"


class Chat:
    def __init__(self, cmd, cwd, env, kind="feynman", mode=None):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.mode = mode  # Ollama chats: "tools" or "grounded"; None for Feynman and older plain chats
        self.gen = 0
        self.cwd = cwd
        self.seq = 0
        self.events = []
        self.cond = threading.Condition()
        self.write_lock = threading.Lock()
        self.pending = {}
        self.ids = itertools.count(1)
        self.streaming = False
        self.alive = True
        self.last_used = time.time()
        self.session_file = ""
        self.stderr = []
        self._start(cmd, env)

    def _start(self, cmd, env):
        self.gen += 1
        self.proc = subprocess.Popen(cmd, cwd=self.cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, creationflags=platforms.NO_WINDOW)
        threading.Thread(target=self._read, args=(self.proc, self.gen), daemon=True).start()
        threading.Thread(target=self._read_err, args=(self.proc,), daemon=True).start()

    def relaunch(self, cmd, env, mode):
        """Restart the process with other tools (an Ollama chat moving to a model that can, or cannot, call tools),
        keeping this chat's id and event numbering so the open page carries on, then reopen the same conversation."""
        old, session = self.proc, self.session_file
        self.gen += 1  # the old reader goes quiet
        try:
            old.stdin.close()
            old.wait(5)
        except Exception:
            old.kill()
        self.mode, self.alive, self.streaming = mode, True, False
        self._start(cmd, env)
        if session:
            self.request({"type": "switch_session", "sessionPath": session})

    # -- child process I/O
    def _push(self, rec):
        with self.cond:
            self.seq += 1
            self.events.append((self.seq, rec))
            if len(self.events) > KEEP_EVENTS:
                del self.events[:len(self.events) - KEEP_EVENTS]
            self.cond.notify_all()

    def _read(self, proc, gen):
        # Pi frames records with LF only; readline on a binary pipe splits exactly there.
        for line in iter(proc.stdout.readline, b""):
            if gen != self.gen:
                return  # this process was replaced by relaunch()
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            kind = rec.get("type")
            if kind == "response":
                waiter = self.pending.pop(rec.get("id"), None)
                if waiter:
                    waiter[1] = rec
                    waiter[0].set()
                continue
            if kind == "extension_ui_request" and rec.get("method") not in DIALOGS | {"notify"}:
                continue  # widgets and status bars are terminal-only
            if kind == "agent_start":
                self.streaming = True
            elif kind == "agent_settled":
                self.streaming = False
            elif kind == "session_info_changed":
                SESSION_CACHE.pop(self.session_file, None)
            self.last_used = time.time()
            self._push(rec)
        if gen != self.gen:
            return
        self.alive = False
        self.streaming = False
        for waiter in list(self.pending.values()):
            waiter[0].set()
        self._push({"type": "_exit", "stderr": "\n".join(self.stderr[-12:])})

    def _read_err(self, proc):
        for line in iter(proc.stderr.readline, b""):
            text = line.decode("utf-8", "replace").rstrip()
            if text and "trust settings" not in text:
                self.stderr.append(text)
                del self.stderr[:-200]

    def send(self, cmd):
        if not self.alive:
            raise RuntimeError("This Feynman session has stopped. Reopen the chat.")
        with self.write_lock:
            self.proc.stdin.write((json.dumps(cmd) + "\n").encode())
            self.proc.stdin.flush()

    def request(self, cmd, timeout=60):
        rid = "r%d" % next(self.ids)
        waiter = [threading.Event(), None]
        self.pending[rid] = waiter
        self.send(dict(cmd, id=rid))
        if not waiter[0].wait(timeout):
            self.pending.pop(rid, None)
            raise RuntimeError("Feynman did not answer '%s' in %ds." % (cmd["type"], timeout))
        rec = waiter[1]
        if rec is None:
            raise RuntimeError("Feynman stopped: " + ("\n".join(self.stderr[-5:]) or "no details"))
        if not rec.get("success"):
            raise RuntimeError(rec.get("error") or "Feynman refused '%s'." % cmd["type"])
        self.last_used = time.time()
        return rec.get("data")

    def events_after(self, after, wait=15):
        with self.cond:
            if self.seq <= after and self.alive:
                self.cond.wait(wait)
            first = self.events[0][0] if self.events else self.seq + 1
            gap = after + 1 < first and after < self.seq
            return gap, [(s, r) for s, r in self.events if s > after]

    def close(self):
        self.alive = False
        try:
            self.proc.stdin.close()  # Pi shuts down cleanly when stdin closes
            self.proc.wait(5)
        except Exception:
            self.proc.kill()


# ---------------------------------------------------------------- chat registry
def get(cid):
    chat = CHATS.get(cid)
    if not chat:
        raise KeyError("This chat is no longer open. Reload the page.")
    chat.last_used = time.time()
    return chat


def reap():
    now = time.time()
    with CHATS_LOCK:
        for cid, chat in list(CHATS.items()):
            if not chat.alive or (not chat.streaming and now - chat.last_used > IDLE_SECONDS):
                chat.close()
                CHATS.pop(cid, None)
        idle = sorted((c for c in CHATS.values() if not c.streaming), key=lambda c: c.last_used)
        while len(CHATS) > MAX_LIVE and idle:
            old = idle.pop(0)
            old.close()
            CHATS.pop(old.id, None)


def start_reaper():
    def loop():
        while True:
            time.sleep(60)
            reap()
    threading.Thread(target=loop, daemon=True).start()


def safe_session_path(path):
    real = os.path.realpath(path or "")
    if not real.endswith(".jsonl") or not any(real.startswith(os.path.realpath(d) + os.sep) for d in DIRS.values()):
        raise ValueError("Not a chat session file.")
    return real


def models_for(chat):
    """Every model the sign-ins and Ollama offer, so a chat can carry on with another provider."""
    key = chat.kind + (":local" if chat.mode else "")
    if key not in MODEL_CACHE:
        models = chat.request({"type": "get_available_models"}).get("models", [])
        MODEL_CACHE[key] = [
            {"id": "%s/%s" % (m.get("provider"), m.get("id")), "name": m.get("name") or m.get("id"),
             "provider": m.get("provider"), "group": PROVIDER_LABEL.get(m.get("provider"), m.get("provider")),
             "reasoning": bool(m.get("reasoning")), "cost": m.get("cost") or {}, "contextWindow": m.get("contextWindow")}
            for m in models]
    return MODEL_CACHE[key]


def default_model(assistant, models, prefs):
    want = prefs.get(assistant) or ""
    ids = [m["id"] for m in models]
    if want in ids:
        return want
    if assistant in ("ollama", "feynman-local"):  # a general chat model before coding or embedding ones
        general = [i for i in ids if not re.search(r"coder|code|embed|instruct-code", i)]
        return (general or ids)[0]
    return ids[0]


def open_chat(cfg, env, workdir, session_path=None, assistant="feynman", prefs=None):
    """Start (or reuse) an RPC process for a new or existing conversation; return it with its history."""
    if assistant not in ASSISTANTS:
        raise ValueError("Unknown assistant.")
    sync_ollama()
    if session_path:
        session_path = safe_session_path(session_path)
        kind = kind_of(session_path)
        for chat in list(CHATS.values()):
            if chat.alive and os.path.realpath(chat.session_file) == session_path:
                chat.last_used = time.time()
                return snapshot(chat)
        cwd = session_info(session_path).get("cwd") or workdir
        if not os.path.isdir(cwd) or hidden(cwd, workdir):
            cwd = workdir
    else:
        kind = "feynman" if assistant != "ollama" else "chat"
        cwd = workdir
    # an Ollama chat (new, or reopened on a local model) picks its tools from what the model can do
    mode, start_model = None, None
    if kind == "chat":
        local_ids = ["ollama/" + n for n in OLLAMA_CAPS]
        if session_path:
            last = session_info(session_path).get("model") or ""
            if last.startswith("ollama/"):
                mode = local_mode(last, cfg)
        else:
            if not local_ids:
                raise NeedsLogin("ollama")
            start_model = default_model("ollama", [{"id": i} for i in local_ids], prefs or {})
            mode = local_mode(start_model, cfg)
    elif assistant == "feynman-local" and not session_path:
        tools = ["ollama/" + n for n, caps in OLLAMA_CAPS.items() if "tools" in caps]
        if not tools:
            raise NeedsLogin("feynman-local")
        start_model = default_model("feynman-local", [{"id": i} for i in tools], prefs or {})
    os.makedirs(cwd, exist_ok=True)
    cmd, env = command_for(kind, cfg, env, mode)
    chat = Chat(cmd, cwd, env, kind, mode)
    with CHATS_LOCK:
        CHATS[chat.id] = chat
    reap()
    try:
        MODEL_CACHE.pop(kind + (":local" if mode else ""), None)  # a sign-in may have happened since the last chat
        if session_path:
            chat.request({"type": "switch_session", "sessionPath": session_path})
        elif start_model:
            provider, _, model_id = start_model.partition("/")
            chat.request({"type": "set_model", "provider": provider, "modelId": model_id})
        return snapshot(chat)
    except Exception:
        chat.close()
        CHATS.pop(chat.id, None)
        raise


def snapshot(chat):
    seq = chat.seq
    state = chat.request({"type": "get_state"})
    chat.session_file = state.get("sessionFile") or ""
    messages = chat.request({"type": "get_messages"}).get("messages", [])
    if chat.kind == "feynman" and (CACHE["commands"] is None or time.time() - CACHE.get("at", 0) > 120):
        cmds = chat.request({"type": "get_commands"}).get("commands", [])
        # prompts and skills, plus ARS's own commands (/ars-pi-doctor, -start, -stop); Feynman's other extension
        # commands are built for its terminal interface
        CACHE["commands"] = [{"name": c["name"], "description": c.get("description", ""), "source": c["source"]}
                             for c in cmds if c["source"] in ("prompt", "skill")
                             or (c["source"] == "extension" and c["name"].startswith("ars-"))]
        CACHE["at"] = time.time()
    models = models_for(chat)
    try:
        levels = chat.request({"type": "get_available_thinking_levels"}) or {}
    except Exception:
        levels = {}
    model = state.get("model") or {}
    return {"cid": chat.id, "seq": seq, "messages": messages, "kind": chat.kind, "mode": chat.mode,
            "local_caps": {k: list(v) for k, v in OLLAMA_CAPS.items()},
            "commands": CACHE["commands"] if chat.kind == "feynman" else [], "models": models,
            "levels": levels.get("levels") if isinstance(levels, dict) else levels,
            "state": {"model": "%s/%s" % (model.get("provider"), model.get("id")) if model else "",
                      "thinking": state.get("thinkingLevel"), "streaming": bool(state.get("isStreaming")),
                      "sessionFile": chat.session_file, "name": state.get("sessionName") or "", "cwd": chat.cwd}}


def send(chat, message, images=None, behavior="steer"):
    cmd = {"type": "prompt", "message": message}
    if images:
        cmd["images"] = images
    if chat.streaming:
        cmd["streamingBehavior"] = "followUp" if behavior == "followUp" else "steer"
    return chat.request(cmd)


def set_options(chat, model=None, thinking=None, cfg=None, env=None):
    if model:
        provider, _, model_id = model.partition("/")
        if chat.mode and provider == "ollama" and cfg is not None:
            mode = local_mode(model, cfg)
            if mode != chat.mode:
                if chat.streaming:
                    raise RuntimeError("Wait for the answer to finish before switching to this model.")
                cmd, env2 = command_for(chat.kind, cfg, env or dict(os.environ), mode)
                chat.relaunch(cmd, env2, mode)
                MODEL_CACHE.pop(chat.kind + ":local", None)
        chat.request({"type": "set_model", "provider": provider, "modelId": model_id})
    if thinking:
        chat.request({"type": "set_thinking_level", "level": thinking})
    snap = snapshot(chat)
    return dict(snap["state"], mode=snap["mode"])


# ---------------------------------------------------------------- session list
SESSION_CACHE = {}


def text_of(content):
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content or [] if b.get("type") == "text")


def strip_profile(text):
    """Drop the hidden blocks the desk adds: the context (profile, project, instructions) before a chat's first
    message, and the sources it attaches for local models without tools."""
    text = re.sub(r"\s*<desk-sources>[\s\S]*?</desk-sources>\s*", " ", text).strip()
    for tag in ("research-profile", "desk-context"):
        if text.startswith("<%s>" % tag):
            end = text.find("</%s>" % tag)
            return text[end + len(tag) + 3:].lstrip() if end >= 0 else text
    return text


def session_info(path):
    st = os.stat(path)
    hit = SESSION_CACHE.get(path)
    if hit and hit[0] == (st.st_mtime, st.st_size):
        return hit[1]
    info = {"path": path, "cwd": "", "name": "", "title": "", "messages": 0, "created": "", "updated": st.st_mtime,
            "model": ""}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            kind = rec.get("type")
            if kind == "session":
                info["cwd"], info["created"] = rec.get("cwd", ""), rec.get("timestamp", "")
            elif kind == "session_info":
                info["name"] = rec.get("name") or ""
            elif kind == "model_change":
                info["model"] = "%s/%s" % (rec.get("provider"), rec.get("modelId"))
            elif kind == "message" and rec["message"].get("role") == "user":
                info["messages"] += 1
                if not info["title"]:
                    info["title"] = " ".join(strip_profile(text_of(rec["message"].get("content"))).split())[:90]
    SESSION_CACHE[path] = ((st.st_mtime, st.st_size), info)
    return info


def hidden(cwd, workdir):
    real = os.path.realpath(cwd or "/")
    return real != os.path.realpath(workdir) and any(h in real + "/" for h in HIDDEN_CWD)


def list_sessions(workdir):
    out = []
    for assistant, d in DIRS.items():
        for path in glob.glob(os.path.join(d, "*.jsonl")):
            try:
                info = session_info(path)
            except OSError:
                continue
            if info["messages"] and not hidden(info["cwd"], workdir):
                live = next((c for c in CHATS.values() if c.alive and c.session_file == path), None)
                provider = info["model"].split("/")[0]
                out.append(dict(info, kind="feynman" if assistant == "feynman" else "chat",
                                brand=PROVIDER_LABEL.get(provider, provider), live=bool(live and live.streaming)))
    return sorted(out, key=lambda s: -s["updated"])


def rename_session(path, name):
    """Give a chat a name. An open chat is renamed by its agent; a closed one gets the same session_info entry the
    agent would write, appended to its file as the newest entry. An empty name goes back to the first message."""
    path, name = safe_session_path(path), " ".join(str(name or "").split())[:120]
    live = next((c for c in CHATS.values() if c.alive and os.path.realpath(c.session_file) == path), None)
    if live:
        live.request({"type": "set_session_name", "name": name})
    else:
        last = ""
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    last = json.loads(line).get("id") or last
                except ValueError:
                    pass
        rec = {"type": "session_info", "id": os.urandom(4).hex(), "parentId": last or None,
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), "name": name}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    SESSION_CACHE.pop(path, None)
    return name


def delete_session(path):
    path = safe_session_path(path)
    for cid, chat in list(CHATS.items()):
        if os.path.realpath(chat.session_file) == path:
            chat.close()
            CHATS.pop(cid, None)
    os.remove(path)
    SESSION_CACHE.pop(path, None)


def session_for_run(cwd, since, target):
    """The session a headless workflow run wrote (started after `since`, in `cwd`, prompt mentioning `target`),
    so its report can be continued as a chat. Chats running in the same folder at the same time are not matched."""
    best, needle = None, " ".join((target or "").split())[:60]
    for path in glob.glob(os.path.join(SESSIONS_DIR, "*.jsonl")):
        try:
            if os.path.getmtime(path) < since:
                continue
            info = session_info(path)
            created = calendar.timegm(time.strptime(info["created"][:19], "%Y-%m-%dT%H:%M:%S"))
            if created >= since - 5 and os.path.realpath(info["cwd"]) == os.path.realpath(cwd) and needle[:40] in first_prompt(path):
                if not best or created > best[0]:
                    best = (created, path)
        except (OSError, ValueError):
            continue
    return best[1] if best else ""


def first_prompt(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            rec = json.loads(line)
            if rec.get("type") == "message" and rec["message"].get("role") == "user":
                return " ".join(text_of(rec["message"].get("content")).split())
    return ""


# ---------------------------------------------------------------- workspace files
def list_files(root):
    out = []
    for sub in ("outputs", "papers", "notes"):
        for dirpath, dirs, files in os.walk(os.path.join(root, sub)):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if name.endswith((".md", ".tex", ".txt", ".bib")) and not name.startswith("."):
                    path = os.path.join(dirpath, name)
                    out.append({"path": os.path.relpath(path, root), "updated": os.path.getmtime(path),
                                "size": os.path.getsize(path)})
    return sorted(out, key=lambda f: -f["updated"])


def read_file(root, rel):
    path = os.path.realpath(os.path.join(root, rel or ""))
    if not path.startswith(os.path.realpath(root) + os.sep) or not os.path.isfile(path):
        raise ValueError("No such file in the Feynman workspace.")
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read(2_000_000)


# ---------------------------------------------------------------- every skill and workflow Feynman can use
_CATALOG = {"at": 0, "items": None}
HIDDEN = re.compile(r"^ars-(pi|cache|mark|unmark)")  # Academic Research Skills' own housekeeping commands


def _front(path):
    """A skill's or prompt's front matter (name, description), from the first lines of its file."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            head = f.read(4000)
    except OSError:
        return {}
    m = re.match(r"\s*---\s*\n(.*?)\n---", head, re.S)
    out = {}
    for line in (m.group(1) if m else "").splitlines():
        k, _, v = line.partition(":")
        if v and not line.startswith((" ", "\t")):
            v = v.strip()
            out[k.strip()] = v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v
    if not out.get("description"):  # no front matter: the first sentence of the text
        body = re.sub(r"^\s*---.*?---", "", head, flags=re.S)
        line = next((x.strip("# ").strip() for x in body.splitlines() if x.strip() and not x.startswith("#")), "")
        out["description"] = line
    return out


def _package_dirs(agent):
    """The packages Feynman loads (its settings.json "packages"), resolved to folders."""
    try:
        with open(os.path.join(agent, "settings.json"), encoding="utf-8") as f:
            pkgs = json.load(f).get("packages") or []
    except (OSError, ValueError):
        return []
    out = []
    for p in pkgs:
        p = p if isinstance(p, str) else (p.get("source") or p.get("path") or "") if isinstance(p, dict) else ""
        if p.startswith("npm:"):
            name = re.sub(r"(?<=.)@[^@/]+$", "", p[4:])
            d = os.path.join(agent, "npm", "node_modules", name)
        elif p.startswith("git:"):
            d = os.path.join(agent, "git", re.sub(r"@[^@/]+$", "", p[4:]))
        else:
            d = os.path.expanduser(p)
        if os.path.isdir(d):
            out.append(d)
    return out


def _group_of(pkg_dir, name):
    base = os.path.basename(pkg_dir.rstrip("/"))
    if base == "app":
        return "Feynman"
    if base == "academic-research-skills" or name.startswith("ars-"):
        return "Academic Research Skills"
    if base == "context-mode" or name.startswith("ctx-") or name == "context-mode":
        return "Context Mode"
    return "Feynman add-ons (%s)" % base


def catalog(agent=None):
    """Every skill (/skill:name) and workflow (/name) Feynman can run: from the packages it loads (its own, add-ons,
    Context Mode, Academic Research Skills) and the skills installed in its agent folder (the Research Desk skills and
    any you added). Read from the files, so the list is there before a chat starts. -> [{name, command, kind, group,
    description}], cached for a minute."""
    if _CATALOG["items"] is not None and time.time() - _CATALOG["at"] < 60 and agent is None:
        return _CATALOG["items"]
    agent = agent or AGENT_DIR
    items, seen = [], set()

    def add(kind, name, desc, group):
        cmd = ("/skill:" if kind == "skill" else "/") + name
        if cmd in seen or HIDDEN.match(name):
            return
        seen.add(cmd)
        items.append({"name": cmd[1:], "command": cmd, "kind": kind, "group": group, "description": re.sub(r"\s+", " ", desc or "")[:400]})

    def skills_in(path, group_for):
        if os.path.isfile(os.path.join(path, "SKILL.md")):
            fm = _front(os.path.join(path, "SKILL.md"))
            name = fm.get("name") or os.path.basename(path)
            add("skill", name, fm.get("description"), group_for(name))
            return
        for d in sorted(glob.glob(os.path.join(path, "*", "SKILL.md"))):
            fm = _front(d)
            name = fm.get("name") or os.path.basename(os.path.dirname(d))
            add("skill", name, fm.get("description"), group_for(name))
    # skills you installed into Feynman's own folder: the Research Desk skills, and others
    own = os.path.join(agent, "skills")
    skills_in(own, lambda n: "Research Desk" if n.startswith("rd-") else _group_of("", n) if n.startswith(("ars-", "ctx-")) or n == "context-mode" else "Installed by you")
    for pkg in _package_dirs(agent):
        try:
            with open(os.path.join(pkg, "package.json"), encoding="utf-8") as f:
                man = json.load(f).get("pi") or {}
        except (OSError, ValueError):
            man = {}
        for rel in man.get("prompts") or (["prompts"] if os.path.isdir(os.path.join(pkg, "prompts")) else []):
            for f in sorted(glob.glob(os.path.join(pkg, rel, "*.md"))):
                name = os.path.splitext(os.path.basename(f))[0]
                add("workflow", name, _front(f).get("description"), _group_of(pkg, name))
        for rel in man.get("skills") or (["skills"] if os.path.isdir(os.path.join(pkg, "skills")) else []):
            skills_in(os.path.normpath(os.path.join(pkg, rel)), lambda n, p=pkg: _group_of(p, n))
    _CATALOG.update(at=time.time(), items=items)
    return items


def rewind(chat, n):
    """Edit or resend: branch the chat just before your n-th message (0 = the first), so the conversation goes on
    from there. Pi's fork starts a new session from that point; the original stays as it was, its own chat in the
    list. -> the chat's new snapshot, with "text": the message as it was sent."""
    if chat.streaming:
        raise RuntimeError("Wait for the answer to finish, or stop it, before editing.")
    msgs = (chat.request({"type": "get_fork_messages"}) or {}).get("messages") or []
    if not 0 <= n < len(msgs):
        raise ValueError("That message can no longer be edited in this chat.")
    r = chat.request({"type": "fork", "entryId": msgs[n]["entryId"]}, timeout=120) or {}
    if r.get("cancelled"):
        raise RuntimeError("The chat could not be branched at that message.")
    return dict(snapshot(chat), text=r.get("text") or msgs[n].get("text") or "")
