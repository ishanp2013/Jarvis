"""Instant, offline answers to greetings and small talk ("hi", "who are you", "thank you"), so these
feel snappy and work with no AI model. Only whole short phrases match; anything longer goes on to
the commands and the AI as usual."""
import datetime as dt
import random
import re

from ..config import settings

JOKES = [
    "I would tell you a UDP joke, but you might not get it.",
    "There are ten kinds of people: those who understand binary, and those who don't.",
    "I asked the Wi-Fi for a joke. The punchline is still buffering.",
    "Why did the computer go to the doctor? It had a virus. Nothing a restart couldn't fix.",
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
]


def _greeting():
    h = dt.datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


def _name():
    return settings.get("assistant_name") or "Jarvis"


_WHO = (r"(?:who (?:are|r) (?:you|u)|what are you|what's your name|whats your name|what is your name|introduce yourself"
        r"|tell me about yourself)")


def asks_who(text):
    """True for "who are you" and the like."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w' ]", "", text.lower())).strip()
    return bool(re.match(rf"^(?:(?:hey|hi|yo|ok|okay|so|bro) )?{_WHO}(?: jarvis| bro)?$", t))


def introduction(owner=None):
    """How Jarvis says who he is, the same everywhere. `owner` is who he works for, if it isn't the listener."""
    if owner is None:
        owner = (settings.get("user_name") or "").strip().split(" ")[0]
    return f"I am {_name()}, {owner + chr(39) + 's' if owner else 'your'} personal assistant. My developer is Ishan."


def bot_introduction():
    """The introduction for people writing to a bot: they aren't the one Jarvis works for, so it names them."""
    return introduction((settings.get("user_name") or "").strip().split(" ")[0] or "my boss")


def _capabilities():
    return ("I can open, close and arrange your apps, play music on Spotify, search the web with sources, "
            "find your files, check the weather, read and send email, manage your calendar and tasks, "
            "post to Discord, send WhatsApp messages, check GitHub, run your routines, and tell you how your PC is doing. "
            "Connect accounts and an AI model in Settings for full conversations.")


# ---- the clock and the calendar
_WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_FEASTS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new year's": (1, 1), "new years": (1, 1),
           "new year's day": (1, 1), "new year's eve": (12, 31), "new years eve": (12, 31), "halloween": (10, 31), "valentine's day": (2, 14)}
_NUMBERS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def _day(words, today):
    """The date that "tomorrow", "next Monday", "in 3 days" or "20 November" means, or None."""
    w = re.sub(r"^(?:on |for )+", "", words.strip().lower())
    w = re.sub(r"(?:'s)?(?: date)?$", "", w) if w not in _FEASTS else w
    plain = {"": 0, "today": 0, "tomorrow": 1, "yesterday": -1, "day after tomorrow": 2, "day before yesterday": -2}
    if (n := plain.get(re.sub(r"^the ", "", w))) is not None:
        return today + dt.timedelta(days=n)
    if m := re.match(rf"^(?:(this|next|coming|this coming|last) )?({'|'.join(_WEEK)})$", w):
        i = _WEEK.index(m[2])
        if m[1] == "last":
            return today - dt.timedelta(days=(today.weekday() - i) % 7 or 7)
        return today + dt.timedelta(days=(i - today.weekday()) % 7 or 7)
    if w in ("the weekend", "this weekend", "weekend"):
        return today + dt.timedelta(days=(5 - today.weekday()) % 7)
    number = rf"(\d{{1,4}}|{'|'.join(_NUMBERS)})"
    if m := re.match(rf"^(?:in )?{number} (day|week)s?(?: from (?:now|today)|'? time| (ago))?$", w):
        n = int(_NUMBERS.get(m[1], m[1]) if m[1] in _NUMBERS else m[1]) * (7 if m[2] == "week" else 1)
        return today + dt.timedelta(days=-n if m[3] else n)
    month_day = _FEASTS.get(w)
    m = re.match(r"^(?:the )?(\d{1,2})(?:st|nd|rd|th)?(?: of)? ([a-z]{3,9})$", w) or re.match(r"^([a-z]{3,9}) (?:the )?(\d{1,2})(?:st|nd|rd|th)?$", w)
    if m:
        day, month = (m[1], m[2]) if m[1].isdigit() else (m[2], m[1])
        full = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
        if month[:3] in _MONTHS and full[_MONTHS.index(month[:3])].startswith(month):
            month_day = _MONTHS.index(month[:3]) + 1, int(day)
    if month_day:
        try:
            date = dt.date(today.year, *month_day)
            return date if date >= today else date.replace(year=today.year + 1)
        except ValueError:
            return None
    return None


def _moment(words, now):
    """The next midnight, noon, "5pm" or "17:30", or None."""
    w = words.strip()
    if w in ("midnight", "noon", "midday"):
        hours, mins = [0 if w == "midnight" else 12], 0
    elif (m := re.match(r"^(\d{1,2})(?:[:.](\d\d))?\s*([ap])?\.?(?:m\.?)?(?: o'?clock)?$", w)) and int(m[1]) < 24 and int(m[2] or 0) < 60:
        h, mins = int(m[1]), int(m[2] or 0)
        hours = [h % 12 + (12 if m[3] == "p" else 0)] if m[3] else [h, h + 12] if 0 < h < 12 else [h]
    else:
        return None
    times = [now.replace(hour=h % 24, minute=mins, second=0, microsecond=0) for h in hours]
    return min(t if t > now else t + dt.timedelta(days=1) for t in times)


