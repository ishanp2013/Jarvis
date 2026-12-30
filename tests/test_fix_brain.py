"""Regression tests for the request router, cards, reminders, private mode and the AI's hollow answers. No network, nothing is opened or sent."""
import datetime as dt
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from jarvis import background, brain as B, extras, personality, presence
from jarvis.brain import Brain, TOOLS
from jarvis.config import settings
from jarvis.storage import Store
from jarvis.tools import discord, google, microsoft, outlook_classic, routines, smalltalk, telegram, whatsapp
from jarvis.tools import windows as win

NOW = dt.datetime(2026, 12, 30, 12, 0)        # a Wednesday


class Base(unittest.TestCase):
    values = {}

    def setUp(self):
        self.calls, self.spoken, self.events = [], [], []
        values = {"llm_provider": "groq", "private_mode": False, "honorific": "", "stream_replies": False, "confirm_sends": False,
                  "confirm_close": False, "team_mode": True, "schedules": [], "routines": {}, "user_out": False, "personality": "jarvis",
                  "discord_contacts": {}, "whatsapp_contacts": {}, **self.values}
        self.patch(settings, "_data", {**settings._data, **values})
        self.patch(settings, "update", lambda d: settings._data.update(d))
        for n in ("open_app", "open_url", "youtube", "switch_to", "close_app", "media_key", "lock_pc", "power_action", "cancel_power"):
            self.patch(win, n, lambda *a, _n=n, **k: self.calls.append((_n, a)) or f"{_n} ok")
        self.patch(win, "_windows", lambda: [])
        self.patch(win, "close_target", lambda n: [(1, "Discord", "discord", 1)])
        self.patch(win, "start_apps", lambda: [{"name": n, "appid": n} for n in ("Discord", "Notepad", "Spotify")])
        self.patch(B.subprocess, "Popen", lambda *a, **k: self.fail("started a program"))
        self.patch(B.httpx, "post", lambda *a, **k: self.fail("went online"))
        self.brain = Brain(Store(Path(tempfile.mkdtemp()) / "t.db"), lambda k, d=None: self.events.append((k, d)), self.spoken.append,
                           lambda: mock.Mock())
        self.brain._llm_available = lambda: True
        self.brain._llm = lambda t, direct=None: (self.calls.append(("AI", t)) or "from the AI", [])
        self.brain.agent = mock.Mock(task_list=lambda: self.brain.store.tasks())

    def patch(self, obj, name, new):
        p = mock.patch.object(obj, name, new)
        p.start()
        self.addCleanup(p.stop)

    def ask(self, text, source="text"):
        self.calls.clear()
        self.brain.handle(text, source)
        return self.spoken[-1] if self.spoken else ""


class Router(Base):
    def test_questions_are_not_commands(self):
        for t in ("what is the time complexity of quicksort", "what's the date of the French Revolution", "who invented the battery",
                  "what is open source software", "show me pictures of cats", "open the last email from Sam", "run a virus scan",
                  "hit me up on discord", "change windows to dark theme", "check the preview of my essay", "what is the problem with communism"):
            with self.subTest(t):
                self.ask(t)
                self.assertEqual([c[0] for c in self.calls], ["AI"])

    def test_websites_and_two_commands(self):
        self.ask("go to bbc.com")
        self.assertEqual(self.calls, [("open_url", ("bbc.com",))])
        self.ask("close discord and open notepad")
        self.assertEqual(self.calls, [("close_app", ("discord",)), ("open_app", ("notepad",))])

    def test_unsure_names_are_asked_about(self):
        self.patch(discord, "find_contact", lambda x: (None, None))
        self.patch(discord, "similar", lambda x: ["Zoro"])
        self.patch(discord, "open_chat", lambda n, d=None: "Did you mean Zoro?")
        self.assertEqual(self.ask("message Zorro on Discord hello"), "Did you mean Zoro?")
        self.patch(whatsapp, "find_contact", lambda x: (None, None))
        self.patch(whatsapp, "similar_contacts", lambda x: ["Sam Lee", "Sam Fox"])
        self.assertIn("Did you mean Sam Lee or Sam Fox?", self.ask("call sam on whatsapp"))

    def test_forget(self):
        self.brain.store.remember("my favourite colour is blue")
        self.assertIn("Forgotten", self.ask("forget my favorite color"))
        self.assertEqual(list(self.brain.store.memories()), [])
        self.assertIn("don't have anything saved", self.ask("forget my favourite colour"))

    def test_personality_by_voice(self):
        self.ask("be toxic from now on")
        self.assertEqual(settings["personality"], "toxic")
        self.assertIsNone(personality.asked("be careful"))


