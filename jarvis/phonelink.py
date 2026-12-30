"""Call Jarvis: talk to him from the Jarvis app on your phone, anywhere, through your own free Firebase database.

The phone writes what you said under /up, the laptop answers under /down, both scrambled (AES-GCM) with a key that was
copied to the phone over the USB cable, so Google only carries unreadable text. The database rules let in only that one
phone. Nothing here runs until the phone has been paired (Settings, or android/ring.py pair)."""
import asyncio
import base64
import json
import logging
import os
import queue
import random
import re
import subprocess
import tempfile
import threading
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import screencast
from .config import settings

log = logging.getLogger("phonelink")
KEYS = Path("C:/JarvisKeys")
LINK = KEYS / "phone-link.json"      # {"db": ..., "key": base64, "uid": ...}
TOKEN = KEYS / "phone-token.txt"     # where to send a ring
DATABASE = KEYS / "database.txt"     # your Realtime Database address
CABLE = Path(__file__).resolve().parent.parent / "android" / "pair.ps1"
SCOPES = ["https://www.googleapis.com/auth/firebase.database", "https://www.googleapis.com/auth/userinfo.email"]
YES = re.compile(r"^(?:(?:hey )?jarvis,? )?(yes|yeah|yep|confirm|do it|go ahead|sure|approve)\b", re.I)
SHOW = re.compile(r"^(?:(?:hey )?jarvis,? )?(?:please )?(?:can you |could you )?(?:show(?: me)?|let me see|can i see|i want to see) (?:my |the |your )?"
                  r"(?:(?:laptop|computer|pc)(?:'s)? )?(?:screen|display|desktop)(?: live)?(?: please)?[.?!]*$", re.I)
MAX_AGE = 120                        # seconds: an older message is stale or a replay
SPOKEN = 600                         # characters of a reply that are read aloud
GIVE_UP = 90                         # seconds: then stop, so the next thing said isn't stuck behind this one


# What Jarvis says while he works, picked from the words of the request (no AI, so it's instant). First match wins.
WAITING = [
    (r"home ?work|assignment|tasks?\b|due\b|school|class|exam|test\b", ("Checking your tasks now", "Let me look at your school list")),
    (r"e-?mails?|inbox", ("Going through your email", "Checking your inbox now")),
    (r"whats ?app|discord|telegram|slack|messages?\b|texted|repl(?:y|ied)", ("Checking your messages", "Let me see what came in")),
    (r"weather|rain|temperature|forecast|hot\b|cold\b", ("Checking the weather", "Let me look outside, so to speak")),
    (r"calendar|schedule|event|meeting|plans?\b|remind", ("Checking your schedule", "Let me look at your calendar")),
    (r"restaurant|place|near(?:by| me)", ("Looking around for you", "Checking what's nearby")),
    (r"search|news|look up|google|who\b|why\b|how (?:do|does|did|many|much|to)|what (?:is|are|was)|tell me about|explain",
     ("Let me look that up", "Looking into it now")),
    (r"theme|code|design|game|document|presentation|slides|write|make|build|create|change", ("I'll get started on that", "Working on it now")),
    (r"open|close|play|pause|start|stop|lock|launch|turn|screenshot|volume", ("Doing that now", "On it")),
    (r"screen|see\b|look", ("Let me have a look",)),
]
STILL = ("Still working on it", "Nearly there, bear with me", "This one is taking a little longer")


def with_honorific(text):
    name = (settings.get("honorific") or "").strip()
    return f"{text}, {name}." if name else f"{text}."


def waiting_line(request):
    for pattern, lines in WAITING:
        if re.search(rf"\b(?:{pattern})", request, re.I):
            return with_honorific(random.choice(lines))
    return with_honorific(random.choice(("Give me a second", "Thinking about that now")))


def key_file():
    for f in KEYS.glob("*.json"):
        try:
            if json.loads(f.read_text(encoding="utf-8")).get("type") == "service_account":
                return f
        except (OSError, ValueError, AttributeError):
            pass
    return None


