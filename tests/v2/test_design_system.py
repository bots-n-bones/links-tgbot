from pathlib import Path


async def test_shared_design_assets_and_theme_on_pages(client):
    paths=['/links','/posts','/channels','/digest','/account','/collections','/quality','/search?q=example','/changelog']
    for path in paths:
        response=await client.get(path)
        assert response.status_code==200, path
        assert '/static/design-system/system.css' in response.text
        assert '/static/design-system/app.css' in response.text
        assert 'data-set-theme="light"' in response.text and 'data-set-theme="night"' in response.text
        assert 'fonts.googleapis.com' not in response.text
        assert '<main id="main-content"' in response.text
    for asset in ['system.css','app.css','tokens/colors.css','tokens/fonts.css','tokens/type-roles.css','fonts/ibm-plex-sans-cyrillic-400-normal.woff2','fonts/jetbrains-mono-latin-400-normal.woff2','assets/bnb-logo.png']:
        response=await client.get('/static/design-system/'+asset)
        assert response.status_code==200,asset
        assert response.content


async def test_public_login_keeps_telegram_flow_and_shared_theme(monkeypatch):
    from httpx import AsyncClient,ASGITransport
    from api.main import app
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as guest:
        response=await guest.get('/login')
        assert response.status_code==200
        assert 'Log in with Telegram' in response.text
        assert '/static/design-system/system.css' in response.text
        assert 'data-set-theme="night"' in response.text
        assert 'aurora-blob' not in response.text


def test_guide_tokens_have_expected_contract():
    root=Path('api/static/design-system')
    colors=(root/'tokens/colors.css').read_text()
    assert '--canvas: #f6f6f7' in colors and '--canvas: #131312' in colors
    assert '--moss: #2563eb' in colors and '--moss: #f4d941' in colors
    spacing=(root/'tokens/spacing.css').read_text()
    assert '--radius-sm: 4px' in spacing and '--radius-md: 12px' in spacing
    roles=(root/'tokens/type-roles.css').read_text()
    assert '--type-page-title-size: 32px' in roles
    assert '--type-section-label-tracking: 0.3em' in roles
