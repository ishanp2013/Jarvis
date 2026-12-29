import datetime as dt
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from jarvis import brain, explain, extras
from jarvis.config import settings
from jarvis.storage import Store


def make():
    return brain.Brain(Store(Path(tempfile.mkdtemp()) / "t.db"), lambda *a, **k: None, lambda *a: None, lambda: None)


class Timetable(unittest.TestCase):
    def test_reading_times(self):
        self.assertEqual(extras.parse_schedule("Every weekday at 8, sum up the tech news"),
                         {"days": [0, 1, 2, 3, 4], "time": "08:00", "do": "sum up the tech news"})
        s = extras.parse_schedule("remind me every friday at 9pm to publish the video")
        self.assertEqual((s["days"], s["time"], s["do"]), ([4], "21:00", "remind me to publish the video"))
        self.assertEqual(extras.parse_schedule("every morning tell me the weather")["time"], "08:00")
        for text in ("I have tuition every monday at 5", "what's on every day", "open youtube", "every time I say hi, wave"):
            self.assertIsNone(extras.parse_schedule(text), text)

    def test_it_runs_once_on_the_day_and_can_be_cancelled(self):
        with mock.patch.dict(settings._data, {"schedules": []}), mock.patch.object(settings, "update", settings._data.update):
            b = make()
            self.assertIn("Scheduled", b.extras.reply("every day at 11:59pm sum up the tech news"))
            settings._data["schedules"][0].pop("last", None)
            with mock.patch.object(b, "handle") as run:
                now = dt.datetime.now().replace(hour=23, minute=59, second=30)
                b.extras.tick(now.replace(hour=12))
                b.extras.tick(now)
                b.extras.tick(now)
            run.assert_called_once_with("sum up the tech news", "schedule")
            self.assertIn("Cancelled", b.extras.reply("cancel the tech news schedule"))
            self.assertEqual(settings["schedules"], [])


class Teaching(unittest.TestCase):
    def test_remember_and_repeat(self):
        with mock.patch.dict(settings._data, {"skills": {}}), mock.patch.object(settings, "update", settings._data.update):
            b = make()
            self.assertIn("first", b.extras.reply("remember how to do this"))
            b.extras.last_screen = {"task": "open notepad and type hi", "app": "notepad", "steps": ["type into 'Text' -> Typed."]}
            self.assertIn("Saved", b.extras.reply("remember how to do this as morning note"))
            with mock.patch.object(b, "_start_computer", return_value={"status": "started"}) as go:
                self.assertIn("On it", b.extras.reply("do morning note"))
            go.assert_called_once_with("open notepad and type hi", "notepad", how="type into 'Text' -> Typed.")
            self.assertIn("Forgotten", b.extras.reply("forget how to morning note"))


class Pointing(unittest.TestCase):
    def test_it_rings_each_step_and_never_clicks(self):
        class Window:
            _rects = {1: (0, 0, 10, 10)}

            def snapshot(self):
                return "App", [{"id": 1, "kind": "button", "name": "File"}], []

        answers = iter(['{"id": 1, "say": "Click File", "done": false}', '{"id": 0, "say": "That is it.", "done": true}'])
        rings, said = [], []
        with mock.patch("time.sleep"):
            ok, end = extras.walk("export", Window(), lambda s, p: next(answers), said.append, lambda: False,
                                  mark=lambda box, label: rings.append(box) or mock.Mock(), wait=lambda box, stop: True)
        self.assertEqual((ok, end, rings, said), (True, "That is it.", [(0, 0, 10, 10)], ["Click File"]))
        self.assertTrue(extras.wants_guide("show me how to export this as an mp4"))
        self.assertFalse(extras.wants_guide("show me the news"))


class CirclingAndCards(unittest.TestCase):
    def test_a_loop_is_a_circle_and_a_line_is_not(self):
        import math
        loop = [(int(500 + 80 * math.cos(a / 10)), int(400 + 60 * math.sin(a / 10))) for a in range(0, 64)]
        self.assertGreaterEqual(min(extras.circled(loop)[2:]), 118)
        self.assertIsNone(extras.circled([(i * 10, i * 3) for i in range(40)]))

    def test_explain_visually_draws_the_sum(self):
        self.assertTrue(extras.wants_card("explain to me visually how 2 times 3 is 6"))
        self.assertTrue(extras.wants_card("show me with a diagram how rain forms"))
        self.assertFalse(extras.wants_card("open the visual studio app"))
        card = extras.sum_card("explain to me visually how 2 times 3 is 6")
        self.assertEqual(card["groups"], [3, 3])
        self.assertEqual(extras.card_html(card).count("<em>"), 6)
        self.assertEqual(extras.card_html(extras.sum_card("9 minus 4")).count('class="gone"'), 4)

    def test_cards_cannot_run_anything_from_the_ai(self):
        page = extras.card_html({"type": "quiz", "title": "<script>x</script>", "questions": [{"q": "<img onerror=1>", "options": ["a", "b"], "answer": 1}]})
        self.assertNotIn("<img", page)
        self.assertNotIn("<script>x", page)
        self.assertIn('data-right="1">b', page)
        for text in ("chart my reading log: Monday 10, Tuesday 25", "quiz me on fractions", "make me a timeline of world war 2"):
            self.assertTrue(extras.wants_card(text), text)
        self.assertEqual(extras.card_schema("quiz me on fractions")["required"][2], "questions")
        for text in ("make me a presentation with a chart", "draw a cat", "what's the weather"):
            self.assertFalse(extras.wants_card(text), text)


class Explaining(unittest.TestCase):
    def test_what_gets_explained(self):
        for text in ("explain how black holes form", "explain to me visually how 2 times 3 is 6", "can you explain this page"):
            self.assertTrue(extras.wants_explanation(text), text)
        for text in ("explain yourself", "explain this error", "explain what that means", "quiz me on fractions", "what's the weather"):
            self.assertFalse(extras.wants_explanation(text), text)

    def test_each_card_comes_with_its_sentence(self):
        sent, said = [], []
        window = mock.Mock(send=sent.append)
        steps = [{"say": "One.", "heading": "A", "kind": "points", "items": [], "photo": "Star", "ring": ""},
                 {"say": "Two.", "heading": "B", "kind": "flow", "items": [], "photo": "Star", "ring": ""}]
        with mock.patch("time.sleep"), mock.patch("time.time", side_effect=range(0, 10000, 5)):
            ok = explain.present(steps, window, said.append, lambda: False, lambda: False, photo=lambda n: ("x.png", "Star (Wikipedia)"))
        self.assertEqual((ok, said), (True, ["One.", "Two."]))
        self.assertEqual([d.get("kind", "caption") for d in sent], ["caption", "points", "photo", "caption", "flow"])

    def test_pictures_only_come_from_wikimedia(self):
        page = mock.Mock(status_code=200, json=lambda: {"thumbnail": {"source": "https://elsewhere.example/x.jpg"}})
        asked = []
        self.assertIsNone(explain.fetch_photo("Star", tempfile.mkdtemp(), get=lambda u: asked.append(u) or page))
        self.assertEqual(len(asked), 1)
