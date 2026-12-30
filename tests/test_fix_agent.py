"""Regressions found in the full scan: due dates, the school agent, prepared work, the AI layer, focus mode and the microphone.
Everything outside is faked: no network, sound, microphone, registry or real settings."""
import datetime as dt
import json
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx
import numpy as np

from jarvis import ai, focus, listener, providers, speech
from jarvis.agent import briefing, core, dates, research, sense, sources, triage, worker
from jarvis.agent.builders import docx_builder, pptx_builder, xlsx_builder
from jarvis.config import settings
from jarvis.storage import Store
from jarvis.tools import classroom, codefiles

WED = dt.date(2026, 12, 30)


def new_store():
    return Store(Path(tempfile.mkdtemp()) / "t.db")


class WithSettings(unittest.TestCase):
    """Settings changes stay in memory."""

    def setUp(self):
        p = mock.patch.dict(settings._data, {"private_mode": False, "agent_told": {}, "agent_not_tasks": []})
        p.start()
        self.addCleanup(p.stop)
        u = mock.patch.object(settings, "update", lambda v: settings._data.update(v))
        u.start()
        self.addCleanup(u.stop)

    def patch(self, *a, **k):
        p = mock.patch.object(*a, **k)
        self.addCleanup(p.stop)
        return p.start()


class DateTests(unittest.TestCase):
    def check(self, today, cases):
        for said, want in cases.items():
            self.assertEqual(dates.parse(said, today), want, said)

    def test_spoken_dates(self):  # 87
        self.check(WED, {"next Monday": "2027-01-04", "next Friday": "2027-01-08", "Friday 15 January": "2027-01-15", "5/1": "2027-01-05",
                         "Friday next week": "2027-01-08", "next week Thursday": "2027-01-07", "today's homework is due Friday": "2027-01-01",
                         "not tomorrow but Friday": "2027-01-01", "15 January 2028": "2028-01-15", "05.01.2027": "2027-01-05"})
        self.check(dt.date(2026, 11, 12), {"Friday 20 Nov": "2026-11-20", "next Monday": "2026-11-16", "next Thursday": "2026-11-19"})

    def test_more_ways_to_say_it(self):  # 88
        self.check(WED, {"in 2 weeks": "2027-01-13", "in a week": "2027-01-06", "in two days": "2027-01-01", "the 15th": "2027-01-15",
                         "tmrw": "2026-12-31", "Fri": "2027-01-01", "end of the month": "2026-12-31", "next month": "2027-01-01",
                         "the weekend": "2027-01-02", "a week on Friday": "2027-01-08", "chapter 3 test 12 January": "2027-01-12"})

    def test_not_dates_and_impossible_dates(self):  # 89, 96
        for said in ("buy 2 markers", "10 marks quiz", "maybe 5 of us", "the sun is out", "i sat down", "read the 3rd chapter", "24/7",
                     "30 February", "31 November", "29 Feb 2027", "2027-02-31", "45/1", "last Friday"):
            self.assertIsNone(dates.parse(said, WED), said)

    def test_a_clear_date(self):  # 90
        self.assertEqual(dates.clear("Essay due Friday, party on Saturday", WED), ("2027-01-01", True))
        self.assertEqual(dates.clear("On Monday we learned about volcanoes.", WED), ("2027-01-04", False))
        self.assertEqual(dates.clear("Due by Friday or by Monday", WED), (None, False))

    def test_wording(self):  # 196
        self.assertEqual(dates.due("2026-12-28", WED), "overdue since Monday 28 Dec")
        self.assertEqual(dates.due("2026-12-31", WED), "due tomorrow")
        self.assertEqual(dates.due(None, WED), "no due date")


