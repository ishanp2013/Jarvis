"""Builder (Jarvis changing his own code). Claude Code and the screenshot are stubbed; git is real, in a throwaway repository."""
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from jarvis import preview
from jarvis.brain import TOOLS, Brain
from jarvis.storage import Store
from jarvis.tools import builder


class PhraseTests(unittest.TestCase):
    def test_plain_requests_to_change_jarvis(self):
        for text in ("add a christmas theme to the UI", "Add a Christmas theme to the u i.", "make the dashboard purple",
                     "can you add a clock to the interface", "change your colours to red", "add a halloween theme",
                     "tell claude code to add snow", "give yourself a new logo", "add a timer to jarvis"):
            self.assertIsNotNone(builder.wants_change(text), text)

    def test_ordinary_requests_are_left_alone(self):
        for text in ("open youtube", "add milk to my to-do list", "make a folder on the desktop", "add a meeting to my calendar",
                     "make a powerpoint about a space theme", "what's on the dashboard", "open the jarvis dashboard",
                     "change the volume to 50", "create a game for the school website"):
            self.assertIsNone(builder.wants_change(text), text)


class ToolChoiceTests(unittest.TestCase):
    def pick(self, installed, ready, want="auto"):
        with mock.patch.object(builder, "cli", lambda t="claude": t if t in installed else None), \
                mock.patch.object(builder, "signed_in", lambda t: t in ready), mock.patch.object(builder, "personal", lambda t: True), \
                mock.patch.object(builder.settings, "get", lambda k, *a: want if k == "builder_ai" else False):
            return builder.check_allowed()

    def test_uses_whichever_is_signed_in(self):
        self.assertEqual(self.pick({"claude", "codex"}, {"codex"}), "codex")
        self.assertEqual(self.pick({"claude", "codex"}, {"claude", "codex"}), "claude")
        self.assertEqual(self.pick({"claude", "codex"}, {"claude", "codex"}, want="codex"), "codex")

    def test_says_what_is_missing(self):
        with self.assertRaisesRegex(RuntimeError, "Neither"):
            self.pick(set(), set())
        with self.assertRaisesRegex(RuntimeError, "codex login"):
            self.pick({"codex"}, set())

    def test_codex_is_kept_in_the_copy_and_offline(self):
        def fake_run(cmd, **kw):
            self.cmd, self.stdin = cmd, kw["input"]
            Path(cmd[cmd.index("--output-last-message") + 1]).write_text("Added snow.")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(builder, "cli", lambda t="claude": "codex"), mock.patch.object(builder.subprocess, "run", fake_run):
            self.assertEqual(builder.run_codex("copy", "add snow"), "Added snow.")
        self.assertEqual(self.cmd[self.cmd.index("--sandbox") + 1], "workspace-write")
        self.assertIn("sandbox_workspace_write.network_access=false", self.cmd)
        self.assertEqual(self.cmd[-1], "-")
        self.assertIn("add snow", self.stdin)


