"""WhatsApp: there is no official API for a personal account, so Jarvis works through the WhatsApp
desktop app: it opens the chat with the message typed in and, for saved contacts, presses Send
(unless "Ask before sending" is on).

Reading happens locally through Windows UI Automation (the accessibility interface), in two ways:
- the chat list: chat names, times, the last message's preview and unread counts. Nothing is opened.
- one whole chat ("read my chat with Sam", "has Sam replied?"): Jarvis opens that chat in WhatsApp Desktop and
  reads the messages it has loaded (usually the most recent few dozen), with who sent each, the time, and
  whether yours were sent, delivered or read. Opening a chat marks its new messages as read, just like you
  opening it, and Jarvis then goes back to the chat you had open.

WhatsApp links can target a chat only by phone number, so names are looked up in a small contact
list kept in Jarvis's local settings."""
import difflib
import logging
import os
import re
import time
import urllib.parse

from ..config import settings

log = logging.getLogger("whatsapp")

# Speech recognition often writes the app's name in other ways.
_APP_NAME = re.compile(r"\bwhat'?s\s?app\b|(?:(?<=\bon )|(?<=\bin )|(?<=\bvia )|(?<=\bmy )|(?<=\bover )|(?<=\bcheck )|(?<=\bopen )|(?<=\bread )|(?<=\busing )|"
                       r"(?<=\bthrough ))whats\s?up\b(?=\W*$)", re.I)

_ON = r"(?:on|in|via|through|using|over)\s+whatsapp"
_SAY = r"(?:\s*:\s*|\s+(?:saying|that says|to say|and say|that)\b[\s:,]*)"
_NAME = r"(?P<name>[\w.'-]+(?: [\w.'-]+){0,3}?)"
_PATTERNS = [re.compile("^" + p + "$", re.I | re.S) for p in (
    # "send a whatsapp message to sam saying hi", "message sam on whatsapp saying hi", "whatsapp sam: hi", "whatsapp mum that i'm late"
    rf"(?:send|write)\s+(?:an?\s+)?(?:whatsapp|message|text)(?:\s+message)?\s+to\s+{_NAME}(?:\s+{_ON})?{_SAY}(?P<msg>.+)",
    rf"(?:text|message|whatsapp)\s+(?:a message to\s+)?{_NAME}(?:\s+{_ON})?{_SAY}(?P<msg>.+)",
    # "send sam a whatsapp saying hi"
    rf"(?:send|write)\s+{_NAME}\s+an?\s+(?:whatsapp(?:\s+message)?|(?:message|text)\s+{_ON}){_SAY}?\s*(?P<msg>.+)",
    # "tell sam on whatsapp to call me", "text my mum on whatsapp hello"
    rf"(?:tell|text|message)\s+{_NAME}\s+{_ON}(?:{_SAY}|\s*,?\s+(?:to\s+)?)(?P<msg>.+)",
    # "tell sam to call me on whatsapp"
    rf"tell\s+(?!(?:hi|hello|hey|thanks|thank|good|happy|yes|no|ok|okay|sorry|congratulations|bye)\b){_NAME}\s+(?:to|that)\s+(?P<msg>.+?)\s+{_ON}[.?!]*",
    # "send hi to sam on whatsapp": the last "to" is the one before the name
    rf"(?:send|text|message|whatsapp|tell|say)\s+(?P<msg>.+)\s+to\s+{_NAME}\s+{_ON}[.?!]*")]
_NOT_NAMES = {"me", "us", "him", "her", "them", "it", "this", "that", "you", "everyone", "everybody", "someone", "somebody", "people", "a", "the", "hi", "hello"}
_NO_MESSAGE = re.compile(r"(?:an?|the|this|that|my)?\s*(?:whatsapp|message|text|it|please)(?:\s+(?:message|text))?|please|and\b(?! say).*|now", re.I)

_WA = r"(?:\s+(?:on|in|over|through|from)\s+whatsapp)"
_READ = [
    # "has sam replied (to my message) on whatsapp", "did sam text me back", "has sam send any replies"
    re.compile(r"^(?:has|have|did)\s+(?!(?:i|we|you)\b)(?P<name>.+?)\s+(?:sen[dt]|repl|respond|answer|text|messag|writ|wrote|got back|said|say|seen|read|opened|looked)", re.I),
    # "any reply from sam on whatsapp", "did i get a message from sam"
    re.compile(r"\b(?:any|a|an)\s+(?:(?:new|unread)\s+)?(?:whatsapp\s+)?(?:repl(?:y|ies)|messages?|response|answer|texts?)\s+from\s+(?P<name>.+?)" + _WA + r"?$", re.I),
    # "what did sam say on whatsapp"
    re.compile(r"^what\s+did\s+(?P<name>.+?)\s+(?:say|send|reply|write|text)", re.I),
    # "read my chat with sam on whatsapp", "open my whatsapp chat with sam", "what's in my chat with sam"
    re.compile(r"\b(?:chat|conversation|messages)\s+(?:with|from)\s+(?P<name>.+?)" + _WA + r"?$", re.I),
    # "last message from sam on whatsapp"
    re.compile(r"\blast\s+(?:whatsapp\s+)?message\s+(?:from|with|in|of)\s+(?P<name>.+?)" + _WA + r"?$", re.I),
]
_SUMMARY = re.compile(r"^(?:check|read)(?: my)? whatsapp(?: messages| chats)?$|\bwhatsapp messages\b|"
                      r"\b(?:any|new|unread)\b.*\b(?:messages?|chats?|texts?)\b.*\bwhatsapp\b|\bwhatsapp\b.*\bunread\b", re.I)
