"""Talks to an Ecovacs Deebot through the community `deebot-client` library.

Jarvis runs on Python 3.11 but that library needs 3.13+, so this file is NOT imported by Jarvis. It is run as a
small separate program by the Python in `.vacuum-venv` (see tools/vacuum.py). Jarvis writes one JSON request to its
standard input and reads one JSON answer from its standard output. The password travels over that pipe, never on the
command line. Each run logs in, does one thing, and exits.

Request:  {"action": ..., "username", "password", "country", "device_id", "device": optional name, "speed", "rooms"}
Answer:   {"ok": true, ...} or {"ok": false, "error": "..."}
"""
import asyncio
import json
import sys

READ_WAIT = 12     # seconds to wait for the robot to report its state
ACTIONS = {"list", "status", "start", "pause", "resume", "stop", "dock", "find", "fan", "rooms", "clean_rooms"}


OK_CODES = (0, 100)     # the robot's "no error" codes


class NotDone(Exception):
    pass


def _name(info):
    return info.get("nick") or info.get("name") or info.get("deviceName") or "vacuum"


async def _run(req):
    import aiohttp
    from deebot_client.api_client import ApiClient
    from deebot_client.authentication import Authenticator, create_rest_config
    from deebot_client.capabilities import DeviceType
    from deebot_client.device import Device
    from deebot_client.models import CleanAction, CleanMode
    from deebot_client.mqtt_client import MqttClient, create_mqtt_config
    from deebot_client.util import md5

    action = req.get("action")
    if action not in ACTIONS:
        return {"ok": False, "error": f"unknown action {action}"}
    for key in ("username", "password", "country", "device_id"):
        if not req.get(key):
            return {"ok": False, "error": f"missing {key}"}

    country = {"UK": "GB"}.get(req["country"].upper(), req["country"].upper())      # in small letters some countries got the wrong server
    async with aiohttp.ClientSession() as session:
        auth = Authenticator(create_rest_config(session, device_id=req["device_id"], alpha_2_country=country),
                             req["username"], md5(req["password"]))
        api = ApiClient(auth)
        mqtt = None
        device = None
        try:
            devices = await api.get_devices()
            if action == "list":
                return {"ok": True, "devices": [_name(i) for i in devices.mqtt],
                        "legacy": [_name(i) for i in devices.xmpp], "unsupported": [_name(i) for i in devices.not_supported]}
            wanted = (req.get("device") or "").lower()
            infos = [i for i in devices.mqtt if not wanted or wanted in _name(i).lower()]
            if not infos:
                other = len(devices.xmpp) + len(devices.not_supported)
                return {"ok": False, "error": "No supported vacuum found on that Ecovacs account" +
                        (f" ({other} device(s) are an older or unsupported type)." if other else ".")}

            mqtt_config = await asyncio.to_thread(create_mqtt_config, device_id=req["device_id"], country=country)
            mqtt = MqttClient(mqtt_config, auth)
            await mqtt.verify_config()
            device = Device(infos[0], auth)
            await device.initialize(mqtt)
            cap = device.capabilities
            if cap.device_type is not DeviceType.VACUUM:
                return {"ok": False, "error": f"{_name(infos[0])} isn't a vacuum."}

            seen = {}
            got = asyncio.Event()
            need = {"status": {"state", "battery"}, "rooms": {"rooms"}, "clean_rooms": {"state", "rooms"}}.get(action, {"state"})
            if not cap.map:
                need = need - {"rooms"}
            if need <= seen.keys():
                got.set()

            def listen(event_class, key, read):
                async def on_event(event):
                    seen[key] = read(event)
                    if need <= seen.keys():
                        got.set()
                device.events.subscribe(event_class, on_event)

            listen(cap.state.event, "state", lambda e: e.state.name.lower())
            listen(cap.battery.event, "battery", lambda e: e.value)
            if cap.fan_speed:
                listen(cap.fan_speed.event, "fan_speed", lambda e: e.speed.name.lower())
            listen(cap.error.event, "error", lambda e: "" if e.code in OK_CODES else e.description or f"error {e.code}")
            if cap.map:
                listen(cap.map.rooms.event, "rooms", lambda e: [{"id": r.id, "name": r.name} for r in e.rooms])
            try:
                await asyncio.wait_for(got.wait(), READ_WAIT)
            except asyncio.TimeoutError:
                pass
            name = _name(infos[0])

            async def tell(command):
                """Send one command. The library gives back an empty answer when the robot didn't take it."""
                if not await device.execute_command(command):
                    raise NotDone(f"{name} didn't do that. It may be offline or busy: check it in the Ecovacs app.")

            def status():
                out = {"name": name, "state": seen.get("state"), "battery": seen.get("battery"),
                       "fan_speed": seen.get("fan_speed"), "error": seen.get("error") or ""}
                return {k: v for k, v in out.items() if v not in (None, "")}

            if action == "status":
                if "state" not in seen:
                    return {"ok": False, "error": f"{name} didn't answer. It may be offline or asleep off its dock."}
                return {"ok": True, **status()}
            if action == "rooms":
                if "rooms" not in seen and "state" not in seen:
                    return {"ok": False, "error": f"{name} didn't answer. It may be offline or asleep off its dock."}
                return {"ok": True, "name": name, "rooms": [r["name"] for r in seen.get("rooms", [])]}

            if action in ("start", "pause", "resume", "stop"):
                act = {"start": CleanAction.START, "pause": CleanAction.PAUSE, "resume": CleanAction.RESUME, "stop": CleanAction.STOP}[action]
                await tell(cap.clean.action.command(act))
            elif action == "dock":
                await tell(cap.charge.execute())
            elif action == "find":
                await tell(cap.play_sound.execute())
            elif action == "fan":
                if not cap.fan_speed:
                    return {"ok": False, "error": f"{name} has no fan speed setting."}
                choices = {t.name.lower(): t for t in cap.fan_speed.types}
                speed = (req.get("speed") or "").lower().replace(" ", "_").replace("+", "_plus")
                if speed not in choices:
                    return {"ok": False, "error": "Fan speed must be one of: " + ", ".join(choices)}
                await tell(cap.fan_speed.set(choices[speed]))
            elif action == "clean_rooms":
                area = cap.clean.action.area if cap.map else None
                rooms = seen.get("rooms") or []
                if not area or not rooms:
                    return {"ok": False, "error": f"{name} hasn't reported any rooms. Save a map and name its rooms in the Ecovacs app first."}
                asked = [r.lower() for r in (req.get("rooms") or [])]
                ids, matched = [], []
                for r in rooms:
                    if any(a == r["name"].lower() or a in r["name"].lower() for a in asked):
                        ids.append(int(r["id"]))
                        matched.append(r["name"])
                if not ids:
                    return {"ok": False, "error": "No room matched. Rooms I know: " + ", ".join(r["name"] for r in rooms)}
                await tell(area(CleanMode.SPOT_AREA, ids, 1))
                return {"ok": True, "name": name, "rooms": matched}
            return {"ok": True, "name": name}
        finally:
            if device is not None:
                await device.teardown()
            if mqtt is not None:
                await mqtt.disconnect()
            await auth.teardown()


def _friendly(exc):
    if isinstance(exc, NotDone):
        return str(exc)
    from deebot_client import exceptions as ex
    if isinstance(exc, ex.InvalidAuthenticationError):
        return "Ecovacs rejected the login. Check the email and password (it must be an Ecovacs account with a password, not a Google or Apple sign-in) and the country."
    if isinstance(exc, ex.AuthenticationError):
        return "Ecovacs wouldn't sign in. If the account asks for device verification, confirm it in the Ecovacs app and try again."
    if isinstance(exc, (ex.ApiTimeoutError, asyncio.TimeoutError)):
        return "Ecovacs took too long to answer. Try again in a moment."
    if isinstance(exc, ex.MqttError):
        return "Couldn't reach the Ecovacs message server."
    return f"{type(exc).__name__}: {exc}"[:300]


def main():
    try:
        req = json.loads(sys.stdin.read() or "{}")
        out = asyncio.run(asyncio.wait_for(_run(req), 60))
    except Exception as e:      # always answer with JSON, never a traceback
        try:
            out = {"ok": False, "error": _friendly(e)}
        except Exception:
            out = {"ok": False, "error": str(e)[:300]}
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
