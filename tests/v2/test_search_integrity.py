from bot.access import resolve_scope
from bot.search import search_reply
from worker.posts import process_post
from worker.rag import answer_question


async def test_bot_search_finds_plain_posts_and_is_scoped(client, other):
    response = await client.post("/api/posts", json={"text": "Airtable knowledge structure note"})
    assert response.status_code == 201
    assert "Airtable" in await search_reply("Airtable", await resolve_scope(1001))
    assert "No matches" in await search_reply("Airtable", await resolve_scope(1002))


async def test_ask_rejects_unrelated_embeddings(client, monkeypatch):
    response = await client.post("/api/posts", json={"text": "Design tools for interface layouts"})
    await process_post(response.json()["id"])

    class Opposite:
        async def embed(self, text):
            return [0.0] * 1536

    monkeypatch.setattr("worker.rag.get_embedding_client", lambda: Opposite())
    result = await answer_question(
        "quantum banana volcano", scope=await resolve_scope(1001), user_id=1
    )
    assert not result.matched_links
    assert "No relevant material" in result.answer


async def test_ask_uses_raw_text_and_scoped_channel_without_embeddings(client, other, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from db.models import ChannelParseJob, User
    from db.session import get_sessionmaker
    from sqlalchemy import select

    await client.post('/api/posts', json={'text': 'Airtable costs are absent. Original specific evidence.'})
    async with get_sessionmaker()() as s:
        u = await s.scalar(select(User).where(User.telegram_id == 1001))
        s.add(ChannelParseJob(owner_user_id=u.id, requested_by_user_id=u.id, channel_username='sample', status='done', posts=[{'message_id': 1, 'post_url':'https://t.me/sample/1','text':'Airtable channel evidence'}]))
        await s.commit()
    class Broken:
        async def embed(self, text):
            raise RuntimeError('embedding unavailable')
    complete = AsyncMock(return_value='Only known evidence.')
    monkeypatch.setattr('worker.rag.get_embedding_client', lambda: Broken())
    monkeypatch.setattr('worker.rag.get_llm_client', lambda: SimpleNamespace(complete=complete))
    result = await answer_question('Что есть про Airtable?', scope=await resolve_scope(1001), user_id=u.id)
    assert {m.kind for m in result.matched_links} == {'post', 'channel_post'}
    prompt = complete.call_args.kwargs['user_prompt']
    assert 'Original specific evidence' in prompt and 'Airtable channel evidence' in prompt
    foreign = await answer_question('Airtable', scope=await resolve_scope(1002), user_id=2)
    assert not foreign.matched_links
    assert complete.await_count == 1


async def test_identity_question_never_searches_or_generates(client, monkeypatch):
    def forbidden():
        raise AssertionError('Identity must not use retrieval or AI')
    monkeypatch.setattr('worker.rag.get_embedding_client', forbidden)
    monkeypatch.setattr('worker.rag.get_llm_client', forbidden)
    for question in ['Кто ты?', 'Ты кто', 'Что ты умеешь?']:
        result = await answer_question(question, scope=await resolve_scope(1001), user_id=1)
        assert 'BNB Links' in result.answer and not result.matched_links
        assert 'http' not in result.answer
