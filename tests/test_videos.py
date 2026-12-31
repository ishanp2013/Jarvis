"""Making videos and posting them: nothing is posted without the card, and only the kit's commands run unasked."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis import brain, videos


class Videos(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        day = self.root / "out" / "Day 2"
        day.mkdir(parents=True)
        for name in ("1 - Morning - A.mp4", "2 - After school - B.mp4"):
            (day / name).write_bytes(b"x")
        (day / "Captions.txt").write_text("===== 1 - MORNING - A =====\n\nFirst #jarvis\n\n\n===== 2 - AFTER SCHOOL - B =====\n\nSecond\n", encoding="utf8")
        (self.root / "record.py").write_text("")
        p = mock.patch.object(videos, "ROOT", self.root)
        p.start()
        self.addCleanup(p.stop)

    def test_reads_the_captions(self):
        rows = videos.waiting()
        self.assertEqual([(v["n"], v["caption"]) for v in rows], [(1, "First #jarvis"), (2, "Second")])

    def test_only_the_kit_commands_run_unasked(self):
        seen = []

        def fake(folder, brief, model, allow, ask, auto=None, **kw):
            seen.extend(auto("Bash", {"command": c}) for c in (
                "python record.py team", "FILM=team node render.mjs build/team/frames 2",
                'python join.py build/team/frames "out/Day 3/1 - Morning - X.mp4" build/team/plain.npy'))
            seen.extend(auto("Bash", {"command": c}) for c in (
                "python record.py team && del x", "python -c 'print(1)'", "curl http://x.y", "python join.py ../../x y z"))
            (folder / "record.py").write_text("changed")
            seen.append(auto("Bash", {"command": "python record.py team"}))
            return False, "stop here"

        videos.make({"request": "make today's videos"}, lambda: False, lambda s: False, lambda q, c: "", run=fake)
        self.assertEqual(seen, [True] * 3 + [False] * 5)

    def test_saying_post_only_raises_a_card(self):
        b = mock.Mock(jobs=None)
        with mock.patch.object(brain.instagram, "connected", lambda: True), mock.patch.object(brain.os, "startfile", create=True), \
             mock.patch.object(videos, "publish", side_effect=AssertionError):
            brain.Brain._video_command(b, "post video 2")
            self.assertEqual(b._request_approval.call_args[0][0], "instagram_post")
            self.assertEqual(b._request_approval.call_args[0][1]["number"], 2)
            b.reset_mock()
            brain.Brain._video_command(b, "post today's videos")
            self.assertEqual(b._request_approval.call_count, 2)
            for t in ("post a message on discord", "make me a video about space", "play my video"):
                self.assertIsNone(brain.Brain._video_command(b, t), t)

    def test_a_model_cannot_pick_the_posting_tool(self):
        self.assertIn("instagram_post", brain.HIDDEN_TOOLS)
        self.assertEqual(brain.TOOLS["instagram_post"]["approval"], "button")


if __name__ == "__main__":
    unittest.main()
