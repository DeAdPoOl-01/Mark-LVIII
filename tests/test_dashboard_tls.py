"""Regression tests for fail-closed remote dashboard security."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard.server import (
    DashboardServer,
    _tls_pair_available,
    _ensure_certs,
    _COMPROMISED_TLS_CERT_FINGERPRINTS,
    _websocket_token_from_header,
    MAX_COMMAND_CHARS,
    MAX_AUDIO_FRAME_BYTES,
    MAX_PENDING_COMMANDS,
    _DEVICE_TOKEN_TTL_SECONDS,
    _Throttle,
    _open_upload_target,
    _safe_upload_name,
    _LOGIN_MAX_TRIES,
    _TOKEN_TTL_SECONDS,
    MAX_ACTIVE_SESSIONS,
    MAX_PAIRED_DEVICES,
)


class DashboardTlsTests(unittest.TestCase):
    def test_dashboard_url_never_downgrades_to_http(self):
        server = DashboardServer.__new__(DashboardServer)
        server._ip = "192.0.2.10"
        self.assertEqual(server.get_url(), "https://192.0.2.10:8001")

    def test_ssl_enabled_uses_the_local_certificate_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            certs = Path(tmp) / "config" / "certs"
            certs.mkdir(parents=True)
            with patch("dashboard.server.BASE_DIR", Path(tmp)):
                self.assertFalse(DashboardServer._ssl_enabled())
                (certs / "jarvis.key").write_text("key", encoding="utf-8")
                (certs / "jarvis.crt").write_text("cert", encoding="utf-8")
                self.assertTrue(DashboardServer._ssl_enabled())

    def test_server_exposes_public_tls_fingerprint_for_pairing_ui(self):
        server = DashboardServer.__new__(DashboardServer)
        with (
            patch("dashboard.server.BASE_DIR", Path("C:/jarvis")),
            patch("dashboard.server._tls_fingerprint", return_value="AA:BB:CC"),
        ):
            self.assertEqual(server.get_tls_fingerprint(), "AA:BB:CC")

    def test_historically_published_certificate_is_marked_compromised(self):
        self.assertIn(
            "60cf6eb16c2f234041d03b85e8315d521486463facbbe824b7e0d985a3f1b654",
            _COMPROMISED_TLS_CERT_FINGERPRINTS,
        )

    def test_ensure_certs_rotates_a_matching_but_compromised_keypair(self):
        from types import SimpleNamespace
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import rsa
        except ImportError:
            self.skipTest("cryptography is an optional runtime dependency in this CI job")

        compromised = bytes.fromhex(
            "60cf6eb16c2f234041d03b85e8315d521486463facbbe824b7e0d985a3f1b654"
        )
        shared_numbers = object()

        class PreviouslyPublishedCertificate:
            def public_key(self):
                return SimpleNamespace(public_numbers=lambda: shared_numbers)

            def fingerprint(self, algorithm):
                self.asserted_algorithm = algorithm
                return compromised

        class PreviouslyPublishedPrivateKey:
            def public_key(self):
                return SimpleNamespace(public_numbers=lambda: shared_numbers)

        with tempfile.TemporaryDirectory() as tmp:
            certs = Path(tmp) / "config" / "certs"
            certs.mkdir(parents=True)
            key_path = certs / "jarvis.key"
            cert_path = certs / "jarvis.crt"
            key_path.write_text("previously published private key", encoding="utf-8")
            cert_path.write_text("previously published certificate", encoding="utf-8")
            replacement_key = rsa.generate_private_key(
                public_exponent=65537, key_size=2048
            )

            with (
                patch("dashboard.server.BASE_DIR", Path(tmp)),
                patch("dashboard.server._local_ip", return_value="127.0.0.1"),
                patch.object(
                    x509, "load_pem_x509_certificate",
                    return_value=PreviouslyPublishedCertificate(),
                ),
                patch.object(
                    serialization, "load_pem_private_key",
                    return_value=PreviouslyPublishedPrivateKey(),
                ),
                patch.object(rsa, "generate_private_key", return_value=replacement_key),
            ):
                self.assertTrue(_ensure_certs())

            replacement_cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
            replacement_private = serialization.load_pem_private_key(
                key_path.read_bytes(), password=None
            )
            self.assertNotEqual(
                replacement_cert.fingerprint(hashes.SHA256()), compromised
            )
            self.assertEqual(
                replacement_cert.public_key().public_numbers(),
                replacement_private.public_key().public_numbers(),
            )

    def test_websocket_bearer_token_is_read_from_subprotocol_not_url(self):
        self.assertEqual(
            _websocket_token_from_header("jarvis, abc_DEF-123"),
            "abc_DEF-123",
        )
        self.assertEqual(_websocket_token_from_header("other, abc"), "")
        self.assertEqual(_websocket_token_from_header("jarvis"), "")

    def test_remote_commands_require_authenticated_aes_gcm_payloads(self):
        root = Path(__file__).resolve().parents[1] / "dashboard"
        server = (root / "server.py").read_text(encoding="utf-8")
        app = (root / "static" / "app.html").read_text(encoding="utf-8")

        command_start = server.index('@app.post("/api/command")')
        command_end = server.index('@app.post("/api/wake")', command_start)
        command_route = server[command_start:command_end]
        self.assertIn("Encrypted command payload required.", command_route)
        self.assertIn("self._decrypt(token, enc)", command_route)
        self.assertNotIn('body.get("text")', command_route)

        ws_start = server.index('@app.websocket("/ws")')
        ws_end = server.index("return app", ws_start)
        websocket_route = server[ws_start:ws_end]
        self.assertIn("encrypted payload required.", websocket_route)
        self.assertIn("self._decrypt(tok, enc)", websocket_route)
        self.assertNotIn('data.get("text")', websocket_route)

        self.assertIn("if (!_encReady)", app)
        self.assertIn("body: JSON.stringify({ enc })", app)
        self.assertNotIn("JSON.stringify({ text: txt })", app)

    def test_upload_filename_is_reduced_to_a_safe_basename(self):
        self.assertEqual(_safe_upload_name("../../private.txt"), "private.txt")
        self.assertEqual(_safe_upload_name(r"..\\..\\private.txt"), "private.txt")
        self.assertEqual(_safe_upload_name(""), "upload")

    def test_upload_creation_never_overwrites_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "report.txt"
            existing.write_text("keep me", encoding="utf-8")
            target, stream = _open_upload_target(root, "report.txt")
            with stream:
                stream.write(b"new upload")
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep me")
            self.assertEqual(target.name, "report_1.txt")
            self.assertEqual(target.read_bytes(), b"new upload")

    def test_upload_creation_does_not_follow_existing_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            victim = root / "victim.txt"
            victim.write_text("untouched", encoding="utf-8")
            link = root / "payload.txt"
            try:
                link.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            target, stream = _open_upload_target(root, "payload.txt")
            with stream:
                stream.write(b"safe")
            self.assertEqual(victim.read_text(encoding="utf-8"), "untouched")
            self.assertEqual(target.name, "payload_1.txt")
            self.assertEqual(target.read_bytes(), b"safe")

    def test_upload_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            link = root / "linked"
            try:
                link.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlink creation is unavailable on this runner")
            with self.assertRaises(PermissionError):
                _open_upload_target(link, "payload.txt")

    def test_auth_state_pruning_removes_expired_sessions_and_unused_keys(self):
        now = time.time()
        server = DashboardServer.__new__(DashboardServer)
        server._tokens = {
            "expired": now - _TOKEN_TTL_SECONDS - 1,
            "live": now,
        }
        server._token_keys = {
            "expired": "expired-key",
            "live": "live-key",
        }
        server._device_sessions = {
            "old-device": {
                "session_key": "expired-device-key",
                "issued_at": now - _DEVICE_TOKEN_TTL_SECONDS - 1,
            },
            "active-device": {
                "session_key": "device-key",
                "issued_at": now,
            },
        }
        server._pending_keys = {"expired-pin": now - 1, "live-pin": now + 60}
        server._aes_cache = {
            "expired-key": b"old",
            "live-key": b"live",
            "expired-device-key": b"old-device",
            "device-key": b"device",
            "orphan-key": b"orphan",
        }

        server._prune_auth_state()

        self.assertEqual(set(server._tokens), {"live"})
        self.assertEqual(set(server._token_keys), {"live"})
        self.assertEqual(set(server._device_sessions), {"active-device"})
        self.assertEqual(set(server._pending_keys), {"live-pin"})
        self.assertEqual(set(server._aes_cache), {"live-key", "device-key"})

    def test_dashboard_auth_state_has_explicit_capacity_limits(self):
        self.assertEqual(MAX_ACTIVE_SESSIONS, 32)
        self.assertEqual(MAX_PAIRED_DEVICES, 20)

    def test_remote_input_limits_are_bounded(self):
        self.assertEqual(MAX_COMMAND_CHARS, 4000)
        self.assertEqual(MAX_AUDIO_FRAME_BYTES, 64 * 1024)
        self.assertEqual(MAX_PENDING_COMMANDS, 50)

    def test_dashboard_client_does_not_put_bearer_tokens_in_urls(self):
        root = Path(__file__).resolve().parents[1] / "dashboard" / "static"
        app_html = (root / "app.html").read_text(encoding="utf-8")
        login_html = (root / "login.html").read_text(encoding="utf-8")
        self.assertNotIn("?token=", app_html)
        self.assertIn("['jarvis', _authToken]", app_html)
        self.assertNotIn("jarvis_device_token", login_html)
        self.assertIn("credentials: 'same-origin'", login_html)

    def test_persistent_device_credential_uses_secure_httponly_cookie(self):
        source = (Path(__file__).resolve().parents[1]
                  / "dashboard" / "server.py").read_text(encoding="utf-8")
        self.assertIn('httponly=True, secure=True, samesite="strict"', source)
        self.assertEqual(_DEVICE_TOKEN_TTL_SECONDS, 30 * 24 * 3600)

    def test_qr_login_response_disables_caching_and_referrers(self):
        source = (Path(__file__).resolve().parents[1]
                  / "dashboard" / "server.py").read_text(encoding="utf-8")
        start = source.index('@app.get("/auto-login")')
        end = source.index('@app.post("/api/device-login")', start)
        route = source[start:end]
        self.assertIn('"Cache-Control": "no-store, max-age=0"', route)
        self.assertIn('"Referrer-Policy": "no-referrer"', route)
        self.assertIn('"X-Content-Type-Options": "nosniff"', route)

    def test_pairing_throttle_blocks_repeated_failures_and_clears_on_success(self):
        throttle = _Throttle()
        address = "192.0.2.25"
        self.assertEqual(throttle.blocked_for(address), 0.0)
        for _ in range(_LOGIN_MAX_TRIES):
            throttle.record_failure(address)
        self.assertGreater(throttle.blocked_for(address), 0.0)
        throttle.clear(address)
        self.assertEqual(throttle.blocked_for(address), 0.0)

    def test_qr_auto_login_route_uses_the_same_pairing_throttle(self):
        source = (Path(__file__).resolve().parents[1]
                  / "dashboard" / "server.py").read_text(encoding="utf-8")
        start = source.index('async def auto_login(req: Request, key: str = ""):')
        end = source.index('@app.post("/api/device-login")', start)
        route = source[start:end]
        self.assertIn("self._throttle.blocked_for(who)", route)
        self.assertIn("self._throttle.record_failure(who)", route)
        self.assertIn("self._throttle.clear(who)", route)

    def test_tls_is_unavailable_until_both_certificate_files_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            certs = Path(tmp)
            self.assertFalse(_tls_pair_available(certs))
            (certs / "jarvis.key").write_text("test key", encoding="utf-8")
            self.assertFalse(_tls_pair_available(certs))
            (certs / "jarvis.crt").write_text("test certificate", encoding="utf-8")
            self.assertTrue(_tls_pair_available(certs))
            (certs / "jarvis.key").unlink()
            self.assertFalse(_tls_pair_available(certs))


if __name__ == "__main__":
    unittest.main()
