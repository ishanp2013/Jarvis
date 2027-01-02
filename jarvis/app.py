"""Jarvis desktop app: wires the mic, brain, voice and dashboard together."""
import json
import logging
import os
import re
import sys
import threading
import time
import webbrowser
from pathlib import Path

import subprocess

import psutil
import webview

from . import ai, autostart, botintro, config, fresh, personality, phonelink, power, preview, providers, speech, storage, team, videos
from . import brain as brain_module
from .agent.core import Agent
from .agent.worker import Worker
from .brain import Brain
from .config import secret_status, settings
from .discord_assistant import Assistant as DiscordAssistant
from .focus import Focus, clean_list, domain_of
from . import hotkey
from .listener import Listener
from .storage import Store, setup_logging
from .tools import (discord, gamemode, games, github, google, home, instagram, microsoft, notion, outlook_classic, phone, routines, slack,
                    telegram, vacuum, whatsapp)
from .tools import windows as win

log = logging.getLogger("app")
ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui" / "index.html"
OVERLAY = ROOT / "ui" / "overlay.html"
OVERLAY_TITLE = "Jarvis Orb"
OVERLAY_SIZE = 200  # pywebview won't make a window narrower than 200
OVERLAY_EVENTS = {"state", "level", "voice_level", "mic", "game_mode", "wake"}

# Token-based connections: secret name, a check that returns who you're connected as, the on/off setting.
SERVICES = {
    "notion": ("notion_token", notion.whoami, "notion_enabled"),
    "slack": ("slack_bot_token", slack.whoami, "slack_enabled"),
    "telegram": ("telegram_bot_token", telegram.whoami, "telegram_enabled"),
    "home": ("home_token", home.whoami, "home_enabled"),
}


