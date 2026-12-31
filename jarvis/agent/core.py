"""The background agent loop.

Every `agent_interval_min` minutes (and on "check now"):
1. collect new items from Classroom, Gmail, Outlook, WhatsApp Desktop, phone notifications and Discord
2. send school items, and personal ones that could hold a to-do (setting agent_personal_todos), to the AI in
   batches (agent/triage.py); everything else is kept as a count only
3. add everything you have to do to the task list (the Tasks tab), with deadlines and priorities
4. turn school emails that need a reply into reply drafts, shown as approval cards (never sent on their own)
5. tell you about anything important (dashboard, phone, and a spoken line if you're at the laptop)

Every minute it also checks reminders: the day before a deadline and the morning of it.
It pauses in game mode and on a low battery, and stops at its share of the daily AI budget."""
import datetime as dt
import logging
import re
import threading
import time

from .. import ai, providers
from ..config import settings
from ..tools import google, microsoft
from . import dates, sense, sources, triage

log = logging.getLogger("agent")
BATCH = 10
TRIES = 3      # an item the AI keeps leaving out of its answer is given up after this many checks
SIGN_IN = re.compile(r"sign[ -]?in (?:has )?(?:expired|ended)|sign in again|reconnect it", re.I)
OLD = 7        # days overdue after which a task is mentioned once more, and then left on the Tasks tab


