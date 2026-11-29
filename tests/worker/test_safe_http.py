import httpx
import pytest
import respx

from worker.safe_http import public_get, validate_public_url


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/a",
        "http://10.0.0.1",
        "http://[::1]",
        "http://169.254.169.254/latest",
        "file:///etc/passwd",
        "https://user:pass@example.com",
        "http://example.com:5432",
    ],
)
async def test_private_and_nonweb_urls_rejected(url):
    with pytest.raises(httpx.InvalidURL):
        await validate_public_url(url)


@pytest.mark.asyncio
@respx.mock
async def test_redirect_to_private_address_rejected():
    route = respx.get("https://example.com/redirect").mock(
        return_value=httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
    )
    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.InvalidURL):
            await public_get(client, "https://example.com/redirect")
    assert route.called


@pytest.mark.asyncio
async def test_connection_uses_checked_numeric_ip(monkeypatch):
    from worker.safe_http import PublicNetworkBackend
    from unittest.mock import AsyncMock
    backend = PublicNetworkBackend()
    connect = AsyncMock(return_value='stream')
    monkeypatch.setattr(backend.backend, 'connect_tcp', connect)
    assert await backend.connect_tcp('example.com', 443) == 'stream'
    assert connect.call_args.args == ('93.184.216.34', 443)