class TriageTests(unittest.TestCase):
    item = {"source": "gmail", "school": True, "title": "HW", "text": "Hand in the worksheet by Friday.", "when": "2026-12-30"}
    good = {"i": 1, "category": "assignment", "importance": 4, "summary": "s", "deadline": "2027-01-05", "ask": "work",
            "task": {"title": "Worksheet", "type": "worksheet", "requirements": "", "due": "2027-01-05"}}

    def run_with(self, reply, item=None):
        with mock.patch.object(ai, "complete", lambda *a, **k: reply if isinstance(reply, str) else json.dumps(reply)):
            return triage.triage([item or self.item], WED)

    def test_odd_shapes_are_understood(self):  # 95
        for reply in ({"items": [self.good]}, self.good, [{**self.good, "i": "1"}], [{**self.good, "category": ["x"], "importance": "4.0"}],
                      "[1 item] Here it is: " + json.dumps([self.good])):
            self.assertEqual(self.run_with(reply)[0]["task"]["title"], "Worksheet", reply)
        with self.assertRaises(RuntimeError):
            self.run_with([])

    def test_an_impossible_date_is_dropped(self):  # 96
        r = self.run_with([{**self.good, "deadline": "30 Feb", "task": {**self.good["task"], "due": "2027-02-30"}}],
                          {**self.item, "text": "Worksheet"})
        self.assertIsNone(r[0]["task"]["due"])

    def test_the_messages_own_date_wins(self):  # 90
        self.assertEqual(self.run_with([self.good])[0]["task"]["due"], "2027-01-01")
        yesterday = {**self.item, "text": "Due tomorrow", "when": "Tue, 29 Dec 2026 09:00:00 +0000"}
        self.assertEqual(self.run_with([self.good], yesterday)[0]["task"]["due"], "2026-12-30")
        self.assertEqual(self.run_with([self.good], {**self.item, "due": "2027-01-09T23:59"})[0]["task"]["due"], "2027-01-09")
        self.assertEqual(self.run_with([self.good], {**self.item, "text": "Worksheet, see Classroom"})[0]["task"]["due"], "2027-01-05")


class SenseTests(unittest.TestCase):
    def judge(self, text, kind="worksheet"):
        return sense.judge({"title": "Class", "text": text}, "work", kind)[0]

    def test_real_homework_is_not_optional(self):  # 99
        for text in ("Read pages 40-52 for Thursday. If you want extra help, come at lunch.", "Solve questions 1-10. Pay attention to units.",
                     "Finish your colouring for Monday. If you would like help, email me.",
                     "Learn the vocabulary list for Friday. Interested in French club? Ask me."):
            self.assertEqual(self.judge(text), "work", text)

    def test_choices_still_are(self):
        for text in ("Those interested in the chess club sign up by Friday", "If you want to join the trip, tell me",
                     "Science fair project competition. Those interested sign up by Friday"):
            self.assertEqual(self.judge(text), "optional", text)


class AgentRunTests(WithSettings):
    def setUp(self):
        super().setUp()
        self.store, self.notes = new_store(), []
        self.agent = core.Agent(self.store, lambda t, important=False: self.notes.append(t))
        self.items, self.fail = [], None
        self.patch(ai, "agent_may_use", lambda n=1, agent=None: True)
        self.patch(sources, "COLLECTORS", {"classroom": (lambda: True, self.fetch)})

    def fetch(self):
        if self.fail:
            raise RuntimeError(self.fail)
        return [dict(i) for i in self.items]

    def test_items_the_ai_leaves_out_are_tried_again(self):  # 95
        self.items = [{"source": "classroom", "ext_id": "a", "title": "Post", "text": "x"}]
        self.patch(triage, "triage", lambda batch: {})
        self.agent.run()
        self.assertFalse(self.store.seen("classroom", "a"))
        self.agent.run()
        self.agent.run()
        self.assertTrue(self.store.seen("classroom", "a"))
        self.assertIn("look at it yourself", self.agent.last["problems"][0])

    def test_an_expired_sign_in_is_announced_once(self):  # 104
        self.fail = "Your Google sign-in has expired. Sign in again under Connections, Google."
        for _ in range(3):
            self.agent.run()
        self.assertEqual(self.notes, [self.fail])
        self.assertIn("sign-in has expired", briefing.compose(self.store, self.agent)["spoken"])
        self.fail = None
        self.agent.run()
        self.assertNotIn("expired", briefing.compose(self.store, self.agent)["spoken"])

    def test_expired_sources_count_even_when_not_connected(self):  # 104
        self.patch(sources, "COLLECTORS", {"gmail": (lambda: False, lambda: []), "calendar": (lambda: False, lambda: [])})
        self.patch(sources, "EXPIRED", {"gmail": lambda: True, "calendar": lambda: True})
        self.agent.run()
        self.agent.run()
        self.assertEqual(len(self.notes), 1)

    def test_a_missing_model_is_announced_once(self):  # 100
        self.items = [{"source": "classroom", "ext_id": "a", "title": "Post", "text": "x"}]
        self.patch(triage, "triage", mock.Mock(side_effect=RuntimeError(ai.ollama_error(404, '{"error": "model \'m\' not found"}', "m"))))
        self.agent.run()
        self.agent.run()
        self.assertEqual(len(self.notes), 1)
        self.assertIn("isn't installed", self.notes[0])

    def test_long_overdue_tasks(self):  # 103, 196
        for n in range(8):
            self.store.add_task(f"Old {n}", due=(dt.date.today() - dt.timedelta(days=30)).isoformat())
        self.store.add_task("Recent", due=(dt.date.today() - dt.timedelta(days=2)).isoformat())
        noon = dt.datetime.combine(dt.date.today(), dt.time(12))
        self.agent.reminders(noon)
        self.agent.reminders(noon)
        self.assertEqual(len(self.notes), 2)
        self.assertTrue(any(n.startswith("8 tasks are more than a week overdue") for n in self.notes))
        self.assertTrue(any(n.startswith("Recent is overdue since") for n in self.notes))
        b = briefing.compose(self.store, self.agent)
        self.assertIn("1 task overdue, starting with Recent.", b["spoken"])
        self.assertNotIn("Old", b["spoken"])
        self.assertEqual(b["sections"]["tasks"]["open"], 9)

    def test_counts_and_whatsapp_in_the_briefing(self):  # 116, 196
        for n in range(9):
            self.store.add_task(f"New {n}", source="gmail", source_ref=f"gmail:{n}")
        self.store.add_item({"source": "whatsapp", "ext_id": "Sam||hi", "sender": "Sam", "title": "WhatsApp: Sam", "text": "hi"})
        b = briefing.compose(self.store, self.agent)
        self.assertIn("You received 1 new message.", b["spoken"])
        self.assertIn("And 7 more new tasks.", b["spoken"])
        self.assertIn("New 0, no due date", self.agent.summary() + b["spoken"])
        self.assertNotIn("due no due", self.agent.summary() + b["spoken"])
        self.assertFalse(b["empty"])


