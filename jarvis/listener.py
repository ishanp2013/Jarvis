"""Microphone loop: wake word -> capture until silence -> hand utterance to the brain.

One 16 kHz input stream feeds everything. The wake word stays armed while Jarvis is thinking or
speaking, so "Hey Jarvis" always interrupts. Muting closes the stream: the mic is then not open at all.
"""
import collections
import logging
import queue
import threading
import time

import numpy as np
import sounddevice as sd

from .config import settings
from .speech import FRAME, RATE

log = logging.getLogger("listener")


class Listener:
    def __init__(self, wake, on_utterance, on_wake, emit):
        self.wake, self.on_utterance, self.on_wake, self.emit = wake, on_utterance, on_wake, emit
        self.frames = queue.Queue(maxsize=200)
        self.stream = None
        self.mode = "idle"            # idle | listening
        self.listen_deadline = 0.0
        self.noise = 200.0             # the room's background RMS: what the quietest moments of the last 12 seconds sound like
        self.recent = collections.deque(maxlen=150)
        self.hold_noise = False        # True while Jarvis talks, so his own voice isn't learnt as room noise
        self.buf, self.speech_started, self.last_voice, self.voiced = [], False, 0.0, 0
        self.clock = 0.0               # audio time in seconds (robust to processing lag, unlike wall-clock)
        self.level = 0.0
        self.ptt, self.ptt_release = False, False   # True while a hold-to-talk key is being held
        self.wanted, self.heard = False, 0.0        # the mic should be open; when it last gave any sound
        self.turn, self.mic = threading.RLock(), threading.RLock()
        self._complained = self._last_level = self.quiet_until = 0.0
        threading.Thread(target=self._loop, daemon=True, name="listener").start()
        threading.Thread(target=self._watch, daemon=True, name="listener-watch").start()

    # -------- mic control
    def start(self):
        with self.mic:
            if self.stream:
                return
            error = self._open()
            self.wanted = not error
            if error:
                self.emit("mic", {"on": False, "error": error})
            else:
                self.emit("mic", {"on": True, "device": sd.query_devices(kind="input")["name"]})

    def _open(self):
        """Opens the mic. Returns what went wrong, or None."""
        stream = None
        try:
            stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME, callback=self._cb)
            stream.start()
        except Exception as e:
            if stream:
                stream.close(ignore_errors=True)
            return str(e) or "The microphone couldn't be opened."
        self.heard = time.time()
        self.stream = stream

    def stop(self):
        with self.mic:
            self.wanted = False
            self._close()
        self.mode, self.ptt = "idle", False
        self.emit("mic", {"on": False})

    def _close(self):
        stream, self.stream = self.stream, None
        if stream:
            try:
                stream.stop()
                stream.close()
            except sd.PortAudioError as e:      # its device is already gone
                log.info("closing the mic: %s", e)

    def _watch(self):
        """A headset that disconnects takes the mic with it: open whichever one Windows has now."""
        lost = False
        while True:
            time.sleep(1)
            try:
                lost = self._check_mic(lost)
            except Exception:
                log.exception("microphone check")

    def _check_mic(self, lost):
        if not self.wanted or (self.stream and self.stream.active and time.time() - self.heard < 3):
            return False
        with self.mic:
            if not self.wanted:
                return False
            if not lost:
                log.warning("the microphone stopped; opening it again")
                self._close()
                with self.turn:
                    if self.mode == "listening":      # what was being said is cut off
                        self.mode, self.ptt, self.buf = "idle", False, []
                        self.emit("state", {"state": "idle"})
            elif self.hold_noise:
                return True      # looking for new devices would cut off what he's saying
            else:
                sd.stop()
                sd._terminate()      # the list of devices is only read when this starts
                sd._initialize()
            error = self._open()
            if not error:
                self.emit("mic", {"on": True, "device": sd.query_devices(kind="input")["name"]})
                return False
        if not lost:
            self.emit("mic", {"on": False, "error": error})
        time.sleep(4)
        return True

    def _cb(self, indata, frames, t, status):
        self.heard = time.time()
        try:
            self.frames.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass  # if we fall behind, drop audio rather than lag further

    # -------- listening
    def listen_now(self, window=6.0):
        """Start capturing a command without the wake word (button press or follow-up turn)."""
        if not self.stream:
            return
        with self.turn:
            self._fresh()
            self.listen_deadline = self.clock + window
            self.mode = "listening"
        self.emit("state", {"state": "listening"})

    def _fresh(self):
        self.buf, self.speech_started, self.voiced, self.quiet_until = [], False, 0, 0.0
        self.hold_noise = False      # he has stopped talking when it's your turn

    def cancel_listen(self):
        with self.turn:
            self.mode = "idle"
            self.ptt = self.hold_noise = False

    def ptt_begin(self):
        """The talk key went down: record until it comes up (no silence timeout, no wake word)."""
        if not self.stream:
            return False
        with self.turn:
            self._fresh()
            self.ptt, self.ptt_release = True, False
            self.mode = "listening"
        self.emit("state", {"state": "listening"})
        return True

    def ptt_end(self):
        """The talk key came up: the loop sends what was recorded."""
        self.ptt_release = True

    def _loop(self):
        while True:
            frame = self.frames.get()
            try:
                self._hear(frame)
            except Exception:      # one bad moment must not leave him deaf
                self.mode, self.ptt = "idle", False
                if time.time() - self._complained > 60:
                    self._complained = time.time()
                    log.exception("listening")

    def _hear(self, frame):
        self.clock += len(frame) / RATE
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        self.level = rms
        now = time.time()
        if now - self._last_level > 0.1:
            self.emit("level", {"rms": min(1.0, rms / 4000)})
            self._last_level = now

        if self.mode == "idle":
            if not self.hold_noise:      # talking has gaps, so your own voice isn't taken for a noisy room
                self.recent.append(rms)
                if len(self.recent) >= 12:
                    self.noise = float(np.percentile(self.recent, 15))
            if self.wake and settings.get("input_mode", "wake_word") == "wake_word" and settings["wake_word_enabled"]:
                score = self.wake.score(frame)
                if score >= float(settings["wake_threshold"]):
                    self.wake.reset()
                    log.info("wake word %.2f", score)
                    self.on_wake()
                    self.listen_now(window=5.0)
                    self.quiet_until = self.clock + 0.35      # the chime
            return
        with self.turn:
            self._record(frame, rms)

    def _record(self, frame, rms):
        """Simple energy endpointing relative to the room's noise floor."""
        if self.mode != "listening":
            return
        threshold = max(self.noise * 2.5, 350)
        self.buf.append(frame)
        duration = len(self.buf) * FRAME / RATE
        if self.ptt:  # hold-to-talk: the key decides when you're done (or 30 s, so a stuck key can't record forever)
            if self.ptt_release or duration > 30:
                self._send() if duration >= 0.3 else self._give_up()
            return
        if rms > threshold and self.clock > self.quiet_until:
            self.voiced, self.last_voice = self.voiced + 1, self.clock
            self.speech_started = self.speech_started or self.voiced >= 3      # a click or a cough is shorter than a word
        elif not self.speech_started and self.clock > self.listen_deadline:
            self._send() if self.voiced >= 2 else self._give_up()      # perhaps a very short "no"
            return
        silence_ms = (self.clock - self.last_voice) * 1000 if self.speech_started else 0
        if (self.speech_started and silence_ms > settings["silence_end_ms"]) or duration > 15:
            self._send()

    def _give_up(self):
        self.buf, self.mode, self.ptt = [], "idle", False
        self.emit("state", {"state": "idle"})

    def _send(self):
        audio = np.concatenate(self.buf)
        self.buf, self.mode, self.ptt = [], "idle", False
        if self.wake:
            self.wake.reset()
        threading.Thread(target=self.on_utterance, args=(audio,), daemon=True).start()
