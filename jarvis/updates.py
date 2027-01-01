"""Updates from the repository JARVIS was cloned from: looked for once a day, installed only when you say yes.

A `git clone` updates with git. A downloaded ZIP knows which version it is from jarvis/VERSION, which GitHub fills in when it
makes the ZIP (see .gitattributes); the newer one is downloaded from the same repository."""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .tools.builder import ROOT
from .tools import builder

REPO = "ishanp2013/Jarvis"
QUIET = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}     # never sit waiting for a password


def _git(*args, root=None):
    return builder._git(*args, cwd=root or ROOT, env=QUIET).decode("utf-8", "replace").strip()


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis"}), timeout=60) as r:
        return r.read()


def _version(root):
    """The commit a ZIP was made from, or None (a clone, or a ZIP from before versions were written in)."""
    try:
        text = (Path(root) / "jarvis" / "VERSION").read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return None
    return text if re.fullmatch(r"[0-9a-f]{40}", text) else None


def _newer(have, get):
    """(newest commit, how many new changes, their titles)."""
    found = json.loads(get(f"https://api.github.com/repos/{REPO}/compare/{have}...main"))
    rows = found.get("commits") or []
    titles = [c["commit"]["message"].splitlines()[0] for c in rows][::-1][:5]
    return (rows[-1]["sha"] if rows else have), int(found.get("ahead_by") or 0), titles


def _files(sha, get):
    """{path: bytes} of that version, from GitHub's ZIP of it."""
    with zipfile.ZipFile(io.BytesIO(get(f"https://github.com/{REPO}/archive/{sha}.zip"))) as z:
        out = {}
        for info in z.infolist():
            name = info.filename.partition("/")[2]                   # without the "Jarvis-<commit>/" in front
            parts = name.split("/")
            if name and not info.is_dir() and ".." not in parts and ":" not in name and not name.startswith(("/", "\\")):
                out[name] = z.read(info)
    return out


def _write(root, name, data):
    target = Path(root) / name
    if data is None:
        target.unlink(missing_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _apply_zip(root, starts, get):
    have = _version(root)
    try:
        newest, count, _ = _newer(have, get)
        if not count:
            return False, "You're on the newest version."
        old, new = _files(have, get), _files(newest, get)
    except Exception as e:
        return False, f"I couldn't download the update, so nothing changed. {str(e)[:150]}"
    def read(name):
        p = Path(root) / name
        return p.read_bytes() if p.is_file() else None
    if any(read(n) != data for n, data in old.items()):
        return False, "I haven't updated: some of my files have been changed on this computer, and I won't write over them."
    changed = [n for n in {*old, *new} if old.get(n) != new.get(n)]
    if any(n not in old and read(n) not in (None, new[n]) for n in changed):
        return False, "I haven't updated: a file you added has the same name as a new one of mine."
    before = {n: read(n) for n in changed}
    try:
        for n in changed:
            _write(root, n, new.get(n))
        ok = starts(root)
    except OSError:
        ok = False
    if not ok:
        for n, data in before.items():
            _write(root, n, data)
        return False, "The new version wouldn't start, so I went back to the one you had. It may need setup to be run again."
    return True, "Updated. I'm restarting with the new version."


def check(root=None, get=_get):
    """(how many new changes, their titles). None if this copy can't update or GitHub can't be reached."""
    root = root or ROOT
    if not (Path(root) / ".git").exists():
        if not (have := _version(root)):
            return None
        try:
            return _newer(have, get)[1:]
        except Exception:
            return None
    try:
        _git("fetch", "--quiet", root=root)
        count = int(_git("rev-list", "--count", "HEAD..@{u}", root=root))
        return count, _git("log", "--format=%s", "-n", "5", "HEAD..@{u}", root=root).splitlines()
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _starts(root):
    """Does the code that is there now at least load?"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:      # not your real settings
        try:
            r = subprocess.run([builder._python(), "-B", "-W", "ignore", "-c", "import jarvis.app"], cwd=str(root), capture_output=True,
                               timeout=120, env={**os.environ, "LOCALAPPDATA": data}, creationflags=builder.NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return r.returncode == 0


def apply(root=None, starts=_starts, get=_get):
    """(updated, what to tell the user). Your own unsaved changes are never touched; a version that won't load is taken out again."""
    root = root or ROOT
    if not (Path(root) / ".git").exists() and _version(root):
        return _apply_zip(root, starts, get)
    try:
        if _git("status", "--porcelain", "--untracked-files=no", root=root):
            return False, "I haven't updated: there are code changes on this computer that aren't committed, and I won't write over them."
        old = _git("rev-parse", "HEAD", root=root)
        _git("merge", "--ff-only", "--quiet", "@{u}", root=root)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        return False, f"I couldn't update, so nothing changed. {str(e)[:150]}"
    if not starts(root):
        _git("reset", "--keep", "--quiet", old, root=root)
        return False, "The new version wouldn't start, so I went back to the one you had. It may need setup to be run again."
    return True, "Updated. I'm restarting with the new version."
