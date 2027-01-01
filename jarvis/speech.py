"""Speech: wake word (openWakeWord), speech-to-text (faster-whisper) and text-to-speech
(ElevenLabs / Microsoft Edge neural voices / offline Windows voice), with interruptible playback."""
import asyncio
import logging
import os
import queue
import re
import sys
import tempfile
import threading
import time
import types

import httpx
import miniaudio
import numpy as np
import sounddevice as sd

from .config import get_secret, settings

log = logging.getLogger("speech")
RATE = 16000
FRAME = 1280  # 80 ms, the frame size openWakeWord expects


# ---------------------------------------------------------------- wake word
WAKE_MODELS = {"hey_jarvis": "Hey Jarvis", "alexa": "Alexa", "hey_mycroft": "Hey Mycroft", "hey_rhasspy": "Hey Rhasspy"}


def wake_phrase():
    m = settings.get("wake_model") or "hey_jarvis"
    if m in WAKE_MODELS:
        return WAKE_MODELS[m]
    return settings.get("wake_phrase_label") or os.path.splitext(os.path.basename(m))[0].replace("_", " ").title()


class WakeWord:
    """openWakeWord detector. Built-in phrases, or your own model trained with openWakeWord's free
    training notebook (an .onnx file; see SETUP.md)."""

    def __init__(self, model=None):
        # openWakeWord imports scikit-learn only for training custom verifiers. Smart App Control
        # blocks sklearn's DLLs on this PC, so that import is stubbed out: detection doesn't need it.
        stub = types.ModuleType("openwakeword.custom_verifier_model")
        stub.train_custom_verifier = None
        sys.modules.setdefault("openwakeword.custom_verifier_model", stub)
        import openwakeword.utils
        from openwakeword.model import Model

        model = model or settings.get("wake_model") or "hey_jarvis"
        if model in WAKE_MODELS:
            openwakeword.utils.download_models(model_names=[model])
        elif not (os.path.isfile(model) and model.lower().endswith(".onnx")):
            raise RuntimeError(f"Wake word model not found: {model}. Pick an .onnx file trained with openWakeWord.")
        self.name = model
        self.model = Model(wakeword_models=[model], inference_framework="onnx")

    def score(self, frame: np.ndarray) -> float:
        return max(self.model.predict(frame).values())

    def reset(self):
        self.model.reset()


# ---------------------------------------------------------------- speech to text
_HALLUCINATIONS = {"", "you", "thank you.", "thanks for watching!", "thank you for watching.", "bye.", "."}

# Words the speech model keeps getting wrong, fixed only where the meaning is clear ("my Android phone" stays).
_MISHEARD = [
    (re.compile(r"\b(?:(?<!open )(?<!launch )(?<!start )android|and read|an read|on read)(?=\s+(?:messages?|chats?|texts?|emails?|mails?|notifications?)\b)", re.I), "unread"),
    # "cloud" is a real word ("cloud storage", "the cloud"), so it's only fixed where someone is addressed or opened
    (re.compile(r"\bcloud(?=\s+code\b)", re.I), "Claude"),
    (re.compile(r"\b(ask|tell|open|launch|start|close|use|call|talk to|speak to|go to|switch to|message|hey|ok|okay)\s+cloud\b"
                r"(?!\s+(?:storage|drive|backup|service|server|computing|ai|model|provider|account|sync|file|files|folder|gaming|game|save|hosting|console|function|kitchen)s?\b)",
                re.I), r"\1 Claude"),
]
_STT_HINT = ("Hey Jarvis, open Opera GX. Launch Discord. Open YouTube. Open Claude. Ask Claude to help. "
             "Do I have any unread messages on WhatsApp? Read my unread emails.")


def fix_misheard(text):
    for pattern, word in _MISHEARD:
        text = pattern.sub(word, text)
    return text


class STT:
    def __init__(self):
        self._model = None
        self._name = None
        self._lock = threading.Lock()

    def _load(self):
        name = settings["stt_model"]
        if self._model is None or self._name != name:
            from faster_whisper import WhisperModel
            opts = dict(device="cpu", compute_type="int8", cpu_threads=min(4, os.cpu_count() or 4))
            try:  # use the cached model so start-up works offline; download only the first time
                self._model = WhisperModel(name, local_files_only=True, **opts)
            except Exception:
                self._model = WhisperModel(name, **opts)
            self._name = name
        return self._model

    def warm(self):
        with self._lock:
            self._load()

    def transcribe(self, audio_int16: np.ndarray) -> str:
        with self._lock:
            model = self._load()
            audio = audio_int16.astype(np.float32) / 32768.0
            segs, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=False,
                                       condition_on_previous_text=False,
                                       initial_prompt=_STT_HINT)
            text = " ".join(s.text for s in segs if s.no_speech_prob < 0.6).strip()
        return "" if text.lower() in _HALLUCINATIONS else fix_misheard(text)