_NOBODY = {"anyone", "anybody", "someone", "somebody", "i", "you", "whatsapp", "anyone else"}


def normalise(text):
    return _APP_NAME.sub("whatsapp", text.strip().rstrip(".!?"))


def parse_read(text):
    """("reply", name) for "has Sam replied on WhatsApp?", ("summary", None) for "check my WhatsApp", else None.
    The question has to mention WhatsApp, so it isn't confused with email."""
    t = normalise(text)
    if "whatsapp" not in t.lower():
        return None
    for p in _READ:
        if m := p.search(t):
            name = re.sub(_WA + r".*$", "", m.group("name"), flags=re.I)
            name = re.sub(r"^(?:my|the)\s+|\s+(?:me|back|any|yet)$", "", name.strip(), flags=re.I).strip(" ,'\"")
            if not name or name.lower() in _NOBODY:
                return "summary", None
            if re.search(r"\b(?:seen|read|opened|looked at)\b", t[m.start("name") + len(m.group("name")):], re.I):
                return "seen", name
            if re.search(r"\b(?:chat|conversation)\s+(?:with|from)\b|^(?:read|open|show)\b|\bwhat did\b", t, re.I):
                return "chat", name
            return "reply", name
    if _SUMMARY.search(t):
        return "summary", None
    return None


# ---- reading the chat list ---------------------------------------------------------------------------------
_TIME = (r"(?:\d{1,2}:\d{2}(?:\s?[AaPp]\.?[Mm]\.?)?|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|yesterday|today|"
         r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)")
_UNREAD = re.compile(r"^(\d+)\s+unread\s+messages?\s*", re.I)


_REACTION = re.compile(r'^(?:(?P<who>[^:]+?)\s+)?reacted\s+(?P<emo>.+?)\s+to:?\s*"?(?P<msg>.*?)"?$', re.I)


class ReadError(Exception):
    pass


def parse_row(header, leaves):
    """One chat-list row. `header` is the row's first part (e.g. "2 unread messages Sam 9:41 PM"), `leaves`
    the row's text and emoji pieces in reading order. Returns {chat, time, unread, sender, text, from_me}."""
    unread = 0
    header = header or ""
    if m := _UNREAD.match(header):
        unread, header = int(m.group(1)), header[m.end():]
    header = header.strip()
    when = ""
    if m := re.search(_TIME + r"\s*$", header, re.I):
        when, header = m.group(0).strip(), header[:m.start()].strip()
    pieces = [x for x in leaves if x and not _UNREAD.match(x)]
    after = 0
    for i, x in enumerate(pieces):
        if when and x.strip() == when:
            after = i + 1
            break
    rest = pieces[after:]
    sender = ""
    if len(rest) >= 3 and rest[1].strip() == ":":
        sender, rest = rest[0].strip().lstrip("~").strip(), rest[2:]
    text = re.sub(r"\s+", " ", "".join(rest).replace("​", "")).strip()
    row = {"chat": header, "time": when, "unread": unread, "sender": sender, "text": text,
           "from_me": sender.lower() == "you", "reaction": "", "reacted_to": ""}
    # the latest thing in the chat can be a reaction rather than a message: 'Reacted 👍 to: "see you"'
    if m := _REACTION.match(text):
        who = (m.group("who") or sender or "").strip()
        row.update(reaction=m.group("emo").strip(), reacted_to=m.group("msg").strip(), from_me=who.lower() == "you",
                   sender="" if who.lower() in ("", "you") else who)
    return row


def _window():
    import psutil
    import win32gui
    import win32process
    pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower().startswith("whatsapp")}
    if not pids:
        raise ReadError("WhatsApp Desktop isn't running. Open it once and I can check your chats.")
    found = []

    def cb(h, _):
        if win32process.GetWindowThreadProcessId(h)[1] in pids and win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h):
            found.append(h)
    win32gui.EnumWindows(cb, None)
    if not found:
        raise ReadError("WhatsApp Desktop is running in the background without a window. Open it once and I can check your chats.")
    return found[0]


def running():
    """Is WhatsApp Desktop running (it can be running with no window, closed to the system tray)?"""
    import psutil
    return any((p.info["name"] or "").lower().startswith("whatsapp") for p in psutil.process_iter(["name"]))


def has_window():
    try:
        _window()
        return True
    except ReadError:
        return False


def wake(timeout=12):
    """WhatsApp closed to the tray has no window to read. Starting it again makes Windows bring the running one back,
    minimised and without taking focus. Returns True once a window exists."""
    if has_window():
        return True
    try:
        os.startfile("whatsapp:", show_cmd=7)  # SW_SHOWMINNOACTIVE
    except (OSError, TypeError):
        return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(0.5)
        if has_window():
            return True
    return False


