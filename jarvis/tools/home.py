"""Smart home through Home Assistant's official REST API (your own Home Assistant server).

Needs the server address (e.g. http://homeassistant.local:8123) and a long-lived access token
(Home Assistant -> your profile -> Security -> Long-lived access tokens). Only lights, switches, fans,
covers, climate, media players, scenes and scripts are controlled; locks and alarms are left out."""
import re

import httpx

from . import net
from ..config import get_secret, settings

DOMAINS = ("light", "switch", "fan", "cover", "climate", "media_player", "scene", "script", "input_boolean")


def connected():
    return bool(settings.get("home_enabled") and settings.get("home_url") and get_secret("home_token"))


def _req(method, path, **kw):
    url, token = settings.get("home_url", "").rstrip("/"), get_secret("home_token")
    if not url or not token:
        raise RuntimeError("Home Assistant isn't connected. Add its address and a token under Connections.")
    if "://" not in url:
        url = "http://" + url
    with net.reach("Home Assistant"):
        r = httpx.request(method, url + "/api" + path, headers={"Authorization": f"Bearer {token}"}, timeout=15, **kw)
    if r.status_code == 401:
        raise RuntimeError("Home Assistant doesn't accept your token any more. Make a new one and paste it under Connections, Smart home.")
    if r.status_code >= 400:
        raise RuntimeError(f"Home Assistant couldn't do that (error {r.status_code}).")
    return net.body(r, "Home Assistant") if r.content else {}


def whoami():
    _req("GET", "/")
    cfg = _req("GET", "/config")
    return cfg.get("location_name") or "Home Assistant"


def devices():
    out = []
    for s in _req("GET", "/states"):
        domain = s["entity_id"].split(".")[0]
        if domain in DOMAINS:
            out.append({"entity": s["entity_id"], "name": s["attributes"].get("friendly_name", s["entity_id"]),
                        "state": s["state"]})
    return out


def _norm(s):
    return " ".join(w for w in re.sub(r"[^\w ]", "", s.casefold().replace("_", " ")).split() if w != "the")


def _one(word):
    """"lights" and "light" are the same word here."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _domain(d):
    return d["entity"].split(".")[0]


def _words(d):
    """The words a device answers to: its name, plus "light" or "fan" when that's what it is."""
    return {_one(w) for w in _norm(d["name"]).split()} | ({_domain(d)} & {"light", "fan"})


def _locked(d):
    """A lock or an alarm that Home Assistant shows as an ordinary switch, cover or script."""
    words = {_one(w) for w in _norm(d["name"] + " " + d["entity"].split(".")[-1]).split()}
    return _domain(d) in ("switch", "cover", "script", "scene", "input_boolean") and bool(
        words & {"lock", "unlock", "doorlock", "deadbolt", "alarm", "siren"})


def _matches(name):
    """The devices meant by a name: one, or several for "the bedroom lights". ([], the possible ones) when it isn't clear."""
    want, devs = _norm(name), devices()
    for d in devs:
        if _norm(d["name"]) == want or d["entity"] == name:
            return [d], []
    said = [w for w in want.split() if w not in ("my", "all", "of")]
    words = {_one(w) for w in said}
    hits = [d for d in devs if words and words <= _words(d)]
    # "bedroom light" matches "Bedroom Ceiling Light" when it's the only device with all those words
    if len(hits) < 2:
        return hits, []
    kind = _one(said[-1])
    if kind != said[-1] and kind in ("light", "fan"):      # "lights": every one of them
        if many := [d for d in hits if _domain(d) == kind]:
            return many, []
    return [], hits


def find(name):
    hits = _matches(name)[0]
    return hits[0] if hits else None


def _number(value, what):
    m = re.search(r"-?\d+(?:\.\d+)?", str(value if value is not None else ""))
    if not m:
        raise RuntimeError(f"What {what} should I set it to?")
    return float(m.group())


_VERBS = {"turn_on": "on", "turn_off": "off", "toggle": "toggled", "open_cover": "opening", "close_cover": "closing", "stop_cover": "stopped"}


def _service(d, action, value):
    """(service, extra data, how to say it) for one device."""
    domain, name = _domain(d), d["name"]
    on, off = action in ("on", "turn on", "open", "start", "run", "activate"), action in ("off", "turn off", "close", "stop")
    if domain == "scene":
        if not on:
            raise RuntimeError(f"{name} is a scene, so I can only switch it on. Tell me which devices to turn off instead.")
        return "turn_on", {}, ""
    if domain == "script":
        return ("turn_off", {}, "stopped") if off else ("turn_on", {}, "") if on else ("toggle", {}, "toggled")
    if domain == "cover" and action == "stop":
        service = "stop_cover"
    elif on:
        service = "open_cover" if domain == "cover" else "turn_on"
    elif off:
        service = "close_cover" if domain == "cover" else "turn_off"
    elif action == "toggle":
        service = "toggle"
    elif action in ("brightness", "dim", "temperature", "set temperature", "set") and domain == "climate":
        degrees = _number(value, "temperature")
        return "set_temperature", {"temperature": degrees}, f"set to {degrees:g} degrees"
    elif action in ("brightness", "dim", "set") and domain == "light":
        pct = max(0, min(100, round(_number(50 if value is None else value, "brightness"))))
        return ("turn_on", {"brightness_pct": pct}, f"at {pct}%") if pct else ("turn_off", {}, "off")
    elif action in ("brightness", "set") and domain in ("fan", "cover"):
        pct = max(0, min(100, round(_number(value, "percentage"))))
        return (("set_percentage", {"percentage": pct}) if domain == "fan" else ("set_cover_position", {"position": pct})) + (f"at {pct}%",)
    else:
        raise RuntimeError(f"I can't {'dim' if action == 'brightness' else action} the {name}.")
    return service, {}, _VERBS[service]


def control(name, action, value=None):
    hits, maybe = _matches(name)
    if maybe:
        raise RuntimeError(f"More than one device fits {name}. {net.did_you_mean([d['name'] for d in maybe[:4]])}")
    if not hits:
        raise RuntimeError(f"I couldn't find a device called {name} in Home Assistant.")
    if any(_locked(d) for d in hits):
        raise RuntimeError(f"Locks and alarms are off limits for me, so I left the {hits[0]['name']} alone.")
    service, data, verb = _service(hits[0], action.lower().strip(), value)
    ids = [d["entity"] for d in hits]
    _req("POST", f"/services/{_domain(hits[0])}/{service}", json={"entity_id": ids if len(ids) > 1 else ids[0], **data})
    names = ", ".join(d["name"] for d in hits)
    return f"{names} {verb}." if verb else f"Running {names}."
