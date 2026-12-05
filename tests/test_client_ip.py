"""get_client_ip: trust CF-Connecting-IP only when the peer is a Cloudflare edge."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from app.core.client_ip import get_client_ip, is_cloudflare_ip

CF_EDGE_V4 = "172.70.1.2"  # inside 172.64.0.0/13
CF_EDGE_V6 = "2a06:98c0:3600::103"  # inside 2a06:98c0::/29
CLIENT_A = "203.0.113.10"
CLIENT_B = "198.51.100.20"


def _request(peer: str | None, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/track",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "client": (peer, 12345) if peer is not None else None,
    }
    return Request(scope)


@pytest.mark.parametrize("peer", [CF_EDGE_V4, CF_EDGE_V6])
def test_cloudflare_peer_uses_cf_connecting_ip(peer: str) -> None:
    req = _request(peer, {"CF-Connecting-IP": CLIENT_A})
    assert get_client_ip(req) == CLIENT_A


def test_same_edge_different_clients_resolve_differently() -> None:
    a = get_client_ip(_request(CF_EDGE_V4, {"CF-Connecting-IP": CLIENT_A}))
    b = get_client_ip(_request(CF_EDGE_V4, {"CF-Connecting-IP": CLIENT_B}))
    assert a != b


def test_ipv6_client_behind_cloudflare() -> None:
    req = _request(CF_EDGE_V4, {"CF-Connecting-IP": "2001:db8::1"})
    assert get_client_ip(req) == "2001:db8::1"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("::ffff:203.0.113.10", "203.0.113.10"),
        ("2001:0db8:0000:0000:0000:0000:0000:0001", "2001:db8::1"),
        (" 203.0.113.10 ", "203.0.113.10"),
    ],
)
def test_cf_connecting_ip_is_normalised(value: str, expected: str) -> None:
    """One client must always produce one string, so its visitor hash is stable."""
    req = _request(CF_EDGE_V4, {"CF-Connecting-IP": value})
    assert get_client_ip(req) == expected


def test_non_cloudflare_peer_ignores_forged_header() -> None:
    req = _request(CLIENT_B, {"CF-Connecting-IP": CLIENT_A})
    assert get_client_ip(req) == CLIENT_B


@pytest.mark.parametrize("value", ["", "not-an-ip", "1.2.3.4, 5.6.7.8"])
def test_cloudflare_peer_with_invalid_header_falls_back_to_peer(value: str) -> None:
    req = _request(CF_EDGE_V4, {"CF-Connecting-IP": value})
    assert get_client_ip(req) == CF_EDGE_V4


def test_cloudflare_peer_without_header_falls_back_to_peer() -> None:
    assert get_client_ip(_request(CF_EDGE_V4)) == CF_EDGE_V4


def test_no_client_returns_default() -> None:
    assert get_client_ip(_request(None)) == ""
    assert get_client_ip(_request(None), default="unknown") == "unknown"


def test_ipv4_mapped_cloudflare_peer_is_recognised() -> None:
    assert is_cloudflare_ip(f"::ffff:{CF_EDGE_V4}")
    req = _request(f"::ffff:{CF_EDGE_V4}", {"CF-Connecting-IP": CLIENT_A})
    assert get_client_ip(req) == CLIENT_A


@pytest.mark.parametrize("value", [CLIENT_A, "10.0.1.2", "127.0.0.1", "garbage", ""])
def test_is_cloudflare_ip_rejects_other_addresses(value: str) -> None:
    assert not is_cloudflare_ip(value)
