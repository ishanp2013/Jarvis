"""Global hold-to-talk key (works while any other window is in front).

Polls the Windows key state a few dozen times a second, so it needs no extra package and no admin rights.
It never swallows the key: other programs still see it, so pick a key you don't use for anything else
(the default is the right Ctrl key). A combination such as "ControlLeft+Space" works too.
Keys are stored by their browser `KeyboardEvent.code` name, so the dashboard can capture them directly.
"""
import ctypes
import logging
import threading
import time

log = logging.getLogger("hotkey")

DEFAULT_KEY = "ControlRight"

_NAMED = {
    "ControlLeft": 0xA2, "ControlRight": 0xA3, "ShiftLeft": 0xA0, "ShiftRight": 0xA1,
    "AltLeft": 0xA4, "AltRight": 0xA5, "MetaLeft": 0x5B, "MetaRight": 0x5C,
    "Space": 0x20, "Tab": 0x09, "CapsLock": 0x14, "Backquote": 0xC0, "Minus": 0xBD, "Equal": 0xBB,
    "BracketLeft": 0xDB, "BracketRight": 0xDD, "Backslash": 0xDC, "Semicolon": 0xBA, "Quote": 0xDE,
    "Comma": 0xBC, "Period": 0xBE, "Slash": 0xBF, "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
    "PageUp": 0x21, "PageDown": 0x22, "ScrollLock": 0x91, "Pause": 0x13, "ContextMenu": 0x5D,
    "ArrowLeft": 0x25, "ArrowUp": 0x26, "ArrowRight": 0x27, "ArrowDown": 0x28,
    "NumpadAdd": 0x6B, "NumpadSubtract": 0x6D, "NumpadMultiply": 0x6A, "NumpadDivide": 0x6F, "NumpadDecimal": 0x6E,
}
# Keys that must never be the talk key: typing, Enter/Backspace/Escape (Escape stops Jarvis) and Caps Lock-style traps.
_BLOCKED = {"Enter", "NumpadEnter", "Backspace", "Escape"}


def vk_for(code):
    """Windows virtual-key code for a KeyboardEvent.code name, or None."""
    if code in _NAMED:
        return _NAMED[code]
    if len(code) == 4 and code.startswith("Key") and code[3].isalpha():
        return ord(code[3].upper())
    if len(code) == 6 and code.startswith("Digit") and code[5].isdigit():
        return ord(code[5])
    if code.startswith("F") and code[1:].isdigit() and 1 <= int(code[1:]) <= 24:
        return 0x70 + int(code[1:]) - 1
    if code.startswith("Numpad") and code[6:].isdigit() and len(code) == 7:
        return 0x60 + int(code[6:])
    return None


def parse(key):
    """'ControlLeft+Space' -> [0xA2, 0x20]; None when any part is unknown or not allowed."""
    parts = [p for p in str(key or "").split("+") if p]
    if not 1 <= len(parts) <= 3 or any(p in _BLOCKED for p in parts):
        return None
    vks = [vk_for(p) for p in parts]
    return None if None in vks else vks


def label(key):
    """Friendly text for a stored key, e.g. 'ControlRight' -> 'Right Ctrl'."""
    names = {"ControlLeft": "Left Ctrl", "ControlRight": "Right Ctrl", "ShiftLeft": "Left Shift", "ShiftRight": "Right Shift",
             "AltLeft": "Left Alt", "AltRight": "Right Alt", "MetaLeft": "Left Windows", "MetaRight": "Right Windows",
             "Backquote": "`", "Minus": "-", "Equal": "=", "BracketLeft": "[", "BracketRight": "]", "Backslash": "\\",
             "Semicolon": ";", "Quote": "'", "Comma": ",", "Period": ".", "Slash": "/", "CapsLock": "Caps Lock",
             "ArrowLeft": "Left arrow", "ArrowRight": "Right arrow", "ArrowUp": "Up arrow", "ArrowDown": "Down arrow"}

    def one(p):
        if p in names:
            return names[p]
        if p.startswith("Key") and len(p) == 4:
            return p[3]
        if p.startswith("Digit"):
            return p[5:]
        if p.startswith("Numpad") and len(p) == 7:
            return "Numpad " + p[6]
        return p
    return " + ".join(one(p) for p in str(key or "").split("+") if p)


class HoldToTalk:
    """Calls on_press() when the chosen key (combination) goes down and on_release() when it comes up."""

    def __init__(self, get_key, enabled, on_press, on_release):
        self.get_key, self.enabled, self.on_press, self.on_release = get_key, enabled, on_press, on_release
        self.down = False
        try:
            self._state = ctypes.windll.user32.GetAsyncKeyState
        except Exception:  # not Windows
            self._state = None
        if self._state:
            threading.Thread(target=self._loop, daemon=True, name="hold-to-talk").start()

    def _held(self, vks):
        return all(self._state(v) & 0x8000 for v in vks)

    def _loop(self):
        while True:
            time.sleep(0.03)
            try:
                vks = parse(self.get_key()) if self.enabled() else None
                held = bool(vks) and self._held(vks)
                if held and not self.down:
                    self.down = True
                    self.on_press()
                elif not held and self.down:
                    self.down = False
                    self.on_release()
            except Exception:
                log.exception("hold-to-talk")
                time.sleep(1)