def _session(work):
    """Show WhatsApp (without taking focus) if it's minimised, find its chat list, run work(client, U, root, grid),
    and minimise it again afterwards."""
    if not settings.get("whatsapp_read", True):
        raise ReadError("Reading WhatsApp is turned off in Connections.")
    import comtypes
    try:
        return _with_window(work)
    except comtypes.COMError as e:
        log.warning("WhatsApp window: %s", e)
        raise ReadError("WhatsApp's window changed while I was reading it. Ask me again in a moment.") from e


def _with_window(work):
    import win32gui
    from . import uia
    client, U = uia._client(), uia._U()
    hwnd = _window()
    was_min = bool(win32gui.IsIconic(hwnd))
    cond = client.CreatePropertyCondition(U.UIA_NamePropertyId, "Chat list")
    try:
        grid = None
        if not was_min:
            grid = client.ElementFromHandle(hwnd).FindFirst(U.TreeScope_Descendants, cond) or None
        if grid is None:
            win32gui.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE: whatever you're typing in keeps the focus
            deadline = time.time() + 6
            while grid is None and time.time() < deadline:
                time.sleep(0.5)
                grid = client.ElementFromHandle(hwnd).FindFirst(U.TreeScope_Descendants, cond) or None
        if grid is None:
            raise ReadError("I couldn't find the chat list in WhatsApp. If it's showing a login code or an update, finish that first.")
        return work(client, U, client.ElementFromHandle(hwnd), grid)
    finally:
        if was_min:
            win32gui.ShowWindow(hwnd, 7)  # SW_SHOWMINNOACTIVE
            time.sleep(0.3)
            if not win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, 6)


def recent_chats():
    """The chats WhatsApp Desktop's list shows, newest first (usually the 15 to 20 most recent). Read-only:
    nothing is opened."""
    return _session(lambda client, U, root, grid: [c for c, _ in _rows(client, grid)])


def _rows(client, grid):
    walker = client.RawViewWalker

    def kids(e):
        out, c = [], walker.GetFirstChildElement(e)
        while c:
            out.append(c)
            c = walker.GetNextSiblingElement(c)
        return out

    def leaves(e, out, depth=0):
        for k in kids(e):
            if k.CurrentControlType in (50020, 50006) and k.CurrentName:  # text, image (emoji)
                out.append(k.CurrentName)
            if depth < 8:
                leaves(k, out, depth + 1)
        return out

    items = client.CreatePropertyCondition(30003, 50029)  # control type: data item
    chats = []
    for row in kids(grid):
        full = row.CurrentName or ""
        found = row.FindAll(4, items)  # descendants: the row's copy, its header part, labels like "Pinned chat"
        head = None  # the header is the shortest part the row's name starts with: "[N unread] name time"
        for i in range(found.Length):
            n = found.GetElement(i).CurrentName or ""
            if n and n != full and full.startswith(n) and (head is None or len(n) < len(head)):
                head = n
        if head is None:
            continue
        c = parse_row(head, leaves(row, []))
        if c["chat"]:
            chats.append((c, row))
    return chats


_MSG_TIME = re.compile(r"^\d{1,2}:\d{2}(?:\s?[AaPp]\.?[Mm]\.?)?$")
_DAY = re.compile(r"^(?:today|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
                  r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})$", re.I)
_STATUS = re.compile(r"^\s*(sent|delivered|read|pending|played|seen)\s*$", re.I)


def parse_messages(tokens):
    """Messages from the chat panel's pieces in reading order: ("me", "You:") starts one of your messages,
    ("t", text) is text or an emoji, ("status", "Read") follows your message's time, ("quote", ...) is a quoted
    message (left out). Every message ends with its time. Returns [{me, text, time, day, status}]; text is "" for a photo or
    voice note. A message can itself be just a time or a day ("7:30", "Friday"): then the real time comes straight after it."""
    msgs, parts, me, day = [], [], False, ""
    texts = [(v or "").replace("\u200b", "").strip() if k == "t" else "" for k, v in tokens]
    twelve = any(_MSG_TIME.match(v) and v[-1] in "mM." for v in texts)              # this WhatsApp writes "9:05 PM"
    minutes = lambda v: (int(v.split(":")[0]) % 12 + 12 * ("p" in v.lower()) if v[-1] in "mM." else int(v.split(":")[0])) * 60 + int(re.search(r":(\d+)", v)[1])

    def is_text(n):
        """Whether the time-like piece n is what somebody wrote."""
        v = texts[n]
        if not (n + 1 < len(texts) and _MSG_TIME.match(texts[n + 1])):
            return False
        if twelve and v[-1] not in "mM.":
            return True
        return bool(not parts and msgs and minutes(v) < minutes(msgs[-1]["time"]) and minutes(texts[n + 1]) >= minutes(msgs[-1]["time"]))

    for n, (kind, val) in enumerate(tokens):
        val = (val or "").replace("\u200b", "")
        v = val.strip()
        if kind == "me":
            me = True
        elif kind == "status":
            if msgs and msgs[-1]["me"] and not msgs[-1]["status"]:
                msgs[-1]["status"] = _STATUS.match(val).group(1).capitalize() if _STATUS.match(val) else v
        elif kind == "t" and _MSG_TIME.match(v) and re.match(r"0?0:", v) and is_text(n):
            continue                              # a voice note's length
        elif kind == "t" and _MSG_TIME.match(v) and not is_text(n):
            text = re.sub(r"\s+", " ", " ".join(parts)).strip()
            if text or me or not msgs or msgs[-1]["time"] != v:       # the same time again on its own isn't another message
                msgs.append({"me": me, "text": text, "time": v, "day": day, "status": ""})
            parts, me = [], False
        elif kind == "t" and _DAY.match(v) and not parts and not (
                me or n + 1 < len(texts) and _MSG_TIME.match(texts[n + 1]) and not re.match(r"0?0:", texts[n + 1])):
            day = v
        elif kind == "t" and v and v not in ("~", "Forwarded", "You"):
            parts.append(v.lstrip("~ ").strip() if v.startswith("~") else v)
    return msgs


