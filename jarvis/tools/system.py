"""Operator's hands on the system: folders and files, and Windows commands.

Rule (the user's): Jarvis just does things, and asks first only for major ones.
- Runs straight away: making folders; moving, copying and renaming files (when your own words asked for it);
  commands that only look at things (listing, searching, network and system info).
- Asks first (approval card): deleting anything (always to the Recycle Bin, never permanently), and any command that
  isn't on the known-harmless list (installing, uninstalling, changing settings, stopping programs, the registry...).
- Never: Windows' own folders, Program Files, other people's profiles, or Jarvis's private data folder."""
import os
import re
import shutil
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
HOME = Path(os.path.expanduser("~"))

# --------------------------------------------------------------- where Jarvis may and may not work
_PROTECTED = [Path(os.environ.get("SystemRoot", r"C:\Windows")), Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
              Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")), Path(os.environ.get("ProgramData", r"C:\ProgramData")),
              HOME / "AppData", Path(os.environ.get("LOCALAPPDATA", str(HOME / "AppData" / "Local"))) / "JarvisAssistant",
              HOME / ".ssh", HOME / ".gnupg", HOME / "NTUSER.DAT",
              *(Path(os.environ.get("SystemDrive", "C:") + "\\") / n for n in ("Recovery", "$Recycle.Bin", "System Volume Information"))]
_NAMED = {"desktop": "Desktop", "documents": "Documents", "my documents": "Documents", "downloads": "Downloads",
          "pictures": "Pictures", "photos": "Pictures", "music": "Music", "videos": "Videos", "onedrive": "OneDrive", "home": ""}


def _known_folder(name):
    try:  # Documents/Desktop may be redirected (OneDrive); ask Windows where they really are
        from win32com.shell import shell, shellcon
        csidl = {"Desktop": shellcon.CSIDL_DESKTOPDIRECTORY, "Documents": shellcon.CSIDL_PERSONAL,
                 "Pictures": shellcon.CSIDL_MYPICTURES, "Music": shellcon.CSIDL_MYMUSIC, "Videos": shellcon.CSIDL_MYVIDEO}.get(name)
        if csidl is not None:
            return Path(shell.SHGetFolderPath(0, csidl, None, 0))
    except Exception:
        pass
    return HOME / name


def _named(p):
    """'my desktop\\x' -> the real Desktop folder with x in it, or None when it doesn't start with a folder name like that."""
    low = p.lower().removeprefix("my ")
    for key, folder in sorted(_NAMED.items(), key=lambda kv: -len(kv[0])):
        if low == key or low.startswith(key + "\\"):
            base = _known_folder(folder) if folder else HOME
            rest = p[len(p) - len(low) + len(key):].lstrip("\\")
            return (base / rest) if rest else base
    return None


def _in_home(rest):
    """A path inside your user folder. Desktop, Documents... may really be in OneDrive."""
    if not (HOME / rest).exists():
        if (found := _named(re.sub(r"^onedrive\\", "", rest, flags=re.I))) is not None:
            return found
    return HOME / rest


def resolve(path):
    """A real path from what was said: an absolute path, '~/...', or 'Documents/School', 'my desktop'."""
    p = str(path).strip().strip('"').replace("/", "\\")
    if p.startswith("\\") and not p.startswith("\\\\") and _named(p[1:]) is not None:      # "/Desktop/x"
        p = p[1:]
    if (found := _named(p)) is not None:
        return found
    if p == "~" or p.startswith("~\\"):
        return _in_home(p[2:]) if p[2:] else HOME
    path = Path(p)
    # The AI sometimes guesses a user name (C:\Users\Someone\Desktop\x): if that folder doesn't exist on this PC,
    # read the rest of the path from your own folders instead.
    parts = path.parts
    if path.is_absolute() and len(parts) > 3 and parts[1].lower() == "users" and (
            parts[2].lower() == HOME.name.lower() or not Path(*parts[:3]).exists()):
        return _in_home("\\".join(parts[3:]))
    return path if path.is_absolute() else _known_folder("Documents") / path


def _real(path):
    """Where a path really leads: short names (PROGRA~1), links and \\\\?\\ spellings undone."""
    p = os.path.realpath(path)
    return Path(p[4:] if p.startswith("\\\\?\\") and p[5:6] == ":" else p)


