import unittest
from unittest import mock

from jarvis import focus
from jarvis.config import DEFAULTS, settings


class FocusCallbackTests(unittest.TestCase):
    def tearDown(self):
        mock.patch.stopall()

    def make(self):
        vals = {"focus_mode": "block", "focus_block_apps": [], "focus_block_sites": [], "focus_strict": False, "focus_passkey": "",
                "focus_session": {}, "focus_pause_notifications": False, "focus_minutes": 5}
        mock.patch.dict(settings._data, vals).start()
        mock.patch.object(settings, "update").start()
        with mock.patch.object(focus.threading, "Thread"):
            return focus.Focus()

    def test_start_and_finish_call_the_hooks(self):
        f = self.make()
        started, finished = [], []
        f.on_start, f.on_finish = (lambda: started.append(1)), (lambda: finished.append(1))
        f.start(5, strict=False)
        self.assertEqual(started, [1])
        f.end()
        self.assertEqual(finished, [1])

    def test_a_failing_hook_cannot_break_focus_mode(self):
        f = self.make()
        f.on_start = lambda: 1 / 0
        self.assertTrue(f.start(5, strict=False)["ok"])
        self.assertTrue(f.active)

    def test_defaults(self):
        self.assertTrue(DEFAULTS["focus_discord_assistant"])
        self.assertFalse(DEFAULTS["discord_assistant_auto"])
        self.assertFalse(DEFAULTS["discord_assistant_enabled"])


if __name__ == "__main__":
    unittest.main()
