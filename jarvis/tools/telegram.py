"""Telegram through the official Bot API with a bot you create with @BotFather.

A bot can't read or send as your personal account: it sees messages people send to the bot (or to
groups it's in) and can reply to chats that have messaged it first. Jarvis remembers those chats by
name so "send hi to Sam on Telegram" works after Sam has messaged your bot once."""
import logging
import re
import threading
import time

import httpx

from . import net, smalltalk
from ..config import get_secret, settings

log = logging.getLogger("telegram")
_lock = threading.Lock()      # Telegram hands each message out once, to one caller at a time
_me = {}


def connected():
    return bool(settings.get("telegram_enabled") and get_secret("telegram_bot_token"))


def _call(method, **params):
    token = get_secret("telegram_bot_token")
    if not token:
        raise RuntimeError("Telegram isn't connected. Add a bot token under Connections.")
    with net.reach("Telegram"):
        r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=20)
    j = net.body(r, "Telegram")
    if not j.get("ok"):
        if r.status_code == 401:
            raise RuntimeError("Telegram doesn't accept your bot's token any more. Paste a new one under Connections, Telegram.")
        raise RuntimeError(f"Telegram error: {j.get('description', r.status_code)}")
    return j["result"]


def whoami():
    return "@" + _call("getMe")["username"]


def _chat_name(chat):
    return chat.get("title") or " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x) or chat.get("username") or f"Chat {chat['id']}"


def _remember(known, chat):
    """The name this chat is saved under. The chat ID decides who it is: a new person with a name you already have gets a different
    label ("Mum (@name)"), so they can never take over the chat you know."""
    for k, cid in known.items():
        if cid == chat["id"]:
            return k
    name = " ".join(_chat_name(chat).split())
    taken = {k.casefold() for k in known}
    label, n = name, 2
    if label.casefold() in taken and chat.get("username"):
        label = f"{name} (@{chat['username']})"
    while label.casefold() in taken:
        label, n = f"{name} ({n})", n + 1
    known[label] = chat["id"]
    return label


_KINDS = ("photo", "voice", "video", "audio", "sticker", "document", "location", "contact", "poll", "animation", "video_note")


def _text(m):
    kind = next((k.replace("_", " ") for k in _KINDS if m.get(k)), "message")
    return (m.get("text") or " ".join(filter(None, (f"[{kind}]", m.get("caption")))))[:500]


_recent = []  # messages fetched this run (Telegram hands each one out only once); unread ones are also kept in the settings


def _answer_who(message):
    """"Who are you?" gets an answer by itself: in a private chat, or in a group when the bot is named."""
    chat, text = message.get("chat") or {}, message.get("text") or ""
    if time.time() - message.get("date", 0) > 600:          # an old message from while Jarvis was off
        return
    if chat.get("type") != "private":
        if "name" not in _me:
            _me["name"] = whoami().lower()
        if _me["name"] not in text.lower():
            return
    if text.startswith("/start") or smalltalk.asks_who(re.sub(r"@\w+", "", text)):
        _call("sendMessage", chat_id=chat["id"], text=smalltalk.bot_introduction())


def updates(limit=0):
    """Fetches what people sent to the bot, and learns which chats it may reply to. With a limit you are reading them: only messages you
    haven't had yet come back, and they count as read. Without one: the recent messages, still unread."""
    with _lock:
        return _updates(limit)


def _updates(limit):
    res = _call("getUpdates", limit=100, timeout=0, allowed_updates=["message"])
    known = dict(settings.get("telegram_chats") or {})
    unread = list(settings.get("telegram_unread") or [])
    for u in res:
        m = u.get("message") or {}
        chat = m.get("chat") or {}
        if not chat:
            continue
        label = _remember(known, chat)
        sender = _chat_name(m["from"]) if m.get("from") and chat.get("type") not in (None, "private") else label
        row = {"from": sender, "chat": label, "text": _text(m)}
        _recent.append(row)
        unread.append(row)
    if res:  # kept here first, then acknowledged, so Telegram stops resending them and none is lost
        settings.update({"telegram_chats": known, "telegram_unread": unread[-50:]})
        _call("getUpdates", offset=res[-1]["update_id"] + 1, limit=1, timeout=0)
    for u in res:
        try:
            _answer_who(u.get("message") or {})
        except (RuntimeError, httpx.HTTPError, ValueError) as e:
            log.warning("couldn't answer on Telegram: %s", type(e).__name__)
    del _recent[:-50]
    if not limit:
        return (_recent if len(_recent) >= len(unread) else unread)[-20:]
    if unread:
        settings.update({"telegram_unread": unread[limit:]})
    return unread[:limit]


def chats():
    return sorted((settings.get("telegram_chats") or {}).keys())


def send(chat, text):
    book = settings.get("telegram_chats") or {}
    if not book:
        updates()
        book = settings.get("telegram_chats") or {}
    key, maybe = net.match(chat, book)
    if maybe:
        raise RuntimeError(f"I haven't sent it: {chat} isn't a clear match on Telegram. {net.did_you_mean(maybe)}")
    if not key:
        raise RuntimeError(f"{chat} hasn't messaged your Telegram bot yet, so it can't message them. "
                           f"Ask them to send your bot any message first.")
    _call("sendMessage", chat_id=book[key], text=text[:4000])
    return f"Sent to {key} on Telegram."
