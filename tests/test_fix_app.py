"""The app, web server, settings, storage, phone link and pages: one test for each bug fixed there."""
import base64
import http.client
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from email.utils import formatdate
from pathlib import Path
from unittest import mock

from jarvis import app, config, phonelink, storage, web
from jarvis.config import DEFAULTS, settings
from jarvis.storage import Store, redact

ROOT = Path(app.__file__).resolve().parent.parent


def page(name):
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


class Ears:
    """Stands in for the listener: no microphone is opened."""

    def __init__(self, on=True):
        self.stream, self.mode, self.wake = on or None, "idle", None

    def start(self):
        self.stream = True

    def stop(self):
        self.stream, self.mode = None, "idle"

    def ptt_begin(self):
        self.mode = "listening"
        return True

    def ptt_end(self):
        self.mode = "idle"

    def listen_now(self, window=6.0):
        self.mode = "listening"

    def cancel_listen(self):
        self.mode = "idle"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for p in (mock.patch.multiple(config, SETTINGS_FILE=self.tmp / "settings.json", LAST_GOOD=self.tmp / "good.json"),
                  mock.patch.dict(settings._data)):
            p.start()
            self.addCleanup(p.stop)

    def jarvis(self, **values):
        settings._data.update(values)
        j = app.Jarvis.__new__(app.Jarvis)
        j.store, j.listener, j.events = Store(self.tmp / "a.db"), Ears(), []
        self.addCleanup(j.store._db.close)
        j.emit = lambda kind, data=None: j.events.append((kind, data))
        j.game_mode, j._game_auto, j._game_off_checks = False, False, 0
        j._game_name, j._game_left = "", ("", [])
        j._mic_lock, j._mic_paused = threading.Lock(), False
        j.brain = mock.Mock(pending={}, wants_reply=True)
        j.focus, j.speaker, j.dc_assistant = mock.Mock(active=False), mock.Mock(), mock.Mock()
        j.agent = mock.Mock(task_list=lambda: [])
        j.overlay = j.window = j.phone = None
        j.port, j.voice_turn, j.state = 1, True, "idle"
        return j


class SettingsTests(Base):
    def test_a_broken_file_is_kept_and_the_last_good_settings_are_used(self):
        config.SETTINGS_FILE.write_text('{"user_name": "Sam"}', encoding="utf-8")
        config.Settings()
        config.SETTINGS_FILE.write_text('{"user_name": "Alex",}', encoding="utf-8")
        with self.assertLogs("config", "ERROR"):
            s = config.Settings()
        self.assertEqual(s["user_name"], "Sam")
        self.assertIn("couldn't read your settings", s.problem)
        s.update({"port": 9000})
        copies = list(self.tmp.glob("settings.broken-*.json"))
        self.assertEqual([c.read_text() for c in copies], ['{"user_name": "Alex",}'])

    def test_a_file_that_cannot_be_copied_is_never_overwritten(self):
        config.SETTINGS_FILE.write_text("[broken", encoding="utf-8")
        with mock.patch.object(config.Settings, "_keep_copy", return_value=False), self.assertLogs("config", "ERROR"):
            s = config.Settings()
            s.update({"port": 9000})
        self.assertEqual(config.SETTINGS_FILE.read_text(), "[broken")
        self.assertEqual(s["port"], 9000)

    def test_notepads_bom_is_fine(self):
        config.SETTINGS_FILE.write_bytes(b"\xef\xbb\xbf" + b'{"user_name": "Sam"}')
        s = config.Settings()
        self.assertEqual((s["user_name"], s.problem), ("Sam", ""))

    def test_edits_made_by_hand_while_running_are_kept(self):
        s = config.Settings()
        s.update({"user_name": "Sam", "port": 9000})
        data = json.loads(config.SETTINGS_FILE.read_text())
        data.update(ollama_think=True, focus_passkey="mine")
        config.SETTINGS_FILE.write_text(json.dumps(data))
        os.utime(config.SETTINGS_FILE, (1, 1))
        s.update({"port": 9001})
        self.assertEqual((s["ollama_think"], s["port"], s["user_name"]), (True, 9001, "Sam"))
        self.assertEqual(s["focus_passkey"], "")              # not a way around strict focus mode

    def test_an_emptied_number_box_never_replaces_a_number(self):
        for bad in (None, "", "abc", float("nan")):
            settings.update({"follow_up_seconds": bad})
            self.assertEqual(settings["follow_up_seconds"], 6)
        settings.update({"follow_up_seconds": 0, "llm_backups": None})
        self.assertEqual(settings["follow_up_seconds"], 0)

    def test_keys_that_were_dropped_are_now_saved(self):
        for key in ("focus_toasts_off", "focus_app_toasts_off", "agent_builder_on", "phone_device"):
            self.assertIn(key, DEFAULTS)
        with mock.patch.object(app.Api, "team"):
            app.Api(self.jarvis()).set_agent("builder", False)
        self.assertFalse(app.team.AGENTS["builder"].enabled)