class LiveTries(Base):
    """Found while trying commands with the real AI."""

    def test_chrome_and_a_site_or_a_search(self):
        self.ask("open chrome and go to wikipedia")
        self.assertEqual(self.calls, [("open_url", ("https://www.wikipedia.org",))])
        self.ask("open chrome and search for cats")
        self.assertEqual(self.calls, [("open_url", ("https://www.google.com/search?q=cats",))])

    def test_a_yes_after_calling_it_off_does_nothing(self):
        self.ask("restart my laptop")
        self.ask("never mind")
        self.assertIn("Nothing is waiting", self.ask("yes please"))
        self.assertEqual(self.calls, [])

    def test_a_claim_in_the_second_sentence_counts_too(self):
        self.brain.request = "open a new tab in chrome and play 2048"
        for said in ("I'll open a new tab in Chrome and find 2048. I've opened the game in a new tab. Have fun!", "I'll open that for you now.", "Opened it, sir."):
            self.assertEqual(self.brain._hollow(said), "claim", said)
        for said in ("I can't open that here.", "I couldn't find it, so I haven't opened anything.", "2048 is a sliding puzzle game."):
            self.assertIsNone(self.brain._hollow(said), said)
        self.brain.request = "who opened the first museum"
        self.assertIsNone(self.brain._hollow("The first museum was opened in 1683."))

    def test_the_time_somewhere_else(self):
        self.patch(B.weather, "local_time", lambda place: f"time in {place}")
        self.assertIn("time in tokyo", self.ask("what time is it in Tokyo?"))
        self.assertIn("time in new york", self.ask("what's the time in new york right now"))


class SmallCommands(Base):
    def test_focus_mode_with_a_length_needs_no_start(self):
        f = self.brain.focus = mock.Mock(active=False)
        f.start.return_value = {"ok": True, "seconds_left": 1800, "strict": False}
        self.assertIn("30 minutes", self.ask("Focus mode for half an hour"))
        f.start.assert_called_once_with(30)
        self.ask("study for 2 hours")
        f.start.assert_called_once()

    def test_reminder_for_a_time(self):
        self.brain.extras.remind = mock.Mock()
        self.ask("set a reminder for 9pm to sleep")
        at, what = self.brain.extras.remind.call_args[0]
        self.assertEqual((at.hour, at.minute, what), (21, 0, "sleep"))
        self.ask("set a reminder for 21:30 to pack my bag")
        at, what = self.brain.extras.remind.call_args[0]
        self.assertEqual((at.hour, at.minute, what), (21, 30, "pack my bag"))
        self.ask("Remind me at 9pm to call Gran in Paris")
        self.assertEqual(self.brain.extras.remind.call_args[0][1], "call Gran in Paris")

    def test_adding_to_the_list(self):
        for said, title in (("Add milk to my to do list", "Milk"), ("put History essay on my to-do list", "History essay"),
                            ("add a task to email Mr Smith", "Email Mr Smith")):
            self.ask(said)
            self.assertIn(title, [x["title"] for x in self.brain.store.tasks()], said)


class Cards(Base):
    def card(self):
        self.ask("restart my laptop")
        return next(iter(self.brain.pending.values()))

    def test_yes_and_never_mind(self):
        self.card()
        self.ask("never mind")
        self.assertEqual(self.brain.pending, {})
        self.ask("yes please")
        self.assertNotIn("power_action", [c[0] for c in self.calls])
        self.card()
        self.ask("yes please")
        self.assertEqual([c[0] for c in self.calls], ["power_action"])

    def test_yes_after_something_else_is_checked_first(self):
        self.card()
        self.ask("don't forget to buy milk")
        said = self.ask("yes")
        self.assertNotIn("power_action", [c[0] for c in self.calls])
        self.assertIn("Do you mean this", said)
        self.assertEqual(len(self.brain.pending), 1)            # the card is still there
        self.ask("yes")                                         # now it's clear which one
        self.assertEqual([c[0] for c in self.calls], ["power_action"])

    def test_no_to_the_check_cancels_it(self):
        self.card()
        self.ask("open notepad")
        self.ask("yes")
        self.ask("no")
        self.assertEqual(self.brain.pending, {})
        self.assertNotIn("power_action", [c[0] for c in self.calls])

    def test_yes_to_a_newer_question_goes_to_that_question(self):
        self.card()
        self.brain._llm = lambda t, direct=None: (self.calls.append(("AI", t)) or "Shall I add milk to your list?", [])
        self.ask("I'm out of milk")
        self.ask("yes")
        self.assertEqual(self.calls, [("AI", "yes")])

    def test_a_new_card_takes_the_yes(self):
        self.card()
        self.ask("open notepad")
        self.brain.pending.clear()
        self.card()
        self.ask("yes")
        self.assertEqual([c[0] for c in self.calls], ["power_action"])

    def test_old_card_needs_the_button(self):
        self.card()["at"] -= 400
        self.ask("yes")
        self.assertNotIn("power_action", [c[0] for c in self.calls])
        self.assertFalse(self.brain.expects_reply("Done."))

    def test_long_question_is_cut_when_spoken_but_not_on_the_card(self):
        what, cards, said = "Send " + "word " * 100 + "END", [], []
        self.patch(self.brain, "announce", lambda text, **k: said.append(text))
        real = self.brain._request_approval

        def ask(tool, args, **k):
            pid = real(tool, args, **k)
            cards.append(self.brain.pending.pop(pid))       # answered no
            return pid
        self.patch(self.brain, "_request_approval", ask)
        self.assertFalse(self.brain._computer_confirm(what))
        self.assertIn("END", str(cards[0]))
        self.assertLess(len(said[0]), 300)
        self.assertIn("The rest is on the card", said[0])


