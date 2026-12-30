import unittest
from unittest import mock

from jarvis import focus
from jarvis.brain import DISCORD_MSG2_RE, DISCORD_MSG_RE, DISCORD_OPEN_RE
from jarvis.config import settings
from jarvis.tools import discord


def with_book(book):
    return mock.patch.dict(settings._data, {"discord_contacts": book})


class DiscordContactTests(unittest.TestCase):
    def test_old_and_new_formats(self):
        with with_book({"Zoro": "xX_z0r0_Xx", "Sam": {"name": "sam.k", "id": "123"}}):
            c = discord.contacts()
            self.assertEqual(c["Zoro"], {"name": "xX_z0r0_Xx", "id": "", "note": ""})
            self.assertEqual(c["Sam"]["id"], "123")

    def test_find_by_what_you_say(self):
        with with_book({"Zoro": {"name": "xX_z0r0_Xx", "id": ""}, "Big Sam": {"name": "sam.k", "id": ""}}):
            self.assertEqual(discord.find_contact("zoro")[0], "Zoro")
            self.assertEqual(discord.find_contact("my friend zoro")[0], "Zoro")
            self.assertEqual(discord.find_contact("big sam")[0], "Big Sam")
            self.assertEqual(discord.find_contact("zorro"), (None, None))       # only similar: ask, never type into that chat
            self.assertEqual(discord.similar("zorro"), ["Zoro"])
            self.assertEqual(discord.find_contact("someone else"), (None, None))

    def test_unspeakable_names_become_nicknames(self):
        with with_book({"Zoro": {"name": "xX_z0r0_Xx", "id": ""}, "Sam": {"name": "whatever", "id": "42"}}):
            self.assertEqual(discord.nickname_for({"username": "xx_z0r0_xx", "global_name": None, "id": "1"}), "Zoro")
            self.assertEqual(discord.nickname_for({"username": "xX z0r0 Xx", "id": "9"}), "Zoro")        # spaces and case don't matter
            self.assertEqual(discord.nickname_for({"username": "other", "global_name": "Other", "id": "42"}), "Sam")   # matched by ID
            self.assertEqual(discord.nickname_for({"username": "stranger", "global_name": "A Stranger", "id": "7"}), "A Stranger")

    def test_save_and_remove(self):
        with with_book({}), mock.patch.object(settings, "update") as upd:
            book = discord.save_contact("Zoro", "xX_z0r0_Xx", "ID 123456")
            self.assertEqual(book["Zoro"], {"name": "xX_z0r0_Xx", "id": "123456", "note": ""})
            upd.assert_called()
            with self.assertRaises(ValueError):
                discord.save_contact("", "x")
            with self.assertRaises(ValueError):
                discord.save_contact("Zoro", "  ")

    def test_notes_survive_re_adding_and_can_be_changed_on_their_own(self):
        book = {"Zoro": {"name": "old name", "id": "111", "note": "huge Drake fan"}}
        with with_book(book), mock.patch.object(settings, "update") as upd:
            fixed = discord.save_contact("Zoro", "new name", "", None)        # re-adding to fix the name keeps the note and the ID
            self.assertEqual((fixed["Zoro"]["name"], fixed["Zoro"]["id"], fixed["Zoro"]["note"]), ("new name", "111", "huge Drake fan"))
            changed = discord.set_note("Zoro", "  loves   Valorant  ")
            self.assertEqual(changed["Zoro"]["note"], "loves Valorant")
            self.assertEqual(changed["Zoro"]["name"], "old name")             # only the note changed
            self.assertEqual(discord.save_contact("Zoro", "x", "", "")["Zoro"]["note"], "")   # an explicit empty note clears it
            with self.assertRaises(ValueError):
                discord.set_note("Nobody", "hi")
            upd.assert_called()

    def test_commands(self):
        for s in ("open my chat with Zoro on Discord", "go to my dm with zoro on discord"):
            self.assertEqual(DISCORD_OPEN_RE.match(s).group(1).lower(), "zoro", s)
        m = DISCORD_MSG_RE.match("message Zoro on Discord saying Hello there, bro")
        self.assertEqual((m.group(1), m.group(2)), ("Zoro", "Hello there, bro"))
        m = DISCORD_MSG_RE.match("send Zoro a message on Discord: See you at 5")
        self.assertEqual((m.group(1), m.group(2)), ("Zoro", "See you at 5"))
        m = DISCORD_MSG2_RE.match("tell Zoro that the game starts soon on Discord")
        self.assertEqual((m.group(1), m.group(2)), ("Zoro", "the game starts soon"))
        for s in ("check my class group on discord", "open discord", "post hi in general on discord"):
            self.assertFalse(DISCORD_OPEN_RE.match(s) or DISCORD_MSG_RE.match(s) or DISCORD_MSG2_RE.match(s), s)

    def test_open_chat_types_but_never_presses_enter_to_send(self):
        keys, typed = [], []
        with with_book({"Zoro": {"name": "xX_z0r0_Xx", "id": ""}}), \
                mock.patch.object(focus, "press", side_effect=lambda vk, ctrl=False: keys.append((vk, ctrl))), \
                mock.patch.object(focus, "type_text", side_effect=typed.append), \
                mock.patch("jarvis.tools.windows.find_windows", return_value=[(1, "Discord", "discord", 1)]), \
                mock.patch("jarvis.tools.windows.switch_to"), mock.patch("time.sleep"), mock.patch.object(discord, "_in_front", return_value=True):
            reply = discord.open_chat("zoro", "Hello Zoro")
        self.assertEqual(typed, ["xX_z0r0_Xx", "Hello Zoro"])
        self.assertEqual(keys, [(0x4B, True), (0x0D, False)])       # Ctrl+K, then Enter once: to pick the chat. Not after the message.
        self.assertIn("press Enter", reply)

    def test_unknown_friend(self):
        with with_book({}):
            self.assertIsNone(discord.open_chat("nobody", "hi"))


if __name__ == "__main__":
    unittest.main()