class MaskingTests(Base):
    def test_ordinary_words_are_left_alone(self):
        for text in ("The Secret Garden", "token economy essay", "the password is wrong", "Password reset for your account",
                     "the secret is out", "bearer of bad news", "Secret: a love story", "task-management-something-long2"):
            self.assertEqual(redact(text), text)

    def test_real_secrets_are_masked(self):
        for secret, text in (("hunter2", "my password is hunter2"), ("hunter2", "password: hunter2"), ("abc", '{"token": "abc"}'),
                             ("qwerty", "my api key is qwerty"), ("abc123", "my token abc123")):
            self.assertNotIn(secret, redact(text))
        for key in ("sk-proj-abcd1234efgh5678ijkl", "ghp_" + "a1" * 18, "github_pat_" + "a1" * 20, "xoxb-123456-abcdefghij",
                    "123456789:" + "AAx" * 12, "gsk_" + "a1" * 20, "ntn_" + "a1" * 20):
            self.assertNotIn(key, redact(f"it is {key} ok"))

    def test_errors_in_the_log_are_masked_too(self):
        try:
            raise ValueError("password=hunter2")
        except ValueError as e:
            import sys
            r = logging.LogRecord("x", logging.ERROR, "f", 1, "failed: %s %s", (e, {"token": "hunter2"}), sys.exc_info())
        self.assertNotIn("hunter2", storage.RedactingFormatter("%(message)s").format(r))


class TaskTests(Base):
    def test_an_edited_classroom_post_does_not_bring_a_finished_task_back(self):
        s = self.jarvis().store
        t = s.add_task("Essay", due="2027-01-05", source="classroom", source_ref="classroom:7@2026-12-01")
        self.assertIsNone(s.add_task("Essay", due="2027-01-09", source="classroom", source_ref="classroom:7@2026-12-02"))
        self.assertEqual(s.task(t)["due"], "2027-01-09")      # still open: the new date counts
        s.update_task(t, status="done")
        self.assertIsNone(s.add_task("Essay", due="2027-01-10", source="classroom", source_ref="classroom:7@2026-12-03"))
        self.assertTrue(s.add_task("Essay 2", source="classroom", source_ref="classroom:77@2026-12-03"))

    def test_an_impossible_date_is_explained(self):
        a = app.Api(self.jarvis())
        for bad in ("31 feb", "2026-02-31", "before lunch"):
            r = a.add_task("x", bad)
            self.assertFalse(r["ok"])
            self.assertIn(bad, r["error"])
        self.assertTrue(a.add_task("x", "tomorrow")["ok"])
        self.assertTrue(a.add_task("x", "")["ok"])


