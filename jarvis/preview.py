"""A clickable preview of a change Builder has prepared: your dashboard with the change in it, running on made-up data.

The page is built in the job's own folder and served to this computer only. It has no connection to the running Jarvis,
so nothing clicked in it does anything, and it may not load anything from the internet."""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CSP = ('<meta http-equiv="Content-Security-Policy" content="default-src \'self\' \'unsafe-inline\' \'unsafe-eval\' data: blob:">')
_servers = {}


def build(job_folder):
    """Make (or remake) the preview for the change in `job_folder`. Returns the folder to serve."""
    job_folder = Path(job_folder)
    out = job_folder / "preview"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "ui", out / "ui")
    r = subprocess.run(["git", "apply", "--include=ui/*", "--ignore-whitespace", "--whitespace=nowarn", str(job_folder / "change.patch")],
                       cwd=str(out), capture_output=True, creationflags=NO_WINDOW, timeout=60)
    if r.returncode != 0:
        raise RuntimeError("The files have changed since this was built, so I can't preview it. Ask me to build it again.")
    # the made-up data comes from a separate process with an empty data folder, so nothing of yours can get into it
    python = Path(sys.executable).with_name("python.exe")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        r = subprocess.run([str(python if python.exists() else sys.executable), "-m", "jarvis.preview", str(out / "ui" / "demo-data.js")],
                           cwd=str(ROOT), env={**os.environ, "LOCALAPPDATA": empty}, capture_output=True, creationflags=NO_WINDOW, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("I couldn't prepare the preview: " + r.stderr.decode("utf-8", "replace").strip()[-200:])
    page = out / "ui" / "index.html"
    html = page.read_text(encoding="utf-8").replace("<head>", "<head>" + CSP, 1)
    html = html.replace('<script src="orb.js">', '<script src="demo-data.js"></script><script src="orb.js">', 1)
    page.write_text(html, encoding="utf-8")
    return out / "ui"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve(folder):
    """The address of `folder` on this computer only."""
    folder = str(folder)
    if folder not in _servers:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=folder))
        threading.Thread(target=server.serve_forever, daemon=True, name="preview").start()
        _servers[folder] = server
    return f"http://127.0.0.1:{_servers[folder].server_address[1]}/index.html"


def shots(job_folder, moments=(8, 14, 22)):
    """Pictures of the preview after that many seconds, taken by a browser with no window: (seconds, png) one at a time."""
    edge = next((p for p in (Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                             for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists()), None)
    if not edge:
        raise RuntimeError("I need Microsoft Edge to look at the preview.")
    url = serve(build(job_folder)) + "#look"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for seconds in moments:
            target = Path(tmp) / f"{seconds}.png"
            subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={Path(tmp) / 'edge'}",
                            "--window-size=1280,800", f"--virtual-time-budget={seconds * 1000}", f"--screenshot={target}", url],
                           capture_output=True, timeout=90, creationflags=NO_WINDOW)
            if target.exists():
                yield seconds, target.read_bytes()


