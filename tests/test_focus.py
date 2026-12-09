import time
import unittest
from unittest import mock

from jarvis import focus
from jarvis.config import settings


class MatchingTests(unittest.TestCase):
    def test_host_of(self):
        for text, host in (("https://www.youtube.com/watch?v=abc", "youtube.com"), ("youtube.com/watch?v=1", "youtube.com"),
                           ("veck.io", "veck.io"), ("http://m.youtube.com", "m.youtube.com"), ("https://user:pw@veck.io:8080/x", "veck.io"),
                           ("127.0.0.1:8765/focus-blocked.html", "127.0.0.1"), ("localhost:3000", "localhost")):
            self.assertEqual(focus.host_of(text), host, text)
        for text in ("", "chrome://newtab", "how to boil an egg", "youtube", "about:blank", "file:///C:/x.html", "edge://settings", "devtools://x"):
            self.assertEqual(focus.host_of(text), "", text)

    def test_domain_of_pasted_urls(self):
        self.assertEqual(focus.domain_of("https://www.veck.io/play?x=1"), "veck.io")
        self.assertEqual(focus.domain_of("YouTube.com"), "youtube.com")
        self.assertEqual(focus.domain_of("www.instagram.com/"), "instagram.com")

    def test_site_matching_includes_subdomains_but_not_lookalikes(self):
        self.assertTrue(focus.site_matches("youtube.com", "youtube.com"))
        self.assertTrue(focus.site_matches("m.youtube.com", "youtube.com"))
        self.assertFalse(focus.site_matches("notyoutube.com", "youtube.com"))
        self.assertFalse(focus.site_matches("youtube.com.evil.io", "youtube.com"))

    def test_app_matching(self):
        self.assertTrue(focus.app_matches("capcut", "CapCut"))
        self.assertTrue(focus.app_matches("capcutapp", "capcut"))
        self.assertTrue(focus.app_matches("instagram", "Instagram.exe"))
        self.assertFalse(focus.app_matches("notepad", "capcut"))
        self.assertFalse(focus.app_matches("chrome", ""))

    def test_clean_list(self):
        self.assertEqual(focus.clean_list("A\nb, C;a"), ["a", "b", "c"])
        self.assertEqual(focus.clean_list(["X ", "", "x"]), ["x"])
        self.assertEqual(focus.clean_list(None), [])


class SecretsTests(unittest.TestCase):
    def test_passkey(self):
        h = focus.hash_passkey("correct horse")
        self.assertTrue(focus.check_passkey("correct horse", h))
        self.assertFalse(focus.check_passkey("wrong", h))
        self.assertFalse(focus.check_passkey("x", ""))
        self.assertNotIn("correct horse", h)

    def test_puzzle_is_long_and_checked_loosely_on_dashes_and_case(self):
        p = focus.make_puzzle()
        self.assertEqual(len(p.replace("-", "")), 64)
        self.assertTrue(focus.same_code(p.lower().replace("-", " "), p))
        self.assertFalse(focus.same_code(p[:-1] + ("A" if p[-1] != "A" else "B"), p))
        self.assertFalse(focus.same_code("", p))
        self.assertNotEqual(p, focus.make_puzzle())


def make_focus(**over):
    """A Focus engine with the Windows parts switched off."""
    values = {"focus_mode": "block", "focus_block_apps": ["Instagram", "CapCut"], "focus_block_sites": ["veck.io", "youtube.com"],
              "focus_allow_apps": ["Word"], "focus_allow_sites": ["classroom.google.com"], "focus_strict": True, "focus_passkey": "",
              "focus_session": {}, "focus_pause_notifications": False, "focus_minutes": 45}
    values.update(over)
    patch = mock.patch.dict(settings._data, values)
    patch.start()
    for name in ("update",):
        p = mock.patch.object(settings, name)
        p.start()
    with mock.patch.object(focus.threading, "Thread"):
        f = focus.Focus(judge=None)
    return f, patch


