"""See the laptop's screen live on the phone, from the Jarvis app.

Only while the app is showing it: the phone asks every few seconds, and when it stops asking the video stops. The screen becomes
ordinary H.264 video, is scrambled with the key the phone got over the cable (so Google carries only noise), and goes through the
same private Firebase database as the calls, in a place only that phone may read. Nothing is saved: a piece is deleted seconds after
it is sent. A still screen sends almost nothing."""
import base64
import fractions
import json
import logging
import os
import struct
import threading
import time

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import computer, eyes
from .config import settings

log = logging.getLogger("screencast")
WIDTH = 1600                 # pixels across; text stays readable when you zoom in
FPS = 12
LEASE = 12                   # seconds without a word from the phone before the video stops
KEEP = 40                    # pieces left in the database for a phone that is a little behind
BEHIND = 60                  # pieces the phone may be behind before the laptop waits for it
MAX_PIECE = 700_000          # bytes


def seal(key, body):
    iv = os.urandom(12)
    return base64.b64encode(iv + AESGCM(key).encrypt(iv, body, b"screen")).decode()


def video(width, height, frames):
    """One piece: V, the size, then each frame with its length in front."""
    return b"V" + struct.pack(">HH", width, height) + b"".join(struct.pack(">I", len(f)) + f for f in frames)


class Camera:
    """The main screen as RGB pictures, with the mouse pointer drawn on."""

    def __init__(self):
        import win32api
        import win32con
        import win32gui
        import win32ui
        eyes.real_pixels()
        self.w, self.h = win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)
        self._gui, self._copy = win32gui, win32con.SRCCOPY
        self._src = win32gui.GetDC(0)
        self._from = win32ui.CreateDCFromHandle(self._src)
        self._dc = self._from.CreateCompatibleDC()
        self._bmp = win32ui.CreateBitmap()
        self._bmp.CreateCompatibleBitmap(self._from, self.w, self.h)
        self._dc.SelectObject(self._bmp)

    def picture(self):
        self._dc.BitBlt((0, 0), (self.w, self.h), self._from, (0, 0), self._copy)
        try:
            showing, cursor, (x, y) = self._gui.GetCursorInfo()
            if showing and cursor:
                _, hx, hy, mask, colour = self._gui.GetIconInfo(cursor)
                for b in (mask, colour):
                    if b:
                        b.close() if hasattr(b, "close") else self._gui.DeleteObject(b)
                self._gui.DrawIconEx(self._dc.GetSafeHdc(), x - hx, y - hy, cursor, 0, 0, 0, None, 3)
        except Exception:
            pass                                 # no pointer in the picture, then
        return np.frombuffer(self._bmp.GetBitmapBits(True), dtype=np.uint8).reshape(self.h, self.w, 4)

    def close(self):
        self._gui.DeleteObject(self._bmp.GetHandle())
        self._dc.DeleteDC()
        self._from.DeleteDC()
        self._gui.ReleaseDC(0, self._src)


class Encoder:
    def __init__(self, w, h, width=WIDTH):
        import av
        self._av = av
        self.width = min(width, w) // 2 * 2
        self.height = h * self.width // w // 2 * 2
        c = av.CodecContext.create("libx264", "w")
        c.width, c.height, c.pix_fmt, c.framerate = self.width, self.height, "yuv420p", FPS
        c.time_base = fractions.Fraction(1, 1000)
        c.options = {"preset": "superfast", "tune": "zerolatency", "profile": "baseline", "crf": "26", "maxrate": "1300k", "bufsize": "1300k",
                     "g": "100000", "x264-params": "repeat-headers=1:threads=1"}
        self._c, self._n = c, 0                  # one thread: more would hold frames back to work on several at once

    def encode(self, bgra):
        f = self._av.VideoFrame.from_ndarray(np.ascontiguousarray(bgra), "bgra").reformat(self.width, self.height, "yuv420p")
        self._n += 1
        f.pts = self._n * 1000 // FPS
        return [bytes(p) for p in self._c.encode(f)]