def _cached_tree(client, U, element):
    """The element's whole subtree (names and control types) fetched in one go: far faster than one call each."""
    req = client.CreateCacheRequest()
    req.AddProperty(U.UIA_NamePropertyId)
    req.AddProperty(U.UIA_ControlTypePropertyId)
    req.TreeScope = 7  # element, children and descendants
    req.TreeFilter = client.RawViewCondition
    return element.BuildUpdatedCache(req)


def _cached_kids(e):
    try:
        arr = e.GetCachedChildren()
    except Exception:
        return []
    return [arr.GetElement(i) for i in range(arr.Length)] if arr else []


def _panel_tokens(panel):
    tokens = []

    def walk(e, depth=0):
        for k in _cached_kids(e):
            ct, nm = k.CachedControlType, (k.CachedName or "")
            if ct == 50000 and nm.startswith("Quoted message"):
                continue  # a reply's quote: its text belongs to an older message
            sub = _cached_kids(k)
            if ct in (50020, 50006) and nm:  # text, emoji
                tokens.append(("t", nm))
            elif ct == 50026 and nm.strip() == "You:":
                tokens.append(("me", nm))
            elif ct == 50026 and _STATUS.match(nm):
                tokens.append(("status", nm))
            elif ct == 50000 and nm and not any(x.CachedName for x in sub):  # a link or long text shown as a button
                tokens.append(("t", nm))
            if depth < 40:
                walk(k, depth + 1)
    walk(panel)
    return tokens


def _same(a, b):
    """The same chat name? The list and the message box differ in the spaces around emoji and their invisible parts."""
    a, b = (re.sub(r"[\s\u200b-\u200f\ufe0e\ufe0f]", "", x or "") for x in (a, b))
    return bool(a) and a == b


def _compose(client, U, root, chat):
    """The message box of the open chat, if that chat is `chat`. WhatsApp labels it "Type a message to <chat>", or
    "Type a message to group <chat>" for a group."""
    edits = root.FindAll(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50004))
    for i in range(min(edits.Length, 8)):
        name = edits.GetElement(i).CurrentName or ""
        if _same(name, f"Type a message to {chat}") or _same(name, f"Type a message to group {chat}"):
            return edits.GetElement(i)
    return None


def _showing(client, U, root, chat):
    """Something inside the open chat if it's `chat`: its message box, or its name at the top of the window (a group where
    only admins can post has no message box). None if another chat is open, or while WhatsApp is redrawing."""
    import comtypes
    try:
        if box := _compose(client, U, root, chat):
            return box
        side = _named(client, U, root, "Chat list") or _named(client, U, root, "Search results.")
        if side is None:
            return None
        edge, win = side.CurrentBoundingRectangle.right, root.CurrentBoundingRectangle
        same = root.FindAll(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_NamePropertyId, chat))
        for i in range(min(same.Length, 40)):
            r = same.GetElement(i).CurrentBoundingRectangle
            if r.right > r.left >= edge - 5 and r.top < win.top + (win.bottom - win.top) * 0.2:
                return same.GetElement(i)
    except comtypes.COMError:
        pass
    return None


def _open(client, U, root, row, chat, wait=6):
    """Open a chat-list row and wait until WhatsApp shows that chat. Of the row's selectable parts only the header
    opens it, so each is tried in turn. Returns something inside the open chat (see _showing), or None."""
    items = row.FindAll(4, client.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50029))
    for i in [*range(1, items.Length), 0][:items.Length]:       # the first one is the whole row, which opens nothing
        pat = items.GetElement(i).GetCurrentPattern(10010)  # SelectionItem
        if not pat:
            continue
        try:
            pat.QueryInterface(U.IUIAutomationSelectionItemPattern).Select()
        except Exception:
            continue
        deadline = time.time() + wait
        while time.time() < deadline:
            box = _showing(client, U, root, chat)
            if box is not None:
                return box
            time.sleep(0.3)
        wait = min(wait, 3)  # it wasn't that part: don't wait as long for the others
    return None


def _search_box(client, U, root, typed=None):
    """WhatsApp's search box above the chat list, or None. It loses its name once something is typed in it, so then it's
    known by holding exactly `typed`. The message box ("Type a message to ...") is never taken for it."""
    edits = root.FindAll(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50004))
    for i in range(min(edits.Length, 6)):
        e = edits.GetElement(i)
        name = e.CurrentName or ""
        if name.startswith("Search or start") or (not name and typed and _value(U, e).CurrentValue.strip() == typed.strip()):
            return e
    return None


def _value(U, e):
    return e.GetCurrentPattern(10002).QueryInterface(U.IUIAutomationValuePattern)


def _named(client, U, root, name):
    return root.FindFirst(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_NamePropertyId, name)) or None