class AppTests(Base):
    def test_game_mode_stays_off_until_that_game_closes(self):
        j, running = self.jarvis(game_mode_auto=True), [True]
        with mock.patch.object(app.gamemode, "detect", return_value=(True, "Game")) as detect, \
                mock.patch.object(app, "_processes", return_value=[mock.Mock(is_running=lambda: running[0])]):
            j._check_game()
            self.assertTrue(j.game_mode)
            j.set_game_mode(False)
            detect.return_value = (False, "")
            j._check_game()
            detect.return_value = (True, "Game")
            j._check_game()
            self.assertFalse(j.game_mode)
            detect.return_value = (True, "Other")
            j._check_game()
            self.assertTrue(j.game_mode)
            detect.return_value = (True, "Game")
            j.set_game_mode(False)
            running[0] = False                                 # closed, and opened again later
            j._check_game()
            self.assertTrue(j.game_mode)

    def test_listening_again_is_only_said_when_it_is_true(self):
        j = self.jarvis(mic_enabled=True)
        j.set_game_mode(True)
        self.assertIn("Listening again", j.set_game_mode(False))
        j.set_game_mode(True)
        settings._data["mic_enabled"] = False
        self.assertEqual(j.set_game_mode(False), "Game mode off.")
        self.assertIsNone(j.listener.stream)

    def test_press_and_talk_opens_the_mic_only_while_talking(self):
        j = self.jarvis(mic_enabled=True, input_mode="push_to_talk")
        j.sync_mic()
        self.assertIsNone(j.listener.stream)
        self.assertTrue(j.mic_ready())
        with mock.patch.object(j, "_follow_mouse"):
            j._ptt_down()
        self.assertTrue(j.listener.stream)
        j._ptt_up()
        for _ in range(100):
            if not j.listener.stream:
                break
            time.sleep(0.02)
        self.assertIsNone(j.listener.stream)
        app.Api(j).save_settings({"input_mode": "wake_word"})
        self.assertTrue(j.listener.stream)
        settings._data.update(input_mode="push_to_talk", mic_enabled=False)
        j.sync_mic()
        self.assertEqual(app.Api(j).push_to_talk(), "Microphone is off.")

    def test_between_two_presses_the_mic_does_not_look_switched_off(self):
        j = self.jarvis(mic_enabled=True, input_mode="push_to_talk")
        j.listener.stream = None
        j._from_listener("mic", {"on": False})
        self.assertEqual(j.events[-1], ("mic", {"on": True}))
        settings._data["mic_enabled"] = False
        j._from_listener("mic", {"on": False})
        self.assertEqual(j.events[-1], ("mic", {"on": False}))

    def test_the_talk_key_works_without_the_wake_word(self):
        j = self.jarvis(mic_enabled=True, tts_provider="windows", overlay_enabled=False, discord_assistant_enabled=False,
                        discord_assistant_auto=False)
        j.listener, j.ready, j.stt = None, {"wake": False, "stt": False}, mock.Mock()
        j.worker = mock.Mock()
        with mock.patch.object(app.speech, "WakeWord", side_effect=RuntimeError("no model")), \
                mock.patch.object(app, "Listener", side_effect=lambda wake, *a: setattr(ears, "wake", wake) or ears), \
                mock.patch.object(app.hotkey, "HoldToTalk") as key, mock.patch.object(app.power, "KeepAwake"), \
                mock.patch.object(app.phonelink, "start", return_value=None), mock.patch.object(app.threading, "Thread"):
            ears = Ears(False)
            with self.assertLogs("app", "ERROR"):
                j.boot()
        self.assertIs(j.listener, ears)
        self.assertEqual(ears.wake.score(None), 0.0)
        ears.wake.reset()
        self.assertTrue(ears.stream)
        key.assert_called_once()
        self.assertFalse(j.ready["wake"])

    def test_a_failed_startup_briefing_does_not_end_the_welcome_back(self):
        class Done(BaseException):
            pass
        j = self.jarvis(briefing_enabled=True, last_briefing=0, briefing_away_min=30)
        said, idle = [], iter([1, 3600, 1])

        def brief(reason, speak=True):
            said.append(reason)
            if reason == "startup":
                raise RuntimeError("database is busy")
            raise Done
        j.give_briefing = brief
        with mock.patch.object(app.time, "sleep"), mock.patch.object(app, "_idle_seconds", lambda: next(idle)), \
                self.assertLogs("app", "ERROR"), self.assertRaises(Done):
            j._watch_presence()
        self.assertEqual(said, ["startup", "returned"])

    def test_an_orb_that_closed_is_started_again(self):
        class Orb(subprocess.Popen):
            ended = None

            def __init__(self, *a, **k):
                started.append(self)

            def __del__(self):
                pass

            def poll(self):
                return self.ended
        started, j = [], self.jarvis()
        with mock.patch.object(app.subprocess, "Popen", Orb), mock.patch.object(app, "_overlay_corner", return_value=(0, 0)):
            j.show_overlay(True)
            j.show_overlay(True)
            self.assertEqual(len(started), 1)
            started[0].ended = 0
            self.assertFalse(j.overlay_on())
            j.show_overlay(True)
        self.assertEqual(len(started), 2)
        self.assertTrue(j.overlay_on())

    def test_switching_the_discord_assistant_by_hand_wins_over_focus_mode(self):
        j = self.jarvis(discord_assistant_auto=True, discord_assistant_enabled=True)
        a = app.Api(j)
        a.dc_assistant_status = lambda: None
        a.dc_assistant_toggle(False)
        a.dc_assistant_toggle(True)
        j._focus_finished()
        self.assertTrue(settings["discord_assistant_enabled"])

    def test_two_windows_post_a_notice_once(self):
        j = self.jarvis()
        a = app.Api(j)
        for text in ("A", "B", "A", "B"):
            self.assertTrue(a.note(text))
        self.assertEqual([m["text"] for m in j.store.recent_messages(10)], ["A", "B"])

    def test_refusing_to_close_in_strict_focus_mode_is_reported(self):
        j = self.jarvis()
        j.focus = mock.Mock(active=True, session={"strict": True})
        r = app.Api(j).restart_jarvis()
        self.assertFalse(r["ok"])
        self.assertIn("Strict focus", r["text"])

    def test_an_expired_sign_in_is_shown(self):
        j = self.jarvis()
        j.awake = None
        with mock.patch.multiple(app.google, connected=lambda a="personal": True, expired=lambda a="personal": a == "school"), \
                mock.patch.multiple(app.microsoft, connected=lambda: False, expired=lambda: True), \
                mock.patch.object(app.phonelink, "status", return_value={}), mock.patch.object(app.phone, "cli", return_value=None), \
                mock.patch.object(app.config, "get_secret", return_value=""), mock.patch.object(app.games, "installed", return_value=[]), \
                mock.patch.object(app.vacuum, "connected", return_value=False), mock.patch.object(app.outlook_classic, "available", return_value=False), \
                mock.patch.object(app.github, "connected", return_value=False), mock.patch.object(app.discord, "connected", return_value=False):
            got = app.Api(j).integrations()
        self.assertEqual([got[k]["expired"] for k in ("microsoft", "google", "classroom")], [True, False, True])
        self.assertEqual(page("app.js").count("? EXPIRED :"), 3)

    def test_his_own_launcher_is_not_one_of_the_others(self):
        def proc(pid, line):
            p = mock.Mock(pid=pid, info={"pid": pid, "name": "pythonw.exe", "cmdline": line})
            p.cmdline.return_value = line
            return p
        run = ["-m", "jarvis", "--service"]
        parent, me, window = proc(1, ["venv"] + run), proc(os.getpid(), ["real"] + run), proc(3, ["x", "-m", "jarvis"])
        me.parent.return_value = parent
        with mock.patch.object(app.psutil, "process_iter", return_value=[parent, me, window]), \
                mock.patch.object(app.psutil, "Process", return_value=me):
            self.assertEqual(app._jarvis_procs(), [(window, "dashboard")])
            parent.cmdline.return_value = ["x", "-m", "jarvis"]       # started straight from the dashboard: that is another one
            self.assertEqual([p for p, _ in app._jarvis_procs()], [parent, window])

    def test_a_change_anywhere_in_the_code_is_noticed(self):
        deep = self.tmp / "jarvis" / "agent" / "builders"
        deep.mkdir(parents=True)
        (self.tmp / "ui").mkdir()
        (deep / "x.py").write_text("")
        with mock.patch.object(app, "ROOT", self.tmp):
            self.assertGreater(app._newest_source_time(), time.time() - 60)
            os.utime(deep / "x.py", (1, 1))                    # unpacked from a ZIP with an old date
            self.assertGreater(app._newest_source_time(), time.time() - 60)


