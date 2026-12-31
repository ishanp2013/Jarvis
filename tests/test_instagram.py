"""Instagram numbers: reading, saying them and speaking up when a video takes off."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis.tools import instagram as ig

POSTED = dt.datetime.now().astimezone().replace(hour=6, minute=0).strftime("%Y-%m-%dT%H:%M:%S%z")


def answer(method, url, **kw):
    body = kw.get("json") or {}
    if method == "GET":
        data = {"items": [{"id": "ca_1", "user_id": "u"}]}
    elif url.endswith("USER_INFO"):
        data = {"successful": True, "data": {"followers_count": 120}}
    elif url.endswith("USER_MEDIA"):
        data = {"successful": True, "data": {"data": [{"id": str(i), "caption": "My robot #ai", "timestamp": POSTED,
                                                       "like_count": 5, "comments_count": 2} for i in range(4)]}}
    else:
        views = answer.views if body["arguments"]["ig_media_id"] == "0" else 100
        data = {"successful": True, "data": {"data": [{"name": "views", "values": [{"value": views}]},
                                                      {"name": "shares", "total_value": {"value": 3}}]}}
    return mock.Mock(status_code=200, json=lambda: data)


class Instagram(unittest.TestCase):
    def setUp(self):
        for obj, name, new in ((ig, "FILE", Path(tempfile.mkdtemp()) / "i.json"), (ig, "get_secret", lambda n: "k"),
                               (ig.httpx, "request", answer)):
            p = mock.patch.object(obj, name, new)
            p.start()
            self.addCleanup(p.stop)
        answer.views = 150

    def test_report(self):
        said = ig.report("how are my videos doing", ig.fetch())
        self.assertIn("450 views", said)
        self.assertIn("6 AM video from today", said)
        self.assertIn("120 followers", said)
        self.assertEqual(ig.report("how many followers do i have", ig.fetch()), "You have 120 followers.")

    def test_a_video_taking_off_is_told_once(self):
        first = ig.fetch()
        self.assertEqual(ig.news(first), [])
        ig.FILE.write_text(__import__("json").dumps(first), encoding="utf8")
        answer.views = 3_800_000
        data = ig.fetch()
        said = ig.news(data)
        self.assertEqual(len(said), 1)
        self.assertIn("passed 1 million views", said[0])
        self.assertEqual(ig.news(data), [])

    def test_only_reading(self):
        with self.assertRaises(AssertionError):
            ig._run({"id": "x"}, "INSTAGRAM_REPLY_TO_COMMENT", {})

    def test_which_words_ask_about_it(self):
        for t in ("how are my videos doing", "did anything go viral", "brief me on instagram", "how many followers do i have"):
            self.assertTrue(ig.asked(t), t)
        for t in ("open instagram", "make me a video about space", "how are you doing", "play my video"):
            self.assertFalse(ig.asked(t), t)


if __name__ == "__main__":
    unittest.main()
