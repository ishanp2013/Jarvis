"""Instagram numbers, read through Composio (the account is connected on composio.dev; the key is in Settings).
Only reads: nothing here can post, reply, message or delete (posting a video you approved is in videos.py)."""
import datetime as dt
import json
import logging
import re
import statistics
import threading
import time

import httpx

from ..config import HOME, get_secret, settings

log = logging.getLogger(__name__)
API = "https://backend.composio.dev/api/v3.1"
FILE = HOME / "instagram.json"
ALLOWED = ("INSTAGRAM_GET_USER_INFO", "INSTAGRAM_GET_IG_USER_MEDIA", "INSTAGRAM_GET_IG_MEDIA_INSIGHTS")
METRICS = ["views", "reach", "likes", "comments", "saved", "shares"]     # Composio offers no repost count
MILESTONES = (10_000, 50_000, 100_000, 500_000, 1_000_000, 5_000_000, 10_000_000)
VIDEOS = 12                 # how many of the newest posts are followed (each costs one request)
_busy = threading.Lock()


def connected():
    return bool(get_secret("composio_api_key"))


def _call(method, path, **kw):
    key = get_secret("composio_api_key")
    if not key:
        raise RuntimeError("Instagram isn't connected. Paste your Composio API key in Connections.")
    try:
        r = httpx.request(method, API + path, headers={"x-api-key": key}, timeout=60, **kw)
    except httpx.HTTPError as e:
        raise RuntimeError("I couldn't reach Composio. Check the internet connection.") from e
    if r.status_code in (401, 403):
        raise RuntimeError("Composio rejected the key. Paste it again in Connections.")
    if r.status_code >= 400:
        raise RuntimeError(f"Composio gave an error {r.status_code}: {r.text[:200]}")
    return r.json()


def _account():
    rows = _call("GET", "/connected_accounts", params={"toolkit_slugs": "instagram", "statuses": "ACTIVE", "limit": 5,
                                                      "order_by": "created_at", "order_direction": "desc"}).get("items") or []
    if not rows:
        raise RuntimeError("Composio has no Instagram account connected. Connect it on composio.dev, with this key's project.")
    return rows[0]


def _run(account, tool, arguments):
    assert tool in ALLOWED
    out = _call("POST", f"/tools/execute/{tool}", json={"connected_account_id": account["id"], "user_id": account.get("user_id"),
                                                        "arguments": arguments})
    if not out.get("successful", True) or out.get("error"):
        raise RuntimeError(f"Instagram said no: {str(out.get('error'))[:200]}")
    return out.get("data") or {}


def _insights(data):
    out = {}
    for row in data.get("data") or []:
        value = (row.get("total_value") or {}).get("value")
        if value is None and row.get("values"):
            value = row["values"][-1].get("value")
        if isinstance(value, (int, float)):
            out[row.get("name")] = int(value)
    return out


def _read():
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def fetch(now=None):
    """The newest numbers, saved on this PC together with what was there before."""
    with _busy:
        account, old = _account(), _read()
        me = _run(account, "INSTAGRAM_GET_USER_INFO", {"ig_user_id": "me"})
        media = _run(account, "INSTAGRAM_GET_IG_USER_MEDIA",
                     {"ig_user_id": "me", "limit": VIDEOS, "fields": "id,caption,timestamp,media_type,like_count,comments_count"})
        videos = []
        for m in (media.get("data") or [])[:VIDEOS]:
            v = {"id": str(m.get("id")), "caption": (m.get("caption") or "")[:200], "posted": m.get("timestamp") or "",
                 "likes": int(m.get("like_count") or 0), "comments": int(m.get("comments_count") or 0)}
            try:
                v.update(_insights(_run(account, "INSTAGRAM_GET_IG_MEDIA_INSIGHTS", {"ig_media_id": v["id"], "metric": METRICS})))
            except RuntimeError as e:           # one post without insights mustn't hide the rest
                log.warning("instagram insights: %s", str(e)[:200])
            videos.append(v)
        data = {"at": now or time.time(), "followers": me.get("followers_count"), "videos": videos, "told": old.get("told", {}),
                "before": {"at": old.get("at"), "followers": old.get("followers"),
                           "views": {v["id"]: v.get("views", 0) for v in old.get("videos", [])}}}
        FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        return data


def recent():
    """What was fetched in the last 10 minutes, else fresh numbers."""
    data = _read()
    return data if time.time() - data.get("at", 0) < 600 else fetch()


