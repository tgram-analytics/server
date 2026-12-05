"""Resolve the IP address of the end client behind Cloudflare.

Deployment chain: client -> Cloudflare -> Traefik -> uvicorn. Traefik does
not trust the incoming ``X-Forwarded-For``, so it replaces it with its own
peer, which is a Cloudflare edge node. uvicorn's ``--proxy-headers`` then
sets ``request.client.host`` to that edge IP, not to the client.

Cloudflare sends the client address in ``CF-Connecting-IP``. That header is
only trusted when the address uvicorn resolved is inside Cloudflare's
published ranges. A request that reaches the origin directly arrives with a
non-Cloudflare peer, so a forged ``CF-Connecting-IP`` on it is ignored.
This check is only as strong as the proxy in front of uvicorn: it relies on
that proxy to overwrite ``X-Forwarded-For`` instead of passing through a
value the client sent.

The returned value is used for hashing and rate limiting only. It is never
logged or stored.
"""

from __future__ import annotations

import ipaddress

from starlette.requests import Request

# https://www.cloudflare.com/ips-v4 and https://www.cloudflare.com/ips-v6
# (fetched 2026-12-05).
CLOUDFLARE_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        "2400:cb00::/32",
        "2606:4700::/32",
        "2803:f800::/32",
        "2405:b500::/32",
        "2405:8100::/32",
        "2a06:98c0::/29",
        "2c0f:f248::/32",
    )
)


def _parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    # Normalise IPv4-mapped IPv6 (::ffff:a.b.c.d) to plain IPv4.
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def is_cloudflare_ip(value: str) -> bool:
    ip = _parse_ip(value)
    return ip is not None and any(ip in net for net in CLOUDFLARE_NETWORKS)


def get_client_ip(request: Request, default: str = "") -> str:
    """Return the end-client IP for *request*, or *default* if unknown."""
    peer = request.client.host if request.client else ""
    if not peer:
        return default
    if is_cloudflare_ip(peer):
        forwarded = _parse_ip(request.headers.get("cf-connecting-ip", ""))
        if forwarded is not None:
            return str(forwarded)
    return peer
