"""Notes about the user, taken from what they say to Jarvis (never from other people's messages). They are kept as
memories, so they reach the model's instructions and can be read, edited and deleted in Settings."""
import datetime as dt
import logging
import re
import threading
import time

from . import ai
from .config import settings

log = logging.getLogger(__name__)
MARK = "Noticed: "
_UNTIL = re.compile(r" \(only until (\d{4}-\d\d-\d\d)\)$")
_ABOUT_ME = re.compile(r"\b(?:i|i'm|im|i've|i'll|i'd|my|me|we|our)\b", re.I)
_SECRET = re.compile(r"\b(?:password|passcode|otp|pin|cvv|card number|api key|token|secret)\b|\b\d{6,}\b", re.I)
_WEEKLY = re.compile(r"^(?:yes,? )?(?:it'?s )?(?:every|each|weekly)\b|^(?:every|each) (?:week|\w+day)\b")
_TIME = re.compile(r"\b\d{1,2}(?::\d\d)? ?(?:a\.?m\.?|p\.?m\.?)|\b\d{1,2}:\d\d\b|\b(?:till|until|at|from) \d{1,2}\b", re.I)
_REPEATS = re.compile(r"\b(?:every|each|weekly|daily|always|usually|normally|(?:mon|tues|wednes|thurs|fri|satur|sun)days|weekdays|weekends)\b", re.I)
_ONE_DAY = re.compile(r"\b(?:today|tonight|tomorrow|this (?:morning|afternoon|evening))\b", re.I)
_EVERY = re.compile(r"\b(?:every|each) (?:\w+day|week)\b,? ?|\bweekly\b ?", re.I)
_ONCE = re.compile(r"^(?:no,? )?(?:it'?s )?(?:just|only) (?:tonight|today|this once|once|this time|this week)\b|^(?:just|only) this once\b")

SYSTEM = """You keep short notes about one person, from what they say to their voice assistant.
Note only lasting, useful things about THEM: routines, plans with a time, likes and dislikes, people in their life, how they like things done, corrections.
Do not note commands ("open YouTube"), questions, small talk, anything about a password or other secret, or health, money or other very private matters.
Reply with JSON only: {"notes": [{"text": "...", "replaces": null, "until": null, "unsure_if_weekly": false}]}
- text: one short sentence that starts with a verb (no he or she), with days and times written out. Never say something repeats unless they said so. Usually there is nothing to note: then "notes" is [].
- replaces: the number of an existing note that this corrects or updates, else null.
- until: for something that happens once, its date as YYYY-MM-DD, else null.
- unsure_if_weekly: true when they mention a plan or class at a time and it isn't clear whether it repeats every week."""


class Learner:
    def __init__(self, brain):
        self.brain = brain
        self.asked = None           # (note id, note without its date, weekday, when) while "every week?" waits
        self._busy = threading.Lock()

    def worth(self, text):
        return len(text.split()) >= 4 and bool(_ABOUT_ME.search(text)) and not _SECRET.search(text) \
            and not re.match(r"^(?:what|how|why|who|when|where|which|can you|could you|do you)\b|^remember\b|^forget\b", text, re.I)

    def hear(self, text):
        """Takes notes in the background, so answering isn't slowed down."""
        if settings.get("learn_from_chat") and self.worth(text):
            threading.Thread(target=self.take, args=(text,), daemon=True, name="learn").start()

    def take(self, text, now=None):
        now = now or dt.datetime.now()
        store = self.brain.store
        with self._busy:
            try:
                prune(store, now.date())
                mine = [m for m in store.memories() if m["text"].startswith(MARK)][-40:]
                known = "\n".join(f"{m['id']}. {m['text'][len(MARK):]}" for m in mine) or "(none)"
                raw = ai.complete(SYSTEM, f"Now: {now:%A %d %B %Y, %H:%M} ({now:%Y-%m-%d}).\nExisting notes:\n{known}\n\nThey just said: {text}",
                                  kind="learn", max_tokens=600)
                notes = ai.parse_json(raw)
                notes = notes.get("notes", []) if isinstance(notes, dict) else notes
                ids = {m["id"] for m in mine}
                for n in [x for x in notes if isinstance(x, dict)][:3]:
                    self._keep(n, ids, now, text)
            except Exception as e:           # learning must never get in the way
                log.warning("couldn't take a note: %s", str(e)[:200])

    def _keep(self, n, ids, now, said):
        body = " ".join(str(n.get("text") or "").split())[:200]
        if len(body) < 8 or _SECRET.search(body):
            return
        store, unsure = self.brain.store, n.get("unsure_if_weekly") is True
        until = str(n.get("until") or "")
        until = until if re.fullmatch(r"\d{4}-\d\d-\d\d", until) else ""
        # small models like to decide a plan repeats: only their own words can say so
        if _TIME.search(said) and not _REPEATS.search(said):
            body = " ".join(_EVERY.sub("", body).split())
            unsure = not _ONE_DAY.search(said)
            until = until or f"{now:%Y-%m-%d}"
        elif _REPEATS.search(said):
            unsure, until = False, ""
        if unsure:
            until = until or f"{now:%Y-%m-%d}"        # a one-off until they say otherwise, so it is never wrongly repeated
        if str(n.get("replaces")).isdigit() and int(n["replaces"]) in ids:
            store.forget(int(n["replaces"]))
        note = MARK + body + (f" (only until {until})" if until else "")
        store.remember(note)
        store.log("memory", f"Noted: {body}", "jarvis")
        if unsure and (row := next((m for m in store.memories() if m["text"] == note), None)):
            day = dt.date.fromisoformat(until).strftime("%A")
            self.asked = (row["id"], body, day, time.time())
            self.brain.announce(f"I've noted that. Is it every {day}, or just this once?")

    def answered(self, t):
        """The reply to "every week, or just this once?"; None when these words are something else."""
        if not self.asked or time.time() - self.asked[3] > 180:
            self.asked = None
            return None
        ident, body, day, _ = self.asked
        if _WEEKLY.search(t):
            self.brain.store.forget(ident)
            self.brain.store.remember(f"{MARK}Every {day}: {body}")
            self.asked = None
            return f"Got it, every {day}."
        if _ONCE.search(t):
            self.asked = None
            return "Okay, just this once."
        return None


def prune(store, today=None):
    """Removes one-off notes whose day has passed."""
    today = (today or dt.date.today()).isoformat()
    for m in store.memories():
        if m["text"].startswith(MARK) and (r := _UNTIL.search(m["text"])) and r[1] < today:
            store.forget(m["id"])
