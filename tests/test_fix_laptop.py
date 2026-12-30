"""Regression tests for the laptop, screen, files, WhatsApp, Claude Code and Builder fixes. Nothing here touches the real screen, keyboard or files."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from jarvis import computer, explain, eyes, point
from jarvis.config import settings
from jarvis.storage import Store
from jarvis.tools import builder, claudecode, files, gamemode, games, layout, screen, system, uia, whatsapp, windows


class SafeCommands(unittest.TestCase):
    def test_hidden_commands_ask(self):                                   # 16
        for c in ("Get-Date\nRename-Item a b", "Get-Date\r\nri x", "Get-Date\u2028ri x", "Get-ChildItem (Move-Item a b -PassThru)",
                  "Get-Process | Where-Object { kill 1234 }", "Get-Date | where { $_.Delete() }", "Get-Item a | where { $_.IsReadOnly = $true }",
                  "echo ([IO.File]::Delete('a'))", "Get-Date | sort.exe /o a.txt", "ipconfig /release", "Get-Date | Out-File x", "Get-Date; ri x",
                  "Get-Date & ri x", "Get-Date | select @{n='x'}", "Get-Process -ComputerName x", "'Get-Date'", "x\\ping.exe a", "Get-Clipboard"):
            self.assertFalse(system.is_safe(c), c)

    def test_secret_places_ask(self):                                     # 17
        for c in ("Get-Content ~\\.ssh\\id_rsa", "type $env:LOCALAPPDATA\\x", "Get-ChildItem env:", "Get-Content .env", "Get-Content \\\\pc\\share\\x",
                  "Get-ChildItem ~ -Recurse | Select-String abc", "Get-Content C:\\Users\\x\\AppData\\y", "Get-Content *.txt", "Get-ItemProperty HKCU:\\x"):
            self.assertFalse(system.is_safe(c), c)

    def test_looking_still_needs_no_card(self):
        for c in ("Get-ChildItem Downloads", "ipconfig /all", "ping -n 4 8.8.8.8", "netstat -an", "Get-Process | Format-Table", "Get-Content \"C:\\My Docs\\a b.txt\" -Tail 5",
                  "Get-ChildItem -Path $env:USERPROFILE\\Downloads -Filter *.pdf | Sort-Object LastWriteTime -Descending | Select-Object -First 3 Name,Length",
                  "Get-Service | Where-Object {$_.Status -eq 'Running'}", "Get-CimInstance Win32_BIOS"):
            self.assertTrue(system.is_safe(c), c)
        self.assertFalse(system.is_safe("ping -t google.com"))            # 18

    def test_a_command_that_never_ends_is_stopped(self):                  # 18
        p = mock.Mock(pid=4242, returncode=None)
        p.communicate.side_effect = [system.subprocess.TimeoutExpired("x", 1), ("some", "")]
        with mock.patch.object(system.subprocess, "Popen", return_value=p) as go, mock.patch.object(system, "kill_tree") as kill:
            out = system.run("x", timeout=1)
        kill.assert_called_once_with(4242)
        self.assertIn("Stopped after 1 seconds", out["errors"])
        self.assertEqual(go.call_args.kwargs["encoding"], "utf-8")        # 154
        self.assertIn("OutputEncoding", go.call_args.args[0][-1])


class Paths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        for name, value in (("check_allowed", lambda p, whole=False: Path(p)), ("resolve", Path)):
            p = mock.patch.object(system, name, value)
            setattr(self, "real_" + name, getattr(system, name))
            p.start()
            self.addCleanup(p.stop)

    def test_unusual_spellings_of_protected_places(self):                 # 26
        for p in ("\\\\?\\C:\\Windows\\x", "\\\\.\\C:\\Windows\\x", "\\\\localhost\\C$\\Windows\\x", "C:\\Windows.\\x", str(system.HOME / ".ssh" / "id_rsa")):
            with self.assertRaises(RuntimeError, msg=p):
                self.real_check_allowed(p)
        with self.assertRaises(RuntimeError):
            self.real_check_allowed(system.HOME, whole=True)

    def test_typed_paths(self):                                           # 146
        desk = system._known_folder("Desktop")
        self.assertEqual(self.real_resolve("/Desktop/x.txt"), desk / "x.txt")
        self.assertEqual(self.real_resolve("C:\\Users\\Nobody99\\OneDrive\\Desktop\\x"), desk / "x")

    def test_moving_and_copying(self):                                    # 143, 144, 145
        (self.dir / "notes.txt").write_text("x")
        system.move(str(self.dir / "notes.txt"), str(self.dir / "Work"))
        self.assertTrue((self.dir / "Work" / "notes.txt").is_file())
        with self.assertRaisesRegex(RuntimeError, "inside itself"):
            system.copy(str(self.dir / "Work"), str(self.dir / "Work" / "sub"))
        system.rename(str(self.dir / "Work" / "notes.txt"), "Notes.txt")
        self.assertEqual(os.listdir(self.dir / "Work"), ["Notes.txt"])

    def test_nothing_is_deleted_for_good(self):                           # 30
        (self.dir / "a.txt").write_text("x")
        with mock.patch.object(system, "_has_bin", return_value=False), self.assertRaisesRegex(RuntimeError, "Recycle Bin"):
            system.recycle(str(self.dir / "a.txt"))
        self.assertTrue((self.dir / "a.txt").exists())


WINDOWS = [(1, "Forgot password - Google Chrome", "chrome", 10), (2, "Kitchen.docx - Word", "winword", 11), (3, "Untitled - Notepad", "notepad", 12),
           (4, "How to use PowerPoint - YouTube - Google Chrome", "chrome", 10)]


class Apps(unittest.TestCase):
    def test_closing_only_what_was_named(self):                           # 21
        with mock.patch.object(windows, "_windows", lambda: WINDOWS):
            for name, want in {"it": [], "word": [2], "powerpoint": [], "youtube": [], "everything": [], "notepad": [3], "password": []}.items():
                self.assertEqual([w[0] for w in windows.close_target(name)], want, name)
            self.assertEqual([w[0] for w in windows.find_windows("youtube")], [4])

    def test_similar_apps_are_not_opened(self):                           # 142
        for name, apps in (("teams", ["Steam"]), ("roblox", ["Dropbox"]), ("", ["Paint"])):
            self.assertIsNone(windows._best(name, apps), name)
        for name, app in (("spotfy", "Spotify"), ("teams", "Microsoft Teams"), ("discrod", "Discord")):
            self.assertEqual(windows._best(name, [app]), app)

    def test_only_the_site_picks_the_account(self):                       # 141
        info = {"Default": {}, "Profile 1": {"hosted_domain": "school.example"}, "Profile 2": {"user_name": "x"}}
        state = Path(tempfile.mkdtemp()) / "Google/Chrome/User Data"
        state.mkdir(parents=True)
        (state / "Local State").write_text(json.dumps({"profile": {"info_cache": info}}))
        with mock.patch.dict("os.environ", {"LOCALAPPDATA": str(state.parents[2])}), mock.patch.object(windows, "browser_path", return_value="C:/x/chrome.exe"):
            self.assertIn("Profile 2", windows.browser_command("https://www.youtube.com/results?search_query=school+of+rock")[1])
            self.assertIn("Profile 1", windows.browser_command("https://classroom.google.com")[1])

    def test_screenshots_go_to_your_pictures(self):                       # 155
        import inspect
        self.assertIn("_known_folder", inspect.getsource(windows.save_screenshot))

    def test_a_risky_button_that_was_not_named(self):                     # 22
        with mock.patch.object(uia, "controls", lambda h: [("Place order", 50000, 1), ("Delete account", 50000, 1), ("Seven", 50000, 1)]), \
                mock.patch.object(uia.win, "find_windows", lambda a: [(1, "Shop", "shop", 5)]), mock.patch.object(uia, "_press", return_value=True) as go:
            self.assertIn("didn't press", uia.press("place", "shop"))
            self.assertIn("didn't press", uia.press("account", "shop"))
            go.assert_not_called()
            self.assertIn("Pressed Seven", uia.press("seven", "shop"))
            self.assertIn("Pressed Place order", uia.press("place order", "shop"))

    def test_layouts(self):                                               # 147
        self.assertEqual(layout.parse("maximise spotify and discord"), [("spotify", "maximise", None), ("discord", "maximise", None)])
        self.assertIsNone(layout.parse("minimise spotify and play music"))
        with mock.patch.object(layout.win, "find_windows", return_value=[]), mock.patch.object(layout.win, "open_app") as go:
            self.assertIn("isn't open", layout.arrange([("discord", "minimise", None)]))
            go.assert_not_called()
        with mock.patch.object(layout.win, "_windows", lambda: WINDOWS), mock.patch.object(layout, "place") as place:
            layout.arrange(layout.parse("minimise all windows"))
            self.assertEqual([c.args[0] for c in place.call_args_list], [1, 2, 3, 4])

    def test_games(self):                                                 # 72, 148, 150
        with mock.patch.object(games, "installed", lambda: [{"name": "Mirror's Edge", "store": "Steam"}]):
            self.assertIsNone(games.find("edge"))
            self.assertIsNotNone(games.find("mirror's edge"))
        for exe in (r"C:\Program Files (x86)\Battle.net\Battle.net.exe", r"C:\Riot Games\Riot Client\RiotClientServices.exe"):
            with mock.patch.object(gamemode, "foreground_exe", lambda: exe), mock.patch.object(games, "installed", lambda: []):
                self.assertFalse(gamemode.detect()[0], exe)
        root = tempfile.mkdtemp()
        apps = Path(root, "steamapps")
        apps.mkdir()
        (apps / "libraryfolders.vdf").write_text('"path" "%s"' % root.replace("\\", "\\\\"))
        (apps / "appmanifest_1.acf").write_text('"appid" "1"\n"name" "Rocket League"\n"installdir" "rl"')
        with mock.patch.object(games, "_steam_root", lambda: root.lower().replace("\\", "/")), mock.patch.object(games, "_epic", lambda: []), \
                mock.patch.dict(games._cache, {"at": 0}):
            self.assertEqual(len(games.installed()), 1)

    def test_files(self):                                                 # 61, 156
        for t in ("where are my keys", "search my email for invoices", "find my phone"):
            self.assertIsNone(files.parse(t), t)
        for t in ("find my biology essay", "find the presentation i was working on yesterday", "where is my history project"):
            self.assertIsNotNone(files.parse(t), t)
        self.assertLessEqual({".docm", ".msix", ".chm", ".iso", ".pif"}, files.RUNNABLE)


def item(n, kind, name, at="50,50"):
    return {"id": n, "kind": kind, "name": name, "value": "", "protected": False, "at": at}


class Screen:
    def __init__(self, items, app=""):
        self.items, self.did, self._app = items, [], app

    def app(self):
        return self._app

    def snapshot(self):
        return "App", self.items, []

    def click(self, n, how="click"):
        self.did.append(("click", n))
        return "Clicked."

    def type_text(self, text, n=None):
        self.did.append(("type", text))
        return "Typed."

    def key(self, keys):
        self.did.append(("key", keys))
        return "Pressed."

    def click_at(self, x, y):
        self.did.append(("click_at", x))
        return "Clicked."


class ScreenControl(unittest.TestCase):
    BOX = item(1, "textbox", "Type a message")

    def go(self, task, items, *steps, app="", **kw):
        b, asked = Screen(items, app), []
        replies = iter([json.dumps({"steps": [s]}) for s in steps] + ['{"action": "done", "summary": "ok"}'])
        with mock.patch.object(computer, "esc_down", return_value=False), mock.patch.object(computer, "forget_esc"):
            computer.run(task, b, lambda s, p: next(replies), confirm=lambda q: asked.append(q) or False, settle=0, **kw)
        return b, asked

    def test_dont_send_means_no_enter(self):                              # 11
        for step in ({"action": "type", "id": 1, "text": "hi", "enter": True}, {"action": "type_here", "text": "hi", "enter": True}):
            b, asked = self.go("type hi to Sam but don't send it", [self.BOX], step)
            self.assertEqual((b.did, asked), ([("type", "hi")], []))
        b, asked = self.go("type hi to Sam but don't send it", [self.BOX], {"action": "type", "id": 1, "text": "hi"}, {"action": "key", "keys": "Return"})
        self.assertEqual((b.did, asked), ([("type", "hi")], []))
        b, asked = self.go("type hi to Sam, ask me before you send it", [self.BOX], {"action": "type", "id": 1, "text": "hi", "enter": True})
        self.assertEqual((b.did, len(asked)), ([], 1))

    def test_searching_and_asked_for_messages_need_no_question(self):
        b, asked = self.go("find Sam", [self.BOX, item(2, "textbox", "Search")], {"action": "type", "id": 2, "text": "Sam", "enter": True}, app="telegram")
        self.assertEqual((b.did[-1], asked), (("key", "enter"), []))
        b, asked = self.go("send hi to Sam", [self.BOX], {"action": "type", "id": 1, "text": "hi", "enter": True}, may_send=True)
        self.assertEqual((b.did[-1], asked), (("key", "enter"), []))

    def test_new_lines(self):                                             # 12
        b, _ = self.go("fill in the form: 1 Road\nCity", [item(1, "textbox", "Street")], {"action": "type", "id": 1, "text": "1 Road\nCity"})
        self.assertEqual(b.did, [("type", "1 Road, City")])
        b, _ = self.go("send a and b", [self.BOX], {"action": "type", "id": 1, "text": "a\nb"}, may_send=True)
        self.assertTrue(b.soft)

    def test_clicking_a_spot_asks_too(self):                              # 23
        b, asked = self.go("look at shoes", [item(1, "button", "Buy now")], {"action": "click_at", "x": 500, "y": 500})
        self.assertEqual((b.did, len(asked)), ([], 1))
        b, asked = self.go("look at shoes", [item(1, "button", "Buy now")], {"action": "click_at", "x": 100, "y": 100})
        self.assertEqual((len(b.did), asked), (1, []))

    def test_what_asks(self):                                             # 24, 25
        ask = lambda name, kind="button", **kw: bool(computer._needs_confirm({"action": "click", "id": 1}, [item(1, kind, name)], "x", **kw))
        for name in ("Turn in", "Hand in", "Check out", "Yes", "Don\u2019t save", "Subscribe", "Donate", "Call", "Share", "Leave group", "Log off"):
            self.assertTrue(ask(name), name)
        for name, kind in (("Yes", "radio"), ("Call of Duty", "link"), ("Files", "button"), ("I will send it to you tomorrow", "text")):
            self.assertFalse(ask(name, kind), name)
        for name in ("Send money", "Submit order"):
            self.assertTrue(ask(name, may_send=True), name)
        self.assertFalse(ask("Send", may_send=True))
        self.assertTrue(computer.key_is_risky("control+w"))
        self.assertTrue(computer.key_is_risky("ctrl+d", "explorer"))
        self.assertFalse(computer.key_is_risky("ctrl+d", "chrome"))

    def test_a_tap_of_esc_counts(self):                                   # 152
        with mock.patch.object(computer.ctypes, "windll") as dll:
            key = dll.user32.GetAsyncKeyState
            key.return_value = 0
            computer.forget_esc()
            self.assertFalse(computer.esc_down())
            key.return_value = 1
            self.assertTrue(computer.esc_down())
            self.assertFalse(computer.esc_down())                         # the same tap isn't used twice
            key.return_value = 0x8000
            self.assertTrue(computer.esc_down())

    def test_file_explorer_can_be_worked_in(self):                        # 140
        for cls, ok in (("CabinetWClass", True), ("Shell_TrayWnd", False)):
            with mock.patch.object(computer, "locked", return_value=False), mock.patch("win32gui.GetClassName", return_value=cls), \
                    mock.patch.object(computer.win, "find_windows", return_value=[(5, "Downloads", "explorer", 9)]):
                self.assertEqual(computer.target_window("file explorer")[0], 5 if ok else None)

    def test_opening_another_app_moves_the_task_there(self):              # 157
        w = computer.WinBackend.__new__(computer.WinBackend)
        w.hwnd = w._main = 1
        with mock.patch.object(computer.win, "open_app"), mock.patch.object(computer.win, "find_windows", return_value=[(7, "New", "new", 3)]), \
                mock.patch.object(computer.time, "sleep"), mock.patch("win32process.GetWindowThreadProcessId", return_value=(0, 3)), mock.patch.object(w, "focus"):
            w.open_app("new")
        self.assertEqual((w.hwnd, w._main), (7, 7))

    def test_pictures_stay_readable(self):                                # 139, 158
        self.assertEqual(screen.shrink(np.zeros((1200, 1920, 3), np.uint8), 1600 / 1920).shape, (1000, 1600, 3))
        helper = mock.Mock()
        helper.stdout.readline.return_value = b"1000,500,100,20,Word\t\x1e\r\n"
        with mock.patch.object(eyes, "_helper", return_value=helper):
            text, l, t, r, b = eyes.read(np.zeros((2160, 3840), np.uint8))[0]
        self.assertEqual((text, l, t), ("Word", 1536, 768))
        self.assertEqual(helper.stdin.write.call_args.args[0][:4], (2500).to_bytes(4, "little"))


class Pointing(unittest.TestCase):
    def test_the_label_is_on_screen_and_off_the_button(self):             # 151
        for target in ((1800, 1150, 1910, 1190), (0, 0, 20, 20), (900, 0, 1000, 1200), (5, 500, 30, 530)):
            (x, y, w, h), ring, box = point.layout(target, (400, 80), (0, 0, 1920, 1200))
            self.assertTrue(x >= 0 and y >= 0 and x + w <= 1920 and y + h <= 1200, target)
            self.assertFalse(box[0] < ring[2] and ring[0] < box[2] and box[1] < ring[3] and ring[1] < box[3], target)

    def test_a_ring_has_to_fit_the_words(self):                           # 52
        self.assertTrue(explain.fits("Click File", "File"))
        self.assertFalse(explain.fits("Click the Insert tab", "Send"))

    def test_odd_cards(self):                                             # 164
        plan = explain.plan("x", complete=lambda s, p: '{"title": "T", "steps": [{"say": "a", "items": []}, "odd"]}')
        self.assertEqual(len(plan["steps"]), 1)
        sent = []
        window = mock.Mock(send=sent.append)
        with mock.patch.object(explain.time, "sleep"):
            explain.present([{"say": "a", "items": ["b"]}], window, lambda s: None, lambda: False, mock.Mock(side_effect=[False, True, True]))
        self.assertEqual(sent[1]["kind"], "points")


class WhatsApp(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(settings._data, {"whatsapp_enabled": True, "whatsapp_contacts": {
            "Dean": "971500000001", "Alia": "971500000002", "Sam Lee": "971500000003", "Mum": "971500000004"}})
        p.start()
        self.addCleanup(p.stop)

    def test_a_similar_name_never_sends(self):                            # 1
        with mock.patch.object(whatsapp, "open_with_message") as opened:
            for name, meant in (("Dan", "Dean"), ("Ali", "Alia")):
                for do in (whatsapp.send_to, whatsapp.draft_to):
                    self.assertIn(f"Did you mean {meant}?", do(name, "hi"))
            opened.assert_not_called()
        self.assertEqual(whatsapp.find_contact("dean")[0], "Dean")
        self.assertEqual(whatsapp.find_contact("sam")[0], "Sam Lee")
        settings._data["whatsapp_contacts"]["Sam Kay"] = "971500000005"
        self.assertEqual(whatsapp.find_contact("sam"), (None, None))
        self.assertIn("Which one", whatsapp.send_to("sam", "hi"))

    def test_sent_is_only_said_when_it_was(self):                         # 13
        for seen, said in ((["hi", ""], "Sent to Dean"), (["hi"] * 20, "still in the box"), ([None], "couldn't check")):
            with mock.patch.object(whatsapp, "open_with_message"), mock.patch.object(whatsapp, "_whatsapp_in_front", return_value=True), \
                    mock.patch.object(whatsapp.time, "sleep"), mock.patch("win32api.keybd_event"), mock.patch.object(whatsapp, "_box_text", side_effect=seen):
                self.assertIn(said, whatsapp.send_to("Dean", "hi"))

    def test_short_replies_are_replies(self):                             # 112
        mine = [("me", "You:"), ("t", "When?"), ("t", "9:00 PM"), ("status", "Read")]
        for tokens, text in (([("t", "7:30")], "7:30"), ([("t", "Friday")], "Friday"), ([], ""), ([("t", "0:12")], "")):
            msgs = whatsapp.parse_messages(mine + tokens + [("t", "9:05 PM")])
            self.assertEqual((len(msgs), msgs[-1]["text"], msgs[-1]["time"]), (2, text, "9:05 PM"))

    def test_the_right_chat_is_opened(self):                              # 113
        pick = lambda name, *chats: (whatsapp.match_chat([{"chat": c} for c in chats], name) or {}).get("chat")
        self.assertEqual(pick("ann", "Planning committee", "Ann Lee"), "Ann Lee")
        self.assertIsNone(pick("ann", "Planning committee"))
        self.assertEqual(pick("sam", "Samantha", "Sam K"), "Sam K")

    def test_ways_of_saying_it(self):                                     # 114
        for said, want in {
            "send a whatsapp to sam saying hi": ("sam", "hi"), "whatsapp sam: are you coming?": ("sam", "are you coming?"),
            "tell sam on whatsapp that i'm late": ("sam", "i'm late"), "tell sam to call me on whatsapp": ("sam", "call me"),
            "text my mum on whatsapp hello": ("mum", "hello"), "text sam on whatsapp saying whats up": ("sam", "whats up"),
            "send i want to go to the park to sam on whatsapp": ("sam", "i want to go to the park"), "on whatsapp tell mum i'm late": ("mum", "i'm late"),
            "tell me on whatsapp": None, "send hi to sam on whatsapp but don't send it": None, "message sam on whatsapp and open chrome": None,
        }.items():
            self.assertEqual(whatsapp.parse(said), want, said)
        self.assertEqual(whatsapp.parse_read("did i get a whatsapp message from sam"), ("reply", "sam"))

    def test_window_errors_are_plain_words(self):                         # 115
        import comtypes
        with mock.patch.object(whatsapp, "_with_window", side_effect=comtypes.COMError(-2147467261, "Invalid pointer", (None,) * 5)):
            self.assertIn("Ask me again", whatsapp.chat_reply_status("Sam"))

    def test_numbers_need_a_country_code(self):
        with self.assertRaises(ValueError):
            whatsapp.save_contact("X", "050 123 4567")


class Building(unittest.TestCase):
    def test_what_is_a_website(self):                                     # 67
        for t in ("make me a simple to-do web page", "make a presentation about website design", "create a task to finish the website"):
            self.assertFalse(claudecode.wants_build(t), t)
        for t in ("make me a to-do web app", "build a coffee shop website"):
            self.assertTrue(claudecode.wants_build(t), t)

    def site(self, step="details"):
        s = claudecode.Sites(mock.Mock(pending={}))
        s.setup = {"step": step, "brief": "build a site", "context": "", "model": "opus", "at": time.time()}
        return s

    def test_requirements_are_kept(self):                                 # 77
        for t in ("don't use red, call it Bean There", "No popups, dark theme", "it must not have any ads", "Search bar and gallery"):
            s = self.site()
            self.assertIn("On it", s.reply(t), t)
            self.assertIn(f"Must have: {t}", s.brain.jobs.submit.call_args.args[2])
        for t in ("cancel", "don't build it", "never mind"):
            self.assertIn("won't build", self.site().reply(t), t)
        s = self.site()
        s.reply("you choose")
        self.assertNotIn("Must have", s.brain.jobs.submit.call_args.args[2])

    def test_other_requests_are_not_swallowed(self):                      # 76
        self.assertIsNone(self.site().reply("restart my laptop"))
        s = self.site()
        for t, answer in (("restart my laptop", None), ("what time is it?", None), ("cancel", None), ("green", "green"), ("don't include prices", "don't include prices")):
            s.waiting = {"event": threading.Event(), "answer": ""}
            self.assertEqual(s.reply(t) is None, answer is None, t)
            self.assertEqual(s.waiting["answer"], answer or "")
        s.brain.pending = {"1": {}}
        self.assertIsNone(s.reply("yes"))

    def test_the_whole_command_is_shown(self):                            # 27
        self.assertIn("HIDDEN", claudecode.describe("Bash", {"command": "echo " + "x" * 3000 + "; HIDDEN"}))

    def test_stop_ends_the_real_program_too(self):                        # 161
        import psutil
        import sys
        child = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); open(r'%s','w').write(str(p.pid)); time.sleep(60)"
        note = Path(tempfile.mkdtemp()) / "pid"
        ok, said = claudecode.run(tempfile.mkdtemp(), "x", "haiku", None, None, should_stop=lambda: note.exists() and bool(note.read_text()),
                                  command=[sys.executable, "-c", child % note])
        self.assertEqual((ok, said), (False, "Stopped."))
        time.sleep(0.3)
        self.assertFalse(psutil.pid_exists(int(note.read_text())))

    def test_other_themes_are_not_his(self):                              # 66
        for t in ("change windows to dark theme", "change the discord theme", "give me your code"):
            self.assertIsNone(builder.wants_change(t), t)
        self.assertIsNotNone(builder.wants_change("add a spotify button to your dashboard"))

    def test_a_job_cut_off_by_closing_is_ended(self):                     # 159
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        work = Path(tempfile.mkdtemp())
        job = store.add_job("builder", "x", {"dir": str(work / "1"), "request": "x"})
        store.update_job(job, state="running")
        time.sleep(0.02)
        b = builder.Builder(store, None, None, None, work)
        new = store.add_job("builder", "y", {"dir": str(work / "2"), "request": "y"})
        with mock.patch.object(b, "_cleanup") as clean:
            b.restore()
        self.assertEqual((store.job(job)["state"], store.job(new)["state"]), ("failed", "queued"))
        clean.assert_called_once()


if __name__ == "__main__":
    unittest.main()
