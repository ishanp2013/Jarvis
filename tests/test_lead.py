import unittest

from jarvis.brain import Brain


class DelegationLeadTests(unittest.TestCase):
    def _strip(self, s):
        return Brain._DELEGATION_LEAD.sub("", s, count=1)

    def test_announcements_removed(self):
        for s in ("I'll ask Scout to look that up.", "Let me ask Scout about that.", "Sure, I will ask Scout to check the weather.",
                  "One moment, I'm going to have Operator open that.", "I’ll ask Scout to find out…",
                  "Passing that to Forge.", "Asking Herald to send it.", "Handing this over to Operator.", "Over to Scholar.",
                  "Let me get Scholar on that.", "I'll have Herald draft that.", "Forge will put that together.",
                  "Okay, I'll ask Scholar to check your deadlines.", "Let me check with Scout.", "I'll pass this to Operator.",
                  "Operator, check if there's an unsaved document on my desktop.", "Scout, find the latest news."):
            self.assertEqual(self._strip(s + " Paris is the capital.").strip(), "Paris is the capital.", s)
            self.assertEqual(self._strip(s).strip(), "", s)

    def test_real_answers_untouched(self):
        for s in ("Paris is the capital of France.", "The Scout movement began in 1907.", "I'll open YouTube for you.",
                  "Let me think about that.", "Forge is a verb.", "I think Scout is a fine word.", "The herald announced the king's arrival.",
                  "Opening Notepad now.", "Sending the email now.", "I'll check your calendar."):
            self.assertEqual(self._strip(s), s)


if __name__ == "__main__":
    unittest.main()