def check_allowed(path, whole=False):
    """Raises if the path is somewhere Jarvis must never change. whole: the folder itself is to be moved, renamed or deleted."""
    text = str(path).replace("/", "\\")
    if re.match(r"\\\\[?.]\\|\\\\[^\\]+\\[^\\]*\$", text):       # \\?\C:\..., \\localhost\C$\...
        raise RuntimeError(f"I won't use the path {path}: write it the ordinary way, like C:\\folder.")
    real = Path(os.path.abspath(path))
    places = {real, _real(real)}
    for here in places:
        if len(here.parts) <= 2:  # a whole drive, or C:\Users
            raise RuntimeError(f"I won't change {here} itself: that's a whole drive or the users folder.")
        for prot in _PROTECTED:
            if here.is_relative_to(prot) or here.is_relative_to(_real(prot)):
                raise RuntimeError(f"{here} is in a protected system folder ({prot}); I don't change things there.")
            if whole and prot.is_relative_to(here):
                raise RuntimeError(f"I won't do that to the whole folder {here}: there are protected things in it.")
    if whole and (real == HOME or real in {_known_folder(n) for n in _NAMED.values() if n}):
        raise RuntimeError(f"I won't do that to your whole {real.name} folder, only to things in it.")
    users = Path(os.environ.get("SystemDrive", "C:") + "\\Users")
    here = _real(real)
    if here.is_relative_to(users) and here.relative_to(users).parts[0].lower() != HOME.name.lower():
        raise RuntimeError("That's in another person's user folder; I only work in yours.")
    return real


# --------------------------------------------------------------- files and folders
def create_folder(path):
    p = check_allowed(resolve(path))
    p.mkdir(parents=True, exist_ok=True)
    return f"Made the folder {p}."


def _dest(src, dest):
    d = check_allowed(resolve(dest))
    # "move notes.txt to Desktop/Work" with no Work yet: that's a folder to make, not a new name for the file
    into = d.is_dir() or not d.exists() and (str(dest).rstrip().endswith(("/", "\\")) or src.is_file() and not d.suffix)
    d = d / src.name if into else d
    if src.is_dir() and (d == src or src in d.parents):
        raise RuntimeError(f"I can't put {src.name} inside itself.")
    return d


def move(src, dest):
    s = check_allowed(resolve(src), whole=True)
    if not s.exists():
        raise RuntimeError(f"{s} doesn't exist.")
    d = _dest(s, dest)
    if d.exists():
        raise RuntimeError(f"{d} already exists; I won't overwrite it.")
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(s), str(d))
    return f"Moved {s.name} to {d.parent}."


def copy(src, dest):
    s = check_allowed(resolve(src))
    if not s.exists():
        raise RuntimeError(f"{s} doesn't exist.")
    d = _dest(s, dest)
    if d.exists():
        raise RuntimeError(f"{d} already exists; I won't overwrite it.")
    d.parent.mkdir(parents=True, exist_ok=True)
    (shutil.copytree if s.is_dir() else shutil.copy2)(str(s), str(d))
    return f"Copied {s.name} to {d.parent}."


def rename(path, new_name):
    s = check_allowed(resolve(path), whole=True)
    if not s.exists():
        raise RuntimeError(f"{s} doesn't exist.")
    if re.search(r'[\\/:*?"<>|]', new_name):
        raise RuntimeError("A file name can't contain \\ / : * ? \" < > |")
    d = s.with_name(new_name)
    if d.exists() and (d.name == s.name or d.name.lower() != s.name.lower()):       # only the capitals changing is fine
        raise RuntimeError(f"{d.name} already exists there.")
    s.rename(d)
    return f"Renamed {s.name} to {d.name}."


def _has_bin(path):
    import win32file
    return win32file.GetDriveType(path.anchor) == win32file.DRIVE_FIXED


def recycle(path):
    """Moves a file or folder to the Recycle Bin (never a permanent delete). Callers ask the user first."""
    s = check_allowed(resolve(path), whole=True)
    if not s.exists():
        raise RuntimeError(f"{s} doesn't exist.")
    from win32com.shell import shell, shellcon
    if not _has_bin(s):
        raise RuntimeError(f"{s.name} is on a drive without a Recycle Bin, so deleting it would be for good. I left it there.")
    # the last flag makes Windows ask you itself when something is too big for the bin and would be deleted for good
    flags = shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI | 0x4000
    code, aborted = shell.SHFileOperation((0, shellcon.FO_DELETE, str(s), None, flags))
    if code or aborted or s.exists():
        raise RuntimeError(f"Windows didn't move {s.name} to the Recycle Bin (code {code}).")
    return f"Moved {s.name} to the Recycle Bin. You can restore it from there."


