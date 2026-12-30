"""Are you out, or at the laptop? While you're out, Jarvis rings your phone when something comes up.
These patterns notice it in what you say, without any AI."""
import re

_PLACES = (r"(?:the )?(?:school|mall|shops?|store|market|park|gym|class|tuition|mosque|church|temple|restaurant|cinema|movies|"
           r"beach|office|work(?! (?:on|with|out|through|together|hard|at|it|from)\b)|airport|practice|training|(?:my )?(?:friend|cousin|uncle|aunt|grand(?:ma|pa))(?:'?s)?(?: house| place)?)\b")
_I = r"\b(?:i am|i'm|im|i'll be|we are|we're)\s+(?:(?:just|now|also|about to|gonna|going to)\s+)*"
_LEAVING = re.compile(
    _I + r"(?:(?:going|heading|stepping|popping)\s+(?:out\b(?! of)|outside\b|to " + _PLACES + r")"
         r"|off to " + _PLACES + r"|leaving(?:\s+(?:now|home|the house)\b|\s*(?:[.,!]|$))|out\b(?! of)(?=\s*(?:[.,!]|$| for| now| today| till| until)))"
    r"|\b(?:i(?:'ve| have)? (?:got|have) to|i gotta|i need to)\s+(?:head out\b|go out(?:side)?\b|leave(?:\s+now\b|\s*(?:[.,!]|$))|go to " + _PLACES + r")"
    r"|^(?:ok(?:ay)? |bye,? )?(?:going|heading) (?:out\b(?! of)|to " + _PLACES + r")", re.I)
_BACK = re.compile(r"^(?:hey |hi |hello )?(?:i am|i'm|im) (?:back|home)\b(?! (?:to|from) )|^(?:i am|i'm|im) (?:in front of|at) (?:the|my) laptop\b", re.I)
_ON = re.compile(r"^(?:turn on|switch on|enable|start) (?:the )?(?:i'?m out|away) mode$|^(?:i'?m out|away) mode on$", re.I)
_OFF = re.compile(r"^(?:turn off|switch off|disable|stop) (?:the )?(?:i'?m out|away) mode$|^(?:i'?m out|away) mode off$", re.I)


def _clean(text):
    return text.replace("\u2019", "'").strip().rstrip(".!")


def switch(text):
    """True / False for "turn on/off away mode"; None for anything else."""
    t = _clean(text)
    return True if _ON.match(t) else False if _OFF.match(t) else None


def leaving(text):
    """Did they say they're going out? (Jarvis then asks before switching anything on.)"""
    t = _clean(text)
    return bool(_LEAVING.search(t)) and not re.match(r"(?:should|can|could|do|did|what|when|why|how|if)\b", t, re.I)


def back(text):
    return bool(_BACK.match(_clean(text)))


def only_leaving(text):
    """Nothing else was asked, so the question about the phone is the whole answer."""
    return len(text.split()) <= 9 and not re.search(r"\b(?:remind|open|play|tell|send|can you|could you|please|what|check|add)\b|\?", text, re.I)