class Tasks(Base):
    def test_titles_keep_words_that_are_not_dates(self):
        self.assertEqual(B.read_due("buy a present for mum"), ("buy a present for mum", None))
        self.assertIsNone(B.read_due("buy 2 markers")[1])
        self.assertIsNone(B.read_date("30 Feb"))
        self.assertEqual(B.read_due("call gran tomorrow")[0], "call gran")
        for when in ("the 15th", "by the 15th", "by 15th", "in four days", "in a couple of weeks", "friday week", "a week on friday", "friday the 15th", "next friday"):
            title, due = B.read_due(f"call gran {when}")
            self.assertEqual(title, "call gran", when)
            self.assertTrue(due, when)
        self.assertIn("40 marketing emails", self.ask("remind me to answer 40 marketing emails"))

    def test_only_the_named_task_is_done(self):
        self.brain.store.add_task("Maths worksheet")
        self.assertIn("couldn't find", self.ask("mark the science worksheet as done"))
        self.assertIn("Marked Maths worksheet", self.ask("i finished my maths worksheet"))

    def test_time_of_day(self):
        self.assertEqual(B.read_time("to call mum at 5pm", NOW), (NOW.replace(hour=17), "to call mum"))
        self.assertEqual(B.read_time("in 20 minutes to check the oven", NOW)[0], NOW + dt.timedelta(minutes=20))
        self.assertEqual(B.read_time("at 9 to leave", NOW)[0], NOW.replace(hour=21))
        self.assertIsNone(B.read_time("to be at 10 downing street", NOW))

    def test_one_off_reminder_is_kept_until_said(self):
        self.assertIn("I'll remind you", self.ask("remind me in 20 minutes to check the oven"))
        s, = settings["schedules"]
        at = dt.datetime.fromisoformat(f"{s['once']} {s['time']}")
        self.assertFalse(extras.due(s, at - dt.timedelta(minutes=1)))
        self.assertTrue(extras.due(s, at + dt.timedelta(hours=5)))


class Extras(Base):
    def test_every_inside_a_message(self):
        self.assertIsNone(extras.parse_schedule("text Sam that I have practice every Monday at 5"))
        self.assertIsNone(extras.parse_schedule("make a presentation about why birds sing every morning"))
        self.assertTrue(extras.parse_schedule("remind me that I have practice every Monday at 5"))

    def test_after_midnight(self):
        self.assertEqual(extras.parse_schedule("every night at 12, back up my notes")["time"], "00:00")
        self.assertEqual(extras.parse_schedule("every night at 1, back up my notes")["time"], "01:00")

    def test_guide_and_sums(self):
        self.assertFalse(extras.wants_guide("show me how to tie a tie"))
        self.assertTrue(extras.wants_guide("show me how to change the font in Word"))
        self.assertIsNone(extras.sum_card("chart my marks: maths 10/10, english 7/10"))

    def test_circled_picture(self):
        for t in ("what's this?", "translate it", "explain this"):
            self.assertTrue(extras.about_picture(t), t)
        for t in ("turn it up", "what time is it", "close this", "what's on this week"):
            self.assertFalse(extras.about_picture(t), t)

    def walk(self, goal, *answers):
        items = [{"id": 1, "kind": "button", "name": "Insert"}, {"id": 2, "kind": "button", "name": "Close"}, {"id": 3, "kind": "button", "name": "Font Size"}]
        window = mock.Mock(_rects={1: (0, 0, 9, 9), 2: (9, 9, 20, 20), 3: (20, 20, 30, 30)}, snapshot=lambda: ("Word", items, []))
        left, self.rings = list(answers), []
        mark = lambda box, label: self.rings.append(box) or mock.Mock()
        with mock.patch.object(extras.time, "sleep", lambda s: None):
            return extras.walk(goal, window, lambda *a: left.pop(0), lambda s: None, lambda: False, mark=mark, wait=lambda *a: True)

    def test_guide_never_rings_the_wrong_thing(self):
        wrong = '{"id": 2, "say": "Click Insert"}'
        ok, said = self.walk("add a chart", wrong, wrong)
        self.assertEqual((ok, self.rings), (False, []))
        self.assertIn("won't point at the wrong thing", said)
        self.assertTrue(self.walk("add a chart", wrong, '{"id": 1, "say": "Click Insert"}', '{"done": true}')[0])
        self.assertEqual(self.rings, [(0, 0, 9, 9)])

    def test_guide_accepts_ordinary_wording(self):
        for goal, say, name in (("add a chart", "Click here", "Insert"), ("change the font", "Pick a bigger number", "Font Size"),
                                ("save it", "Now press the Save button", "Save"), ("print", "Open the File menu", "File Tab")):
            self.assertTrue(extras._belongs({"name": name}, goal, say), say)