def _type_search(client, U, root, text, typed=None):
    """Put `text` in the search box ("" clears it, when it holds `typed`) without taking the keyboard. WhatsApp redraws
    while it searches, so a failed try is repeated. Returns True once it's done."""
    import comtypes
    for _ in range(5):
        try:
            box = _search_box(client, U, root, typed)
            if box is not None:
                _value(U, box).SetValue(text)
                return True
        except comtypes.COMError:
            pass
        time.sleep(0.3)
    log.warning("WhatsApp: couldn't use the search box")
    return False


def _search_empty(client, U, root):
    box = _search_box(client, U, root)
    return box is not None and not (_value(U, box).CurrentValue or "").strip()


def _open_searched(client, U, root, name, timeout=6):
    """A chat too far down to be in the loaded list: look it up with WhatsApp's own search and open it. The search box is
    always cleared again. Returns (the chat, or None if there's no such chat; whether it opened)."""
    import comtypes
    if not _search_empty(client, U, root):         # you're searching for something yourself: leave that alone
        return None, False
    # the first words are enough, and emoji or odd symbols would make the search miss: the full name is matched below
    words = " ".join(re.findall(r"\w[\w'’-]*", name)[:3]) or name
    try:
        if not _type_search(client, U, root, words):
            return None, False
        last, deadline = None, time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.4)
            try:
                results = _named(client, U, root, "Search results.")
                rows = _rows(client, results) if results is not None else []
                names = [c["chat"] for c, _ in rows]
                if not names or names != last:     # still filling in
                    last = names
                    continue
                found = match_chat([c for c, _ in rows], name, guess=False)
                if not found:
                    return None, False
                row = next(r for c, r in rows if c is found)
                return found, _opened(client, U, root, row, found["chat"])
            except comtypes.COMError:              # redrawn under us: read it again
                last = None
        return None, False
    finally:
        _type_search(client, U, root, "", typed=words)
        deadline = time.time() + 4
        while time.time() < deadline and _named(client, U, root, "Chat list") is None:
            time.sleep(0.2)


def _go_to_chat(client, U, root, rows, name):
    """Open the chat for `name`: from the loaded list, else through WhatsApp's search. Returns (chat or None, opened)."""
    loaded = [c for c, _ in rows]
    found = match_chat(loaded, name, guess=False)
    if not found:
        found, opened = _open_searched(client, U, root, name)
        if found:
            return found, opened
        found = match_chat(loaded, name)           # a close spelling ("suriya" for "surya"), which the search can't find
    if not found:
        return None, False
    row = next(r for c, r in rows if c is found)
    return found, _opened(client, U, root, row, found["chat"])


def _opened(client, U, root, row, chat):
    """Open that row, unless it's open already."""
    return bool(_showing(client, U, root, chat) or _open(client, U, root, row, chat))


def _open_chat_name(client, U, root):
    """The name of the chat open right now (from its message box), or None."""
    e = root.FindFirst(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50004)) or None
    edits = root.FindAll(U.TreeScope_Descendants, client.CreatePropertyCondition(U.UIA_ControlTypePropertyId, 50004)) \
        if e is None or not (e.CurrentName or "").startswith("Type a message to ") else None
    if edits is not None:
        e = None
        for i in range(min(edits.Length, 8)):
            if (edits.GetElement(i).CurrentName or "").startswith("Type a message to "):
                e = edits.GetElement(i)
                break
    if not e:
        return None
    return (e.CurrentName or "")[len("Type a message to "):].removeprefix("group ")


def read_chat(name):
    """Open the chat matching `name` and read the messages WhatsApp has loaded. Returns
    {"chat", "messages", "was_unread"}; the chat you had open before is opened again afterwards."""
    def work(client, U, root, grid):
        rows = _rows(client, grid)
        before = _open_chat_name(client, U, root)
        found, opened = _go_to_chat(client, U, root, rows, name)
        if not found:
            raise ReadError(f"I couldn't find a WhatsApp chat called {name}, in the list or by searching. "
                            "If it's saved under another name, ask me with that name.")
        box = _showing(client, U, root, found["chat"]) if opened else None
        if not box:
            raise ReadError(f"I couldn't open your chat with {found['chat']} in WhatsApp.")
        walker, chat_list = client.RawViewWalker, client.CreatePropertyCondition(U.UIA_NamePropertyId, "Chat list")
        panel = box
        for _ in range(40):  # up to the part of the window that holds this chat, but not the chat list
            parent = walker.GetParentElement(panel)
            if not parent or parent.FindFirst(U.TreeScope_Descendants, chat_list):
                break
            panel = parent
        msgs = parse_messages(_panel_tokens(_cached_tree(client, U, panel)))
        if before and not _same(before, found["chat"]):  # back to the chat you had open
            try:
                grid = _named(client, U, root, "Chat list") or grid      # searching draws the list again
                prev = next((r for c, r in _rows(client, grid) if _same(c["chat"], before)), None)
                if prev is not None:
                    _open(client, U, root, prev, before, wait=3)
            except Exception:
                pass
        return {"chat": found["chat"], "messages": msgs, "was_unread": found["unread"], "row": found}
    return _session(work)


