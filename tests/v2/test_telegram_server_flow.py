from urllib.parse import urlsplit, parse_qs
from shared.config import get_settings


async def test_server_flow_redirect_and_reject_invalid_state(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "telegram_client_secret", "test-secret")
    response = await client.get("/login/telegram", follow_redirects=False)
    assert response.status_code == 303
    target = urlsplit(response.headers["location"])
    params = parse_qs(target.query)
    assert target.netloc == "oauth.telegram.org"
    assert params["redirect_uri"] == ["http://localhost:8020/login"]
    assert params["response_type"] == ["code"]
    assert params["code_challenge_method"] == ["S256"]
    assert len(params["state"][0]) >= 32
    assert "test-secret" not in response.headers["location"]
    result = await client.get("/login?code=fake&state=wrong")
    assert result.status_code == 401


async def test_code_exchange_creates_session_and_is_single_use(client, monkeypatch):
    import httpx
    import respx
    monkeypatch.setattr(get_settings(), 'telegram_client_secret', 'test-secret')
    response=await client.get('/login/telegram',follow_redirects=False)
    params=parse_qs(urlsplit(response.headers['location']).query)
    monkeypatch.setattr('api.routes.auth.verify_telegram_id_token',lambda token,client_id,nonce: {'id':1001,'name':'Verified user'})
    with respx.mock as mock:
        route=mock.post('https://oauth.telegram.org/token').mock(return_value=httpx.Response(200,json={'id_token':'signed-test-token'}))
        result=await client.get('/login?code=single-use-code&state='+params['state'][0],follow_redirects=False)
        assert result.status_code==303 and result.headers['location']=='/posts'
        assert b'code_verifier=' in route.calls[0].request.content
        assert (await client.get('/api/posts')).status_code==200
        assert (await client.get('/login?code=single-use-code&state='+params['state'][0])).status_code==401
