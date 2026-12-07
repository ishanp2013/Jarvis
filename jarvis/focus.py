"""Focus mode (study / do-not-disturb): pauses Windows notifications, closes blocked apps, and keeps Chrome off blocked websites.

Two ways to run it:
  block - everything is allowed except what is on the block lists
  allow - everything is blocked except what is on the allow lists
Strict mode: to use something blocked you must say why and Jarvis's AI judges the reason; to end early you need your passkey
or the long puzzle. It is self-control, not a lock: a determined person can still end Jarvis in Task Manager. The session
survives a restart of Jarvis (it resumes until its end time) so closing Jarvis isn't an escape.

How the websites work: Jarvis reads the address bar of the browser window in front (Windows UI Automation, no admin rights and
no browser extension) and sends a blocked page to a local Jarvis page that asks for a reason. Chrome, Edge, Brave, Vivaldi and
Opera are supported; Firefox is not.
"""
import ctypes
import hashlib
import hmac
import logging
import re
import secrets
import threading
import time
from urllib.parse import quote

import psutil

from .config import settings

log = logging.getLogger("focus")

BROWSERS = {"chrome", "msedge", "brave", "vivaldi", "opera", "opera_gx"}
# In allow mode these are never closed (the system, Jarvis itself, the shell); the user's own allow list is added to it.
ALWAYS_OK = {"explorer", "csrss", "winlogon", "lsass", "services", "svchost", "dwm", "python", "pythonw", "msedgewebview2", "system",
             "smss", "wininit", "taskmgr", "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost", "textinputhost",
             "lockapp", "ctfmon", "applicationframehost", "systemsettings", "settings", "ollama app", "ollama", "jarvis", "claude",
             "windowsterminal", "conhost", "widgets", "notification center", "task view", "program manager", "windows input experience"}
MAX_APPROVALS = 3            # reasons Jarvis will accept in one session
MAX_PASS_MINUTES = 10
DENY_COOLDOWN = 90           # seconds before the same thing can be asked for again after a "no"

# ------------------------------------------------------------------ matching (pure functions, unit tested)


def clean_list(value):
    """A list of lowercase non-empty strings from a list, or from text with one item per line or comma."""
    if isinstance(value, str):
        value = re.split(r"[\n,;]+", value)
    out = []
    for v in value or []:
        v = str(v).strip().lower()
        if v and v not in out:
            out.append(v)
    return out


def host_of(text):
    """The website host in an address-bar text ('https://www.youtube.com/watch?v=x' -> 'youtube.com'), or '' when it isn't one
    (a search being typed, chrome:// pages, a new tab, files)."""
    t = (text or "").strip().lower()
    if not t or " " in t:
        return ""
    if re.match(r"^(chrome|edge|about|brave|vivaldi|opera|view-source|file|devtools|chrome-extension|data|blob)[:]", t):
        return ""
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.sub(r"^[^@/]*@", "", t)                      # user:pass@
    host = re.split(r"[/?#:]", t, maxsplit=1)[0].removeprefix("www.")
    return host if "." in host or host == "localhost" else ""


def domain_of(text):
    """What to store for 'a pasted URL or domain': 'https://www.veck.io/play?x=1' -> 'veck.io'."""
    return host_of(text) or re.sub(r"^www\.", "", (text or "").strip().lower()).strip("/")


def site_matches(host, domain):
    return bool(host and domain) and (host == domain or host.endswith("." + domain))


def is_local(host):
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("127.") or host.endswith(".local")


def app_matches(exe, entry):
    """Does the running program name `exe` ('capcut', 'instagram') match a list entry ('CapCut', 'instagram.exe')?"""
    e = re.sub(r"\.exe$", "", (entry or "").strip().lower()).replace(" ", "")
    x = (exe or "").strip().lower().replace(" ", "")
    return bool(e and x) and (x == e or x.startswith(e) or (len(e) >= 4 and e in x))


# ------------------------------------------------------------------ the strict-mode secrets


