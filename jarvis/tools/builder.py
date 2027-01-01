"""Builder: Jarvis changes himself through a coding tool: Claude Code (Anthropic) or Codex (OpenAI).

It uses whichever one is installed and signed in on this computer (setting builder_ai: "auto", "claude" or "codex").

1. You say what you want ("add a christmas theme to the UI").
2. Builder takes a snapshot of the Jarvis folder as it is now (saved or not) and makes a throwaway copy of it, so the
   Jarvis you're using is untouched. Claude Code may only read and edit files in that copy: no commands, no web. Codex
   can also run commands, inside its own sandbox: it can only write to the copy and has no network, but the sandbox does
   not stop it reading other files on this computer.
3. The tests run, and if the look changed, a screenshot is taken before and after.
4. An approval card shows the preview. Say "yes" or "no", or click.
5. Yes: the change is applied to your files (nothing is committed or pushed) and Jarvis restarts.
   "Undo the last change" takes it out again."""
import base64
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import system
from ..config import HOME, settings

log = logging.getLogger("builder")
ROOT = Path(__file__).resolve().parents[2]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PERSONAL_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com",
                    "me.com", "yahoo.com", "proton.me", "protonmail.com", "aol.com", "gmx.com", "zoho.com"}
PRIVATE = ("notes", ".vacuum-venv", "_shots.py", "_spike.py", "nothing")   # never copied into the working copy
GUIDE = ("You are improving Jarvis, a Python/JavaScript personal assistant (this folder is a throwaway working copy). "
         "Make the change below carefully, in the existing style. Keep every existing feature working and keep the tests "
         "in tests/ passing. Don't add network services, telemetry, new accounts or secrets, and don't weaken the safety "
         "rules (approval cards, permissions, private mode). A change to the look must be visible by default when "
         "ui/index.html is opened in a plain browser with no backend, because that is how it is previewed. When you "
         "finish, reply with two or three plain sentences saying what changed, with no markdown. Only open files inside this "
         "folder.\n\nThe request:\n")

# A request to change Jarvis himself, said plainly: a change word plus something that means "you".
_VERB = r"(?:add|make|change|give|put|redesign|restyle|update|create|remove|improve)"
_UI = r"(?:u\.? ?i\.?|user interface|interface|dashboard)"
ASK_RE = re.compile(
    rf"^(?:(?:can|could|will) you |please |hey |jarvis,? |ok(?:ay)?,? |i (?:want|need|would like)(?: you)? to |i'd like(?: you)? to |i wanna )*(?:"
    rf"(?:tell|ask) (?:claude(?: code)?|codex) to (?P<told>.+)"
    rf"|(?P<plain>{_VERB}\b.*?(?:\b(?:to|on|in|of|for) (?:the |your |my |jarvis'?s? )?(?:{_UI}|jarvis(?: app)?)\b.*"
    rf"|\b(?:the |your |jarvis'?s? ){_UI}\b.*"
    rf"|\byour (?:look|design|colou?r ?scheme|colou?rs|theme|code)\b.*"
    rf"|\ba?n? ?[a-z]+ theme$))"
    rf"|(?P<self>(?:add|give)\b.+\b(?:to )?yourself\b.*))$", re.I)
_NOT_ABOUT_JARVIS = re.compile(r"\b(?:power ?point|presentation|slides?|document|spreadsheet|essay|notes?|playlist|video|"
                               r"email|message|task|to-?do|calendar|folder|website|game)\b", re.I)


# Other things that have a theme or a look: only about Jarvis when he's named too ("add a Spotify button to your dashboard")
_OTHER_THING = re.compile(r"\b(?:windows|chrome|edge|browser|firefox|opera|discord|spotify|youtube|telegram|whatsapp|slack|notion|steam|phone|laptop|computer|pc|"
                          r"desktop|wallpaper|taskbar|keyboard|mouse|vs ?code|word|excel|notepad|terminal|house|room|lights?)\b", re.I)
