"""Discord through an official bot account (REST API only, no always-on gateway connection).

The bot can read only the server channels it has been invited to and given access to. It cannot
read your personal DMs. Using your own user token (a "self-bot") breaks Discord's terms, so this
module only ever uses a bot token.
"""
import re

import httpx

from . import net
from ..config import get_secret, settings

API = "https://discord.com/api/v10"


def _headers():
    token = get_secret("discord_bot_token")
    if not token:
        raise RuntimeError("Discord isn't connected. Add a bot token in Integrations.")
    return {"Authorization": f"Bot {token}", "User-Agent": "JarvisAssistant (personal, 1.0)"}


def _get(path, **params):
    with net.reach("Discord"):
        r = httpx.get(API + path, headers=_headers(), params=params, timeout=15)
    return _checked(r)


def _checked(r):
    j = net.body(r, "Discord")
    if r.status_code == 401:
        raise RuntimeError("Discord doesn't accept your bot's token any more. Paste a new one under Connections, Discord.")
    if r.status_code == 429:
        raise RuntimeError("Discord is asking me to slow down. Try again in a minute.")
    if r.status_code >= 400:
        raise RuntimeError(f"Discord error {r.status_code}: {j.get('message', '')}")
    return j


def connected():
    return settings["discord_enabled"] and bool(get_secret("discord_bot_token"))


def whoami():
    return _get("/users/@me")["username"]


def list_channels():
    """Text channels in every server the bot is in (for the channel picker)."""
    out = []
    for g in _get("/users/@me/guilds"):
        for c in _get(f"/guilds/{g['id']}/channels"):
            if c.get("type") in (0, 5):  # text, announcement
                out.append({"id": c["id"], "name": c["name"], "guild": g["name"]})
    return out


def _channel(name_or_id):
    chosen = settings["discord_channels"] or []
    key = str(name_or_id).lower().lstrip("#")
    for c in chosen:
        if key in (c["id"], c["name"].lower()):
            return c
    if not chosen:
        raise RuntimeError("No Discord channels selected yet. Pick channels in Integrations.")
    raise RuntimeError(f"#{key} isn't one of your selected channels.")


def read_channel(name_or_id, limit=20):
    c = _channel(name_or_id)
    msgs = _get(f"/channels/{c['id']}/messages", limit=min(limit, 50))
    rows = [{"author": nickname_for(m["author"]), "time": m["timestamp"][:16],
             "text": m.get("content") or "[embed/attachment]"} for m in reversed(msgs)]
    return {"channel": c["name"], "messages": rows}


# ---- your friends' nicknames: their Discord names are hard to say, so you give each one a name you can speak
def contacts():
    """{"Zoro": {"name": "xX_z0r0_Xx", "id": ""}}: the nickname you say, the name Discord shows, and (optional) the user ID."""
    book = settings.get("discord_contacts") or {}
    out = {}
    for k, v in book.items():
        c = {"name": v, "id": ""} if isinstance(v, str) else dict(v)
        c.setdefault("id", "")
        c.setdefault("note", "")                 # what you told Jarvis about this friend (it may mention it to them)
        out[k] = c
    return out


def _norm(s):
    """Capitals, spaces and a leading @ don't matter; dots, dashes and underscores do (sam.k, sam_k and samk are three people)."""
    return "_".join(str(s or "").strip().lstrip("@").lower().split())


def contact_nick(author):
    """The saved nickname of a Discord author ({id, username, global_name}), else None. Anyone can copy a display name, so once a
    friend's user ID is saved only the ID counts; until then their username, or else their display name."""
    book, uid = contacts(), str(author.get("id") or "")
    for nick, c in book.items():
        if c.get("id") and str(c["id"]) == uid:
            return nick
    for field in ("username", "global_name"):
        shown = _norm(author.get(field))
        for nick, c in book.items():
            if shown and not c.get("id") and _norm(c.get("name")) == shown:
                return nick
    return None


def sure_who(author):
    """False when only the display name says who this is, and that can be copied."""
    nick = contact_nick(author)
    c = contacts()[nick] if nick else {}
    return bool(nick and (c.get("id") or _norm(c.get("name")) == _norm(author.get("username"))))


def learn_id(author):
    """When a saved friend talks to the bot, remember their user ID (needed to message them first, e.g. 'I'm in study mode')."""
    nick = contact_nick(author)
    book = contacts()
    if not sure_who(author) or not author.get("id") or book[nick].get("id"):      # a saved ID is never replaced
        return False
    book[nick]["id"] = str(author["id"])
    settings.update({"discord_contacts": book})
    return True


def contact_of(author):
    """The saved contact (name, id, note) for a Discord author, matched like contact_nick, else None."""
    nick = contact_nick(author)
    return contacts()[nick] if nick else None


