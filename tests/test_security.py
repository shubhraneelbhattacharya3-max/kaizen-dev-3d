"""Mocked tests. They do NOT prove anything works on real Windows."""
import pathlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import apps
import control
import kaizen
import panel
import repair
import screen
import security
import upgrade

TERMINAL = (1, "C:\\Users\\me", "windowsterminal.exe")
NOTEPAD = (2, "notes - Notepad", "notepad.exe")


def use_temp_folder(test):
    folder = pathlib.Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, folder, True)
    for target in (patch.object(security, "FOLDER", folder),
                   patch.object(kaizen.brain, "FOLDER", folder)):
        target.start()
        test.addCleanup(target.stop)
    return folder


class Typing(unittest.TestCase):
    def setUp(self):
        self.folder = use_temp_folder(self)
        self.done, self.asked = [], []
        for target in (
                patch.object(control, "type_text", lambda t: self.done.append(t)),
                patch.object(control, "press", lambda *k: self.done.append(k)),
                patch.object(control.time, "sleep", lambda s: None)):
            target.start()
            self.addCleanup(target.stop)

    def run_step(self, do, value, window, answer):
        with patch.object(security, "front_window", lambda: window):
            return control.run({"do": do, "value": value},
                               lambda q: self.asked.append(q) or answer)

    def test_terminal_is_never_typed_into(self):
        for do, value in (("type", "del x"), ("key", "enter")):
            self.assertIn("don't type", self.run_step(do, value, TERMINAL, True))
        self.assertEqual((self.done, self.asked), ([], []))

    def test_unknown_program_and_run_box_are_refused(self):
        for window in ((3, "x", ""), (4, "Run", "explorer.exe")):
            self.run_step("type", "cmd", window, True)
        self.assertEqual(self.done, [])

    def test_typing_needs_confirmation(self):
        self.assertEqual(self.run_step("type", "hi", NOTEPAD, False), "Cancelled.")
        self.assertEqual(self.done, [])
        self.run_step("type", "hi", NOTEPAD, True)
        self.assertEqual(self.done, ["hi"])

    def test_window_change_after_confirming_cancels(self):
        windows = iter([NOTEPAD, TERMINAL])
        with patch.object(security, "front_window", lambda: next(windows)):
            control.run({"do": "key", "value": "enter"}, lambda q: True)
        self.assertEqual(self.done, [])

    def test_audit_log_leaves_out_typed_words(self):
        self.run_step("type", "secret words", NOTEPAD, True)
        log = (self.folder / "audit.log").read_text()
        self.assertIn("type done", log)
        self.assertNotIn("secret", log)

    def test_unknown_action_is_reported(self):
        self.assertIsNotNone(self.run_step("format_disk", "c", NOTEPAD, True))

    def test_whatsapp_needs_confirmation(self):
        with patch.object(control, "whatsapp_chat") as chat:
            self.run_step("whatsapp_chat", "soma", NOTEPAD, False)
            chat.assert_not_called()

    def test_empty_app_name_opens_nothing(self):
        self.assertFalse(control.open_app("  "))


class Confirming(unittest.TestCase):
    def answer(self, spoken=None, typed=None):
        def listen(**kwargs):
            if typed:
                kaizen.panel.typed.put(typed)
                return None
            return b"x" if spoken else None
        with patch.object(kaizen, "listen", listen), \
                patch.object(kaizen, "say", lambda t: None), \
                patch.object(kaizen, "update", lambda *a, **k: None), \
                patch.object(kaizen, "transcribe", lambda m, p: spoken):
            return kaizen.confirm("Do it?")

    def test_only_clear_answers_count(self):
        self.assertTrue(self.answer(spoken="confirm"))
        self.assertTrue(self.answer(typed="yes"))
        for words in ("yes", "yes of course he said", "do not confirm", None):
            self.assertFalse(self.answer(spoken=words), words)

    def test_old_typed_yes_cannot_approve(self):
        kaizen.panel.typed.put("yes")
        self.assertFalse(self.answer())


class Sleeping(unittest.TestCase):
    def test_quiet_window_expires(self):
        with patch.object(kaizen, "update", lambda *a, **k: None):
            with patch.object(kaizen.time, "time", lambda: 1000):
                kaizen.stay_awake()
            self.assertEqual(kaizen.awake_until, 1000 + security.AWAKE_SECONDS)
            kaizen.go_quiet()
        self.assertEqual(kaizen.awake_until, 0)