_JARVIS = re.compile(rf"\b(?:jarvis|yourself|your|(?:the|my) {_UI})(?!\w)", re.I)


def wants_change(text):
    """The change being asked for, or None if this isn't a request to change Jarvis."""
    m = ASK_RE.match((text or "").strip().rstrip(".!?"))
    if not m:
        return None
    if m.group("told"):
        return m.group("told")
    whole = m.group("plain") or m.group("self")
    if _NOT_ABOUT_JARVIS.search(whole) or _OTHER_THING.search(whole) and not _JARVIS.search(whole):
        return None
    return None if re.match(r"(?:give|send|show) me your code\b", whole, re.I) else whole


TOOL_NAMES = {"claude": "Claude Code", "codex": "Codex"}
LOGIN = {"claude": "claude auth login", "codex": "codex login"}


def cli(tool="claude"):
    exe = shutil.which(tool)
    if exe:
        return exe
    for p in (Path.home() / ".local" / "bin" / f"{tool}.exe", Path(os.environ.get("APPDATA", "")) / "npm" / f"{tool}.cmd"):
        if p.exists():
            return str(p)
    return None


def _ask(*cmd):
    try:
        return subprocess.run(list(cmd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                              stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None


def signed_in(tool):
    """Ask the tool itself: a saved account name can outlive the sign-in."""
    exe = cli(tool)
    if not exe:
        return False
    if tool == "codex":
        r = _ask(exe, "login", "status")
        return bool(r) and r.returncode == 0
    r = _ask(exe, "auth", "status")
    try:
        return bool(r) and bool(json.loads(r.stdout).get("loggedIn"))
    except (ValueError, AttributeError):
        return False


def personal(tool):
    """True for a personal email domain, False for a company or school one, None if it can't be told (an API key, say).
    The address is never returned or logged."""
    try:
        if tool == "codex":
            home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
            token = json.loads((home / "auth.json").read_text(encoding="utf-8"))["tokens"]["id_token"].split(".")[1]
            email = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))).get("email") or ""
        else:
            data = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8"))
            email = (data.get("oauthAccount") or {}).get("emailAddress") or ""
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None
    return email.lower().split("@")[-1] in PERSONAL_DOMAINS if "@" in email else None


def status():
    """Which tool Builder would use, and whether it is ready. With "auto": the first one that is signed in, Claude Code first
    because it can be held to reading and editing files."""
    want = settings.get("builder_ai")
    tools = [want] if want in TOOL_NAMES else list(TOOL_NAMES)
    installed = [t for t in tools if cli(t)]
    ready = next((t for t in installed if signed_in(t)), None)
    tool = ready or (installed[0] if installed else None)
    return {"tool": tool, "installed": bool(installed), "signed_in": bool(ready), "personal": personal(ready) if ready else None,
            "confirmed": bool(settings.get("builder_account_confirmed"))}


def check_allowed():
    """The tool to use, or a RuntimeError saying what is missing."""
    s = status()
    name = TOOL_NAMES.get(s["tool"])
    if not s["installed"]:
        raise RuntimeError("Neither Claude Code nor Codex is installed on this laptop, so I can't change my own code.")
    if not s["signed_in"]:
        raise RuntimeError(f"{name} isn't signed in. Open a terminal, run {LOGIN[s['tool']]}, and sign in.")
    if not s["personal"] and not s["confirmed"]:
        raise RuntimeError(f"{name} isn't signed in with an account I can tell is a personal one. If you're allowed to use it for "
                           "this, tick the box under Settings, Builder.")
    return s["tool"]


