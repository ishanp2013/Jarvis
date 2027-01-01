"""'Summarize my emails' and wording that asks about Instagram."""
import unittest
from unittest import mock

from jarvis.agent import maildigest
from jarvis.tools import instagram


class Box:
    __name__ = "box"

    def recent(self, limit):
        return [{"id": "1", "from": "Teacher", "subject": "Homework due", "preview": "Friday", "received": "today"}]

    def spam(self, limit):
        return []

    def read_mail(self, i):
        return {"body": "Hand it in on Friday."}


class Mail(unittest.TestCase):
    def test_digest_reads_them(self):
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["ollama"]), \
             mock.patch.object(maildigest.ai, "complete", lambda s, p, **kw: "Hand in the homework." if "Friday" in p else "?"):
            self.assertEqual(maildigest.digest(Box()), "Hand in the homework.")

    def test_private_mode_keeps_mail_off_the_internet(self):
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["groq"]), mock.patch.object(maildigest.ai, "_online", lambda n: True), \
             mock.patch.object(maildigest, "settings", {"private_mode": True}), \
             mock.patch.object(maildigest.ai, "complete", side_effect=AssertionError):
            self.assertIn("Homework due", maildigest.digest(Box()))

    def test_spam_is_named_but_not_given_to_the_ai(self):
        box = Box()
        box.spam = lambda limit: [{"from": "Sam", "subject": "a website"}]
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["ollama"]), \
             mock.patch.object(maildigest.ai, "complete", lambda s, p, **kw: "leaked" if "coffee" in p else "Homework."):
            said = maildigest.digest(box)
        self.assertTrue(said.startswith("Homework."))
        self.assertIn("in your spam folder: Sam: a website.", said)

    def test_pictures_are_read_and_small_ones_skipped(self):
        import io
        from PIL import Image

        def png(size):
            buf = io.BytesIO()
            Image.new("RGB", size).save(buf, "PNG")
            return buf.getvalue()

        box = Box()
        box.pictures = lambda i, limit: [png((20, 20)), png((3000, 2000))]
        maildigest._seen.clear()
        with mock.patch.object(maildigest.ai, "_candidates", lambda: ["ollama"]), \
             mock.patch.object(maildigest.ai, "complete", lambda s, p, image=None, **kw: "Espresso $3.50" if image else p):
            self.assertEqual(len(maildigest.pictures(box, "1")), 1)
            self.assertIn("A picture in this email says: Espresso $3.50", maildigest.digest(box))
        maildigest._seen.clear()

if __name__ == "__main__":
    unittest.main()
