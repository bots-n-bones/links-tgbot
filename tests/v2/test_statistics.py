from datetime import UTC, datetime
from db.models import ChannelParseJob
from db.session import get_sessionmaker


async def test_channel_stats_deduplicate_and_keep_ownership(client, other):
    async with get_sessionmaker()() as s:
        # Login fixtures register the two owners in this order.
        from sqlalchemy import select
        from db.models import User
        owner = await s.scalar(select(User).where(User.telegram_id == 1001))
        foreign = await s.scalar(select(User).where(User.telegram_id == 1002))
        post = {'message_id': 5, 'post_url': 'https://t.me/kyloai/5', 'published_at': datetime.now(UTC).isoformat(), 'urls_in_post': ['https://example.com/']}
        for user, name in [(owner, 'KyloAI'), (owner, 'kyloai'), (foreign, 'hidden')]:
            s.add(ChannelParseJob(owner_user_id=user.id, requested_by_user_id=user.id, channel_username=name, status='done', posts=[post]))
        await s.commit()
    stats = (await client.get('/api/stats')).json()
    assert stats['channel_posts'] == 1
    assert stats['channels'] == [{'username': 'kyloai', 'posts': 1, 'links': 1, 'published_last_7_days': 1}]
    assert stats['posts'] == 0 and stats['links'] == 0
