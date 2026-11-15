"""Validate each destination before fetching user-supplied URLs."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx


async def validate_public_url(url):
    parsed = urlsplit(str(url))
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise httpx.InvalidURL("Only public HTTP(S) URLs without credentials are allowed")
    if parsed.port not in {None, 80, 443}:
        raise httpx.InvalidURL("Nonstandard destination port is not allowed")
    try:
        addresses = [ipaddress.ip_address(parsed.hostname)]
    except ValueError:
        try:
            records = await asyncio.to_thread(
                socket.getaddrinfo, parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM
            )
        except OSError as exc:
            raise httpx.ConnectError("Destination DNS lookup failed") from exc
        addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    from shared.config import get_settings
    if (get_settings().outbound_public_dns and addresses
            and all(address.version == 4 and address in ipaddress.ip_network("198.18.0.0/15") for address in addresses)):
        # Explicit support for a local VPN fake-IP DNS mode. Resolve only through
        # this fixed HTTPS resolver, then apply the same public-IP validation.
        async with httpx.AsyncClient() as resolver:
            response = await resolver.get("https://cloudflare-dns.com/dns-query",
                params={"name": parsed.hostname, "type": "A"},
                headers={"accept": "application/dns-json"}, timeout=10)
            response.raise_for_status()
            addresses = [ipaddress.ip_address(record["data"])
                         for record in response.json().get("Answer", []) if record.get("type") == 1]
    if not addresses or any(not address.is_global for address in addresses):
        raise httpx.InvalidURL("Private or reserved destination is not allowed")
    return [str(address) for address in addresses]


async def public_get(client, url, *, timeout=10.0):
    for _ in range(6):
        await validate_public_url(url)
        response = await client.get(url, timeout=timeout, follow_redirects=False)
        if response.is_redirect:
            location = response.headers.get("location")
            if not location:
                raise httpx.InvalidURL("Redirect has no destination")
            url = str(response.url.join(location))
            continue
        response.raise_for_status()
        return response
    raise httpx.TooManyRedirects("Redirect limit exceeded")


class PublicNetworkBackend:
    """Resolve at connection time, then connect to the checked numeric IP.

    TLS and HTTP still use the original hostname, so certificate verification
    and SNI are preserved. No second DNS lookup occurs for the TCP destination.
    """
    def __init__(self):
        from httpcore._backends.auto import AutoBackend
        self.backend = AutoBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        bracketed = f"[{host}]" if ":" in host else host
        addresses = await validate_public_url(f"https://{bracketed}:{port}")
        return await self.backend.connect_tcp(addresses[0], port, timeout=timeout,
                                              local_address=local_address,
                                              socket_options=socket_options)

    async def connect_unix_socket(self, *args, **kwargs):
        raise httpx.InvalidURL("Unix sockets are not allowed")

    async def sleep(self, seconds):
        await asyncio.sleep(seconds)


def public_transport():
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    # httpx exposes transport configuration, but no public network-backend hook.
    transport._pool._network_backend = PublicNetworkBackend()
    return transport
