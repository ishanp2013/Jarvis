"""Settings (plain JSON) and secrets (Windows Credential Manager via keyring)."""
import json
import logging
import math
import os
import re
import threading
import time
from pathlib import Path

import keyring

APP_NAME = "JarvisAssistant"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
HOME.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = HOME / "settings.json"
LAST_GOOD = HOME / "settings.last-good.json"
log = logging.getLogger("config")

SECRET_KEYS = ("gemini_api_key", "anthropic_api_key", "openai_api_key", "openrouter_api_key", "bazaarlink_api_key", "orcarouter_api_key", "groq_api_key",
               "mistral_api_key", "deepseek_api_key", "xai_api_key", "custom_api_key",
               "elevenlabs_api_key", "fish_api_key", "discord_bot_token", "google_client_secret", "github_token",
               "notion_token", "slack_bot_token", "telegram_bot_token", "home_token", "google_places_key", "ecovacs_password", "composio_api_key")

DEFAULTS = {
    "assistant_name": "Jarvis",
    "user_name": "",
    "honorific": "sir",              # added to the end of every reply; empty = off
    # focus mode (study / do not disturb)
    "focus_mode": "block",           # block = block what's listed | allow = block everything except what's listed
    "focus_minutes": 45,
    "focus_strict": True,            # to use a blocked thing you must give a reason; to end early you need the passkey or the puzzle
    "focus_passkey": "",             # salted hash, never the passkey itself
    "focus_pause_notifications": True,
    "focus_toasts_off": False,         # focus mode has switched Windows notifications off, so it must switch them on again
    "focus_app_toasts_off": [],        # the apps whose notifications focus mode switched off, to switch on again
    "focus_block_apps": ["Instagram", "CapCut"],
    "focus_block_sites": ["veck.io", "youtube.com"],
    "focus_allow_apps": [],
    "focus_allow_sites": ["classroom.google.com", "docs.google.com", "drive.google.com", "google.com", "wikipedia.org"],
    "focus_session": {},             # the running session, kept so a restart of Jarvis resumes it
    "focus_tell_friends": True,        # when focus mode starts, the JARVIS bot tells your saved Discord friends you're studying and how to reach it
    "focus_discord_assistant": True,  # while focus mode is on, the JARVIS bot answers friends on Discord (switched off again afterwards)
    "discord_assistant_auto": False,   # True while focus mode switched the assistant on by itself (so it is switched off again after)
    "personality": "jarvis",         # how Jarvis talks: a key of personality.MODES
    "confirm_close": False,          # ask before closing apps
    "confirm_sends": False,          # ask before sending messages/emails the user asked for
    "routines": {},                # "focus mode": ["close discord", "open notepad"]
    # voice input
    "mic_enabled": True,
    "wake_word_enabled": True,
    "input_mode": "wake_word",       # wake_word = say "Hey Jarvis" | push_to_talk = hold a key and speak
    "ptt_key": "ControlRight",       # the hold-to-talk key (KeyboardEvent.code names joined by +, e.g. "ControlLeft+Space")
    "wake_threshold": 0.5,
    "wake_model": "hey_jarvis",      # hey_jarvis | alexa | hey_mycroft | hey_rhasspy | path to your own .onnx model
    "wake_phrase_label": "",         # what to call a custom wake word on screen, e.g. "Hey Friday"
    "stt_model": "base.en",          # tiny.en is faster, small.en more accurate
    "follow_up_mode": "smart",       # smart = listen again only when Jarvis asked something | always | off
    "follow_up_seconds": 6,          # how long to listen after a reply without the wake word
    "silence_end_ms": 900,
    # voice output
    "tts_provider": "edge",          # edge | elevenlabs | fish | windows | kokoro (offline)
    "kokoro_voice": "bm_george",     # the offline voice: a key of speech.KOKORO_VOICES
    "kokoro_speed": 1.0,             # offline voice speed (0.7 slower to 1.3 faster)
    "edge_voice": "en-GB-RyanNeural",
    "edge_rate": "-5%",
    "edge_pitch": "-8Hz",
    "elevenlabs_voice_id": "",
    "elevenlabs_model": "eleven_flash_v2_5",
    "elevenlabs_stability": 0.55,
    "elevenlabs_similarity": 0.75,
    "elevenlabs_style": 0.1,
    "fish_voice_id": "",             # a voice from fish.audio: its link or ID
    "fish_model": "s2.1-pro-free",   # s2.1-pro-free = Fish Audio's free developer tier
    "fish_speed": 1.0,
    "tts_volume": 1.0,
    # brain
    "llm_provider": "gemini",        # a key of providers.PROVIDERS, or "off"
    "gemini_model": "gemini-2.5-flash-lite",
    "anthropic_model": "claude-opus-5-5",
    "anthropic_effort": "low",       # low = quickest replies; medium/high think harder
    "openai_model": "gpt-5-mini",
    "openrouter_model": "openrouter/auto",
    "bazaarlink_model": "auto:free",
    "orcarouter_model": "orcarouter/free",
    "llm_backups": None,             # [{"id", "provider", "model"}] in order; None = not set yet (reads old llm_backup_1..3)
    "groq_model": "openai/gpt-oss-120b",
    "mistral_model": "mistral-small-latest",
    "deepseek_model": "deepseek-chat",
    "xai_model": "grok-4",
    "custom_model": "",
    "custom_url": "http://127.0.0.1:1234/v1",
    "ollama_model": "qwen2.5:3b",
    "ai_mode": "",                   # "" = the provider above and its backups; "split" = local, with Groq for heavy tasks; "local"; "groq"
    "learn_from_chat": False,        # keep notes about you from what you say to Jarvis
    "learn_local": False,            # take those notes with the local model only, even in split mode
    "search_first": False,           # search the web before answering anything that needs up-to-date facts
    "instagram_alerts": True,        # tell you (and call, if you are out) when a video takes off
    "catchup_enabled": False,        # once a day, collect headlines on your topics
    "catchup_topics": "AI and technology, world, sports, video games",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_think": False,           # let thinking models (Qwen3.5...) reason before answering: smarter but much slower
    "history_turns": 8,
    "stream_replies": True,          # start speaking while the AI is still writing its answer
    "vision_model": "",              # model for "what's on my screen"; empty = the chat model (OpenRouter picks a free one)
    # background agent
    "agent_enabled": True,
    "agent_interval_min": 45,        # how often it checks Classroom, Gmail and phone notifications
    "agent_school_senders": "",      # one per line: teacher emails, @school-domain, WhatsApp group names
    "agent_not_tasks": [],           # titles you marked "Not a task"
    "agent_personal_todos": True,    # also find to-dos in personal messages (Gmail, WhatsApp, ...), not just school ones
    "agent_whatsapp": True,          # read WhatsApp Desktop's chat list on this PC (latest message of each chat)
    "agent_daily_budget": 25,        # AI requests per day the agent may use
    "ai_daily_limit": 50,            # your AI plan's daily request limit (OpenRouter free: about 50)
    "ai_chat_reserve": 15,           # requests always kept for your own chat
    "agent_last_run": 0,
    "agent_told": {},                # problems only you can fix (an expired sign-in), so each is announced once
    "agent_auto_prepare": True,      # prepare drafts of new assignments (presentations, documents, notes) by itself
    "agent_output_dir": "",          # where prepared work is saved; empty = Documents\School Projects
    "classroom_enabled": False,
    # Jarvis's team: each agent can be switched off and has a share of the day's AI requests
    "team_mode": True,               # Jarvis passes work to specialists (off = one AI with every tool, as before)
    "agent_jarvis_on": True, "agent_jarvis_budget": 15,
    "agent_scholar_on": True, "agent_scholar_budget": 10,
    "agent_forge_on": True, "agent_forge_budget": 15,
    "agent_herald_on": True, "agent_herald_budget": 3,
    "agent_operator_on": True, "agent_operator_budget": 2,
    "agent_scout_on": True, "agent_scout_budget": 5,
    "agent_builder_on": True, "agent_builder_budget": 2,
    # welcome-back briefing
    "briefing_enabled": True,        # brief me when I come back to the laptop
    "briefing_away_min": 30,         # how long away counts as "away"
    "briefing_speak": True,          # say it out loud (otherwise just show it)
    "last_briefing": 0,
    "quiet_hours": "22-7",           # no spoken reminders between these hours
    # background core and remote access
    "port": 8765,                    # local server for the dashboard, the orb and the phone
    "phone_screen": True,            # the Jarvis app on your phone may show this screen live
    "phone_device": "",              # the KDE Connect phone to use when several are paired: its name or id; empty = whichever is reachable
    "update_check": True,            # look for a newer JARVIS once a day, and ask before installing it
    "update_checked": 0,             # when that was last done
    "always_approve": [],           # kinds of approval card answered "Always approve" (brain.approve_always)
    "user_out": False,               # you are out: ring the Jarvis app on your phone when something comes up
    "keep_awake_on_ac": True,        # stop idle sleep while plugged in, so background work and the phone keep working
    "remote_host": "",               # this laptop's Tailscale name, e.g. laptop.tail1234.ts.net (filled in automatically)
    # desktop extras
    "game_mode_auto": True,          # pause wake-word listening while a game is in the foreground
    "overlay_enabled": False,        # small always-on-top orb
    "ui_low_power": False,           # flat 2D core instead of the 3D one
    "private_mode": True,            # never send mail/calendar/tasks/Discord content to a cloud AI
    # desktop
    "browser_path": "",              # empty = Google Chrome
    "chrome_is_default": False,      # set once an old Opera GX setting has been moved over to Chrome
    "schedules": [],                 # jobs on a timetable (extras.py)
    "skills": {},                    # how you showed Jarvis to do things
    "wikipedia_contact": "",         # a web address or e-mail sent to Wikipedia so explanations can show its photos; empty = no photos
    "last_build": "",                # the folder of the last website Claude Code built
    # integrations (each must be enabled explicitly)
    "ms_client_id": "",
    "ms_enabled": False,
    "google_client_id": "",
    "google_enabled": False,
    "github_enabled": False,
    "weather_place": "",             # e.g. "Dubai"; empty = ask each time
    "outlook_classic_enabled": False,
    "discord_enabled": False,
    "discord_channels": [],          # [{"id": "...", "name": "announcements"}]
    "whatsapp_enabled": True,
    "whatsapp_contacts": {},         # {"Sam": "971500000000"}: stays on this PC
    "discord_assistant_enabled": False,   # the JARVIS bot answers friends who message it, as your personal assistant
    "discord_assistant_scope": "contacts",   # contacts = only friends saved under Friends' nicknames | everyone = anyone who messages the bot
    "discord_assistant_only_focus": False,   # only answer while focus mode is on
    "discord_assistant_status": "busy studying",
    "discord_assistant_facts": "He is a student and is busy studying right now.",   # the ONLY things it may say about you
    "discord_contacts": {},         # {"Zoro": {"name": "xX_z0r0_Xx", "id": ""}}: the nickname you say -> their Discord name; stays on this PC
    "whatsapp_read": True,           # read WhatsApp Desktop's chat list (names, last message preview, unread)
    "notion_enabled": False,
    "notion_page_id": "",            # page notes are added to; empty = most recently edited shared page
    "slack_enabled": False,
    "telegram_enabled": False,
    "telegram_chats": {},            # chats that have messaged the bot: {"Sam": 12345}
    "telegram_unread": [],           # Telegram messages you haven't had read out yet
    "home_enabled": False,
    "home_url": "",                  # e.g. http://homeassistant.local:8123
    "builder_account_confirmed": False,  # the user says the signed-in Claude Code account is theirs to use (tools/builder.py)
    "builder_ai": "auto",                # "auto" (whichever is signed in), "claude" or "codex"
    "builder_timeout_min": 20,
    "ecovacs_enabled": False,        # Ecovacs Deebot vacuum (tools/vacuum.py)
    "ecovacs_user": "",              # the Ecovacs account's email; its password lives in the keyring
    "ecovacs_country": "ae",         # two-letter country the account was made in
    "ecovacs_device_id": "",         # random id this PC uses with Ecovacs, made once
    "ecovacs_python": "",            # optional: path to a Python 3.13+ that has deebot-client (default: .vacuum-venv)
}


