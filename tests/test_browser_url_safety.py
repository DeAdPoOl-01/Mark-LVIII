"""Browser navigation accepts only ordinary web URLs."""

import tempfile
import stat
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from actions import browser_control


class BrowserUrlSafetyTests(unittest.TestCase):
    def test_normalizes_common_web_addresses(self):
        self.assertEqual(browser_control._normalize_url("example.com"), "https://example.com")
        self.assertEqual(browser_control._normalize_url("instagram"), "https://instagram.com")
        self.assertEqual(browser_control._normalize_url("https://example.com/path"),
                         "https://example.com/path")
        self.assertEqual(browser_control._normalize_url("localhost:3000"),
                         "https://localhost:3000")
        self.assertEqual(browser_control._normalize_url("[::1]:8000"),
                         "https://[::1]:8000")
        self.assertEqual(browser_control._normalize_url("about:blank"), "about:blank")

    def test_rejects_non_web_schemes(self):
        for url in (
            "file:///C:/Users/Public/secret.txt",
            "javascript://alert(1)",
            "ftp://example.com/file.txt",
            "chrome://settings",
            "data:text/html,hello",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    browser_control._normalize_url(url)

    def test_rejects_embedded_credentials_and_invalid_hosts(self):
        for url in (
            "https://user:password@example.com",
            "https:///missing-host",
            "https://example.com:99999",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    browser_control._normalize_url(url)

    def test_browser_tool_fails_closed_before_navigation(self):
        result = browser_control.browser_control({
            "action": "go_to",
            "url": "file:///C:/Windows/win.ini",
        })
        self.assertTrue(result.startswith("status=failed "), result)

    def test_private_and_local_network_addresses_are_classified(self):
        for url in (
            "http://127.0.0.1:8000",
            "https://192.168.1.1",
            "http://[::1]:3000",
            "http://printer.local",
            "http://service.internal",
        ):
            with self.subTest(url=url):
                self.assertTrue(browser_control._is_private_browser_url(url))
        self.assertFalse(browser_control._is_private_browser_url("https://example.com"))

    def test_navigation_to_private_network_requires_confirmation(self):
        with patch.object(
            browser_control.confirm, "request", return_value="pending"
        ) as gate:
            result = browser_control.browser_control({
                "action": "go_to",
                "url": "http://192.168.1.1",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("192.168.1.1", gate.call_args.kwargs["detail"])

    def test_windows_reparse_points_are_rejected(self):
        fake_metadata = SimpleNamespace(
            st_mode=stat.S_IFDIR,
            st_file_attributes=0x400,
        )
        with patch.object(Path, "lstat", return_value=fake_metadata):
            self.assertTrue(
                browser_control._is_filesystem_reparse_point(Path("C:/profile/link"))
            )

    def test_unreadable_screenshot_path_metadata_fails_closed(self):
        with patch.object(Path, "lstat", side_effect=OSError("access denied")):
            with self.assertRaises(PermissionError):
                browser_control._is_filesystem_reparse_point(Path("C:/profile/capture.png"))

    def test_browser_screenshot_paths_are_confined_and_unique(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            home = Path(tmp)
            with patch.object(Path, "home", return_value=home):
                relative = browser_control._safe_browser_screenshot_path("captures/test.png")
                default_a = browser_control._safe_browser_screenshot_path()
                default_b = browser_control._safe_browser_screenshot_path()
            self.assertEqual(relative, (home / "Desktop" / "captures" / "test.png").resolve())
            self.assertNotEqual(default_a, default_b)
            self.assertTrue(default_a.is_relative_to(home.resolve()))
            self.assertTrue(default_b.is_relative_to(home.resolve()))

    def test_browser_screenshot_path_rejects_outside_profile_and_symlinks(self):
        outside = Path(Path.home().anchor) / "jarvis-browser-shot.png"
        with self.assertRaises(PermissionError):
            browser_control._safe_browser_screenshot_path(str(outside))
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = Path(tmp)
            victim = root / "victim.png"
            victim.write_bytes(b"keep")
            link = root / "link.png"
            try:
                link.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            with self.assertRaises(PermissionError):
                browser_control._safe_browser_screenshot_path(str(link))

    def test_existing_browser_screenshot_requires_overwrite_confirmation(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            home = Path(tmp)
            desktop = home / "Desktop"
            desktop.mkdir()
            target = desktop / "capture.png"
            target.write_bytes(b"existing")
            session = SimpleNamespace(
                run=lambda operation: operation,
                screenshot=lambda path, overwrite=False: "saved",
            )
            with (
                patch.object(Path, "home", return_value=home),
                patch.object(browser_control._registry, "get", return_value=session),
                patch.object(browser_control._registry, "pop_native_url", return_value=None),
                patch.object(session, "screenshot", return_value="saved") as save,
                patch.object(browser_control.confirm, "request", return_value="pending") as gate,
            ):
                result = browser_control.browser_control({
                    "action": "screenshot",
                    "path": str(target),
                })
                self.assertEqual(result, "pending")
                gate.assert_called_once()
                save.assert_not_called()
                self.assertEqual(gate.call_args.kwargs["run"](), "saved")
                save.assert_called_once_with(str(target), overwrite=True)

    def test_browser_press_gates_submit_paste_and_destructive_shortcuts(self):
        for key in ("Enter", "Control+W", "Control+Shift+Delete", "Control+V", "Alt+F4", "Control+R", "Alt+Left", "F5"):
            with self.subTest(key=key):
                self.assertTrue(browser_control._needs_browser_key_confirmation(key))
        self.assertFalse(browser_control._needs_browser_key_confirmation("Tab"))

    def test_browser_close_tab_requires_confirmation(self):
        session = SimpleNamespace(
            run=lambda operation: operation,
            close_tab=lambda: "closed",
        )
        with (
            patch.object(browser_control._registry, "get", return_value=session),
            patch.object(browser_control._registry, "pop_native_url", return_value=None),
            patch.object(browser_control.confirm, "request", return_value="pending") as gate,
        ):
            result = browser_control.browser_control({"action": "close_tab"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("unsaved form data", gate.call_args.kwargs["detail"])

    def test_risky_browser_intent_detection_supports_russian_and_uzbek(self):
        self.assertTrue(browser_control._needs_browser_confirmation("Оплатить заказ"))
        self.assertTrue(browser_control._needs_browser_confirmation("To'lovni tasdiqlash"))

    def test_generic_browser_targets_are_ambiguous(self):
        self.assertTrue(browser_control._needs_browser_confirmation("button"))
        self.assertTrue(browser_control._needs_browser_confirmation("Кнопка"))
        self.assertTrue(browser_control._needs_browser_confirmation("OK"))
        self.assertTrue(browser_control._needs_browser_confirmation("Да"))
        self.assertFalse(browser_control._needs_browser_confirmation("Settings"))
        self.assertTrue(browser_control._needs_browser_confirmation("Install application"))
        self.assertTrue(browser_control._needs_browser_confirmation("Save changes"))
        self.assertTrue(browser_control._needs_browser_confirmation("Установить приложение"))
        self.assertTrue(browser_control._needs_browser_confirmation("Upload file"))
        self.assertTrue(browser_control._needs_browser_confirmation("Share document"))

    def test_sensitive_browser_fields_are_classified(self):
        for target in ("password", "OTP code", "CVV", "tasdiqlash kodi"):
            with self.subTest(target=target):
                self.assertTrue(browser_control._is_sensitive_browser_target(target))
        self.assertFalse(browser_control._is_sensitive_browser_target("search box"))

    def test_sensitive_browser_typing_requires_confirmation_and_redacts_value(self):
        session = SimpleNamespace(
            run=lambda operation: operation,
            type_text=lambda *args: "typed",
        )
        with (
            patch.object(browser_control._registry, "get", return_value=session),
            patch.object(browser_control._registry, "pop_native_url", return_value=None),
            patch.object(browser_control.confirm, "request", return_value="pending") as gate,
        ):
            result = browser_control.browser_control({
                "action": "type",
                "selector": "input[name=password]",
                "text": "do-not-display-this",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertNotIn("do-not-display-this", gate.call_args.kwargs["detail"])

    def test_fill_form_requires_confirmation_before_any_field_is_touched(self):
        session = SimpleNamespace(
            run=lambda operation: operation,
            fill_form=lambda fields: "filled",
        )
        with (
            patch.object(browser_control._registry, "get", return_value=session),
            patch.object(browser_control._registry, "pop_native_url", return_value=None),
            patch.object(browser_control.confirm, "request", return_value="pending") as gate,
        ):
            result = browser_control.browser_control({
                "action": "fill_form",
                "fields": {
                    "input[name=email]": "user@example.com",
                    "input[name=password]": "sensitive-value",
                },
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        detail = gate.call_args.kwargs["detail"]
        self.assertIn("user@example.com", detail)
        self.assertIn("[redacted]", detail)
        self.assertNotIn("sensitive-value", detail)

    def test_selector_only_browser_click_requires_confirmation(self):
        session = SimpleNamespace(
            run=lambda operation: operation,
            click=lambda selector, text: "clicked",
        )
        with (
            patch.object(browser_control._registry, "get", return_value=session),
            patch.object(browser_control._registry, "pop_native_url", return_value=None),
            patch.object(browser_control.confirm, "request", return_value="pending") as gate,
        ):
            result = browser_control.browser_control({
                "action": "click",
                "selector": "button:nth-child(2)",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
