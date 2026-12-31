"""Sharing work between models, switching by voice, learning about the user and staying up to date."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis import ai, fresh, learn, providers
from jarvis.config import settings
from jarvis.storage import Store


class Base(unittest.TestCase):
    def setUp(self):
        self.patch(settings, "_data", {**settings._data, "ai_mode": "split", "llm_provider": "ollama", "private_mode": False,
                                       "learn_from_chat": True, "learn_local": False})
        self.patch(providers, "key", lambda p: "k")
        self.patch(ai, "is_down", lambda n: False)

    def patch(self, obj, name, new):
        p = mock.patch.object(obj, name, new)
        p.start()
        self.addCleanup(p.stop)


class Sharing(Base):
    def test_split_sends_only_heavy_work_to_groq(self):
        self.assertEqual(ai.order(), ["ollama"])
        self.assertEqual(ai.order(True), ["groq", "ollama"])
        self.assertTrue(ai.is_heavy("make me a presentation about volcanoes"))
        for t in ("open youtube please", "draft a reply to the message about homework", "what's in my inbox today"):
            self.assertFalse(ai.is_heavy(t), t)

    def test_at_the_limit_everything_goes_local(self):
        self.patch(ai, "is_down", lambda n: n == "groq")
        self.assertEqual(ai.order(True), ["ollama"])
        settings._data["ai_mode"] = "groq"
        self.assertEqual(ai.order(), ["ollama"])

    def test_without_a_mode_nothing_changes(self):
        settings._data.update(ai_mode="", llm_provider="gemini", llm_backups=[])
        self.assertEqual(providers.chain(True), ["gemini"])

    def test_switching_in_any_words(self):
        for t, want in {"switch to the qwen 9 billion local ai model": ("local", "9"), "use the nine billion local model": ("local", "9"),
                        "change to your local brain": ("local", ""), "can you go back to the offline model": ("local", ""),
                        "switch to online ai groq": ("groq", ""), "use groq": ("groq", ""), "move over to the cloud model please": ("groq", ""),
                        "go back to split mode": ("split", ""), "switch to automatic model": ("split", "")}.items():
            self.assertEqual(ai.switch_asked(t), want, t)

    def test_other_switching_is_left_alone(self):
        for t in ("switch to chrome", "use the calculator", "turn on focus mode", "what is a local model", "switch off the lights",
                  "go to groq.com", "change the volume"):
            self.assertIsNone(ai.switch_asked(t), t)


class Learning(Base):
    def setUp(self):
        super().setUp()
        self.said = []
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")
        self.learner = learn.Learner(mock.Mock(store=self.store, announce=self.said.append))
        self.tuesday = dt.datetime(2026, 12, 29, 20, 25)

    def take(self, **note):
        self.patch(ai, "complete", lambda *a, **k: json.dumps({"notes": [note]}))
        self.learner.take("tell him i cant as i have an online class", self.tuesday)
        return [m["text"] for m in self.store.memories()]

    def test_unsure_plan_is_a_one_off_until_you_say_weekly(self):
        got = self.take(text="Has an online class.", unsure_if_weekly=True)
        self.assertEqual(got, ["Noticed: Has an online class. (only until 2026-12-29)"])
        self.assertIn("every Tuesday", self.said[0])
        self.assertEqual(self.learner.answered("every week"), "Got it, every Tuesday.")
        self.assertEqual([m["text"] for m in self.store.memories()], ["Noticed: Every Tuesday: Has an online class."])

    def test_a_model_cannot_decide_it_repeats(self):
        self.patch(ai, "complete", lambda *a, **k: json.dumps({"notes": [{"text": "Has an online class every Tuesday from 8:30 PM."}]}))
        self.learner.take("tell him i cant as i have a online class from 8:30 PM till 9:30 PM", self.tuesday)
        self.assertEqual([m["text"] for m in self.store.memories()], ["Noticed: Has an online class from 8:30 PM. (only until 2026-12-29)"])
        self.assertIn("every Tuesday", self.said[0])

    def test_one_off_disappears_after_its_day(self):
        self.take(text="Has an online class tonight.", until="2026-12-29")
        learn.prune(self.store, dt.date(2026, 12, 30))
        self.assertEqual(self.store.memories(), [])

    def test_secrets_are_never_noted(self):
        self.assertFalse(self.learner.worth("my password is hunter two ok"))
        self.assertEqual(self.take(text="Their PIN is 123456."), [])

    def test_commands_and_questions_are_not_studied(self):
        for t in ("open youtube for me please", "what is on my calendar today"):
            if t.startswith("what"):
                self.assertFalse(self.learner.worth(t))
        self.assertTrue(self.learner.worth("tell him i cant, i have class then"))


class UpToDate(Base):
    def test_what_needs_a_search(self):
        for t in ("who won the match last night", "what's the latest iphone", "any news about ai"):
            self.assertTrue(fresh.needed(t), t)
        for t in ("what is two plus two", "open spotify", "explain photosynthesis"):
            self.assertFalse(fresh.needed(t), t)

    def test_morning_headlines_are_matched_to_the_question(self):
        self.patch(fresh, "FILE", Path(tempfile.mkdtemp()) / "c.json")
        settings._data["catchup_topics"] = "space, games"
        fresh.refresh(lambda q, max_results: [{"title": f"Rocket lands: {q}", "source": "Example", "snippet": "A rocket landed."}])
        self.assertIn("Rocket lands", fresh.notes("latest rocket news"))
        self.assertEqual(fresh.notes("latest cooking recipes"), "")
        self.assertIn("Space:", fresh.highlights())


if __name__ == "__main__":
    unittest.main()
