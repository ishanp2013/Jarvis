import struct
import time
import unittest
from unittest import mock

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from jarvis import phonelink, screencast

KEY = bytes(range(32))
A, B = "a" * 16, "b" * 16


class Link:
    """A pretend phone link that keeps what would have gone to the database."""
    key = KEY

    def __init__(self):
        self.j, self.live, self.order, self.deletes = mock.Mock(), {}, [], 0

    def call(self, method, path, data=None, quiet=False):
        if method == "DELETE":
            self.live.clear()
            self.deletes += 1
        for k, v in (data or {}).items():
            self.live.pop(k, None) if v is None else self.live.update({k: v})
            if v:
                self.order.append((path, k, v))
        time.sleep(0.005)

    def opened(self):
        import base64
        out = []
        for path, _, v in self.order:
            raw = base64.b64decode(v)
            body = AESGCM(KEY).decrypt(raw[:12], raw[12:], b"screen")
            out.append((body[:16].decode(), struct.unpack(">I", body[16:20])[0], body[20:]))
            assert path.endswith(out[-1][0])
        return out


class Camera:
    w, h, moving, closed = 320, 200, True, 0

    def __init__(self):
        self.n = 0

    def picture(self):
        self.n += Camera.moving
        return np.full((self.h, self.w, 4), self.n * 7 % 250, np.uint8)

    def close(self):
        Camera.closed += 1


def wait(check, seconds=4):
    end = time.time() + seconds
    while not check() and time.time() < end:
        time.sleep(0.01)
    return check()


class ScreencastTests(unittest.TestCase):
    def setUp(self):
        Camera.moving, Camera.closed, self.locked = True, 0, False
        self.link = Link()
        self.cast = screencast.Screencast(self.link, Camera, lambda w, h: screencast.Encoder(w, h, 160), lambda: self.locked)
        self.on = {"phone_screen": True}
        p = mock.patch.object(screencast, "settings", self.on)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.stop)

    def stop(self):
        self.cast.ask("")
        thread = self.cast._thread
        if thread:
            thread.join(5)

    def test_nothing_is_filmed_until_the_phone_asks_and_it_stops_when_told(self):
        time.sleep(0.1)
        self.assertEqual(self.link.order, [])
        self.cast.ask(A)
        self.assertTrue(wait(lambda: len(self.link.order) > 3))
        self.stop()
        count = len(self.link.order)
        time.sleep(0.3)
        self.assertEqual(len(self.link.order), count)
        self.assertEqual(self.link.live, {})                       # and nothing is left behind
        self.assertEqual(Camera.closed, 1)
        self.assertEqual(self.link.j.notify.call_count, 2)         # the laptop said so, both times

    def test_it_stops_by_itself_when_the_phone_goes_quiet(self):
        with mock.patch.object(screencast, "LEASE", 0.4):
            self.cast.ask(A)
            thread = self.cast._thread
            self.assertTrue(wait(lambda: not thread.is_alive()))

    def test_the_pieces_are_playable_video_in_order(self):
        import av
        self.cast.ask(A)
        self.assertTrue(wait(lambda: len(self.link.order) > 5))
        self.stop()
        got = self.link.opened()
        self.assertEqual([n for _, n, _ in got], list(range(1, len(got) + 1)))
        decoder, pictures = av.CodecContext.create("h264", "r"), 0
        for _, _, body in got:
            self.assertEqual((body[:1], struct.unpack(">HH", body[1:5])), (b"V", (160, 100)))
            at = 5
            while at < len(body):
                size = struct.unpack(">I", body[at:at + 4])[0]
                pictures += len(decoder.decode(av.Packet(body[at + 4:at + 4 + size])))
                at += 4 + size
        self.assertGreater(pictures, 3)

    def test_every_picture_comes_out_at_once(self):
        encoder = screencast.Encoder(320, 200)
        rng = np.random.default_rng(1)
        for _ in range(5):                                         # none held back: that would be delay on the phone
            self.assertEqual(len(encoder.encode(rng.integers(0, 255, (200, 320, 4), np.uint8))), 1)

    def test_a_still_screen_sends_next_to_nothing(self):
        Camera.moving = False
        self.cast.ask(A)
        time.sleep(1.5)
        self.assertLess(len(self.link.order), 6)

    def test_a_new_session_starts_again_with_a_full_picture(self):
        self.cast.ask(A)
        self.assertTrue(wait(lambda: len(self.link.order) > 2))
        self.cast.ask(B)
        self.assertTrue(wait(lambda: any(s == B for s, *_ in self.link.opened())))
        first = next(x for x in self.link.opened() if x[0] == B)
        self.assertEqual(first[1], 1)
        self.assertIn(b"\x00\x00\x01\x67", first[2])               # starts with the video's own settings, so it can be played from here

    def test_locked_and_switched_off_only_send_a_note(self):
        self.locked = True
        self.cast.ask(A)
        self.assertTrue(wait(lambda: self.link.order))
        time.sleep(0.3)
        self.assertEqual([b[:1] for *_, b in self.link.opened()], [b"M"])
        self.stop()
        self.link.order.clear()
        self.locked, self.on["phone_screen"] = False, False
        self.cast.ask(B)
        self.assertTrue(wait(lambda: self.link.order))
        time.sleep(0.3)
        self.assertEqual([b[:1] for *_, b in self.link.opened()], [b"M"])

    def test_it_waits_for_a_phone_that_is_behind(self):
        with mock.patch.object(screencast, "BEHIND", 5):
            self.cast.ask(A)
            time.sleep(1.2)
            self.assertLessEqual(len(self.link.order), 6)
            self.cast.ask(A, got=len(self.link.order))
            before = len(self.link.order)
            self.assertTrue(wait(lambda: len(self.link.order) > before))

    def test_old_pieces_are_deleted(self):
        with mock.patch.object(screencast, "KEEP", 3):
            self.cast.ask(A)
            self.assertTrue(wait(lambda: len(self.link.order) > 8))
            self.assertLessEqual(len(self.link.live), 4)


class PhoneAsksTests(unittest.TestCase):
    def setUp(self):
        import base64
        self.link = phonelink.PhoneLink(mock.Mock(), {"db": "https://example.invalid", "key": base64.b64encode(KEY).decode()})
        self.link.live = mock.Mock()

    def message(self, key=KEY, age=0, **data):
        return {"m": phonelink.seal(key, {"ts": (time.time() - age) * 1000, **data}, "up")}

    def test_only_the_paired_phone_can_start_it_and_an_old_request_cannot(self):
        self.assertTrue(self.link.accept("1", self.message(view=A, got=4)))
        self.link.live.ask.assert_called_once_with(A, 4)
        self.assertFalse(self.link.accept("1", self.message(view=A)))                  # the same one again
        self.assertFalse(self.link.accept("2", self.message(view=A, age=500)))
        self.assertFalse(self.link.accept("3", self.message(key=bytes(32), view=A)))
        self.assertEqual(self.link.live.ask.call_count, 1)
        self.assertTrue(self.link.inbox.empty())                                       # never treated as something said

    def test_asking_for_the_screen_in_a_call(self):
        for text in ("show me my screen", "Jarvis, show me the laptop screen", "let me see my screen", "Can I see my screen?"):
            self.assertTrue(phonelink.SHOW.match(text), text)
        for text in ("what's on my screen", "show me my screen time", "lock the screen", "show me my emails"):
            self.assertFalse(phonelink.SHOW.match(text), text)


if __name__ == "__main__":
    unittest.main()
