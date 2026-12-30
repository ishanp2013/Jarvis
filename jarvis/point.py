"""The "click here" marker for "show me where": a ring round one spot with a label, which clicks pass straight through.
Run as its own small program: python point.py left top right bottom "label". Jarvis ends it when you've clicked."""
import ctypes
import sys
import tkinter as tk


PAD, GAP = 8, 6


def layout(target, label, screen):
    """Where everything goes: (window x, y, width, height), the ring and the label's box inside it. target and screen: (left, top, right,
    bottom); label: its (width, height). The label goes under the ring, else above, beside or on its edge, and is always on the screen."""
    L, T, R, B = screen
    lw, lh = min(label[0], R - L), min(label[1], B - T)
    ring = [max(target[0] - PAD, L), max(target[1] - PAD, T), min(max(target[2], target[0] + 24) + PAD, R), min(max(target[3], target[1] + 24) + PAD, B)]
    ring[2], ring[3] = max(ring[2], ring[0] + 24), max(ring[3], ring[1] + 24)
    x = min(max((ring[0] + ring[2] - lw) // 2, L), R - lw)
    y = min(max((ring[1] + ring[3] - lh) // 2, T), B - lh)
    if ring[3] + GAP + lh <= B:
        y = ring[3] + GAP
    elif ring[1] - GAP - lh >= T:
        y = ring[1] - GAP - lh
    elif ring[2] + GAP + lw <= R:
        x = ring[2] + GAP
    elif ring[0] - GAP - lw >= L:
        x = ring[0] - GAP - lw
    else:                                    # it fills the screen: along its bottom edge
        y = B - lh
    l, t, r, b = min(ring[0], x), min(ring[1], y), max(ring[2], x + lw), max(ring[3], y + lh)
    return (l, t, r - l, b - t), (ring[0] - l, ring[1] - t, ring[2] - l, ring[3] - t), (x - l, y - t, x - l + lw, y - t + lh)


def monitor(target):
    """The screen the target is on, as (left, top, right, bottom)."""
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    user32 = ctypes.windll.user32
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    info = Info(size=ctypes.sizeof(Info))
    spot = wintypes.POINT((target[0] + target[2]) // 2, (target[1] + target[3]) // 2)
    user32.GetMonitorInfoW(ctypes.c_void_p(user32.MonitorFromPoint(spot, 2)), ctypes.byref(info))
    return info.all.left, info.all.top, info.all.right, info.all.bottom


def main(left, top, right, bottom, label):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    clear, gold = "#ff00fe", "#ffb040"
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", clear)
    root.configure(bg=clear)
    canvas = tk.Canvas(root, bg=clear, highlightthickness=0)
    canvas.pack()
    text = canvas.create_text(0, 0, text=label[:300], fill="#120c04", font=("Segoe UI", 12, "bold"), width=420, justify="center")
    a, b, c, d = canvas.bbox(text)
    target = (left, top, right, bottom)
    (x, y, w, h), ring, box = layout(target, (c - a + 20, d - b + 12), monitor(target))
    canvas.configure(width=w, height=h)
    canvas.create_rectangle(ring[0] + 3, ring[1] + 3, ring[2] - 3, ring[3] - 3, outline=gold, width=5)
    canvas.create_rectangle(*box, fill=gold, outline=gold)
    canvas.coords(text, (box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    canvas.tag_raise(text)
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
    style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
    # layered, clicks pass through, not in the taskbar, never takes focus
    ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
    root.after(120_000, root.destroy)        # never stays behind
    root.mainloop()


if __name__ == "__main__":
    main(*map(int, sys.argv[1:5]), sys.argv[5])