# ---------- pairing over the USB cable
def database():
    try:
        return DATABASE.read_text(encoding="utf-8").strip().rstrip("/")
    except OSError:
        return ""


def status():
    """What the settings screen shows: whether a phone is paired, or what is still missing before one can be."""
    try:
        link = json.loads(LINK.read_text(encoding="utf-8"))
        paired = bool(link.get("uid") and link.get("key"))
    except (OSError, ValueError, AttributeError):
        paired = False
    missing = ""
    if not key_file():
        missing = f"First put your Firebase private key file in {KEYS}."
    elif not database():
        missing = f"First put your Realtime Database address in {DATABASE}."
    return {"paired": paired and not missing, "missing": missing}


def cable(action, path):
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CABLE), action, str(path)],
                          capture_output=True, text=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise RuntimeError(done.stdout.strip() or "Couldn't reach the phone over the cable.")


def rules(uid):
    """Nobody may read or write anything, except the one paired phone in its own three places."""
    mine = f"auth != null && auth.uid === '{uid}'"
    return {"rules": {".read": False, ".write": False,
                      "up": {".write": mine}, "down": {".read": mine, ".write": mine}, "status": {".read": mine}}}


def _token(scopes):
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_file(str(key_file()), scopes=scopes)
    creds.refresh(Request())
    return creds


