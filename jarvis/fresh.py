"""Staying up to date: once a day, headlines on the topics in Settings are saved on this PC. A question about
something recent gets the matching ones, along with a search done at that moment."""
import datetime as dt
import json
import logging
import re
import threading
import time

from .config import HOME, settings
from .tools import web

log = logging.getLogger(__name__)
FILE = HOME / "catchup.json"
_FRESH = re.compile(r"\b(?:latest|newest|recent(?:ly)?|currently|current|right now|nowadays|this (?:week|month|year|season)|last (?:night|week|month)|"
                    r"yesterday|tonight|news|headlines|who won|score|released?|release date|price of|update on|as of|202[4-9]|who is the (?:president|prime minister|ceo|champion))\b", re.I)
_STOP = set("the a an and or of to in on for with is are was were be what whats who how when where which did do does has have it its this that latest new "
            "news today me my about tell give any now from at by".split())


def needed(text):
    """Whether a question is about something a model's training is likely to be behind on."""
    return bool(_FRESH.search(text))


def topics():
    return [t.strip() for t in str(settings.get("catchup_topics") or "").split(",") if t.strip()][:10]


def _read():
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def refresh(search=None):
    search = search or web.news
    items = []
    for topic in topics():
        try:
            items += [{"topic": topic, **{k: str(r.get(k) or "")[:300] for k in ("title", "source", "date", "snippet", "url")}}
                      for r in search(f"{topic} news today", max_results=6)]
        except Exception as e:
            log.warning("catch-up on %s failed: %s", topic, str(e)[:200])
        time.sleep(2 if search is web.news else 0)          # search sites block quick repeats
    if items:
        FILE.write_text(json.dumps({"day": dt.date.today().isoformat(), "items": items}, ensure_ascii=False), encoding="utf8")
    return len(items)


def due():
    return bool(settings.get("catchup_enabled")) and _read().get("day") != dt.date.today().isoformat()


def watch(done=lambda n: None):
    """The first time Jarvis is running on a day (tried again every 15 minutes if it was offline)."""
    def loop():
        time.sleep(60)
        while True:
            if due() and (n := refresh()):
                done(n)
            time.sleep(900)
    threading.Thread(target=loop, daemon=True, name="catch-up").start()


def _words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 1}


def notes(question):
    """This morning's headlines that share words with the question, to put in front of the model."""
    want = _words(question)
    scored = [(len(want & _words(f"{i['topic']} {i['title']} {i['snippet']}")), i) for i in _read().get("items", [])]
    best = [i for n, i in sorted(scored, key=lambda x: -x[0]) if n][:4]
    if not best:
        return ""
    return f"\n\nHeadlines collected on {_read().get('day')}:\n" + "\n".join(f"- {i['title']} ({i['source']}): {i['snippet'][:200]}" for i in best)


def highlights():
    data = _read()
    by = {}
    for i in data.get("items", []):
        by.setdefault(i["topic"], []).append(i["title"])
    if not by:
        return ""
    when = "Today" if data.get("day") == dt.date.today().isoformat() else f"On {data.get('day')}"
    return f"{when} I collected these. " + " ".join(f"{t[:1].upper()}{t[1:]}: {'; '.join(v[:2])}." for t, v in by.items())
