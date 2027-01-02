"""A small local model typing a tool request as its answer."""
import unittest
from unittest import mock

from jarvis import brain


class WrittenCalls(unittest.TestCase):
    def test_recognised(self):
        said = '{"name": "wikipedia_search", "parameters": {"query": "capital of Egypt"}}, Sir.'
        self.assertEqual(brain.Brain._written_call(said), ("wikipedia_search", {"query": "capital of Egypt"}))
        for normal in ("Cairo, Sir.", '{"a": 1}', '{"name": "Ann", "age": 3}', '{"name": "x", "parameters": {}} is how a tool call looks in JSON.'):
            self.assertIsNone(brain.Brain._written_call(normal), normal)
        self.assertEqual(brain.Brain._visible(said), "")

    def test_ollama_runs_it(self):
        b = brain.Brain(mock.MagicMock(), lambda *a, **k: None, lambda *a, **k: None, lambda: None, worker=True)
        b._system = lambda: ""
        b._history = lambda: []
        b._tools = lambda: [brain.TOOLS["web_search"]]
        b._run_tool = mock.MagicMock(return_value={"ok": 1})
        replies = ['{"name": "web_search", "parameters": {"query": "Egypt"}}', "Cairo."]
        post = lambda *a, **k: mock.MagicMock(json=lambda: {"message": {"role": "assistant", "content": replies.pop(0)}})
        with mock.patch.object(brain.httpx, "post", post):
            self.assertEqual(b._ollama("capital of Egypt?", []), "Cairo.")
        b._run_tool.assert_called_once_with("web_search", {"query": "Egypt"}, [])


if __name__ == "__main__":
    unittest.main()