class SourceTests(WithSettings):
    def test_whatsapp_label_changes_are_the_same_message(self):  # 97
        self.assertEqual([sources._sent_on(x, WED) for x in ("9:41 PM", "Yesterday", "Monday", "Wednesday", "12/5/2026", "28/12/2026", "")],
                         ["2026-12-30", "2026-12-29", "2026-12-28", "2026-12-23", "2026-12-05", "2026-12-28", ""])
        self.assertEqual(sources._sent_on("9:41 PM", WED), sources._sent_on("Yesterday", WED + dt.timedelta(days=1)))

    def test_messages_remembered_the_old_way_stay_seen(self):  # 97
        store = new_store()
        store.add_item({"source": "whatsapp", "ext_id": "Sam|9:41 PM|bring it"})
        store.add_item({"source": "discord", "ext_id": "hw|10:00|T"})
        self.assertTrue(sources._seen(store, {"source": "whatsapp", "ext_id": "Sam|2026-12-29|bring it"}))
        self.assertFalse(sources._seen(store, {"source": "whatsapp", "ext_id": "Sam|2026-12-29|other"}))
        self.assertTrue(sources._seen(store, {"source": "discord", "ext_id": "hw|10:00|T|abc"}))

    def test_two_discord_messages_in_one_minute(self):
        self.patch(sources.discord, "selected_channels", lambda: ["hw"])
        self.patch(sources.discord, "read_channel", lambda name, n: {"messages": [{"time": "10:00", "author": "T", "text": t} for t in "ab"]})
        self.assertEqual(len({i["ext_id"] for i in sources._discord()}), 2)

    def test_classroom_due_time(self):  # 102
        def utc(w):
            return dt.datetime.fromisoformat(classroom._due(w)).astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
        day = {"year": 2027, "month": 1, "day": 5}
        self.assertEqual(utc({"dueDate": day, "dueTime": {"hours": 9}}), "2027-01-05 09:00")
        self.assertEqual(utc({"dueDate": day, "dueTime": {}}), "2027-01-05 00:00")
        self.assertEqual(classroom._due({"dueDate": day}), "2027-01-05")