class Jarvis:
    def __init__(self):
        self.window = None
        self.on_event = None  # browser mode's event fan-out (web.py)
        self.store = Store()
        self.state = "starting"
        self.voice_turn = False
        self.listener = None
        self.stt = speech.STT()
        self.speaker = speech.Speaker(self._on_speaking, lambda m: self.emit("warning", {"text": m}),
                                      lambda v: self.emit("voice_level", {"rms": round(v, 3)}),
                                      lambda text, seconds: self.emit("voice_line", {"text": text, "seconds": round(seconds, 2)}))
        self.brain = Brain(self.store, self.emit, self.speak, lambda: self.listener)
        self._seen = {}     # work -> when it was first noticed, for things that don't record their own start
        self.brain.is_speaking = lambda: self.speaker.speaking
        self.focus = Focus(judge=lambda system, prompt: ai.complete(system, prompt, kind="chat", max_tokens=200),
                           say=lambda text: self.speak(text), notify=self.notify)
        self.brain.focus = self.focus
        self.dc_assistant = DiscordAssistant(notify=self.notify, log_event=lambda text: self.store.log("discord", text))
        self.dc_assistant.focus = self.focus
        self.brain.dc_assistant = self.dc_assistant
        self.focus.on_start = self._focus_started
        self.focus.on_finish = self._focus_finished
        self.brain.set_game_mode = lambda on: self.set_game_mode(on)
        self.brain.quit_app = lambda restart=False: self.quit_app(restart)
        self.brain.expect_voice = lambda: setattr(self, "voice_turn", True)
        threading.Thread(target=self.brain.builder.restore, daemon=True).start()   # cards for changes still waiting
        threading.Thread(target=self._watch_doing, daemon=True, name="doing").start()
        threading.Thread(target=self.brain.watch_updates, daemon=True, name="updates").start()
        self.worker = Worker(self.store, self.notify)
        self.agent = Agent(self.store, self.notify, self._reply_card, self._agent_paused, self._auto_prepare)
        self.brain.worker = self.worker
        self.brain.briefing_fn = lambda: self.give_briefing("asked", speak=False)["spoken"]  # the brain speaks it
        self.brain.agent = self.agent
        brain_module._AGENT[0] = self.agent  # for the AI's task tools
        brain_module._WORKER[0] = self.worker
        self.ready = {"wake": False, "stt": False}
        self.game_mode, self._game_auto, self._game_off_checks = False, False, 0
        self._game_name, self._game_left = "", ("", [])   # the game in front; the game you switched game mode off for, and its processes
        self._mic_lock, self._mic_paused = threading.Lock(), False   # paused: game mode has the mic off
        self.overlay = None        # pywebview window (desktop mode) or subprocess (browser mode)
        self.api = None
        self.port = None           # the local server's port
        self.awake = None          # power.KeepAwake once booted
        self.phone = None          # phonelink.PhoneLink once a phone is paired

    # ---------- events to the UI
    def doing(self):
        brain, now, rows = self.brain, time.time(), []      # (key, what, detail, started or None)
        for ident, (text, at) in list(brain.handling.items()):
            who = brain._working
            rows.append((("ask", ident, at), f"Answering: {text}", who.title() if who else "thinking", at))
        for j in (brain.jobs.active() if brain.jobs else []):
            rows.append((("job", j["id"]), j["title"], "waiting" if j["state"] == "queued" else j.get("step") or j["kind"], j["started"]))
        if brain.builder and brain.builder.busy:
            for j in self.store.jobs(states=("queued", "running"), limit=10):
                if j["kind"] == "builder":
                    d = j.get("data") or {}
                    rows.append((("builder", j["id"]), f"Changing myself: {d.get('request', '')}", j.get("step") or "starting", j["created"]))
        for key in list(videos._busy):
            rows.append((("post", key), f"Posting video {key[1]} to Instagram", "uploading", videos.since.get(key)))
        if getattr(getattr(self, "agent", None), "running", False):
            rows.append((("check",), "Checking messages and school work", "", None))
        current = getattr(getattr(self, "worker", None), "current", None)
        if current:
            rows.append((("make", str(current)[:80]), "Preparing a document", "", None))
        self._seen = {key: self._seen.get(key, now) for key, *_ in rows}
        return [{"title": str(what)[:60], "detail": str(detail)[:24], "seconds": int(now - (at or self._seen[key]))}
                for key, what, detail, at in rows]

    def _watch_doing(self):
        while True:         # so the timers are right even if the cockpit is opened later
            try:
                self.doing()
            except Exception:
                log.debug("doing", exc_info=True)
            time.sleep(2)

    def emit(self, kind, data=None):
        if kind == "state":
            self.state = data["state"]
        if kind == "activity":
            self.store.log("activity", data.get("text", ""))
        if kind == "call_me":
            if not _quiet_hours():
                phonelink.call_me(data["text"])
            return
        if self.on_event:
            self.on_event(kind, data)
        if getattr(self, "phone", None):
            self.phone.on_event(kind, data)
        js = f"window.onJarvis && window.onJarvis({json.dumps(kind)}, {json.dumps(data, default=str)})"
        for w in (self.window, self.overlay if kind in OVERLAY_EVENTS and isinstance(self.overlay, webview.Window) else None):
            if w:
                try:
                    w.evaluate_js(js)
                except Exception:
                    pass

    # ---------- the agent's voice: dashboard, phone, and a spoken line if you're here
    def notify(self, text, important=False):
        self.emit("notification", {"text": text, "important": important, "ts": time.time()})
        self.store.log("notify", text)
        if not important:
            return
        out = settings.get("user_out")
        if out:
            self.emit("call_me", {"text": text})
        if not out and not self.game_mode and not self.focus.active and _user_present() and not _quiet_hours() and self.state == "idle":
            self.emit("state", {"state": "speaking"})
            self.speaker.say(self.brain._address(text))
        try:  # also on the phone, through KDE Connect, when it's reachable
            if phone.cli() and any(d["reachable"] for d in phone.devices()):
                phone.ping("Jarvis: " + text)
        except Exception:
            pass

    # ---------- focus mode and the Discord assistant go together
    def _focus_started(self):
        """Focus mode switches the JARVIS bot on (if you asked for that and it isn't already on); it is switched off again afterwards."""
        if not settings.get("focus_discord_assistant", True) or not config.get_secret("discord_bot_token"):
            return
        if not settings.get("discord_assistant_enabled"):
            settings.update({"discord_assistant_enabled": True, "discord_assistant_auto": True})
            self.dc_assistant.start()
            self.store.log("discord", "Discord assistant switched on by focus mode")
        if settings.get("focus_tell_friends", True):
            s = self.focus.session or {}
            minutes = max(1, round((s.get("ends_at", time.time()) - s.get("started", time.time())) / 60)) if s else int(settings.get("focus_minutes") or 45)
            threading.Thread(target=self._tell_friends, args=(minutes,), daemon=True, name="tell-friends").start()

    def _tell_friends(self, minutes):
        """The JARVIS bot messages your saved friends that you're studying and how to reach it; you get a summary card."""
        try:
            res = self.dc_assistant.announce_study(minutes)
        except Exception:
            log.exception("study announcement")
            return
        from .discord_assistant import announcement_summary
        text = announcement_summary(res)
        if text:
            self.notify(text)
        self.store.log("discord", f"Study-mode announcement: sent {len(res['sent'])}, skipped {len(res['skipped'])}")

    def _focus_finished(self):
        if settings.get("discord_assistant_auto"):
            settings.update({"discord_assistant_enabled": False, "discord_assistant_auto": False})
            self.dc_assistant.stop()
            self.store.log("discord", "Discord assistant switched off: focus mode is over")

    # ---------- the welcome-back briefing
    def briefing(self, since=None):
        from .agent import briefing as brief
        from .brain import calendar as cal
        if since is None:
            last = settings.get("last_briefing") or 0
            since = last if time.time() - last < 24 * 3600 else time.time() - 24 * 3600
        def events():  # the calendar is slow to ask; five minutes old is fresh enough
            cache = getattr(self, "_cal_cache", (0, None))
            if time.time() - cache[0] > 300:
                self._cal_cache = cache = (time.time(), cal().events(2))
            return cache[1]
        b = brief.compose(self.store, self.agent, self.worker, since=since, pending=len(self.brain.pending),
                          calendar=events)
        if line := instagram.brief_line():
            b["spoken"] = f"{b['spoken']} {line}"
        return b

    def give_briefing(self, reason="asked", speak=True):
        b = self.briefing()
        settings.update({"last_briefing": time.time()})
        self.emit("briefing", b)
        self.store.log("briefing", f"Briefing ({reason}): {b['spoken'][:300]}")
        if reason != "asked" and b["empty"]:
            return b  # came back to nothing new: show it, but don't talk
        if speak and settings.get("briefing_speak", True) and not self.game_mode and not self.focus.active and not _quiet_hours():
            self.emit("state", {"state": "speaking"})
            self.speaker.say(self.brain._address(b["spoken"]))
        return b

    def _watch_presence(self):
        """Notices when you come back (no keyboard or mouse for a while, then activity) and briefs you."""
        time.sleep(90)  # after starting up, give a briefing once things have settled
        try:
            if settings.get("briefing_enabled", True) and time.time() - (settings.get("last_briefing") or 0) > 3 * 3600:
                if _idle_seconds() < 120:
                    self.give_briefing("startup")
        except Exception:
            log.exception("startup briefing")
        away = False
        while True:
            time.sleep(10)
            try:
                idle = _idle_seconds()
                if idle >= int(settings.get("briefing_away_min") or 30) * 60:
                    away = True
                elif away and idle < 15:
                    away = False
                    if settings.get("briefing_enabled", True):
                        self.give_briefing("returned")
            except Exception:
                log.exception("presence")

    def _auto_prepare(self, task):
        """Scholar found an assignment: hand it to Forge to prepare a draft."""
        if settings.get("agent_auto_prepare", True) and task and self.worker.queue_task(task):
            hid = self.store.add_handoff("scholar", "forge", f"Prepare {task['title']}")
            self.store.log("handoff", f"Scholar handed {task['title']} to Forge", "scholar")
            self.emit("handoff", {"from": "scholar", "to": "forge", "what": f"Prepare {task['title']}", "status": "working", "id": hid})

    def _reply_card(self, item, text):
        self.brain._request_approval("email_reply", {"id": item["ext_id"], "body": text})

    def _agent_paused(self):
        if self.game_mode:
            return "game mode is on"
        b = power.battery()
        if b and not b["plugged"] and b["percent"] < 20:
            return "battery below 20%"
        return None

    # ---------- the microphone: open all the time for the wake word, but only while you talk with press-and-talk
    @staticmethod
    def _mic_always():
        return settings.get("input_mode") != "push_to_talk"

    def mic_ready(self):
        """True if he can hear you: the mic is open, or press-and-talk will open it."""
        if not self.listener:
            return False
        return bool(self.listener.stream) or (not self._mic_always() and bool(settings["mic_enabled"]) and not self._mic_paused)

    def sync_mic(self):
        """Opens or closes the mic to match the settings."""
        if self.listener:
            with self._mic_lock:
                if settings["mic_enabled"] and self._mic_always() and not self._mic_paused:
                    self.listener.start()
                else:
                    self.listener.stop()

    def _mic_turn(self, begin):
        """Runs begin() (which starts a recording) with the mic open. With press-and-talk it closes again afterwards."""
        if not self.mic_ready():
            return False
        with self._mic_lock:
            self.listener.start()
            if not self.listener.stream:
                return False
            begin()
        if not self._mic_always():
            threading.Thread(target=self._mic_rest, daemon=True, name="mic-rest").start()
        return True

    def _mic_rest(self):
        end = time.time() + 45        # longer than any recording
        while self.listener.mode == "listening" and time.time() < end:
            time.sleep(0.05)
        with self._mic_lock:
            if self.listener.stream and not self._mic_always() and (self.listener.mode == "idle" or time.time() >= end):
                self.listener.stop()

    def _from_listener(self, kind, data=None):
        if kind == "mic" and not data.get("error"):
            data = {**data, "on": data["on"] or self.mic_ready()}    # closed between two presses isn't switched off
        self.emit(kind, data)

    # ---------- game mode: stop listening for the wake word while a game runs
    def set_game_mode(self, on, auto=False, game=""):
        if on == self.game_mode:
            self._game_auto = self._game_auto and auto
            return "Game mode is already " + ("on." if on else "off.")
        self.game_mode, self._game_auto, self._game_off_checks = on, auto and on, 0
        if not auto:         # switched off by you while the game runs: it stays off until that game has closed
            self._game_left = ("", []) if on else (self._game_name, _processes(self._game_name))
        self._mic_paused = on
        self.sync_mic()
        self.emit("game_mode", {"on": on, "auto": auto, "game": game})
        self.store.log("settings", f"Game mode {'on' if on else 'off'}" + (f" ({game} detected)" if game else ""))
        if on:
            return ("Game mode on. I've stopped listening so your game runs smoothly. "
                    + ("I'll come back when you close it." if auto else "Type game mode off, or press the Game mode chip, to bring me back."))
        return "Game mode off. Listening again." if self.mic_ready() else "Game mode off."

    def _check_game(self):
        if not settings.get("game_mode_auto", True):
            return
        playing, name = gamemode.detect()
        left, running = self._game_left
        if left and not any(p.is_running() for p in running):
            self._game_left = left, running = "", []
        if playing:
            self._game_name = name
        if playing and not self.game_mode and name != left:
            self.set_game_mode(True, auto=True, game=name)
        elif not playing and self.game_mode and self._game_auto:
            self._game_off_checks += 1
            if self._game_off_checks >= 2:  # ~6 s outside the game, so a quick alt-tab doesn't wake the mic
                self.set_game_mode(False, auto=True)
        else:
            self._game_off_checks = 0

    # ---------- floating orb
    def overlay_on(self):
        """Is the orb really there? Its little process can end without being asked to."""
        if isinstance(self.overlay, subprocess.Popen) and self.overlay.poll() is not None:
            self.overlay = None
        return bool(self.overlay)

    def show_overlay(self, on):
        if on == self.overlay_on():
            return
        if not on:
            o, self.overlay = self.overlay, None
            try:
                o.destroy() if isinstance(o, webview.Window) else o.terminate()
            except Exception:
                pass
            return
        x, y = _overlay_corner()
        if self.window:  # desktop mode: a second window in this process
            self.overlay = webview.create_window(OVERLAY_TITLE, str(OVERLAY), js_api=self.api, width=OVERLAY_SIZE,
                                                 height=OVERLAY_SIZE, x=x, y=y, frameless=True, on_top=True,
                                                 transparent=True, easy_drag=True, resizable=False,
                                                 min_size=(OVERLAY_SIZE, OVERLAY_SIZE), background_color="#090603")
            orb = self.overlay

            def closed():
                if self.overlay is orb:
                    self.overlay = None
            orb.events.closed += closed
            orb.events.shown += lambda: threading.Thread(target=_round_window, daemon=True).start()
        elif self.port:  # browser mode: a small helper process showing the same page from the local server
            self.overlay = subprocess.Popen([sys.executable, "-m", "jarvis", "--overlay", str(self.port), str(x), str(y),
                                             str(os.getpid())],
                                            cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW)

    # ---------- closing and restarting Jarvis itself ("close yourself", the Restart button)
    def quit_app(self, restart=False):
        """Say a short goodbye in the current personality, then close Jarvis completely (or restart it). Returns what to say."""
        mode = settings.get("personality")
        if self.focus.active and self.focus.session.get("strict"):   # closing Jarvis would be an easy way out of strict focus mode
            return "Strict focus mode is on, so I won't close. Finish your session, or end it with your passkey."
        threading.Thread(target=self._shutdown, args=(restart,), daemon=True, name="shutdown").start()
        return personality.restarting(mode) if restart else personality.goodbye(mode)

    def _shutdown(self, restart):
        time.sleep(1.3)                       # let the goodbye start
        t = time.time()
        while self.speaker.speaking and time.time() - t < 9:
            time.sleep(0.2)
        time.sleep(0.4)
        others = _jarvis_procs()
        if restart:                           # a small helper waits for this process to end, then starts a fresh one
            args = [_pythonw(), "-W", "ignore", "-m", "jarvis", "--restart-core", str(os.getpid()), "--port", str(self.port or 8765)]
            if any(kind == "dashboard" for _, kind in others):
                args.append("--reopen")
            subprocess.Popen(args, cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)
        for p, kind in others:                # the dashboard window, the orb: every part of Jarvis except the helper
            if kind != "helper":
                try:
                    p.terminate()
                except psutil.Error:
                    pass
        log.info("closing Jarvis (%s)", "restart" if restart else "quit")
        os._exit(0)

    def show_dashboard(self):
        """Opens (or brings forward) the dashboard window, a separate small process."""
        if self.port:
            subprocess.Popen([_pythonw(), "-W", "ignore", "-m", "jarvis", "--window", "--port", str(self.port)],
                             cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW)

    # ---------- startup
    def boot(self):
        try:
            wake = speech.WakeWord()
            self.ready["wake"] = True
        except Exception as e:
            log.exception("wake word init")
            self.emit("warning", {"text": f"Wake word unavailable: {e}. The talk key and the Talk button still work."})
            wake = NoWakeWord()
        self.listener = Listener(wake, self._on_utterance, self._on_wake, self._from_listener)
        self.sync_mic()
        self.hold_to_talk = hotkey.HoldToTalk(lambda: settings.get("ptt_key"),
                                              lambda: settings.get("input_mode") == "push_to_talk",
                                              self._ptt_down, self._ptt_up)
        if settings["tts_provider"] == "edge":  # first request pays a ~2 s connection setup; do it now
            threading.Thread(target=lambda: speech.synth_edge("Ready."), daemon=True).start()
        self.brain.extras.start_clock()
        self.emit("state", {"state": "loading speech model"})
        try:
            self.stt.warm()
            self.ready["stt"] = True
        except Exception as e:
            log.exception("stt init")
            self.emit("warning", {"text": f"Speech recognition unavailable: {e}"})
        self.emit("state", {"state": "idle"})
        self.emit("ready", self.ready)
        if settings.get("overlay_enabled"):
            self.show_overlay(True)
        self.awake = power.KeepAwake(lambda on: self.store.log(
            "power", "Keeping the laptop awake while plugged in" if on else "Normal sleep allowed (on battery or setting off)"))
        threading.Thread(target=botintro.watch, daemon=True, name="bot-intro").start()   # Telegram and Slack: who are you
        if settings.get("discord_assistant_enabled") and (not settings.get("discord_assistant_auto") or self.focus.active):
            threading.Timer(4.0, self.dc_assistant.start).start()   # reconnect the Discord assistant if it was on
        elif settings.get("discord_assistant_auto"):                 # focus mode ended while Jarvis was closed
            settings.update({"discord_assistant_enabled": False, "discord_assistant_auto": False})
        self.phone = phonelink.start(self)      # calls from the Jarvis app, if a phone is paired
        self.agent.start()
        self.worker.start()
        instagram.watch(lambda text: self.notify(text, important=True))
        fresh.watch(lambda n: self.store.log("agent", f"Caught up on {n} headlines", "scout"))
        threading.Thread(target=self._watch_presence, daemon=True, name="presence").start()
        threading.Thread(target=self._monitor, daemon=True).start()

    def _monitor(self):
        me = psutil.Process(os.getpid())
        me.cpu_percent()
        while True:
            time.sleep(3)
            if settings.problem and self.api:         # the settings file couldn't be read: say so once
                said, settings.problem = settings.problem, ""
                self.api.note(said)
            try:
                self._check_game()
            except Exception:
                log.exception("game check")
            try:
                rss = me.memory_info().rss + sum(c.memory_info().rss for c in me.children(recursive=True))
                vm = psutil.virtual_memory()
                self.emit("system", {"cpu": psutil.cpu_percent(), "ram": vm.percent,
                                     "jarvis_cpu": round(me.cpu_percent() / psutil.cpu_count(), 1),
                                     "jarvis_mb": round(rss / 2**20)})
            except psutil.Error:
                pass

    # ---------- voice flow
    def _on_wake(self):
        self.speaker.stop()
        self.brain.interrupt()
        speech.chime()
        self.emit("wake", {})

    def _ptt_down(self):
        """The hold-to-talk key went down: interrupt whatever Jarvis is doing and start recording."""
        if not self.listener:
            return
        self.speaker.stop()
        self.brain.interrupt()
        if self._mic_turn(self.listener.ptt_begin):
            self.emit("wake", {})
        self._drawing = threading.Event()
        threading.Thread(target=self._follow_mouse, args=(self._drawing,), daemon=True).start()

    def _follow_mouse(self, done):
        """While the talk key is held: if the mouse circles something, that is what "this" means."""
        import ctypes
        from ctypes import wintypes
        # real pixels: with the screen zoomed (125%), Windows otherwise reports the mouse somewhere else
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        point, path, trail = wintypes.POINT(), [], None
        while not done.wait(0.02) and len(path) < 3000:
            ctypes.windll.user32.GetPhysicalCursorPos(ctypes.byref(point))
            if path and path[-1] == (point.x, point.y):
                continue
            path.append((point.x, point.y))
            new = path[-1:]
            # only once the mouse really moves, so just talking shows nothing
            if not trail and abs(point.x - path[0][0]) + abs(point.y - path[0][1]) > 40:
                trail, new = self._start_trail(), path
            if trail:
                try:
                    trail.stdin.write("".join(f"{x} {y}\n" for x, y in new))
                    trail.stdin.flush()
                except OSError:
                    pass
        if trail:                    # gone before the circled part is pictured
            try:
                trail.stdin.close()
                trail.wait(1)
            except (OSError, subprocess.TimeoutExpired):
                trail.kill()
        self.brain.extras.mouse_drew(path)

    def _start_trail(self):
        try:
            return subprocess.Popen([sys.executable, str(Path(__file__).with_name("trail.py"))], stdin=subprocess.PIPE,
                                    text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            log.warning("couldn't draw the pointing line", exc_info=True)
            return None

    def _ptt_up(self):
        if drawing := getattr(self, "_drawing", None):
            drawing.set()
        if self.listener:
            self.listener.ptt_end()

    def _on_utterance(self, audio):
        if not self.ready["stt"]:
            self.emit("warning", {"text": "Speech model still loading."})
            return
        self.emit("state", {"state": "transcribing"})
        t = time.time()
        text = self.stt.transcribe(audio)
        log.info("stt %.2fs: %r", time.time() - t, text[:80])
        if not text:
            self.emit("state", {"state": "idle"})
            return
        self.voice_turn = True
        self.brain.handle(text, "voice")

    def speak(self, text):
        if not text:
            return
        if self.brain.source == "phone":  # the phone shows (and can read out) the reply; the laptop stays quiet
            if not isinstance(text, str):
                for _ in text:  # drain a streamed reply so its producer finishes
                    pass
            self.emit("state", {"state": "idle"})
            return
        self.emit("state", {"state": "speaking"})
        self.speaker.say(text)

    def _on_speaking(self, speaking):
        if self.listener:
            self.listener.hold_noise = speaking  # his own voice isn't room noise: it would make your answer look too quiet
        if speaking:
            return
        self.emit("state", {"state": "idle"})
        # After answering a spoken request, listen again without the wake word: only when Jarvis asked something
        # ("smart", the default), after every reply ("always"), or never ("off").
        mode = settings.get("follow_up_mode", "smart")
        seconds = float(settings["follow_up_seconds"] or 0)
        if self.voice_turn and self.mic_ready() and seconds > 0 and mode != "off":
            asked = bool(getattr(self.brain, "wants_reply", False))
            if mode == "always" or asked:
                log.info("follow-up: listening for %.0fs (%s)", seconds, "asked a question" if asked else "always on")
                time.sleep(0.25)  # let the speaker's tail die away so we don't hear ourselves
                self._mic_turn(lambda: self.listener.listen_now(window=max(seconds, 8.0) if asked else seconds))
            else:
                log.info("follow-up: not listening (no question asked)")
        self.voice_turn = False

    def stop_all(self):
        self.speaker.stop()
        self.brain.interrupt()
        if self.brain.jobs:          # the Stop button and Esc also end what he's doing in the background
            self.brain.jobs.stop()
        self.brain.asked = self.brain.sites.setup = None
        if self.listener:
            self.listener.cancel_listen()
        self.voice_turn = False
        self.emit("state", {"state": "idle"})


class NoWakeWord:
    """Stands in when the wake word can't load, so the talk key and the Talk button still work."""

    def score(self, frame):
        return 0.0

    def reset(self):
        pass


class Api:
    """Methods callable from the dashboard (window.pywebview.api.*)."""

    def __init__(self, j: Jarvis):
        self._j = j
        self._note_lock = threading.Lock()

    def init(self):
        j = self._j
        return {"settings": settings.public(), "secrets": secret_status(), "state": j.state, "ready": j.ready,
                "mic": j.mic_ready(), "history": j.store.recent_messages(40, "jarvis"),
                "memories": j.store.memories(), "activity": j.store.activity(60),
                "pending": list(j.brain.pending.values()), "integrations": self.integrations()}

    def integrations(self):
        return {
            "microsoft": {"configured": bool(settings["ms_client_id"]), "connected": microsoft.connected(),
                          "expired": microsoft.expired()},
            "outlook_classic": {"available": outlook_classic.available(), "connected": outlook_classic.connected()},
            "discord": {"token": bool(config.get_secret("discord_bot_token")), "connected": discord.connected(),
                        "channels": settings["discord_channels"]},
            "whatsapp": {"connected": settings["whatsapp_enabled"]},
            "google": {"configured": bool(settings["google_client_id"] and config.get_secret("google_client_secret")),
                       "connected": google.connected(), "expired": google.expired()},
            "github": {"connected": github.connected()},
            "gemini": {"key": bool(config.get_secret("gemini_api_key"))},
            "ai": {"provider": settings["llm_provider"], "ready": providers.available()},
            "elevenlabs": {"key": bool(config.get_secret("elevenlabs_api_key"))},
            **{name: {"connected": bool(settings.get(flag) and config.get_secret(secret))}
               for name, (secret, _, flag) in SERVICES.items()},
            "vacuum": {"connected": vacuum.connected(), "installed": vacuum.installed(), "user": settings.get("ecovacs_user")},
            "games": {"count": len(games.installed())},
            "game_mode": {"on": self._j.game_mode},
            "overlay": {"on": self._j.overlay_on()},
            "wake": {"model": settings.get("wake_model"), "phrase": speech.wake_phrase()},
            "ptt": {"key": settings.get("ptt_key"), "label": hotkey.label(settings.get("ptt_key"))},
            "phone": self._phone_info(),
            "phone_app": phonelink.status(),
            "classroom": {"connected": google.connected("school"), "expired": google.expired("school")},
            "autostart": {"on": autostart.enabled()},
            "remote": {"host": settings.get("remote_host") or "", "devices": len(self._j.store.devices())},
            "power": {"keep_awake": bool(self._j.awake and self._j.awake.active), "battery": power.battery()},
        }

    @staticmethod
    def _phone_info():
        if not phone.cli():
            return {"installed": False, "devices": []}
        try:
            return {"installed": True, "devices": phone.devices()}
        except Exception as e:
            return {"installed": True, "devices": [], "error": str(e)[:150]}

    # ---------- the phone, from the laptop dashboard (KDE Connect)
    # ---------- the Jarvis app on the phone (pairing needs the cable, so only the laptop window offers these)
    def _relink_phone(self):
        if old := getattr(self._j, "phone", None):
            old.stopped.set()
        self._j.phone = phonelink.start(self._j)

    def phone_pair(self):
        try:
            phonelink.pair()
        except Exception as e:
            log.warning("pairing failed: %s", type(e).__name__)
            return str(e)[:200]
        self._relink_phone()
        self._j.store.log("remote", "Paired the Jarvis phone app")
        return "Paired. Close Jarvis on the phone, open it again, then press Call Jarvis."

    def phone_unpair(self):
        try:
            phonelink.unpair()
        except Exception as e:
            log.warning("unpairing failed: %s", type(e).__name__)
            return str(e)[:200]
        self._relink_phone()
        self._j.store.log("remote", "Unpaired the Jarvis phone app")
        return "Unpaired. That phone can't reach Jarvis any more."

    def phone_test_ring(self):
        try:
            phonelink.ring("Hello, this is Jarvis.")
        except Exception as e:
            return str(e)[:200]
        return "Ringing your phone."

    def phone_ring(self):
        try:
            return phone.ring()
        except RuntimeError as e:
            return str(e)

    def phone_notifications(self):
        try:
            return phone.summary()
        except RuntimeError as e:
            return str(e)

    def phone_open(self, what):
        try:
            return phone.open_app(what) or f"I don't have a link for {what}."
        except RuntimeError as e:
            return str(e)

    # ---------- tasks and the background agent
    def tasks(self):
        from .agent import dates
        maybe = self._j.store.tasks(("maybe",))
        for t in maybe:
            t["due_text"] = dates.say(t["due"])
        return self._j.agent.task_list() + maybe

    def accept_task(self, task_id):
        self._j.store.update_task(task_id, status="open")
        return self.tasks()

    def not_task(self, task_id):
        """Take it off the list and remember it, so things like it stop turning up."""
        task = self._j.store.task(task_id)
        if task:
            self._j.store.update_task(task_id, status="not_task")
            settings.update({"agent_not_tasks": (list(settings.get("agent_not_tasks") or []) + [task["title"]])[-20:]})
        return self.tasks()

    def task_source(self, task_id):
        """The message a task came from."""
        task = self._j.store.task(task_id)
        item = task and self._j.store.item_for(task["source_ref"])
        if not item:
            return {"ok": False, "error": "I don't have the original message for this one."}
        chat, message, note = item["chat"] or "", item["body"] or "", ""
        if not message and item["source"] == "whatsapp":      # added before messages were kept: the id holds its start
            parts = item["ext_id"].split("|", 2)
            chat, message, note = parts[0], parts[-1], "This task is older, so only the start of the message was saved."
        elif not message:
            note = "This task is older, so the message itself wasn't saved."
        return {"ok": True, "app": item["source"], "chat": chat or item["title"], "from": item["sender"], "message": message, "note": note,
                "when": time.strftime("%d %b, %H:%M", time.localtime(item["ts"])),
                "can_open": item["source"] in ("whatsapp", "gmail") or str(item["url"]).startswith("https://")}

    def open_source(self, task_id):
        task = self._j.store.task(task_id)
        item = task and self._j.store.item_for(task["source_ref"])
        if not item:
            return "I don't have the original message for this one."
        if item["source"] == "whatsapp":
            from .tools import whatsapp
            return whatsapp.show_chat(item["chat"] or item["ext_id"].split("|")[0])
        url = f"https://mail.google.com/mail/u/0/#all/{item['ext_id']}" if item["source"] == "gmail" else str(item["url"])
        if not url.startswith("https://"):
            return "There's nothing to open for this one."
        import webbrowser
        webbrowser.open(url)
        return "Opened."

    def add_task(self, title, due_text=""):
        from .agent import dates
        title = (title or "").strip()
        if not title:
            return {"ok": False, "error": "Give the task a name."}
        due_text = str(due_text or "").strip()
        try:
            due = dates.parse(due_text)
        except ValueError:                       # 30 February
            due = None
        if due_text and not dates.as_date(due):
            return {"ok": False, "error": f"I don't know the date \"{due_text[:40]}\". Try Friday, 20 Nov or 2026-11-20."}
        tid = self._j.store.add_task(title, due=due, source="you")
        self._j.store.log("task", f"Added task: {title}")
        return {"ok": True, "id": tid, "tasks": self.tasks()}

    def complete_task(self, task_id):
        self._j.store.update_task(task_id, status="done")
        self._j.store.log("task", f"Done: task #{task_id}")
        return self.tasks()

    def dismiss_task(self, task_id):
        self._j.store.update_task(task_id, status="dismissed")
        self._j.store.log("task", f"Dismissed: task #{task_id}")
        return self.tasks()

    def agent_status(self):
        return self._j.agent.status()

    # ---------- Today view and briefings
    def today(self):
        j = self._j
        b = j.briefing()
        return {"briefing": b, "status": self.laptop_status(), "phone": self._phone_info(),
                "approvals": list(j.brain.pending.values()),
                "activity": [a for a in j.store.activity(80) if a["kind"] in ("agent", "notify", "task", "remote", "briefing")][:12],
                "agent": j.agent.status()}

    def brief_me(self, source="text"):
        """A briefing now: spoken on the laptop when asked there, or returned for the phone to read out."""
        return self._j.give_briefing("asked", speak=source != "phone")["spoken"]

    # ---------- prepared work
    def jobs(self):
        return self._j.worker.jobs()

    def prepare_task(self, task_id, kind=None):
        task = self._j.store.task(task_id)
        if not task:
            return "That task no longer exists."
        kind = kind or {"presentation": "presentation", "document": "document", "notes": "notes", "revision": "revision",
                        "spreadsheet": "spreadsheet"}.get(task["kind"], "notes")
        job = self._j.worker.queue_task(task, kind)
        return f"Preparing a {kind} for {task['title']}. I'll tell you when it's ready." if job else \
            "That's already prepared or on its way."

    def note(self, text, channel="jarvis"):
        """A message from the app itself, put in the chat so it can be answered. It has no agent, which is how
        Private mode knows to keep it away from a cloud AI (it can quote mail or school work)."""
        text = str(text or "").strip()[:2000]
        if not text:
            return False
        store, channel = self._j.store, str(channel or "jarvis")[:40]
        with self._note_lock:            # every open window posts the same notice, maybe with something else in between
            again = any(m["text"] == storage.redact(text) and time.time() - m["ts"] < 60 for m in store.recent_messages(6, channel))
            if not again:
                store.add_message("assistant", text, None, channel)
        if not again:
            self._j.emit("message", {"role": "assistant", "text": text, "sources": [], "channel": channel, "note": True})
        return True

    def builder_preview(self, approval_id):
        """Opens a clickable preview of the change waiting on that card, in the laptop's browser."""
        p = self._j.brain.pending.get(approval_id)
        job = p and p["tool"] == "builder_apply" and self._j.store.job(int(p["args"]["job"]))
        if not job:
            return {"ok": False, "error": "That change isn't waiting any more."}
        try:
            url = preview.serve(preview.build(job["data"]["dir"]))
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            return {"ok": False, "error": str(e)[:300]}
        webbrowser.open(url)
        return {"ok": True, "url": url}

    def open_result(self, job_id):
        """Opens a file Jarvis prepared, on the laptop (only files from Jarvis's own jobs)."""
        job = self._j.store.job(job_id)
        if not job or not job["result_path"] or not os.path.exists(job["result_path"]):
            return "That file isn't there any more."
        os.startfile(job["result_path"])
        return f"Opened {os.path.basename(job['result_path'])} on the laptop."

    def agent_run_now(self):
        if self._j.agent.running:
            return "Already checking."
        threading.Thread(target=self._j.agent.run, args=("manual",), daemon=True).start()
        return "Checking your school sources now."

    def classroom_connect(self):
        from .tools import classroom
        try:
            who = classroom.connect()
            self._j.store.log("integration", "Google Classroom connected (school account)")
            return {"ok": True, "account": who, "classes": len(classroom.courses())}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def classroom_disconnect(self):
        from .tools import classroom
        classroom.disconnect()
        self._j.store.log("integration", "Google Classroom disconnected")
        return self.integrations()

    # ---------- token connections (Notion, Slack, Telegram, Home Assistant)
    def connect_service(self, name, token=None, url=None):
        if name not in SERVICES:
            return {"ok": False, "error": "unknown service"}
        secret, check, flag = SERVICES[name]
        old_url = settings.get("home_url")
        if name == "home" and url:
            settings.update({"home_url": url.strip().rstrip("/")})
        try:
            who = self._try_token(secret, token, check)
            settings.update({flag: True})
            self._j.store.log("integration", f"{name.title()} connected")
            return {"ok": True, "who": who}
        except Exception as e:
            if name == "home" and url:
                settings.update({"home_url": old_url})
            return {"ok": False, "error": str(e)}

    def disconnect_service(self, name):
        if name in SERVICES:
            secret, _, flag = SERVICES[name]
            config.set_secret(secret, "")
            settings.update({flag: False})
            self._j.store.log("integration", f"{name.title()} disconnected")
        return self.integrations()

    # ---------- Ecovacs robot vacuum (the password goes to the Windows credential store, never to the settings file)
    def vacuum_connect(self, username, password=None, country="ae"):
        username, country = (username or "").strip(), (country or "ae").strip().lower()
        if not username or not (password or config.get_secret("ecovacs_password")):
            return {"ok": False, "error": "Enter the Ecovacs email and password."}
        if len(country) != 2 or not country.isalpha():
            return {"ok": False, "error": "Country must be two letters, like ae or us."}
        old = (settings.get("ecovacs_user"), settings.get("ecovacs_country"), config.get_secret("ecovacs_password"),
               settings.get("ecovacs_enabled"))
        settings.update({"ecovacs_user": username, "ecovacs_country": country, "ecovacs_enabled": True})
        if password:
            config.set_secret("ecovacs_password", password)
        try:
            who = vacuum.whoami()
        except Exception as e:
            settings.update({"ecovacs_user": old[0], "ecovacs_country": old[1], "ecovacs_enabled": old[3]})
            config.set_secret("ecovacs_password", old[2] or "")
            return {"ok": False, "error": str(e)}
        self._j.store.log("integration", "Robot vacuum connected")
        return {"ok": True, "who": who}

    def vacuum_disconnect(self):
        config.set_secret("ecovacs_password", "")
        settings.update({"ecovacs_enabled": False})
        self._j.store.log("integration", "Robot vacuum disconnected")
        return self.integrations()

    # ---------- extras
    def game_mode(self, on):
        return self._j.set_game_mode(bool(on))

    def set_overlay(self, on):
        settings.update({"overlay_enabled": bool(on)})
        self._j.show_overlay(bool(on))
        return self._j.overlay_on()

    def show_dashboard(self):
        self._j.show_dashboard()

    def set_wake_model(self, model, label=""):
        """Switch the wake word. model: a built-in name or the path to your own .onnx model."""
        model = (model or "hey_jarvis").strip().strip('"')
        try:
            ww = speech.WakeWord(model)
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}
        settings.update({"wake_model": model, "wake_phrase_label": label.strip()})
        j = self._j
        if j.listener:
            j.listener.wake = ww
        else:
            j.listener = Listener(ww, j._on_utterance, j._on_wake, j._from_listener)
            j.sync_mic()
        j.ready["wake"] = True
        j.store.log("settings", f"Wake word set to {speech.wake_phrase()}")
        return {"ok": True, "phrase": speech.wake_phrase()}

    def kokoro_status(self):
        """Is the offline voice downloaded?"""
        return {"ready": speech.kokoro_ready()}

    def kokoro_download(self):
        """Download the offline voice (one time, about 115 MB). Runs in the caller's thread; the dashboard shows a message meanwhile."""
        try:
            ok = speech.kokoro_download()
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}
        self._j.store.log("settings", "Downloaded the offline voice")
        return {"ok": bool(ok)}

    def set_ptt_key(self, key):
        """Change the hold-to-talk key. key: KeyboardEvent.code names joined by '+', e.g. 'ControlRight' or 'ControlLeft+Space'."""
        key = (key or "").strip()
        if not hotkey.parse(key):
            return {"ok": False, "error": "That key can't be used. Pick another (Enter, Backspace and Esc aren't allowed)."}
        settings.update({"ptt_key": key})
        self._j.store.log("settings", f"Hold-to-talk key set to {hotkey.label(key)}")
        return {"ok": True, "key": key, "label": hotkey.label(key)}

    def send_text(self, text, source="text"):
        threading.Thread(target=self._j.brain.handle, args=(text, source), daemon=True).start()

    # ---------- the team (Team view and direct chats)
    def team(self):
        """Every agent: profile, what it's doing now, AI used today and its latest action."""
        j = self._j
        used = ai.usage().get("by_agent", {})
        recent = j.store.activity(400)
        day_start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
        out = []
        for name, a in team.AGENTS.items():
            mine = [x for x in recent if x["agent"] == name]
            busy = (j.brain._working == name or (name == "forge" and j.worker.current is not None)
                    or (name == "scholar" and j.agent.running) or (name == "jarvis" and j.state in ("thinking", "speaking")))
            out.append({**a.profile(), "status": "off" if not a.enabled else "working" if busy else "idle",
                        "used_today": used.get(name, 0), "done_today": sum(1 for x in mine if x["ts"] >= day_start),
                        "last": mine[0]["text"][:160] if mine else "", "last_ts": mine[0]["ts"] if mine else None})
        return out

    def set_agent(self, name, on):
        if name in team.AGENTS and name != "jarvis":  # Jarvis leads; he can't be switched off
            settings.update({f"agent_{name}_on": bool(on)})
            self._j.store.log("settings", f"{team.agent(name).title} switched {'on' if on else 'off'}", name)
        return self.team()

    def ask_agent(self, name, text, source="text"):
        """A direct chat with one specialist: Jarvis isn't asked first, which saves an AI request."""
        threading.Thread(target=self._j.brain.handle, args=(text, source, name), daemon=True).start()

    def chat_history(self, channel="jarvis"):
        return self._j.store.recent_messages(60, channel)

    def team_feed(self):
        """The #team channel: handoffs between team members and what each one did, newest last."""
        j = self._j
        feed = [{"ts": h["ts"], "kind": "handoff", "from": h["from"], "to": h["to"], "text": h["what"], "status": h["status"],
                 "result": h["result"]} for h in j.store.handoffs(40)]
        feed += [{"ts": x["ts"], "kind": x["kind"], "from": x["agent"], "text": x["text"]}
                 for x in j.store.activity(200) if x["agent"] and x["kind"] in ("agent", "quick", "blocked", "notify")]
        return sorted(feed, key=lambda x: x["ts"])[-80:]

    def voice(self, audio_b64, source="phone"):
        """A voice note recorded on the phone: transcribed here with the same on-device Whisper."""
        import base64
        import io
        from faster_whisper.audio import decode_audio
        if not self._j.ready["stt"]:
            return {"ok": False, "error": "Speech recognition is still loading on the laptop."}
        audio = decode_audio(io.BytesIO(base64.b64decode(audio_b64.split(",")[-1])), sampling_rate=16000)
        text = self._j.stt.transcribe((audio * 32767).astype("int16"))
        if text:
            self.send_text(text, source)
        return {"ok": bool(text), "text": text}

    # ---------- the laptop, as seen from the phone
    def ping(self):
        return {"ok": True, "time": time.time()}

    def laptop_status(self):
        j = self._j
        vm = psutil.virtual_memory()
        return {"name": os.environ.get("COMPUTERNAME", "Laptop"), "cpu": psutil.cpu_percent(interval=0.2), "ram": vm.percent,
                "battery": power.battery(), "keep_awake": bool(j.awake and j.awake.active), "game_mode": j.game_mode,
                "state": j.state, "mic": j.mic_ready(), "sharing": bool(j.phone and j.phone.live.watching),
                "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1)}

    def screenshot(self):
        """The laptop's screen as an image the phone can show. Nothing is saved."""
        import base64
        from .tools import screen
        self._j.store.log("remote", "Screenshot sent to a paired phone or the dashboard")
        return "data:image/png;base64," + base64.b64encode(screen.capture(max_width=1280)).decode()

    def running_apps(self):
        return win.running_apps()

    def lock_laptop(self):
        self._j.store.log("remote", "Laptop locked remotely")
        return win.lock_pc()

    def power(self, action):
        """Restart or shut down after a 30-second countdown (the phone asks you to confirm first)."""
        self._j.store.log("remote", f"{action} requested")
        return win.power_action(action, 30)

    def cancel_power(self):
        return win.cancel_power()

    # ---------- phones
    def pair_start(self):
        code = self._pairing.start() if getattr(self, "_pairing", None) else None
        host = settings.get("remote_host") or ""
        url = f"https://{host}/" if host else ""
        qr = ""
        if url:
            try:
                import segno
                qr = segno.make(f"{url}#pair={code}", error="m").svg_inline(scale=5, dark="#ffcf7a", light="#0b0703")
            except Exception:
                qr = ""
        return {"code": code, "url": url, "qr": qr, "minutes": 5}

    def _on_paired(self, name):
        self._j.store.log("remote", f"Paired a new device: {name}")
        self._j.emit("paired", {"name": name})

    def devices(self):
        return self._j.store.devices()

    def remove_device(self, dev_id):
        self._j.store.remove_device(dev_id)
        self._j.store.log("remote", f"Removed paired device #{dev_id}")
        return self._j.store.devices()

    def remote_status(self):
        """Is Tailscale installed and running here, and what's this laptop's private address?"""
        exe = _tailscale()
        out = {"installed": bool(exe), "host": settings.get("remote_host") or "", "running": False}
        if exe:
            try:
                st = json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=8,
                                               creationflags=subprocess.CREATE_NO_WINDOW).stdout or "{}")
                out["running"] = st.get("BackendState") == "Running"
                dns = (st.get("Self") or {}).get("DNSName", "").rstrip(".")
                if dns:
                    out["host"] = dns
                    if dns != settings.get("remote_host"):
                        settings.update({"remote_host": dns})
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
        return out

    # ---------- background tasks
    def doing(self):
        """Everything Jarvis is working on, with how many seconds each has been going."""
        return self._j.doing()

    def jobs_status(self):
        """What's running (and recently finished) in the background."""
        return self._j.brain.jobs.status() if self._j.brain.jobs else []

    def jobs_stop(self):
        n = self._j.brain.jobs.stop() if self._j.brain.jobs else 0
        return {"ok": True, "stopped": n}

    # ---------- focus mode (study / do not disturb)
    def focus_status(self):
        """Is focus mode on, how long is left, and the four lists."""
        st = self._j.focus.status()
        st["lists"] = {k: clean_list(settings.get(f"focus_{k}")) for k in ("block_apps", "block_sites", "allow_apps", "allow_sites")}
        st["minutes"] = settings.get("focus_minutes")
        st["pause_notifications"] = bool(settings.get("focus_pause_notifications", True))
        return st

    def focus_preview(self, mode=None):
        """The running programs that starting focus mode would close."""
        return self._j.focus.preview(mode)

    def focus_start(self, minutes=None, mode=None, strict=None):
        r = self._j.focus.start(minutes, mode, strict)
        if r.get("ok"):
            self._j.store.log("focus", f"Focus mode on: {r['mode']}, {minutes or settings.get('focus_minutes')} min, strict={r['strict']}")
        return r

    def focus_end(self, answer=None):
        r = self._j.focus.end(answer)
        self._j.store.log("focus", "Focus mode ended early" if r.get("ok") else "Tried to end focus mode: wrong answer")
        return r

    def focus_puzzle(self):
        """A new long code for the strict-mode puzzle."""
        return self._j.focus.new_puzzle()

    def focus_set_passkey(self, new, old=None):
        return self._j.focus.set_passkey(new, old)

    def focus_request(self, target, reason):
        """'Why do you need it?': the AI judges the reason and may grant a few minutes."""
        r = self._j.focus.request_access(target, reason)
        self._j.store.log("focus", f"Asked for {str(target)[:60]}: {'approved' if r.get('ok') else 'refused'}")
        return r

    def focus_save_lists(self, lists):
        """lists: {block_apps, block_sites, allow_apps, allow_sites}, each a list or text with one item per line. Sites may be pasted URLs."""
        values = {}
        for k in ("block_apps", "block_sites", "allow_apps", "allow_sites"):
            if k in (lists or {}):
                items = clean_list(lists[k])
                values[f"focus_{k}"] = [domain_of(i) for i in items] if k.endswith("sites") else items
        settings.update(values)
        return self.focus_status()

    def focus_add(self, kind, value, which="block"):
        """Add one site (a pasted URL is fine) or one app to the block or allow list."""
        key = f"focus_{which}_{'sites' if kind == 'site' else 'apps'}"
        if key not in settings._data and key not in config.DEFAULTS:
            return {"ok": False, "error": "unknown list"}
        item = domain_of(value) if kind == "site" else str(value or "").strip().lower()
        if not item:
            return {"ok": False, "error": "Nothing to add."}
        items = clean_list(settings.get(key))
        if item not in items:
            items.append(item)
        settings.update({key: items})
        return {"ok": True, **self.focus_status()}

    def quit_jarvis(self):
        """Close Jarvis completely (the engine, this window, the orb)."""
        return self._quit(False)

    def restart_jarvis(self):
        """Close Jarvis and start it again, reopening the dashboard if it was open."""
        return self._quit(True)

    def _quit(self, restart):
        refused = self._j.focus.active and bool(self._j.focus.session.get("strict"))
        return {"ok": not refused, "text": self._j.quit_app(restart)}

    def set_autostart(self, on):
        autostart.set_enabled(bool(on))
        self._j.store.log("settings", f"Start at sign-in {'on' if on else 'off'}")
        return autostart.enabled()

    def push_to_talk(self):
        j = self._j
        j.speaker.stop()
        j.brain.interrupt()
        return "ok" if j._mic_turn(lambda: j.listener.listen_now(window=6.0)) else "Microphone is off."

    def stop(self):
        self._j.stop_all()

    def set_mic(self, on):
        j = self._j
        settings.update({"mic_enabled": bool(on)})
        j._mic_paused = j._mic_paused and not on     # switched on by hand during a game: then it listens
        j.sync_mic()
        j.store.log("privacy", f"Microphone {'enabled' if on else 'disabled'}")
        return j.mic_ready()

    def approve(self, pid, edits=None):
        return str(self._j.brain.approve(pid, edits))

    def approve_always(self, pid, edits=None):
        return str(self._j.brain.approve_always(pid, edits))

    def reject(self, pid):
        return self._j.brain.reject(pid)

    def save_settings(self, values):
        values = {k: v for k, v in values.items() if k not in ("focus_passkey", "focus_session")}   # these only change through the focus methods
        settings.update(values)
        if {"input_mode", "mic_enabled"} & set(values):
            self._j.sync_mic()
        self._j.store.log("settings", "Updated: " + ", ".join(sorted(values)))
        return settings.public()

    def ai_status(self):
        """The AI models in order (main, then backups): labels, which are resting after a limit, which need a key."""
        u = ai.usage()
        chain = providers.chain(heavy=True)      # with a mode set, this shows where the heavy work goes
        slots = chain if providers.mode() else [settings.get("llm_provider")] + [f"backup:{b['id']}" for b in providers.backups()]
        return {"chain": [{"slot": s, "label": providers.label(s), "resting": u["resting"].get(s, 0)} for s in chain],
                "active": u["active"], "active_label": providers.label(u["active"]),
                "mode": providers.mode(), "main": providers.main(), "groq_resting": bool(u["resting"].get("groq")),
                "backups": [{**b, "label": providers.label(f"backup:{b['id']}"),
                             "own_key": bool(config.get_secret(providers.own_key_name(b["id"]))),
                             "ready": providers.ready(f"backup:{b['id']}"),
                             "in_use": f"backup:{b['id']}" in chain,
                             "resting": u["resting"].get(f"backup:{b['id']}", 0)} for b in providers.backups()]}

    def save_backups(self, items):
        """The backup list from Settings, in order. Keys of removed backups are deleted from Credential Manager."""
        clean = []
        for b in items or []:
            bid = re.sub(r"[^a-z0-9]", "", str(b.get("id", "")).lower())[:16]
            if len(bid) >= 4 and b.get("provider") in providers.PROVIDERS:
                clean.append({"id": bid, "provider": b["provider"], "model": str(b.get("model") or "").strip()[:200]})
        gone = {b["id"] for b in providers.backups()} - {b["id"] for b in clean}
        for bid in gone:
            config.set_secret(providers.own_key_name(bid), "")
        settings.update({"llm_backups": clean})
        self._j.store.log("settings", f"AI backups: {len(clean)}")
        return self.ai_status()

    def set_secret(self, name, value):
        config.set_secret(name, value.strip())
        self._j.store.log("settings", f"{'Saved' if value else 'Removed'} {name}")
        return secret_status()

    def test_voice(self, text=None):
        self._j.speak(text or self._j.brain._address("Good evening. All systems are online and at your service."))

    def elevenlabs_info(self):
        try:
            return {"ok": True, "voices": speech.elevenlabs_voices(), "usage": speech.elevenlabs_usage()}
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}

    def edge_voices(self):
        return ["en-GB-RyanNeural", "en-GB-ThomasNeural", "en-GB-SoniaNeural", "en-GB-LibbyNeural", "en-US-GuyNeural", "en-US-AndrewNeural"]

    def ms_connect(self):
        try:
            name = microsoft.connect()
            self._j.store.log("integration", "Microsoft account connected")
            return {"ok": True, "account": name}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def ms_disconnect(self):
        microsoft.disconnect()
        self._j.store.log("integration", "Microsoft account disconnected")
        return self.integrations()

    def google_connect(self):
        try:
            name = google.connect()
            self._j.store.log("integration", "Google account connected")
            return {"ok": True, "account": name}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def google_disconnect(self):
        google.disconnect()
        self._j.store.log("integration", "Google account disconnected")
        return self.integrations()

    @staticmethod
    def _try_token(name, token, check):
        """Save a pasted token, run check(), and put the old token back if the check fails."""
        old = config.get_secret(name)
        if token and token.strip():
            config.set_secret(name, token.strip())
        try:
            return check()
        except Exception:
            if token and token.strip():
                config.set_secret(name, old or "")
            raise

    def github_connect(self, token=None):
        try:
            user = self._try_token("github_token", token, github.whoami)
            settings.update({"github_enabled": True})
            self._j.store.log("integration", "GitHub connected")
            return {"ok": True, "user": user}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def github_disconnect(self):
        config.set_secret("github_token", "")
        settings.update({"github_enabled": False})
        self._j.store.log("integration", "GitHub disconnected")
        return self.integrations()

    def classic_outlook(self, on):
        settings.update({"outlook_classic_enabled": bool(on)})
        self._j.store.log("integration", f"Classic Outlook {'enabled' if on else 'disabled'}")
        if on:
            try:
                return {"ok": True, "accounts": outlook_classic.accounts()}
            except Exception as e:
                settings.update({"outlook_classic_enabled": False})
                return {"ok": False, "error": str(e)}
        return {"ok": True}

    def discord_connect(self, token=None):
        try:
            name = self._try_token("discord_bot_token", token, discord.whoami)
            settings.update({"discord_enabled": True})
            self._j.store.log("integration", "Discord bot connected")
            return {"ok": True, "bot": name, "channels": discord.list_channels()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def discord_set_channels(self, channels):
        settings.update({"discord_channels": channels})
        return channels

    def discord_disconnect(self):
        config.set_secret("discord_bot_token", "")
        settings.update({"discord_enabled": False, "discord_channels": []})
        self._j.store.log("integration", "Discord disconnected")
        return self.integrations()

    # ---------- the Discord assistant (the JARVIS bot answering friends)
    def dc_assistant_status(self):
        st = self._j.dc_assistant.status()
        st.update({"scope": settings.get("discord_assistant_scope", "contacts"), "only_focus": bool(settings.get("discord_assistant_only_focus")),
                   "status": settings.get("discord_assistant_status"), "facts": settings.get("discord_assistant_facts"),
                   "has_token": bool(config.get_secret("discord_bot_token"))})
        return st

    def dc_assistant_toggle(self, on):
        settings.update({"discord_assistant_enabled": bool(on), "discord_assistant_auto": False})   # your choice, so focus mode leaves it alone
        a = self._j.dc_assistant
        if on:
            a.start()
        else:
            a.stop()
        self._j.store.log("settings", f"Discord assistant {'on' if on else 'off'}")
        return self.dc_assistant_status()

    def dc_assistant_save(self, scope=None, only_focus=None, status=None, facts=None):
        values = {}
        if scope in ("contacts", "everyone"):
            values["discord_assistant_scope"] = scope
        if only_focus is not None:
            values["discord_assistant_only_focus"] = bool(only_focus)
        if status is not None:
            values["discord_assistant_status"] = str(status).strip()[:120] or "busy"
        if facts is not None:
            values["discord_assistant_facts"] = str(facts).strip()[:600]
        settings.update(values)
        return self.dc_assistant_status()

    def dc_assistant_answer(self, pid, text):
        ok, msg = self._j.dc_assistant.answer(text, pid=int(pid))
        return {"ok": ok, "message": msg, **self.dc_assistant_status()}

    def dc_announce_study(self, minutes=None):
        """Tell your saved Discord friends you're studying right now (the same message focus mode sends), without starting focus mode."""
        if not config.get_secret("discord_bot_token"):
            return {"ok": False, "message": "Add your bot token first."}
        if not self._j.dc_assistant.connected:
            if not settings.get("discord_assistant_enabled"):
                return {"ok": False, "message": "Switch on 'Let my JARVIS bot answer friends' first, so /jarvis can answer them."}
        threading.Thread(target=self._j._tell_friends, args=(int(minutes or settings.get("focus_minutes") or 45),), daemon=True).start()
        return {"ok": True, "message": "Telling your friends now. I'll show you who got it."}

    def dc_assistant_handover(self, friend=None):
        n = self._j.dc_assistant.hand_over(friend)
        return {"ok": True, "message": f"I'll stay quiet with {n} {'person' if n == 1 else 'people'} for 2 hours.", **self.dc_assistant_status()}

    def discord_contacts(self):
        return discord.contacts()

    def discord_set_id(self, nick, user_id):
        try:
            return {"ok": True, "contacts": discord.set_id(nick, user_id)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def discord_set_note(self, nick, note):
        try:
            return {"ok": True, "contacts": discord.set_note(nick, note)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def discord_save_contact(self, nick, name, user_id="", note=None):
        try:
            return {"ok": True, "contacts": discord.save_contact(nick, name, user_id, note)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def discord_remove_contact(self, nick):
        return discord.remove_contact(nick)

    def whatsapp_contacts(self):
        return whatsapp.contacts()

    def whatsapp_save_contact(self, name, phone):
        try:
            book = whatsapp.save_contact(name, phone)
            self._j.store.log("settings", f"Saved WhatsApp contact {name.strip()}")
            return {"ok": True, "contacts": book}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def whatsapp_remove_contact(self, name):
        self._j.store.log("settings", f"Removed WhatsApp contact {name}")
        return whatsapp.remove_contact(name)

    def routines(self):
        return routines.routines()

    def delete_routine(self, name):
        routines.remove(name)
        self._j.store.log("settings", f"Deleted routine {name}")
        return routines.routines()

    def set_integration(self, name, on):
        key = {"whatsapp": "whatsapp_enabled"}.get(name)
        if key:
            settings.update({key: bool(on)})
        return self.integrations()

    def clear_history(self):
        self._j.store.clear_messages()
        self._j.store.log("privacy", "Conversation history cleared")

    def forget(self, mem_id):
        self._j.store.forget(int(mem_id))
        return self._j.store.memories()

    def edit_memory(self, mem_id, text):
        self._j.store.edit_memory(int(mem_id), str(text))
        return self._j.store.memories()

    def activity(self):
        return self._j.store.activity(100)

    def open_link(self, url):
        if str(url).startswith(("http://", "https://")):
            win.open_url(url)


def _idle_seconds():
    """Seconds since the last keyboard or mouse input on this PC."""
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000


def _user_present(seconds=120):
    """True if someone used the keyboard or mouse in the last two minutes."""
    return _idle_seconds() < seconds


def _quiet_hours(now=None):
    try:
        start, end = (int(x) for x in str(settings.get("quiet_hours") or "22-7").split("-"))
    except ValueError:
        return False
    h = (now or time.localtime()).tm_hour
    return (start <= h or h < end) if start > end else (start <= h < end)


def _overlay_corner():
    import win32api
    left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0), 1))["Work"]
    return right - OVERLAY_SIZE - 24, bottom - OVERLAY_SIZE - 24


def _round_window():
    """Make the orb window an exact circle, so it floats on the desktop with no square frame."""
    import ctypes
    import win32con
    import win32gui
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels
    for _ in range(50):
        hwnd = win32gui.FindWindow(None, OVERLAY_TITLE)
        if hwnd and win32gui.IsWindowVisible(hwnd):
            l, t, r, b = win32gui.GetWindowRect(hwnd)
            side = min(r - l, b - t)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, l, t, side, side, win32con.SWP_NOACTIVATE)
            win32gui.SetWindowRgn(hwnd, win32gui.CreateEllipticRgnIndirect((0, 0, side + 1, side + 1)), True)
            return
        time.sleep(0.1)


