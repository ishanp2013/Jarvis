"""Ecovacs Deebot vacuum, through the community `deebot-client` library (reverse-engineered, not an official Ecovacs API).

That library needs Python 3.13+, newer than the one Jarvis runs on, so each request is handed to a small helper
program (tools/ecovacs_helper.py) run by the Python in `.vacuum-venv`. The account email is a setting, the password
is kept in the Windows credential store, and the password is passed to the helper over a pipe, never on a command line.

Advice: use a second Ecovacs account that the robot has been shared to, so Jarvis never logs your phone app out."""
import json
import random
import string
import subprocess
import sys
from pathlib import Path

from ..config import get_secret, settings

ROOT = Path(__file__).resolve().parents[2]
HELPER = Path(__file__).with_name("ecovacs_helper.py")
FAN_SPEEDS = ("quiet", "normal", "max", "max plus")


def _python():
    custom = (settings.get("ecovacs_python") or "").strip().strip('"')
    if custom:
        return Path(custom)
    return ROOT / ".vacuum-venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def installed():
    return _python().exists()


def connected():
    return bool(settings.get("ecovacs_enabled") and settings.get("ecovacs_user") and get_secret("ecovacs_password"))


def _device_id():
    did = settings.get("ecovacs_device_id")
    if not did:
        did = "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(8))
        settings.update({"ecovacs_device_id": did})
    return did


def call(action, timeout=75, **extra):
    """Run one helper request and return its answer, or raise RuntimeError with a message fit to show the user."""
    if not installed():
        raise RuntimeError("The vacuum helper isn't installed on this PC (the .vacuum-venv folder with Python 3.13 and deebot-client is missing).")
    if not connected():
        raise RuntimeError("Your vacuum isn't connected. Add your Ecovacs login under Connections.")
    req = {"action": action, "username": settings.get("ecovacs_user"), "password": get_secret("ecovacs_password"),
           "country": settings.get("ecovacs_country") or "ae", "device_id": _device_id(), **{k: v for k, v in extra.items() if v}}
    try:
        p = subprocess.run([str(_python()), "-I", str(HELPER)], input=json.dumps(req), capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError("The vacuum took too long to answer.")
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError("The vacuum helper gave no usable answer." + (f" ({p.stderr.strip()[-120:]})" if p.stderr.strip() else ""))
    if not out.get("ok"):
        raise RuntimeError(out.get("error") or "The vacuum command failed.")
    return out


def whoami():
    """Used by the Connect button: log in and name the robots on the account."""
    out = call("list")
    names = out.get("devices") or []
    if not names:
        raise RuntimeError("Logged in, but this Ecovacs account has no supported vacuum." +
                           (" It has older or unsupported devices only." if out.get("legacy") or out.get("unsupported") else
                            " Share the robot to this account from the Ecovacs app first."))
    return ", ".join(names)


_STATE = {"idle": "idle", "cleaning": "cleaning", "returning": "heading back to its dock", "docked": "docked and charging",
          "error": "stuck on an error", "paused": "paused"}


def status():
    s = call("status")
    bits = [f"{s.get('name', 'Your vacuum')} is {_STATE.get(s.get('state'), s.get('state', 'in an unknown state'))}"]
    if s.get("battery") is not None:
        bits.append(f"battery {s['battery']}%")
    if s.get("fan_speed"):
        bits.append(f"suction {s['fan_speed'].replace('_', ' ')}")
    if s.get("error"):
        bits.append(f"problem: {s['error']}")
    return ", ".join(bits) + "."


def control(action, speed=None, rooms=None):
    action = (action or "").lower().strip()
    aliases = {"clean": "start", "go": "start", "resume": "resume", "return": "dock", "home": "dock", "charge": "dock",
               "locate": "find", "beep": "find", "halt": "stop", "continue": "resume"}
    action = aliases.get(action, action)
    if action == "fan":
        if (speed or "").lower() not in FAN_SPEEDS:
            raise RuntimeError("Suction can be: " + ", ".join(FAN_SPEEDS) + ".")
        out = call("fan", speed=speed)
        return f"Suction set to {speed.lower()}."
    if action == "rooms":
        r = call("rooms").get("rooms") or []
        return ("Rooms on the map: " + ", ".join(r) + ".") if r else "The robot hasn't reported any rooms. Name them on its map in the Ecovacs app."
    if action == "clean_rooms":
        names = [x.strip() for x in (rooms if isinstance(rooms, list) else str(rooms or "").replace(" and ", ",").split(",")) if x and x.strip()]
        if not names:
            raise RuntimeError("Which rooms should it clean?")
        out = call("clean_rooms", rooms=names)
        return f"Cleaning {', '.join(out.get('rooms') or names)}."
    done = {"start": "Started cleaning.", "pause": "Paused.", "resume": "Carrying on cleaning.", "stop": "Stopped.",
            "dock": "Sending it back to its dock.", "find": "It should be beeping now."}
    if action not in done:
        raise RuntimeError("I can start, pause, resume, stop, send it home, find it, set suction or clean named rooms.")
    call(action)
    return done[action]