class Agent:
    def __init__(self, store, notify, request_reply=None, paused=None, on_task=None):
        triage.notes = lambda: [m["text"] for m in store.memories()]
        """notify(text, important=False); request_reply(item, text) shows a reply draft card;
        paused() -> reason string to skip a scheduled run (game mode, low battery), or None;
        on_task(task) is called for each new task (the worker prepares a draft of it)."""
        self.store, self.notify = store, notify
        self.request_reply = request_reply or (lambda item, text: None)
        self.on_task = on_task or (lambda task: None)
        self.paused = paused or (lambda: None)
        self.lock = threading.Lock()
        self.running = False
        self.tries = {}      # (source, id) of items the AI left out -> how often
        self.last = {"when": settings.get("agent_last_run") or 0, "summary": "Not run yet.", "problems": []}

    # ---------------- scheduling
    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="agent").start()

    def next_run(self):
        return (settings.get("agent_last_run") or 0) + int(settings.get("agent_interval_min") or 45) * 60

    def _loop(self):
        time.sleep(60)  # let Jarvis finish starting
        while True:
            try:
                self.reminders()
                if settings.get("agent_enabled", True) and (time.time() >= self.next_run() or sources.whatsapp_due()):
                    why = self.paused()
                    if why:
                        log.info("agent skipped: %s", why)
                    else:
                        self.run("schedule" if time.time() >= self.next_run() else "WhatsApp, now you've paused")
            except Exception:
                log.exception("agent loop")
            time.sleep(60)

    def status(self):
        return {"enabled": bool(settings.get("agent_enabled", True)), "running": self.running, "last_run": self.last["when"],
                "next_run": self.next_run(), "summary": self.last["summary"], "problems": self.last["problems"],
                "usage": ai.usage(), "school_senders": sources.school_patterns()}

    # ---------------- one check
    def run(self, reason="manual"):
        if not self.lock.acquire(blocking=False):
            return "I'm already checking."
        self.running = True
        try:
            return self._run(reason)
        finally:
            self.running = False
            self.lock.release()

    def _run(self, reason):
        started = time.time()
        items, problems = sources.collect(self.store)
        personal_ok = settings.get("agent_personal_todos", True) and not (settings.get("private_mode") and providers.is_cloud())
        school = [it for it in items if it["school"] or (personal_ok and sources.worth_reading(it))]
        for it in items:
            if not any(it is x for x in school):
                self.store.add_item(it)  # remembered (so it isn't counted again), never sent to the AI
        new_tasks, drafts, important, analysed, waiting, missed = [], 0, [], 0, 0, 0
        for it in school:  # full email text for school mail (the list only has a preview)
            if it["school"] and it["source"] in ("gmail", "outlook"):
                try:
                    mod = google if it["source"] == "gmail" else microsoft
                    it["text"] = (mod.read_mail(it["ext_id"]).get("body") or it["text"])[:3000]
                except Exception:
                    pass
        broken = {}      # what needs you to do something, e.g. {"gmail": "Your Google sign-in has expired..."}
        for start in range(0, len(school), BATCH):
            batch = school[start:start + BATCH]
            if not ai.agent_may_use(agent="scholar"):
                waiting += len(school) - start
                problems.append(ai.why_waiting("scholar"))
                break
            try:
                results = triage.triage(batch)
            except ai.OutOfBudget as e:
                waiting += len(school) - start
                problems.append(str(e))
                break
            except Exception as e:
                problems.append(f"Understanding failed: {str(e)[:160]}")
                log.warning("triage failed: %s", e)
                if ai.failure_kind(e) in ("model", "key", "credit"):      # it won't fix itself
                    broken["AI"] = f"I can't read your messages: {str(e)[:160]}"
                continue  # left unseen, so it's retried next time
            for i, it in enumerate(batch):
                r, key = results.get(i), (it["source"], it["ext_id"])
                if not r:
                    self.tries[key] = self.tries.get(key, 0) + 1
                    if self.tries[key] < TRIES:
                        missed += 1
                        continue      # left unseen, so it's tried again at the next check
                    problems.append(f"I couldn't understand this one, please look at it yourself: {it.get('title') or it.get('sender')}")
                self.tries.pop(key, None)
                item_id = self.store.add_item(it)
                if not r or not item_id:
                    continue
                analysed += 1
                self.store.update_item(item_id, category=r["category"], importance=r["importance"], summary=r["summary"],
                                       needs_reply=int(r["needs_reply"]), deadline=r["deadline"], reply=r["reply"])
                ask, kind, prepare = "none", "other", False
                if r["task"]:
                    ask, kind, prepare = sense.judge(it, r.get("ask"), r["task"]["type"])
                if ask != "none":
                    tid = self.store.add_task(r["task"]["title"], r["task"]["requirements"], kind, r["task"]["due"],
                                              r["importance"], it["source"], f'{it["source"]}:{it["ext_id"]}',
                                              status="maybe" if ask == "optional" else "open")
                    if tid and ask == "optional":
                        self.notify(f"Optional: {r['task']['title']}. It's under Maybe in your tasks, if you're interested.", important=False)
                    elif tid:
                        new_tasks.append({"title": r["task"]["title"], "due": r["task"]["due"]})
                        self.store.log("task", f'Added to your tasks: {r["task"]["title"]} (from {it["source"]})', "scholar")
                        try:
                            if it["school"] and prepare:  # Forge prepares school work only
                                self.on_task(self.store.task(tid))
                        except Exception:
                            log.exception("on_task")
                if (r["reply"] and ask != "optional" and it["school"] and it["source"] in ("gmail", "outlook")
                        and not sources.AUTOMATED.search(str(it.get("address", "")).lower())):
                    self.request_reply(it, r["reply"])
                    drafts += 1
                if ask != "optional" and it["school"] and (r["importance"] >= 4 or r["category"] in ("assignment", "test")):
                    important.append(r["summary"] or it["title"])
        # tell the user
        for t in new_tasks:
            self.notify(f"New task: {t['title']}, {dates.due(t['due'])}.", important=True)
        for s in important[:3]:
            if not any(s == t["title"] for t in new_tasks):
                self.notify(s, important=False)
        self._tell_once({**{p.split(":")[0]: p.split(": ", 1)[-1] for p in problems if SIGN_IN.search(p)}, **broken},
                        {p.split(":")[0] for p in problems} | ({"AI"} if not analysed else set()))
        n_school = sum(1 for it in school if it["school"])
        parts = [f"{len(items)} new item{'s' if len(items) != 1 else ''}", f"{n_school} from school"]
        if len(school) > n_school:
            parts.append(f"{len(school) - n_school} personal checked for to-dos")
        if analysed:
            parts.append(f"{analysed} understood")
        if new_tasks:
            parts.append(f"{len(new_tasks)} new task{'s' if len(new_tasks) != 1 else ''}")
        if drafts:
            parts.append(f"{drafts} reply draft{'s' if drafts != 1 else ''} waiting for approval")
        if waiting:
            parts.append(f"{waiting} waiting for " + ("the AI" if any("couldn't be reached" in p or "isn't working" in p for p in problems) else "AI budget"))
        if missed:
            parts.append(f"{missed} to be tried again")
        summary = ", ".join(parts) + "."
        self.last = {"when": time.time(), "summary": summary, "problems": problems}
        settings.update({"agent_last_run": time.time()})
        self.store.log("agent", f"Checked ({reason}, {time.time() - started:.0f}s): {summary}" + (
            " Problems: " + "; ".join(problems) if problems else ""), "scholar")
        return summary

    def _tell_once(self, broken, failing):
        """Something only you can fix (an expired sign-in, a missing AI model): said once, not at every check.
        It stays in agent_told (the briefing mentions it) until that source works again."""
        told = {k: v for k, v in (settings.get("agent_told") or {}).items() if k in failing}
        for text in dict.fromkeys(v for v in broken.values() if v not in told.values()):
            self.notify(text, important=True)
        told.update(broken)
        if told != (settings.get("agent_told") or {}):
            settings.update({"agent_told": told})

    # ---------------- reminders
    def reminders(self, now=None):
        now = now or dt.datetime.now()
        old = []
        for t in self.store.tasks():
            d = dates.as_date(t["due"])
            if not d:
                continue
            days = (d - now.date()).days
            done = set(filter(None, (t["reminded"] or "").split(",")))
            key, text = None, None
            if days == 1 and "1d" not in done and now.hour >= 16:
                key, text = "1d", f"Reminder: {t['title']} is due tomorrow."
            elif days == 0 and "0d" not in done and now.hour >= 7:
                key, text = "0d", f"Reminder: {t['title']} is due today."
            elif days < -OLD and "old" not in done and now.hour >= 7:
                self.store.update_task(t["id"], reminded=",".join(sorted(done | {"old", "over"})))
                old.append(t["title"])
            elif days < 0 and "over" not in done and now.hour >= 7:
                key, text = "over", f"{t['title']} is {dates.say(t['due'], now.date())}. Mark it done if you've finished it."
            if key:
                self.store.update_task(t["id"], reminded=",".join(sorted(done | {key})))
                self.notify(text, important=True)
        if old:
            self.notify((f"{old[0]} is" if len(old) == 1 else f"{len(old)} tasks are") + " more than a week overdue. "
                        f"I'll stop mentioning {'it' if len(old) == 1 else 'them'}, but {'it stays' if len(old) == 1 else 'they stay'} on the Tasks tab.",
                        important=True)

    # ---------------- the task list, for the brain and the dashboards
    def task_list(self):
        rows = self.store.tasks()
        today = dt.date.today()
        for r in rows:
            r["priority"] = dates.priority(r, today)
            r["due_text"] = dates.say(r["due"], today)
        return sorted(rows, key=lambda r: (-r["priority"], r["due"] or "9999"))

    def summary(self, limit=5):
        rows = self.task_list()
        if not rows:
            return "Your task list is clear."
        head = f"You have {len(rows)} open task{'s' if len(rows) != 1 else ''}. "
        return head + " ".join(f"{r['title']}, {dates.due(r['due'])}." for r in rows[:limit])
