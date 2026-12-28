"""Passive, authorization-gated web security assessment primitives.

This module deliberately performs only one bounded HTTP GET request. It does
not crawl, fuzz, brute-force, exploit, or execute commands on the target.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

import requests


ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {80, 443, 8080, 8443}
REQUEST_TIMEOUT = (3, 8)
MAX_RESPONSE_BYTES = 64 * 1024
USER_AGENT = "JamesAI-Authorized-Web-Audit/1.0"


class ScopeError(ValueError):
    """Raised when a target is missing explicit authorization or is unsafe."""


def validate_authorized_target(target: str, authorization_confirmed: bool) -> tuple[str, str]:
    """Validate a single public HTTP(S) target before any network request."""
    if authorization_confirmed is not True:
        raise ScopeError("Confirm that you own this target or have written permission to assess it.")
    value = (target or "").strip()
    if not value or len(value) > 2048:
        raise ScopeError("Enter one valid HTTP or HTTPS URL.")
    if any(ord(char) < 32 for char in value):
        raise ScopeError("The target contains invalid control characters.")

    parsed = urlsplit(value if "://" in value else "https://" + value)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES or not parsed.hostname:
        raise ScopeError("Only valid HTTP and HTTPS targets are supported.")
    if parsed.username or parsed.password:
        raise ScopeError("URLs containing embedded credentials are not accepted.")
    try:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    except ValueError as exc:
        raise ScopeError("The target contains an invalid port.") from exc
    if port not in ALLOWED_PORTS:
        raise ScopeError("Only ports 80, 443, 8080 and 8443 are allowed.")

    hostname = parsed.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    try:
        literal_ip = ipaddress.ip_address(hostname)
        addresses = [literal_ip]
    except ValueError:
        try:
            records = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ScopeError("The target hostname could not be resolved.") from exc
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError:
                continue
    if not addresses:
        raise ScopeError("The target did not resolve to a usable IP address.")
    if any(not address.is_global for address in addresses):
        raise ScopeError("Private, local, reserved and non-public network targets are blocked by this web assessment.")
    host_for_url = f"[{hostname}]" if ":" in hostname else hostname
    default_port = 443 if parsed.scheme.lower() == "https" else 80
    netloc = host_for_url if port == default_port else f"{host_for_url}:{port}"
    normalized = parsed._replace(scheme=parsed.scheme.lower(), netloc=netloc, fragment="")
    return normalized.geturl(), hostname


def build_header_findings(url: str, headers: dict[str, str], status_code: int) -> list[dict[str, str]]:
    """Return conservative web-header observations; missing headers are not proof of exploitability."""
    normalized = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
    findings: list[dict[str, str]] = []

    checks = [
        ("content-security-policy", "Content Security Policy", "medium",
         "Consider a restrictive Content-Security-Policy, starting with report-only mode."),
        ("x-content-type-options", "X-Content-Type-Options", "low",
         "Set X-Content-Type-Options: nosniff."),
        ("referrer-policy", "Referrer Policy", "low",
         "Set a Referrer-Policy appropriate for the application, such as strict-origin-when-cross-origin."),
        ("permissions-policy", "Permissions Policy", "low",
         "Explicitly restrict browser features that the application does not use."),
    ]
    for header, label, severity, remediation in checks:
        if header not in normalized:
            findings.append({
                "id": "missing-" + header,
                "severity": severity,
                "title": "Missing " + label,
                "evidence": f"HTTP {status_code} response did not include {header}.",
                "remediation": remediation,
            })

    csp = normalized.get("content-security-policy", "").lower()
    if "x-frame-options" not in normalized and "frame-ancestors" not in csp:
        findings.append({
            "id": "missing-clickjacking-protection",
            "severity": "low",
            "title": "No clickjacking protection header detected",
            "evidence": "Neither X-Frame-Options nor CSP frame-ancestors was present.",
            "remediation": "Set CSP frame-ancestors to the approved embedding origins, or use X-Frame-Options where appropriate.",
        })

    if url.lower().startswith("https://") and "strict-transport-security" not in normalized:
        findings.append({
            "id": "missing-strict-transport-security",
            "severity": "low",
            "title": "Missing HTTP Strict Transport Security",
            "evidence": "The HTTPS response did not include Strict-Transport-Security.",
            "remediation": "After confirming all subdomains support HTTPS, consider a suitable Strict-Transport-Security policy.",
        })
    if url.lower().startswith("http://"):
        findings.append({
            "id": "cleartext-http",
            "severity": "medium",
            "title": "Target uses unencrypted HTTP",
            "evidence": "The supplied target URL uses the http scheme.",
            "remediation": "Serve the application over HTTPS and redirect HTTP traffic to HTTPS.",
        })
    return findings


def assess_web_target(target: str, authorization_confirmed: bool = False) -> dict:
    """Perform one non-following, bounded GET and return structured findings."""
    url, hostname = validate_authorized_target(target, authorization_confirmed)
    try:
        response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Range": f"bytes=0-{MAX_RESPONSE_BYTES - 1}"},
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
            verify=True,
        )
        try:
            headers = dict(response.headers)
            status_code = int(response.status_code)
            findings = build_header_findings(url, headers, status_code)
            if 300 <= status_code < 400:
                findings.append({
                    "id": "redirect-not-followed",
                    "severity": "info",
                    "title": "Redirect observed; destination was not followed",
                    "evidence": f"Server returned HTTP {status_code}.",
                    "remediation": "Review the redirect destination manually and assess it as a separately authorized target.",
                })
            return {
                "ok": True,
                "target": url,
                "hostname": hostname,
                "http_status": status_code,
                "redirect_followed": False,
                "request_count": 1,
                "findings": findings,
                "summary": {
                    "total": len(findings),
                    "medium": sum(item["severity"] == "medium" for item in findings),
                    "low": sum(item["severity"] == "low" for item in findings),
                    "info": sum(item["severity"] == "info" for item in findings),
                },
                "scope": "One bounded HTTP GET. No crawling, port scanning, fuzzing, authentication attempts or exploitation.",
            }
        finally:
            response.close()
    except requests.RequestException as exc:
        raise RuntimeError("The authorized target could not be assessed: " + str(exc)[:240]) from exc
