"""Everything that differs between macOS, Linux and Windows, in one place: finding Feynman and its bundled Node/Pi,
the PATH for child processes, notifications, the optional API-key store, a cross-process lock, and opening the
app window."""
import glob
import os
import re
import shutil
import subprocess
import sys
import uuid
import webbrowser

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = not IS_WIN and not IS_MAC
HOME = os.path.expanduser("~")
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", os.path.join(HOME, "AppData", "Local"))
APPDATA = os.environ.get("APPDATA", os.path.join(HOME, "AppData", "Roaming"))
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW: no console flashes for child processes on Windows


# ---------------------------------------------------------------- Feynman
def feynman_candidates(cfg):
    """Where Feynman's launcher usually is: its own installers, npm global installs, Homebrew."""
    c = [cfg.get("feynman_bin"), shutil.which("feynman")]
    if IS_WIN:
        c += [os.path.join(LOCALAPPDATA, "Programs", "feynman", "bin", "feynman.cmd"),
              os.path.join(APPDATA, "npm", "feynman.cmd")]
    else:
        c += [os.path.join(HOME, ".local", "bin", "feynman"), "/opt/homebrew/bin/feynman", "/usr/local/bin/feynman",
              "/usr/bin/feynman"]
    return [p for p in c if p]


def feynman_bin(cfg):
    for p in feynman_candidates(cfg):
        if os.path.isfile(p) and (IS_WIN or os.access(p, os.X_OK)):
            return p
    return ""


def _follow_shim(path):
    """Feynman's launchers are thin shims (`exec "<bundle>/feynman"` on Unix, `CALL "<bundle>\\feynman.cmd"` on
    Windows). Follow them to the bundle directory that holds Node and the app."""
    path = os.path.realpath(path)
    for _ in range(4):
        d = os.path.dirname(path)
        if os.path.isdir(os.path.join(d, "app")) and _node_in(d):
            return d
        try:
            text = open(path, encoding="utf-8", errors="replace").read(4000)
        except OSError:
            return None
        m = re.search(r'(?:exec|CALL)\s+"([^"]+)"', text, re.I)
        if not m:
            return None
        path = os.path.realpath(m.group(1))
    return None


def _node_in(bundle):
    for rel in (("node", "bin", "node"), ("node", "node.exe"), ("node", "bin", "node.exe"), ("node.exe",)):
        p = os.path.join(bundle, *rel)
        if os.path.isfile(p):
            return p
    return None


def _npm_package(binpath):
    """An `npm install -g @companion-ai/feynman`: the package sits in node_modules next to (or above) the bin dir."""
    d = os.path.dirname(os.path.realpath(binpath))
    for root in (d, os.path.dirname(d), os.path.join(os.path.dirname(d), "lib")):
        pkg = os.path.join(root, "node_modules", "@companion-ai", "feynman")
        if os.path.isdir(pkg):
            return pkg
    return None


def feynman_runtime(cfg):
    """(node, app_root) for the installed Feynman, or None. app_root holds bin/feynman.js and node_modules/."""
    b = feynman_bin(cfg)
    if not b:
        return None
    bundle = _follow_shim(b)
    if bundle:
        return _node_in(bundle), os.path.join(bundle, "app")
    pkg = _npm_package(b)
    node = shutil.which("node")
    if pkg and node:
        return node, pkg
    return None


def feynman_argv(cfg):
    """The command that starts Feynman. Prefer `node feynman.js`: on Windows, passing user text through a .cmd file
    would expose it to cmd.exe's quoting rules."""
    rt = feynman_runtime(cfg)
    if rt:
        entry = os.path.join(rt[1], "bin", "feynman.js")
        if os.path.isfile(entry):
            return [rt[0], entry]
    b = feynman_bin(cfg)
    if IS_WIN and b.lower().endswith(".cmd"):
        raise RuntimeError("Could not find Feynman's Node runtime; reinstall Feynman with its PowerShell installer.")
    return [b] if b else []


def pi_argv(cfg):
    """Node and Pi's CLI inside Feynman, used for plain (tool-free) chats."""
    rt = feynman_runtime(cfg)
    if not rt:
        return None
    for cli in glob.glob(os.path.join(rt[1], "node_modules", "@earendil-works", "pi-coding-agent", "dist", "cli.js")):
        return [rt[0], cli]
    return None