def hash_passkey(passkey, salt=None):
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", passkey.encode("utf-8"), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${digest}"


def check_passkey(passkey, stored):
    try:
        _, salt, digest = (stored or "").split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hash_passkey(passkey, salt).split("$")[2], digest)


_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # no 0/O/1/I/l: nothing to mistake


def make_puzzle(groups=16, size=4):
    """A long code to copy by hand: 16 groups of 4 characters. It is shown as a picture, so it can't be pasted."""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(size)) for _ in range(groups))


def same_code(a, b):
    norm = lambda s: re.sub(r"[^A-Z0-9]", "", (s or "").upper())
    return bool(norm(a)) and hmac.compare_digest(norm(a), norm(b))


# ------------------------------------------------------------------ talking to Windows


def _dpi_aware():
    try:
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass


def read_address(hwnd):
    """The text of a browser window's address bar, or ''. (Windows UI Automation; the browser must expose it, Chrome does.)"""
    from .tools import uia
    client = uia._client()
    root = client.ElementFromHandle(hwnd)
    found = root.FindFirst(4, client.CreatePropertyCondition(30005, "Address and search bar"))     # NameProperty
    if not found:
        return ""
    pattern = found.GetCurrentPattern(10002)                                                       # ValuePattern
    return pattern.QueryInterface(uia._U().IUIAutomationValuePattern).CurrentValue if pattern else ""


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def _key(vk=0, scan=0, flags=0):
    i = _INPUT(1, _INPUTUNION(ki=_KEYBDINPUT(vk, scan, flags, 0, None)))
    ctypes.windll.user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(_INPUT))


def type_text(text):
    for ch in text:
        _key(0, ord(ch), 0x0004)           # KEYEVENTF_UNICODE
        _key(0, ord(ch), 0x0004 | 0x0002)  # ... key up


def press(vk, ctrl=False):
    if ctrl:
        _key(0x11)
    _key(vk)
    _key(vk, 0, 0x0002)
    if ctrl:
        _key(0x11, 0, 0x0002)


def navigate(hwnd, url):
    """Send the browser window in front to url (Ctrl+L, type it, Enter)."""
    import win32gui
    if win32gui.GetForegroundWindow() != hwnd:
        return False
    press(0x4C, ctrl=True)
    time.sleep(0.12)
    type_text(url)
    time.sleep(0.05)
    press(0x0D)
    return True


TOAST_KEY = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"


def get_toasts():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TOAST_KEY) as k:
            return int(winreg.QueryValueEx(k, "ToastEnabled")[0])
    except OSError:
        return 1


