from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot.access import resolve_scope
from shared.config import get_settings
from tests.v2.test_application import add
from worker.collections import generate_daily_digest, generate_weekly_digest, format_digest_text
from worker.llm import DigestArticle
from worker.search import SearchResult
from shared.text_chunks import text_chunks


async def test_actual_digest_branch_uses_source_and_daily_one_weekly_seven(client, monkeypatch):
    await add(client)
    now = datetime.now(UTC)
    urls = [f'https://example.com/story/item-{i}' for i in range(10)]
    async def metadata(url):
        return SimpleNamespace(published_at=now-timedelta(hours=1), title='Source title', raw_text='Only documented fact from original article')
    complete = AsyncMock(return_value='Подробный разбор источника. ' * 25)
    llm = SimpleNamespace(complete=complete, select_digest_articles=AsyncMock(return_value=SimpleNamespace(articles=[DigestArticle(title='Title',url=u,description='Short') for u in urls])))
    monkeypatch.setattr('worker.collections.get_settings', lambda:get_settings().model_copy(update={'env':'production'}))
    monkeypatch.setattr('worker.collections.get_search_client', lambda:SimpleNamespace(search=AsyncMock(return_value=[SearchResult(title='Title',url=u,snippet='Search snippet') for u in urls])))
    monkeypatch.setattr('worker.collections.get_llm_client', lambda:llm)
    monkeypatch.setattr('worker.collections.fetch_metadata', metadata)
    scope=await resolve_scope(1001)
    daily=await generate_daily_digest(scope=scope,now=now)
    weekly=await generate_weekly_digest(scope=scope,now=now)
    assert len(daily.articles)==1 and len(weekly.articles)==7
    assert complete.await_count==8
    for call in complete.call_args_list:
        assert 'Only documented fact' in call.kwargs['user_prompt']
        assert 'Use ONLY' in call.kwargs['system_prompt']
    for collection in [daily,weekly]:
        assert all(a['content_verified'] and len(a['description'])>300 for a in collection.articles)
        text=format_digest_text(collection)
        chunks=list(text_chunks(text))
        assert all(len(c.encode('utf-16-le'))//2<=4096 for c in chunks)
        assert ''.join(chunks).replace('\n','')==text.replace('\n','')


def test_telegram_chunks_preserve_long_emoji_text_exactly():
    text=('👨‍👩‍👧‍👦 полезно\n'*2000)
    chunks=list(text_chunks(text))
    assert ''.join(chunks)==text
    assert all(len(c.encode('utf-16-le'))//2<=3500 for c in chunks)