class WorkerTests(WithSettings):
    def setUp(self):
        super().setUp()
        self.store, self.notes, self.out = new_store(), [], Path(tempfile.mkdtemp())
        self.w = worker.Worker(self.store, lambda t, important=False: self.notes.append(t))
        self.replies, self.found = [], [{"n": 1, "title": "Wiki", "url": "https://en.wikipedia.org/wiki/X", "text": "x"}]
        self.patch(worker, "output_dir", lambda: self.out)
        self.patch(worker.ai, "complete", lambda *a, **k: json.dumps(self.replies.pop(0)))
        self.patch(worker.research, "gather", lambda *a, **k: self.found)
        self.patch(worker.research, "image", lambda *a: None)

    def job(self, kind, req, *replies, title="Volcanoes"):
        self.replies = list(replies)
        self.w._run(self.store.job(self.store.add_job(kind, title, {"requirements": req})))
        return self.store.jobs(limit=1)[0]["result_path"]

    def deck(self, slides, req="6 slides", n=None):
        plan = {"title": "V", "outline": [{"title": f"S{i}", "point": f"point {i}"} for i in range(n or len(slides))]}
        path = self.job("presentation", req, plan, {"slides": slides}, {"ok": True})
        from pptx import Presentation
        return [[p.text for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs] for s in Presentation(path).slides]

    def test_small_ai_slips(self):  # 132, 134
        slides = self.deck([{"title": "A", "bullets": None, "notes": None}, {"title": "B", "layout": "statement", "statement": "Hot", "bullets": None},
                            {"title": "C", "bullets": "First point\nSecond point"}, {"title": "D\x0b", "layout": "chart", "chart": {"series": 5}}])
        text = json.dumps(slides, ensure_ascii=False)
        self.assertEqual(len(slides), 6)
        self.assertIn("•  First point", text)
        self.assertIn("•  point 0", text)
        self.assertNotIn("add your points", text)
        c = next(s for s in slides if "C" in s)
        self.assertEqual(c[c.index("•  First point") - 1:], ["4", "•  First point", "•  Second point"])  # and no blank line first

    def test_no_research_is_said(self):  # 133
        self.found = []
        self.assertEqual(len(self.deck([{"title": "A", "bullets": ["a"]}] * 5)), 6)
        self.assertIn("couldn't find any sources", self.notes[0])

    def test_empty_slides_are_taken_out_and_said(self):  # 134
        self.assertEqual(len(self.deck([{"title": "A", "bullets": ["a"]}] * 3 + [{"title": "Blank"}], n=3)), 5)
        self.assertIn("1 of them empty", self.notes[0])

    def test_counts(self):  # 135
        for text, n in {"100 slides": 25, "12-slide deck": 12, "ten slides": 10, "8-10 slides": 10, "a deck": 10,
                        "read 40 pages of the book and make a deck": 10, "from the 2-page handout make 12 slides": 12}.items():
            self.assertEqual(worker._slide_count(text), n, text)
        for text, n in {"1,500 words": 1500, "a 1000-word essay": 1000, "800-1000 words": 1000, "an essay": 900}.items():
            self.assertEqual(worker._word_count(text, 900), n, text)

    def test_spreadsheet(self):  # 132, 133, 136
        from openpyxl import load_workbook
        path = self.job("spreadsheet", "budget", {"title": "B", "sheets": [{"name": "Pens/Books", "columns": ["Item", "Phone", "Cost"],
                        "rows": [["Pens", "0501234567", "1,200"], {"Item": "Books", "Phone": "007", "Cost": "3.5"}, None]}]})
        ws = load_workbook(path).active
        self.assertEqual([[c.value for c in r] for r in ws.iter_rows(min_row=2)], [["Pens", "0501234567", 1200], ["Books", "007", 3.5]])
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.job("spreadsheet", "budget", {"title": "B", "sheets": [{"name": "A", "columns": ["Item"], "rows": []}]})
        self.assertEqual(len(list(self.out.rglob("*.xlsx"))), 1)

    def test_document_slips(self):  # 132
        sections = [{"heading": "H", "paragraphs": "word " * 100, "bullets": None, "table": {"columns": ["a", "b"], "rows": [{"a": 1, "b": 2}, None]}}]
        path = self.job("document", "essay", {"title": "T", "sections": []}, {"sections": sections}, {"fixes": [{"section": "1", "heading": "Better"}]})
        from docx import Document
        d = Document(path)
        self.assertIn("Better", [p.text for p in d.paragraphs])
        self.assertEqual([c.text for c in d.tables[0].rows[1].cells], ["1", "2"])

    def test_long_titles(self):  # 137
        name = worker._safe("a" * 79 + " . and more")
        self.assertEqual(name, "a" * 79)
        self.assertEqual(worker._safe("CON"), "_CON")
        long = worker._unique(self.out / ("b" * 80) / ("c" * 200 + ".docx"))
        self.assertLessEqual(len(str(long)), 250)
        with mock.patch.object(codefiles, "projects_dir", lambda: self.out):
            r = codefiles.write("p" * 59 + " x", "n" * 80 + ".html", "<p>hi</p>")
        self.assertTrue(r["saved"].endswith(".html") and Path(r["saved"]).exists())

    def test_prepare_again_but_not_twice(self):  # 138
        t = self.store.task(self.store.add_task("Essay", kind="document"))
        job = self.w.queue_task(t)
        self.store.update_job(job, state="waiting")
        self.assertIsNone(self.w.queue_task(t, "document"))      # on its way: not twice
        self.store.update_job(job, state="done")
        self.assertIsNone(self.w.queue_task(t))                  # by itself: once
        self.assertIsNotNone(self.w.queue_task(t, "document"))   # asked for: again

    def test_only_real_trusted_sites(self):
        for d, ok in {"bbc.com": 1, "news.bbc.co.uk": 1, "un.org": 1, "mit.edu": 1, "fun.org": 0, "notbbc.com": 0}.items():
            self.assertEqual(bool(research.TRUSTED.search(d)), bool(ok), d)


