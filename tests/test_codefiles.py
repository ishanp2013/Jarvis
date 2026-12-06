import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis import team
from jarvis.brain import TOOLS
from jarvis.tools import codefiles


class CodeFilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        p = mock.patch.object(codefiles.system, "_known_folder", return_value=self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_saves_an_html_game(self):
        r = codefiles.write("Racing Game", "index.html", "<html><body>vroom</body></html>")
        self.assertEqual(Path(r["saved"]), self.tmp / "Jarvis Projects" / "Racing Game" / "index.html")
        self.assertIn("vroom", Path(r["saved"]).read_text(encoding="utf-8"))
        self.assertIn("double-click", r["note"])

    def test_never_overwrites(self):
        a = codefiles.write("Game", "index.html", "one")
        b = codefiles.write("Game", "index.html", "two")
        self.assertNotEqual(a["saved"], b["saved"])
        self.assertEqual(Path(a["saved"]).read_text(), "one")
        self.assertTrue(b["saved"].endswith("index (2).html"))

    def test_only_plain_file_types_and_names(self):
        for bad in ("run.exe", "setup.bat", "x.ps1", "noext", "evil.dll"):
            self.assertIn("error", codefiles.write("p", bad, "x"), bad)
        r = codefiles.write("p", "..\\..\\Windows\\sneaky.html", "x")   # a path in the file name is cut down to the plain name
        self.assertEqual(Path(r["saved"]).parent, self.tmp / "Jarvis Projects" / "p")
        r = codefiles.write("..\\..\\escape", "a.txt", "x")              # a path in the project name is cleaned too
        self.assertTrue(Path(r["saved"]).resolve().is_relative_to((self.tmp / "Jarvis Projects").resolve()))

    def test_empty_and_huge_are_refused(self):
        self.assertIn("error", codefiles.write("p", "a.html", "   "))
        self.assertIn("error", codefiles.write("p", "a.html", "x" * 500_000))

    def test_forge_owns_the_tool(self):
        self.assertEqual(team.owner_of("write_code_file"), "forge")
        self.assertIn("write_code_file", TOOLS)
        self.assertIn("write_code_file", team.tools_of("forge"))


if __name__ == "__main__":
    unittest.main()
