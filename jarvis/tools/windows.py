"""Windows desktop control: launch, switch, close apps; open sites; system info."""
import difflib
import json
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

import psutil
import win32api
import win32con
import win32gui
import win32process

from ..config import settings

CREATE_NO_WINDOW = 0x08000000

# Friendly names people say -> executable stems, for finding running windows.
ALIASES = {
    "opera gx": "opera", "opera": "opera", "browser": "chrome", "google chrome": "chrome", "chrome": "chrome", "edge": "msedge",
    "discord": "discord", "spotify": "spotify", "outlook": "olk", "outlook classic": "outlook",
    "whatsapp": "whatsapp", "file explorer": "explorer", "explorer": "explorer", "vs code": "code",
    "visual studio code": "code", "notepad": "notepad", "calculator": "calculatorapp",
    "task manager": "taskmgr", "settings": "systemsettings", "steam": "steam",
    "word": "winword", "microsoft word": "winword", "excel": "excel", "microsoft excel": "excel", "powerpoint": "powerpnt",
    "power point": "powerpnt", "microsoft powerpoint": "powerpnt", "onenote": "onenote", "paint": "mspaint", "teams": "ms-teams",
    "microsoft teams": "ms-teams", "terminal": "windowsterminal", "command prompt": "cmd", "microsoft edge": "msedge",
    "photoshop": "photoshop", "firefox": "firefox", "brave": "brave", "telegram": "telegram",
}
# Not the name of an app: "close it" must never match a title with "it" in it.
_NOT_APPS = {"", "it", "this", "that", "them", "these", "those", "everything", "all", "app", "apps", "window", "windows", "the", "a", "my", "one"}
# Executables we never close, whatever the user says.
PROTECTED = {"explorer", "csrss", "winlogon", "lsass", "services", "svchost", "dwm", "python", "pythonw",
             "msedgewebview2", "system", "smss", "wininit"}

_apps_cache = {"t": 0, "apps": []}


def start_apps():
    """Start-menu apps (name, AppID). Cached for 10 minutes."""
    if time.time() - _apps_cache["t"] < 600 and _apps_cache["apps"]:
        return _apps_cache["apps"]
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-StartApps)"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, creationflags=CREATE_NO_WINDOW,
    ).stdout
    try:
        apps = [{"name": a["Name"], "appid": a["AppID"]} for a in json.loads(out)]
    except (ValueError, TypeError):
        apps = []
    _apps_cache.update(t=time.time(), apps=apps)
    return apps


def _best(name, choices, cutoff=0.85):
    """The app that is meant: its name, part of its name, or a slip in spelling it. Merely similar (Teams, Steam) isn't enough."""
    name = name.lower().strip()
    if not name:
        return None
    lowered = {c.lower(): c for c in choices}
    if name in lowered:
        return lowered[name]
    starts = [c for c in lowered if c.startswith(name) or name in c.split()]
    if starts:
        return lowered[min(starts, key=len)]
    m = difflib.get_close_matches(name, list(lowered), n=1, cutoff=cutoff)
    return lowered[m[0]] if m else None