# ---------------------------------------------------------------- the made-up data (run as: python -m jarvis.preview out.js)
_PRETEND = """(() => {
  const D = %s;
  let n = 0;
  const emit = (kind, d) => window.onJarvis && window.onJarvis(kind, d);
  const decide = (id, yes) => {
    D.init.pending = D.init.pending.filter((p) => p.id !== id);
    setTimeout(() => emit("approval_done", { id, approved: yes }), 50);
  };
  const reply = (text) => {
    emit("message", { role: "user", text, ts: Date.now() / 1000 });
    emit("state", { state: "thinking" });
    setTimeout(() => { emit("state", { state: "speaking" });
      emit("message", { role: "assistant", agent: "jarvis", text: "This is only a preview, so I can't do that here.", ts: Date.now() / 1000 }); }, 900);
    setTimeout(() => emit("state", { state: "idle" }), 3200);
  };
  const fake = {
    approve: (id) => decide(id, true), reject: (id) => decide(id, false), approve_always: (id) => decide(id, true),
    send_text: reply, save_settings: (changes) => Object.assign(D.init.settings, changes),
  };
  // a browser with no window draws very few frames, so moving things would stand still: run them off the clock instead
  if (location.hash === "#look") window.requestAnimationFrame = (draw) => setTimeout(() => draw(performance.now()), 33);
  window.jarvisApi = new Proxy({}, { get: (_, name) => name === "then" || name === "builder_preview" ? undefined :
    async (...args) => fake[name] ? fake[name](...args) : name in D ? structuredClone(D[name]) : {} });
  addEventListener("load", () => {
    dispatchEvent(new Event("pywebviewready"));
    if (location.hash === "#look") {                        // Jarvis looking for himself: no start-up screen, no note
      const style = document.createElement("style"); style.textContent = "#boot{display:none!important}"; document.head.appendChild(style);
      return;
    }
    const note = document.createElement("div");
    note.textContent = "PREVIEW with made-up data. F11 for full screen. Say yes or no on the card in Jarvis.";
    note.style.cssText = "position:fixed;left:50%%;bottom:6px;transform:translateX(-50%%);z-index:99999;padding:4px 12px;border-radius:12px;background:#000c;color:#fff;font:12px sans-serif;pointer-events:none";
    document.body.appendChild(note);
  });
})();"""


def write_data(target):
    from unittest import mock

    from . import app
    from .brain import Brain
    from .storage import Store

    store = Store()
    brain = Brain(store, lambda *a, **k: None, lambda *a, **k: None, lambda: None)
    j = mock.Mock(store=store, brain=brain, state="idle", game_mode=False, overlay=None, listener=None, awake=None,
                  ready={"stt": True, "wake": True})
    j.worker.current = None
    j.agent.running = False
    j.agent.next_run.return_value = time.time() + 600
    api = app.Api(j)
    for agent, kind, text in [("scholar", "agent", "Checked school"), ("forge", "agent", "Prepared a draft"),
                              ("operator", "quick", "open youtube"), ("scout", "tool", "Searched the news")]:
        store.log(kind, text, agent)
    brain._request_approval("close_app", {"name": "an example app"})
    sections = {"tasks": {"overdue": [], "new": [], "done": [], "top": [{"id": 1, "title": "Maths worksheet", "due": "today"}]},
                "messages": {"emails": 3, "messages": 5, "school": 1, "important": [], "needs_reply": [], "announcements": []},
                "agent": {"checks": 2, "analysed": 3, "files": [], "approvals": 1, "failed": [], "waiting": 0, "problems": []},
                "schedule": {"today": [{"time": "16:00", "subject": "Football practice"}], "tomorrow": [], "due_tomorrow": [], "calendar_error": ""}}
    data = {
        "init": api.init(), "team": api.team(), "activity": api.activity(), "team_feed": api.team_feed(),
        "today": {"briefing": {"spoken": "One thing is due today.", "since": time.time() - 40000, "sections": sections},
                  "status": {"name": "Laptop", "cpu": 14, "ram": 61, "battery": None, "keep_awake": False, "game_mode": False},
                  "phone": {"installed": False, "devices": []}, "approvals": [], "activity": store.activity(12), "agent": {}},
        "chat_history": [{"role": "assistant", "agent": "jarvis", "text": "Ready when you are.", "ts": time.time()}],
        "routines": {}, "whatsapp_contacts": [], "discord_contacts": [], "edge_voices": [], "jobs_status": [], "jobs": [],
        "agent_status": {"last_run": time.time(), "next_run": time.time() + 600, "summary": "", "problems": [], "running": False,
                         "usage": {"agent": 0, "agent_budget": 25, "total": 3, "limit": 50}},
    }
    Path(target).write_text(_PRETEND % json.dumps(data, default=str), encoding="utf-8")


if __name__ == "__main__":
    write_data(sys.argv[1])
