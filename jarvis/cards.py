"""The floating cards Jarvis shows while he explains something. Run as its own small program; it reads one JSON line per card
from stdin: {"kind": "points|timeline|flow|tiles|photo", "title": ..., "items": [{"label", "text"}], "path": ..., "groups": [...]}
or {"caption": "..."}. Cards stack down the left of the screen, drag to move, and close with the x. They leave on their own a
while after he has finished."""
import json
import queue
import sys
import threading
import tkinter as tk

BACK, EDGE, INK, GOLD, BLUE, DIM = "#0e0a06", "#8a6324", "#fbeed8", "#ffb040", "#6fb3ff", "#c9b08a"
WIDE, LINGER = 360, 30_000


class Stack:
    def __init__(self):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.root = tk.Tk()
        self.root.withdraw()
        self.cards, self.caption, self.photos = [], None, []
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.root.after(100, self._take)

    def _read(self):
        for line in sys.stdin.buffer:
            self.lines.put(line.decode("utf-8", "replace"))
        self.lines.put(None)

    def _take(self):
        while True:
            try:
                line = self.lines.get_nowait()
            except queue.Empty:
                break
            if line is None:
                self.root.after(LINGER, self.root.destroy)
                return
            try:                                     # one odd line mustn't stop the cards after it
                data = json.loads(line)
                if "caption" in data:
                    self._say(data["caption"])
                else:
                    self.show(data)
            except Exception as e:
                print("card:", e, file=sys.stderr)
        self.root.after(100, self._take)

    def _window(self):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-alpha", 0.0)
        w.configure(bg=EDGE)

        def fade(a=0.0):
            if w.winfo_exists():
                w.attributes("-alpha", min(a, 0.98))
                if a < 0.98:
                    w.after(25, fade, a + 0.12)

        fade()
        return w

    def _say(self, text):
        """What he's saying, along the bottom of the screen."""
        if self.caption is None or not self.caption.winfo_exists():
            self.caption = self._window()
            tk.Label(self.caption, bg=BACK, fg=INK, font=("Segoe UI", 13), wraplength=620, padx=16, pady=10,
                     justify="center").pack(padx=1, pady=1)
        self.caption.winfo_children()[0].configure(text=str(text)[:300])
        self.caption.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.caption.geometry(f"+{(sw - self.caption.winfo_reqwidth()) // 2}+{sh - self.caption.winfo_reqheight() - 90}")

    def show(self, card):
        w = self._window()
        card = {**card, "items": [i if isinstance(i, dict) else {"text": str(i)} for i in card.get("items") or [] if i]}
        c = tk.Canvas(w, width=WIDE, height=10, bg=BACK, highlightthickness=0)
        c.pack(padx=1, pady=1)
        title = c.create_text(14, 12, anchor="nw", text=str(card.get("title", ""))[:80], fill=GOLD, font=("Segoe UI", 12, "bold"), width=WIDE - 48)
        close = c.create_text(WIDE - 16, 14, text="✕", fill=DIM, font=("Segoe UI", 11))
        c.tag_bind(close, "<Button-1>", lambda e: w.destroy())
        y = c.bbox(title)[3] + 10
        parts = []                                   # drawn hidden, then shown one at a time
        try:
            draw = {"timeline": self._timeline, "flow": self._flow, "tiles": self._tiles, "photo": self._photo}.get(card.get("kind"), self._points)
            y = draw(c, y, card, parts)
        except Exception as e:
            print("card:", e, file=sys.stderr)
        c.configure(height=y + 10)
        for group in parts:
            for item in group:
                c.itemconfigure(item, state="hidden")

        def reveal(n=0):
            if n < len(parts) and w.winfo_exists():
                for item in parts[n]:
                    c.itemconfigure(item, state="normal")
                w.after(350, reveal, n + 1)

        reveal()
        drag = {}
        c.bind("<ButtonPress-1>", lambda e: drag.update(x=e.x_root - w.winfo_x(), y=e.y_root - w.winfo_y()), add="+")
        c.bind("<B1-Motion>", lambda e: (setattr(w, "moved", True), w.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}")))
        self.cards.append((w, y + 12))
        self._arrange()

    def _arrange(self):
        self.cards = [(w, h) for w, h in self.cards if w.winfo_exists() and not getattr(w, "moved", False)]      # one you dragged stays there
        room = self.root.winfo_screenheight() - 220
        while len(self.cards) > 1 and sum(h + 10 for _, h in self.cards) > room:
            self.cards.pop(0)[0].destroy()
        y = 60
        for w, h in self.cards:
            w.geometry(f"+24+{y}")
            y += h + 10

    def _text(self, c, x, y, text, fill=INK, size=10, width=WIDE - 28, bold=False):
        item = c.create_text(x, y, anchor="nw", text=str(text)[:220], fill=fill, width=width,
                             font=("Segoe UI", size, "bold" if bold else "normal"))
        return item, c.bbox(item)[3]

    def _points(self, c, y, card, parts):
        for it in card.get("items", [])[:6]:
            dot = c.create_oval(16, y + 7, 22, y + 13, fill=GOLD, outline="")
            words = ": ".join(x for x in (it.get("label", ""), it.get("text", "")) if x)
            item, bottom = self._text(c, 32, y, words, width=WIDE - 46)
            parts.append((dot, item))
            y = bottom + 7
        return y

    def _timeline(self, c, y, card, parts):
        last = None
        for it in card.get("items", [])[:7]:
            group = []
            if last is not None:
                group.append(c.create_line(21, last, 21, y + 6, fill=EDGE, width=2))
            group.append(c.create_oval(15, y + 3, 27, y + 15, fill=GOLD, outline=""))
            when, bottom = self._text(c, 38, y, it.get("label", ""), fill=GOLD, bold=True, width=WIDE - 52)
            what, bottom = self._text(c, 38, bottom, it.get("text", ""), width=WIDE - 52)
            parts.append((*group, when, what))
            last, y = y + 15, bottom + 10
        return y

    def _flow(self, c, y, card, parts):
        for n, it in enumerate(card.get("items", [])[:6]):
            group = []
            if n:
                group.append(c.create_line(WIDE // 2, y, WIDE // 2, y + 18, fill=GOLD, width=2, arrow="last"))
                y += 22
            words = ": ".join(x for x in (it.get("label", ""), it.get("text", "")) if x)
            item = c.create_text(WIDE // 2, y + 8, anchor="n", text=words[:160], fill=INK, width=WIDE - 56, justify="center", font=("Segoe UI", 10))
            bottom = c.bbox(item)[3] + 8
            box = c.create_rectangle(18, y, WIDE - 18, bottom, outline=EDGE, width=2)
            parts.append((*group, box, item))
            y = bottom
        return y + 4

    def _tiles(self, c, y, card, parts):
        groups = card.get("groups") or []
        crossed = int(card.get("crossed") or 0)
        keep, n = sum(groups) - crossed, 0
        for row, size in enumerate(groups[:12]):
            x = 16
            for _ in range(size):
                if x > WIDE - 42:
                    x, y = 16, y + 32
                n += 1
                gone = crossed and n > keep
                box = c.create_rectangle(x, y, x + 26, y + 26, outline="", fill="#3a2a1a" if gone else BLUE if row % 2 else GOLD)
                word = c.create_text(x + 13, y + 13, text="✕" if gone else str(n), fill="#ff8a8a" if gone else "#120c04", font=("Segoe UI", 9, "bold"))
                parts.append((box, word))
                x += 30
            y += 34
        note, bottom = self._text(c, 14, y + 4, card.get("note", ""), fill=DIM)
        parts.append((note,))
        return bottom

    def _photo(self, c, y, card, parts):
        from PIL import Image, ImageTk
        picture = Image.open(card["path"]).convert("RGB")
        picture.thumbnail((WIDE - 28, 240))
        photo = ImageTk.PhotoImage(picture, master=self.root)
        self.photos.append(photo)                    # tk forgets pictures nobody holds on to
        parts.append((c.create_image(WIDE // 2, y, anchor="n", image=photo),))
        y += picture.height + 8
        words, bottom = self._text(c, 14, y, card.get("note", ""), fill=DIM, size=9)
        parts.append((words,))
        return bottom


if __name__ == "__main__":
    Stack().root.mainloop()