def show_chat(name):
    """Bring WhatsApp to the front with that chat open (the "open" button on a task's source)."""
    def work(client, U, root, grid):
        found, opened = _go_to_chat(client, U, root, _rows(client, grid), name)
        if not found:
            return f"I couldn't find a WhatsApp chat called {name}, in the list or by searching."
        if not opened:
            return f"I couldn't open the chat {found['chat']}."
        return f"Opened {found['chat']} in WhatsApp."
    try:
        if not wake():
            return "I couldn't open WhatsApp."
        said = _session(work)
        os.startfile("whatsapp:")          # to the front
        return said
    except (ReadError, OSError) as e:
        return str(e)


def _say_msg(m, chat):
    who = "You" if m["me"] else chat
    return f"{who}{_when(m['time'])}: \"{_quote(m['text'], 160)}\""


def chat_reply_status(name, data=None):
    """Spoken answer to "has <name> replied?", from the whole chat: replies after your last message, if any."""
    try:
        data = read_chat(name) if data is None else data
    except ReadError as e:
        return str(e)
    msgs, chat = data["messages"], data["chat"]
    if not msgs:
        return f"I opened your chat with {chat} but couldn't read any messages in it."
    mine = [i for i, m in enumerate(msgs) if m["me"]]
    if not mine:
        last = msgs[-1]
        return f"You haven't messaged {chat} recently. Their latest message{_when(last['time'])}: \"{_quote(last['text'])}\"."
    after = msgs[mine[-1] + 1:]
    if not after:
        seen = {"Read": "They've read it", "Delivered": "It's delivered but not read yet",
                "Sent": "It's sent but not delivered yet"}.get(msgs[-1]["status"], "")
        row = data.get("row") or {}
        react = f" They reacted {row['reaction']} to it." if row.get("reaction") and not row.get("from_me") else ""
        return f"No reply yet. Your last message{_when(msgs[-1]['time'])} was \"{_quote(msgs[-1]['text'], 120)}\"." + \
            (f" {seen}." if seen else "") + react
    first = after[0]
    more = f" Then {len(after) - 1} more message{'s' if len(after) > 2 else ''}, the latest: \"{_quote(after[-1]['text'], 120)}\"." \
        if len(after) > 1 else ""
    return f"Yes. {chat} replied{_when(first['time'])}: \"{_quote(first['text'])}\".{more}"


def chat_seen_status(name, data=None):
    """Spoken answer to "has <name> seen my message?": the read ticks on your last message."""
    try:
        data = read_chat(name) if data is None else data
    except ReadError as e:
        return str(e)
    mine = [m for m in data["messages"] if m["me"]]
    if not mine:
        return f"You haven't sent {data['chat']} anything recently."
    m = mine[-1]
    state = {"Read": "Yes, they've read it", "Delivered": "Not yet: it's delivered but not read",
             "Sent": "Not yet: it's sent but not delivered", "Pending": "Not yet: it hasn't been sent"}.get(
        m["status"], "I can't tell: WhatsApp isn't showing read receipts for it (they may have read receipts off)")
    return f"{state}. Your last message to {data['chat']}{_when(m['time'])}: \"{_quote(m['text'], 120)}\"."


def chat_recap(name, data=None, last=6):
    """Spoken: the last few messages of a chat."""
    try:
        data = read_chat(name) if data is None else data
    except ReadError as e:
        return str(e)
    msgs = data["messages"][-last:]
    if not msgs:
        return f"I opened your chat with {data['chat']} but couldn't read any messages in it."
    return f"Your chat with {data['chat']}, latest {len(msgs)} messages. " + ". ".join(_say_msg(m, data["chat"]) for m in msgs) + "."


def chat_for_ai(name, last=40):
    """For Herald's tool: the chat as short lines, oldest first."""
    try:
        data = read_chat(name)
    except ReadError as e:
        return str(e)
    lines = [f"[{m['day'] + ' ' if m['day'] else ''}{m['time']}] {'Me' if m['me'] else data['chat']}: {_quote(m['text'], 300)}"
             + (f" ({m['status'].lower()})" if m["me"] and m["status"] else "") for m in data["messages"][-last:]]
    note = " Opening it marked its new messages as read." if data["was_unread"] else ""
    return f"Chat with {data['chat']} (the {len(lines)} latest messages WhatsApp has loaded).{note}\n" + "\n".join(lines)


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (s or "").lower())).strip()


def match_chat(chats, name, guess=True):
    """Best chat for a spoken name: exact, then having every word of it, then the only one it's the start of, then close spelling
    (not with guess=False).
    Never a name that merely has those letters in it: opening a chat marks it as read."""
    want = _norm(name)
    if not want:
        return None
    names = [_norm(c["chat"]) for c in chats]
    for c, n in zip(chats, names):
        if n == want:
            return c
    whole = [(c, n) for c, n in zip(chats, names) if all(w in n.split() for w in want.split())]
    if whole:
        return next((c for c, n in whole if n.split()[0] == want.split()[0]), whole[0][0])
    starts = [c for c, n in zip(chats, names) if len(want) >= 3 and any(n[m.start():].startswith(want) for m in re.finditer(r"\b\w", n))]
    if len(starts) == 1:
        return starts[0]
    if not guess:
        return None
    close = difflib.get_close_matches(want, names, n=1, cutoff=0.8)
    if close:
        return chats[names.index(close[0])]
    first = want.split()[0]
    for c, n in zip(chats, names):  # a close first word ("suriya" for "surya")
        if len(first) >= 4 and any(difflib.SequenceMatcher(None, first, w).ratio() >= 0.8 for w in n.split()):
            return c
    return None


