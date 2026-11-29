async def test_last_saved_timestamp_not_changed_by_filter_and_is_scoped(client,other):
    from tests.v2.test_application import add
    await add(client, 'date marker https://example.com/date-check')
    for path in ['/links','/posts']:
        normal=(await client.get(path)).text
        filtered=(await client.get(path+'?q=does-not-match')).text
        assert 'No saved posts yet' not in normal
        assert 'No saved posts yet' not in filtered
        assert 'No saved posts yet' in (await other.get(path)).text
        assert 'Last saved post (UTC)' in normal


async def test_forward_keeps_original_publication_date(client):
    from datetime import UTC, datetime
    from aiogram.types import Message, Chat, MessageOriginChannel, User
    from bot.ingest import save_message
    from bot.access import resolve_scope
    original=datetime(2025,1,2,tzinfo=UTC)
    message=Message(message_id=88,date=datetime.now(UTC),chat=Chat(id=1001,type='private'),from_user=User(id=1001,is_bot=False,first_name='Test'),text='Forwarded source',forward_origin=MessageOriginChannel(date=original,chat=Chat(id=-100555,type='channel',title='Source',username='source'),message_id=7))
    post,_=await save_message(message,await resolve_scope(1001))
    assert post.source['published_at'].startswith('2025-01-02')
    page=(await client.get(f'/posts/{post.id}')).text
    assert 'Published at: 2025-01-02' in page and 'Saved at (UTC)' in page
