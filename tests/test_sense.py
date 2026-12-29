import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from jarvis import brain, computer
from jarvis.agent import sense, sources
from jarvis.storage import Store


def judge(text, ask="work", kind="document"):
    return sense.judge({"title": "WhatsApp: Class", "text": text}, ask, kind)


class Sense(unittest.TestCase):
    def test_a_choice_waits_for_a_yes_and_nothing_is_written(self):
        for text in ("Students who wish to switch to special Arabic next year, fill this google form",
                     "Those interested in the chess club sign up by Friday", "Anyone interested in volunteering, tell me"):
            self.assertEqual(judge(text), ("optional", "action", False), text)

    def test_a_small_action_is_never_prepared_even_if_the_ai_says_work(self):
        for text in ("Kindly fill the form https://forms.gle/x by tonight", "Pay the trip fee on Monday", "Parents must sign the consent slip"):
            self.assertEqual(judge(text)[1:], ("action", False), text)

    def test_real_work_is_still_prepared(self):
        self.assertEqual(judge("Make a presentation on volcanoes for Sunday. Add pictures if you want.", kind="presentation"),
                         ("work", "presentation", True))
        self.assertEqual(judge("Worksheet on forces, submit the form of energy table", kind="document")[2], True)

    def test_only_listed_groups_are_read(self):
        group = {"source": "whatsapp", "is_group": True, "text": "can you send the photos", "group": "Football"}
        self.assertFalse(sources.worth_reading(group))
        self.assertTrue(sources.worth_reading({**group, "is_group": False}))


class Sending(unittest.TestCase):
    def test_dont_send_is_never_permission(self):
        for text in ("fill the form but dont send it", "do it but don't submit without my permission", "do not post it yet",
                     "ask me before you submit", "never reply to them"):
            self.assertTrue(computer.forbids_sending(text), text)
        for text in ("send Sam the file", "reply to the email and submit the form"):
            self.assertFalse(computer.forbids_sending(text), text)

    def test_a_form_open_in_the_browser_goes_to_the_screen(self):
        chrome = lambda n: n == "chrome"
        self.assertEqual(computer.wants_screen("the google form is open in chrome. do the form but dont submit without my permission", chrome), "chrome")
        for text in ("how do i fill the form in chrome", "make a google form about lunch", "do the form on my phone in chrome"):
            self.assertEqual(computer.wants_screen(text, chrome), "", text)


class Forms(unittest.TestCase):
    def test_nothing_about_you_is_made_up(self):
        task = "fill the google form in chrome, my name is Sam and my bus stop is Central Park"
        self.assertTrue(computer.made_up(task, "Full name", "John Doe"))
        self.assertTrue(computer.made_up(task, "Class and section", "Math 101"))
        self.assertFalse(computer.made_up(task, "Full name", "Sam"))
        self.assertFalse(computer.made_up(task, "Which bus stop do you use?", "Central Park"))
        self.assertFalse(computer.made_up("type hello in notepad", "Full name", "hello there"))

    def test_a_form_cant_be_handed_in_by_a_side_door(self):
        class Win:
            pressed = []

            def snapshot(self):
                return "Form", [{"id": i, "kind": "button", "name": n, "value": "", "protected": False} for i, n in enumerate(["Yes", "No", "Submit"])], []

            def click(self, n, how="click"):
                self.pressed.append(n)
                return "Clicked."

            def key(self, spec):
                self.pressed.append(spec)
                return "Pressed."

            def click_at(self, x, y):
                self.pressed.append("blind")
                return "Clicked."

        steps = iter(['{"action": "key", "keys": "enter"}', '{"action": "click_at", "x": 500, "y": 900}', '{"action": "key", "keys": "space"}',
                      '{"action": "click", "on": "Submit", "id": 2}'])
        asked = []
        ok, _ = computer.run("fill the form but dont submit", Win(), lambda s, p: next(steps), settle=0,
                             confirm=lambda q: asked.append(q) or False)
        self.assertEqual((ok, Win.pressed, len(asked)), (False, [], 1))


class Remembering(unittest.TestCase):
    def test_remembered_details_may_be_typed(self):
        self.assertFalse(computer.made_up("fill the form\nMy class is 8B", "Class and section", "8B"))
        items = [{"kind": "textbox", "name": "Class", "value": ""}, {"kind": "textbox", "name": "Full name", "value": "Sam"},
                 {"kind": "textbox", "name": "Address and search bar", "value": ""}]
        self.assertEqual(computer.unanswered(items), {"Class"})

    def test_your_answer_is_kept_and_the_form_is_finished(self):
        b = brain.Brain(Store(Path(tempfile.mkdtemp()) / "t.db"), lambda *a, **k: None, lambda *a: None, lambda: None)
        b.asked = {"boxes": "Class", "task": "fill the form", "app": "chrome", "at": time.time()}
        with mock.patch.object(b, "_start_computer", return_value={"status": "started"}) as go:
            self.assertIn("remember", b._told_me("my class is 8B"))
        go.assert_called_once_with("fill the form", "chrome")
        self.assertIn("8B", b.store.memories()[0]["text"])
        b.asked = {"boxes": "Class", "task": "x", "app": "", "at": time.time()}
        self.assertIsNone(b._told_me("what time is it"))
        self.assertIsNone(b.asked)


class Stopping(unittest.TestCase):
    def test_the_stop_button_ends_the_screen_task(self):
        from jarvis import app
        j = mock.Mock()
        app.Jarvis.stop_all(j)
        j.brain.jobs.stop.assert_called_once_with()

    def test_no_step_limit_but_stop_still_works(self):
        looks = []

        class Win:
            def snapshot(self):
                looks.append(1)
                return "App", [{"id": 1, "kind": "button", "name": f"Page {len(looks)}", "value": "", "protected": False},
                               {"id": 2, "kind": "button", "name": "A", "value": "", "protected": False},
                               {"id": 3, "kind": "button", "name": "B", "value": "", "protected": False}], []

            def click(self, n, how="click"):
                return "Clicked."

        ok, said = computer.run("keep clicking", Win(), lambda s, p: '{"action": "click", "on": "A", "id": 2}', settle=0,
                                should_stop=lambda: len(looks) >= 60)
        self.assertEqual((ok, said), (False, "Stopped."))
        self.assertGreaterEqual(len(looks), 60)
