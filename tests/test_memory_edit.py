"""Editing a long memory keeps all of it."""
import unittest

from jarvis.storage import Store


class EditMemory(unittest.TestCase):
    def test_long_text_is_kept(self):
        store = Store()
        store.remember("short note for the edit test")
        ident = next(m["id"] for m in store.memories() if m["text"] == "short note for the edit test")
        long = "word " * 200 + "end"
        store.edit_memory(ident, long)
        self.assertIn(long, [m["text"] for m in store.memories()])
        store.forget(ident)


if __name__ == "__main__":
    unittest.main()