def chrome_path():
    roots = (os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"))
    return next((str(p) for r in roots if r and (p := Path(r) / "Google/Chrome/Application/chrome.exe").exists()), "")


def browser_path():
    p = settings["browser_path"]
    return p if p and Path(p).exists() else chrome_path()


def chrome_profiles():
    """{"personal": folder, "school": folder}: which Chrome profile is which. A school or work account has a domain of its own."""
    found = {}
    try:
        state = Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data/Local State"
        cache = json.loads(state.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError, TypeError):
        return found
    # a profile that is signed in goes before one that isn't
    for folder, info in sorted(cache.items(), key=lambda kv: (not (kv[1].get("user_name") or kv[1].get("hosted_domain")), kv[0] != "Default", kv[0])):
        kind = "school" if info.get("hosted_domain") not in (None, "", "NO_HOSTED_DOMAIN") else "personal"
        found.setdefault(kind, folder)
    return found


_SCHOOL = re.compile(r"\b(?:school|classroom|homework|assignments?|coursework)\b", re.I)
_PERSONAL = re.compile(r"\b(?:personal|my own) (?:account|profile|chrome|gmail|e-?mail|drive|youtube)\b", re.I)


def account_for(text):
    """"school" or "personal": which of your Chrome accounts a task belongs to. Personal unless it's clearly for school."""
    return "school" if _SCHOOL.search(text or "") and not _PERSONAL.search(text or "") else "personal"


def browser_command(url=None, about=""):
    """The command that opens the browser; in Chrome, straight into the right account, so "Who's using Chrome?" never shows."""
    b = browser_path()
    if not b:
        return []
    cmd = [b]
    if Path(b).name.lower() == "chrome.exe":
        profiles = chrome_profiles()
        # of the address only the site counts: a search for "school of rock" isn't for school
        site = urllib.parse.urlsplit(url or "").hostname or ""
        if folder := profiles.get(account_for(f"{about} {site}")) or profiles.get("personal"):
            cmd.append(f"--profile-directory={folder}")
    return cmd + ([url] if url else [])


def open_url(url, about=""):
    if not url.startswith(("http://", "https://", "file:")):
        url = "https://" + url
    cmd = browser_command(url, about)
    if cmd:
        subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)
    else:
        os.startfile(url)
    return f"Opened {url}" + ("" if cmd else " in the default browser (Chrome not found)")


def youtube(query=None):
    if query:
        return open_url("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    return open_url("https://www.youtube.com")


def open_app(name):
    n = name.lower().strip()
    browsing = n in ("browser", "my browser") or re.fullmatch(r"(?:(?:my |the )?(?:school |personal )?)?(?:google )?chrome", n)
    if browsing and browser_path():
        subprocess.Popen(browser_command(about=n), creationflags=CREATE_NO_WINDOW)
        return "Opening your browser."
    apps = start_apps()
    match = _best(n, [a["name"] for a in apps])
    if not match:
        return f"I couldn't find an app called {name}."
    appid = next(a["appid"] for a in apps if a["name"] == match)
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{appid}"], creationflags=CREATE_NO_WINDOW)
    return f"Opening {match}."


def _windows():
    """Visible top-level windows: [(hwnd, title, exe_stem, pid)]."""
    found = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title or title in ("Program Manager", "Windows Input Experience"):
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        try:
            exe = Path(psutil.Process(pid).name()).stem.lower()
        except psutil.Error:
            return True
        if exe == "applicationframehost":  # UWP host: use title instead
            exe = title.lower()
        found.append((hwnd, title, exe, pid))
        return True

    win32gui.EnumWindows(cb, None)
    return found


def _titled(title, words):
    return bool(re.search(rf"(?<!\w){re.escape(words)}(?!\w)", title.lower()))


def find_windows(name, strict=False):
    """The windows of an app. When no program has that name, windows with it in their title (a website in a tab, say).
    strict: only when it's the app's own part of the title ("Essay - Word"), so closing "youtube" can't close a whole browser."""
    n = name.lower().strip()
    if n in _NOT_APPS:
        return []
    stem = ALIASES.get(n, n.replace(" ", ""))
    wins = _windows()
    hits = [w for w in wins if w[2] in (stem, n)] or [w for w in wins if w[2].startswith(stem)]
    if not hits and n not in ALIASES:
        hits = [w for w in wins if _titled(re.split(r"\s[-\u2013\u2014|]\s", w[1])[-1] if strict else w[1], n)]
    return hits


def running_apps():
    seen, apps = set(), []
    for _, title, exe, _ in _windows():
        if exe in seen or exe in ("msedgewebview2",):
            continue
        seen.add(exe)
        apps.append({"app": exe, "title": title[:80]})
    return apps


def switch_to(name):
    hits = find_windows(name)
    if not hits:
        return f"{name} doesn't seem to be open."
    hwnd = hits[0][0]
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    # Windows only lets the foreground process change focus; a synthetic Alt press satisfies that rule.
    win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
    try:
        win32gui.SetForegroundWindow(hwnd)
    finally:
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    return f"Switched to {hits[0][1]}."


def close_target(name):
    """Describe what closing `name` would affect, without doing it (for the confirmation card)."""
    hits = [w for w in find_windows(name, strict=True) if w[2] not in PROTECTED]
    return hits


def close_app(name):
    hits = close_target(name)
    if not hits:
        return f"{name} doesn't seem to be open."
    for hwnd, *_ in hits:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)  # polite close: apps can still ask to save
    return f"Asked {len(hits)} {name} window(s) to close."


