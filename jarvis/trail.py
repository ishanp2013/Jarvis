"""The glowing line behind your mouse while you hold the talk key, so you can see what you're circling.
Run as its own small program: one "x y" (real pixels) per line on stdin. Closing stdin ends it. Clicks pass straight through."""
import ctypes
import math
import queue
import sys
import threading
import tkinter as tk


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    user32 = ctypes.windll.user32
    left, top, width, height = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))      # every monitor
    clear, edge, gold, core, dark = "#ff00fe", "#5a3200", "#ffb040", "#fff1d8", "#120c04"          # JARVIS's colours
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", clear)
    root.configure(bg=clear)
    canvas = tk.Canvas(root, width=width, height=height, bg=clear, highlightthickness=0)
    canvas.pack()
    root.geometry(f"{width}x{height}+{left}+{top}")
    round_ends = {"capstyle": "round", "joinstyle": "round", "smooth": True, "state": "hidden"}
    lines = [canvas.create_line(0, 0, 0, 0, fill=edge, width=11, **round_ends),
             canvas.create_line(0, 0, 0, 0, fill=gold, width=6, **round_ends),
             canvas.create_line(0, 0, 0, 0, fill=core, width=2, **round_ends)]
    # JARVIS himself rides beside the pointer: his turning ball of dots
    back = canvas.create_oval(0, 0, 0, 0, fill=dark, outline=gold, width=2, state="hidden")
    ball = []
    for i in range(40):                                      # spread evenly over a sphere
        y = 1 - 2 * (i + .5) / 40
        r, a = math.sqrt(1 - y * y), i * 2.39996
        ball.append((r * math.cos(a), y, r * math.sin(a), canvas.create_oval(0, 0, 0, 0, width=0, state="hidden")))
    root.update_idletasks()
    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    style = user32.GetWindowLongW(hwnd, -20)
    # layered, clicks pass through, not in the taskbar, never takes focus
    user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)

    inbox, path, tick = queue.Queue(), [], [0]

    def read():
        for line in sys.stdin:
            inbox.put(line)
        inbox.put(None)

    def draw():
        while not inbox.empty():
            line = inbox.get()
            if line is None:
                root.destroy()
                return
            x, y = line.split()
            path.extend((int(x) - left, int(y) - top))
        if len(path) >= 4:
            for item in lines:
                canvas.coords(item, *path)
                canvas.itemconfigure(item, state="normal")
            tick[0] += 1
            x = path[-2] + 46 if path[-2] + 80 < width else path[-2] - 46
            y = path[-1] - 46 if path[-1] > 80 else path[-1] + 46
            size = 27 + 2 * math.sin(tick[0] / 9)          # breathing
            canvas.coords(back, x - size - 4, y - size - 4, x + size + 4, y + size + 4)
            canvas.itemconfigure(back, state="normal")
            turn = tick[0] / 28
            for bx, by, bz, dot in ball:
                px, depth = bx * math.cos(turn) + bz * math.sin(turn), (bz * math.cos(turn) - bx * math.sin(turn) + 1) / 2
                d = 0.8 + 2 * depth
                canvas.coords(dot, x + px * size - d, y + by * size - d, x + px * size + d, y + by * size + d)
                canvas.itemconfigure(dot, state="normal", fill=core if depth > .85 else gold if depth > .4 else "#8a5a14")
        root.after(16, draw)

    threading.Thread(target=read, daemon=True).start()
    draw()
    root.after(70_000, root.destroy)        # never stays behind
    root.mainloop()


if __name__ == "__main__":
    main()
