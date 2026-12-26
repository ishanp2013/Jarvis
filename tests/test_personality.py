import unittest

from jarvis import personality
from jarvis.config import DEFAULTS


class PersonalityTests(unittest.TestCase):
    def test_default_adds_nothing(self):
        self.assertEqual(personality.instruction("jarvis"), "")
        self.assertEqual(DEFAULTS["personality"], "jarvis")

    def test_each_other_mode_has_text(self):
        for k, (label, text) in personality.MODES.items():
            self.assertTrue(label, k)
            if k != "jarvis":
                self.assertTrue(text, k)

    def test_unknown_mode_falls_back(self):
        self.assertEqual(personality.instruction("nonsense"), "")

    def test_only_some_personalities_say_sir(self):
        from unittest import mock
        from jarvis.brain import Brain, honorific
        from jarvis.config import settings
        for mode, expected in (("jarvis", "sir"), ("polite", "sir"), ("toxic", ""), ("normal", ""), ("kind", ""), ("helpful", "")):
            with mock.patch.dict(settings._data, {"honorific": "sir", "personality": mode}):
                self.assertEqual(honorific(), expected, mode)
                self.assertEqual(Brain._address("Opening YouTube."), "Opening YouTube, sir." if expected else "Opening YouTube.", mode)

    def test_creator_is_ishan(self):
        from jarvis.tools import smalltalk
        self.assertIn("Ishan", smalltalk.reply("who is your creator"))
        self.assertIn("Ishan", smalltalk.reply("who made you"))
        self.assertIn("Ishan", smalltalk.reply("who are you"))
        self.assertIn("Sam's personal assistant. My developer is Ishan.", smalltalk.introduction("Sam"))
        for asked in ("Who are you?", "who r u", "hey, who are you Jarvis?", "what's your name"):
            self.assertTrue(smalltalk.asks_who(asked), asked)
        self.assertFalse(smalltalk.asks_who("who are you meeting tomorrow"))

    def test_toxic_keeps_its_limits(self):
        t = personality.instruction("toxic").lower()
        for needle in ("never", "slurs", "accurate", "upset"):
            self.assertIn(needle, t)


if __name__ == "__main__":
    unittest.main()