class GitTests(unittest.TestCase):
    """The whole round trip: build in a copy, preview card, apply to unsaved files, undo."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        (self.root / "ui").mkdir(parents=True)
        (self.root / "notes").mkdir()
        (self.root / "notes" / "private.md").write_text("secret")
        (self.root / "ui" / "app.css").write_bytes(b"body { color: blue; }\r\n")
        for args in (["init", "-q"], ["config", "core.autocrlf", "true"], ["config", "user.name", "t"], ["config", "user.email", "t@t"],
                     ["add", "ui"], ["commit", "-qm", "first"]):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        (self.root / "ui" / "app.css").write_bytes(b"body { color: blue; }\r\n/* not committed yet */\r\n")
        self.said, self.cards, self.restarts, self.seen = [], [], [], {}

        def fake_claude(folder, request):
            self.seen["notes"] = (Path(folder) / "notes").exists()
            self.seen["css"] = (Path(folder) / "ui" / "app.css").read_text()
            with open(Path(folder) / "ui" / "app.css", "a") as f:
                f.write("body { color: red; }\n")
            (Path(folder) / "ui" / "snow.js").write_text("// snow\n")
            return "Added a red theme."

        def fake_shot(folder, target):
            Path(target).write_bytes(b"png")
            return True

        for p in (mock.patch.object(builder, "ROOT", self.root), mock.patch.object(builder, "check_allowed", lambda: None),
                  mock.patch.object(builder, "run_claude", fake_claude), mock.patch.object(builder, "screenshot", fake_shot),
                  mock.patch.object(builder, "run_tests", lambda folder: set())):
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(Path(tmp.name) / "jarvis.db")
        self.b = builder.Builder(self.store, lambda text, asking: self.said.append((text, asking)),
                                 lambda *a: self.cards.append(a), lambda: self.restarts.append(1), work=Path(tmp.name) / "work")

    def build(self):
        self.b.start("make it red")
        for _ in range(600):
            if not self.b.busy:
                break
            time.sleep(0.05)
        self.assertEqual(len(self.cards), 1, self.said)
        return self.cards[0]

    def css(self):
        return (self.root / "ui" / "app.css").read_bytes()

    def test_preview_then_apply_then_undo(self):
        before = self.css()
        job, preview, images = self.build()
        self.assertEqual(self.css(), before)                                   # nothing changes before the yes
        self.assertFalse(self.seen["notes"])                                   # private notes are never copied
        self.assertIn("not committed yet", self.seen["css"])                   # but unsaved work is
        self.assertEqual([i["label"] for i in images], ["Before", "After"])
        self.assertEqual(preview["tests"], "Nothing new broke")
        self.assertTrue(self.said[-1][1])                                      # it asked, so the mic opens
        self.assertIn("Done", self.b.apply(job))
        self.assertIn(b"color: red", self.css())
        self.assertIn(b"not committed yet", self.css())
        self.assertTrue((self.root / "ui" / "snow.js").exists())
        self.assertIn("Undone", self.b.undo_last())
        self.assertEqual(self.css().replace(b"\r\n", b"\n"), before.replace(b"\r\n", b"\n"))
        self.assertFalse((self.root / "ui" / "snow.js").exists())
        self.assertEqual(len(self.restarts), 2)

    def test_discard_changes_nothing(self):
        before = self.css()
        job, _, _ = self.build()
        self.assertIn("threw it away", self.b.discard(job))
        self.assertEqual(self.css(), before)
        self.assertEqual(self.b.apply(job), "That change isn't waiting any more.")

    def test_apply_refuses_when_the_files_moved_on(self):
        job, _, _ = self.build()
        (self.root / "ui" / "app.css").write_bytes(b"something else\r\n")
        self.assertIn("no longer fits", self.b.apply(job))
        self.assertEqual(self.css(), b"something else\r\n")


class PreviewTests(unittest.TestCase):
    def test_the_preview_is_the_changed_page_with_made_up_data_and_no_internet(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            (Path(tmp) / "change.patch").write_bytes(b"diff --git a/ui/snow.js b/ui/snow.js\nnew file mode 100644\n"
                                                     b"--- /dev/null\n+++ b/ui/snow.js\n@@ -0,0 +1 @@\n+// snow\n")
            ui = preview.build(tmp)
            self.assertTrue((ui / "snow.js").exists())
            self.assertIn("window.jarvisApi", (ui / "demo-data.js").read_text(encoding="utf-8"))
            page = (ui / "index.html").read_text(encoding="utf-8")
            self.assertIn("default-src", page)
            self.assertLess(page.index("demo-data.js"), page.index("app.js\""))
        self.assertFalse((preview.ROOT / "ui" / "snow.js").exists())


class CardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.brain = Brain(Store(Path(tmp.name) / "j.db"), lambda *a, **k: None, lambda *a, **k: None, lambda: None)
        self.brain.builder = mock.Mock()
        self.brain.builder.apply.return_value = "Done."

    def card(self):
        self.brain._request_approval("builder_apply", {"job": 7}, preview={"change": "red"}, images=[])

    def test_jarvis_looks_at_the_preview_himself_when_asked_about_it(self):
        with mock.patch.object(self.brain, "check_preview", return_value="Looking.") as look:
            self.assertEqual(self.brain._quick("i cant see the santa in the preview"), "Looking.")
            self.brain._quick("open the preview")
        look.assert_called_once_with("i cant see the santa in the preview")

    def test_not_seeing_something_from_a_waiting_change_also_looks(self):
        job = self.brain.store.add_job("builder", "add santa", {"request": "add a flying santa", "summary": ""})
        self.brain.store.update_job(job, state="ready")
        self.assertTrue(self.brain._about_waiting_change("i cant see santa"))
        self.assertTrue(self.brain._about_waiting_change("where is the santa"))
        self.assertFalse(self.brain._about_waiting_change("i can't find my homework"))
        self.brain.store.update_job(job, state="discarded")
        self.assertFalse(self.brain._about_waiting_change("i cant see santa"))

    def test_app_messages_go_into_the_chat_so_they_can_be_answered(self):
        from jarvis.app import Api
        jarvis = mock.Mock(store=self.brain.store)
        api = Api(jarvis)
        self.assertTrue(api.note("The files have changed since this was built."))
        self.assertTrue(api.note("The files have changed since this was built."))   # not twice
        self.brain.store.add_message("user", "why?")
        with mock.patch.object(self.brain, "_private_cloud", return_value=False):
            history = [m["text"] for m in self.brain._history()]
        self.assertEqual(history.count("The files have changed since this was built."), 1)
        with mock.patch.object(self.brain, "_private_cloud", return_value=True):   # Private mode: not sent to a cloud AI
            self.assertEqual(self.brain._history(), [])
        jarvis.emit.assert_called_once()

    def test_saying_yes_applies(self):
        self.card()
        with mock.patch.dict(TOOLS["builder_apply"], fn=lambda job: self.brain.builder.apply(job)):
            self.assertEqual(self.brain._quick("yes"), "Done.")
        self.brain.builder.apply.assert_called_once_with(7)

    def test_saying_no_throws_it_away_but_stop_does_not(self):
        self.card()
        self.brain._quick("stop")
        self.brain.builder.discard.assert_not_called()
        self.assertEqual(self.brain._quick("no"), "Cancelled.")
        self.brain.builder.discard.assert_called_once_with(7)

    def test_the_ai_cannot_apply_a_change_itself(self):
        self.assertIn("error", self.brain._run_tool("builder_apply", {"job": 7}, []))


if __name__ == "__main__":
    unittest.main()