class Clock(unittest.TestCase):
    def test_clock(self):
        for said, want in {"what time is it": "It's 12:00.", "what's the date tomorrow": "That's Thursday, 31 December 2026.",
                           "how many days until friday": "2 days. It's on Friday, 1 January.", "how many hours until midnight": "12 hours."}.items():
            self.assertEqual(smalltalk.clock(said, NOW), want)
        for said in ("what time is it in Tokyo", "when is my exam", "what is the time complexity of quicksort"):
            self.assertIsNone(smalltalk.clock(said, NOW))


class Small(unittest.TestCase):
    def test_routine_keeps_capitals_and_commas(self):
        name, steps = routines.parse_define("When I say Bye Mode, message Sam saying hi, see you soon, then lock my laptop")
        self.assertEqual((name, steps), ("bye mode", ["message Sam saying hi, see you soon", "lock my laptop"]))

    def test_leaving(self):
        self.assertFalse(presence.leaving("I'm going to work on my essay"))
        self.assertTrue(presence.leaving("I'm going to work"))

    def test_stopped_research_stays_stopped(self):
        for error in (False, True):
            started, go = threading.Event(), threading.Event()

            def research(job):
                started.set()
                go.wait(5)
                if error:
                    raise RuntimeError("cut off")
                return "found it", []
            jobs = background.Jobs(research, lambda *a, **k: None, lambda j: None)
            job = jobs.submit("research", "x", "x")
            self.assertTrue(started.wait(5))
            job["_stop"].set()
            go.set()
            job["_thread"].join(5)
            self.assertEqual((job["state"], job["result"]), ("stopped", "Stopped."))


class Answers(Base):
    def run_ai(self, request, *replies):
        self.prompts, left = [], list(replies)

        def loop(prompt, sources):
            self.prompts.append(prompt)
            self.brain._round()
            text = left.pop(0)
            for word in re.findall(r"\S+\s*", text):
                self.brain._emit_text(word)
            return text
        self.brain.request, self.brain.acting = request, "operator"
        self.heard = []
        self.brain._live = self.heard.append
        self.brain._provider_loop = lambda: loop
        return self.brain._answer(request, [])

    def test_a_claim_without_a_tool_is_asked_again(self):
        reply = self.run_ai("open notepad", "Opened Notepad.", "Opened Notepad.")
        self.assertEqual(len(self.prompts), 2)
        self.assertIn("haven't actually done that", reply)
        self.assertNotIn("Opened", "".join(self.heard))

    def test_real_answers_are_left_alone(self):
        self.assertEqual(self.run_ai("what's the capital of France", "Paris."), "Paris.")
        self.assertEqual((len(self.prompts), "".join(self.heard)), (1, "Paris."))

    def test_reasoning_is_never_shown(self):
        self.assertEqual(self.run_ai("hi", "<think>the user says hi</think>Hello there.").strip(), "Hello there.")
        self.assertEqual("".join(self.heard).strip(), "Hello there.")

    def test_stop_ends_the_answer(self):
        self.patch(self.brain, "_cancelled", lambda: True)
        with self.assertRaises(B.Interrupted):
            self.brain._run_tool("system_info", {}, [])

    def test_two_requests_do_not_share_state(self):
        self.brain.request = "mine"
        t = threading.Thread(target=lambda: setattr(self.brain, "request", "theirs"))
        t.start()
        t.join()
        self.assertEqual(self.brain.request, "mine")


