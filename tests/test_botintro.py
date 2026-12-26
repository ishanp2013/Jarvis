import time
import unittest
from unittest import mock

from jarvis.config import settings
from jarvis.tools import slack, telegram

INTRO = "I am Jarvis, Sam's personal assistant. My developer is Ishan."


def message(text, kind="private", age=0):
    return {"update_id": 1, "message": {"text": text, "date": time.time() - age, "chat": {"id": 7, "type": kind, "first_name": "Kit"}}}


class BotIntroTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(settings._data, {"user_name": "Sam Lee", "assistant_name": "Jarvis", "telegram_chats": {}})
        p.start()
        self.addCleanup(p.stop)

    def telegram_replies(self, update):
        sent = []

        def call(method, **params):
            if method == "sendMessage":
                sent.append(params["text"])
            if method == "getMe":
                return {"username": "sams_bot"}
            return [update] if method == "getUpdates" and params.get("limit") == 100 else []

        with mock.patch.object(telegram, "_call", side_effect=call), mock.patch.object(telegram.settings, "update"):
            telegram.updates()
        return sent

    def test_telegram_answers_who_are_you_and_nothing_else(self):
        self.assertEqual(self.telegram_replies(message("who are you?")), [INTRO])
        self.assertEqual(self.telegram_replies(message("/start")), [INTRO])
        self.assertEqual(self.telegram_replies(message("who are you meeting")), [])
        self.assertEqual(self.telegram_replies(message("who are you", age=3600)), [])
        self.assertEqual(self.telegram_replies(message("who are you", "group")), [])
        self.assertEqual(self.telegram_replies(message("@Sams_Bot who are you", "group")), [INTRO])

    def test_slack_answers_only_when_the_bot_is_named_in_a_new_message(self):
        posted, history = [], []

        def call(method, http="GET", **kw):
            if method == "auth.test":
                return {"user_id": "B1"}
            if method == "chat.postMessage":
                posted.append(kw["text"])
            return {"messages": history}

        slack._seen.clear()
        slack._me.clear()
        with mock.patch.object(slack, "_call", side_effect=call), mock.patch.object(slack, "channels", return_value=[{"id": "C1"}]):
            slack.answer_who()                                     # the first look only notes where to start
            history[:] = [{"ts": "9999999999.2", "text": "who are you"}, {"ts": "9999999999.1", "text": "<@B1> who are you?"}]
            slack.answer_who()
        self.assertEqual(posted, [INTRO])


if __name__ == "__main__":
    unittest.main()
