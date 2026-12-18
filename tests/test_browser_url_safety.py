"""Browser navigation accepts only ordinary web URLs."""

import unittest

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

    def test_risky_browser_intent_detection_supports_russian_and_uzbek(self):
        self.assertTrue(browser_control._needs_browser_confirmation("Оплатить заказ"))
        self.assertTrue(browser_control._needs_browser_confirmation("To'lovni tasdiqlash"))


if __name__ == "__main__":
    unittest.main()
