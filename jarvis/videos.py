"""Your videos: Claude Code makes them in the video folder, and they are posted to Instagram (through Composio)
only after you press the button on an approval card, one video at a time."""
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

import httpx

from .tools import claudecode, instagram

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent / "video"       # the video kit; not part of what is shared on GitHub
_busy, _lock = set(), threading.Lock()
since = {}          # (day, number) being posted -> when it started

RULES = """You are making today's short videos about JARVIS, using the video kit in this folder.
First read the files already in films/ and src/, and the newest out/Day */Captions.txt, and work the same way. Also read covered.txt.

Make 3 vertical videos in the folder out/{day}/, named "1 - Morning - Title.mp4", "2 - After school - Title.mp4" and "3 - Evening - Title.mp4",
with out/{day}/Captions.txt laid out like the earlier ones ("===== 1 - MORNING - TITLE =====").
Rules: speak about the maker in the third person. Show features not listed in covered.txt, and add the ones you show to it.
Not tutorials. Every video ends, spoken and on screen, with: "Follow, then comment JARVIS for the link. On YouTube? The link is in the bio." Say the same in each caption. No generated music: use join.py with the
voice-only sound. Never show real names, messages, emails or other private information; use made-up examples.
Only say a feature exists if it does (check ../jarvis and ../README.md).
Don't change the .py or .mjs files of the kit. Before finishing, render a few still frames and look at them.
The pipeline: python record.py <name>, node build.mjs <name>, FILM=<name> node render.mjs build/<name>/frames 2,
python mix.py <name>, python join.py build/<name>/frames "out/{day}/<file>.mp4" build/<name>/plain.npy

What the user asked: {request}"""

# the kit's own commands, which may run without asking (anything else is asked about)
_PIPE = re.compile(r'(?:FILM=\w+ )?(?:python (?:record|mix|join|check|sheet|sound|synth|voice)\.py|node (?:build|render)\.mjs)'
                   r'(?: [\w./-]+| "[\w .,\'/-]+")*')


def ready():
    return (ROOT / "record.py").is_file()


def days():
    out = ROOT / "out"
    found = [(int(m[1]), d) for d in (out.iterdir() if out.is_dir() else []) if d.is_dir() and (m := re.fullmatch(r"Day (\d+)", d.name))]
    return [d for _, d in sorted(found)]


