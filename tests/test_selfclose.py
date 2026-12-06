import unittest
from unittest import mock

from jarvis import personality
from jarvis.brain import QUIT_RE, RESTART_RE
from jarvis.config import settings


def q(s):
    return bool(QUIT_RE.match(s.lower().strip().rstrip(".!?")))


class SelfCloseTests(unittest.TestCase):
    def test_quit_commands(self):
        for s in ("close yourself", "Close urself", "kill urself", "kill yourself", "quit jarvis", "shut down jarvis", "exit the app",
                  "please close yourself", "kill urself you idiot", "kill yourself dumas", "turn off jarvis", "can you close yourself",
                  "shut down yourself", "i said close yourself"):
            self.assertTrue(q(s), s)

    def test_other_commands_are_untouched(self):
        for s in ("close chrome", "close discord", "close the door", "quit spotify", "turn off the lights", "kill the process",
                  "close this tab", "exit full screen", "shut down my laptop", "stop", "stop the music", "end the call",
                  "what does kill yourself mean", "open jarvis"):
            self.assertFalse(q(s), s)

    def test_restart(self):
        for s in ("restart yourself", "restart jarvis", "please reboot urself", "relaunch the app"):
            self.assertTrue(RESTART_RE.match(s), s)
        for s in ("restart my laptop", "restart the router", "reboot my pc"):
            self.assertFalse(RESTART_RE.match(s), s)

    def test_goodbyes_fit_the_personality(self):
        self.assertIn("dumas", personality.goodbye("toxic"))
        self.assertNotIn("sir", personality.goodbye("toxic"))
        self.assertTrue(personality.goodbye("polite"))
        self.assertTrue(personality.goodbye("nonsense"))
        self.assertIn("dumas", personality.restarting("toxic"))

    def test_toxic_is_savage_but_limited(self):
        t = personality.instruction("toxic").lower()
        for needle in ("dumas", "apartment", "slurs", "accurate", "upset"):
            self.assertIn(needle, t)


if __name__ == "__main__":
    unittest.main()
