"""Tasks that run in the background, several at once.

Jarvis normally does one thing at a time. When a request holds several separate jobs ("check restaurants near me, also research the
news, and open Chrome and play a game") it is split into tasks:

    research tasks  run in PARALLEL (each on its own worker, up to MAX_PARALLEL at a time), each reporting as soon as it finishes
    screen tasks    run ONE AT A TIME (there is one mouse, one keyboard and one window in front), in the background too

Anything else in the request that isn't a research or screen job stays with Jarvis's normal handling.
"""
import logging
import re
import threading
import time
import uuid

log = logging.getLogger("background")
MAX_PARALLEL = 3
MAX_TASKS = 5
KEEP = 20

_MARKERS = re.compile(r"\b(at the same time|meanwhile|in the background|while you(?:'re| are)? (?:at it|doing)|and also|also|simultaneously|in parallel)\b", re.I)
_ACTION = re.compile(r"^(?:and |then |also |please |can you |could you )*(?:check|find|search|look|research|tell me|read|open|play|write|make|get|show|"
                     r"compare|summari[sz]e|list|fetch|download|run|start|launch|book|plan)\b", re.I)

SPLIT_SYSTEM = (
    "You split a user's request to their desktop assistant into separate tasks. Reply with JSON only: "
    '{"tasks": [{"kind": "research" | "screen" | "other", "title": "<3 to 5 words>", "request": "<the task on its own, with every detail the user gave>", '
    '"app": "<app name for a screen task, else empty>"}]}. '
    '"research" = looking something up: facts, news, places, ratings, reviews, prices, summaries (reading only, no actions). '
    '"screen" = doing something inside an app on the computer: opening it, clicking, typing, playing a game, filling a form. '
    '"other" = anything else (sending a message, making a file, controlling a device, a plain question). '
    "Keep each task self-contained and do not invent tasks. If the request is really one task, return just one.")


def looks_multitask(text):
    """A cheap check, before spending an AI call: does this read like several separate asks?"""
    t = (text or "").strip()
    if len(t) < 60:
        return False
    if _MARKERS.search(t) and len(re.findall(r"[.;!?]|\balso\b|\bat the same time\b|\band then\b", t)) >= 2:
        return True
    sentences = [s.strip() for s in re.split(r"(?<=[.!?;])\s+", t) if s.strip()]
    return sum(1 for s in sentences if _ACTION.match(s.lower())) >= 3


def parse_tasks(raw):
    """[{kind, title, request, app}] from the model's JSON, tidied; [] when it isn't usable."""
    from . import ai
    try:
        data = ai.parse_json(raw) if raw else None
    except ValueError:
        return []
    out = []
    for t in (data or {}).get("tasks", []) if isinstance(data, dict) else []:
        if not isinstance(t, dict) or not str(t.get("request") or "").strip():
            continue
        kind = str(t.get("kind", "other")).lower()
        out.append({"kind": kind if kind in ("research", "screen", "other") else "other",
                    "title": str(t.get("title") or t["request"])[:40].strip(), "request": str(t["request"]).strip()[:600],
                    "app": str(t.get("app") or "").strip()[:40]})
    return out[:MAX_TASKS]


def split(text, complete):
    """Break a request into tasks with one cheap AI call. [] when it can't be split (the caller handles it normally)."""
    try:
        return parse_tasks(complete(SPLIT_SYSTEM, text))
    except Exception as e:
        log.warning("couldn't split the request: %s", e)
        return []


class Jobs:
    """run_research(job) -> (text, sources); run_screen(job, should_stop) -> (ok, text); announce(job) is told when one finishes."""

    def __init__(self, run_research, run_screen, announce, run_build=None, max_parallel=MAX_PARALLEL):
        self.run_research, self.run_screen, self.announce, self.run_build = run_research, run_screen, announce, run_build
        self._sem = threading.BoundedSemaphore(max_parallel)
        self._screen = threading.Lock()
        self._jobs = []
        self._lock = threading.Lock()

    # ---- starting
    def submit(self, kind, title, request, app="", **extra):
        """extra may hold run(job, should_stop) -> (ok, text), for a kind of job that brings its own runner."""
        job = {"id": uuid.uuid4().hex[:6], "kind": kind, "title": title or request[:40], "request": request, "app": app, "state": "queued",
               "result": "", "sources": [], "started": time.time(), "ended": None, "_stop": threading.Event(), "_thread": None, **extra}
        with self._lock:
            self._jobs.append(job)
            del self._jobs[:-KEEP * 2]
        t = threading.Thread(target=self._run, args=(job,), daemon=True, name=f"job-{job['id']}")
        job["_thread"] = t
        t.start()
        return job

    def _run(self, job):
        lane = self._screen if job["kind"] == "screen" else self._sem
        try:
            with lane:
                if job["_stop"].is_set():
                    job["state"], job["result"] = "stopped", "Stopped before it started."
                else:
                    job["state"] = "running"
                    runner = job.get("run") or {"screen": self.run_screen, "build": self.run_build}.get(job["kind"])
                    if runner:
                        ok, text = runner(job, job["_stop"].is_set)
                        job["state"] = "done" if ok else ("stopped" if job["_stop"].is_set() or text == "Stopped." else "failed")
                        job["result"] = text
                    else:
                        job["result"], job["sources"] = self.run_research(job)
                        job["state"] = "done"
                        if job["_stop"].is_set():            # stopped meanwhile: nobody wants to hear it any more
                            job["state"], job["result"], job["sources"] = "stopped", "Stopped.", []
        except Exception as e:
            log.exception("job %s failed", job["id"])
            job["state"], job["result"] = ("stopped", "Stopped.") if job["_stop"].is_set() else ("failed", str(e)[:200] or "That failed.")
        job["ended"] = time.time()
        try:
            self.announce(job)
        except Exception:
            log.exception("announce failed")

    # ---- control and status
    def stop(self, kind=None):
        """Ask running and waiting jobs (of one kind, or all) to stop. Returns how many."""
        n = 0
        with self._lock:
            for j in self._jobs:
                if j["state"] in ("queued", "running") and (kind is None or j["kind"] == kind):
                    j["_stop"].set()
                    n += 1
        return n

    def active(self, kind=None):
        with self._lock:
            return [j for j in self._jobs if j["state"] in ("queued", "running") and (kind is None or j["kind"] == kind)]

    def status(self):
        with self._lock:
            rows = list(self._jobs)[-KEEP:]
        return [{"id": j["id"], "kind": j["kind"], "title": j["title"], "state": j["state"], "result": j["result"][:600],
                 "seconds": int((j["ended"] or time.time()) - j["started"])} for j in reversed(rows)]

    def wait(self, timeout=10):
        """For tests: wait for every job to finish."""
        end = time.time() + timeout
        for j in list(self._jobs):
            t = j.get("_thread")
            if t:
                t.join(max(0.0, end - time.time()))