def _when(t):
    if not t:
        return ""
    if re.match(r"\d{1,2}:\d{2}", t):
        return f" at {t}"
    return f" {t.lower()}" if t.lower() in ("yesterday", "today") else f" on {t}"


def _quote(text, limit=220):
    text = text or "a photo, voice note or file"
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


def reply_status(name, chats=None):
    """Spoken answer to "has <name> replied on WhatsApp?", from the chat list only."""
    try:
        chats = recent_chats() if chats is None else chats
    except ReadError as e:
        return str(e)
    c = match_chat(chats, name)
    if not c:
        return (f"I don't see a chat with {name} among your {len(chats)} most recent WhatsApp chats, so nothing new from "
                f"them lately. If the chat is saved under another name, ask me with that name.")
    if c.get("reaction") and not c["from_me"]:
        return (f"No written reply, but {c['sender'] or c['chat']} reacted {c['reaction']} to your message"
                f"{_when(c['time'])}: \"{_quote(c['reacted_to'], 120)}\".")
    if c["from_me"]:
        return f"Not yet. The last message in your chat with {c['chat']} is yours{_when(c['time'])}: \"{_quote(c['text'])}\"."
    who = f"{c['sender']} in {c['chat']}" if c["sender"] else c["chat"]
    unread = f" You have {c['unread']} unread." if c["unread"] else ""
    return f"Yes. The latest message is from {who}{_when(c['time'])}: \"{_quote(c['text'])}\".{unread}"


def summary(chats=None):
    """Spoken overview: which chats have unread messages, with the newest preview of each."""
    try:
        chats = recent_chats() if chats is None else chats
    except ReadError as e:
        return str(e)
    unread = [c for c in chats if c["unread"]]
    if not unread:
        return (f"No unread WhatsApp chats. The most recent is {chats[0]['chat']}{_when(chats[0]['time'])}."
                if chats else "Your WhatsApp chat list is empty.")
    total = sum(c["unread"] for c in unread)
    parts = []
    for c in unread[:4]:
        who = f"{c['sender']} in {c['chat']}" if c["sender"] else c["chat"]
        parts.append(f"{who}: \"{_quote(c['text'], 120)}\"")
    more = f" And {len(unread) - 4} more chats." if len(unread) > 4 else ""
    return (f"You have {total} unread WhatsApp message{'s' if total != 1 else ''} in {len(unread)} "
            f"chat{'s' if len(unread) != 1 else ''}. " + ". ".join(parts) + "." + more)


def chats_for_ai(name=""):
    """For Herald's tool: the chat list (or one chat) as short lines."""
    try:
        chats = recent_chats()
    except ReadError as e:
        return str(e)
    if name:
        c = match_chat(chats, name)
        if not c:
            return f"No chat matching '{name}' among the {len(chats)} most recent chats."
        chats = [c]
    return "\n".join(f"{c['chat']} | {c['time']} | unread {c['unread']} | last from "
                     f"{'me' if c['from_me'] else (c['sender'] or c['chat'])}: {_quote(c['text'], 160)}"
                     for c in chats) or "No chats."


def parse(text):
    """Return (name, message) for a WhatsApp send request, or None."""
    t = _APP_NAME.sub("whatsapp", text.strip())
    if "whatsapp" not in t.lower():
        return None
    t = re.sub(r"^(?:(?:hey|ok|okay|please|jarvis|can you|could you|will you|would you)[,!]?\s+)+", "", t, flags=re.I)
    if m := re.match(rf"{_ON},?\s+(.+)$", t, re.I | re.S):       # "on whatsapp, send hi to sam"
        t = m[1].rstrip(" .!") + " on whatsapp"
    if re.search(r"\b(?:but|and)\s+(?:don'?t|do not|never)\s+send\b", t, re.I):
        return None
    if m := re.match(rf"tell\s+(.+?)\s+{_ON}[.?!]*$", t, re.I | re.S):       # "tell sam i'm late on whatsapp", when sam is saved
        words = m[1].split()
        for n in (3, 2, 1):
            if len(words) > n and words[n].lower() not in ("to", "that") and find_contact(" ".join(words[:n]))[1]:
                return " ".join(words[:n]), " ".join(words[n:])
    for p in _PATTERNS:
        if m := p.match(t):
            name = re.sub(r"^my\s+", "", m["name"].strip(), flags=re.I)
            msg = re.sub(rf"\s+{_ON}[.?!]*$", "", m["msg"].strip(), flags=re.I).strip("\"' ").removesuffix(".")
            if name.lower() in _NOT_NAMES or not msg or _NO_MESSAGE.fullmatch(msg):
                return None
            return name, msg
    return None


def contacts():
    return dict(settings["whatsapp_contacts"] or {})


def find_contact(name):
    """(name, number) of the saved contact that is clearly meant: the same name, or the only one with it as a word ("sam" for
    "Sam Lee"). A name that only looks like it is never used (see similar_contacts)."""
    book, want = contacts(), _norm(name)
    if not want:
        return None, None
    same = [k for k in book if k.lower().strip() == name.lower().strip()] or [k for k in book if _norm(k) == want]
    hits = same or [k for k in book if set(want.split()) <= set(_norm(k).split())]
    return (hits[0], book[hits[0]]) if len(hits) == 1 else (None, None)


