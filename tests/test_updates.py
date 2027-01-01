"""Updating from the repository, tried on throwaway repositories."""
import io
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from jarvis import updates


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=str(cwd), check=True, capture_output=True)


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.there, self.here = Path(tmp.name) / "there", Path(tmp.name) / "here"
        self.there.mkdir()
        git("init", "-q", cwd=self.there)
        self.commit("first", "1")
        git("clone", "-q", str(self.there), str(self.here), cwd=tmp.name)

    def commit(self, title, text):
        (self.there / "a.txt").write_text(text)
        git("add", "-A", cwd=self.there)
        git("commit", "-qm", title, cwd=self.there)

    def read(self):
        return (self.here / "a.txt").read_text()

    def test_found_then_installed(self):
        self.assertEqual(updates.check(self.here), (0, []))
        self.commit("second", "2")
        self.assertEqual(updates.check(self.here), (1, ["second"]))
        self.assertEqual(self.read(), "1")                          # looking installs nothing
        self.assertTrue(updates.apply(self.here, starts=lambda r: True)[0])
        self.assertEqual(self.read(), "2")

    def test_your_own_changes_are_left_alone(self):
        self.commit("second", "2")
        updates.check(self.here)
        (self.here / "a.txt").write_text("mine")
        self.assertFalse(updates.apply(self.here, starts=lambda r: True)[0])
        self.assertEqual(self.read(), "mine")

    def test_a_version_that_will_not_start_is_taken_out(self):
        self.commit("second", "2")
        updates.check(self.here)
        self.assertFalse(updates.apply(self.here, starts=lambda r: False)[0])
        self.assertEqual(self.read(), "1")

    def test_a_downloaded_zip(self):
        old, new = "a" * 40, "b" * 40

        def zipped(files):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for name, text in files.items():
                    z.writestr("Jarvis-x/" + name, text)
            return buf.getvalue()

        versions = {old: {"jarvis/VERSION": old, "a.txt": "1", "gone.txt": "x"},
                    new: {"jarvis/VERSION": new, "a.txt": "2", "sub/b.txt": "3", "../out.txt": "no"}}

        def get(url):
            if "compare" in url:
                return json.dumps({"ahead_by": 1, "commits": [{"sha": new, "commit": {"message": "second\nmore"}}]}).encode()
            return zipped(versions[url.rsplit("/", 1)[1][:-4]])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "app"
            for name, text in versions[old].items():
                updates._write(root, name, text.encode())
            self.assertEqual(updates.check(root, get=get), (1, ["second"]))
            (root / "a.txt").write_text("mine")
            self.assertFalse(updates.apply(root, starts=lambda r: True, get=get)[0])
            self.assertEqual((root / "a.txt").read_text(), "mine")
            (root / "a.txt").write_text("1")
            self.assertFalse(updates.apply(root, starts=lambda r: False, get=get)[0])
            self.assertEqual(sorted(p.name for p in root.rglob("*.txt")), ["a.txt", "gone.txt"])
            self.assertTrue(updates.apply(root, starts=lambda r: True, get=get)[0])
            self.assertEqual(sorted(p.name for p in root.rglob("*.txt")), ["a.txt", "b.txt"])
            self.assertFalse((Path(tmp) / "out.txt").exists())

    def test_not_a_repository(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertIsNone(updates.check(plain))