def feynman_agent_dir():
    return os.path.join(HOME, ".feynman", "agent")


def child_env(base=None):
    """PATH for Feynman and its tools: services start with a bare PATH (launchd, systemd, Task Scheduler)."""
    env = dict(base or os.environ)
    if IS_WIN:
        extra = [os.path.join(LOCALAPPDATA, "Programs", "feynman", "bin"), os.path.join(APPDATA, "npm")]
        default = os.environ.get("PATH", "")
    else:
        extra = [os.path.join(HOME, ".local", "bin"), "/opt/homebrew/bin", "/usr/local/bin"]
        default = "/usr/bin:/bin:/usr/sbin:/sbin"
    # the LaTeX engines Research Desk installed (Tectonic, TinyTeX), so Feynman and ARS use the same ones as Write
    data = os.path.expanduser(os.environ.get("RESEARCH_DESK_HOME", "~/.research-desk"))
    extra[:0] = [d for d in [os.path.join(data, "bin")] + sorted(glob.glob(os.path.join(data, "tinytex", "bin", "*")))
                 if os.path.isdir(d)]
    rt = feynman_runtime({})
    if rt and rt[0]:
        extra.insert(0, os.path.dirname(rt[0]))  # what Feynman's own launcher does: its bundled node first on PATH
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH") or default])
    return env


# ---------------------------------------------------------------- notifications
def notify(title, body, log=None):
    title, body = str(title)[:120], str(body)[:220]
    try:
        if IS_MAC:
            # through the Research Desk Notifier applet next to the data, so the notification shows Research Desk's
            # name and icon (a plain osascript notification shows Script Editor's); osascript when it is missing
            data = os.path.expanduser(os.environ.get("RESEARCH_DESK_HOME", "~/.research-desk"))
            applet = os.path.join(data, "Research Desk Notifier.app")
            if os.path.isdir(applet):
                path = os.path.join(data, "notify-%s.txt" % uuid.uuid4().hex[:12])
                with open(path, "w", encoding="utf-8") as f:
                    f.write(title.replace("\n", " ") + "\n" + body + "\n")
                # -n: a new instance even if one is still finishing, so this file is not left waiting
                if subprocess.run(["open", "-n", "-g", applet], capture_output=True, timeout=30).returncode == 0:
                    return
                os.remove(path)
            q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
            subprocess.run(["osascript", "-e", 'display notification "%s" with title "%s"' % (q(body), q(title))],
                           capture_output=True, timeout=15)
        elif IS_LINUX:
            if shutil.which("notify-send"):
                subprocess.run(["notify-send", "-a", "Research Desk", title, body], capture_output=True, timeout=15)
            elif log:
                log("notify: %s | %s" % (title, body))
        else:
            # A Windows toast through PowerShell; the text travels as environment variables, never inside the script.
            script = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]>$null;"
                      "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                      "$n=$t.GetElementsByTagName('text');$n.Item(0).AppendChild($t.CreateTextNode($env:RD_TITLE))>$null;"
                      "$n.Item(1).AppendChild($t.CreateTextNode($env:RD_BODY))>$null;"
                      "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Research Desk').Show("
                      "[Windows.UI.Notifications.ToastNotification]::new($t))")
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                           timeout=20, env=dict(os.environ, RD_TITLE=title, RD_BODY=body), creationflags=NO_WINDOW)
    except Exception as e:
        if log:
            log("notify failed: %s" % e)


# ---------------------------------------------------------------- optional API key
KEY_SERVICE = "research-desk-anthropic"


def get_api_key():
    """The desk's own Anthropic key (optional: Feynman's sign-in is used otherwise)."""
    try:
        if IS_MAC:
            out = subprocess.run(["security", "find-generic-password", "-s", KEY_SERVICE, "-w"],
                                 capture_output=True, text=True, timeout=10)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
        else:
            import keyring  # Windows Credential Manager / Linux Secret Service; installed by the installer
            k = keyring.get_password(KEY_SERVICE, "default")
            if k:
                return k
    except Exception:
        pass
    path = os.path.join(os.path.expanduser(os.environ.get("RESEARCH_DESK_HOME", "~/.research-desk")), "anthropic_key")
    try:  # Linux without a Secret Service: the installer's owner-only file
        with open(path, encoding="utf-8") as f:
            k = f.read().strip()
        if k:
            return k
    except OSError:
        pass
    return os.environ.get("ANTHROPIC_API_KEY", "")