class Screencast:
    """One viewer at a time: the paired phone."""

    def __init__(self, link, camera=Camera, encoder=Encoder, locked=computer.locked):
        self.link = link                         # phonelink.PhoneLink
        self._make = camera, encoder
        self._locked = locked
        self._lock = threading.Lock()
        self.session = ""
        self.until, self.got = 0.0, 0
        self._thread = None

    @property
    def watching(self):
        return bool(self.session) and time.time() < self.until

    def ask(self, session, got=0):
        """The phone says it's watching (again), or, with an empty session, that it stopped."""
        session = "".join(ch for ch in str(session) if ch in "0123456789abcdef")[:16]
        with self._lock:
            if len(session) != 16:
                self.until = 0
                return
            if session != self.session:
                self.session, self.got = session, 0
            self.got = max(self.got, int(got or 0))
            self.until = time.time() + LEASE
            if not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._run, daemon=True, name="screencast")
                self._thread.start()

    # ---------- the loop
    def _run(self):
        self._tell("Your phone is watching this screen.")
        started, sent = time.time(), 0
        try:
            while True:
                with self._lock:
                    if not self.watching:
                        self._thread = None
                        break
                    session = self.session
                sent += self._show(session)
        except Exception as e:
            log.warning("the live screen stopped: %s %s", type(e).__name__, str(e)[:100])
        finally:
            try:
                self.link.call("DELETE", "status/live")
            except Exception:
                pass
            log.info("live screen: %d s, %d KB", time.time() - started, sent // 1024)
            self._tell("Your phone stopped watching this screen.")

    def _tell(self, text):
        try:
            self.link.j.notify(text)
        except Exception:
            pass

    def _show(self, session):
        """Show the screen to one viewing session until it ends. Returns the bytes sent."""
        self.link.call("DELETE", "status/live")
        n, total = 0, 0

        def put(body):
            nonlocal n, total
            n += 1
            piece = {f"{n:07d}": seal(self.link.key, session.encode() + struct.pack(">I", n) + body)}
            if n > KEEP:
                piece[f"{n - KEEP:07d}"] = None
            for attempt in range(3):
                try:
                    self.link.call("PATCH", f"status/live/{session}", piece, quiet=True)
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(0.4)
            total += len(piece[f"{n:07d}"])

        if not settings.get("phone_screen", True):
            told = 0.0
            while self.watching and self.session == session:
                if time.time() - told > 5:
                    put(b"M" + "The live screen is switched off in Jarvis's settings on the laptop.".encode())
                    told = time.time()
                time.sleep(0.3)
            return total

        make_camera, make_encoder = self._make
        camera, frames, wake, was_locked, told = None, [], threading.Condition(), False, 0.0
        ended, trouble = threading.Event(), []

        def film():
            """Take and encode pictures; the sending loop picks them up as fast as the internet allows."""
            nonlocal camera
            try:
                camera = make_camera()
                encoder = make_encoder(camera.w, camera.h)
                last, still, latest = None, 0, 0.0
                while not ended.is_set():
                    began = time.time()
                    with wake:
                        full = sum(map(len, frames)) > MAX_PIECE or len(frames) >= FPS       # the internet is slower than the screen
                    if not full and not self._locked():
                        picture = camera.picture()
                        small = picture[::4, ::4, 1]
                        changed = last is None or not np.array_equal(small, last)
                        still = 0 if changed else still + 1
                        # a few more after it stops moving sharpen the picture; then one now and then
                        if changed or still in (2, 5, 9) or began - latest > 2:
                            last, latest = small.copy(), began
                            with wake:
                                frames.extend(encoder.encode(picture))
                                self.size = encoder.width, encoder.height
                                wake.notify()
                    ended.wait(max(0.005, 1 / FPS - (time.time() - began)))
            except Exception as e:
                trouble.append(e)
            finally:
                if camera:
                    camera.close()

        filming = threading.Thread(target=film, daemon=True, name="screencast-film")
        filming.start()
        try:
            while self.watching and self.session == session:
                if trouble:
                    raise trouble[0]
                now_locked = self._locked()
                if now_locked != was_locked or now_locked and time.time() - told > 5:       # said again so the phone knows we're here
                    told = time.time()
                    put(b"M" + (b"The laptop is locked, so there's nothing to see." if now_locked else b""))
                was_locked = now_locked
                if n - self.got > BEHIND:
                    time.sleep(0.1)
                    continue
                with wake:
                    if not frames:
                        wake.wait(0.5)
                    ready, frames[:] = list(frames), []
                if ready:
                    put(video(*self.size, ready))
        finally:
            ended.set()
            filming.join(3)
        return total