class AiTests(WithSettings):
    def setUp(self):
        super().setUp()
        self.patch(ai, "USAGE_FILE", Path(tempfile.mkdtemp()) / "usage.json")
        settings._data.update(llm_provider="ollama", ollama_model="local", ollama_url="http://127.0.0.1:11434",
                              llm_backups=[{"id": "aaaa1", "provider": "openrouter", "model": "m"}])
        self.patch(providers, "get_secret", lambda n: "" if n.startswith("backup") else "k")
        self.asked = []

    def answer(self, **by):
        def one(*a, **k):
            n = providers.name()
            self.asked.append(n)
            if isinstance(by.get(n.split(":")[0]), Exception):
                raise by[n.split(":")[0]]
            return n
        self.patch(ai, "_complete_one", one)

    def test_private_mode_never_falls_back_online(self):  # 32
        settings._data["private_mode"] = True
        self.answer(ollama=httpx.ConnectError("down"))
        for kind in ("agent", "chat"):
            with self.assertRaises(httpx.ConnectError):
                ai.complete("s", "private", kind=kind)
        self.assertEqual(set(self.asked), {"ollama"})
        settings._data["private_mode"] = False
        self.assertEqual(ai.complete("s", "p", kind="chat"), "backup:aaaa1")

    def test_ollama_cloud_models_are_online(self):  # 39
        for model, url, cloud in (("gpt-oss:120b-cloud", "http://127.0.0.1:11434", True), ("qwen3:cloud", "http://127.0.0.1:11434", True),
                                  ("qwen2.5:3b", "http://127.0.0.1:11434", False), ("qwen2.5:3b", "http://192.168.1.9:11434", False),
                                  ("qwen2.5:3b", "https://ollama.example.com", True)):
            settings._data.update(ollama_model=model, ollama_url=url)
            self.assertEqual(providers.is_cloud(), cloud, (model, url))

    def test_failure_kinds(self):  # 100, 101, 171
        for text, kind in {"AI request failed (503): overloaded": "network", "Error code: 529 - overloaded_error": "network", "Connection error.": "network",
                           ai.ollama_error(404, '{"error":"model \'x\' not found"}', "x"): "model", "429: insufficient_quota": "credit",
                           "429 RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProject": "daily", "used 1401 tokens": None}.items():
            self.assertEqual(ai.failure_kind(RuntimeError(text)), kind, text)

    def test_a_dropped_connection_is_not_a_used_up_budget(self):  # 101
        settings._data.update(llm_provider="openrouter", llm_backups=[])
        ai.rest("openrouter", "network")
        self.assertFalse(ai.agent_may_use())
        self.assertIn("couldn't be reached", ai.why_waiting())
        self.assertFalse(ai.usage()["exhausted"])

    def test_a_budget_of_zero(self):  # 173
        settings._data.update(llm_provider="openrouter", agent_daily_budget=0)
        self.assertEqual(ai.usage()["agent_budget"], 0)
        self.assertFalse(ai.agent_may_use())

    def test_the_budget_also_holds_for_a_backup(self):
        settings._data["agent_daily_budget"] = 0
        self.answer(ollama=httpx.ConnectError("down"))
        with self.assertRaises(httpx.ConnectError):
            ai.complete("s", "p")
        self.assertEqual(self.asked, ["ollama"])

    def test_chatgpt_request(self):  # 172
        sent = []
        self.patch(ai.httpx, "post", lambda url, json=None, **k: sent.append(json) or mock.Mock(
            status_code=200, json=lambda: {"choices": [{"message": {"content": "ok"}}]}))
        for provider, new in (("openai", True), ("openrouter", False)):
            settings._data.update(llm_provider=provider, openai_model="gpt-5-mini")
            self.assertEqual(ai.complete("s", "p", kind="chat"), "ok")
            self.assertEqual(("max_completion_tokens" in sent[-1], "temperature" in sent[-1], "max_tokens" in sent[-1]), (new, not new, not new))

    def test_json_after_prose(self):
        self.assertEqual(ai.parse_json('<think>[{"no": 1}]</think>[3 items] {"a": 1}'), {"a": 1})
        with self.assertRaises(ValueError):
            ai.parse_json('{"title": "x", "slides": [{"title": "a"}, {"ti')