# ---------------------------------------------------------------- one refresh at a time
class FileLock:
    """Non-blocking exclusive lock on a file, across processes. acquire() returns False if someone holds it."""

    def __init__(self, path):
        self.f = open(path, "a+")

    def acquire(self):
        try:
            if IS_WIN:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def release(self):
        try:
            if IS_WIN:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_UN)
        except OSError:
            pass
        self.f.close()


# ---------------------------------------------------------------- opening the app window
def app_browsers():
    """Chromium-family browsers that can open a page as a standalone app window (--app=URL)."""
    if IS_WIN:
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        rels = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                r"BraveSoftware\Brave-Browser\Application\brave.exe"]
        return [os.path.join(r, x) for r in roots if r for x in rels if os.path.isfile(os.path.join(r, x))]
    if IS_MAC:
        apps = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
        return [a for a in apps if os.path.isfile(a)]
    names = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge",
             "microsoft-edge-stable", "brave-browser"]
    return [shutil.which(n) for n in names if shutil.which(n)]


def open_window(url, profile_dir, dry_run=False):
    """Open the desk as an app: the native Mac app, else a Chromium/Edge app window with its own profile (so it
    keeps its own window size and storage), else the default browser."""
    mac_app = os.path.join(HOME, "Applications", "Research Desk.app")
    if IS_MAC and os.path.isdir(mac_app):
        cmd = ["open", mac_app]
    else:
        browsers = app_browsers()
        if browsers:
            cmd = [browsers[0], "--app=" + url, "--user-data-dir=" + profile_dir, "--no-first-run",
                   "--no-default-browser-check", "--window-size=1440,900"]
        else:
            if not dry_run:
                webbrowser.open(url)
            return ["(default browser)", url]
    if not dry_run:
        kw = {"creationflags": NO_WINDOW | 0x00000008} if IS_WIN else {"start_new_session": True}  # DETACHED_PROCESS
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **kw)
    return cmd


def describe(cfg):
    rt = feynman_runtime(cfg)
    return {"platform": sys.platform, "feynman_bin": feynman_bin(cfg), "feynman_runtime": rt,
            "feynman_argv": feynman_argv(cfg) if feynman_bin(cfg) else [], "pi_argv": pi_argv(cfg),
            "app_browsers": app_browsers()}


# ---------------------------------------------------------------- choosing a folder (for saving files where the user wants)
def _as_applescript(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def choose_folder(title="Choose a folder", start=None):
    """Show the system's folder chooser. Returns the chosen path, "" if cancelled, or None when no dialog is available
    (the page then asks for a typed path)."""
    start = start if start and os.path.isdir(os.path.expanduser(start)) else os.path.expanduser("~")
    start = os.path.expanduser(start)
    try:
        if IS_MAC:
            script = ("POSIX path of (choose folder with prompt %s default location (POSIX file %s))"
                      % (_as_applescript(title), _as_applescript(start)))
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3600)
            return r.stdout.strip() if r.returncode == 0 else ""
        if IS_WIN:
            ps = ("Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.Form; $f.TopMost = $true;"
                  "$d = New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description = $env:RD_TITLE;"
                  "$d.SelectedPath = $env:RD_START; $d.ShowNewFolderButton = $true;"
                  "if ($d.ShowDialog($f) -eq 'OK') { [Console]::Out.Write($d.SelectedPath) }")
            env = dict(os.environ, RD_TITLE=str(title), RD_START=start)
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True,
                               timeout=3600, env=env, creationflags=NO_WINDOW)
            return r.stdout.strip()
        for argv in (["zenity", "--file-selection", "--directory", "--title=" + str(title), "--filename=" + start.rstrip("/") + "/"],
                     ["kdialog", "--getexistingdirectory", start, "--title", str(title)]):
            if shutil.which(argv[0]):
                r = subprocess.run(argv, capture_output=True, text=True, timeout=3600)
                return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def reveal(path):
    """Show a file or folder in Finder / Explorer / the file manager."""
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(path):
        raise ValueError("That file or folder no longer exists.")
    if IS_MAC:
        subprocess.Popen(["open", "-R", path])
    elif IS_WIN:
        subprocess.Popen(["explorer", "/select," + path], creationflags=NO_WINDOW)
    else:
        subprocess.Popen(["xdg-open", path if os.path.isdir(path) else os.path.dirname(path)])