class WebTests(Base):
    def setUp(self):
        super().setUp()

        class Api:
            def ping(self):
                return {"ok": True}

            def send_text(self, text, source="text"):
                return [text, source]

            def not_task(self, task_id):
                return []
        settings._data["remote_host"] = "lap.example.ts.net"
        self.store, self.hub, self.pairing = Store(self.tmp / "w.db"), web.Hub(), web.Pairing()
        self.addCleanup(self.store._db.close)
        self.server = web.Server(("127.0.0.1", 0), None)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = web.make_handler(Api(), (ROOT / "ui").resolve(), self.port, self.hub, self.store, self.pairing)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.local = {"Host": f"127.0.0.1:{self.port}", "X-Jarvis-Token": web.TOKEN}
        self.far = {"Host": "lap.example.ts.net", "X-Forwarded-For": "100.1.1.1"}

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body, headers or self.local)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data, r

    def test_a_refusal_always_arrives(self):
        big = b'["' + b"x" * 300000 + b'"]'
        for _ in range(8):
            self.assertEqual(self.ask("POST", "/api/nope", big)[0], 404)
            self.assertEqual(self.ask("POST", "/api/ping", big, self.far)[0], 403)
            self.assertEqual(self.ask("POST", "/api/ping", big, {"Host": "evil.example"})[0], 403)

    def test_broken_requests_get_an_answer(self):
        self.assertEqual(self.ask("POST", "/api/ping", b"[]", {**self.local, "X-Jarvis-Token": "\xe9"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/ping", b"{not json")[0], 400)
        self.assertEqual(self.ask("POST", "/api/ping", b'{"a": 1}')[0], 400)
        self.assertEqual(self.ask("POST", "/api/ping", b"", {**self.local, "Content-Length": "x"})[0], 400)
        with mock.patch.object(web.time, "sleep"):
            self.pairing.start()
            for body in (json.dumps({"code": "\u00e9"}).encode(), b"[1]"):
                self.assertEqual(self.ask("POST", "/pair", body)[0], 403)

    def test_a_pairing_code_stops_after_a_few_wrong_guesses(self):
        code = self.pairing.start()
        for _ in range(web.GUESSES - 1):
            self.assertFalse(self.pairing.consume("nope"))
        self.assertTrue(self.pairing.consume(code))
        code = self.pairing.start()
        for _ in range(web.GUESSES):
            self.pairing.consume("nope")
        self.assertFalse(self.pairing.consume(code))

    def test_other_sites_cannot_frame_the_dashboard(self):
        r = self.ask("GET", "/")[2]
        self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", r.getheader("Content-Security-Policy"))

    def test_a_removed_phone_hears_nothing_more(self):
        self.store.add_device("Phone", "key")
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.sendall(b"GET /events HTTP/1.1\r\nHost: lap.example.ts.net\r\nCookie: jarvis_device=key\r\n\r\n")
        while not self.hub.clients:
            time.sleep(0.01)
        self.hub.publish("message", {"text": "first"})
        got = b""
        while b"first" not in got:
            got += s.recv(4096)
        self.store.remove_device(self.store.devices()[0]["id"])
        self.hub.publish("message", {"text": "private"})
        rest = b""
        while part := s.recv(4096):
            rest += part
        self.assertNotIn(b"private", rest)

    def test_the_phone_may_say_not_a_task(self):
        self.store.add_device("Phone", "key")
        self.assertEqual(self.ask("POST", "/api/not_task", b"[1]", {**self.far, "Cookie": "jarvis_device=key"})[0], 200)
        self.assertIn("accept_task", web.PHONE_METHODS)

    def test_only_one_program_can_use_the_port(self):
        with self.assertRaises(OSError), self.assertLogs("web", "ERROR"):
            web._listen(("127.0.0.1", self.port), None, tries=1)


class PhoneTests(Base):
    def setUp(self):
        super().setUp()
        self.key = os.urandom(32)
        self.link = phonelink.PhoneLink(mock.Mock(), {"db": "https://example.invalid", "key": base64.b64encode(self.key).decode()})

    def test_a_laptop_clock_that_is_off_does_not_matter(self):
        real = time.time() + 300                               # this laptop is five minutes slow
        said = lambda age: {"m": phonelink.seal(self.key, {"text": "hi", "ts": (real - age) * 1000}, "up")}
        self.assertFalse(self.link.accept("a", said(0)))
        self.link._set_clock(mock.Mock(headers={"date": formatdate(real, usegmt=True)}))
        self.assertTrue(self.link.accept("b", said(0)))
        self.assertFalse(self.link.accept("b", said(0)))        # replayed
        self.assertFalse(self.link.accept("c", said(600)))      # stale
        self.link._set_clock(mock.Mock(headers={}))
        self.assertTrue(self.link.accept("d", said(0)))

    def test_one_failed_answer_does_not_end_the_call_for_good(self):
        done, sent = threading.Event(), []
        self.link.send = sent.append
        self.link.answer = mock.Mock()
        self.link.answer.side_effect = lambda text: done.set() if text == "b" else (_ for _ in ()).throw(RuntimeError("oops"))
        self.link.inbox.put("a")
        self.link.inbox.put("b")
        with self.assertLogs("phonelink", "ERROR"):
            threading.Thread(target=self.link._answer_loop, daemon=True).start()
            self.assertTrue(done.wait(5))
        self.link.stopped.set()
        self.assertIn("went wrong", sent[0]["text"])


class PageTests(unittest.TestCase):
    """The pages were also driven in a real browser; these catch the fixes being taken out again."""

    def test_the_dashboard(self):
        js = page("app.js")
        self.assertIn("window.onJarvisReconnect", js)
        self.assertIn("onJarvisReconnect", page("web-bridge.js"))
        self.assertNotIn("v = parseFloat(v)", js)
        self.assertEqual(js.count("loadFocus(true)"), 1)       # only when the tab is opened
        self.assertNotIn("never opens chats", page("index.html"))
        self.assertRegex(page("app.css"), r"\.tasks li \{[^}]*flex-wrap: wrap")
        self.assertIn("screenX", page("overlay.js"))

    def test_the_phone_page(self):
        js = page("mobile.js")
        for needle in ("pointercancel", "!d.note", '"not_task"', '"accept_task"', "catchUp"):
            self.assertIn(needle, js)
        self.assertEqual(len(re.findall(r"setTimeout\(check", js)), 1)
        self.assertNotIn("opera", page("mobile.html").lower())

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_saved_phone_page_opens_while_jarvis_is_closed(self):
        run = """const fs=require('fs'),h={};
        globalThis.self={addEventListener:(k,f)=>h[k]=f};globalThis.caches={match:async()=>'saved',open:async()=>({put(){}})};
        globalThis.fetch=async()=>({status:502,ok:false});eval(fs.readFileSync(process.argv[1],'utf8'));
        h.fetch({request:{method:'GET',url:'https://x/m'},respondWith:p=>p.then(r=>console.log(r))});"""
        out = subprocess.run(["node", "-e", run, str(ROOT / "ui" / "sw.js")], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "saved", out.stderr)

    def test_the_android_app_survives_turning_the_phone(self):
        manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
        for name in (".CallActivity", ".TalkActivity"):
            block = manifest[manifest.index(f'android:name="{name}"'):].split("/>")[0]
            self.assertIn("orientation|screenSize", block)

    def test_the_bat_files(self):
        self.assertIn("discover -s tests", (ROOT / "run_tests.bat").read_text())
        self.assertIn("isn't installed yet", (ROOT / "Jarvis-Web.bat").read_text())
        self.assertIn("python3.11", (ROOT / "setup.bat").read_text())


if __name__ == "__main__":
    unittest.main()