class TeamShareTests(WithSettings):
    def test_each_member_keeps_to_its_own_background_share(self):
        settings._data.update(agent_scholar_budget=2, agent_forge_budget=5, agent_daily_budget=25, ai_daily_limit=50, ai_chat_reserve=15)
        used = {"agent": 2, "total": 2, "agent_budget": 25, "limit": 50, "by_agent_background": {"scholar": 2}}
        with mock.patch.object(ai, "usage", lambda: used), mock.patch.object(ai, "_candidates", lambda: ["x"]), \
                mock.patch.object(ai, "_online", lambda n: True), mock.patch.object(ai, "is_down", lambda n: False), \
                mock.patch.object(providers, "chain", lambda: ["x"]):
            self.assertFalse(ai.agent_may_use(agent="scholar"))
            self.assertTrue(ai.agent_may_use(3, agent="forge"))
            self.assertTrue(ai.agent_may_use())
            self.assertIn("Scholar's share", ai.why_waiting("scholar"))


class FocusTests(WithSettings):
    def setUp(self):
        super().setUp()
        settings._data.update(focus_mode="block", focus_block_apps=["Instagram", "Discord"], focus_block_sites=["youtube", "veck.io"],
                              focus_allow_apps=["Microsoft Word"], focus_allow_sites=[], focus_strict=True, focus_passkey="", focus_session={},
                              focus_pause_notifications=False, focus_toasts_off=False, focus_app_toasts_off=[])
        self.f = self.make()

    def make(self, judge=None):
        with mock.patch.object(focus.threading, "Thread"):
            return focus.Focus(judge=judge)

    reason = "I must watch my biology lecture on photosynthesis"

    def test_ai_down_is_not_a_refusal(self):  # 125
        self.f.start(30)
        for judge in (None, mock.Mock(side_effect=RuntimeError("down")), lambda s, p: "[]"):
            self.f.judge = judge
            for r in (self.f.request_access("youtube", self.reason), self.f.request_end("i finished my chemistry assignment")):
                self.assertFalse(r["ok"])
                self.assertIn("isn't answering", r["reply"])
        self.assertEqual(self.f.denied_until, {})

    def test_odd_verdicts(self):
        self.f.start(30)
        self.f.judge = lambda s, p: '{"approve": "true", "minutes": "5 minutes"}'
        self.assertEqual(self.f.request_access("youtube", self.reason)["minutes"], 5)
        self.f.judge = lambda s, p: '{"approve": "false"}'
        self.assertFalse(self.f.request_access("veck.io", self.reason)["ok"])

    def test_an_exception_covers_app_and_website(self):  # 126
        self.f.start(30)
        self.f.judge = lambda s, p: '{"approve": true, "minutes": 5}'
        self.assertTrue(self.f.site_blocked("instagram.com") and self.f.app_blocked("instagram"))
        self.f.request_access("instagram", self.reason)
        self.assertFalse(self.f.site_blocked("instagram.com") or self.f.app_blocked("instagram"))
        self.f.request_access("m.youtube.com", self.reason)
        self.assertFalse(self.f.site_blocked("youtube.com") or self.f.site_blocked("m.youtube.com"))
        self.assertTrue(self.f.site_blocked("veck.io") and self.f.app_blocked("discord"))

    def test_a_restart_gives_no_new_exceptions(self):  # 127
        self.f.start(30)
        self.f.judge = lambda s, p: '{"approve": true, "minutes": 5}'
        for site in ("youtube.com", "veck.io", "instagram"):
            self.assertTrue(self.f.request_access(site, self.reason)["ok"])
        again = self.make(self.f.judge)
        self.assertEqual(again.status()["approvals_left"], 0)
        self.assertFalse(again.site_blocked("youtube.com"))      # what was granted still holds
        self.assertFalse(again.request_access("discord", self.reason)["ok"])

    def test_app_names(self):  # 128
        for exe, name in (("winword", "Microsoft Word"), ("powerpnt", "PowerPoint"), ("ms-teams", "Microsoft Teams"), ("code", "VS Code"),
                          ("acrobat", "Adobe Acrobat"), ("chrome", "Google Chrome"), ("x", "X"), ("vlc64", "vlc")):
            self.assertTrue(focus.app_matches(exe, name), name)
        for exe, name in (("xbox", "x"), ("wordpad", "Word"), ("codeblocks", "Code")):
            self.assertFalse(focus.app_matches(exe, name), name)
        self.assertFalse(self.f.app_blocked("winword", "allow"))

    def test_passkey_needs_the_old_one(self):  # 129
        self.assertTrue(self.f.set_passkey("first one")["ok"])
        self.assertFalse(self.f.set_passkey("second one")["ok"])
        self.assertFalse(self.f.set_passkey("second one", "wrong")["ok"])
        self.assertTrue(self.f.set_passkey("second one", "first one")["ok"])

    def test_an_app_asking_to_save_is_never_killed(self):  # 42
        from jarvis.tools import windows as win
        self.f.start(30)
        import win32gui
        now, shown, enabled = [1000.0], [], [False]
        self.f.session["ends_at"] = 9e9
        self.patch(win, "_windows", lambda: [(7, "Draft", "discord", 4321)])
        self.patch(focus, "_dpi_aware")
        self.patch(focus.time, "time", lambda: now[0])
        self.patch(win32gui, "PostMessage")
        self.patch(win32gui, "GetForegroundWindow", lambda: 0)
        self.patch(win32gui, "IsWindowEnabled", lambda h: enabled[0])
        self.patch(win32gui, "ShowWindow", lambda h, how: shown.append(h))
        self.assertFalse(hasattr(focus, "psutil"))      # nothing here can end a process
        for _ in range(40):
            now[0] += 1.2
            self.f.enforce_once()
        self.assertEqual(shown, [])      # its "save?" box is open: left alone
        enabled[0] = True
        for _ in range(40):
            now[0] += 1.2
            self.f.enforce_once()
        self.assertTrue(shown)

    def test_store_apps_in_the_preview(self):
        from jarvis.tools import windows as win
        self.patch(win, "_windows", lambda: [(1, "Instagram", "applicationframehost", 1), (2, "Notes", "notepad", 2)])
        self.assertEqual(self.f.preview("block"), ["Instagram"])

    def fake_toasts(self, **apps):
        self.patch(focus, "_app_toasts", lambda: list(apps.items()))
        self.patch(focus, "_app_toast", lambda n, on: apps.__setitem__(n, bool(on)) or True)
        winreg = mock.MagicMock()
        p = mock.patch.dict("sys.modules", winreg=winreg)
        p.start()
        self.addCleanup(p.stop)
        self.patch(focus, "get_toasts", lambda: 0)
        return apps

    def test_notifications_come_back(self):  # 40
        apps = self.fake_toasts(chrome=True, discord=True, mine=False)
        settings._data["focus_pause_notifications"] = True
        self.f.start(30, strict=False)
        self.assertEqual(apps, {"chrome": False, "discord": False, "mine": False})
        self.f.end()                  # Windows' main switch was off before: the apps come back all the same
        self.assertEqual(apps, {"chrome": True, "discord": True, "mine": False})
        self.assertEqual(settings.get("focus_app_toasts_off"), [])

    def test_repair_notifications(self):  # 40
        apps = self.fake_toasts(chrome=False, discord=True)
        self.assertEqual(focus.repair_notifications(), ["chrome"])
        self.assertTrue(all(apps.values()))

    def test_the_settings_it_needs_exist(self):  # 40
        from jarvis.config import DEFAULTS
        self.assertIn("focus_app_toasts_off", DEFAULTS)
        self.assertIn("focus_toasts_off", DEFAULTS)
        self.assertIn("agent_told", DEFAULTS)

    def test_leaving_in_your_own_words(self):  # 124
        for t in ("i finished my chemistry assignment", "i have to leave for class", "i've done all my homework", "it's an emergency"):
            self.assertTrue(focus.END_REASON_RE.match(t), t)
        for t in ("i need to use youtube for homework", "i have to write a report", "what have i finished", "i finished"):
            self.assertFalse(focus.END_REASON_RE.match(t), t)

    def test_emoji_are_typed_whole(self):  # 153
        sent = []
        self.patch(focus, "_key", lambda vk=0, scan=0, flags=0: sent.append((scan, flags)))
        focus.type_text("a😀")
        self.assertEqual([s for s, f in sent if f == 4], [0x61, 0xD83D, 0xDE00])


