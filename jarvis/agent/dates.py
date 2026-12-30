"""Due dates: reading them ("by Friday", "tomorrow", "20 Nov"), saying them ("Thursday"), and ranking tasks."""
import calendar
import datetime as dt
import re

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "a couple of": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10}

_MON = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?!\s+(?:be|have|not|need|also|want|get|take)\b)|june?|july?|aug(?:ust)?|"
        r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
# wed, sat and sun are also ordinary words, so on their own they need a word like "by" in front
_WD = r"((?:mon|tues|wednes|thurs|fri|satur|sun)day|mon|tues?|thu(?:rs?)?|fri|(?:(?<=on )|(?<=by )|(?<=due )|(?<=for )|(?<=next )|(?<=this )|(?<=^))(?:wed|sat|sun))"
_WDP = r"(?:\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|mon|tues?|wed|thu(?:rs?)?|fri|sat|sun)\b,?\s+(?:the\s+)?)?"   # "Friday 20 Nov": the date decides
_N = r"(\d{1,3}|a couple of|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
_ORD = r"(\d{1,2})(?:st|nd|rd|th)"


def _day(year, month, day):
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _coming(today, month, day, year=None):
    """That day and month: this year, or next year once it's more than two months past."""
    if year:
        return _day(int(year), month, int(day))
    d = _day(today.year, month, int(day))
    return _day(today.year + 1, month, int(day)) if d and d < today - dt.timedelta(days=60) else d


def _month(word):
    return MONTHS.index(word[:3]) + 1


def _month_end(today, plus=0):
    y, m = divmod(today.year * 12 + today.month - 1 + plus, 12)
    return dt.date(y, m + 1, calendar.monthrange(y, m + 1)[1])


def _weekday(word):
    return next(i for i, d in enumerate(DAYS) if d.startswith(word[:3]))


def _next(today, word):
    return today + dt.timedelta(days=(_weekday(word) - today.weekday()) % 7 or 7)  # "Friday" said on a Friday means next Friday


def _next_week(today, word="monday"):
    return today + dt.timedelta(days=7 - today.weekday() + _weekday(word))


def _numeric(today, m):
    a, b, y = int(m[1]), int(m[3]), m[4]
    if (a, b) == (24, 7):
        return None
    if b > 12 >= a:
        a, b = b, a      # 1/15 can only be the 15th of January
    return _coming(today, b, a, (int(y) + 2000 if int(y) < 100 else y) if y else None) if 1 <= b <= 12 else None  # day/month, as in the UK and UAE


def _in(today, m):
    n = COUNTS.get(m[1]) or int(m[1] if m[1].isdigit() else 0)
    if m[2] == "month":
        end = _month_end(today, n)
        return end.replace(day=min(today.day, end.day))
    return today + dt.timedelta(days=n * (7 if m[2] == "week" else 1))


def _the_nth(today, m):
    for plus in range(3):
        end = _month_end(today, plus)
        if int(m[1]) <= end.day and (d := end.replace(day=max(1, int(m[1])))) >= today:
            return d


