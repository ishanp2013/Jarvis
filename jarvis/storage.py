"""SQLite storage for conversation history, long-term memory and the activity log."""
import logging
import re
import sqlite3
import threading
import time

from .config import HOME

DB_FILE = HOME / "jarvis.db"

# Anything that looks like a credential is masked before it reaches disk.
_PASS = r"(?:api[_ -]?key|pass(?:word|code|wd)|pwd)"
_WORD = rf"(?:{_PASS}|token|secret)"
_VALUE = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"']+)"""
_CODE = r"""["']?(?=[^\s"']*\d)(?=[^\s"']*[A-Za-z])[^\s"']{6,}"""      # letters and digits together: not an ordinary word
_PLAIN = ("wrong|right|correct|incorrect|required|needed|missing|expired|invalid|saved|stored|kept|set|not|never|no|the|a|an|on|in|at|for|"
          "to|too|very|so|still|now|only|out|weak|strong|easy|hard|long|short|safe|secure|hidden|empty|different|changed|being|what|that|"
          "something|used|asked|written|always|probably|also")
_SECRET_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)(?=\S*\d|\S{20})[A-Za-z0-9\-._~+/]{8,}=*"),
    re.compile(rf"(?i)({_WORD}[\"']?\s*=\s*){_VALUE}"),                                   # token=abc
    re.compile(rf"(?i)({_WORD}[\"']\s*:\s*){_VALUE}"),                                    # "secret": "abc"
    re.compile(rf"(?i)({_PASS}\s*:\s*){_VALUE}"),                                        # password: abc
    re.compile(rf"(?i)({_PASS}\s+(?:is|was|=)\s+(?!(?:{_PLAIN})\b)){_VALUE}"),            # my password is abc
    re.compile(rf"(?i)({_WORD}(?:\s*:|\s+is)?\s+){_CODE}"),                              # the token abc123
    re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:sk|gsk|pk|rk|ntn|secret|gh[pousr]|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:sk|xai)-(?=[\w-]*\d)[\w-]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])xox[a-z]-[\w-]{10,}"),                                  # Slack
    re.compile(r"(?<!\d)\d{8,10}:[\w-]{30,}"),                                          # Telegram
    re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"),                                   # Home Assistant, Microsoft
    re.compile(r"\bya29\.[\w-]{20,}"),                                                 # Google
    re.compile(r"[MNO][A-Za-z\d_-]{23,27}\.[\w-]{6}\.[\w-]{27,}"),  # Discord token shape
]


def redact(text: str) -> str:
    if not text:
        return text
    for p in _SECRET_PATTERNS:
        text = p.sub(lambda m: (m.group(1) if m.groups() else "") + "[REDACTED]", text)
    return text


class RedactingFormatter(logging.Formatter):
    """Masks the finished line, so errors and their tracebacks are covered too."""

    def format(self, record):
        return redact(super().format(record))


