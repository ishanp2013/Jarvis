"""Background tasks (parallel research, one-at-a-time screen jobs), Places search and the screen-control loop. Nothing here touches the
real screen, the network or an AI model."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from jarvis import ai, background, computer
from jarvis.brain import Brain, CONFIRMED, TOOLS
from jarvis.config import settings
from jarvis.storage import Store
from jarvis.tools import places

EXAMPLE = ("Open Chrome and play the game 2048 fast. At the same time, check for good restaurants near me with at least 4 stars and read "
           "the reviews. Also research and tell me the major news in the world right now.")


class SplitTests(unittest.TestCase):
    def test_a_request_with_several_asks_is_noticed(self):
        self.assertTrue(background.looks_multitask(EXAMPLE))
        self.assertFalse(background.looks_multitask("what's the weather"))
        self.assertFalse(background.looks_multitask("open chrome and search for cat videos please"))

    def test_the_models_tasks_are_tidied(self):
        raw = json.dumps({"tasks": [{"kind": "research", "title": "Restaurants", "request": "good restaurants, 4 stars"},
                                    {"kind": "weird", "title": "x", "request": "do a thing"}, {"kind": "screen", "request": ""}]})
        tasks = background.parse_tasks(raw)
        self.assertEqual([t["kind"] for t in tasks], ["research", "other"])        # unknown kinds become 'other'; empty requests are dropped
        self.assertEqual(background.parse_tasks("not json"), [])
        self.assertEqual(background.split("x", mock.Mock(side_effect=RuntimeError("down"))), [])


class JobsTests(unittest.TestCase):
    def test_research_runs_side_by_side(self):
        barrier = threading.Barrier(2, timeout=5)               # both jobs must be running at once for this to pass
        def research(job):
            barrier.wait()
            return f"answer {job['title']}", []
        done = []
        jobs = background.Jobs(research, lambda j, s: (True, ""), done.append)
        jobs.submit("research", "A", "a")
        jobs.submit("research", "B", "b")
        jobs.wait(10)
        self.assertEqual(sorted(j["result"] for j in done), ["answer A", "answer B"])
        self.assertTrue(all(j["state"] == "done" for j in done))

    def test_screen_tasks_take_turns(self):
        inside, overlap = [0], []
        def screen(job, stop):
            inside[0] += 1
            overlap.append(inside[0])
            time.sleep(0.1)
            inside[0] -= 1
            return True, "ok"
        jobs = background.Jobs(lambda j: ("", []), screen, lambda j: None)
        for i in range(3):
            jobs.submit("screen", f"s{i}", "x")
        jobs.wait(10)
        self.assertEqual(max(overlap), 1)

    def test_stopping_and_failures(self):
        gate = threading.Event()
        def screen(job, stop):
            gate.wait(5)
            return False, "Stopped." if stop() else "nope"
        done = []
        jobs = background.Jobs(lambda j: (_ for _ in ()).throw(RuntimeError("boom")), screen, done.append)
        a = jobs.submit("screen", "first", "x")
        b = jobs.submit("screen", "second", "y")                  # still waiting its turn
        r = jobs.submit("research", "broken", "z")
        time.sleep(0.2)
        self.assertEqual(jobs.stop("screen"), 2)
        gate.set()
        jobs.wait(10)
        self.assertEqual((a["state"], b["state"]), ("stopped", "stopped"))
        self.assertEqual(r["state"], "failed")
        self.assertEqual(len(done), 3)
        self.assertEqual(jobs.active(), [])


def make_brain():
    store = Store(Path(tempfile.mkdtemp()) / "t.db")
    events, spoken = [], []
    b = Brain(store, lambda k, d=None: events.append((k, d)), spoken.append, lambda: None)
    return b, events, spoken


class BrainTests(unittest.TestCase):
    def tearDown(self):
        mock.patch.stopall()

    def test_one_request_starts_the_background_jobs_and_keeps_the_rest(self):
        b, events, spoken = make_brain()
        tasks = json.dumps({"tasks": [
            {"kind": "screen", "title": "Play 2048", "request": "play 2048 in chrome", "app": "chrome"},
            {"kind": "research", "title": "Restaurants", "request": "restaurants near me, 4 stars or more, read reviews"},
            {"kind": "research", "title": "World news", "request": "major world news now"},
            {"kind": "other", "title": "Email", "request": "email mum that I'm late"}]})
        b.jobs = mock.Mock()
        mock.patch.object(ai, "complete", return_value=tasks).start()
        note, rest = b._multitask(EXAMPLE)
        self.assertEqual(b.jobs.submit.call_count, 3)
        self.assertEqual([c.args[0] for c in b.jobs.submit.call_args_list], ["screen", "research", "research"])
        self.assertIn("3 things", note)
        self.assertEqual(rest, "email mum that I'm late")

    def test_one_job_is_not_a_multitask(self):
        b, _, _ = make_brain()
        mock.patch.object(ai, "complete", return_value=json.dumps({"tasks": [{"kind": "research", "title": "n", "request": "news"}]})).start()
        self.assertIsNone(b._multitask(EXAMPLE))

    def test_stop_and_status_commands(self):
        b, _, _ = make_brain()
        self.assertIsNone(b._jobs_command("stop"))                  # nothing running: 'stop' keeps its old meaning
        gate = threading.Event()
        b.jobs = background.Jobs(lambda j: (gate.wait(5) and "", []), lambda j, s: (True, ""), lambda j: None)
        b.jobs.submit("research", "News", "news")
        time.sleep(0.1)
        self.assertIn("News", b._jobs_command("what's running in the background"))
        self.assertIn("Stopping 1", b._jobs_command("stop everything"))
        gate.set()
        b.jobs.wait(5)

    def test_a_worker_has_no_jobs_of_its_own_and_the_confirm_tool_is_hidden(self):
        b, _, _ = make_brain()
        self.assertIsNotNone(b.jobs)
        self.assertIsNone(b._worker().jobs)
        mock.patch.object(settings, "get", lambda k, d=None: "off" if k == "llm_provider" else settings._data.get(k, d)).start()
        b.acting = "operator"
        names = {t["name"] for t in b._tools()}
        self.assertIn("use_computer", names)
        self.assertNotIn("computer_confirm", names)

    def test_a_risky_step_waits_for_the_users_yes(self):
        b, _, _ = make_brain()
        result = {}
        t = threading.Thread(target=lambda: result.setdefault("ok", b._computer_confirm("press 'Send'", timeout=5)))
        t.start()
        for _ in range(50):
            if b.pending:
                break
            time.sleep(0.05)
        pid = next(iter(b.pending))
        b.approve(pid, speak=False)
        t.join(5)
        self.assertTrue(result["ok"])
        # and a no
        result.clear()
        t = threading.Thread(target=lambda: result.setdefault("ok", b._computer_confirm("press 'Send'", timeout=5)))
        t.start()
        for _ in range(50):
            if b.pending:
                break
            time.sleep(0.05)
        b.reject(next(iter(b.pending)))
        t.join(5)
        self.assertFalse(result["ok"])
        self.assertFalse(CONFIRMED)


class PlacesTests(unittest.TestCase):
    PLACE = {"displayName": {"text": "Cafe X"}, "rating": 4.6, "userRatingCount": 900, "priceLevel": "PRICE_LEVEL_MODERATE",
             "formattedAddress": "1 Road", "reviews": [{"rating": 5, "text": {"text": "Lovely\nfood"}}, {"rating": 4, "text": {"text": ""}}]}

    def tearDown(self):
        mock.patch.stopall()

    def test_results_are_shaped_filtered_and_ranked(self):
        shaped = places.shape(self.PLACE)
        self.assertEqual((shaped["name"], shaped["price"]), ("Cafe X", "$$"))
        self.assertEqual(shaped["reviews"], [{"stars": 5, "text": "Lovely food"}])          # empty reviews are dropped
        many = [{"name": "A", "rating": 4.9, "reviews_count": 3}, {"name": "B", "rating": 4.6, "reviews_count": 900},
                {"name": "C", "rating": 3.9, "reviews_count": 5000}]
        self.assertEqual([p["name"] for p in places.rank(many, 4.0)], ["B", "A"])            # 3.9 is out; 900 opinions beat 3

    def test_search_needs_a_key_and_a_city_then_asks_google(self):
        mock.patch.object(places, "get_secret", return_value="").start()
        with self.assertRaises(RuntimeError) as e:
            places.search("restaurants", "Dubai")
        self.assertIn("key", str(e.exception))
        mock.patch.object(places, "get_secret", return_value="K").start()
        mock.patch.object(settings, "get", lambda k, d=None: "" if k == "weather_place" else settings._data.get(k, d)).start()
        with self.assertRaises(RuntimeError):
            places.search("restaurants")                                                     # no city anywhere
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {"places": [self.PLACE]}
        post = mock.patch.object(places.httpx, "post", return_value=resp).start()
        out = places.search("restaurants", "Dubai", 4)
        self.assertEqual(out[0]["name"], "Cafe X")
        self.assertEqual(post.call_args.kwargs["json"]["textQuery"], "restaurants in Dubai")
        self.assertEqual(post.call_args.kwargs["headers"]["X-Goog-Api-Key"], "K")

    def test_the_tool_is_scouts_and_has_a_key_slot(self):
        from jarvis import team
        from jarvis.config import SECRET_KEYS
        self.assertEqual(team.owner_of("places_search"), "scout")
        self.assertIn("google_places_key", SECRET_KEYS)
        self.assertIn("places_search", TOOLS)


class PlayRoutingTests(unittest.TestCase):
    def test_games_and_browser_requests_are_not_songs(self):
        from jarvis.tools import spotify
        for t in ("play 2048 on chrome", "play the game 2048 on chrome", "play minesweeper in the browser", "play the game snake"):
            self.assertIsNone(spotify.parse(t), t)
        self.assertEqual(spotify.parse("play blinding lights"), ("song", "blinding lights"))
        self.assertEqual(spotify.parse("play blinding lights on spotify"), ("song", "blinding lights"))      # "on spotify" still works


class OpenRoutingTests(unittest.TestCase):
    def test_a_multi_step_open_is_left_for_the_ai(self):
        from jarvis.tools import windows as w
        b, _, _ = make_brain()
        with mock.patch.object(w, "open_app", return_value="OPENED") as oa:
            self.assertEqual(b._quick("open chrome"), "OPENED")
            oa.reset_mock()
            b._quick("open a new tab in chrome and play 2048")
            oa.assert_not_called()


class FakeWindow:
    """A pretend app window for the screen-control loop: a text box and a Save button."""

    def __init__(self):
        self.text, self.saved, self.log, self.opened = "", False, [], []

    def snapshot(self):
        return "Untitled - Notepad", [{"id": 1, "kind": "textbox", "name": "Text editor", "value": self.text, "protected": False},
                                      {"id": 2, "kind": "button", "name": "Save", "value": "", "protected": False},
                                      {"id": 3, "kind": "button", "name": "Send", "value": "", "protected": False},
                                      {"id": 4, "kind": "textbox", "name": "Password", "value": "", "protected": True}], ["hello"]

    def click(self, n):
        self.log.append(("click", n))
        self.saved = self.saved or n == 2
        return "Clicked."

    def type_text(self, text, n=None):
        self.log.append(("type", text, n))
        self.text += text
        return "Typed."

    def key(self, spec):
        self.log.append(("key", spec))
        return "Pressed."

    def scroll(self, d):
        return "Scrolled."

    def open_app(self, name):
        self.opened.append(name)
        return "Opened."

    def click_at(self, x, y):
        return "Clicked."


def scripted(*steps):
    it = iter(steps)
    return lambda system, prompt: json.dumps(next(it))


class ComputerLoopTests(unittest.TestCase):
    def run_it(self, *steps, **kw):
        w = FakeWindow()
        ok, msg = computer.run("type hi and save", w, scripted(*steps), settle=0, **kw)
        return w, ok, msg

    def test_it_looks_acts_and_finishes(self):
        w, ok, msg = self.run_it({"action": "type", "text": "hi", "id": 1}, {"action": "click", "id": 2},
                                 {"action": "done", "summary": "Typed hi and saved."})
        self.assertTrue(ok)
        self.assertEqual(msg, "Typed hi and saved.")
        self.assertEqual(w.text, "hi")
        self.assertTrue(w.saved)

    def test_a_failure_the_model_reports_is_passed_on(self):
        _, ok, msg = self.run_it({"action": "fail", "reason": "no such button"})
        self.assertFalse(ok)
        self.assertEqual(msg, "no such button")

    def test_it_gives_up_after_the_step_limit(self):
        w = FakeWindow()
        steps = iter([{"action": "key", "keys": f"f{i % 12 + 1}"} for i in range(30)])
        ok, msg = computer.run("x", w, lambda s, p: json.dumps(next(steps)), settle=0, max_steps=4)
        self.assertFalse(ok)
        self.assertIn("ran out of steps", msg)

    def test_repeating_the_same_step_is_caught(self):
        w = FakeWindow()
        ok, msg = computer.run("x", w, lambda s, p: json.dumps({"action": "click", "id": 1}), settle=0)
        self.assertFalse(ok)
        self.assertIn("stuck", msg)

    def test_risky_clicks_and_keys_ask_first_and_a_no_stops_everything(self):
        asked = []
        w, ok, msg = self.run_it({"action": "click", "id": 3}, {"action": "done"}, confirm=lambda s: asked.append(s) or False)
        self.assertFalse(ok)
        self.assertEqual(w.log, [])                                  # 'Send' was never pressed
        self.assertIn("Send", asked[0])
        w, ok, _ = self.run_it({"action": "click", "id": 3}, {"action": "done", "summary": "sent"}, confirm=lambda s: True)
        self.assertEqual(w.log, [("click", 3)])
        self.assertTrue(ok)
        asked.clear()
        self.run_it({"action": "key", "keys": "alt+f4"}, {"action": "done"}, confirm=lambda s: asked.append(s) or False)
        self.assertIn("alt+f4", asked[0])

    def test_opening_another_app_asks_unless_the_task_named_it(self):
        asked = []
        w = FakeWindow()
        computer.run("type hi and save", w, scripted({"action": "open_app", "name": "chrome"}, {"action": "done"}), settle=0,
                     confirm=lambda s: asked.append(s) or True)
        self.assertEqual(w.opened, ["chrome"])
        self.assertEqual(len(asked), 1)
        asked.clear()
        w = FakeWindow()
        computer.run("open chrome", w, scripted({"action": "open_app", "name": "Chrome"}, {"action": "done"}), settle=0,
                     confirm=lambda s: asked.append(s) or True)
        self.assertEqual(asked, [])

    def test_it_never_types_into_a_password_box(self):
        w, ok, msg = self.run_it({"action": "type", "text": "secret", "id": 4})
        self.assertFalse(ok)
        self.assertEqual(w.log, [])
        self.assertIn("password", msg)

    def test_stopping_works_before_any_step(self):
        w = FakeWindow()
        ok, msg = computer.run("x", w, scripted({"action": "click", "id": 1}), settle=0, should_stop=lambda: True)
        self.assertEqual((ok, msg, w.log), (False, "Stopped.", []))

    def test_garbage_from_the_model_is_survived_then_given_up_on(self):
        w = FakeWindow()
        replies = iter(["not json", "still not", '{"action": "done", "summary": "ok"}'])
        ok, _ = computer.run("x", w, lambda s, p: next(replies), settle=0)
        self.assertTrue(ok)
        ok, msg = computer.run("x", w, lambda s, p: "nonsense", settle=0)
        self.assertFalse(ok)
        self.assertIn("confused", msg)

    def test_a_window_with_no_controls_uses_the_picture_fallback(self):
        seen = []
        class Blank(FakeWindow):
            def snapshot(self):
                return "Game", [], []
        w = Blank()
        computer.run("play", w, lambda s, p: seen.append(p) or json.dumps({"action": "done", "summary": "x"}), settle=0,
                     vision=lambda q: "a 4x4 grid with tiles")
        self.assertIn("a 4x4 grid with tiles", seen[0])
        self.assertIn("No controls are listed", seen[0])

    def test_key_names(self):
        self.assertEqual(computer.parse_keys("ctrl+s"), [0x11, ord("S")])
        self.assertEqual(computer.parse_keys("Enter"), [0x0D])
        self.assertIsNone(computer.parse_keys("ctrl+win+r"))
        self.assertIsNone(computer.parse_keys("format c:"))
        self.assertTrue(computer.key_is_risky("Alt+F4"))
        self.assertFalse(computer.key_is_risky("ctrl+s"))


class ScreenPlanTests(unittest.TestCase):
    """Several steps from one look, and the rules that keep that honest."""

    def go(self, *replies, window=None, task="type hi and save", **kw):
        w = window or FakeWindow()
        ok, msg = computer.run(task, w, scripted(*replies), settle=0, **kw)
        return w, ok, msg

    def test_several_steps_from_one_look(self):
        w, ok, _ = self.go({"why": "x", "steps": [{"action": "type", "on": "Text editor", "id": 1, "text": "hi", "enter": True},
                                                  {"action": "click", "on": "Save", "id": 2}]},
                           {"steps": [{"action": "done", "summary": "ok"}]})
        self.assertTrue(ok)
        self.assertEqual(w.log, [("type", "hi", 1), ("key", "enter"), ("click", 2)])

    def test_the_name_wins_over_a_wrong_number(self):
        w, *_ = self.go({"steps": [{"action": "click", "on": "Save", "id": 1}]}, {"action": "done"})
        self.assertEqual(w.log, [("click", 2)])

    def test_a_risky_button_still_asks_when_only_named(self):
        asked = []
        w, ok, _ = self.go({"steps": [{"action": "click", "on": "Send", "id": 1}]}, confirm=lambda s: asked.append(s) or False)
        self.assertEqual((ok, w.log, len(asked)), (False, [], 1))

    def test_sending_needs_no_second_yes_only_when_the_user_asked_to_send(self):
        asked = []
        no = lambda s: asked.append(s) or False
        w, ok, _ = self.go({"action": "click", "id": 3}, {"action": "done"}, confirm=no, may_send=True)
        self.assertEqual((ok, w.log, asked), (True, [("click", 3)], []))
        class Shop(FakeWindow):
            def snapshot(self):
                return "Shop", [{"id": i, "kind": "button", "name": n, "value": "", "protected": False}
                                for i, n in enumerate(("Delete chat", "Buy now", "Install", "Sign out"), 1)], []
        for n in range(1, 5):
            w, ok, _ = self.go({"action": "click", "id": n}, window=Shop(), confirm=no, may_send=True)
            self.assertEqual((ok, w.log, len(asked)), (False, [], n))

    def test_done_at_the_end_of_a_batch_is_not_believed_yet(self):
        w, ok, msg = self.go({"steps": [{"action": "click", "id": 2}, {"action": "done", "summary": "too early"}]},
                             {"action": "done", "summary": "really"})
        self.assertEqual(msg, "really")

    def test_a_false_done_is_caught(self):
        checks = iter([{"parts": [{"part": 1, "proof": "typed hi", "finished": True}, {"part": 2, "proof": "none", "finished": False}]},
                       {"parts": [{"part": 1, "proof": "typed hi", "finished": True}, {"part": 2, "proof": "Saved", "finished": True}]}])
        w, ok, msg = self.go({"action": "type", "text": "hi", "id": 1}, {"action": "done", "summary": "all done"}, {"action": "click", "id": 2},
                             {"action": "done", "summary": "now it is"}, check_done=lambda s, p: json.dumps(next(checks)))
        self.assertEqual((ok, msg, w.saved), (True, "all done", True))
        never = lambda s, p: json.dumps({"parts": [{"part": 1, "proof": "hi", "finished": "(2)" in p}, {"part": 2, "proof": "none", "finished": False}][:1 + ("(2)" in p)]})
        w, ok, msg = self.go({"action": "type", "text": "hi", "id": 1}, *[{"action": "done", "summary": "yes"}] * 3, check_done=never)
        self.assertFalse(ok)
        self.assertIn("save", msg)

    def test_an_unknown_name_is_never_clicked(self):
        w, ok, _ = self.go({"steps": [{"action": "click", "on": "Pay everyone", "id": 99}]}, {"action": "done"})
        self.assertEqual(w.log, [])

    def test_a_window_that_closes_ends_the_task(self):
        class Gone(FakeWindow):
            def click(self, n):
                raise computer.Closed()
        _, ok, msg = self.go({"action": "click", "id": 1}, window=Gone())
        self.assertEqual((ok, msg), (False, "The window closed, so I stopped."))

    def test_typing_after_clicking_a_chat_goes_to_its_message_box(self):
        class Chat(FakeWindow):
            def snapshot(self):
                return "Chat", [{"id": 1, "kind": "text", "name": "Science Class", "value": "", "protected": False},
                                {"id": 2, "kind": "text", "name": "Search", "value": "", "protected": False},
                                {"id": 3, "kind": "text", "name": "Write a message...", "value": "", "protected": False}], []
        w, *_ = self.go({"steps": [{"action": "click", "on": "Science Class", "id": 1}, {"action": "type_here", "text": "hi", "enter": True}]},
                        {"action": "done"}, window=Chat())
        self.assertEqual(w.log, [("click", 1), ("type", "hi", 3), ("key", "enter")])
        w, *_ = self.go({"steps": [{"action": "click", "on": "Search", "id": 2}, {"action": "type_here", "text": "hi"}]}, {"action": "done"}, window=Chat())
        self.assertEqual(w.log, [("click", 2), ("type", "hi", None)])

    def test_parts_of_a_task(self):
        self.assertEqual(computer.parts('find the bot, send it "cats, and send dogs", and start the download'),
                         ["find the bot", 'send it "cats, and send dogs"', "start the download"])
        self.assertEqual(computer.parts("make it bold"), ["make it bold"])


class ScreenRoutingTests(unittest.TestCase):
    """"open <app>, do this, then that" goes straight to screen control."""
    APPS = {"telegram", "notepad", "chrome", "google chrome", "discord", "spotify", "youtube", "word", "vs code"}

    def test_which_requests_go_to_the_screen(self):
        is_app = self.APPS.__contains__
        for text, app in {
            'open telegram, find the science bot, send it "volcano", find the file in english, forward it to Sam and start the download': "telegram",
            "Hey, can you open Telegram and find the science group and download the last file?": "telegram",
            "open notepad and type my shopping list": "notepad",
            "go to google chrome, search for otters and click the first result": "google chrome",
            "in vs code, scroll down and select everything": "vs code",
        }.items():
            self.assertEqual(computer.wants_screen(text, is_app), app, text)
        for text in ("open telegram", "open spotify and play some jazz", "open youtube and search for cats and play the first",
                     "open whatsapp on my phone, find mum and send hi", "open the window and find my keys", "find a file and send it to sam",
                     "open notepad and also research otters and write a summary", "what is telegram", "start a timer and play music",
                     "open telegram and tell me what it is"):
            self.assertEqual(computer.wants_screen(text, is_app), "", text)

    def test_the_brain_starts_it_without_asking_the_ai(self):
        b, *_ = make_brain()
        with mock.patch.object(b, "_is_app", side_effect=self.APPS.__contains__), mock.patch.object(b, "_llm_available", return_value=True), \
                mock.patch.object(b, "_private_cloud", return_value=False), mock.patch.object(b, "_llm", side_effect=AssertionError("asked the AI")), \
                mock.patch.object(b, "_start_computer", return_value={"status": "started"}) as go:
            for source in ("text", "phone"):
                b.handle("open telegram, find the science group and download the last file", source)
        self.assertEqual([c.args[1] for c in go.call_args_list], ["telegram", "telegram"])

    def test_phone_tools_are_refused_when_the_phone_was_not_mentioned(self):
        b, *_ = make_brain()
        b.request = "open telegram and find the science group"
        self.assertIn("use_computer", str(b._run_tool("phone_open", {"what": "Telegram"}, [])))


class EyesTests(unittest.TestCase):
    def test_words_become_lines_and_far_apart_words_become_columns(self):
        from jarvis import eyes
        self.assertEqual(eyes.parse("10,5,40,12,Space\t55,5,40,12,Files\t400,5,60,12,Download\t\x1e0,40,9,12,a,b\t\x1e\r\n"),
                         [("Space Files", 10, 5, 95, 17), ("Download", 400, 5, 460, 17), ("a,b", 0, 40, 9, 52)])


if __name__ == "__main__":
    unittest.main()