# ---------------------------------------------------------------- text to speech
def _trim(audio, rate, thresh=300, keep=0.06):
    """Drop the padded silence voices add at both ends; it otherwise adds ~1 s of dead air per reply."""
    loud = np.flatnonzero(np.abs(audio) > thresh)
    if not len(loud):
        return audio
    pad = int(keep * rate)
    return audio[max(0, loud[0] - pad): loud[-1] + pad]


def _decode_mp3(data: bytes):
    d = miniaudio.decode(data, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
    return _trim(np.frombuffer(d.samples, dtype=np.int16), 24000), 24000


def chime(volume=0.25):
    """Short two-tone acknowledgement played the instant the wake word is heard."""
    rate = 24000
    t = np.arange(int(rate * 0.09)) / rate
    tone = np.concatenate([np.sin(2 * np.pi * 880 * t), np.sin(2 * np.pi * 1320 * t)])
    env = np.minimum(1, np.minimum(np.arange(len(tone)), np.arange(len(tone))[::-1]) / 300)
    sd.play((tone * env * volume * 32767 * float(settings["tts_volume"])).astype(np.int16), rate)


def synth_edge(text):
    import edge_tts

    async def run():
        buf = bytearray()
        comm = edge_tts.Communicate(text, settings["edge_voice"], rate=settings["edge_rate"], pitch=settings["edge_pitch"])
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    data = asyncio.run(run())
    if not data:
        raise RuntimeError("Edge TTS returned no audio")
    return _decode_mp3(data)


def synth_elevenlabs(text):
    key, voice = get_secret("elevenlabs_api_key"), settings["elevenlabs_voice_id"]
    if not key or not voice:
        raise RuntimeError("ElevenLabs key or voice not set")
    r = _elevenlabs(
        "POST", f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_22050_32",
        headers={"xi-api-key": key},
        json={"text": text, "model_id": settings["elevenlabs_model"],
              "voice_settings": {"stability": settings["elevenlabs_stability"],
                                 "similarity_boost": settings["elevenlabs_similarity"],
                                 "style": settings["elevenlabs_style"]}},
        timeout=30,
    )
    return _decode_mp3(r.content)


def _elevenlabs(method, url, **kw):
    """One request to ElevenLabs. Whatever goes wrong is said in plain words."""
    try:
        r = httpx.request(method, url, **kw)
    except httpx.HTTPError:
        raise RuntimeError("I can't reach ElevenLabs. Check your internet connection.") from None
    if r.status_code == 200:
        return r
    said = r.text.lower()
    if "quota" in said or r.status_code == 402:
        raise RuntimeError("Your ElevenLabs credits are used up for now.")
    if "missing_permissions" in said:
        raise RuntimeError("Your ElevenLabs key isn't allowed to do that. Give it access to Text to Speech, Voices and User on elevenlabs.io.")
    raise RuntimeError({401: "ElevenLabs didn't accept your key. Check it and save it again.",
                        403: "ElevenLabs didn't accept your key. Check it and save it again.",
                        404: "ElevenLabs doesn't know that voice. Pick another one.",
                        429: "ElevenLabs is busy. Try again in a moment."}.get(
                            r.status_code, f"ElevenLabs isn't working right now (error {r.status_code})."))


_FISH_ID = re.compile(r"\b([0-9a-f]{32})\b", re.I)


def fish_voice_id(value):
    """The voice ID from a fish.audio link (fish.audio/m/<id>, ...?modelId=<id>) or the ID itself."""
    value = (value or "").strip()
    m = _FISH_ID.search(value)
    return m.group(1).lower() if m else value


def synth_fish(text):
    """Fish Audio (fish.audio). The free developer tier uses the s2.1-pro-free model."""
    key = get_secret("fish_api_key")
    if not key:
        raise RuntimeError("Fish Audio key not set")
    body = {"text": text, "format": "mp3", "mp3_bitrate": 64, "latency": "normal", "normalize": True}
    if voice := fish_voice_id(settings.get("fish_voice_id")):
        body["reference_id"] = voice
    speed = float(settings.get("fish_speed") or 1.0)
    if abs(speed - 1.0) > 0.01:
        body["prosody"] = {"speed": speed}
    r = httpx.post("https://api.fish.audio/v1/tts", json=body, timeout=30,
                   headers={"Authorization": f"Bearer {key}", "model": settings.get("fish_model") or "s2.1-pro-free"})
    if r.status_code != 200:
        why = {401: "the key was rejected", 402: "the free credits are used up"}.get(r.status_code, r.text[:150])
        raise RuntimeError(f"Fish Audio {r.status_code}: {why}")
    return _decode_mp3(r.content)


def synth_windows(text):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        fd, path = tempfile.mkstemp(prefix="jarvis_sapi_", suffix=".wav")      # its own file: two can speak at once
        os.close(fd)
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        for v in voice.GetVoices():
            if "809" in v.GetAttribute("Language").split(";") or "George" in v.GetDescription():
                voice.Voice = v
                break
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(path, 3)
        voice.AudioOutputStream = stream
        voice.Speak(text)
        stream.Close()
    finally:
        pythoncom.CoUninitialize()
    try:
        d = miniaudio.decode_file(path, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
    finally:
        os.remove(path)
    return _trim(np.frombuffer(d.samples, dtype=np.int16), 24000), 24000


# ---- offline neural voice (Kokoro): runs on this PC, no internet, no account. Natural British voices, close to the Edge neural ones.
KOKORO_VOICES = {   # voice id: label
    "bm_george": "George (British male, deep and calm)",
    "bm_lewis": "Lewis (British male, smooth)",
    "bm_daniel": "Daniel (British male, clear)",
    "bm_fable": "Fable (British male, storyteller)",
    "am_michael": "Michael (American male)",
    "bf_emma": "Emma (British female)",
}
_KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = {"kokoro-v1.0.int8.onnx": _KOKORO_BASE + "kokoro-v1.0.int8.onnx", "voices-v1.0.bin": _KOKORO_BASE + "voices-v1.0.bin"}   # about 115 MB together
_kokoro = []


def kokoro_dir():
    from .config import HOME
    d = HOME / "voices"
    d.mkdir(parents=True, exist_ok=True)
    return d


def kokoro_ready():
    return all((kokoro_dir() / name).exists() and (kokoro_dir() / name).stat().st_size > 1_000_000 for name in KOKORO_FILES)


def kokoro_download():
    """Download the offline voice model (about 115 MB, one time) into the Jarvis data folder."""
    for name, url in KOKORO_FILES.items():
        dest = kokoro_dir() / name
        if dest.exists() and dest.stat().st_size > 1_000_000:
            continue
        tmp = dest.with_suffix(dest.suffix + ".part")
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        tmp.replace(dest)
    return kokoro_ready()


def synth_kokoro(text):
    if not kokoro_ready():
        raise RuntimeError("The offline voice isn't downloaded yet (Settings -> Voice -> Download offline voice)")
    if not _kokoro:
        from kokoro_onnx import Kokoro
        _kokoro.append(Kokoro(str(kokoro_dir() / "kokoro-v1.0.int8.onnx"), str(kokoro_dir() / "voices-v1.0.bin")))
    voice = settings.get("kokoro_voice") or "bm_george"
    samples, rate = _kokoro[0].create(text, voice=voice, speed=float(settings.get("kokoro_speed") or 1.0),
                                      lang="en-gb" if voice.startswith("b") else "en-us")
    audio = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    return _trim(audio, rate), rate


PROVIDERS = {"elevenlabs": synth_elevenlabs, "fish": synth_fish, "edge": synth_edge, "windows": synth_windows, "kokoro": synth_kokoro}


def _elevenlabs_key():
    if not (key := get_secret("elevenlabs_api_key")):
        raise RuntimeError("Save your ElevenLabs key first.")
    return key


def elevenlabs_voices():
    r = _elevenlabs("GET", "https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": _elevenlabs_key()}, timeout=15)
    return [{"id": v["voice_id"], "name": v["name"], "labels": v.get("labels", {})} for v in r.json()["voices"]]


def elevenlabs_usage():
    r = _elevenlabs("GET", "https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": _elevenlabs_key()}, timeout=15)
    j = r.json()
    return {"tier": j.get("tier"), "used": j.get("character_count"), "limit": j.get("character_limit")}