def name_of(v, today=None):
    """How you'd say which video: "your 6 PM video from yesterday"."""
    try:
        at = dt.datetime.strptime(v["posted"], "%Y-%m-%dT%H:%M:%S%z").astimezone()
    except ValueError:
        return "one of your videos"
    days = ((today or dt.date.today()) - at.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else at.strftime("%A") if 1 < days < 7 else f"{at.day} {at:%B}"
    words = re.sub(r"[#@]\S+", "", v["caption"]).split()[:6]
    return f"your {at.hour % 12 or 12} {'AM' if at.hour < 12 else 'PM'} video from {day}" + (f', "{" ".join(words)}"' if words else "")


def big(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".removesuffix(".0") + " million"
    return f"{n:,}"


def _numbers(v):
    parts = [f"{big(v['views'])} views" if "views" in v else "", f"{big(v.get('likes', 0))} likes", f"{big(v.get('comments', 0))} comments",
             f"{big(v['shares'])} sends" if "shares" in v else "",
             f"{big(v['saved'])} saves" if "saved" in v else ""]
    return ", ".join(p for p in parts if p)


def report(question="", data=None):
    data = data or recent()
    videos = data.get("videos") or []
    q = question.lower()
    followers = data.get("followers")
    if "follower" in q and followers is not None:
        was = (data.get("before") or {}).get("followers")
        return f"You have {big(followers)} followers" + (f", {big(followers - was)} more than last time I looked." if was and followers > was else ".")
    if not videos:
        return "I couldn't find any posts on your Instagram."
    best = max(videos, key=lambda v: v.get("views", 0))
    if re.search(r"viral|best|top|most", q):
        level = "It's the one that's taking off. " if _level(best, videos) else "Nothing has gone viral yet. "
        return f"{level}Your best is {name_of(best)}: {_numbers(best)}."
    total = {k: sum(v.get(k, 0) for v in videos) for k in ("views", "likes", "comments", "shares")}
    said = (f"Across your last {len(videos)} posts: {big(total['views'])} views, {big(total['likes'])} likes, "
            f"{big(total['comments'])} comments and {big(total['shares'])} sends.")
    said += f" The newest, {name_of(videos[0])}, has {_numbers(videos[0])}."
    if best is not videos[0]:
        said += f" The strongest is {name_of(best)}, with {big(best.get('views', 0))} views."
    return said + (f" You have {big(followers)} followers." if followers is not None else "")


def _level(v, videos):
    """How far a video has taken off: the milestone it has passed, or 1 when it's far ahead of your others."""
    views = v.get("views", 0)
    passed = [m for m in MILESTONES if views >= m]
    if passed:
        return passed[-1]
    others = [x.get("views", 0) for x in videos if x["id"] != v["id"]]
    return 1 if len(others) >= 3 and views >= max(2000, 4 * statistics.median(others)) else 0


def news(data):
    """What is worth interrupting you for, once each. The first look only notes where things stand."""
    first, told, out = not data.get("told"), data.setdefault("told", {}), []
    for v in data.get("videos", []):
        level = _level(v, data["videos"])
        if level > told.get(v["id"], 0):
            if not first:
                head = f"passed {big(level)} views" if level > 1 else "is taking off"
                out.append(f"{name_of(v)[:1].upper()}{name_of(v)[1:]} {head}: {_numbers(v)}.")
            told[v["id"]] = level
        else:
            told.setdefault(v["id"], level)
    return out


def brief_line():
    """For the briefing, from the numbers already on this PC."""
    data = _read()
    if not connected() or not data.get("videos") or time.time() - data.get("at", 0) > 86400:
        return ""
    newest = data["videos"][0]
    return f"On Instagram, {name_of(newest)} is at {big(newest.get('views', 0))} views and {big(newest.get('comments', 0))} comments."


def watch(alert):
    """Looks once an hour while a key is saved, and calls alert(text) when a video takes off."""
    def loop():
        time.sleep(90)
        while True:
            if connected() and settings.get("instagram_alerts", True):
                try:
                    data = fetch()
                    for text in news(data):
                        alert(text)
                    FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
                except Exception as e:
                    log.warning("instagram check failed: %s", str(e)[:200])
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True, name="instagram").start()


ASKED = re.compile(r"\b(?:how (?:are|is|did|'s)|how's|status|stats|views|likes|comments|shares|sends|viral|doing|performing|perform|best|top|brief|update|followers)\b", re.I)


def asked(t):
    """Whether this is a question about your own posts (and not "open instagram" or "make me a video")."""
    if re.match(r"^(?:please )?(?:open|play|make|create|edit|record|search|find|post|upload|reply|send|message|dm|draft|write)\b", t) or "youtube" in t:
        return False
    if re.match(r"^(?:(?:no|wait|and|so),? )*(?:i mean(?:t)?|i'?m talking about|what about|talking about)?\s*(?:the |my |on )*(?:instagram|insta)(?: (?:one|videos?|stats?|ones))?$", t):
        return True
    about = re.search(r"\b(?:instagram|insta|reels?)\b|\b(?:my|the|those) (?:\w+ )?(?:videos|posts)\b|\bmy (?:\w+ )?(?:video|post|followers)\b|\b(?:videos?|posts?) (?:gone|went|go|going) viral\b|\banything (?:gone |go |went )?viral\b|\bfollowers (?:do i|have i)\b", t)
    return bool(about and (ASKED.search(t) or re.search(r"viral|going|check|tell me|show me", t)))