def lock(address, uid):
    r = httpx.put(f"{address}/.settings/rules.json", content=json.dumps(rules(uid)),
                  headers={"Authorization": f"Bearer {_token(SCOPES).token}"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Couldn't lock the database (error {r.status_code}).")


def pair():
    """Read the phone's id over the cable, give it a new secret key and let only it into the database."""
    if missing := status()["missing"]:
        raise RuntimeError(missing)
    address = database()
    with tempfile.TemporaryDirectory() as tmp:
        cable("get", tmp)
        token = Path(tmp, "token.txt").read_text(encoding="utf-8").strip()
        uid = Path(tmp, "uid.txt").read_text(encoding="utf-8").strip()
        if not uid.isalnum():
            raise RuntimeError("That phone id doesn't look right.")
        key = base64.b64encode(os.urandom(32)).decode()      # new every time, so pairing again shuts out an old phone
        drop = Path(tmp, "pair.json")
        drop.write_text(json.dumps({"db": address, "key": key}), encoding="utf-8")
        cable("put", drop)
    lock(address, uid)
    TOKEN.write_text(token, encoding="utf-8")
    LINK.write_text(json.dumps({"db": address, "key": key, "uid": uid}), encoding="utf-8")


def unpair():
    """Forget the phone and shut it out of the database."""
    if address := database():
        lock(address, "nobody")
    LINK.unlink(missing_ok=True)
    TOKEN.unlink(missing_ok=True)


def ring(text):
    """Make the paired phone ring and say the text."""
    if not TOKEN.exists():
        raise RuntimeError("Pair the phone first.")
    creds = _token(["https://www.googleapis.com/auth/firebase.messaging"])
    # high priority wakes a sleeping phone; after 30 seconds a call that couldn't be delivered is dropped
    body = {"message": {"token": TOKEN.read_text(encoding="utf-8").strip(), "data": {"type": "call", "text": text[:500]},
                        "android": {"priority": "high", "ttl": "30s"}}}
    r = httpx.post(f"https://fcm.googleapis.com/v1/projects/{creds.project_id}/messages:send", json=body,
                   headers={"Authorization": f"Bearer {creds.token}"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Firebase didn't accept the ring (error {r.status_code}).")


_waiting, _waiting_lock = [], threading.Lock()


def call_me(text, delay=8.0):
    """You're out and something came up: ring the phone. Several things at once make one call, not a row of them."""
    if not (settings.get("user_out") and status()["paired"]):
        return
    with _waiting_lock:
        _waiting.append(text.strip())
        if len(_waiting) > 1:
            return
    timer = threading.Timer(delay, _ring_waiting)
    timer.daemon = True
    timer.start()


def _ring_waiting():
    with _waiting_lock:
        text = " ".join(_waiting)
        _waiting.clear()
    if not (text and settings.get("user_out")):      # you came back in the meantime
        return
    try:
        ring(text)
        log.info("rang the phone")
    except Exception as e:
        log.warning("couldn't ring the phone: %s", type(e).__name__)


def seal(key, data, direction):
    iv = os.urandom(12)
    return base64.b64encode(iv + AESGCM(key).encrypt(iv, json.dumps(data).encode(), direction.encode())).decode()


def unseal(key, text, direction):
    raw = base64.b64decode(text)
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], direction.encode()))


def voice(text):
    """The words in Jarvis's own voice, as MP3 bytes; None if it can't be made (the phone then uses its own voice)."""
    try:
        import edge_tts

        async def run():
            out = bytearray()
            talk = edge_tts.Communicate(text[:SPOKEN], settings["edge_voice"], rate=settings["edge_rate"], pitch=settings["edge_pitch"])
            async for part in talk.stream():
                if part["type"] == "audio":
                    out.extend(part["data"])
            return bytes(out)

        return asyncio.run(run()) or None
    except Exception as e:
        log.warning("no voice for the phone: %s", type(e).__name__)
        return None


def entries(change):
    """(id, value) pairs from one change under /up. Depending on how it was written, the change is everything at once,
    one message, or just the "m" inside one message (which is what the phone app sends)."""
    data, where = change.get("data"), change.get("path", "/").strip("/")
    if not data:
        return []
    if not where:
        return list(data.items())
    message_id, _, field = where.partition("/")
    return [(message_id, {field: data} if field else data)]


class PhoneLink:
    def __init__(self, jarvis, link):
        self.j = jarvis
        self.db = link["db"].rstrip("/")
        self.key = base64.b64decode(link["key"])
        self.inbox = queue.Queue()
        self.seen = {}               # message id -> when, so nothing is handled twice
        self.replies = None          # a list while a phone request is being handled
        self.cards = set()           # approval cards this call has been told about
        self.lines = {}              # waiting lines already spoken once, so they come at once next time
        self.working = None          # the request being handled right now
        self.job_time = 0            # seconds the newest background task has taken
        self.last = 0.0              # when the phone last said something
        self.stopped = threading.Event()     # set when the phone is unpaired or paired again
        self.about = ""              # what Jarvis rang about, when the caller is answering that
        self.live = screencast.Screencast(self)      # the laptop's screen on the phone, while the app is showing it
        self.ahead = 0.0             # seconds Google's clock is ahead of this laptop's (the phone uses Google's)
        self._creds = None
        self._lock = threading.Lock()
        self.http = httpx.Client(timeout=20)     # one open connection: a new one for each message costs a second

    def now(self):
        """The time by Google's clock, so a laptop clock that is a few minutes off doesn't make every message look old."""
        return time.time() + self.ahead

    def _set_clock(self, response):
        try:
            self.ahead = parsedate_to_datetime(response.headers["date"]).timestamp() - time.time()
        except (KeyError, ValueError, TypeError):
            pass       # no usable date: keep what we had

    # ---------- talking to the database
    def headers(self):
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        with self._lock:
            if self._creds is None:
                self._creds = service_account.Credentials.from_service_account_file(str(key_file()), scopes=SCOPES)
            if not self._creds.valid:
                self._creds.refresh(Request())
            return {"Authorization": f"Bearer {self._creds.token}"}

    def call(self, method, path, data=None, quiet=False):
        r = self.http.request(method, f"{self.db}/{path}.json" + ("?print=silent" if quiet else ""), headers=self.headers(),
                              content=None if data is None else json.dumps(data))
        r.raise_for_status()
        self._set_clock(r)
        return r

    def send(self, message):
        """An answer for the phone. Tried again for a while when the internet drops: it's the only copy."""
        sealed, name = {"m": seal(self.key, message, "down")}, f"{int(time.time() * 1000):013d}-{os.urandom(4).hex()}"
        for wait in (1, 3, 8, 0):
            try:
                self.call("PUT", f"down/{name}", sealed, quiet=True)      # the same place every time, so it can't arrive twice
                return
            except Exception as e:
                log.warning("couldn't reach the phone: %s", type(e).__name__)
                time.sleep(wait)

    def fill(self, text, ticket):
        """Say a waiting line, unless the answer is already there by the time the voice is ready."""
        if text not in self.lines:
            self.lines[text] = voice(text)
        audio = self.lines[text]
        if ticket == self.working:
            self.send({"type": "wait", "text": text, "audio": base64.b64encode(audio).decode() if audio else ""})

    def say(self, kind, text, **more):
        started = time.time()
        audio = voice(text)
        log.info("made the voice in %.1f s", time.time() - started)
        self.send({"type": kind, "text": text, "audio": base64.b64encode(audio).decode() if audio else "", **more})

    # ---------- what arrives
    def accept(self, message_id, value):
        """One entry under /up: checked, then queued. Anything not sealed with the phone's key is dropped."""
        try:
            data = unseal(self.key, value["m"], "up")
            text, sent = str(data.get("text", "")).strip(), float(data["ts"]) / 1000
            view = data.get("view")
        except Exception:
            log.warning("ignored a message that wasn't from the paired phone")
            return False
        if not (text or view is not None) or abs(self.now() - sent) > MAX_AGE or message_id in self.seen:
            return False
        self.seen[message_id] = self.now()
        for old in [k for k, t in self.seen.items() if self.now() - t > MAX_AGE * 2]:
            del self.seen[old]
        if view is not None:                     # the app is showing the screen (or has just closed it)
            self.live.ask(view, data.get("got") or 0)
            return True
        if data.get("missed"):
            log.info("the phone had to fetch %d answers itself", int(data["missed"]))
        if data.get("about"):                    # the first thing said back on a call that Jarvis made
            self.about = str(data["about"]).strip()[:500]
        self.inbox.put(text[:2000])
        return True

    def on_event(self, kind, data):
        """Everything Jarvis shows on the laptop passes through here; a call gets its answers and approval cards."""
        if kind == "message" and data.get("note"):       # a notice for the laptop's own chat, not part of the call
            return
        if kind == "message" and data.get("role") == "assistant":
            if self.replies is not None:
                self.replies.append(data["text"])
            elif time.time() - self.last < 180 + self.job_time and self.j.brain.source == "phone":     # something finished a bit later
                threading.Thread(target=self.say, args=("reply", data["text"]), daemon=True).start()
        elif kind == "jobs" and data.get("jobs"):
            self.job_time = min(600, data["jobs"][0].get("seconds", 0))      # a long task may still report back to this call
        elif kind == "approval" and (self.replies is not None or data.get("tool") == "computer_confirm"
                                     and time.time() - self.last < 600 and self.j.brain.source == "phone"):
            self.cards.add(data["id"])       # a screen task's question is read out on the call, so a "yes" there may answer it

    def remember(self, about):
        """Put what he called about in the chat, so "what was that?" or "tell them I'll be late" makes sense to him."""
        brain = self.j.brain
        if not any(about[:80] in m["text"] or m["role"] == "assistant" and len(m["text"]) > 20 and m["text"] in about
                   for m in brain.store.recent_messages(8)):
            brain.store.add_message("assistant", about)
        for card in list(brain.pending.values()):      # he rang to ask this, so a "yes" on this call may answer it
            asked = (card.get("args") or {}).get("what") or ""
            if card.get("tool") == "computer_confirm" and asked and asked[:200] in about:
                self.cards.add(card["id"])

    def answer(self, text):
        self.last = time.time()
        if self.about:
            self.remember(self.about)
            self.about = ""
        waiting = list(self.j.brain.pending.values())
        if waiting and YES.match(text) and waiting[-1]["id"] not in self.cards:
            # a "yes" on the phone must not approve a card the caller never heard about
            return self.say("reply", f"There's a card waiting on your laptop from before: {waiting[-1]['title']}. Please check it there.")
        if SHOW.match(text):                     # the app opens the live screen inside the call
            return self.say("screen", with_honorific("Here's your screen"))
        self.replies = []
        ticket = self.working = object()
        timers = [threading.Timer(2.5, self.fill, args=(waiting_line(text), ticket)),
                  threading.Timer(11.0, self.fill, args=(with_honorific(random.choice(STILL)), ticket))]
        for timer in timers:
            timer.daemon = True
            timer.start()
        started = time.time()
        replies = self.replies

        def work():
            try:
                self.j.brain.handle(text, "phone")
            except Exception:
                log.exception("phone request")
                replies.append("Something went wrong on the laptop.")

        try:
            worker = threading.Thread(target=work, daemon=True, name="phone-request")
            worker.start()
            worker.join(GIVE_UP)
            if worker.is_alive():
                log.warning("a phone request took over %d s: stopped it", GIVE_UP)
                self.j.brain.interrupt()
                replies.append("That was taking too long, so I stopped. Please ask me again.")
        finally:
            self.working = None
            for timer in timers:
                timer.cancel()
            log.info("answered in %.1f s", time.time() - started)
            replies, self.replies = self.replies, None
            self.last = time.time()
        self.say("reply", " ".join(replies) or "Done.")

    # ---------- the loops
    def _answer_loop(self):
        while not self.stopped.is_set():
            try:
                text = self.inbox.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self.answer(text)
            except Exception:            # one bad request must not end the call for good
                log.exception("answering the phone")
                self.send({"type": "reply", "text": "Something went wrong on the laptop. Please ask me again.", "audio": ""})

    def _heartbeat(self):
        while not self.stopped.is_set():
            try:
                self.call("PUT", "status/seen", {".sv": "timestamp"})
            except Exception as e:
                log.debug("heartbeat: %s", type(e).__name__)
            self.stopped.wait(30)

    def _listen_once(self):
        headers = {**self.headers(), "Accept": "text/event-stream"}
        with httpx.stream("GET", f"{self.db}/up.json", headers=headers, timeout=httpx.Timeout(20, read=40)) as r:
            r.raise_for_status()
            self._set_clock(r)
            event = ""
            for line in r.iter_lines():
                if self.stopped.is_set():      # an old link must not eat messages meant for the new one
                    return
                if line.startswith("event:"):
                    event = line[6:].strip()
                    if event in ("auth_revoked", "cancel"):
                        return
                elif line.startswith("data:") and event in ("put", "patch"):
                    for message_id, value in entries(json.loads(line[5:])):
                        self.accept(message_id, value)
                        self.call("DELETE", f"up/{message_id}")

    def run(self):
        threading.Thread(target=self._answer_loop, daemon=True, name="phone-answer").start()
        threading.Thread(target=self._heartbeat, daemon=True, name="phone-heartbeat").start()
        while not self.stopped.is_set():
            try:
                self._listen_once()
            except Exception as e:       # offline, asleep and so on
                log.debug("listening again: %s", type(e).__name__)
                time.sleep(2)


def start(jarvis):
    """Start listening if a phone has been paired; otherwise do nothing."""
    try:
        link = json.loads(LINK.read_text(encoding="utf-8"))
        if not (link.get("uid") and key_file()):
            return None
        phone = PhoneLink(jarvis, link)
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    threading.Thread(target=phone.run, daemon=True, name="phone-link").start()
    log.info("waiting for calls from the phone")
    return phone
