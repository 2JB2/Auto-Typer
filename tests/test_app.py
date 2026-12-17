import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

try:
    import tkinter as tk
    import tkinter.messagebox
except ImportError:
    tk = None


SCRIPT = Path(__file__).resolve().parents[1] / "Auto Typer.py"


@unittest.skipIf(tk is None, "Tkinter is unavailable")
class AppTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk needs a display: {error}")
        self.addCleanup(self.root.destroy)
        self.root.report_callback_exception = Mock()
        self.addCleanup(self.root.report_callback_exception.assert_not_called)

        # V2 reads and saves settings in the working directory.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(directory.name)
        self.dialogs = Mock()
        self.keys = Mock()
        modules = patch.dict("sys.modules", pyautogui=self.keys)
        modules.start()
        self.addCleanup(modules.stop)
        with patch("tkinter.messagebox", self.dialogs):
            self.App = runpy.run_path(str(SCRIPT))["AutoTyperApp"]

    def test_startup_restores_settings_without_rewriting_them(self):
        config = Path("autotyper_config.json")
        saved = json.dumps({
            "dark_mode": True, "delay": 0.42, "hotkey": "f5",
            "shortcuts": {"save": "<Control-j>"}
        })
        config.write_text(saved, encoding="utf-8")
        app = self.App(self.root)
        self.assertEqual(config.read_text(encoding="utf-8"), saved)
        self.assertTrue(app.dark_mode)
        self.assertEqual(app.delay_var.get(), 0.42)
        self.assertEqual(app.hotkey_entry.get(), "f5")
        self.assertTrue(self.root.bind("<Control-j>"))
        self.assertFalse(self.root.bind("<Control-s>"))

    def test_reopening_preview_cancels_pending_typing(self):
        app = self.App(self.root)
        app.delay_var.set(0.1)
        app.editor.insert("1.0", "old preview")
        app.preview_typing()
        self.root.update()
        app.close_preview()

        text = "  a  b\n\n\tc  \n"
        app.delay_var.set(0)
        app.clear_editor()
        app.editor.insert("1.0", text)
        app.preview_typing()
        # Let the previous preview's pending delay expire.
        self.root.after(400, self.root.quit)
        self.root.mainloop()
        self.assertEqual(app.preview_console.get("1.0", "end-1c"), text)
        app.close_preview()

    def test_save_preserves_trailing_whitespace(self):
        app = self.App(self.root)
        text = "one\n  two \t\n\n"
        app.editor.insert("1.0", text)
        app.file_entry.insert(0, "sample.txt")
        app.save_file_content()
        self.assertEqual(Path("sample.txt").read_text(encoding="utf-8"), text)

    def test_invalid_shortcut_keeps_previous_bindings(self):
        app = self.App(self.root)
        original = self.root.bind("<Control-s>")
        entry = app.shortcut_entries["open"]
        entry.delete(0, tk.END)
        entry.insert(0, "<Control-Key-s>")
        app.update_shortcuts()
        self.dialogs.showerror.assert_called_once()
        self.assertTrue(original)
        self.assertEqual(self.root.bind("<Control-s>"), original)
        self.assertEqual(entry.get(), "<Control-o>")

    def start_session(self, pressed=False):
        app = self.App(self.root)
        app.editor.insert("1.0", "Hello")
        remove = Mock()
        with patch.dict(self.App.start_typing.__globals__,
                        watch_stop_key=lambda key: (lambda: pressed, remove)):
            app.start_typing()
        self.addCleanup(app._finish_typing, closing=True)
        return app, remove

    def test_stop_key_during_countdown_does_not_type(self):
        app, remove = self.start_session(pressed=True)
        self.root.after(80, self.root.quit)
        self.root.mainloop()
        remove.assert_called_once()
        self.keys.press.assert_not_called()
        self.assertIsNone(app.progress_win)
        self.assertEqual(self.dialogs.showinfo.call_args[0][0], "Stopped")

    def test_closing_progress_cancels_the_session(self):
        app, remove = self.start_session()
        self.root.tk.call(app.progress_win.protocol("WM_DELETE_WINDOW"))
        self.assertIsNone(app._typing_after)
        self.assertIsNone(app.progress_win)
        remove.assert_called_once()
        self.keys.press.assert_not_called()

    def test_typing_error_restores_app_without_success_dialog(self):
        app, remove = self.start_session()
        app.next_key_at = 0
        self.keys.press.side_effect = RuntimeError("Input failed")
        with patch.object(self.root, "focus_displayof", return_value=None), self.assertLogs(level="ERROR"):
            self.root.after(80, self.root.quit)
            self.root.mainloop()
        self.dialogs.showerror.assert_called_once_with("Typing failed", "Input failed")
        self.dialogs.showinfo.assert_not_called()
        self.assertNotEqual(self.root.state(), "withdrawn")
        self.assertIsNone(app.progress_win)
        remove.assert_called_once()

    def test_unsupported_character_stops_before_sending_any_keys(self):
        app = self.App(self.root)
        app.editor.insert("1.0", "Hello, café")
        self.keys.isValidKey.side_effect = lambda key: key != "é"
        app.start_typing()
        self.dialogs.showerror.assert_called_once()
        self.dialogs.askokcancel.assert_not_called()
        self.keys.press.assert_not_called()
        self.assertIsNone(app.progress_win)

    def test_invalid_stop_key_keeps_editor_open(self):
        app = self.App(self.root)
        app.editor.insert("1.0", "Hello")
        with patch.dict(self.App.start_typing.__globals__,
                        watch_stop_key=Mock(side_effect=ValueError("Unknown key"))):
            app.start_typing()
        self.dialogs.showerror.assert_called_once()
        self.assertNotEqual(self.root.state(), "withdrawn")
        self.assertIsNone(app.progress_win)
        self.keys.press.assert_not_called()
