"""Browser navigation accepts only ordinary web URLs."""

import unittest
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