def similar_contacts(name):
    """Saved names that may have been meant when find_contact isn't sure."""
    book, want = contacts(), _norm(name)
    if not want:
        return []
    words = [k for k in book if set(want.split()) <= set(_norm(k).split())]
    near = [k for k in book if max([difflib.SequenceMatcher(None, want, _norm(k)).ratio(),
                                    *(difflib.SequenceMatcher(None, want, w).ratio() for w in _norm(k).split())]) >= 0.65
            or set(_norm(k).split()) < set(want.split()) or len(want) >= 3 and _norm(k).startswith(want)]
    return (words or near)[:4]


def _which(name):
    """The question to ask when it isn't clear who is meant, or ''."""
    near = similar_contacts(name)
    if not near:
        return ""
    if len(near) == 1:
        return f"I don't have {name} saved for WhatsApp. Did you mean {near[0]}? I haven't sent anything."
    return f"Which one do you mean: {', '.join(near[:-1])} or {near[-1]}? I haven't sent anything."


def save_contact(name, phone):
    digits = re.sub(r"\D", "", phone or "")
    digits = digits[2:] if digits.startswith("00") else digits
    if not name.strip() or not 8 <= len(digits) <= 15 or digits.startswith("0"):       # WhatsApp needs the country code
        raise ValueError("Give a name and a full number with country code, e.g. +971 50 123 4567.")
    book = contacts()
    book[name.strip()] = digits
    settings.update({"whatsapp_contacts": book})
    return book


def remove_contact(name):
    book = contacts()
    book.pop(name, None)
    settings.update({"whatsapp_contacts": book})
    return book


def open_with_message(text, phone=""):
    if not settings["whatsapp_enabled"]:
        return "WhatsApp drafts are turned off in Connections."
    digits = re.sub(r"\D", "", phone or "")
    q = urllib.parse.quote(text)
    # The desktop app handles whatsapp:// directly; wa.me is the documented web fallback.
    try:
        os.startfile(f"whatsapp://send?{'phone=' + digits + '&' if digits else ''}text={q}")
    except OSError:
        os.startfile(f"https://wa.me/{digits}?text={q}")
    return "WhatsApp is open with your message ready. Check it, then press Send." if digits else \
        "WhatsApp is open with your message ready. Choose the chat, then press Send."


def _whatsapp_in_front(timeout):
    import psutil
    import win32gui
    import win32process
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = win32gui.GetForegroundWindow()
        try:
            if "whatsapp" in psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).name().lower():
                return True
        except (psutil.Error, ValueError):
            pass
        time.sleep(0.3)
    return False


def _box_text():
    """What's written in the box the cursor is in, or None when Windows can't say."""
    from . import uia
    try:
        e = uia._client().GetFocusedElement()
        value = str(e.GetCurrentPropertyValue(30045) or "")
        if not value and (pattern := e.GetCurrentPattern(10014)):
            value = pattern.QueryInterface(uia._U().IUIAutomationTextPattern).DocumentRange.GetText(-1)
        return value
    except Exception as e:
        log.info("couldn't read the message box: %s", e)
        return None


def send_to(name, text):
    """Opens the saved contact's chat with `text` typed in and presses Enter in WhatsApp to send it.
    Only for saved contacts (a name alone can't pick a chat), and only once WhatsApp is the window in front."""
    if not settings["whatsapp_enabled"]:
        return "WhatsApp is turned off in Connections."
    found, phone = find_contact(name)
    if not phone and (ask := _which(name)):
        return ask
    if not phone:
        return draft_to(name, text) + " I can only send by myself to contacts saved in Connections."
    open_with_message(text, phone)
    if not _whatsapp_in_front(12):
        return f"WhatsApp didn't come to the front, so I left the message to {found} typed in but unsent."
    time.sleep(2.5)  # let the chat finish loading with the text in the box
    if not _whatsapp_in_front(1):
        return f"You switched away from WhatsApp, so I left the message to {found} unsent."
    import win32api
    import win32con
    mine = _norm(text)[:60] or text.strip()
    there = lambda: (seen := _box_text()) is not None and mine in (_norm(seen) or seen)
    ready = there()
    win32api.keybd_event(win32con.VK_RETURN, 0, 0, 0)
    win32api.keybd_event(win32con.VK_RETURN, 0, win32con.KEYEVENTF_KEYUP, 0)
    if not ready:
        return f"I pressed Send to {found} on WhatsApp, but I couldn't check that it went. Have a quick look."
    for _ in range(8):
        time.sleep(0.25)
        if not there():
            return f"Sent to {found} on WhatsApp."
    return f"I pressed Send, but the message to {found} is still in the box. Have a look at WhatsApp."


def draft_to(name, text):
    """Open WhatsApp at `name`'s chat (if saved) with `text` typed in. Never sends."""
    found, phone = find_contact(name) if name else (None, None)
    if name and not found and settings["whatsapp_enabled"] and (ask := _which(name)):
        return ask
    result = open_with_message(text, phone or "")
    if name and not found and settings["whatsapp_enabled"]:
        result += f" I don't have a number saved for {name}; add one in Connections to open their chat directly."
    return result