def _sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    out, cur = [], ""
    for p in parts:  # merge very short fragments so speech doesn't sound choppy
        cur = f"{cur} {p}".strip()
        if len(cur) > 40:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


class SentenceStream:
    """Collects an AI reply as it arrives and hands out whole sentences to the Speaker.

    The last sentence is held back until finish(), so a closing touch (", sir.") can be added to it."""

    def __init__(self):
        self._q = queue.Queue()
        self._buf = ""
        self._ready = []
        self.text = ""
        self.started = False

    def feed(self, delta):
        if not delta:
            return
        self.text += delta
        self._buf += delta
        parts = re.split(r"(?<=[.!?])\s+", self._buf)
        self._buf = parts.pop()  # unfinished
        for p in parts:
            self._ready.append(p)
        # keep one finished sentence back; release the rest once they're long enough to sound natural
        while len(self._ready) > 1:
            first = self._ready.pop(0)
            if len(first) < 40 and self._ready:
                self._ready[0] = f"{first} {self._ready[0]}"
                continue
            self.started = True
            self._q.put(first)

    def finish(self, final_touch=None):
        """final_touch(last_sentence) may rewrite the last sentence before it's spoken."""
        rest = " ".join(x for x in self._ready + [self._buf.strip()] if x).strip()
        self._ready, self._buf = [], ""
        if rest:
            self._q.put(final_touch(rest) if final_touch else rest)
        self._q.put(None)

    def __iter__(self):
        while (s := self._q.get()) is not None:
            yield s