class Dashboard(unittest.TestCase):
    def setUp(self):
        for target in (patch.object(kaizen, "update", lambda *a, **k: None),
                       patch.dict(kaizen.hud_state, {"muted": False,
                                                     "task": None})):
            target.start()
            self.addCleanup(target.stop)

    def test_mic_button(self):
        self.assertTrue(kaizen.set_mic("mic off"))
        self.assertTrue(kaizen.hud_state["muted"])
        self.assertFalse(kaizen.set_mic("open notepad"))

    def test_task_progress(self):
        steps = [{"do": "open_app", "value": "a"}, {"do": "folder", "value": "b"}]
        kaizen.show_task(steps, 1, failed=True)
        self.assertEqual([r["status"] for r in kaizen.hud_state["task"]["steps"]],
                         ["done", "failed"])

    def test_missing_gpu_is_unavailable_not_invented(self):
        with patch.object(kaizen.panel, "run", side_effect=OSError):
            self.assertEqual(kaizen.panel.read_gpu(), {})

    def test_gpu_reading(self):
        with patch.object(kaizen.panel, "run", lambda c: "12, 51, 1024, 8188\n"):
            self.assertEqual(kaizen.panel.read_gpu()["gputemp"], 51)


class SelfEditing(unittest.TestCase):
    def test_off_and_model_never_called(self):
        with patch.object(repair.brain, "gemini") as model:
            for reply in (repair.fix("x", None), repair.undo(),
                          upgrade.upgrade("x", None, None)):
                self.assertEqual(reply, repair.OFF)
            model.assert_not_called()


class Secrets(unittest.TestCase):
    def test_key_file_is_not_read(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}), \
                patch("win32cred.CredRead", side_effect=OSError):
            with self.assertRaisesRegex(RuntimeError, "set_key"):
                security.api_key()

    def test_redaction(self):
        text = security.redact("AIzaSyA1234567890abcdef token=abc123")
        self.assertNotIn("1234567890", text)
        self.assertNotIn("abc123", text)


class Routing(unittest.TestCase):
    def setUp(self):
        self.folder = use_temp_folder(self)
        self.calls = []
        for name in ("say", "update", "show_hud", "hide_hud", "web_answer",
                     "scan_item", "analyse", "think"):
            target = patch.object(
                kaizen, name, lambda *a, _n=name, **k: self.calls.append(_n))
            target.start()
            self.addCleanup(target.stop)
        target = patch.object(kaizen, "hud_process", object())
        target.start()
        self.addCleanup(target.stop)

    def route(self, text):
        self.calls.clear()
        kaizen.extra(text)
        return [c for c in self.calls if c not in ("update", "say")]

    def test_remember_always_saves(self):
        for text in ("remember this my mom's birthday is in may",
                     "remember to scan my notes",
                     "remember my research on market trends"):
            self.assertEqual(self.route(text), [])
        notes = (self.folder / "memory.txt").read_text()
        self.assertEqual(len(notes.splitlines()), 3)

    def test_family_greeting_only_when_introducing(self):
        with patch.object(kaizen.brain, "language", "english"):
            self.assertFalse(kaizen.family("what is this my mom asked about"))
            self.assertTrue(kaizen.family("meet my parents"))
            self.assertTrue(kaizen.family("this is my dad"))

    def test_scan_and_ask_claude(self):
        self.assertEqual(self.route("scan this"), ["scan_item"])
        with patch.object(kaizen.webbrowser, "open") as browser:
            self.assertEqual(self.route("ask claude about the latest ai news"),
                             ["hide_hud"])
            browser.assert_called_once()

    def test_notes_stay_home_unless_relevant(self):
        (self.folder / "memory.txt").write_text("private note")
        self.assertEqual(kaizen.brain.relevant_notes("tell me about mars"), "")
        self.assertIn("private", kaizen.brain.relevant_notes("what's in my notes"))

    def test_open_report_not_in_ask_list(self):
        self.assertNotIn("open report", kaizen.ASK)

    def test_open_link_checks_url_scheme(self):
        bad_scan = {"prices": [{"url": "file:///C:/Windows/System32/cmd.exe"}]}
        good_scan = {"prices": [{"url": "https://example.com/item"}]}
        with patch.object(kaizen.webbrowser, "open") as browser:
            with patch.object(kaizen, "last_scan", bad_scan):
                self.assertFalse(kaizen.extra("open link 1"))
                browser.assert_not_called()
            with patch.object(kaizen, "last_scan", good_scan):
                self.assertTrue(kaizen.extra("open link 1"))
                browser.assert_called_once_with("https://example.com/item")


