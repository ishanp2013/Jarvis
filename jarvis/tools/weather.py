"""Weather from Open-Meteo: free, no key, no account. "What's the weather?", "will it rain in Dubai tomorrow?"."""
import datetime as dt
import re

import httpx

from . import net
from ..config import settings

_CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
          51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
          61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
          71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers", 82: "violent showers",
          85: "snow showers", 86: "heavy snow showers",
          95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail"}
UA = {"User-Agent": "JarvisAssistant/1.0 (personal desktop assistant)"}


_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
# "on friday", "for this weekend", "tomorrow morning", "in the evening": when, not where. Only at the end or before "in ...".
_WHEN = re.compile(r"\b(?:(?:on|for|over|during|in|at|this|next|the|later) )*(?:(?P<day>today|tomorrow|tonight|weekend|week|" + "|".join(_DAYS) +
                   r")(?: (?:morning|afternoon|evening|night))?|(?:right )?now|(?:morning|afternoon|evening)|outside)(?=$| (?:in|at|for|on|this|next)\b)")
_ASKED = re.compile(
    r"^(?:(?:can|could) you |please )?(?:(?:tell|give|show|check) (?:me )?|what(?:'?s| is| about| will)? |how(?:'?s| is| will)? )?(?:the )?"
    r"(?:(?:today'?s|tomorrow'?s|current) )?(?:weather|forecast|temperature)(?: (?:going to be|gonna be|be))?(?: (?:like|report|forecast|update))?"
    r"(?: (?:in|for|at) (.+?))?(?: please)?$"
    r"|^(?:will|is) it (?:going to |gonna )?(?:rain(?:ing)?|snow(?:ing)?|(?:be )?(?:hot|cold|sunny))(?: (?:in|at) (.+?))?(?: please)?$")
_HERE = {"", "here", "home", "my home", "my house", "my city", "my area", "my town", "around here"}
_SHORT = {"uk": "gb", "great britain": "gb", "england": "gb", "usa": "us", "america": "us", "uae": "ae", "emirates": "ae"}


def _split_day(text):
    """("dubai", "friday") from "dubai on friday". The day is "" for today, tomorrow and now: every answer covers those."""
    day = ""

    def note(m):
        nonlocal day
        if m.group("day") in _DAYS + ("weekend", "week"):
            day = m.group("day")
        return ""

    return " ".join(_WHEN.sub(note, text).split()), day


def asked(text):
    """For a plain weather question: the place named in it ("" = the home city), with the day if it's a later one ("dubai friday").
    None if it isn't one."""
    t = text.lower().replace("\u2019", "'").strip().rstrip(".!?")
    t, day = _split_day(re.sub(r"[, ]+please$", "", t))
    m = _ASKED.match(t)
    if not m:
        return None
    place = (m.group(1) or m.group(2) or "").strip(" ,")
    return f"{'' if place in _HERE else place} {day}".strip()


def _get(url, params):
    with net.reach("The weather service"):
        r = httpx.get(url, params=params, headers=UA, timeout=10)
    d = net.body(r, "The weather service")
    if r.status_code >= 400:
        raise RuntimeError(f"The weather service isn't working properly right now (error {r.status_code}). Try again later.")
    return d


def _hits(name):
    return _get("https://geocoding-api.open-meteo.com/v1/search", {"name": name, "count": 10}).get("results") or []


def _place(name):
    """The place on the map. "London, UK" and "Paris Texas": the part at the end says which one."""
    town, _, rest = (x.strip() for x in name.partition(","))
    hits = _hits(town)
    if not hits and not rest and " " in town:
        town, _, rest = town.rpartition(" ")
        hits = _hits(town)
    if not hits:
        raise RuntimeError(f"I couldn't find a place called {name}.")
    want = [w for x in rest.lower().split(",") if (w := x.strip(" ."))]
    want = [_SHORT.get(w.replace(".", ""), w) for w in want]

    def fits(h):
        known = {str(h.get(k) or "").lower() for k in ("country", "country_code", "admin1", "admin2")}
        return sum(w in known for w in want)

    h = max(hits, key=fits)      # the first (biggest) one when nothing more was said
    return h["latitude"], h["longitude"], ", ".join(x for x in (h["name"], h.get("country")) if x)


def _rain(day, i):
    chance = day["precipitation_probability_max"][i]
    return "" if chance is None else f", {chance}% chance of rain"


def asked_time(text):
    """The place in "what time is it in Tokyo", or None."""
    m = re.match(r"^(?:do you know |tell me |can you tell me )?what(?:'s| is)? (?:the )?(?:current |local )?time(?: is it| it is)?(?: right)?(?: now)? in (.{2,60}?)(?: (?:right )?now)?$",
                 text.lower().strip().rstrip("?.! "))
    return m[1] if m else None


def local_time(place):
    """What the clock says somewhere else."""
    lat, lon, label = _place(place)
    d = _get("https://api.open-meteo.com/v1/forecast", {"latitude": lat, "longitude": lon, "current": "temperature_2m", "timezone": "auto"})
    there = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=d["utc_offset_seconds"])
    return f"It's {there:%H:%M} on {there:%A} in {label}."


def forecast(place=""):
    """Now, today and tomorrow. With a day in it ("friday", "Dubai, weekend"): that day instead."""
    place, wanted = _split_day(re.sub(r"\s*,\s*(?=(?:on |for |this |next )*(?:" + "|".join(_DAYS + ("weekend", "week", "today", "tomorrow")) +
                                      r")\b)", " ", (place or "").strip(), flags=re.I))
    place = place or (settings.get("weather_place") or "").strip()
    if not place:
        return "Which city? You can also set your home city under Settings."
    lat, lon, label = _place(place)
    d = _get("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "timezone": "auto", "forecast_days": 7})
    c, day = d["current"], d["daily"]

    def sky(i):
        return _CODES.get(day["weather_code"][i], "mixed conditions")

    if wanted:
        names = [_DAYS[dt.date.fromisoformat(t).weekday()] for t in day["time"]]
        chosen = {"week": range(len(names)), "weekend": [i for i, n in enumerate(names) if n in ("saturday", "sunday")]}.get(
            wanted, [i for i, n in enumerate(names) if n == wanted])
        return f"In {label}: " + " ".join(f"{names[i].title()}: {sky(i)}, high {day['temperature_2m_max'][i]:.0f}°, "
                                          f"low {day['temperature_2m_min'][i]:.0f}°{_rain(day, i)}." for i in chosen)
    now = _CODES.get(c["weather_code"], "mixed conditions")
    return (f"In {label} it's {c['temperature_2m']:.0f}°C and {now}, feeling like {c['apparent_temperature']:.0f}°C. "
            f"Today: high {day['temperature_2m_max'][0]:.0f}°, low {day['temperature_2m_min'][0]:.0f}°{_rain(day, 0)}. "
            f"Tomorrow: {sky(1)}, up to {day['temperature_2m_max'][1]:.0f}°{_rain(day, 1)}.")