class EngineTests(unittest.TestCase):
    def tearDown(self):
        mock.patch.stopall()

    def test_block_mode(self):
        f, _ = make_focus()
        f.start(30)
        self.assertTrue(f.app_blocked("instagram"))
        self.assertTrue(f.app_blocked("capcut"))
        self.assertFalse(f.app_blocked("notepad"))
        self.assertFalse(f.app_blocked("chrome"))                   # browsers are judged by website, never closed
        self.assertTrue(f.site_blocked("www.youtube.com") or f.site_blocked("youtube.com"))
        self.assertTrue(f.site_blocked("m.youtube.com"))
        self.assertTrue(f.site_blocked("veck.io"))
        self.assertTrue(f.site_blocked("www.instagram.com"))         # "Instagram" in the app list also covers the website
        self.assertFalse(f.site_blocked("wikipedia.org"))
        self.assertFalse(f.site_blocked("127.0.0.1"))               # Jarvis's own block page is always reachable

    def test_a_website_installed_as_an_app_is_closed(self):
        f, _ = make_focus()
        f.start(30)
        self.assertTrue(f.pwa_blocked("msedge", "Instagram"))
        self.assertFalse(f.pwa_blocked("msedge", "Instagram - Microsoft Edge"))   # a normal tab is judged by its address instead
        self.assertFalse(f.pwa_blocked("msedge", "Wikipedia"))
        self.assertFalse(f.pwa_blocked("notepad", "Instagram"))

    def test_strict_mode_can_be_ended_with_a_real_reason(self):
        f, _ = make_focus()
        f.start(30)
        self.assertFalse(f.request_end("stop")["ok"])                       # too short: asks for the reason, never reaches the AI
        f.judge = lambda s, p: '{"approve": false, "reply": "Not a reason."}'
        self.assertFalse(f.request_end("i am bored and want to play games")["ok"])
        self.assertTrue(f.active if hasattr(f, "active") else f.session)
        self.assertFalse(f.request_end("i am bored and want to play games")["ok"])   # cooling down
        f.denied_until.clear()
        f.judge = lambda s, p: '{"approve": true, "reply": "Nice work."}'
        self.assertTrue(f.request_end("i finished my chemistry assignment")["ok"])
        self.assertIsNone(f.session)

    def test_app_notifications_are_paused_and_put_back(self):
        import winreg
        root = r"Software\JarvisTestNotifications"
        for name, val in (("a.chrome", 1), ("b.discord", None), ("c.already.off", 0)):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root + "\\" + name) as k:
                if val is not None:
                    winreg.SetValueEx(k, "Enabled", 0, winreg.REG_DWORD, val)

        def enabled(name):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, root + "\\" + name) as k:
                try:
                    return winreg.QueryValueEx(k, "Enabled")[0]
                except OSError:
                    return None
        try:
            f, _ = make_focus(focus_app_toasts_off=[])
            mock.patch.object(settings, "update", side_effect=lambda d: settings._data.update(d)).start()     # let it remember what it switched off
            with mock.patch.object(focus, "APP_TOAST_KEY", root):
                self.assertEqual(focus.pause_app_toasts(), 2)
                self.assertEqual((enabled("a.chrome"), enabled("b.discord"), enabled("c.already.off")), (0, 0, 0))
                self.assertEqual(focus.pause_app_toasts(), 0)                       # nothing new
                focus.resume_app_toasts()
                self.assertEqual((enabled("a.chrome"), enabled("b.discord")), (1, 1))
                self.assertEqual(enabled("c.already.off"), 0)                       # it was off before: left alone
        finally:
            for name in ("a.chrome", "b.discord", "c.already.off"):
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, root + "\\" + name)
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, root)

    def test_allow_only_mode(self):
        f, _ = make_focus(focus_mode="allow")
        f.start(30, mode="allow")
        self.assertFalse(f.app_blocked("word"))
        self.assertTrue(f.app_blocked("spotify"))
        self.assertFalse(f.app_blocked("explorer"))                 # the system is never closed
        self.assertFalse(f.app_blocked("pythonw"))                  # nor Jarvis
        self.assertFalse(f.site_blocked("classroom.google.com"))
        self.assertTrue(f.site_blocked("instagram.com"))
        self.assertTrue(f.site_blocked("wikipedia.org"))

    def test_strict_end_needs_passkey_or_puzzle(self):
        f, _ = make_focus(focus_passkey=focus.hash_passkey("open sesame"))
        f.start(30)
        self.assertFalse(f.end("nope")["ok"])
        self.assertFalse(f.end("")["ok"])
        self.assertTrue(f.active)
        puzzle = f.new_puzzle()
        self.assertTrue(f.end(puzzle)["ok"])
        self.assertFalse(f.active)

    def test_passkey_ends_it(self):
        f, _ = make_focus(focus_passkey=focus.hash_passkey("open sesame"))
        f.start(30)
        self.assertTrue(f.end("open sesame")["ok"])
        self.assertFalse(f.active)

    def test_not_strict_ends_at_once(self):
        f, _ = make_focus(focus_strict=False)
        f.start(30, strict=False)
        self.assertTrue(f.end()["ok"])

    def test_requests_are_judged(self):
        f, _ = make_focus()
        f.start(30)
        f.judge = lambda system, prompt: '{"approve": true, "minutes": 7, "reply": "Fine."}'
        r = f.request_access("youtube.com", "I must watch my biology lecture on photosynthesis for homework")
        self.assertTrue(r["ok"])
        self.assertEqual(r["minutes"], 7)
        self.assertFalse(f.site_blocked("youtube.com"))             # the exception holds ...
        self.assertTrue(f.site_blocked("veck.io"))                  # ... only for what was asked

    def test_lazy_reasons_and_denials(self):
        f, _ = make_focus()
        f.start(30)
        f.judge = lambda s, p: '{"approve": true, "minutes": 5}'
        self.assertFalse(f.request_access("instagram", "just because")["ok"])      # too vague: never reaches the AI
        f.judge = lambda s, p: '{"approve": false, "reply": "That is leisure."}'
        self.assertFalse(f.request_access("instagram", "I am bored and want to scroll for a bit")["ok"])
        r = f.request_access("instagram", "I am bored and want to scroll for a bit")
        self.assertIn("seconds", r["reply"])                                       # and a cooldown before asking again
        self.assertTrue(f.app_blocked("instagram"))

    def test_exception_limit(self):
        f, _ = make_focus()
        f.start(30)
        f.judge = lambda s, p: '{"approve": true, "minutes": 5}'
        for site in ("youtube.com", "veck.io", "instagram.com"):
            f.blocked_dummy = None
            f.request_access(site, "Need this specific tutorial for my chemistry assignment")
        self.assertFalse(f.request_access("capcut", "Need to edit my science project video for school")["ok"])

    def test_no_ai_means_no_exceptions(self):
        f, _ = make_focus()
        f.start(30)
        self.assertFalse(f.request_access("youtube.com", "I need a real tutorial for my maths homework")["ok"])

    def test_time_runs_out(self):
        f, _ = make_focus()
        f.start(1)
        f.session["ends_at"] = time.time() - 1
        with mock.patch.object(focus, "_dpi_aware"):
            f.enforce_once()
        self.assertFalse(f.active)


if __name__ == "__main__":
    unittest.main()
