"""Regression tests for repository ignore rules."""

import subprocess
import unittest


class GitignoreTests(unittest.TestCase):
    def is_ignored(self, path):
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "-q", path],
            check=False,
        )
        return result.returncode == 0

    def test_sensitive_runtime_files_are_ignored(self):
        paths = (
            "config/api_keys.json",
            "config/certs/dashboard.key",
            "config/whatsapp_web/session.json",
            "config/token-google.json",
            "config/client_secret-google.json",
            "memory/long_term.json",
            "memory/user.db",
            ".env",
            ".env.production",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue(self.is_ignored(path), f"{path} is not ignored")

    def test_private_keys_and_credential_stores_are_ignored(self):
        paths = (
            "config/certs/jarvis.key",
            "config/certs/jarvis.crt",
            "user/.ssh/id_ed25519",
            "user/.aws/credentials",
            "user/.config/gcloud/application_default_credentials.json",
            "user/.config/gh/hosts.yml",
            "user/.npmrc",
            "user/.netrc",
            "user/.pypirc",
            "user/Chrome/Profile/Cookies",
            "user/Chrome/Profile/Login Data",
            "user/Firefox/Profile/logins.json",
            "terraform.tfstate",
            "local.env",
            ".envrc",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue(self.is_ignored(path), f"{path} is not ignored")

    def test_safe_templates_and_source_files_are_not_ignored(self):
        for path in (".env.example", "README.md", "core/confirm.py"):
            with self.subTest(path=path):
                self.assertFalse(self.is_ignored(path), f"{path} is unexpectedly ignored")


if __name__ == "__main__":
    unittest.main()