def setup_logging():
    handler = logging.FileHandler(HOME / "jarvis.log", encoding="utf-8")
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    for noisy in ("httpx", "httpx2", "httpcore", "huggingface_hub","urllib3", "faster_whisper", "msal", "pywebview"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


class Store:
    def __init__(self, path=DB_FILE):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, ts REAL, text TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, name TEXT, token_hash TEXT UNIQUE,
                                               created REAL, last_seen REAL);
            CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, source TEXT, ext_id TEXT, ts REAL, sender TEXT,
                title TEXT, school INTEGER, category TEXT, importance INTEGER, summary TEXT, needs_reply INTEGER,
                deadline TEXT, reply TEXT, url TEXT, UNIQUE(source, ext_id));
            CREATE TABLE IF NOT EXISTS handoffs(id INTEGER PRIMARY KEY, ts REAL, from_agent TEXT, to_agent TEXT, what TEXT,
                status TEXT, result TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task_id INTEGER, kind TEXT, title TEXT, state TEXT,
                step TEXT, data TEXT, result_path TEXT, error TEXT, created REAL, updated REAL);
            CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT, details TEXT, kind TEXT, due TEXT,
                importance INTEGER, status TEXT, source TEXT, source_ref TEXT, created REAL, updated REAL,
                result_path TEXT, reminded TEXT DEFAULT '');
            """
        )
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(activity)")}
        if "agent" not in cols:  # older databases: add the team column; old entries just have none
            self._db.execute("ALTER TABLE activity ADD COLUMN agent TEXT")
        if "body" not in {r[1] for r in self._db.execute("PRAGMA table_info(items)")}:  # the message itself, to show as a task's source
            self._db.execute("ALTER TABLE items ADD COLUMN body TEXT")
            self._db.execute("ALTER TABLE items ADD COLUMN chat TEXT")
        mcols = {r[1] for r in self._db.execute("PRAGMA table_info(messages)")}
        if "agent" not in mcols:  # who answered, and which chat channel (jarvis, or a direct chat with one agent)
            self._db.execute("ALTER TABLE messages ADD COLUMN agent TEXT")
            self._db.execute("ALTER TABLE messages ADD COLUMN channel TEXT DEFAULT 'jarvis'")
        self._db.commit()

    # ---- what the agent has seen (so nothing is processed twice)
    def seen(self, source, ext_id):
        return bool(self._query("SELECT 1 FROM items WHERE source=? AND ext_id=?", (source, str(ext_id))))

    def add_item(self, it):
        cur = self._exec("INSERT OR IGNORE INTO items(source, ext_id, ts, sender, title, school, url, body, chat) VALUES(?,?,?,?,?,?,?,?,?)",
                         (it["source"], str(it["ext_id"]), time.time(), redact(it.get("sender", ""))[:200],
                          redact(it.get("title", ""))[:300], int(bool(it.get("school"))), it.get("url", ""),
                          redact(str(it.get("text") or ""))[:2000], redact(str(it.get("group") or ""))[:200]))
        return cur.lastrowid

    def item_for(self, source_ref):
        """The message a task came from ("source:ext_id"), or None."""
        source, _, ext_id = str(source_ref or "").partition(":")
        rows = self._query("SELECT source, ext_id, ts, sender, title, url, body, chat FROM items WHERE source=? AND ext_id=?",
                           (source, ext_id))
        return dict(zip(("source", "ext_id", "ts", "sender", "title", "url", "body", "chat"), rows[0])) if rows else None

    def update_item(self, item_id, **f):
        cols = [k for k in f if k in ("category", "importance", "summary", "needs_reply", "deadline", "reply")]
        if cols:
            self._exec(f"UPDATE items SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                       [redact(f[c]) if isinstance(f[c], str) else f[c] for c in cols] + [item_id])

    def items_since(self, ts):
        rows = self._query("SELECT id, source, ts, sender, title, school, category, importance, summary, needs_reply, "
                           "deadline, reply, url FROM items WHERE ts>=? ORDER BY ts DESC", (ts,))
        keys = ("id", "source", "ts", "sender", "title", "school", "category", "importance", "summary", "needs_reply",
                "deadline", "reply", "url")
        return [dict(zip(keys, r)) for r in rows]

    # ---- prepared-work jobs (each step's output is saved, so a restart resumes where it stopped)
    _JOB_COLS = ("id", "task_id", "kind", "title", "state", "step", "data", "result_path", "error", "created", "updated")

    def add_job(self, kind, title, data, task_id=None):
        import json
        now = time.time()
        return self._exec("INSERT INTO jobs(task_id, kind, title, state, step, data, created, updated) VALUES(?,?,?,?,?,?,?,?)",
                          (task_id, kind, title[:200], "queued", "", json.dumps(data), now, now)).lastrowid

    def jobs(self, states=None, limit=30):
        import json
        sql = f"SELECT {', '.join(self._JOB_COLS)} FROM jobs"
        args = ()
        if states:
            sql += f" WHERE state IN ({','.join('?' * len(states))})"
            args = tuple(states)
        rows = self._query(sql + " ORDER BY id DESC LIMIT ?", args + (limit,))
        out = []
        for r in rows:
            j = dict(zip(self._JOB_COLS, r))
            j["data"] = json.loads(j["data"] or "{}")
            out.append(j)
        return out

    def job(self, job_id):
        found = [j for j in self.jobs(limit=500) if j["id"] == int(job_id)]
        return found[0] if found else None

    def update_job(self, job_id, **f):
        import json
        if "data" in f:
            f["data"] = json.dumps(f["data"])
        cols = [k for k in f if k in ("state", "step", "data", "result_path", "error")]
        self._exec(f"UPDATE jobs SET {', '.join(c + '=?' for c in cols)}, updated=? WHERE id=?",
                   [f[c] for c in cols] + [time.time(), int(job_id)])

    # ---- the task list
    _TASK_COLS = ("id", "title", "details", "kind", "due", "importance", "status", "source", "source_ref", "created",
                  "updated", "result_path", "reminded")

    def add_task(self, title, details="", kind="other", due=None, importance=3, source="you", source_ref="", status="open"):
        if source_ref and self._query("SELECT 1 FROM tasks WHERE source_ref=?", (source_ref,)):
            return None  # already on the list
        if source == "classroom" and "@" in source_ref:      # "classroom:id@when it was edited": the teacher changed a post you already have
            rows = self._query("SELECT id, status, due FROM tasks WHERE substr(source_ref, 1, ?)=? ORDER BY id DESC",
                               (source_ref.index("@") + 1, source_ref[:source_ref.index("@") + 1]))
            if rows:
                if due and due != rows[0][2] and rows[0][1] in ("open", "maybe"):
                    self.update_task(rows[0][0], due=due, reminded="")
                return None
        if source != "you" and self._query("SELECT 1 FROM tasks WHERE status='open' AND lower(title)=lower(?) AND IFNULL(due,'')=?",
                                           (redact(title)[:200], due or "")):
            return None  # the same work found twice (an email and a calendar entry)
        now = time.time()
        cur = self._exec("INSERT INTO tasks(title, details, kind, due, importance, status, source, source_ref, created, updated) "
                         "VALUES(?,?,?,?,?,?,?,?,?,?)", (redact(title)[:200], redact(details or "")[:2000], kind, due,
                                                         int(importance), status, source, source_ref, now, now))
        return cur.lastrowid

    def tasks(self, status=("open",)):
        marks = ",".join("?" * len(status))
        rows = self._query(f"SELECT {', '.join(self._TASK_COLS)} FROM tasks WHERE status IN ({marks})", tuple(status))
        return [dict(zip(self._TASK_COLS, r)) for r in rows]

    def task(self, task_id):
        rows = self._query(f"SELECT {', '.join(self._TASK_COLS)} FROM tasks WHERE id=?", (int(task_id),))
        return dict(zip(self._TASK_COLS, rows[0])) if rows else None

    def update_task(self, task_id, **f):
        cols = [k for k in f if k in ("title", "details", "kind", "due", "importance", "status", "result_path", "reminded")]
        if cols:
            self._exec(f"UPDATE tasks SET {', '.join(c + '=?' for c in cols)}, updated=? WHERE id=?",
                       [f[c] for c in cols] + [time.time(), int(task_id)])

    # paired phones: only a hash of each device's token is stored
    @staticmethod
    def _hash(token):
        import hashlib
        return hashlib.sha256(token.encode()).hexdigest()

    def add_device(self, name, token):
        now = time.time()
        cur = self._exec("INSERT INTO devices(name, token_hash, created, last_seen) VALUES(?,?,?,?)",
                         (name[:60], self._hash(token), now, now))
        return cur.lastrowid

    def device_for(self, token):
        """The paired device with this token (and marks it as seen), or None."""
        if not token:
            return None
        rows = self._query("SELECT id, name FROM devices WHERE token_hash=?", (self._hash(token),))
        if not rows:
            return None
        self._exec("UPDATE devices SET last_seen=? WHERE id=?", (time.time(), rows[0][0]))
        return {"id": rows[0][0], "name": rows[0][1]}

    def devices(self):
        return [{"id": r[0], "name": r[1], "created": r[2], "last_seen": r[3]}
                for r in self._query("SELECT id, name, created, last_seen FROM devices ORDER BY id")]

    def remove_device(self, dev_id):
        self._exec("DELETE FROM devices WHERE id=?", (int(dev_id),))

    def _exec(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _query(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # conversation
    def add_message(self, role, text, agent=None, channel="jarvis"):
        self._exec("INSERT INTO messages(ts, role, text, agent, channel) VALUES(?,?,?,?,?)",
                   (time.time(), role, redact(text), agent, channel or "jarvis"))

    def recent_messages(self, n, channel=None):
        """The last n messages, oldest first; channel limits it to one chat (None = all chats)."""
        if channel:
            rows = self._query("SELECT ts, role, text, agent, channel FROM messages WHERE COALESCE(channel, 'jarvis')=? "
                               "ORDER BY id DESC LIMIT ?", (channel, n))
        else:
            rows = self._query("SELECT ts, role, text, agent, channel FROM messages ORDER BY id DESC LIMIT ?", (n,))
        return [{"ts": r[0], "role": r[1], "text": r[2], "agent": r[3], "channel": r[4] or "jarvis"} for r in reversed(rows)]

    def clear_messages(self):
        self._exec("DELETE FROM messages")

    # memory
    def remember(self, text):
        self._exec("INSERT OR IGNORE INTO memories(ts, text) VALUES(?,?)", (time.time(), redact(text.strip())))

    def memories(self):
        return [{"id": r[0], "text": r[1]} for r in self._query("SELECT id, text FROM memories ORDER BY id")]

    def edit_memory(self, mem_id, text):
        if text.strip():
            self._exec("UPDATE OR IGNORE memories SET text=? WHERE id=?", (redact(text.strip()[:300]), mem_id))

    def forget(self, mem_id):
        self._exec("DELETE FROM memories WHERE id=?", (mem_id,))

    # activity log
    def log(self, kind, text, agent=None):
        """agent: the team member who did it (jarvis, scholar, forge, herald, operator, scout), if any."""
        self._exec("INSERT INTO activity(ts, kind, text, agent) VALUES(?,?,?,?)", (time.time(), kind, redact(text), agent))
        self._exec("DELETE FROM activity WHERE id < (SELECT MAX(id) - 2000 FROM activity)")

    def activity(self, n=100, agent=None):
        if agent:
            rows = self._query("SELECT ts, kind, text, agent FROM activity WHERE agent=? ORDER BY id DESC LIMIT ?", (agent, n))
        else:
            rows = self._query("SELECT ts, kind, text, agent FROM activity ORDER BY id DESC LIMIT ?", (n,))
        return [{"ts": r[0], "kind": r[1], "text": r[2], "agent": r[3]} for r in rows]

    # ---- handoffs between team members ("Scholar found an assignment -> Forge prepares it")
    def add_handoff(self, from_agent, to_agent, what, status="open"):
        return self._exec("INSERT INTO handoffs(ts, from_agent, to_agent, what, status, result) VALUES(?,?,?,?,?,?)",
                          (time.time(), from_agent, to_agent, redact(what)[:300], status, "")).lastrowid

    def update_handoff(self, hid, status, result=""):
        self._exec("UPDATE handoffs SET status=?, result=? WHERE id=?", (status, redact(result)[:300], hid))

    def handoffs(self, n=30):
        rows = self._query("SELECT id, ts, from_agent, to_agent, what, status, result FROM handoffs ORDER BY id DESC LIMIT ?", (n,))
        return [dict(zip(("id", "ts", "from", "to", "what", "status", "result"), r)) for r in rows]
