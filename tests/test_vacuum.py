"""Robot vacuum (Ecovacs): the Jarvis side of it. The real helper needs an Ecovacs account, so these tests run a stub helper."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis import app as app_mod
from jarvis.brain import TOOLS
from jarvis.config import SECRET_KEYS, settings
from jarvis.tools import vacuum

STUB = '''
import json, sys
req = json.loads(sys.stdin.read())
open(sys.argv[1] if len(sys.argv) > 1 else "nothing", "a").close()
a = req["action"]
if req["password"] != "pw":
    print(json.dumps({"ok": False, "error": "Ecovacs rejected the login."}))
elif a == "list":
    print(json.dumps({"ok": True, "devices": ["Kitchen Bot"]}))
elif a == "status":
    print(json.dumps({"ok": True, "name": "Kitchen Bot", "state": "docked", "battery": 87, "fan_speed": "max_plus"}))
elif a == "rooms":
    print(json.dumps({"ok": True, "rooms": ["kitchen", "hall"]}))
elif a == "clean_rooms":
    print(json.dumps({"ok": True, "rooms": req["rooms"]}))
elif a == "fan":
    print(json.dumps({"ok": True}))
elif a == "boom":
    print("not json at all")
else:
    print(json.dumps({"ok": True, "name": "Kitchen Bot", "echo": a}))
'''


class VacuumTests(unittest.TestCase):
    def setUp(self):
        self.stub = Path(tempfile.mkdtemp()) / "stub.py"
        self.stub.write_text(STUB)
        values = {"ecovacs_enabled": True, "ecovacs_user": "me@example.com", "ecovacs_country": "ae", "ecovacs_device_id": "ABCD1234",
                  "ecovacs_python": sys.executable}
        self.values = values
        for p in (mock.patch.object(vacuum, "HELPER", self.stub),
                  mock.patch.object(vacuum, "get_secret", lambda k: "pw"),
                  mock.patch.object(settings, "get", lambda k, d=None: values.get(k, settings._data.get(k, d)))):
            p.start()
            self.addCleanup(p.stop)

    def test_status_is_read_aloud_in_plain_words(self):
        self.assertEqual(vacuum.status(), "Kitchen Bot is docked and charging, battery 87%, suction max plus.")

    def test_commands_and_their_replies(self):
        self.assertEqual(vacuum.control("start"), "Started cleaning.")
        self.assertEqual(vacuum.control("Return"), "Sending it back to its dock.")      # aliases and capitals
        self.assertEqual(vacuum.control("find"), "It should be beeping now.")
        self.assertEqual(vacuum.control("fan", speed="quiet"), "Suction set to quiet.")
        self.assertEqual(vacuum.control("rooms"), "Rooms on the map: kitchen, hall.")
        self.assertEqual(vacuum.control("clean_rooms", rooms="kitchen and hall"), "Cleaning kitchen, hall.")

    def test_bad_requests_are_refused_before_calling_anything(self):
        for args in (dict(action="fan", speed="turbo"), dict(action="clean_rooms"), dict(action="explode")):
            with self.assertRaises(RuntimeError):
                vacuum.control(**args)

    def test_the_password_goes_over_the_pipe_not_the_command_line(self):
        with mock.patch.object(vacuum.subprocess, "run", wraps=vacuum.subprocess.run) as run:
            vacuum.call("status")
        argv = run.call_args.args[0]
        self.assertNotIn("pw", argv)
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["password"], "pw")
        self.assertEqual(argv[1], "-I")                                                  # isolated mode, no stray user site-packages

    def test_helper_errors_become_readable_messages(self):
        with mock.patch.object(vacuum, "get_secret", lambda k: "wrong"), self.assertRaises(RuntimeError) as e:
            vacuum.whoami()
        self.assertIn("rejected the login", str(e.exception))
        with self.assertRaises(RuntimeError) as e:
            vacuum.call("boom")
        self.assertIn("no usable answer", str(e.exception))
        self.assertEqual(vacuum.whoami(), "Kitchen Bot")

    def test_not_connected_and_not_installed(self):
        self.values["ecovacs_enabled"] = False
        with self.assertRaises(RuntimeError) as e:
            vacuum.status()
        self.assertIn("isn't connected", str(e.exception))
        self.values.update(ecovacs_enabled=True, ecovacs_python=str(self.stub.parent / "nope.exe"))
        with self.assertRaises(RuntimeError) as e:
            vacuum.status()
        self.assertIn("helper isn't installed", str(e.exception))

    def test_a_device_id_is_made_once_and_kept(self):
        self.values["ecovacs_device_id"] = ""
        updates = []
        with mock.patch.object(settings, "update", lambda d: updates.append(d)):
            first = vacuum._device_id()
        self.assertEqual(len(first), 8)
        self.assertEqual(updates, [{"ecovacs_device_id": first}])


class WiringTests(unittest.TestCase):
    def test_tools_have_one_owner_and_starting_asks_first(self):
        from jarvis import team
        for n in ("vacuum_status", "vacuum_start", "vacuum_control"):
            self.assertIn(n, TOOLS)
            self.assertEqual(team.owner_of(n), "operator")
        self.assertEqual(TOOLS["vacuum_start"]["approval"], "voice")
        self.assertIsNone(TOOLS["vacuum_control"]["approval"])             # pausing or sending it home needs no approval
        self.assertIn("ecovacs_password", SECRET_KEYS)

    def test_connecting_checks_the_login_and_puts_things_back_when_it_fails(self):
        stored = {"ecovacs_password": "old"}
        saved = {"ecovacs_user": "before@example.com", "ecovacs_country": "us", "ecovacs_enabled": False}
        api = app_mod.Api.__new__(app_mod.Api)
        api._j = mock.Mock()
        with mock.patch.object(app_mod.config, "get_secret", lambda k: stored.get(k, "")), \
                mock.patch.object(app_mod.config, "set_secret", lambda k, v: stored.__setitem__(k, v)), \
                mock.patch.object(settings, "get", lambda k, d=None: saved.get(k, d)), \
                mock.patch.object(settings, "update", lambda d: saved.update(d)):
            with mock.patch.object(app_mod.vacuum, "whoami", side_effect=RuntimeError("Ecovacs rejected the login.")):
                r = api.vacuum_connect("me@example.com", "newpw", "ae")
            self.assertEqual((r["ok"], "rejected" in r["error"]), (False, True))
            self.assertEqual(stored["ecovacs_password"], "old")                       # the old password is back
            self.assertEqual((saved["ecovacs_user"], saved["ecovacs_enabled"]), ("before@example.com", False))
            with mock.patch.object(app_mod.vacuum, "whoami", return_value="Kitchen Bot"):
                r = api.vacuum_connect("me@example.com", "newpw", "AE")
            self.assertEqual(r, {"ok": True, "who": "Kitchen Bot"})
            self.assertEqual((stored["ecovacs_password"], saved["ecovacs_country"], saved["ecovacs_enabled"]), ("newpw", "ae", True))
            self.assertFalse(api.vacuum_connect("", "x")["ok"])
            self.assertFalse(api.vacuum_connect("me@example.com", "x", "usa")["ok"])


@unittest.skipUnless(vacuum.installed(), "the vacuum helper environment isn't installed here")
class RealHelperTests(unittest.TestCase):
    """The real helper, without any account: it must refuse bad input with JSON, never a traceback."""

    def run_helper(self, text):
        import subprocess
        p = subprocess.run([str(vacuum._python()), "-I", str(vacuum.HELPER)], input=text, capture_output=True, text=True, timeout=60)
        return json.loads(p.stdout)

    def test_bad_input_gets_a_json_error(self):
        self.assertFalse(self.run_helper("not json")["ok"])
        self.assertIn("unknown action", self.run_helper(json.dumps({"action": "explode", "username": "a", "password": "b", "country": "ae", "device_id": "x"}))["error"])
        self.assertIn("missing username", self.run_helper(json.dumps({"action": "list"}))["error"])


if __name__ == "__main__":
    unittest.main()