def run_overlay(port, x, y, parent=None):
    """Browser mode's floating orb: its own small window showing /overlay.html from the local server.
    Closes itself if Jarvis stops."""
    def watch():
        while parent and psutil.pid_exists(parent):
            time.sleep(2)
        os._exit(0)
    if parent:
        threading.Thread(target=watch, daemon=True).start()
    webview.create_window(OVERLAY_TITLE, f"http://127.0.0.1:{port}/overlay.html", width=OVERLAY_SIZE, height=OVERLAY_SIZE,
                          x=x, y=y, frameless=True, on_top=True, transparent=True, easy_drag=True, resizable=False,
                          min_size=(OVERLAY_SIZE, OVERLAY_SIZE), background_color="#090603")
    webview.start(_round_window)


def _processes(exe):
    """The running processes of a program, by name without .exe."""
    out = []
    for p in psutil.process_iter(["name"]) if exe else ():
        if os.path.splitext(p.info["name"] or "")[0].lower() == exe.lower():
            out.append(p)
    return out


def _pythonw():
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w if w.exists() else sys.executable)


def _tailscale():
    for p in (os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe"),):
        if os.path.isfile(p):
            return p
    import shutil
    return shutil.which("tailscale")


def _jarvis_procs():
    """The other running Jarvis processes: [(process, kind)] with kind core, dashboard, overlay or helper."""
    me, out = {os.getpid()}, []
    try:       # a venv's pythonw starts the real one with the same arguments and takes it along when it ends: that's me too
        parent = psutil.Process().parent()
        if parent and parent.cmdline()[1:] == psutil.Process().cmdline()[1:]:
            me.add(parent.pid)
    except psutil.Error:
        pass
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.info["pid"] in me or not (p.info["name"] or "").lower().startswith("python"):
                continue
            line = " ".join(p.info["cmdline"] or [])
            if "-m jarvis" not in line:
                continue
            kind = ("helper" if "--restart-core" in line else "core" if ("--service" in line or "--web" in line)
                    else "overlay" if "--overlay" in line else "dashboard")
            out.append((p, kind))
        except psutil.Error:
            continue
    return out


def _newest_source_time():
    """When the Jarvis code was last changed (the newest .py file, or page file of the dashboard). Files unpacked
    from a ZIP keep an old edit date, so the time they were put here counts too."""
    newest = 0.0
    for folder, pattern in ((ROOT / "jarvis", "*.py"), (ROOT / "ui", "*.html"), (ROOT / "ui", "*.js"), (ROOT / "ui", "*.css")):
        for f in folder.rglob(pattern):
            try:
                newest = max(newest, f.stat().st_mtime, f.stat().st_ctime)
            except OSError:
                pass
    return newest


def _restart_stale_core():
    """If the background engine started before the code was last changed, it is running old code: stop it, so a new one starts."""
    cores = [p for p, kind in _jarvis_procs() if kind == "core"]
    if not cores:
        return
    try:
        started = min(p.create_time() for p in cores)
    except psutil.Error:
        return
    if _newest_source_time() <= started + 3:
        return
    log.info("the engine is older than the code: restarting it")
    for p in cores:
        try:
            p.terminate()
        except psutil.Error:
            pass
    end = time.time() + 20
    while _core_running() and time.time() < end:
        time.sleep(0.3)


def _core_running():
    import win32api
    import win32event
    import winerror
    h = win32event.CreateMutex(None, False, "JarvisAssistantSingleInstance")
    running = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
    win32api.CloseHandle(h)
    return running


def _wait_for_server(port, seconds=40):
    import httpx
    end = time.time() + seconds
    while time.time() < end:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/", timeout=2).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    return False


def _dashboard_window():
    """Jarvis's own window if it's open. A browser tab called "Jarvis" has a window of the same name: not that one."""
    import win32gui
    import win32process
    found = []

    def check(hwnd, _):
        if win32gui.GetWindowText(hwnd) == "Jarvis":
            try:
                if psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).name().lower().startswith("python"):
                    found.append(hwnd)
            except psutil.Error:
                pass
        return True

    win32gui.EnumWindows(check, None)
    return found[0] if found else 0