class Hardening(unittest.TestCase):
    def setUp(self):
        self.folder = use_temp_folder(self)

    def test_bearer_and_common_tokens_are_redacted(self):
        cases = [
            ("Authorization: Bearer MY_SUPER_SECRET_TOKEN", "MY_SUPER_SECRET_TOKEN"),
            ("Bearer STANDALONE_SECRET_999", "STANDALONE_SECRET_999"),
            ("key=sk-1234567890abcdefghijklmnop", "1234567890abcdefghijklmnop"),
            ("ghp_1234567890abcdefghij1234", "1234567890abcdefghij1234"),
        ]
        for raw, secret in cases:
            self.assertNotIn(secret, security.redact(raw), raw)

    def test_expanded_terminal_blocklist(self):
        for exe in ("wt.exe", "git-bash.exe", "cscript.exe", "wscript.exe",
                    "mshta.exe", "rundll32.exe", "node.exe", "ssh.exe",
                    "alacritty.exe", "conemu64.exe", "sh.exe"):
            self.assertFalse(security.may_type((10, "App", exe)), exe)

    def test_whatsapp_chat_rechecks_hwnd_and_may_type_before_enter(self):
        actions = []
        whatsapp = (10, "WhatsApp", "whatsapp.root.exe")
        spoofed = (99, "WhatsApp - Terminal", "windowsterminal.exe")
        windows = iter([whatsapp, spoofed])
        with patch.object(control, "open_app", lambda n: True), \
                patch.object(control, "front_title", lambda: "WhatsApp"), \
                patch.object(control.time, "sleep", lambda s: None), \
                patch.object(control, "press", lambda *k: actions.append(k)), \
                patch.object(control, "type_text", lambda t: actions.append(t)), \
                patch.object(security, "front_window", lambda: next(windows)):
            reply = control.whatsapp_chat("soma")
        self.assertIn("lost focus", reply.lower())
        self.assertNotIn((0x0D,), actions)
        audit_text = (self.folder / "audit.log").read_text()
        self.assertIn("whatsapp_chat cancelled: window changed", audit_text)

    def test_weather_action_is_audited(self):
        with patch.object(control, "weather_in", lambda city: "25 degrees"):
            self.assertEqual(control.run({"do": "weather", "value": "Kolkata"},
                                         lambda q: False), "25 degrees")
        self.assertIn("weather requested", (self.folder / "audit.log").read_text())

    def test_screen_click_audits_outcomes_without_labels(self):
        fake_img = screen.ImageGrab.grab.return_value.convert.return_value
        fake_img.size = (1000, 1000)
        with patch.object(screen.brain, "gemini", return_value='{"point": null}'):
            screen.click("secret button", lambda q: True)
        with patch.object(screen.brain, "gemini",
                          return_value='{"point": [100, 200], "label": "Delete secret", "risky": true}'):
            screen.click("delete secret", lambda q: False)
        with patch.object(screen.brain, "gemini",
                          return_value='{"point": [100, 200], "label": "Play song", "risky": false}'):
            screen.click("play song", lambda q: False)
        audit_text = (self.folder / "audit.log").read_text()
        self.assertIn("click not found", audit_text)
        self.assertIn("click not confirmed", audit_text)
        self.assertIn("click done", audit_text)
        self.assertNotIn("secret", audit_text)

    def test_panel_post_rejects_bad_content_length(self):
        import io
        for header in ("abc", "-5"):
            sent = []
            handler = object.__new__(panel.Handler)
            handler.headers = {"Content-Length": header}
            handler.rfile = io.BytesIO(b"")
            handler.send_response = lambda code: sent.append(code)
            handler.end_headers = lambda: None
            panel.Handler.do_POST(handler)
            self.assertEqual(sent, [400], header)

    def test_apps_start_menu_handles_single_dict_and_errors(self):
        import subprocess
        from types import SimpleNamespace
        with patch.object(apps.subprocess, "run", return_value=SimpleNamespace(
                stdout='{"Name": "Notepad", "AppID": "Microsoft.Notepad"}')):
            self.assertEqual(apps.start_menu(), {"notepad": "Microsoft.Notepad"})
        with patch.object(apps.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired("powershell", 10)):
            self.assertEqual(apps.start_menu(), {})
        with patch.object(apps.subprocess, "run", return_value=SimpleNamespace(
                stdout="{bad json")):
            self.assertEqual(apps.start_menu(), {})


if __name__ == "__main__":
    unittest.main()
