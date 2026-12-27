"""SSRF-safe remote media URL validation and bounded download helpers."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.core.exceptions import AppError

_ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_safe_remote_url(url: str) -> None:
    """Block non-HTTP(S) schemes and private/loopback/link-local/reserved destinations."""
    parsed = urlparse(url)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise AppError(
            code="unsafe_media_url",
            message="Only http and https media URLs are permitted.",
            status_code=422,
        )
    hostname = parsed.hostname
    if not hostname:
        raise AppError(
            code="unsafe_media_url",
            message="Media URL must include a valid hostname.",
            status_code=422,
        )

    # Reject literal forbidden IP addresses immediately
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if _is_forbidden_ip(hostname):
            raise AppError(
                code="ssrf_blocked",
                message="Remote media URL resolves to a restricted network address.",
                status_code=422,
            )

    if hostname.lower() in ("localhost", "localhost.localdomain"):
        raise AppError(
            code="ssrf_blocked",
            message="Localhost media URLs are blocked.",
            status_code=422,
        )

    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AppError(
            code="media_host_unresolvable",
            message="Remote media host could not be resolved.",
            status_code=422,
        ) from exc

    for info in addr_infos:
        resolved_ip = str(info[4][0])
        if _is_forbidden_ip(resolved_ip):
            raise AppError(
                code="ssrf_blocked",
                message="Remote media URL resolves to a restricted network address.",
                status_code=422,
            )


async def fetch_remote_media_safely(
    url: str,
    *,
    max_bytes: int = 5 * 1024 * 1024,
    timeout_seconds: float = 5.0,
) -> tuple[bytes, str | None]:
    """Safely download remote media with SSRF check, no redirects, and strict size cap."""
    validate_safe_remote_url(url)
    async with (
        httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False) as client,
        client.stream("GET", url) as resp,
    ):
        if resp.status_code in (301, 302, 303, 307, 308):
            raise AppError(
                code="media_redirect_blocked",
                message="Redirects are disabled for remote media downloads.",
                status_code=422,
            )
        if resp.status_code != 200:
            raise AppError(
                code="media_download_failed",
                message="Failed to retrieve remote media resource.",
                status_code=422,
            )
        declared_len = resp.headers.get("content-length")
        if declared_len is not None and declared_len.isdigit() and int(declared_len) > max_bytes:
            raise AppError(
                code="media_too_large",
                message="Remote media exceeds maximum allowed size.",
                status_code=413,
            )
        chunks: list[bytes] = []
        total = 0
        async for chunk in resp.aiter_bytes():
            total += len(chunk)
            if total > max_bytes:
                raise AppError(
                    code="media_too_large",
                    message="Remote media exceeds maximum allowed size.",
                    status_code=413,
                )
            chunks.append(chunk)
        return b"".join(chunks), resp.headers.get("content-type")
