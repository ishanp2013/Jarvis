"""Slack through the official Web API with your own Slack app's bot token (xoxb-...).

The bot only sees channels it was added to (/invite @YourBot in the channel), and posts as the bot,
never as you. Token kept in Windows Credential Manager."""
import re
import time

import httpx

from . import net, smalltalk
from ..config import get_secret, settings

API = "https://slack.com/api/"


def connected():
    return bool(settings.get("slack_enabled") and get_secret("slack_bot_token"))


_TOKEN = "Slack doesn't accept your bot's token any more. Paste a new one under Connections, Slack."
_PLAIN = {"ratelimited": "Slack is asking me to slow down. Try again in a minute.", "invalid_auth": _TOKEN, "token_revoked": _TOKEN,
          "account_inactive": _TOKEN, "token_expired": _TOKEN}


def _call(method, http="GET", **kw):
    token = get_secret("slack_bot_token")
    if not token:
        raise RuntimeError("Slack isn't connected. Add a bot token under Connections.")
    headers = {"Authorization": f"Bearer {token}"}
    with net.reach("Slack"):
        if http == "POST":
            r = httpx.post(API + method, headers=headers, json=kw, timeout=20)
        else:
            r = httpx.get(API + method, headers=headers, params=kw, timeout=20)
    j = net.body(r, "Slack")
    if not j.get("ok"):
        raise RuntimeError(_PLAIN.get(j.get("error"), f"Slack error: {j.get('error', r.status_code)}"))
    return j


def whoami():
    j = _call("auth.test")
    return f"{j.get('user')} in {j.get('team')}"


def channels():
    j = _call("users.conversations", types="public_channel,private_channel", exclude_archived="true", limit=200)
    return [{"id": c["id"], "name": c["name"]} for c in j.get("channels", [])]


def _channel(name):
    name = name.lstrip("#").lower()
    for c in channels():
        if c["name"].lower() == name or c["id"] == name:
            return c
    raise RuntimeError(f"The Jarvis bot isn't in a Slack channel called #{name}. Invite it there first.")


_names = {}
_seen = {}      # channel id -> the newest message already looked at
_me = {}


def answer_who():
    """Answer "@TheBot who are you" in the channels the bot is in. Only messages sent from now on."""
    if "id" not in _me:
        _me["id"] = _call("auth.test")["user_id"]
    tag = f"<@{_me['id']}>"
    for c in channels():
        if c["id"] not in _seen:
            _seen[c["id"]] = f"{time.time():.6f}"
            continue
        new = _call("conversations.history", channel=c["id"], oldest=_seen[c["id"]], limit=20).get("messages", [])
        for m in reversed(new):
            _seen[c["id"]] = m["ts"]
            text = m.get("text", "")
            if not m.get("bot_id") and tag in text and smalltalk.asks_who(re.sub(r"<@\w+>", "", text)):
                _call("chat.postMessage", http="POST", channel=c["id"], text=smalltalk.bot_introduction())


def _user(uid):
    if uid not in _names:
        try:
            u = _call("users.info", user=uid)["user"]
            _names[uid] = u.get("real_name") or u.get("name") or uid
        except RuntimeError:
            _names[uid] = uid
    return _names[uid]


def _named(text):
    """Slack writes a mention as <@U123>; say the person's name instead."""
    return re.sub(r"<@(\w+)(?:\|[^>]*)?>", lambda m: "@" + _user(m.group(1)), text)


def read(channel, limit=15):
    c = _channel(channel)
    msgs = _call("conversations.history", channel=c["id"], limit=limit).get("messages", [])
    return {"channel": c["name"], "messages": [{"author": _user(m["user"]) if m.get("user") else m.get("username", "bot"),
                                                "text": _named(m.get("text", ""))[:500]} for m in reversed(msgs)]}


def post(channel, text):
    c = _channel(channel)
    _call("chat.postMessage", http="POST", channel=c["id"], text=text[:3500])
    return f"Posted in #{c['name']} on Slack."
