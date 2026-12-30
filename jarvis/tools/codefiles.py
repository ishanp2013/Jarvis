"""Writing code and text files for "make me a game / web page / script": one file per call, into its own project folder under
Documents\\Jarvis Projects. Safe by design: only plain text and web file types, a size limit, nothing is ever overwritten, and
nothing is run. The user opens the result themselves (an .html file opens in the browser with a double-click)."""
import re
from pathlib import Path

from . import system

ALLOWED = {".html", ".htm", ".css", ".js", ".json", ".txt", ".md", ".py", ".svg", ".csv", ".xml"}
MAX_BYTES = 400_000


def projects_dir():
    base = system._known_folder("Documents") / "Jarvis Projects"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _clean(name, fallback):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(name or "")).strip(" .")
    if len(name) > 60:      # shortened, but a file keeps its type
        ext = Path(name).suffix if Path(name).suffix.lower() in ALLOWED else ""
        name = name[:60 - len(ext)].rstrip(" .") + ext
    if re.match(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", name, re.I):
        name = "_" + name      # names Windows keeps for itself
    return name or fallback


def write(project, filename, content):
    """Save content as filename inside Documents\\Jarvis Projects\\<project>. Returns {saved, folder, ...} or {error}."""
    fname = _clean(str(filename or "").replace("\\", "/").split("/")[-1], "index.html")   # a plain file name: never a path
    if "." + fname.lower() in ALLOWED and str(filename).strip().endswith("." + fname):      # just ".html"
        fname = f"index.{fname}"
    ext = Path(fname).suffix.lower()
    if ext not in ALLOWED:
        return {"error": f"I only save plain text and web files ({', '.join(sorted(ALLOWED))}), not {ext or 'files without an extension'}."}
    content = content if isinstance(content, str) else str(content or "")
    if not content.strip():
        return {"error": "There was no content to save."}
    if len(content.encode("utf-8")) > MAX_BYTES:
        return {"error": "That file is too big for me to save (over 400 KB)."}
    folder = projects_dir() / _clean(project, "My project")
    folder.mkdir(parents=True, exist_ok=True)
    dest, n = folder / fname, 2
    while dest.exists():                 # never overwrite anything
        dest = folder / f"{Path(fname).stem} ({n}){ext}"
        n += 1
    dest.write_text(content, encoding="utf-8")
    note = "It has not been run. Tell the user where it is saved."
    if ext in (".html", ".htm"):
        note += " They can double-click the file to open it in their browser."
    return {"saved": str(dest), "folder": str(folder), "note": note}