def usable(key, value):
    """False for a number setting given nothing or not a number (an emptied box): whatever reads it would break."""
    default = DEFAULTS.get(key)
    if isinstance(default, bool) or not isinstance(default, (int, float)):
        return True
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


class Settings:
    def __init__(self):
        self._lock = threading.Lock()
        self._data = dict(DEFAULTS)
        self._disk, self._stamp = {}, None   # what the file held when it was last read or written, to notice edits by hand
        self.problem = ""                    # what to tell the user when the file couldn't be read
        self._unread = False                 # True while the file holds something that couldn't be read or copied
        if SETTINGS_FILE.exists():
            saved = self._read()
            if saved is None and LAST_GOOD.exists():
                saved = self._read(LAST_GOOD)
                if saved is not None:
                    self.problem += " I'm using your settings from the last time they worked."
            elif saved is not None:
                try:
                    LAST_GOOD.write_text(json.dumps(saved, indent=2), encoding="utf-8")
                except OSError as e:
                    log.warning("couldn't keep a spare copy of the settings: %s", e)
            self._data.update({k: v for k, v in (saved or {}).items() if usable(k, v)})
            self._disk = json.loads(json.dumps(saved or {}))
        if not self._data.get("chrome_is_default"):      # Jarvis used to start out with Opera GX
            if str(self._data.get("browser_path", "")).lower().endswith("opera.exe"):
                self._data["browser_path"] = ""
            self._data["chrome_is_default"] = True

    def _read(self, path=None):
        """The settings in the file, or None if it can't be read. An unreadable file is copied first, never just replaced."""
        path = path or SETTINGS_FILE
        try:
            self._stamp = SETTINGS_FILE.stat().st_mtime_ns
        except OSError:
            pass
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))   # Notepad may add a BOM
            if isinstance(data, dict):
                return data
            why = "it isn't a list of settings"
        except (OSError, ValueError) as e:
            why = str(e)
        if path != SETTINGS_FILE:
            return None
        log.error("the settings file can't be read: %s", why)
        self.problem = f"I couldn't read your settings file ({why[:120]})."
        self._unread = not self._keep_copy()
        return None

    def _keep_copy(self):
        copy = SETTINGS_FILE.with_name(f"settings.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
        try:
            copy.write_bytes(SETTINGS_FILE.read_bytes())
        except OSError as e:
            log.error("couldn't copy the settings file: %s", e)
            return False
        self.problem += f" I kept a copy of it as {copy.name}."
        return True

    def _take_edits(self):
        """Someone may have edited the file while Jarvis runs: keep what they changed instead of writing over it."""
        try:
            if SETTINGS_FILE.stat().st_mtime_ns == self._stamp:
                return
        except OSError:
            return
        for k, v in (self._read() or {}).items():
            if k in DEFAULTS and not k.startswith(("focus_passkey", "focus_session")) and v != self._disk.get(k, DEFAULTS[k]) and usable(k, v):
                self._data[k] = v

    def get(self, key, default=None):
        return self._data.get(key, DEFAULTS.get(key, default))

    def __getitem__(self, key):
        return self.get(key)

    def update(self, values: dict):
        with self._lock:
            self._take_edits()
            for k, v in values.items():
                if k in DEFAULTS and usable(k, v):
                    self._data[k] = v
            if self._unread and not self._keep_copy():
                return            # the file still can't be read or copied: leave it alone
            self._unread = False
            text = json.dumps(self._data, indent=2)
            tmp = SETTINGS_FILE.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(SETTINGS_FILE)
            self._disk, self._stamp = json.loads(text), SETTINGS_FILE.stat().st_mtime_ns

    def public(self):
        d = dict(self._data)
        d.pop("focus_passkey", None)   # the (hashed) strict-mode passkey is never sent to the pages
        return d


def get_secret(name: str) -> str:
    try:
        return keyring.get_password(APP_NAME, name) or ""
    except Exception:
        return ""


def set_secret(name: str, value: str):
    if name not in SECRET_KEYS and not re.match(r"^backup_[a-z0-9]{4,16}_api_key$", name):
        raise ValueError("unknown secret")
    if value:
        keyring.set_password(APP_NAME, name, value)
    else:
        try:
            keyring.delete_password(APP_NAME, name)
        except Exception:
            pass


def secret_status():
    out = {k: bool(get_secret(k)) for k in SECRET_KEYS}
    for b in settings.get("llm_backups") or []:  # each backup's own key
        if isinstance(b, dict) and re.match(r"^[a-z0-9]{4,16}$", str(b.get("id", ""))):
            out[f"backup_{b['id']}_api_key"] = bool(get_secret(f"backup_{b['id']}_api_key"))
    return out


settings = Settings()
