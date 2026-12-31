"""'Summarize my emails' and wording that asks about Instagram."""
import unittest
from unittest import mock

from jarvis.agent import maildigest
from jarvis.tools import instagram


class Box:
    __name__ = "box"

    def recent(self, limit):
        return [{"id": "1", "from": "Teacher", "subject": "Homework due", "preview": "Friday", "received": "today"}]

    def read_mail(self, i):
        return {"body": "Hand it in on Friday."}


class Mail(unittest.TestCase):
    def test_no_need_to_say_which(self):
        for t in ("can you just summarize all those emails", "check my emails",
                  "just read all the emails and give me a summary of what all i need to be careful about and what all i should do"):
            self.assertTrue(maildigest.asked(t), t)
        for t in ("reply to my emails", "read the email from sam", "email sam a summary", "search my emails for the invoice",
                  "what's my email address", "how many emails do i have"):
            self.assertFalse(maildigest.asked(t), t)

    def test_digest_reads_them(self):
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["ollama"]), \
             mock.patch.object(maildigest.ai, "complete", lambda s, p, **kw: "Hand in the homework." if "Friday" in p else "?"):
            self.assertEqual(maildigest.digest(Box()), "Hand in the homework.")

    def test_private_mode_keeps_mail_off_the_internet(self):
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["groq"]), mock.patch.object(maildigest.ai, "_online", lambda n: True), \
             mock.patch.object(maildigest, "settings", {"private_mode": True}), \
             mock.patch.object(maildigest.ai, "complete", side_effect=AssertionError):
            self.assertIn("Homework due", maildigest.digest(Box()))

    def test_instagram_wording(self):
        for t in ("how are the videos going", "i meant the instagram", "check my insta", "how's instagram doing"):
            self.assertTrue(instagram.asked(t), t)
        for t in ("open instagram", "play the video", "make me the videos for today"):
            self.assertFalse(instagram.asked(t), t)


if __name__ == "__main__":
    unittest.main()
