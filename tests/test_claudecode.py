import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from jarvis import brain
from jarvis.storage import Store
from jarvis.tools import claudecode, windows

# A stand-in for Claude Code: asks a question, then wants to run a command, then finishes and says what it was told.
FAKE = r'''
import json, sys
def read(): return json.loads(sys.stdin.readline())
def out(o): print(json.dumps(o), flush=True)
read()
out({"type": "control_request", "request_id": "1", "request": {"subtype": "can_use_tool", "tool_name": "AskUserQuestion",
     "input": {"questions": [{"question": "Which colour?", "options": [{"label": "Green"}]}]}}})
a = read()["response"]["response"]["updatedInput"]["answers"]["Which colour?"]
out({"type": "control_request", "request_id": "2", "request": {"subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "npm install"}}})
b = read()["response"]["response"]["behavior"]
out({"type": "result", "subtype": "success", "result": a + " " + b})
'''


class Building(unittest.TestCase):
    def test_what_counts_as_a_build(self):
        for text in ("just open a new chat in claude code and build it. tell me when ur done", "build a website for a coffee shop",
                     "can you use claude code to make a game"):
            self.assertTrue(claudecode.wants_build(text), text)
        for text in ("how do I build a website", "ask claude code to change your UI", "make me a powerpoint", "open youtube"):
            self.assertFalse(claudecode.wants_build(text), text)
        self.assertTrue(claudecode.wants_show("open the website in a new tab in chrome"))
        self.assertFalse(claudecode.wants_show("open the website youtube.com"))

    def test_it_asks_first_and_then_starts(self):
        b = brain.Brain(Store(Path(tempfile.mkdtemp()) / "t.db"), lambda *a, **k: None, lambda *a: None, lambda: None)
        with mock.patch.object(claudecode, "not_ready", return_value=""), mock.patch.object(b.jobs, "submit") as go, \
                mock.patch.object(b.jobs, "status", return_value=[]), mock.patch.object(b, "_private_cloud", return_value=False):
            self.assertIn("model", b.sites.start("build a coffee shop website"))
            self.assertIn("Anything it must have", b.sites.reply("opus"))
            go.assert_not_called()
            self.assertIn("On it", b.sites.reply("it needs a menu page"))
        self.assertEqual(go.call_args.kwargs, {"model": "opus"})
        self.assertIn("Must have: it needs a menu page", go.call_args.args[2])
        self.assertIsNone(b.sites.reply("hello"))

    def test_claude_codes_questions_and_permissions_reach_you(self):
        asked, allowed = [], []
        ok, said = claudecode.run(tempfile.mkdtemp(), "x", "haiku", allow=lambda w: allowed.append(w) or False,
                                  ask=lambda q, c: asked.append((q, c)) or "green", command=[sys.executable, "-c", FAKE])
        self.assertEqual((ok, said), (True, "green deny"))
        self.assertEqual(asked, [("Which colour?", ["Green"])])
        self.assertEqual(allowed, ["run this command: npm install"])

    def test_stop_ends_a_build(self):
        began = time.time()
        ok, said = claudecode.run(tempfile.mkdtemp(), "x", "haiku", None, None, should_stop=lambda: time.time() - began > 1,
                                  command=[sys.executable, "-c", "import time; time.sleep(60)"])
        self.assertEqual((ok, said), (False, "Stopped."))
        self.assertLess(time.time() - began, 20)


class Chrome(unittest.TestCase):
    def test_the_right_account_opens(self):
        state = Path(tempfile.mkdtemp()) / "Google/Chrome/User Data"
        state.mkdir(parents=True)
        (state / "Local State").write_text(json.dumps({"profile": {"info_cache": {
            "Profile 1": {"hosted_domain": "school.example"}, "Default": {"hosted_domain": "NO_HOSTED_DOMAIN"}}}}))
        with mock.patch.dict("os.environ", {"LOCALAPPDATA": str(state.parents[2])}), \
                mock.patch.object(windows, "browser_path", return_value="C:/x/chrome.exe"):
            self.assertEqual(windows.browser_command("https://youtube.com")[1], "--profile-directory=Default")
            self.assertEqual(windows.browser_command("https://classroom.google.com")[1], "--profile-directory=Profile 1")
            self.assertEqual(windows.browser_command(about="check my school email")[1], "--profile-directory=Profile 1")
