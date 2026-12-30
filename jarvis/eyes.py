"""Fast eyes for screen control: a picture of one window, and the words on it with their places.

Windows' own text reader (Windows.Media.Ocr) does the reading, in one small helper process that stays open (jarvis/ocr.ps1), so a whole
window takes about a tenth of a second and nothing leaves this PC or is saved to disk. It lets Jarvis work in apps that don't tell
Windows about their buttons, such as Telegram."""
import atexit
import ctypes
import logging
import struct
import subprocess
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger("eyes")
HELPER = Path(__file__).with_name("ocr.ps1")
MAX_SIDE = 2500                 # the text reader's own limit is a little higher
_lock = threading.Lock()
_proc = None


def real_pixels():
    """Work in real screen pixels on this thread, whatever the display scaling is."""
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))


def grab(rect):
    """The screen inside (left, top, right, bottom) as an array of (height, width, 3) RGB values."""
    import win32con
    import win32gui
    import win32ui
    left, top, right, bottom = rect
    w, h = max(1, right - left), max(1, bottom - top)
    desk = win32gui.GetDesktopWindow()
    src = win32gui.GetWindowDC(desk)
    sdc = win32ui.CreateDCFromHandle(src)
    mdc = sdc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(sdc, w, h)
    mdc.SelectObject(bmp)
    try:
        mdc.BitBlt((0, 0), (w, h), sdc, (left, top), win32con.SRCCOPY)
        return np.frombuffer(bmp.GetBitmapBits(True), dtype=np.uint8).reshape(h, w, 4)[:, :, 2::-1]
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        mdc.DeleteDC()
        sdc.DeleteDC()
        win32gui.ReleaseDC(desk, src)


def grey(rgb):
    return (rgb[:, :, 0] * 0.3 + rgb[:, :, 1] * 0.59 + rgb[:, :, 2] * 0.11).astype(np.uint8)


def _helper():
    global _proc
    if _proc is None or _proc.poll() is not None:
        _proc = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HELPER)], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        if _proc.stdout.readline().strip() != b"ready":
            raise RuntimeError("Windows' text reader didn't start.")
    return _proc


def warm_up():
    """Start the helper ahead of time (it takes about two seconds the first time)."""
    try:
        with _lock:
            _helper()
    except Exception as e:
        log.warning("text reader: %s", e)


@atexit.register
def close():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.kill()
    _proc = None


def parse(answer):
    """[(text, left, top, right, bottom)]: the reader's lines, split where a wide gap shows they are separate columns."""
    out = []
    for line in answer.split("\x1e"):
        words = []
        for w in line.split("\t"):
            p = w.strip("\r\n").split(",", 4)
            if len(p) == 5 and p[4]:
                x, y, ww, h = map(int, p[:4])
                words.append((p[4], x, y, x + ww, y + h))
        part = []
        for w in words + [None]:
            if part and (w is None or w[1] - part[-1][3] > 1.7 * max(8, w[4] - w[2], part[-1][4] - part[-1][2])):
                out.append((" ".join(p[0] for p in part), min(p[1] for p in part), min(p[2] for p in part),
                            max(p[3] for p in part), max(p[4] for p in part)))
                part = []
            if w:
                part.append(w)
    return out


def read(picture):
    """The words in a grey picture, with their places in it. [] when the reader isn't available."""
    global _proc
    big = max(picture.shape) / MAX_SIDE
    if big > 1:                                  # a very large screen: read it a little smaller, and put the places back afterwards
        from .tools.screen import shrink
        picture = shrink(picture, 1 / big)
    h, w = picture.shape
    timer = None
    try:
        with _lock:
            p = _helper()
            timer = threading.Timer(8, p.kill)       # never hang on a stuck reader
            timer.start()
            p.stdin.write(struct.pack("<ii", w, h) + picture.tobytes())
            p.stdin.flush()
            answer = p.stdout.readline().decode("utf-8", "replace")
        found = parse(answer)
        return [(text, *(round(v * big) for v in place)) for text, *place in found] if big > 1 else found
    except Exception as e:
        log.warning("couldn't read the window: %s", e)
        close()
        return []
    finally:
        if timer:
            timer.cancel()