def run_window(port):
    """The dashboard window: a client of the background core, starting the core first if needed."""
    import win32con
    import win32gui
    hwnd = _dashboard_window()
    if hwnd:  # already open: bring it forward
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return
    if _core_running():
        _restart_stale_core()   # opening Jarvis always picks up the newest code: no need to end it by hand
    if not _core_running():
        subprocess.Popen([_pythonw(), "-W", "ignore", "-m", "jarvis", "--service", "--port", str(port)], cwd=str(ROOT),
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)
    if not _wait_for_server(port):
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, "Jarvis didn't start. See %LOCALAPPDATA%\\JarvisAssistant\\jarvis.log.", "Jarvis", 0x10)
        return
    webview.create_window("Jarvis", f"http://127.0.0.1:{port}/", width=1320, height=840, min_size=(980, 640),
                          background_color="#090603")
    webview.start(debug="--debug" in sys.argv)


def main():
    import win32api
    import win32event
    import winerror

    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else int(settings.get("port") or 8765)
    if "--restart-core" in sys.argv:   # started by "restart Jarvis": wait for the old engine to end, then start a fresh one
        old = int(sys.argv[sys.argv.index("--restart-core") + 1])
        end = time.time() + 30
        while psutil.pid_exists(old) and time.time() < end:
            time.sleep(0.3)
        time.sleep(1.0)
        subprocess.Popen([_pythonw(), "-W", "ignore", "-m", "jarvis", "--service", "--port", str(port)], cwd=str(ROOT),
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)
        if "--reopen" in sys.argv and _wait_for_server(port):
            subprocess.Popen([_pythonw(), "-W", "ignore", "-m", "jarvis"], cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW)
        return
    if "--overlay" in sys.argv:
        i = sys.argv.index("--overlay")
        run_overlay(*(int(a) for a in sys.argv[i + 1:i + 5]))
        return
    if not ({"--service", "--web"} & set(sys.argv)):  # plain "python -m jarvis" or --window: open the dashboard
        run_window(port)
        return
    # The core: mic, brain, background work and the local server. One per PC.
    mutex = win32event.CreateMutex(None, False, "JarvisAssistantSingleInstance")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        print("Jarvis is already running.")
        if "--web" in sys.argv and "--no-browser" not in sys.argv:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{port}/")
        return
    setup_logging()
    log.info("starting core (%s)", "service" if "--service" in sys.argv else "browser")
    j = Jarvis()
    j.api = Api(j)
    j.port = port
    j.focus.port = port
    from . import web
    web.serve(j, j.api, UI.parent, port, open_browser="--web" in sys.argv and "--no-browser" not in sys.argv)
    j.show_overlay(False)
    j.speaker.stop()
    if j.listener:
        j.listener.stop()
    del mutex