def list_folder(path, limit=40):
    p = resolve(path)
    if not p.is_dir():
        raise RuntimeError(f"{p} isn't a folder.")
    items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    return {"folder": str(p), "items": [(x.name + ("\\" if x.is_dir() else "")) for x in items[:limit]],
            "more": max(0, len(items) - limit)}


# --------------------------------------------------------------- Windows commands
# Commands that only look at things run straight away; everything else is "major", and the user approves it first. A command counts as
# looking only when every piece of it is understood: known commands, known options, plain words. Anything else asks.
_LOOK = {"get-date", "get-process", "get-service", "get-computerinfo", "get-netipaddress", "get-netadapter", "get-nettcpconnection",
         "get-volume", "get-psdrive", "get-location", "get-hotfix", "get-wmiobject", "get-ciminstance", "get-printer", "get-command",
         "get-help", "get-uptime", "get-eventlog", "get-winevent", "resolve-path", "measure-object"}
_LOOK_FILES = {"get-childitem", "dir", "ls", "get-item", "get-itemproperty", "test-path", "get-filehash", "get-acl", "tree"}
_READ_FILES = {"get-content", "type", "cat", "select-string", "findstr"}
# programs, with the only options they may have
_PROGRAMS = {"whoami": r"/(?:all|user|groups|priv)", "hostname": None, "ipconfig": r"/(?:all|displaydns)", "systeminfo": None,
             "tasklist": r"/(?:v|svc)", "getmac": r"/v", "driverquery": r"/v", "ver": None, "netstat": r"-[abefnoqrst]+",
             "ping": r"-[46n]", "tracert": r"-[46dh]", "nslookup": None, "test-connection": r"-(?:count|quiet|targetname)"}
_FILTERS = {"select-object", "select", "sort-object", "sort", "format-table", "ft", "format-list", "fl", "measure-object", "measure",
            "out-string", "convertto-json", "convertto-csv", "group-object", "group", "select-string", "findstr"}
_WHERE = {"where-object", "where", "?"}
_OPTIONS = set("""path literalpath filter include exclude recurse file directory force name id depth first last skip property descending
ascending unique expandproperty autosize wrap sum average maximum minimum count format uformat addressfamily interfacealias interfaceindex
driveletter psprovider classname class tail totalcount head raw encoding algorithm logname newest maxevents entrytype pattern simplematch
casesensitive erroraction status displayname line word character groupby hidden module width compress noelement notypeinformation state
localport remoteport ea hidetableheaders""".split())
_TOKEN = re.compile(r"""\s+|'[^']*'|"[^"$`]*"|\{[^{}]*\}|\||[\w.\-:\\/*?~,+]+""")
_COMPARE = r"-(?:i|c)?(?:eq|ne|gt|ge|lt|le|like|notlike|match|notmatch|contains|in)"
_VALUE = r"(?:'[^']*'|\"[^\"$`]*\"|\d+(?:\.\d+)?(?:kb|mb|gb)?|\$(?:true|false|null))"
_BLOCK = re.compile(rf"\{{\s*\$_\.\w+(?:\s+{_COMPARE}\s+{_VALUE})?(?:\s+-(?:and|or)\s+\$_\.\w+(?:\s+{_COMPARE}\s+{_VALUE})?)*\s*\}}", re.I)
_HOST = re.compile(r"(?=.{1,80}$)[a-z0-9-]{1,30}(?:\.[a-z0-9-]{1,30})*|[0-9a-f:]{3,45}", re.I)
# places and names that can hold keys, passwords or private data: looking there asks first
_SECRET = re.compile(r"(?:^|[\\/])\.\w|appdata|application data|local settings|jarvis(?:assistant|keys)|id_(?:rsa|dsa|ecdsa|ed25519)|"
                     r"\.(?:pem|key|pfx|p12|ppk|kdbx?|env|asc|ovpn|rdp)\b|token|secret|credential|passw|\bpwd\b|cookie|login data|"
                     r"local state|private|wallet|recovery|ntuser|config\\s(?:am|ystem|ecurity)|unattend|~\d|win32_(?:environment|product)", re.I)


