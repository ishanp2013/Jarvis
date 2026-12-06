import unittest

from jarvis.brain import asks_about_screen


def ask(s):
    return asks_about_screen(s.lower().strip().rstrip(".!?"))


class ScreenAskTests(unittest.TestCase):
    def test_looks_when_asked_about_the_screen(self):
        for s in ("What is this on my screen?", "what's on my screen", "Can you tell me what's on my screen?",
                  "What am I looking at", "explain this error", "Jarvis, what is this on the screen", "describe my screen",
                  "what does this page say", "read this window to me", "what is on screen right now", "look at my screen",
                  "can you see my screen", "summarise this page", "Is this website safe? look at my screen"):
            self.assertTrue(ask(s), s)

    def test_never_looks_otherwise(self):
        for s in ("What is the capital of France?", "what's this", "what is this song", "open Notepad", "turn off my screen",
                  "lock my screen", "take a screenshot of my screen", "record my screen", "increase my screen brightness",
                  "change my screen resolution", "what's the weather", "tell me a joke", "share my screen",
                  "set a screen timeout of ten minutes", "who is the president"):
            self.assertFalse(ask(s), s)


if __name__ == "__main__":
    unittest.main()