def _posted(day):
    try:
        return json.loads((day / "posted.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def videos(day=None):
    """The videos of a day (the newest one that has any): number, title, file, caption and whether it's posted."""
    for d in [day] if day else reversed(days()):
        try:
            text = (d / "Captions.txt").read_text(encoding="utf8")
        except OSError:
            text = ""
        parts = re.split(r"^=====\s*(\d+)\s*-\s*(.+?)\s*=====\s*$", text, flags=re.M)
        captions = {int(parts[i]): parts[i + 2].strip() for i in range(1, len(parts) - 2, 3)}
        done, rows = _posted(d), []
        for f in sorted(d.glob("*.mp4")):
            if m := re.match(r"(\d+)\s*-\s*(.+)", f.stem):
                n = int(m[1])
                rows.append({"n": n, "day": d.name, "title": m[2], "path": str(f), "caption": captions.get(n, ""), "posted": str(n) in done})
        if rows:
            return rows
    return []


def waiting():
    return [v for v in videos() if not v["posted"]]


# ---------- posting
def _call_tool(account, tool, arguments, timeout=600):
    out = instagram._call("POST", f"/tools/execute/{tool}", json={"connected_account_id": account["id"],
                          "user_id": account.get("user_id"), "arguments": arguments})
    if not out.get("successful", True) or out.get("error"):
        raise RuntimeError(str(out.get("error") or out.get("data"))[:300])
    return out.get("data") or {}


def _upload(path):
    data = Path(path).read_bytes()
    made = instagram._call("POST", "/files/upload/request", json={"toolkit_slug": "instagram", "tool_slug": "INSTAGRAM_POST_IG_USER_MEDIA",
                           "filename": "video.mp4", "mimetype": "video/mp4", "md5": hashlib.md5(data).hexdigest()})
    url = made.get("new_presigned_url") or made.get("newPresignedUrl")
    r = httpx.put(url, content=data, headers={"Content-Type": "video/mp4"}, timeout=600)
    if r.status_code >= 400:
        raise RuntimeError(f"The upload failed (error {r.status_code}).")
    return {"name": "video.mp4", "mimetype": "video/mp4", "s3key": made["key"]}


def _why(error):
    text = str(error)
    if re.search(r"permission|scope|\(#10\)|code['\": ]+10\b", text, re.I):
        return ("Instagram says this connection isn't allowed to post. In Composio, add the instagram_business_content_publish "
                "permission and connect your account again.")
    return text[:250]


def publish(video, caption):
    """Uploads and publishes one video. Only ever called after you approve its card."""
    day, n = ROOT / "out" / video["day"], str(video["n"])
    account = instagram._account()
    me = instagram._run(account, "INSTAGRAM_GET_USER_INFO", {"ig_user_id": "me"})
    file = _upload(video["path"])
    box = _call_tool(account, "INSTAGRAM_POST_IG_USER_MEDIA", {"ig_user_id": str(me["id"]), "media_type": "REELS",
                                                               "video_file": file, "caption": caption})
    end = time.time() + 600
    while True:                     # Instagram needs a while to take in a video; only "not ready yet" is tried again
        try:
            out = _call_tool(account, "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH", {"ig_user_id": str(me["id"]), "creation_id": str(box["id"])})
            break
        except RuntimeError as e:
            if not re.search(r"9007|not (?:yet )?(?:ready|available|finished)|IN_PROGRESS", str(e), re.I) or time.time() > end:
                raise
            time.sleep(15)
    done = _posted(day)
    done[n] = {"id": out.get("id"), "at": time.time()}
    (day / "posted.json").write_text(json.dumps(done), encoding="utf8")


def post(day, number, caption, announce):
    """Starts posting in the background and returns at once; announce(text) says how it went."""
    video = next((v for d in days() if d.name == day for v in videos(d) if v["n"] == int(number)), None)
    if not video:
        return "I can't find that video any more."
    key = (day, int(number))
    with _lock:
        if video["posted"] or key in _busy:
            return "That one is already posted or on its way."
        _busy.add(key)
        since[key] = time.time()

    def work():
        try:
            publish(video, caption)
            announce(f"Video {number}, {video['title']}, is posted on Instagram. Have a look that the caption is right.")
        except Exception as e:
            log.warning("posting failed: %s", str(e)[:300])
            announce(f"I couldn't post video {number}. {_why(e)} Check Instagram before trying again.")
        finally:
            _busy.discard(key)

    threading.Thread(target=work, daemon=True, name="post-video").start()
    return f"Posting video {number} now. It takes a minute or two, and I'll tell you when it's up."


# ---------- making
def _scripts():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.iterdir() if p.suffix in (".py", ".mjs")}


def make(job, should_stop, confirm, ask, run=None):
    """Claude Code makes the next day's videos. Returns (ok, what to say)."""
    before = _scripts()
    last = days()
    day = f"Day {int(last[-1].name.split()[1]) + 1}" if last else "Day 1"

    def auto(tool, args):
        command = str(args.get("command", "")).strip()
        command = re.sub(r'^cd "?[^"&;|]*video"? && ', "", command)
        return tool == "Bash" and ".." not in command and bool(_PIPE.fullmatch(command)) and _scripts() == before

    python = str(Path(sys.executable).parent)          # the kit needs Jarvis's own Python and its packages
    ok, said = (run or claudecode.run)(ROOT, RULES.replace("{day}", day).replace("{request}", job["request"]), job.get("model") or "sonnet",
                                       allow=lambda what: confirm(f"Claude Code wants to {what}"), ask=ask, should_stop=should_stop,
                                       guide="", auto=auto, minutes=90, env_extra={"PATH": python + os.pathsep + os.environ.get("PATH", "")})
    made = videos(ROOT / "out" / day) if (ROOT / "out" / day).is_dir() else []
    if ok and made:
        os.startfile(ROOT / "out" / day)
        return True, f"{len(made)} videos for {day} are ready, and I've opened the folder. Watch them, then say post video 1."
    return False, said if not ok else "Claude Code finished, but I don't see any videos in the folder."