def set_toasts(on):
    """Windows' own 'notifications from apps' switch (no admin rights needed)."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, TOAST_KEY) as k:
        winreg.SetValueEx(k, "ToastEnabled", 0, winreg.REG_DWORD, 1 if on else 0)


# ------------------------------------------------------------------ the engine

JUDGE_SYSTEM = ("You help a student stay focused while studying. They turned on focus mode and now ask for temporary access to something "
                "blocked (an app or a website) and give a reason. Decide if the reason is a genuine, specific study or school need "
                "(for example: watching one specific lecture or tutorial for named coursework, checking a class announcement, "
                "looking something up for a named assignment). Deny vague, leisure or habit reasons ('I'm bored', 'just a quick look', "
                "'for a break', 'music', 'because I want to', trending videos, games, social media scrolling). Be strict but fair. "
                "Reply with JSON only: {\"approve\": true|false, \"minutes\": <1 to 10, only if approved>, "
                "\"reply\": \"one short sentence to the student\"}.")


class Focus:
    def __init__(self, judge=None, say=None, notify=None, port=None):
        self.judge = judge              # callable(system, prompt) -> text, the AI model
        self.say = say or (lambda t: None)
        self.notify = notify or (lambda t, important=False: None)
        self.port = port
        self.lock = threading.RLock()
        self.passes = {}                # "app:capcut" / "site:youtube.com" -> pass expires at
        self.denied_until = {}
        self.approvals = 0
        self.blocked = {"apps": 0, "sites": 0}
        self._puzzle = None
        self._cool = {}
        self._asked = {}
        self._first_close = {}
        self.session = None
        self.on_start = None            # callbacks set by the app: things that follow focus mode (the Discord assistant)
        self.on_finish = None
        self._resume()
        threading.Thread(target=self._loop, daemon=True, name="focus").start()

    # ---- state
    @property
    def active(self):
        return self.session is not None

    def _resume(self):
        s = settings.get("focus_session") or {}
        if s and s.get("ends_at", 0) > time.time():
            self.session = s
            log.info("resuming focus mode until %s", time.strftime("%H:%M", time.localtime(s["ends_at"])))
        elif s:
            self._restore_toasts(s)
            settings.update({"focus_session": {}})

    def status(self):
        s = self.session
        base = {"active": bool(s), "mode": settings.get("focus_mode", "block"), "strict": bool(settings.get("focus_strict", True)),
                "has_passkey": bool(settings.get("focus_passkey"))}
        if s:
            base.update({"mode": s["mode"], "strict": s["strict"], "ends_at": s["ends_at"], "seconds_left": max(0, int(s["ends_at"] - time.time())),
                         "blocked": dict(self.blocked), "approvals_left": max(0, MAX_APPROVALS - self.approvals)})
        return base

    # ---- lists
    def _lists(self, mode):
        """(apps, sites) for the mode. A running session uses the lists as they were when it started, so editing the lists in
        Settings can't be used to escape it."""
        snap = (self.session or {}).get("lists")
        if snap:
            return clean_list(snap.get(f"{mode}_apps")), clean_list(snap.get(f"{mode}_sites"))
        return clean_list(settings.get(f"focus_{mode}_apps")), clean_list(settings.get(f"focus_{mode}_sites"))

    def _passed(self, key):
        return self.passes.get(key, 0) > time.time()

    def _app_passed(self, exe):
        """An approved exception for this program ('app:capcut' covers a program called capcutapp too)."""
        now = time.time()
        return any(k.startswith("app:") and exp > now and app_matches(exe, k[4:]) for k, exp in self.passes.items())

    def app_blocked(self, exe, mode=None):
        mode = mode or (self.session or {}).get("mode") or settings.get("focus_mode", "block")
        exe = (exe or "").lower()
        if exe in BROWSERS or exe in ALWAYS_OK:
            return False
        apps, _ = self._lists(mode)
        listed = any(app_matches(exe, a) for a in apps)
        return (listed if mode == "block" else not listed) and not self._app_passed(exe)

    def site_blocked(self, host, mode=None):
        mode = mode or (self.session or {}).get("mode") or settings.get("focus_mode", "block")
        if not host or is_local(host):
            return False
        _, sites = self._lists(mode)
        listed = any(site_matches(host, d) for d in sites)
        blocked = listed if mode == "block" else not listed
        return blocked and not any(self._passed(f"site:{d}") for d in {host, *host_parts(host)})

    # ---- what would happen
    def preview(self, mode=None):
        """Running apps that starting focus mode would close, so the user can check before confirming."""
        from .tools import windows as win
        mode = mode or settings.get("focus_mode", "block")
        out = []
        for hwnd, title, exe, pid in win._windows():
            if self.app_blocked(exe, mode) and exe not in out:
                out.append(exe)
        return out

    def start(self, minutes=None, mode=None, strict=None):
        with self.lock:
            minutes = int(minutes or settings.get("focus_minutes") or 45)
            mode = mode or settings.get("focus_mode", "block")
            strict = settings.get("focus_strict", True) if strict is None else bool(strict)
            if self.session:
                return {"ok": False, "error": "Focus mode is already on."}
            if not 1 <= minutes <= 12 * 60:
                return {"ok": False, "error": "Pick between 1 minute and 12 hours."}
            if strict and not settings.get("focus_passkey"):
                log.info("strict focus without a passkey: the long puzzle is the only way out")
            s = {"started": time.time(), "ends_at": time.time() + minutes * 60, "mode": mode, "strict": strict,
                 "toasts_before": get_toasts() if settings.get("focus_pause_notifications", True) else None,
                 "lists": {f"{m}_{k}": clean_list(settings.get(f"focus_{m}_{k}")) for m in ("block", "allow") for k in ("apps", "sites")}}
            if s["toasts_before"] is not None:
                try:
                    set_toasts(False)
                except Exception:
                    log.exception("couldn't pause notifications")
                    s["toasts_before"] = None
            self.session, self.passes, self.approvals = s, {}, 0
            self.blocked = {"apps": 0, "sites": 0}
            self._cool.clear()
            self._asked.clear()
            settings.update({"focus_session": s, "focus_mode": mode, "focus_minutes": minutes, "focus_strict": strict})
            log.info("focus mode on: %s, %d min, strict=%s", mode, minutes, strict)
        self._call(self.on_start)
        return {"ok": True, **self.status()}

    def _call(self, fn):
        if fn:
            try:
                fn()
            except Exception:
                log.exception("focus callback")

    def _restore_toasts(self, s):
        if s.get("toasts_before") is not None:
            try:
                set_toasts(bool(s["toasts_before"]))
            except Exception:
                log.exception("couldn't restore notifications")

    def finish(self, why="Focus mode is over."):
        with self.lock:
            s, self.session = self.session, None
            if s:
                self._restore_toasts(s)
            settings.update({"focus_session": {}})
            self._puzzle = None
        if s:
            log.info("focus mode off: %s", why)
            self._call(self.on_finish)
            self.notify(why, important=True)

    # ---- ending early
    def new_puzzle(self):
        self._puzzle = make_puzzle()
        return self._puzzle

    def end(self, answer=None):
        """End focus mode. Not strict: at once. Strict: the passkey, or the exact long puzzle code."""
        s = self.session
        if not s:
            return {"ok": True, "message": "Focus mode wasn't on."}
        if s["strict"]:
            stored = settings.get("focus_passkey")
            ok = bool(answer) and ((stored and check_passkey(str(answer), stored)) or (self._puzzle and same_code(str(answer), self._puzzle)))
            if not ok:
                return {"ok": False, "error": "That isn't right. Strict mode needs your passkey, or the whole puzzle code typed exactly."}
        self.finish("Focus mode ended early.")
        return {"ok": True, "message": "Focus mode ended."}

    def set_passkey(self, new, old=None):
        if self.session and self.session["strict"] and not (old and check_passkey(old, settings.get("focus_passkey") or "")):
            return {"ok": False, "error": "Strict focus is on: you can't change the passkey now."}
        stored = settings.get("focus_passkey")
        if stored and not self.session and old is not None and not check_passkey(old, stored):
            return {"ok": False, "error": "The old passkey isn't right."}
        new = (new or "").strip()
        if len(new) < 6:
            return {"ok": False, "error": "Use at least 6 characters."}
        settings.update({"focus_passkey": hash_passkey(new)})
        return {"ok": True}

    # ---- asking for a blocked thing
    def _key_for(self, target):
        """'youtube' or 'youtube.com' -> 'site:youtube.com' (when it is one of the sites); 'instagram' -> 'app:instagram'."""
        target = re.sub(r"[.]exe$", "", (target or "").strip().lower())
        if "." in target and " " not in target:
            return f"site:{domain_of(target)}"
        for mode in ("block", "allow"):
            for d in self._lists(mode)[1]:
                if d.split(".")[0] == target:
                    return f"site:{d}"
        return f"app:{target}"

    def request_access(self, target, reason):
        """The student says why they need `target`; the AI decides. Returns {ok, reply, minutes?}."""
        s = self.session
        if not s:
            return {"ok": False, "reply": "Focus mode isn't on."}
        target = (target or "").strip().lower()
        key = self._key_for(target)
        reason = (reason or "").strip()
        wait = self.denied_until.get(key, 0) - time.time()
        if wait > 0:
            return {"ok": False, "reply": f"You asked about that a moment ago. Try again in {int(wait)} seconds."}
        if self.approvals >= MAX_APPROVALS:
            return {"ok": False, "reply": f"You've used your {MAX_APPROVALS} exceptions for this session. Finish studying, or end focus mode with your passkey."}
        if len(reason.split()) < 4 or len(reason) < 15:
            return {"ok": False, "reply": "Give me a real reason: what exactly do you need it for?"}
        verdict = {}
        if self.judge:
            try:
                from . import ai
                verdict = ai.parse_json(self.judge(JUDGE_SYSTEM, f"They want: {target}\nTheir reason: {reason}")) or {}
            except Exception:
                log.exception("judge failed")
        if not verdict.get("approve"):
            self.denied_until[key] = time.time() + DENY_COOLDOWN
            return {"ok": False, "reply": str(verdict.get("reply") or "That doesn't sound like studying. Back to work.")[:200]}
        minutes = max(1, min(MAX_PASS_MINUTES, int(verdict.get("minutes") or 5)))
        self.passes[key] = time.time() + minutes * 60
        self.approvals += 1
        log.info("focus exception %s for %d min: %s", key, minutes, reason[:80])
        return {"ok": True, "minutes": minutes, "reply": str(verdict.get("reply") or f"Okay, {minutes} minutes.")[:200]}

    # ---- the watcher
    def _loop(self):
        while True:
            time.sleep(1.2)
            try:
                if self.session:
                    self.enforce_once()
            except Exception:
                log.exception("focus check")
                time.sleep(3)

    def enforce_once(self):
        import win32con
        import win32gui
        from .tools import windows as win
        s = self.session
        if not s:
            return
        if time.time() >= s["ends_at"]:
            self.finish("Time's up. Focus mode is over: nicely done.")
            return
        _dpi_aware()
        now = time.time()
        wins = win._windows()
        for hwnd, title, exe, pid in wins:                      # programs
            if not self.app_blocked(exe):
                continue
            first = self._first_close.setdefault(hwnd, now)
            if now - self._cool.get(("app", hwnd), 0) > 4:
                self._cool[("app", hwnd)] = now
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)  # polite close: the app can still ask to save
                self.blocked["apps"] += 1
                self._announce(f"app:{exe}", exe, "app")
            elif now - first > 12 and s["mode"] == "block":          # a listed app that ignored the polite close
                try:
                    psutil.Process(pid).terminate()
                except psutil.Error:
                    pass
        live = {w[0] for w in wins}
        for h in [h for h in self._first_close if h not in live]:
            self._first_close.pop(h, None)
        fg = win32gui.GetForegroundWindow()                     # websites: the browser window in front
        for hwnd, title, exe, pid in wins:
            if hwnd != fg or exe not in BROWSERS:
                continue
            try:
                host = host_of(read_address(hwnd))
            except Exception:
                continue
            if host and self.site_blocked(host) and now - self._cool.get(("site", hwnd), 0) > 3:
                self._cool[("site", hwnd)] = now
                self.blocked["sites"] += 1
                self._redirect(hwnd, host)
                self._announce(f"site:{host}", host, "site")

    def _redirect(self, hwnd, host):
        port = self.port or 8765
        page = f"http://127.0.0.1:{port}/focus-blocked.html?site={quote(host)}"
        navigate(hwnd, page)

    def _announce(self, key, name, kind):
        """Tell the student once in a while what was blocked and how to ask."""
        if time.time() - self._asked.get(key, 0) < 120:
            return
        self._asked[key] = time.time()
        self.notify(f"Focus mode blocked {name}. " + ("Tell me why you need it if it's for studying." if self.session and self.session["strict"] else ""))
        if kind == "app":
            self.say(f"Focus mode is on, so I closed {name}. If you really need it for studying, tell me why.")


def host_parts(host):
    """'a.b.youtube.com' -> {'b.youtube.com', 'youtube.com'}: the parent domains an exception could be recorded under."""
    parts = host.split(".")
    return {".".join(parts[i:]) for i in range(len(parts) - 1)}