class Speaker:
    """Synthesises sentence by sentence and plays while the next one renders; stop() is instant."""

    def __init__(self, on_state, on_error, on_level=None, on_line=None):
        self.on_state, self.on_error = on_state, on_error
        self.on_level = on_level or (lambda v: None)  # 0..1 loudness of what's being said, ~20 times a second
        self.on_line = on_line or (lambda text, seconds: None)   # each sentence as it starts playing, for captions
        self._gen = 0
        self._speaking = threading.Event()
        self._lock = threading.Lock()
        self._resting, self._warned = {}, {}      # voices that just failed: (name, its key and voice) -> until when; when you were told

    @property
    def speaking(self):
        return self._speaking.is_set()

    def stop(self):
        with self._lock:
            self._gen += 1
            gen = self._gen
        sd.stop()
        self._speaking.clear()
        return gen

    def say(self, text, block=False):
        """Speak text. text may also be an iterable of sentences that is still being written (a
        SentenceStream): speaking starts with the first sentence."""
        gen = self.stop()
        t = threading.Thread(target=self._run, args=(text, gen), daemon=True)
        t.start()
        if block:
            t.join()

    def _synth(self, sentence):
        if not re.search(r"\w", sentence):
            return None      # only punctuation: nothing to say
        # the chosen voice first; if it fails, the offline neural voice is tried before Edge's online one
        chosen = settings["tts_provider"]
        order = [chosen] + [p for p in ("kokoro", "edge", "windows") if p != chosen and (p != "kokoro" or kokoro_ready())]
        ids = {n: (n, get_secret(f"{n}_api_key"), settings.get(f"{n}_voice_id")) if n in ("elevenlabs", "fish") else (n,) for n in order}
        rested = [n for n in order if self._resting.get(ids[n], 0) > time.time()]      # it failed a moment ago: not again for every sentence
        for name in [n for n in order if n not in rested] + rested:
            try:
                out = PROVIDERS[name](sentence)
                self._resting.pop(ids[name], None)
                return out
            except Exception as e:
                log.warning("TTS %s failed: %s", name, e)
                self._resting[ids[name]] = time.time() + 60
                if time.time() - self._warned.get(ids[name], 0) > 600:
                    self._warned[ids[name]] = time.time()
                    self.on_error(f"Voice '{name}' failed, falling back: {str(e)[:120]}")
        return None

    def _run(self, text, gen):
        q = queue.Queue(maxsize=2)

        def hand_over(item):
            while gen == self._gen:      # after stop() nobody takes it any more
                try:
                    return q.put(item, timeout=0.2)
                except queue.Full:
                    pass

        def produce():
            for s in (_sentences(text) if isinstance(text, str) else text):
                if gen != self._gen:
                    break
                made = self._synth(s)
                hand_over(made and (s, made))
            hand_over(StopIteration)

        with self._lock:
            if gen != self._gen:
                return
            self._speaking.set()
        threading.Thread(target=produce, daemon=True).start()
        self.on_state(True)
        try:
            while gen == self._gen:
                try:
                    item = q.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is StopIteration:
                    break
                if item is None:
                    continue
                sentence, (audio, rate) = item
                with self._lock:
                    if gen != self._gen:
                        break
                    sd.play((audio * float(settings["tts_volume"])).astype(np.int16), rate)
                self.on_line(sentence, len(audio) / rate)
                started = time.time()
                # wait in small steps so stop() takes effect within ~50 ms, reporting loudness for the orb
                stream = sd.get_stream()
                while stream.active and gen == self._gen:
                    i = int((time.time() - started) * rate)
                    chunk = audio[i:i + rate // 20].astype(np.float32)
                    self.on_level(min(1.0, float(np.sqrt(np.mean(chunk ** 2))) / 6000) if len(chunk) else 0.0)
                    sd.sleep(50)
                self.on_level(0.0)
        except Exception as e:
            self.on_error(f"Audio playback failed: {e}")
        finally:
            if gen == self._gen:
                self._speaking.clear()
                self.on_state(False)
