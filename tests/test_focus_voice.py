import unittest

from jarvis.brain import FOCUS_ASK_RE, FOCUS_END_RE, FOCUS_LEFT_RE, FOCUS_START_RE


class FocusVoiceTests(unittest.TestCase):
    def test_start(self):
        for s in ("start focus mode", "turn on study mode", "enable do not disturb", "focus mode on", "start focus mode for 45 minutes",
                  "please start study mode for 2 hours", "i want to study", "put me in focus mode"):
            self.assertTrue(FOCUS_START_RE.match(s), s)
        m = FOCUS_START_RE.match("start focus mode for 2 hours")
        self.assertEqual((m.group(1), m.group(2)), ("2", "hours"))

    def test_end(self):
        for s in ("end focus mode", "stop study mode", "turn off do not disturb", "i'm done studying", "exit focus"):
            self.assertTrue(FOCUS_END_RE.match(s), s)

    def test_not_focus(self):
        for s in ("start the game", "what is focus", "stop the music", "turn off the lights", "open youtube", "focus on the screen",
                  "end the call", "start studying tips"):
            self.assertFalse(FOCUS_START_RE.match(s) or FOCUS_END_RE.match(s), s)

    def test_time_left(self):
        for s in ("how long is left", "how much time is left in focus mode", "how long left"):
            self.assertTrue(FOCUS_LEFT_RE.match(s), s)

    def test_asking_for_access(self):
        m = FOCUS_ASK_RE.match("i need to use youtube because my teacher assigned a physics lecture")
        self.assertEqual(m.group(1), "youtube")
        self.assertIn("physics lecture", m.group(2))
        m = FOCUS_ASK_RE.match("can i open instagram for checking my class group announcement")
        self.assertEqual(m.group(1), "instagram")
        self.assertIsNone(FOCUS_ASK_RE.match("i need coffee"))


if __name__ == "__main__":
    unittest.main()
