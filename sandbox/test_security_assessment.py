import unittest
from unittest.mock import patch

from sandbox.security_assessment import (
    ScopeError,
    assess_web_target,
    build_header_findings,
    validate_authorized_target,
)


class ScopeValidationTests(unittest.TestCase):
    def test_requires_explicit_authorization(self):
        with self.assertRaises(ScopeError):
            validate_authorized_target("https://example.com", False)

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(ScopeError):
            validate_authorized_target("ftp://example.com", True)

    def test_rejects_embedded_credentials(self):
        with self.assertRaises(ScopeError):
            validate_authorized_target("https://user:pass@example.com", True)

    def test_rejects_non_allowlisted_port(self):
        with self.assertRaises(ScopeError):
            validate_authorized_target("https://example.com:4444", True)

    def test_rejects_private_ip(self):
        with self.assertRaises(ScopeError):
            validate_authorized_target("http://127.0.0.1", True)

    @patch("sandbox.security_assessment.socket.getaddrinfo")
    def test_rejects_domain_resolving_to_private_address(self, resolver):
        resolver.return_value = [(2, 1, 6, "", ("192.168.1.10", 443))]
        with self.assertRaises(ScopeError):
            validate_authorized_target("https://internal.example", True)

    @patch("sandbox.security_assessment.socket.getaddrinfo")
    def test_accepts_public_domain(self, resolver):
        resolver.return_value = [(2, 1, 6, "", ("93.184.216.34", 443))]
        url, hostname = validate_authorized_target("example.com", True)
        self.assertEqual(url, "https://example.com")
        self.assertEqual(hostname, "example.com")


class FindingTests(unittest.TestCase):
    def test_reports_missing_security_headers(self):
        findings = build_header_findings(
            "https://example.com",
            {"Content-Type": "text/html"},
            200,
        )
        finding_ids = {item["id"] for item in findings}
        self.assertIn("missing-content-security-policy", finding_ids)
        self.assertIn("missing-strict-transport-security", finding_ids)
        self.assertIn("missing-clickjacking-protection", finding_ids)

    def test_does_not_flag_headers_that_are_present(self):
        findings = build_header_findings(
            "https://example.com",
            {
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
                "Strict-Transport-Security": "max-age=31536000",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "strict-origin-when-cross-origin",
                "Permissions-Policy": "camera=()",
            },
            200,
        )
        self.assertEqual(findings, [])

    @patch("sandbox.security_assessment.requests.get")
    @patch("sandbox.security_assessment.socket.getaddrinfo")
    def test_assessment_uses_one_get_and_does_not_follow_redirects(self, resolver, get):
        resolver.return_value = [(2, 1, 6, "", ("93.184.216.34", 443))]
        response = get.return_value
        response.status_code = 302
        response.headers = {"Location": "https://other.example"}
        response.close.return_value = None

        result = assess_web_target("https://example.com", authorization_confirmed=True)

        self.assertTrue(result["ok"])
        self.assertEqual(result["request_count"], 1)
        self.assertFalse(result["redirect_followed"])
        self.assertTrue(any(item["id"] == "redirect-not-followed" for item in result["findings"]))
        self.assertIs(get.call_args.kwargs["allow_redirects"], False)
        response.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
