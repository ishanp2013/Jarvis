import unittest
from unittest import mock

import numpy as np

from jarvis import hotkey
from jarvis.listener import Listener
from jarvis.speech import FRAME


class ParseTests(unittest.TestCase):
    def test_single_and_combo_keys(self):
        self.assertEqual(hotkey.parse("ControlRight"), [0xA3])
        self.assertEqual(hotkey.parse("ControlLeft+Space"), [0xA2, 0x20])
        self.assertEqual(hotkey.parse("F8"), [0x77])
        self.assertEqual(hotkey.parse("KeyV"), [ord("V")])
        self.assertEqual(hotkey.parse("Digit5"), [ord("5")])

    def test_rejected_keys(self):
        for bad in ("", "Escape", "Enter", "Backspace", "Nonsense", "ControlLeft+Escape", "A+B+C+D"):
            self.assertIsNone(hotkey.parse(bad), bad)

    def test_labels(self):
        self.assertEqual(hotkey.label("ControlRight"), "Right Ctrl")
        self.assertEqual(hotkey.label("ControlLeft+Space"), "Left Ctrl + Space")
        self.assertEqual(hotkey.label("KeyV"), "V")


class HoldToTalkTests(unittest.TestCase):
    def test_press_and_release_fire_once(self):
        events, state = [], {"down": False}
        h = hotkey.HoldToTalk.__new__(hotkey.HoldToTalk)
        h.get_key, h.enabled = (lambda: "F8"), (lambda: True)
        h.on_press, h.on_release = (lambda: events.append("down")), (lambda: events.append("up"))
        h.down = False
        h._state = lambda vk: 0x8000 if state["down"] else 0
        for held in (False, True, True, False, False):
            state["down"] = held
            vks = hotkey.parse(h.get_key())
            now = bool(vks) and h._held(vks)
            if now and not h.down:
                h.down = True; h.on_press()
            elif not now and h.down:
                h.down = False; h.on_release()
        self.assertEqual(events, ["down", "up"])


class ListenerHoldTests(unittest.TestCase):
    def _listener(self):
        got = []
        wake = mock.Mock()
        with mock.patch("jarvis.listener.threading.Thread"):
            lst = Listener(wake, lambda audio: got.append(audio), lambda: None, lambda *a: None)
        lst.stream = object()
        return lst, got

    def _run_frames(self, lst, n):
        """Push n silent frames through the listener loop, then stop it."""
        count = {"n": 0}

        def fake_get():
            if count["n"] >= n:
                raise StopIteration
            count["n"] += 1
            return np.zeros(FRAME, dtype=np.int16)
        lst.frames.get = fake_get
        try:
            lst._loop()
        except StopIteration:
            pass

    def test_records_until_release_even_through_silence(self):
        lst, _ = self._listener()
        self.assertTrue(lst.ptt_begin())
        self.assertEqual(lst.mode, "listening")
        with mock.patch("jarvis.listener.threading.Thread") as T:
            self._run_frames(lst, 40)        # silence must not end a held recording
            self.assertEqual(lst.mode, "listening")
            T.assert_not_called()
            lst.ptt_end()
            self._run_frames(lst, 1)         # the next frame sends what was recorded
            self.assertEqual(lst.mode, "idle")
            T.assert_called_once()

    def test_mic_off_refuses(self):
        lst, _ = self._listener()
        lst.stream = None
        self.assertFalse(lst.ptt_begin())


if __name__ == "__main__":
    unittest.main()