def _git(*args, cwd=None, env=None, timeout=120):
    r = subprocess.run(["git", *args], cwd=str(cwd or ROOT), capture_output=True, timeout=timeout, creationflags=NO_WINDOW,
                       env={**os.environ, **env} if env else None)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {(r.stderr or r.stdout).decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout                                                       # bytes: a patch must stay byte for byte


def snapshot():
    """A commit of the folder exactly as it is now, made through a scratch index: no branch, index or file is touched."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_AUTHOR_NAME": "Jarvis Builder", "GIT_AUTHOR_EMAIL": "builder@jarvis.local",
               "GIT_COMMITTER_NAME": "Jarvis Builder", "GIT_COMMITTER_EMAIL": "builder@jarvis.local"}
        _git("read-tree", "HEAD", env=env)
        _git("add", "-A", env=env)
        present = [p for p in PRIVATE if (ROOT / p).exists()]
        if present:
            _git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", *present, env=env)
        tree = _git("write-tree", env=env).decode().strip()
        return _git("commit-tree", tree, "-p", "HEAD", "-m", "Builder snapshot", env=env).decode().strip()


def _python():
    exe = Path(sys.executable)
    w = exe.with_name("python.exe")
    return str(w if w.exists() else exe)


def _run(cmd, folder, seconds, **kw):
    """Run a program in the working copy. Out of time, everything it started is ended too (ending only the launcher would leave the
    rest running, and Jarvis waiting for it)."""
    import psutil
    late = threading.Event()

    def end():
        late.set()
        for child in psutil.Process().children():
            try:
                if Path(child.cwd()) == Path(folder).resolve():
                    system.kill_tree(child.pid)
            except (psutil.Error, OSError):
                pass

    timer = threading.Timer(seconds, end)
    timer.daemon = True
    timer.start()
    try:
        r = subprocess.run(cmd, cwd=str(folder), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=NO_WINDOW, **kw)
    finally:
        timer.cancel()
    if late.is_set():
        raise RuntimeError("It was taking too long, so I stopped it.")
    return r


def run_tests(folder):
    """The set of failing tests, or None if the tests could not run at all."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:     # never your real settings, tasks or builds
        r = _run([_python(), "-W", "ignore", "-m", "unittest", "discover", "-s", "tests"], folder, 900,
                 env={**os.environ, "LOCALAPPDATA": data}, stdin=subprocess.DEVNULL)
    out = r.stderr or ""
    if not re.search(r"^Ran \d+ test", out, re.M):
        return None
    return set(re.findall(r"^(?:FAIL|ERROR): (.+)$", out, re.M))


def screenshot(folder, target):
    """A picture of the dashboard page from `folder`, using Edge without a window. Returns True if it worked."""
    edge = next((p for p in (Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                             for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists()), None)
    page = Path(folder) / "ui" / "index.html"
    if not edge or not page.exists():
        return False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # a copy of the page without the loading screen, which would otherwise be all the picture shows
        shutil.copytree(page.parent, Path(tmp) / "ui")
        copy = Path(tmp) / "ui" / "index.html"
        copy.write_text(copy.read_text(encoding="utf-8").replace("</head>", "<style>#boot{display:none!important}</style></head>"), encoding="utf-8")
        try:
            subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={Path(tmp) / 'edge'}",
                            "--window-size=1280,800", "--virtual-time-budget=3000", f"--screenshot={target}", copy.as_uri()],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return Path(target).exists()


def run_claude(folder, request):
    r = _run([cli(), "-p", GUIDE + request, "--output-format", "text", "--permission-mode", "acceptEdits",
              "--tools", "Read,Edit,Write,Glob,Grep", "--strict-mcp-config", "--setting-sources", "project"],
             folder, int(settings.get("builder_timeout_min") or 20) * 60, stdin=subprocess.DEVNULL)
    said = (r.stdout or "").strip() or (r.stderr or "").strip()
    if r.returncode != 0:
        raise RuntimeError(f"Claude Code stopped with an error: {said[-300:]}")
    return said[-900:]


def run_codex(folder, request):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        last = Path(tmp) / "reply.txt"
        cmd = [cli("codex"), "exec", "--sandbox", "workspace-write", "--ignore-user-config", "--ephemeral",
               "-c", "sandbox_workspace_write.network_access=false", "-c", "web_search=disabled",
               "--cd", str(folder), "--output-last-message", str(last)]
        if os.name == "nt":
            cmd += ["-c", "windows.sandbox=unelevated"]                  # the Windows sandbox that needs no admin approval
        # the request goes in on stdin ("-"): a .cmd launcher would mangle a many-line argument
        r = _run(cmd + ["-"], folder, int(settings.get("builder_timeout_min") or 20) * 60, input=GUIDE + request)
        reply = last.read_text(encoding="utf-8", errors="replace").strip() if last.exists() else ""
    if r.returncode != 0:
        raise RuntimeError(f"Codex stopped with an error: {(r.stderr or r.stdout or '').strip()[-300:]}")
    return (reply or (r.stdout or "").strip())[-900:]


class Builder:
    def __init__(self, store, say, show_card, restart, work=None):
        """say(text, asking): speak; show_card(job_id, preview, images): the approval card; restart(): restart Jarvis."""
        self.store, self.say, self.show_card, self.restart = store, say, show_card, restart
        self.work = Path(work or HOME / "builder")
        self.busy, self.born = False, time.time()

    # ---------------- 1. build in a copy
    def start(self, request):
        tool = check_allowed() or "claude"
        if self.busy:
            return "I'm still building the last change. I'll tell you when it's ready."
        stamp = time.strftime("%Y%m%d-%H%M%S")
        job = self.store.add_job("builder", request[:200], {"request": request, "dir": str(self.work / stamp), "tool": tool})
        self.busy = True
        threading.Thread(target=self._run, args=(job,), daemon=True, name="builder").start()
        self.store.log("agent", f"Builder started: {request[:150]}", "builder")
        return "On it. I'm building it in a separate copy, and I'll show you a preview before anything changes."

    def _run(self, job_id):
        d = self.store.job(job_id)["data"]
        folder = Path(d["dir"])
        tree, patch = folder / "copy", folder / "change.patch"
        try:
            self.store.update_job(job_id, state="running", step="copy")
            folder.mkdir(parents=True, exist_ok=True)
            base = snapshot()
            _git("worktree", "add", "-q", "--detach", str(tree), base, timeout=300)
            baseline = run_tests(tree) or set()                                   # tests that already failed aren't this change's fault
            before = screenshot(tree, folder / "before.png")
            _git("checkout", "-q", "--", ".", cwd=tree)                          # drop anything the tests left behind
            _git("clean", "-q", "-f", "-d", cwd=tree)
            tool = d.get("tool") or "claude"
            self.store.update_job(job_id, step=TOOL_NAMES[tool].lower())
            summary = (run_codex if tool == "codex" else run_claude)(tree, d["request"])
            _git("add", "-A", cwd=tree)
            diff = _git("diff", "--cached", "--binary", base, cwd=tree)
            if not diff.strip():
                self._cleanup(folder)
                self.store.update_job(job_id, state="done", step="no changes")
                self.say(f"I didn't change anything. {summary[:250]}", False)
                return
            patch.write_bytes(diff)
            files = _git("-c", "core.quotepath=off", "diff", "--cached", "--name-only", base, cwd=tree).decode("utf-8", "replace").splitlines()
            self.store.update_job(job_id, step="tests")
            after = run_tests(tree)
            new = None if after is None else sorted(after - baseline)
            tests = ("The tests could not run" if new is None else
                     f"{len(new)} test(s) broke: " + ", ".join(n.split(" (")[0] for n in new[:4]) if new else "Nothing new broke")
            shots = bool(before and any(f.startswith("ui/") for f in files) and screenshot(tree, folder / "after.png"))
            data = {**d, "summary": summary, "files": files, "tests": tests, "broke": new is None or bool(new), "shots": shots}
            self.store.update_job(job_id, state="ready", step="waiting for you", data=data)
            self.store.log("agent", f"Builder finished: {len(files)} file(s). {tests}", "builder")
            self._remove_copy(tree)
            self.card(job_id)
            self.say(f"I've built it, and the preview is on the card. {tests + ', so I would say no. ' if data['broke'] else ''}"
                     "Should I apply it? Say yes or no.", True)
        except Exception as e:
            log.exception("builder job %s", job_id)
            self.store.update_job(job_id, state="failed", error=str(e)[:400])
            self.store.log("agent", f"Builder failed: {str(e)[:200]}", "builder")
            self._cleanup(folder)
            self.say(f"I couldn't build that. {str(e)[:200]}", False)
        finally:
            self.busy = False

    def card(self, job_id):
        d = self.store.job(job_id)["data"]
        images = []
        if d.get("shots"):
            for label, name in (("Before", "before.png"), ("After", "after.png")):
                try:
                    images.append({"label": label, "src": "data:image/png;base64," + base64.b64encode((Path(d["dir"]) / name).read_bytes()).decode()})
                except OSError:
                    pass
        preview = {"change": d["request"], "summary": d["summary"], "files": ", ".join(d["files"][:12]), "tests": d["tests"]}
        self.show_card(job_id, preview, images)

    def restore(self):
        """Put the cards back for changes that were still waiting when Jarvis last closed, and close the ones he was in the middle of."""
        for j in self.store.jobs(states=("queued", "running"), limit=50):
            if j["kind"] == "builder" and j["created"] < self.born:
                self.store.update_job(j["id"], state="failed", error="Jarvis closed before this was finished.")
                if self.work.resolve() in Path(j["data"].get("dir") or "x").resolve().parents:
                    self._cleanup(Path(j["data"]["dir"]))
        for j in self.store.jobs(states=("ready",), limit=50):
            if j["kind"] == "builder" and Path(j["data"].get("dir", "?"), "change.patch").exists():
                self.card(j["id"])

    # ---------------- 2. apply, discard, undo
    def _job(self, job_id, state):
        j = self.store.job(int(job_id))
        return j if j and j["kind"] == "builder" and j["state"] == state else None

    def apply(self, job_id):
        job = self._job(job_id, "ready")
        if not job:
            return "That change isn't waiting any more."
        patch = Path(job["data"]["dir"]) / "change.patch"
        try:
            _git("apply", "--check", "--whitespace=nowarn", str(patch))
        except RuntimeError:
            return "The files have changed since I built that, so it no longer fits. Ask me to build it again."
        _git("apply", "--whitespace=nowarn", str(patch))
        self.store.update_job(job["id"], state="applied", step="applied")
        self.store.log("agent", "Builder change applied (not committed)", "builder")
        self.restart()
        return "Done. I'm restarting with the change. Say 'undo the last change' if you don't like it."

    def discard(self, job_id):
        job = self._job(job_id, "ready")
        if not job:
            return "There's no such change waiting."
        self._cleanup(Path(job["data"]["dir"]))
        self.store.update_job(job["id"], state="discarded", step="discarded")
        self.store.log("agent", "Builder change discarded", "builder")
        return "Okay, I threw it away. Nothing changed."

    def undo_last(self):
        done = sorted((j for j in self.store.jobs(states=("applied",), limit=50) if j["kind"] == "builder"), key=lambda j: -j["id"])
        if not done:
            return "There's no change of mine to undo."
        patch = Path(done[0]["data"]["dir"]) / "change.patch"
        try:
            _git("apply", "-R", "--check", "--whitespace=nowarn", str(patch))
        except (RuntimeError, OSError):
            return "Those files have been edited since, so I can't take the change out cleanly. I left everything as it is."
        _git("apply", "-R", "--whitespace=nowarn", str(patch))
        self.store.update_job(done[0]["id"], state="undone", step="undone")
        self.store.log("agent", "Builder change undone", "builder")
        self.restart()
        return "Undone. I'm restarting without it."

    def _remove_copy(self, tree):
        try:
            if Path(tree).exists():
                _git("worktree", "remove", "--force", str(tree))
        except Exception as e:
            log.warning("removing the working copy: %s", e)

    def _cleanup(self, folder):
        self._remove_copy(Path(folder) / "copy")
        shutil.rmtree(folder, ignore_errors=True)
