import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_sources", ROOT / "src" / "check_sources.py")
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)


class SourceSafetyTests(unittest.TestCase):
    def test_rejects_loopback_ip(self):
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("http://127.0.0.1/admin")

    def test_rejects_private_ip(self):
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("http://192.168.1.1/")

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("file:///etc/passwd")

    def test_rejects_credentials(self):
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("https://user:pass@example.com/")

    def test_rejects_nonstandard_port(self):
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("https://example.com:8443/")

    @patch.object(checker.socket, "getaddrinfo")
    def test_rejects_hostname_resolving_to_private_address(self, resolver):
        resolver.return_value = [(2, 1, 6, "", ("10.0.0.8", 443))]
        with self.assertRaises(ValueError):
            checker.validate_public_http_url("https://internal.example/")

    @patch.object(checker.socket, "getaddrinfo")
    def test_accepts_hostname_resolving_to_public_address(self, resolver):
        resolver.return_value = [(2, 1, 6, "", ("93.184.216.34", 443))]
        parsed = checker.validate_public_http_url("https://example.com/")
        self.assertEqual(parsed.hostname, "example.com")


    @patch.object(checker.socket, "create_connection")
    @patch.object(checker.socket, "getaddrinfo")
    def test_pinned_connection_uses_validated_ip(self, resolver, connect):
        resolver.return_value = [(2, 1, 6, "", ("93.184.216.34", 80))]
        connection = checker._PinnedHTTPConnection("example.com", 80, timeout=3)
        connection.connect()
        connect.assert_called_once()
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 80))
        connection.close()

    @patch.object(checker.socket, "create_connection")
    @patch.object(checker.socket, "getaddrinfo")
    def test_pinned_connection_blocks_rebinding_to_private_ip(self, resolver, connect):
        resolver.return_value = [(2, 1, 6, "", ("10.0.0.8", 80))]
        connection = checker._PinnedHTTPConnection("example.com", 80, timeout=3)
        with self.assertRaises(ValueError):
            connection.connect()
        connect.assert_not_called()

    def test_check_url_returns_blocked_for_loopback(self):
        result = checker.check_url("http://127.0.0.1/")
        self.assertFalse(result["reachable"])
        self.assertEqual(result["status"], "blocked_url")


if __name__ == "__main__":
    unittest.main()
