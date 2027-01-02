"""The "Always approve" button on approval cards."""
import time
import unittest
from unittest import mock

from jarvis import brain
from jarvis.config import settings


class AlwaysApprove(unittest.TestCase):
    def setUp(self):
        self.b = brain.Brain(mock.MagicMock(), lambda *a, **k: None, lambda *a, **k: None, lambda: None, worker=True)
        self.b._say = mock.MagicMock()
        settings.update({"always_approve": []})
        self.addCleanup(settings.update, {"always_approve": []})

    def test_claude_code_is_not_asked_again(self):
        pid = self.b._request_approval("computer_confirm", {"what": "Claude Code wants to run this command: dir", "token": "t1"})
        self.b.approve_always(pid)
        self.assertEqual(settings.get("always_approve"), ["claude_code"])
        self.assertTrue(self.b._computer_confirm("Claude Code wants to run this command: echo hi", timeout=1))
        self.assertEqual(self.b.pending, {})
        # a screen step is another sort of card, so it still asks
        self.assertFalse(self.b._computer_confirm("Press the Buy button", timeout=0.1))

    def test_other_cards_of_the_kind_go_through_too(self):
        ran = []
        with mock.patch.dict(brain.TOOLS["away_on"], fn=lambda: ran.append(1) or "ok"):
            first, _ = self.b._request_approval("away_on", {}), self.b._request_approval("away_on", {})
            self.b.approve_always(first)
            self.assertEqual((len(ran), self.b.pending), (2, {}))
            self.b._request_approval("away_on", {})
            time.sleep(1)
            self.assertEqual(len(ran), 3)


if __name__ == "__main__":
    unittest.main()