def _plain(word, wildcards=True):
    """The word itself when it's an ordinary one (or an ordinary path) that leads nowhere secret, else None."""
    w = word[1:-1] if word[0] in "'\"" else word
    if _SECRET.search(w) or w.startswith(("\\\\", "//")) or ":" in re.sub(r"^[a-z]:(?=[\\/]|$)", "", w, flags=re.I):
        return None                                      # also network places, env:, the registry and other odd drives
    return None if not wildcards and re.search(r"[*?\[]", w) else w


def _step_is_safe(words, first, before):
    name, args = words[0].lower(), words[1:]
    if any(a[0] == "{" for a in args) and name not in _WHERE:
        return False
    if not first:
        if name in _WHERE:
            if len(args) == 1 and args[0][0] == "{":
                return bool(_BLOCK.fullmatch(args[0]))
            return len(args) == 3 and bool(re.fullmatch(r"\w+", args[0]) and re.fullmatch(_COMPARE, args[1], re.I) and _plain(args[2]) is not None)
        # searching the text of files that were only listed would read them all
        if name not in _FILTERS or name in ("select-string", "findstr") and before in _LOOK_FILES:
            return False
    elif name == "echo":
        return all(a[0] != "-" and _plain(a) is not None for a in args)
    elif name in _PROGRAMS:
        for n, a in enumerate(args):
            option = _PROGRAMS[name] and re.fullmatch(_PROGRAMS[name], a, re.I)
            if not option and not (name in ("ping", "tracert", "nslookup", "test-connection") and a[0] != "-" and _HOST.fullmatch(a)):
                return False
        return bool(args) or name not in ("ping", "tracert", "nslookup", "test-connection")
    elif name not in _LOOK | _LOOK_FILES | _READ_FILES:
        return False
    for a in args:
        if a[0] == "-" and not re.fullmatch(r"-\d+", a):
            if a[1:].lower() not in _OPTIONS:
                return False
        elif _plain(a, wildcards=name not in _READ_FILES) is None:
            return False
    return True


def is_safe(command):
    """True for a command that only looks at things: one known command with plain words, optionally piped into filtering, sorting or
    formatting. Whatever isn't fully understood (a second line, brackets, a script, an unknown program...) is not safe, so it asks."""
    c = str(command or "").strip()
    if not c or len(c) > 500 or re.search(r"[\x00-\x08\x0a-\x1f\x85\u2000-\u206f]", c):
        return False
    c = re.sub(r"(?<![\w$])\$(?:env:USERPROFILE|HOME)(?=\\|\s|$)", "~", c, flags=re.I)
    words, at = [[]], 0
    while at < len(c):
        m = _TOKEN.match(c, at)
        if not m or m.group()[0] in "'\"{" and at and c[at - 1] not in " \t" or m.group()[0] in "'\"" and c[m.end():m.end() + 1] not in ("", " ", "|"):
            return False
        at = m.end()
        if m.group() == "|":
            words.append([])
        elif m.group().strip():
            words[-1].append(m.group())
    if not all(words) or any(not re.fullmatch(r"[a-z-]+|\?", step[0], re.I) for step in words):
        return False
    return all(_step_is_safe(step, n == 0, words[0][0].lower()) for n, step in enumerate(words))


def kill_tree(pid):
    """End a program and everything it started (ending only the launcher leaves the rest running, still holding its output)."""
    import psutil
    try:
        top = psutil.Process(pid)
        family = [*top.children(recursive=True), top]
    except psutil.Error:
        return
    for p in family:
        try:
            p.kill()
        except psutil.Error:
            pass


def run(command, timeout=60):
    """Runs a PowerShell command and returns its output. Callers decide whether it needs approval first."""
    p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8\n" + command],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                         creationflags=CREATE_NO_WINDOW)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p.pid)
        out, _ = p.communicate()
        return {"exit_code": None, "output": (out or "").strip()[-4000:], "errors": f"Stopped after {timeout} seconds: it was still running."}
    return {"exit_code": p.returncode, "output": (out or "").strip()[-4000:], "errors": (err or "").strip()[-1500:]}