# Tried in this order; a longer reading ("Friday next week") hides the shorter ones inside it.
_RULES = [(re.compile(p), f) for p, f in (
    (r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", lambda t, m: _day(int(m[1]), int(m[2]), int(m[3]))),
    (r"\b(?:last|past|previous)\s+(?:week(?:end)?|month|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", lambda t, m: None),
    (rf"(?<![\d:./]){_WDP}\b(\d{{1,2}})(?:st|nd|rd|th)?[\s-]*(?:of\s+)?{_MON}\b\.?(?:,?[\s-]+(20\d\d)\b)?", lambda t, m: _coming(t, _month(m[2]), m[1], m[3])),
    (rf"{_WDP}\b{_MON}\b\.?\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?(?![\w:])(?:,?\s+(20\d\d)\b)?", lambda t, m: _coming(t, _month(m[1]), m[2], m[3])),
    (rf"{_WDP}(?<![\d/.\-:])(\d{{1,2}})([/.-])(\d{{1,2}})\2(\d{{4}}|(?<=/)\d{{2}})(?![\d/])", _numeric),
    (rf"{_WDP}(?<![\d/.\-:])(\d{{1,2}})(/)(\d{{1,2}})()(?![\d/%])(?!\s*(?:marks?|points?|cups?|of|hours?|pages?)\b)", _numeric),
    (r"\b(?:the\s+)?day after tomorrow\b", lambda t, m: t + dt.timedelta(days=2)),
    (rf"\b{_N} weeks? (?:on|from) (?:next )?{_WD}\b", lambda t, m: _next(t, m[2]) + dt.timedelta(days=7 * (COUNTS.get(m[1]) or int(m[1])))),
    (rf"\b{_WD} week\b(?!\s*\d)", lambda t, m: _next(t, m[1]) + dt.timedelta(days=7)),
    (rf"\b{_WD},? (?:of |in |the )*(?:next|following) week\b", lambda t, m: _next_week(t, m[1])),
    (rf"\bnext week,? (?:on |by )?{_WD}\b", lambda t, m: _next_week(t, m[1])),
    (rf"\b(?:with)?in {_N} (day|week|month)s?\b", _in),
    (rf"\b{_N} (day|week|month)s? from (?:now|today)\b", _in),
    (r"\bend of next month\b", lambda t, m: _month_end(t, 1)),
    (r"\b(?:end of (?:(?:the|this) )?month|month[- ]end)\b", lambda t, m: _month_end(t)),
    (r"\bend of next week\b", lambda t, m: _next_week(t, "friday")),
    (r"\bend of (?:(?:the|this) )?week\b", lambda t, m: t + dt.timedelta(days=(4 - t.weekday()) % 7)),
    (r"\bnext weekend\b", lambda t, m: _next_week(t, "saturday")),
    (r"(?:\b(?:the|this|by|over|on) |^)weekend\b", lambda t, m: t + dt.timedelta(days=0 if t.weekday() == 6 else 5 - t.weekday())),
    (r"\bnext month\b", lambda t, m: _month_end(t) + dt.timedelta(days=1)),
    (r"\bnext week\b", lambda t, m: _next_week(t)),      # next Monday
    (r"\b(?:tomorr?ow|tomm?orr?ow|tmrw?|tmw)\b", lambda t, m: t + dt.timedelta(days=1)),
    (r"\b(?:today|tonight|this (?:morning|afternoon|evening))\b", lambda t, m: t),
    (rf"\b{_WD},? (?:the )?{_ORD}\b", lambda t, m: _the_nth(t, {1: m[2]})),
    (rf"(?:\b(?:the|on|by|due|before|until|till) |^){_ORD}\b(?=\s*(?:$|[,.;:!?)]|(?:at|by|please|before|after)\b))", _the_nth),
    (rf"\bnext {_WD}\b", lambda t, m: _next_week(t, m[1])),
    (rf"\b{_WD}\b", lambda t, m: _next(t, m[1])),
)]
_NOT = re.compile(r"\bnot (?:due )?(?:on |by |for |until )?(?:today|tonight|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b")
_DUE = re.compile(r"\b(?:due|deadline|submit(?:ted)?|hand(?:ed)? in|turn(?:ed)? in|bring|test|quiz|exam|by|before|until|till|for)\b[^.!?\n]*$")


def _find(text, today=None):
    """[(start, end, date)] for every date said in the text, in order."""
    today = today or dt.date.today()
    t = _NOT.sub(lambda m: " " * len(m[0]), re.sub(r"\s", " ", (text or "").lower()))
    found = []
    for rx, make in _RULES:
        for m in list(rx.finditer(t)):
            if d := make(today, m):
                found.append((m.start(), m.end(), d))
            t = t[:m.start()] + "\x00" * len(m[0]) + t[m.end():]
    return sorted(found)


def parse(text, today=None):
    """'YYYY-MM-DD' for a spoken or written date, or None."""
    t = (text or "").lower().strip()
    found = _find(t, today)
    if len(found) > 1:      # "today's homework is due Friday"
        due = re.search(r"\bdue\b", t)
        found = [f for f in found if due and f[1] > due.end()] or [f for f in found if not re.match(r"'?s\b", t[f[1]:])] or found
    return found[0][2].isoformat() if found else None


def clear(text, today=None):
    """(date, sure) when a message names just one date something could be due on, else (None, False). sure: it says
    so ("due Friday", "by the 15th") rather than only mentioning a day."""
    t = (text or "").lower()
    due, every, last = set(), set(), 0
    for start, end, d in _find(t, today):
        every.add(d)
        if _DUE.search(t[max(last, start - 30):start]) or re.match(r"(?:by|due|before|until|till|for) ", t[start:end]):
            due.add(d)
        last = end
    if due:
        return (due.pop().isoformat(), True) if len(due) == 1 else (None, False)
    return (every.pop().isoformat(), False) if len(every) == 1 else (None, False)


def as_date(due):
    if not due:
        return None
    try:
        return dt.date.fromisoformat(str(due)[:10])
    except ValueError:
        return None


def say(due, today=None):
    """'today', 'tomorrow', 'Thursday', 'Thursday 27 Nov', 'overdue since Monday'."""
    d = as_date(due)
    if not d:
        return "no due date"
    today = today or dt.date.today()
    n = (d - today).days
    if n < 0:
        return f"overdue since {d.strftime('%A %d %b').replace(' 0', ' ')}"
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    if n < 7:
        return d.strftime("%A")
    return d.strftime("%A %d %b").replace(" 0", " ")


def due(when, today=None):
    """'due tomorrow', 'overdue since Monday 28 Dec', 'no due date'."""
    s = say(when, today)
    return s if s.startswith(("overdue", "no due")) else f"due {s}"


def priority(task, today=None):
    """Higher is more urgent: importance (1-5) plus how close the deadline is."""
    d = as_date(task.get("due"))
    today = today or dt.date.today()
    if not d:
        urgency = 1
    else:
        n = (d - today).days
        urgency = 7 if n < 0 else 6 if n == 0 else 5 if n == 1 else 4 if n <= 3 else 3 if n <= 7 else 1
    return int(task.get("importance") or 3) * 2 + urgency