def nickname_for(author):
    """The spoken nickname for a Discord author, else the name Discord shows."""
    return contact_nick(author) or author.get("global_name") or author.get("username") or "someone"


def find_contact(text):
    """(nickname, contact) for something you said ('zoro', 'my friend zoro'), else (None, None). Only a clear match counts."""
    book = contacts()
    nick = net.match(_said(text), book)[0]
    return (nick, book[nick]) if nick else (None, None)


def _said(text):
    return re.sub(r"^(?:my )?(?:friend |bro |mate )?", "", str(text or "").lower().strip())


def similar(text):
    """Saved nicknames you may have meant when find_contact isn't sure."""
    return net.match(_said(text), contacts())[1]


def _clean_note(note):
    return re.sub(r"\s+", " ", str(note or "")).strip()[:300]


def save_contact(nick, name, user_id="", note=None):
    """Add or replace a friend. note=None keeps the note already saved for that nickname (so re-adding to fix a name never loses it)."""
    nick, name = (nick or "").strip(), (name or "").strip()
    if not nick or not name:
        raise ValueError("Give a nickname you can say, and the name Discord shows for them.")
    uid = re.sub(r"\D", "", user_id or "")
    book = contacts()
    kept = book.get(nick, {}).get("note", "")
    book[nick] = {"name": name, "id": uid or book.get(nick, {}).get("id", ""), "note": kept if note is None else _clean_note(note)}
    settings.update({"discord_contacts": book})
    return book


def set_note(nick, note):
    """Change just one friend's note (the box under their name in Connections). Returns the whole book."""
    book = contacts()
    if nick not in book:
        raise ValueError("That friend isn't in your list.")
    book[nick]["note"] = _clean_note(note)
    settings.update({"discord_contacts": book})
    return book


def set_id(nick, user_id):
    """Change just one friend's Discord user ID (the box in their row). An empty value clears it. Returns the whole book."""
    book = contacts()
    if nick not in book:
        raise ValueError("That friend isn't in your list.")
    digits = re.sub(r"\D", "", user_id or "")
    if digits and not 15 <= len(digits) <= 22:
        raise ValueError("A Discord user ID is a long number (about 18 digits). In Discord: Settings, Advanced, Developer Mode, then right-click the friend, Copy User ID.")
    book[nick]["id"] = digits
    settings.update({"discord_contacts": book})
    return book


def remove_contact(nick):
    book = contacts()
    book.pop(nick, None)
    settings.update({"discord_contacts": book})
    return book


def _windows():
    """Windows of the Discord app itself, not a browser tab with "Discord" in its title."""
    from . import windows as win
    return [w for w in win.find_windows("discord") if str(w[2]).lower().startswith("discord")]


def _in_front():
    """True while the Discord app is the window that gets the keystrokes."""
    import psutil
    import win32gui
    import win32process
    try:
        pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[1]
        return psutil.Process(pid).name().lower().startswith("discord")
    except (psutil.Error, win32gui.error, ValueError):
        return False


def open_chat(nick, draft=None):
    """Open your chat with a saved friend in the Discord app (its quick switcher, Ctrl+K) and, if given, type a message into the box
    WITHOUT sending it: you read it and press Enter. Discord decides who the top search result is, so check the name at the top."""
    import time
    from . import windows as win
    from .. import focus
    said = nick
    nick, c = find_contact(said)
    if not c:
        maybe = similar(said)
        return f"I don't have {said} in your Discord friends. {net.did_you_mean(maybe)}" if maybe else None
    if _windows():
        win.switch_to("discord")
    else:
        win.open_app("discord")
        for _ in range(20):
            time.sleep(0.5)
            if _windows():
                break
        time.sleep(3)
    time.sleep(0.8)
    lost = f"Discord isn't the window in front, so I stopped typing. Open your chat with {nick} and ask me again."
    if not _in_front():
        return lost
    focus.press(0x4B, ctrl=True)           # Ctrl+K: Discord's quick switcher
    time.sleep(0.6)
    focus.type_text(c["name"])
    time.sleep(1.2)
    if not _in_front():
        return lost
    focus.press(0x0D)                      # Enter: the top result
    if draft:
        time.sleep(1.0)
        if not _in_front():
            return lost
        focus.type_text(" ".join(draft.split()))      # on one line: a line break could send half of it
        return f"I typed your message to {nick} in Discord. Check the name at the top, then press Enter to send it."
    return f"Opened your chat with {nick} in Discord."


def selected_channels():
    return [c["name"] for c in settings["discord_channels"] or []]


def send(name_or_id, text):
    c = _channel(name_or_id)
    with net.reach("Discord"):
        r = httpx.post(f"{API}/channels/{c['id']}/messages", headers=_headers(), json={"content": text[:2000]}, timeout=15)
    _checked(r)
    return f"Posted in #{c['name']}."