def clock(text, now=None):
    """The time, a date, or how long until something, worked out here. None for anything else ("what time is it in Tokyo")."""
    now = now or dt.datetime.now()
    today = now.date()
    t = re.sub(r"\s+", " ", text.lower().strip().rstrip("?.!"))
    t = re.sub(r"^(?:do you know|tell me|can you tell me) (?=what|how|when)", "", t)
    if re.match(r"^(?:what(?:'s| is) the time|what time is it|what is the current time|what's the current time)(?: now| please| today| here)*$", t):
        return now.strftime("It's %H:%M.")
    if m := re.match(r"^how (?:(?:many|much) (hours|minutes|time)|(long))(?: (?:is it|is there|are there|is left|are left|left|do i have|have i got|to go))* (?:until|till|til|to|before) (.+)$", t):
        end = _moment(m[3], now)
        if not end and m[1] in ("hours", "minutes") and (day := _day(m[3], today)) and day > today:
            end = dt.datetime.combine(day, dt.time())
        if end:
            mins = round((end - now).total_seconds() / 60)
            if m[1] == "minutes":
                return f"{mins} minutes."
            h, left = divmod(mins, 60)
            parts = ([f"{h} hour{'s' * (h != 1)}"] if h else []) + ([f"{left} minute{'s' * (left != 1)}"] if left or not h else [])
            return " and ".join(parts) + "."
    if m := re.match(r"^how (?:many (days|weeks)|long)(?: (?:is it|is there|are there|is left|are left|left|do i have|have i got|to go))* (?:until|till|til|to|before) (.+)$", t):
        day = _day(m[2], today)
        if not day or day < today:
            return None
        n = (day - today).days
        if m[1] == "weeks" and n >= 7:
            w, d = divmod(n, 7)
            return f"{w} week{'s' * (w != 1)}" + (f" and {d} day{'s' * (d != 1)}" if d else "") + f". It's on {day:%A}, {day.day} {day:%B}."
        return "That's today." if n == 0 else f"{n} day{'s' * (n != 1)}. It's on {day:%A}, {day.day} {day:%B}."
    m = re.match(r"^what(?:'s| is| was| will be) (?:the )?(today|tomorrow|yesterday)(?:'s date)$", t) \
        or re.match(r"^what(?:'s| is| was| will)?(?: be)? the (?:date|day)(?: of the week)?(?: (?:is it|is|was|will it be))?(?: (.+))?$", t) \
        or re.match(r"^(?:what|which) (?:date|day)(?: of the week)? (?:is|was|will|does)(?: it| that)?(?: be)?(?: (.+?))?(?: (?:be|fall)(?: on)?)?$", t) \
        or re.match(r"^when(?:'s| is) (.+)$", t)
    if not m or t.startswith("when") and not _day(m[1], today):
        return None
    day = _day(m[1] or "", today)
    if not day:
        return None
    if day == today:
        return now.strftime("It's %A, %d %B %Y.")
    said = "That was" if day < today else "That's"
    return f"{said} {day:%A}, {day.day} {day:%B %Y}."


_RULES = [
    (r"(?:hi|hello|hey|hiya|howdy|yo|greetings|hey there|hi there|hello there)", lambda: f"{_greeting()}. How can I help?"),
    (r"good (?:morning|afternoon|evening)", lambda: f"{_greeting()}. What can I do for you?"),
    (r"(?:how are you|how are you doing|how's it going|how are things|you good|how do you do)",
     lambda: random.choice(["All systems running smoothly. How can I help?", "Fully operational and at your service.",
                            "Never better. What do you need?"])),
    (r"(?:what's up|whats up|sup|wassup)", lambda: "Just keeping an eye on things. What do you need?"),
    (_WHO, introduction),
    (r"(?:what can you do|what do you do|help|help me|what are your (?:features|abilities|skills)|how can you help(?: me)?)", _capabilities),
    (r"(?:who (?:made|built|created) you|who is your (?:creator|maker))",
     lambda: "I was created by Ishan. I run right here on your PC, and everything stays on it unless you connect an online service."),
    (r"(?:are you (?:there|awake|listening|online)|you there|jarvis\??)", lambda: "Always. What do you need?"),
    (r"(?:thanks|thank you|thank you so much|thanks a lot|cheers|nice|great|perfect|awesome|good job|well done)",
     lambda: random.choice(["You're welcome.", "Any time.", "Happy to help.", "My pleasure."])),
    (r"good ?night", lambda: "Good night. Rest well."),
    (r"(?:bye|goodbye|see you|see you later|later|i'm off|that's it for now)",
     lambda: random.choice(["Goodbye. I'll be here if you need me.", "See you soon."])),
    (r"(?:tell me a joke|say something funny|make me laugh|joke)", lambda: random.choice(JOKES)),
    (r"(?:are you (?:real|human|an ai|a robot))", lambda: "I'm an AI assistant running on your PC. Real enough to get things done."),
    (r"(?:i love you|love you)", lambda: "That's very kind. I'm rather fond of working for you too."),
    (r"(?:are you (?:smart|clever)|you're (?:smart|clever))", lambda: "Clever enough to know what I don't know, and to look it up."),
]
_COMPILED = [(re.compile(rf"^(?:(?:hey|hi|ok|okay) )?{pat}(?: jarvis)?$"), fn) for pat, fn in _RULES]


def reply(text):
    """An instant answer for small talk, or None. `text` is lowercase without the wake phrase."""
    t = re.sub(r"[^\w' ]", "", text).strip()
    t = re.sub(r"\s+", " ", t)
    for pat, fn in _COMPILED:
        if pat.match(t):
            return fn()
    return None
