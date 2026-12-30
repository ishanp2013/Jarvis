"""Small helpers the service modules share: plain messages when a service can't be reached, and safe matching of people's names."""
import datetime as dt
import difflib
import html
import json
import os
import re
import threading
import time
from contextlib import contextmanager

import httpx
import pywintypes
import win32crypt

_files = threading.Lock()


@contextmanager
def reach(service):
    """Turns "no internet" and "too slow" into a sentence fit to say out loud."""
    try:
        yield
    except httpx.TimeoutException as e:
        raise RuntimeError(f"{service} took too long to answer. Try again in a moment.") from e
    except httpx.HTTPError as e:
        raise RuntimeError(f"I couldn't reach {service}. Check your internet connection and try again.") from e


def body(r, service):
    """The JSON in an answer. A service that is down often sends a web page instead."""
    try:
        return r.json()
    except (json.JSONDecodeError, ValueError) as e:
        raise RuntimeError(f"{service} isn't working properly right now (error {r.status_code}). Try again later.") from e


def _words(name):
    return str(name or "").casefold().split()


def match(said, names):
    """(name, []) when it's clear who is meant: the exact name, or the only one that starts with those words ("Sam" for "Sam Lee").
    Otherwise (None, the names that were perhaps meant), so nothing goes to a person who only sounds similar."""
    want, names = _words(said), list(names)
    if not want:
        return None, []
    exact = [n for n in names if _words(n) == want]
    if len(exact) == 1 or said in exact:
        return (said if said in exact else exact[0]), []
    if exact:
        return None, exact[:4]
    starts = [n for n in names if _words(n)[:len(want)] == want]
    if len(starts) == 1:
        return starts[0], []
    if starts:
        return None, starts[:4]
    text, low = " ".join(want), {" ".join(_words(n)): n for n in names}
    close = difflib.get_close_matches(text, list(low), n=3, cutoff=0.6)
    close += [k for k in low if k not in close and k and (set(want) & set(k.split()) or (len(text) > 2 and text in k))]
    return None, [low[k] for k in close[:4]]


def did_you_mean(names):
    return "Did you mean " + (", ".join(names[:-1]) + " or " + names[-1] if len(names) > 1 else names[0]) + "?"


def read_locked(path):
    """The text in a DPAPI-encrypted file, or "" when it isn't there or can't be read. The file is never deleted here."""
    with _files:
        for attempt in range(5):
            try:
                return win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 0)[1].decode()
            except PermissionError:      # another program has it open for a moment
                time.sleep(0.05)
            except (OSError, pywintypes.error, UnicodeDecodeError):
                break
        return ""


def write_locked(path, text, label):
    """Written next to the old file and swapped in, so a crash or a reader never sees half a file."""
    blob = win32crypt.CryptProtectData(text.encode(), label, None, None, None, 0)
    with _files:
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        for attempt in range(20):
            try:
                return os.replace(tmp, path)
            except PermissionError:      # a virus scanner or backup has it open for a moment
                if attempt == 19:
                    raise
                time.sleep(0.05)


def when(text):
    """(local datetime, whether it's only a date) from an ISO date or time, "today" or "tomorrow"."""
    t = str(text).strip()
    if t.lower() in ("today", "tomorrow"):
        t = (dt.date.today() + dt.timedelta(days=t.lower() == "tomorrow")).isoformat()
    try:
        d = dt.datetime.fromisoformat(t)
    except ValueError as e:
        raise RuntimeError(f"I couldn't tell which day or time \"{text}\" is. Say it as a date, like 2026-11-04 or 2026-11-04T15:00.") from e
    return (d.astimezone().replace(tzinfo=None) if d.tzinfo else d), len(t) <= 10


def html_text(page):
    """The readable text of an HTML email."""
    page = re.sub(r"(?is)<(script|style|head|title)\b.*?</\1>|<!--.*?-->", " ", page)
    page = re.sub(r"\s+", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h[1-6]|table)>", "\n", page)
    lines = (" ".join(x.split()) for x in html.unescape(re.sub(r"<[^>]+>", " ", page)).split("\n"))
    return "\n".join(x for x in lines if x)
