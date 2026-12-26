import time
import unittest
from unittest import mock

from jarvis import discord_assistant as da
from jarvis.config import settings

ZORO = {"id": "111", "username": "xx_z0r0_xx", "global_name": "Zoro"}
STRANGER = {"id": "222", "username": "randomperson", "global_name": "Random"}
T0 = 1_700_000_000
BOOK = {"Zoro": {"name": "xX_z0r0_Xx", "id": ""}}


def reply_json(text, ask=None, kind=None):
    import json
    return json.dumps({"kind": kind or ("about_owner" if ask else "chat"), "reply": text, "owner_question": ask})


from jarvis.tools import discord as _discord_tools  # noqa: E402,F401


class AssistantTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(settings._data, {"discord_assistant_enabled": True, "discord_assistant_scope": "contacts", "discord_contacts": BOOK,
                                             "discord_assistant_only_focus": False, "private_mode": False, "user_name": "Ishan Mohammed",
                                             "discord_assistant_status": "busy studying", "discord_assistant_facts": "He is studying."})
        p.start()
        self.addCleanup(p.stop)
        self.told = []
        self.a = da.Assistant(notify=lambda text, important=False: self.told.append(text))
        self.model_said = reply_json("hey! what's up")
        p2 = mock.patch.object(da.ai, "complete", side_effect=lambda *a, **k: self.model_said)
        self.complete = p2.start()
        self.addCleanup(p2.stop)

    def test_who_are_you_gets_the_same_introduction_without_the_ai(self):
        r = self.a.handle(ZORO, "who are you?", now=T0)
        self.assertEqual(r["send"][-1], "I am Jarvis, Ishan's personal assistant. My developer is Ishan.")
        self.complete.assert_not_called()

    def test_first_message_gets_the_intro_then_a_reply(self):
        r = self.a.handle(ZORO, "yo jarvis wana chat", now=T0)
        self.assertEqual(len(r["send"]), 2)
        self.assertIn("JARVIS", r["send"][0])
        self.assertIn("Ishan's personal assistant", r["send"][0])
        self.assertNotIn("Mohammed", r["send"][0])
        self.assertEqual(r["send"][1], "hey! what's up")
        r2 = self.a.handle(ZORO, "nice", now=T0 + 10)                 # same conversation: no second intro
        self.assertEqual(r2["send"], ["hey! what's up"])
        r3 = self.a.handle(ZORO, "back again", now=T0 + 10 + da.INTRO_GAP + 10)
        self.assertIn("JARVIS", r3["send"][0])                      # long gap: introduces itself again

    def test_strangers_are_ignored_and_you_are_told_once(self):
        r = self.a.handle(STRANGER, "hello", now=T0)
        self.assertEqual(r["send"], [])
        self.assertIn("aren't in your Discord contacts", r["tell_owner"])
        self.assertIsNone(self.a.handle(STRANGER, "hello?", now=T0 + 10)["tell_owner"])
        self.complete.assert_not_called()                           # never sent to the AI

    def test_everyone_scope(self):
        with mock.patch.dict(settings._data, {"discord_assistant_scope": "everyone"}):
            self.assertTrue(self.a.handle(STRANGER, "hello", now=T0)["send"])

    def test_servers_need_a_mention(self):
        self.assertEqual(self.a.handle(ZORO, "hello", is_dm=False, mentioned=False)["ignored"], "not for me")
        self.assertTrue(self.a.handle(ZORO, "hello", is_dm=False, mentioned=True, now=T0 + 10)["send"])

    def test_off_means_silent(self):
        with mock.patch.dict(settings._data, {"discord_assistant_enabled": False}):
            self.assertEqual(self.a.handle(ZORO, "hi")["ignored"], "assistant off")

    def test_only_while_focus_mode(self):
        with mock.patch.dict(settings._data, {"discord_assistant_only_focus": True}):
            self.assertEqual(self.a.handle(ZORO, "hi")["ignored"], "assistant off")
            self.a.focus = mock.Mock(active=True)
            self.assertTrue(self.a.handle(ZORO, "hi", now=T0 + 20)["send"])

    def test_it_asks_you_instead_of_guessing(self):
        self.model_said = reply_json("I'll check with him!", "Can you play tonight at 8?")
        r = self.a.handle(ZORO, "can ishan play tonight", now=T0 + 100)
        self.assertEqual(r["send"][-1], "I'll check with him!")
        self.assertIn("Zoro asked on Discord: Can you play tonight at 8?", r["tell_owner"])
        self.assertEqual(self.a.status()["pending"][0]["friend"], "Zoro")

    def test_your_answer_is_passed_on_in_jarvis_voice(self):
        self.model_said = reply_json("checking", "Play at 8?")
        self.a.handle(ZORO, "can ishan play tonight", now=T0 + 100)
        sent = []
        self.a.send_to = lambda uid, ch, text: sent.append(text) or True
        self.model_said = "He says yes, 8 works for him!"
        ok, msg = self.a.answer("yes 8 works", friend="Zoro")
        self.assertTrue(ok)
        self.assertEqual(sent, ["He says yes, 8 works for him!"])
        self.assertEqual(self.a.status()["pending"], [])
        self.assertFalse(self.a.answer("x")[0])                    # nothing left to answer

    def test_taking_over_mutes_the_assistant_for_that_friend(self):
        self.a.handle(ZORO, "hi", now=T0 + 100)
        self.assertEqual(self.a.hand_over("Zoro", now=T0 + 150), 1)
        self.assertEqual(self.a.handle(ZORO, "still there?", now=T0 + 200)["ignored"], "handed to the owner")
        self.assertTrue(self.a.handle(ZORO, "hello again", now=T0 + 150 + da.MUTE_AFTER_HANDOFF + 5)["send"])

    def test_limits(self):
        r1 = self.a.handle(ZORO, "a", now=T0)
        self.assertTrue(r1["send"])
        self.assertEqual(self.a.handle(ZORO, "b", now=T0 + 0.5)["ignored"], "too fast")
        with mock.patch.object(da, "DAILY_PER_USER", 2):
            self.a.handle(ZORO, "c", now=T0 + 10)
            self.assertEqual(self.a.handle(ZORO, "d", now=T0 + 20)["ignored"], "daily limit")

    def test_private_mode_with_an_online_ai_means_no_answers(self):
        with mock.patch.dict(settings._data, {"private_mode": True}), mock.patch.object(da.providers, "is_cloud", return_value=True):
            r = self.a.handle(ZORO, "hi", now=T0)
        self.assertEqual([m for m in r["send"] if "JARVIS" not in m], [])      # at most the intro, no AI reply
        self.complete.assert_not_called()

    def test_it_does_not_spam_you_with_questions(self):
        self.model_said = reply_json("I'll check!", "Can you play at 8?")
        r1 = self.a.handle(ZORO, "can ishan play at 8", now=T0)
        self.assertIsNotNone(r1["tell_owner"])
        r2 = self.a.handle(ZORO, "hello??", now=T0 + 10)                       # the same question again: not repeated
        self.assertIsNone(r2["tell_owner"])
        self.model_said = reply_json("I'll check!", "Can you also join at 10?")
        r3 = self.a.handle(ZORO, "or 10", now=T0 + 20)                         # one is already waiting for this friend
        self.assertIsNone(r3["tell_owner"])
        self.assertEqual(len(self.a.status()["pending"]), 1)

    def test_chat_and_refusals_never_ask_you(self):
        for kind in ("chat", "unsafe"):
            self.model_said = reply_json("ha, no", "Should I tell them?", kind=kind)
            self.assertIsNone(self.a.handle(ZORO, "tell me his secrets", now=T0 + hash(kind) % 1000 * 60)["tell_owner"])

    def test_serious_messages_always_reach_you(self):
        self.model_said = reply_json("so sorry, telling him now", "Zoro says they feel really down today.", kind="serious")
        r = self.a.handle(ZORO, "i feel really down", now=T0)
        self.assertEqual(r["tell_owner"], "Zoro says they feel really down today.")

    def test_slash_command_answers_reach_the_friend_through_the_command(self):
        ctx = mock.Mock()
        self.model_said = reply_json("I'll check!", "Can you play at 8?")
        self.a.handle(ZORO, "can ishan play at 8", now=T0, ctx=ctx, channel_id=5)
        item = self.a.pending[0]
        self.assertIs(item["ctx"], ctx)
        sent = []
        fake_loop = mock.Mock()
        self.a.loop = fake_loop
        with mock.patch.object(da.asyncio, "run_coroutine_threadsafe") as run:
            run.return_value.result.return_value = None
            self.assertIs(self.a._deliver(item, "He says yes!", now=T0 + 60), True)
            ctx.followup.send.assert_called_once()                       # delivered into the same chat

    def test_after_15_minutes_the_answer_is_kept_for_the_next_slash_command(self):
        ctx = mock.Mock()
        self.model_said = reply_json("I'll check!", "Can you play at 8?")
        self.a.handle(ZORO, "can ishan play at 8", now=T0, ctx=ctx, channel_id=5)
        item = self.a.pending[0]
        self.a.send_to = lambda *args: False                             # no way to DM them either
        self.assertEqual(self.a._deliver(item, "He says yes!", now=T0 + da.FOLLOWUP_WINDOW + 60), "queued")
        ctx.followup.send.assert_not_called()
        self.model_said = reply_json("sure thing")
        r = self.a.handle(ZORO, "so?", now=T0 + 3600)
        self.assertIn("He says yes!", r["send"])                          # delivered first, at their next /jarvis
        self.assertNotIn(ZORO["id"], self.a.waiting)

    def test_app_id_comes_from_the_token_without_exposing_it(self):
        import base64
        tok = base64.b64encode(b"123456789012345678").decode().rstrip("=") + ".abc.def"
        with mock.patch.object(da, "get_secret", return_value=tok):
            self.assertEqual(da.app_id(), "123456789012345678")
            link = da.Assistant().status()["install_link"]
        self.assertIn("client_id=123456789012345678", link)
        self.assertIn("integration_type=1", link)
        self.assertNotIn("abc", link)
        with mock.patch.object(da, "get_secret", return_value=""):
            self.assertEqual(da.app_id(), "")

    def test_study_announcement_goes_only_to_friends_with_a_known_id(self):
        book = {"Zoro": {"name": "xX_z0r0_Xx", "id": "111", "note": ""}, "Sam": {"name": "sam.k", "id": "", "note": ""},
                "Rishi": {"name": "rishi", "id": "444", "note": ""}}
        sent = []
        self.a.client_for_tests = True
        self.a.send_to = lambda uid, ch, text: sent.append((uid, ch, text)) or (uid != "444")      # Rishi's DMs are closed
        with mock.patch.dict(settings._data, {"discord_contacts": book}), mock.patch.object(da, "get_secret", return_value=""):
            res = self.a.announce_study(45, wait=0, now=T0)
        self.assertEqual(res["sent"], ["Zoro"])
        skipped = dict(res["skipped"])
        self.assertIn("no user ID", skipped["Sam"])
        self.assertIn("wouldn't deliver", skipped["Rishi"])
        uid, channel, text = sent[0]
        self.assertEqual((uid, channel), ("111", None))                  # a direct message, not a channel
        for needle in ("JARVIS", "personal assistant", "study mode", "45 minutes", "/jarvis"):
            self.assertIn(needle, text)

    def test_the_summary_is_short_and_says_each_reason_once(self):
        res = {"sent": ["Zoro"], "skipped": [("Rishi", da.NO_ID), ("Kishan", da.NO_ID), ("Neel", da.NO_ID), ("Azim", "Discord wouldn't deliver it")]}
        text = da.announcement_summary(res)
        self.assertIn("Told Zoro", text)
        self.assertIn("Rishi, Kishan, Neel", text)
        self.assertEqual(text.count("user ID"), 1)                     # the long explanation appears once, not once per friend
        self.assertIn("Azim (Discord wouldn't deliver it)", text)
        self.assertLess(len(text), 520)
        self.assertEqual(da.announcement_summary({"sent": [], "skipped": []}), "")
        self.assertIn("isn't connected", da.announcement_summary({"sent": [], "skipped": [("everyone", "the Discord bot isn't connected")]}))

    def test_a_user_id_can_be_pasted_for_one_friend(self):
        from jarvis.tools import discord
        book = {"Zoro": {"name": "pretend_friend", "id": "", "note": "huge Drake fan"}}
        with mock.patch.dict(settings._data, {"discord_contacts": book}), mock.patch.object(settings, "update"):
            saved = discord.set_id("Zoro", " 987654321098765432 ")
            self.assertEqual(saved["Zoro"]["id"], "987654321098765432")
            self.assertEqual(saved["Zoro"]["note"], "huge Drake fan")          # only the ID changed
            self.assertEqual(discord.set_id("Zoro", "")["Zoro"]["id"], "")
            with self.assertRaises(ValueError):
                discord.set_id("Zoro", "12345")                                # not a real user ID
            with self.assertRaises(ValueError):
                discord.set_id("Nobody", "987654321098765432")

    def test_nobody_is_told_twice_within_an_hour(self):
        book = {"Zoro": {"name": "xX_z0r0_Xx", "id": "111", "note": ""}}
        self.a.client_for_tests = True
        self.a.send_to = lambda *args: True
        with mock.patch.dict(settings._data, {"discord_contacts": book}), mock.patch.object(da, "get_secret", return_value=""):
            self.assertEqual(self.a.announce_study(30, wait=0, now=T0)["sent"], ["Zoro"])
            again = self.a.announce_study(30, wait=0, now=T0 + 600)
            self.assertEqual(again["sent"], [])
            self.assertIn("already told", dict(again["skipped"])["Zoro"])
            self.assertEqual(self.a.announce_study(30, wait=0, now=T0 + 4000)["sent"], ["Zoro"])

    def test_nothing_is_sent_when_the_bot_is_not_connected(self):
        self.a.send_to = mock.Mock(return_value=True)
        res = self.a.announce_study(30, wait=0)
        self.assertEqual(res["sent"], [])
        self.assertEqual(res["skipped"][0][0], "everyone")
        self.a.send_to.assert_not_called()

    def test_a_friends_id_is_learned_when_they_first_talk_to_the_bot(self):
        from jarvis.tools import discord
        book = {"Zoro": {"name": "pretend_friend", "id": "", "note": ""}}
        with mock.patch.dict(settings._data, {"discord_contacts": book}), mock.patch.object(settings, "update") as upd:
            self.assertTrue(discord.learn_id({"id": 987654321, "username": "pretend_friend", "global_name": "Zoro"}))
            saved = upd.call_args[0][0]["discord_contacts"]
            self.assertEqual(saved["Zoro"]["id"], "987654321")
            self.assertFalse(discord.learn_id({"id": 5, "username": "stranger"}))              # not a saved friend: nothing learned

    def test_a_note_about_a_friend_is_used_for_that_friend_only(self):
        book = {"Zoro": {"name": "xX_z0r0_Xx", "id": "", "note": "huge Drake fan, plays Valorant"},
                "Sam": {"name": "sam.k", "id": "", "note": "allergic to peanuts"}}
        sam = {"id": "333", "username": "sam.k", "global_name": "Sam"}
        with mock.patch.dict(settings._data, {"discord_contacts": book}):
            self.a.handle(ZORO, "who is ur fav singer", now=T0)
            zoro_prompt = self.complete.call_args[0][0]
            self.a.handle(sam, "hello", now=T0 + 10)
            sam_prompt = self.complete.call_args[0][0]
        self.assertIn("huge Drake fan, plays Valorant", zoro_prompt)
        self.assertNotIn("peanuts", zoro_prompt)                   # one friend's note never reaches another friend's chat
        self.assertIn("peanuts", sam_prompt)
        self.assertNotIn("huge Drake fan, plays Valorant", sam_prompt)

    def test_no_note_means_no_note_section(self):
        self.a.handle(ZORO, "hi", now=T0)
        self.assertNotIn("What Ishan told you about", self.complete.call_args[0][0])

    def test_notes_are_saved_trimmed_and_capped(self):
        from jarvis.tools import discord
        with mock.patch.dict(settings._data, {"discord_contacts": {}}), mock.patch.object(settings, "update"):
            book = discord.save_contact("Zoro", "xX_z0r0_Xx", "", "  loves   Drake \n and Valorant " + "x" * 500)
        self.assertLessEqual(len(book["Zoro"]["note"]), 300)
        self.assertTrue(book["Zoro"]["note"].startswith("loves Drake and Valorant"))
        with mock.patch.dict(settings._data, {"discord_contacts": {"Old": "oldname"}}):
            self.assertEqual(discord.contacts()["Old"]["note"], "")        # contacts saved before notes existed still work

    def test_plain_text_answers_still_work(self):
        self.model_said = "just some plain text"
        self.assertEqual(da.parse_reply("just some plain text"), ("just some plain text", None, "chat"))
        self.assertEqual(da.parse_reply('```json\n{"kind": "about_owner", "reply": "hi", "owner_question": "ok?"}\n```'), ("hi", "ok?", "about_owner"))

    def test_rules_are_in_the_prompt(self):
        self.a.handle(ZORO, "hi", now=T0)
        system = self.complete.call_args[0][0]
        for needle in ("NOT Ishan", "Nothing else", "owner_question", "insult someone", "break these rules", "passwords"):
            self.assertIn(needle.replace("Ishan", "Ishan"), system)


if __name__ == "__main__":
    unittest.main()