class ListenerTests(WithSettings):
    def make(self, wake=None, on_wake=lambda: None):
        self.got, self.states = queue.Queue(), []
        with mock.patch.object(listener.threading, "Thread"):
            x = listener.Listener(wake, self.got.put, on_wake, lambda k, d=None: self.states.append((k, d)))
        x.stream = object()
        settings._data.update(input_mode="wake_word", wake_word_enabled=True, wake_threshold=0.5, silence_end_ms=900)
        return x

    @staticmethod
    def frames(level, seconds):
        return [np.full(listener.FRAME, level, np.int16)] * int(seconds / 0.08)

    def hear(self, x, *parts):
        for f in sum(parts, []):
            x._hear(f)

    def utterances(self):
        time.sleep(0.05)
        return self.got.qsize()

    def test_talking_before_the_wake_word(self):  # 166
        x = self.make()
        self.hear(x, self.frames(100, 2), (self.frames(3000, 0.4) + self.frames(100, 0.16)) * 9)
        self.assertLess(x.noise * 2.5, 1000)
        self.hear(x, self.frames(900, 15))      # a room that really is noisy
        self.assertGreater(x.noise, 800)

    def test_a_click_does_not_end_the_recording(self):  # 167
        x = self.make()
        x.listen_now(5)
        self.hear(x, self.frames(5000, 0.08), self.frames(100, 1.5))
        self.assertEqual((x.mode, self.utterances()), ("listening", 0))
        self.hear(x, self.frames(3000, 1), self.frames(100, 1.2))
        self.assertEqual((x.mode, self.utterances()), ("idle", 1))

    def test_an_error_does_not_make_him_deaf(self):  # 165
        wake = mock.Mock(score=lambda f: 1.0)
        x = self.make(wake, mock.Mock(side_effect=RuntimeError("no output device")))
        items = iter(self.frames(100, 0.24))
        x.frames.get = lambda: next(items)
        with self.assertLogs("listener"), self.assertRaises(StopIteration):
            x._loop()
        self.assertEqual(x.mode, "idle")

    def test_a_lost_microphone_is_opened_again(self):  # 165
        x = self.make()
        dead = x.stream = mock.Mock(active=False)
        x.wanted, x.mode = True, "listening"
        fine = mock.Mock(active=True)
        with mock.patch.object(listener.sd, "InputStream", return_value=fine), mock.patch.object(listener.sd, "query_devices", return_value={"name": "Mic"}):
            self.assertFalse(x._check_mic(False))
            dead.close.assert_called_once()
            self.assertIs(x.stream, fine)
            self.assertEqual((x.mode, x.wanted), ("idle", True))
            x.stop()
            x._check_mic(False)
        self.assertIsNone(x.stream)      # switched off by you: stays off

    def test_works_without_a_wake_word(self):  # 168
        x = self.make(None)
        self.hear(x, self.frames(100, 1))
        self.assertTrue(x.ptt_begin())
        self.hear(x, self.frames(3000, 1))
        x.ptt_end()
        self.hear(x, self.frames(100, 0.08))
        self.assertEqual((x.mode, self.utterances()), ("idle", 1))