def system_info():
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    info = {
        "cpu_percent": psutil.cpu_percent(interval=0.3),
        "ram_used_gb": round(vm.used / 2**30, 1),
        "ram_total_gb": round(vm.total / 2**30, 1),
        "ram_percent": vm.percent,
        "disk_free_gb": round(disk.free / 2**30, 1),
        "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
    }
    bat = psutil.sensors_battery()
    if bat:
        info["battery_percent"] = round(bat.percent)
        info["plugged_in"] = bool(bat.power_plugged)
    return info


def top_processes(n=5):
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            procs.append((p.info["memory_info"].rss, p.info["name"]))
        except (psutil.Error, AttributeError, TypeError):
            pass
    agg = {}
    for rss, name in procs:
        agg[name] = agg.get(name, 0) + rss
    top = sorted(agg.items(), key=lambda kv: -kv[1])[:n]
    return [{"name": k, "ram_mb": round(v / 2**20)} for k, v in top]


def media_key(action):
    keys = {"volume up": win32con.VK_VOLUME_UP, "volume down": win32con.VK_VOLUME_DOWN,
            "mute": win32con.VK_VOLUME_MUTE, "play pause": win32con.VK_MEDIA_PLAY_PAUSE,
            "next": win32con.VK_MEDIA_NEXT_TRACK, "previous": win32con.VK_MEDIA_PREV_TRACK}
    vk = keys.get(action)
    if vk is None:
        return "Unknown media action."
    for _ in range(5 if action.startswith("volume") else 1):
        win32api.keybd_event(vk, 0, 0, 0)
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
    return "Done."


def lock_pc():
    import ctypes
    ctypes.windll.user32.LockWorkStation()
    return "Locking the computer."


def power_action(action, delay=30):
    """Restart or shut down after a countdown, using Windows' own shutdown command. cancel_power() stops it."""
    flag = {"restart": "/r", "reboot": "/r", "shutdown": "/s", "shut down": "/s"}.get(action.lower().strip())
    if not flag:
        return f"I can restart or shut down the laptop, not {action}."
    verb = "Restarting" if flag == "/r" else "Shutting down"
    r = subprocess.run(["shutdown", flag, "/t", str(int(delay)), "/c", f"Jarvis: {verb.lower()} in {int(delay)} seconds."],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0:
        return f"Windows refused: {(r.stderr or r.stdout).strip()[:120]}"
    return f"{verb} the laptop in {int(delay)} seconds. Say cancel shutdown to stop it."


def cancel_power():
    r = subprocess.run(["shutdown", "/a"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    return "Cancelled the restart or shutdown." if r.returncode == 0 else "There was no restart or shutdown to cancel."


def save_screenshot():
    """Saves the current screen to Pictures\\Screenshots and returns the path."""
    import datetime as dt
    from . import screen, system
    folder = system._known_folder("Pictures") / "Screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / dt.datetime.now().strftime("Jarvis %Y-%m-%d %H-%M-%S.png")
    path.write_bytes(screen.capture(max_width=10000))
    return str(path)
