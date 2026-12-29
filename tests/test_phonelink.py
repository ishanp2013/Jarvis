import os
import time
import unittest
from unittest import mock

from jarvis import phonelink

KEY = os.urandom(32)


class Jarvis:
    def __init__(self):
        self.brain = mock.Mock(pending={}, source="phone")


class PhoneLinkTests(unittest.TestCase):
    def setUp(self):
        import base64
        self.j = Jarvis()
        self.link = phonelink.PhoneLink(self.j, {"db": "https://example.invalid", "key": base64.b64encode(KEY).decode()})
        self.sent = []
        self.link.send = self.sent.append
        p = mock.patch.object(phonelink, "voice", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def message(self, text="what's the time", age=0, key=KEY, direction="up"):
        return {"m": phonelink.seal(key, {"text": text, "ts": (time.time() - age) * 1000}, direction)}

    def test_only_fresh_messages_from_the_paired_phone_get_in(self):
        good = self.message()
        self.assertTrue(self.link.accept("a", good))
        self.assertFalse(self.link.accept("a", good))                                   # replayed
        self.assertFalse(self.link.accept("b", self.message(age=600)))                  # stale
        self.assertFalse(self.link.accept("c", self.message(key=os.urandom(32))))       # someone else's key
        self.assertFalse(self.link.accept("d", self.message(direction="down")))         # our own reply sent back
        self.assertFalse(self.link.accept("e", {"m": "rubbish"}))
        self.assertEqual(self.link.inbox.qsize(), 1)

    def test_every_way_the_database_reports_a_message_is_understood(self):
        m = {"m": "sealed"}
        self.assertEqual(phonelink.entries({"path": "/", "data": {"a": m}}), [("a", m)])
        self.assertEqual(phonelink.entries({"path": "/a", "data": m}), [("a", m)])
        self.assertEqual(phonelink.entries({"path": "/a/m", "data": "sealed"}), [("a", m)])      # how the phone writes
        self.assertEqual(phonelink.entries({"path": "/a", "data": None}), [])

    def test_pairing_keeps_the_new_key_and_locks_the_database_to_that_phone(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            keys, sent = Path(tmp), {}

            def cable(action, path):
                if action == "get":
                    Path(path, "token.txt").write_text("ring-me")
                    Path(path, "uid.txt").write_text("abc123")
                else:
                    sent.update(json.loads(Path(path).read_text()))

            with mock.patch.multiple(phonelink, LINK=keys / "link.json", TOKEN=keys / "token.txt", cable=cable,
                                     key_file=lambda: keys, database=lambda: "https://db.example", lock=mock.DEFAULT) as m:
                phonelink.pair()
                link = json.loads((keys / "link.json").read_text())
                self.assertEqual((link["uid"], link["key"]), ("abc123", sent["key"]))
                m["lock"].assert_called_with("https://db.example", "abc123")
                self.assertTrue(phonelink.status()["paired"])
                phonelink.unpair()
                m["lock"].assert_called_with("https://db.example", "nobody")
                self.assertFalse(phonelink.status()["paired"])

    def test_going_out_is_noticed_but_not_every_use_of_those_words(self):
        from jarvis import presence
        for said in ("I'm going out", "im heading out now", "I'm going to the mall", "ok I gotta head out", "going to school",
                     "I'm leaving, remind me about my homework", "i have to go to tuition"):
            self.assertTrue(presence.leaving(said), said)
        for said in ("I'm not going out", "should I go out?", "I'm out of ideas", "I'm leaving the tab open",
                     "what's going on", "I'm going to make a game", "I'm going to bed", "go out of full screen"):
            self.assertFalse(presence.leaving(said), said)
        self.assertTrue(presence.back("I'm back"))
        self.assertFalse(presence.back("I'm back to square one"))
        self.assertIs(presence.switch("turn off away mode"), False)

    def test_it_only_rings_when_you_are_out_and_once_for_several_things(self):
        with mock.patch.object(phonelink, "ring") as ring, mock.patch.object(phonelink, "status", return_value={"paired": True}):
            with mock.patch.dict(phonelink.settings._data, {"user_out": False}):
                phonelink.call_me("Homework is due.", delay=0.05)
                time.sleep(0.2)
                ring.assert_not_called()
            with mock.patch.dict(phonelink.settings._data, {"user_out": True}):
                phonelink.call_me("Homework is due.", delay=0.05)
                phonelink.call_me("Your game is ready.", delay=0.05)
                time.sleep(0.3)
                ring.assert_called_once_with("Homework is due. Your game is ready.")

    def test_the_waiting_line_fits_the_question(self):
        with mock.patch.dict(phonelink.settings._data, {"honorific": "sir"}):
            self.assertRegex(phonelink.waiting_line("what homework do I have due tomorrow"), r"(tasks now|school list), sir\.$")
            self.assertRegex(phonelink.waiting_line("any new emails"), r"(email|inbox now), sir\.$")
            self.assertRegex(phonelink.waiting_line("open chrome on my laptop"), r"(Doing that now|On it), sir\.$")
            self.assertRegex(phonelink.waiting_line("blah"), r", sir\.$")

    def test_a_waiting_line_is_dropped_once_the_answer_is_ready(self):
        self.link.working = ticket = object()
        self.link.fill("Checking.", ticket)
        self.assertEqual(self.sent[-1]["type"], "wait")
        self.link.working = None
        self.link.fill("Checking.", ticket)
        self.assertEqual(len(self.sent), 1)

    def test_a_stuck_request_does_not_block_the_next_one(self):
        import threading
        release = threading.Event()
        self.addCleanup(release.set)
        self.j.brain.handle.side_effect = lambda text, source: release.wait(10)
        with mock.patch.object(phonelink, "GIVE_UP", 0.2):
            self.link.answer("today's news")
        self.assertIn("taking too long", self.sent[-1]["text"])
        self.j.brain.interrupt.assert_called_once()

    def test_plain_weather_questions_are_recognised_with_the_right_place(self):
        from jarvis.tools import weather
        for asked in ("today's weather", "what's the weather today", "whats todays weather like", "tell me the weather",
                      "weather today", "will it rain tomorrow"):
            self.assertEqual(weather.asked(asked), "", asked)
        self.assertEqual(weather.asked("what's the weather in dubai tomorrow"), "dubai")
        self.assertIsNone(weather.asked("add a weather widget to the ui"))

    def test_a_search_that_hangs_gives_up(self):
        import time as clock
        from jarvis.tools import web
        with self.assertRaises(TimeoutError):
            web._in_time(lambda: clock.sleep(5), seconds=0.1)

    def test_the_answer_goes_back_to_the_phone(self):
        self.j.brain.handle.side_effect = lambda text, source: self.link.on_event("message", {"role": "assistant", "text": "It's noon."})
        self.link.answer("what's the time")
        self.j.brain.handle.assert_called_once_with("what's the time", "phone")
        self.assertEqual(self.sent[-1]["text"], "It's noon.")

    def test_yes_cannot_approve_a_card_the_caller_never_heard_about(self):
        self.j.brain.pending = {"x": {"id": "x", "title": "Send email"}}
        self.link.answer("yes go ahead")
        self.j.brain.handle.assert_not_called()
        self.assertIn("Send email", self.sent[-1]["text"])
        self.link.cards.add("x")                                                        # now it was raised on this call
        self.link.answer("yes")
        self.j.brain.handle.assert_called_once()

    def test_a_long_screen_task_can_ask_and_report_back_to_the_call(self):
        self.j.brain.source = "phone"
        self.link.last = time.time() - 300                                              # five minutes ago: too long for an ordinary reply
        self.link.on_event("approval", {"id": "a", "tool": "email_reply"})
        self.link.on_event("approval", {"id": "b", "tool": "computer_confirm"})
        self.assertEqual(self.link.cards, {"b"})                                        # only the task's own question
        with mock.patch.object(self.link, "say") as say:
            self.link.on_event("message", {"role": "assistant", "text": "unrelated"})
            time.sleep(0.05)
            say.assert_not_called()
            self.link.on_event("jobs", {"jobs": [{"seconds": 280}]})
            self.link.on_event("message", {"role": "assistant", "text": "Done."})
            time.sleep(0.1)
            say.assert_called_once_with("reply", "Done.")

    def test_a_notice_on_the_laptop_is_not_spoken_into_the_call(self):
        self.link.replies = []
        self.link.on_event("message", {"role": "assistant", "text": "Your phone is watching this screen.", "note": True})
        self.assertEqual(self.link.replies, [])
        self.link.replies, self.link.last = None, time.time()
        with mock.patch.object(self.link, "say") as say:
            self.link.on_event("message", {"role": "assistant", "text": "x", "note": True})
            time.sleep(0.05)
            say.assert_not_called()

    def test_an_answer_is_sent_again_when_the_internet_drops_but_never_twice(self):
        link = phonelink.PhoneLink(self.j, {"db": "https://example.invalid", "key": "AA" * 21 + "A="})
        with mock.patch.object(link, "call", side_effect=[OSError(), OSError(), None]) as call, mock.patch.object(phonelink.time, "sleep"):
            link.send({"type": "reply", "text": "hello"})
        self.assertEqual(call.call_count, 3)
        self.assertEqual(len({c.args[1] for c in call.call_args_list}), 1)

    def test_answering_a_call_from_jarvis_he_knows_what_it_was_about(self):
        store = self.j.brain.store
        store.recent_messages.return_value = [{"role": "user", "text": "hi"}]
        sealed = {"m": phonelink.seal(KEY, {"text": "when is it due", "about": "Your maths homework is due.", "ts": time.time() * 1000}, "up")}
        self.assertTrue(self.link.accept("1", sealed))
        self.link.answer(self.link.inbox.get())
        store.add_message.assert_called_once_with("assistant", "Your maths homework is due.")
        self.j.brain.handle.assert_called_once_with("when is it due", "phone")
        self.link.answer("thanks")                                                      # only once per call
        store.add_message.assert_called_once()

    def test_a_finished_task_already_in_the_chat_is_not_added_twice(self):
        self.j.brain.store.recent_messages.return_value = [{"role": "assistant", "text": "Your download is finished."}]
        self.link.remember("Your download is finished. Also, homework is due.")
        self.j.brain.store.add_message.assert_not_called()

    def test_yes_on_a_call_he_made_answers_only_the_question_he_rang_about(self):
        self.j.brain.store.recent_messages.return_value = []
        self.j.brain.pending = {"a": {"id": "a", "tool": "computer_confirm", "title": "x", "args": {"what": "Jarvis wants to press 'Delete'"}},
                                "b": {"id": "b", "tool": "email_reply", "title": "Send reply", "args": {}},
                                "c": {"id": "c", "tool": "computer_confirm", "title": "y", "args": {"what": "Jarvis wants to press 'Buy'"}}}
        self.link.remember("Jarvis wants to press 'Delete'. Is that okay?")
        self.assertEqual(self.link.cards, {"a"})


if __name__ == "__main__":
    unittest.main()