class SpeechTests(WithSettings):
    def setUp(self):
        super().setUp()
        settings._data.update(tts_provider="elevenlabs", tts_volume=1.0)
        self.warned, self.calls = [], []
        self.patch(speech, "sd")
        self.patch(speech, "get_secret", lambda n: "k")
        self.patch(speech, "kokoro_ready", lambda: False)
        self.s = speech.Speaker(lambda on: None, self.warned.append)

    def bad(self, text):
        self.calls.append(text)
        raise RuntimeError("no")

    def test_a_failing_voice_is_not_tried_for_every_sentence(self):  # 170
        with mock.patch.dict(speech.PROVIDERS, elevenlabs=self.bad, edge=lambda t: ("audio", 1)):
            for t in ("One.", "Two.", "Three."):
                self.assertEqual(self.s._synth(t), ("audio", 1))
        self.assertEqual((len(self.calls), len(self.warned)), (1, 1))

    def test_stopping_leaves_nothing_behind(self):
        before = threading.active_count()
        speech.sd.get_stream.return_value.active = False
        with mock.patch.dict(speech.PROVIDERS, elevenlabs=lambda t: (np.zeros(10, np.int16), 24000)):
            for _ in range(5):
                self.s.say(" ".join(["This is quite a long sentence, long enough to stand alone."] * 9))
                self.s.stop()
            time.sleep(0.6)
        self.assertLessEqual(threading.active_count(), before)

    def test_elevenlabs_says_it_plainly(self):  # 190
        for status, body, want in ((401, '{"detail": {"status": "invalid_api_key"}}', "didn't accept your key"), (401, "quota_exceeded", "used up"),
                                   (500, "<html>", "isn't working right now")):
            with mock.patch.object(speech.httpx, "request", return_value=mock.Mock(status_code=status, text=body)):
                with self.assertRaisesRegex(RuntimeError, want):
                    speech.elevenlabs_voices()
        with mock.patch.object(speech, "get_secret", lambda n: ""), self.assertRaisesRegex(RuntimeError, "key first"):
            speech.elevenlabs_usage()

    def test_misheard_words(self):
        for said, want in {"open android messages": "open android messages", "read android messages": "read unread messages",
                           "start cloud gaming": "start cloud gaming", "open cloud": "open Claude"}.items():
            self.assertEqual(speech.fix_misheard(said), want)


if __name__ == "__main__":
    unittest.main()
