"""The "click here" marker for "show me where": a ring round one spot with a label, which clicks pass straight through.
Run as its own small program: python point.py left top right bottom "label". Jarvis ends it when you've clicked."""
import ctypes
import sys
import tkinter as tk


def main(left, top, right, bottom, label):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    pad, clear, gold = 8, "#ff00fe", "#ffb040"
    w, h = max(right - left, 24) + 2 * pad, max(bottom - top, 24) + 2 * pad
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", clear)
    root.configure(bg=clear)
    wide = max(w, 360)
    screen_h = root.winfo_screenheight()
    below = top - pad + h + 70 < screen_h
    x, y = left - pad - (wide - w) // 2, top - pad if below else top - pad - 70
    canvas = tk.Canvas(root, width=wide, height=h + 70, bg=clear, highlightthickness=0)
    canvas.pack()
    at = 0 if below else 70
    canvas.create_rectangle((wide - w) // 2 + 3, at + 3, (wide + w) // 2 - 3, at + h - 3, outline=gold, width=5)
    text = canvas.create_text(wide // 2, h + 34 if below else 34, text=label[:90], fill="#120c04", font=("Segoe UI", 12, "bold"),
                              width=wide - 24, justify="center")
    a, b, c, d = canvas.bbox(text)
    canvas.tag_lower(canvas.create_rectangle(a - 10, b - 6, c + 10, d + 6, fill=gold, outline=gold), text)
    root.geometry(f"{wide}x{h + 70}+{x}+{y}")
    root.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
    style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
    # layered, clicks pass through, not in the taskbar, never takes focus
    ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
    root.after(120_000, root.destroy)        # never stays behind
    root.mainloop()


if __name__ == "__main__":
    main(*map(int, sys.argv[1:5]), sys.argv[5])