class Private(Base):
    def test_answers_about_you_stay_out_of_the_history(self):
        self.patch(self.brain, "_private_cloud", lambda: True)
        for role, text, agent in (("user", "read my email", ""), ("assistant", "From Q: secret", "herald"), ("user", "what's on my list", ""),
                                  ("assistant", "secret task" + B.PRIVATE_MARK, "operator"), ("user", "who won", ""),
                                  ("assistant", "France won.", "scout"), ("user", "now", "")):
            self.brain.store.add_message(role, text, agent, "jarvis")
        self.assertEqual([m["text"] for m in self.brain._history()], ["who won", "France won."])


class PrivateBackup(Base):
    """The model on this PC fails; the backup is online."""

    def setUp(self):
        super().setUp()
        del self.brain._llm
        settings._data["private_mode"] = True
        self.slot, self.asked = [], []

        class Use:
            def __init__(s, n): s.n = n
            def __enter__(s): self.slot.append(s.n); return {"label": s.n}
            def __exit__(s, *a): self.slot.pop()
        self.patch(B.providers, "use", Use)
        self.patch(B.providers, "chain", lambda: ["local", "online"])
        self.patch(B.providers, "label", lambda n: n)
        self.patch(B.providers, "is_cloud", lambda: bool(self.slot) and self.slot[-1] == "online")
        self.patch(B.ai, "order", lambda: ["local", "online"])
        self.patch(B.ai, "rest", lambda *a: None)
        self.reads_mail = False

        def loop(prompt, sources):
            self.asked.append(self.slot[-1])
            if self.slot[-1] == "local":
                if self.reads_mail:
                    with mock.patch.dict(TOOLS["email_unread"], fn=lambda **k: [{"from": "Q", "subject": "secret"}]):
                        self.brain._run_tool("email_unread", {}, sources)
                raise RuntimeError("429 too many requests")
            self.assertNotIn("secret", prompt + str(self.brain._history()))
            return "Hello."
        self.brain._provider_loop = lambda: loop

    def test_ordinary_question_may_use_the_backup_without_private_history(self):
        self.brain.store.add_message("user", "read my email", "", "jarvis")
        self.brain.store.add_message("assistant", "From Q: secret" + B.PRIVATE_MARK, "herald", "jarvis")
        self.brain.store.add_message("user", "who won the cup", "", "jarvis")
        self.assertEqual(self.brain._llm("who won the cup")[0], "Hello.")
        self.assertEqual(self.asked, ["local", "online"])

    def test_after_reading_mail_it_stays_here(self):
        self.reads_mail = True
        self.assertIn("private mode", self.brain._llm("anything important today", "herald")[0])
        self.assertEqual(self.asked, ["local"])

    def test_a_personal_request_stays_here(self):
        self.assertIn("private mode", self.brain._llm("reply to sam's email")[0])
        self.assertEqual(self.asked, ["local"])

    def test_background_agent_stays_here(self):
        self.reads_mail = True
        with self.assertRaises(RuntimeError):
            self.brain.run_specialist("herald", "anything important today")
        self.assertEqual(self.asked, ["local"])


class FocusReason(Base):
    def test_a_reason_is_judged_before_the_task_is_marked(self):
        self.brain.store.add_task("History essay")
        self.brain.focus = mock.Mock(active=True, session={"strict": True}, request_end=lambda t: {"ok": False, "reply": "Not yet."})
        self.assertIn("Not yet.", self.ask("I've finished the history essay"))
        self.brain.focus = mock.Mock(active=False, session={})
        self.assertIn("Marked History essay", self.ask("I've finished the history essay"))


class Connections(Base):
    def test_expired_sign_in_says_so(self):
        for mod in (microsoft, google, outlook_classic):
            self.patch(mod, "connected", lambda *a: False)
        self.patch(microsoft, "expired", lambda: False)
        self.patch(google, "expired", lambda *a: True)
        for f in (B.mail, B.calendar, B.todo, lambda: B.add_event("x", "2026-12-31T10:00")):
            with self.assertRaisesRegex(RuntimeError, "Sign in again under Connections, Google"):
                f()
        self.patch(google, "expired", lambda *a: False)
        with self.assertRaisesRegex(RuntimeError, "No email account"):
            B.mail()

    def test_telegram_messages_are_read_once(self):
        got = []
        self.patch(telegram, "updates", lambda limit=0: got.append(limit) or [])
        TOOLS["telegram_messages"]["fn"]()
        self.assertEqual(got, [20])


if __name__ == "__main__":
    unittest.main()
