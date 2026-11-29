from datetime import UTC, datetime, timedelta

import worker.collections as collections_module
from db.models import Link, LinkSource, LinkStatus, SourceType
from worker.llm import DigestArticle, DigestSelection
from worker.search import SearchResult


class FixedSearchClient:
    def __init__(self, results: list[SearchResult]) -> None:
        self.results = results
        self.queries: list[str] = []

    async def search(self, query: str, *, max_results: int = 10) -> list[SearchResult]:
        self.queries.append(query)
        return self.results[:max_results]


class FixedLLMClient:
    def __init__(self, articles: list[DigestArticle]) -> None:
        self.articles = articles
        self.calls: list[dict] = []

    async def select_digest_articles(self, *, system_prompt, user_prompt, model) -> DigestSelection:
        self.calls.append(
            {"system_prompt": system_prompt, "user_prompt": user_prompt, "model": model}
        )
        return DigestSelection(articles=self.articles)

    async def complete(self, **kwargs):
        raise NotImplementedError

    async def describe_link(self, **kwargs):
        raise NotImplementedError


async def _make_link_with_source(
    db_session, workspace_id, *, url, priority, created_days_ago, url_hash, is_hidden=False
):
    now = datetime.now(UTC) - timedelta(days=created_days_ago)
    link = Link(
        workspace_id=workspace_id,
        url=url,
        normalized_url=url,
        url_hash=url_hash,
        title=f"T {url}",
        status=LinkStatus.done,
        priority_score=priority,
        is_hidden=is_hidden,
        created_at=now,
    )
    db_session.add(link)
    await db_session.flush()
    db_session.add(
        LinkSource(link_id=link.id, sender_id=1, source_type=SourceType.group, created_at=now)
    )
    await db_session.commit()
    await db_session.refresh(link)
    return link


async def test_generate_daily_digest_returns_none_without_recent_activity(
    db_session, workspace_id, monkeypatch
):
    monkeypatch.setattr(collections_module, "get_search_client", lambda: FixedSearchClient([]))
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient([]))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is None


async def test_generate_daily_digest_returns_none_without_search_results(
    db_session, workspace_id, monkeypatch
):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=0,
        url_hash="h1",
    )
    monkeypatch.setattr(collections_module, "get_search_client", lambda: FixedSearchClient([]))
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient([]))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is None


async def test_generate_daily_digest_ignores_homepage_search_results(
    db_session, workspace_id, monkeypatch
):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=0,
        url_hash="h-homepage",
    )
    homepage = SearchResult(
        title="Daily AI news", url="https://news.example/?utm_source=openai", snippet="s"
    )
    llm = FixedLLMClient(
        [DigestArticle(title="Daily AI news", url=homepage.url, description="site blurb")]
    )
    monkeypatch.setattr(
        collections_module, "get_search_client", lambda: FixedSearchClient([homepage])
    )
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: llm)

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)

    assert collection is None
    assert llm.calls == []


def test_select_valid_articles_drops_homepages_and_tracking_parameters():
    candidates = [
        SearchResult(
            title="AI news homepage",
            url="https://news.example/?utm_source=openai",
            snippet="homepage",
        ),
        SearchResult(
            title="Specific AI story",
            url="https://news.example/2026/10/23/ai-story?utm_source=openai",
            snippet="story",
        ),
    ]
    selection = [
        DigestArticle(
            title="AI news homepage",
            url="https://news.example/?utm_source=openai",
            description="site description",
        ),
        DigestArticle(
            title="Specific AI story",
            url="https://news.example/2026/10/23/ai-story?utm_source=openai",
            description="article description",
        ),
    ]

    articles = collections_module._select_valid_articles(selection, candidates)

    assert articles == [
        {
            "title": "Specific AI story",
            "url": "https://news.example/2026/10/23/ai-story",
            "description": "article description",
        }
    ]


async def test_generate_daily_digest_creates_collection_with_valid_articles(
    db_session, workspace_id, monkeypatch
):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=0,
        url_hash="h1",
    )

    candidates = [
        SearchResult(title="Found 1", url="https://found1.com/2026/story-1", snippet="s1"),
        SearchResult(title="Found 2", url="https://found2.com/2026/story-2", snippet="s2"),
    ]
    monkeypatch.setattr(
        collections_module, "get_search_client", lambda: FixedSearchClient(candidates)
    )
    fake_llm = FixedLLMClient(
        [
            DigestArticle(
                title="Found 1", url="https://found1.com/2026/story-1", description="why 1"
            ),
            # анти-галлюцинация: url, которого не было среди кандидатов, отбрасывается
            DigestArticle(title="Made up", url="https://not-a-candidate.com", description="nope"),
        ]
    )
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: fake_llm)

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)

    assert collection is not None
    assert collection.theme == collections_module.DAILY_DIGEST_THEME
    assert collection.link_ids == []
    assert len(collection.articles) == 1
    assert collection.articles[0]["url"] == "https://found1.com/2026/story-1"
    assert collection.articles[0]["description"] == "why 1"
    assert len(fake_llm.calls) == 1


async def test_generate_daily_digest_excludes_hidden_and_stale_reference_links(
    db_session, workspace_id, monkeypatch
):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://hidden.com",
        priority=9.0,
        created_days_ago=0,
        url_hash="h-hidden",
        is_hidden=True,
    )
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://stale.com",
        priority=9.0,
        created_days_ago=30,
        url_hash="h-stale",
    )
    monkeypatch.setattr(
        collections_module,
        "get_search_client",
        lambda: FixedSearchClient([SearchResult(title="X", url="https://x.com", snippet="s")]),
    )
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient([]))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is None  # ни одной ссылки с активностью за последние 24ч


async def test_generate_daily_digest_caps_at_ten_articles(db_session, workspace_id, monkeypatch):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=0,
        url_hash="h1",
    )
    candidates = [
        SearchResult(title=f"F{i}", url=f"https://f{i}.com/article/{i}", snippet="s")
        for i in range(15)
    ]
    monkeypatch.setattr(
        collections_module, "get_search_client", lambda: FixedSearchClient(candidates)
    )
    articles = [
        DigestArticle(title=f"F{i}", url=f"https://f{i}.com/article/{i}", description="d")
        for i in range(15)
    ]
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient(articles))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert len(collection.articles) == 10


async def test_generate_weekly_digest_uses_seven_day_window(db_session, workspace_id, monkeypatch):
    # 5 дней назад — не входит в дневное окно (1 день), но входит в недельное (7 дней)
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=5,
        url_hash="h1",
    )
    candidates = [SearchResult(title="Found", url="https://found.com/story", snippet="s")]
    monkeypatch.setattr(
        collections_module, "get_search_client", lambda: FixedSearchClient(candidates)
    )
    monkeypatch.setattr(
        collections_module,
        "get_llm_client",
        lambda: FixedLLMClient(
            [DigestArticle(title="Found", url="https://found.com/story", description="d")]
        ),
    )

    collection = await collections_module.generate_weekly_digest(workspace_id=workspace_id)
    assert collection is not None
    assert collection.theme == collections_module.WEEKLY_DIGEST_THEME
    assert collection.articles[0]["url"] == "https://found.com/story"


async def test_generate_daily_digest_falls_back_to_older_links_when_window_empty(
    db_session, workspace_id, monkeypatch
):
    """Нет активности за сутки (окно пустое), но в workspace есть старые
    ссылки — дайджест всё равно формируется на их основе, а не пропускается."""
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://old.com",
        priority=7.0,
        created_days_ago=10,
        url_hash="h-old",
    )
    candidates = [SearchResult(title="Found", url="https://found.com/story", snippet="s")]
    monkeypatch.setattr(
        collections_module, "get_search_client", lambda: FixedSearchClient(candidates)
    )
    monkeypatch.setattr(
        collections_module,
        "get_llm_client",
        lambda: FixedLLMClient(
            [DigestArticle(title="Found", url="https://found.com/story", description="d")]
        ),
    )

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is not None
    assert collection.articles[0]["url"] == "https://found.com/story"


async def test_generate_daily_digest_fallback_excludes_hidden_links(
    db_session, workspace_id, monkeypatch
):
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://old-hidden.com",
        priority=9.0,
        created_days_ago=10,
        url_hash="h-old-hidden",
        is_hidden=True,
    )
    monkeypatch.setattr(
        collections_module,
        "get_search_client",
        lambda: FixedSearchClient([SearchResult(title="X", url="https://x.com", snippet="s")]),
    )
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient([]))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is None  # единственная ссылка скрыта — планки нет ни в окне, ни в фоллбэке


async def test_generate_weekly_digest_returns_none_for_daily_only_window(
    db_session, workspace_id, monkeypatch
):
    # 5 дней назад не входит в дневное окно — daily должен вернуть None
    await _make_link_with_source(
        db_session,
        workspace_id,
        url="https://a.com",
        priority=5.0,
        created_days_ago=5,
        url_hash="h1",
    )
    monkeypatch.setattr(
        collections_module,
        "get_search_client",
        lambda: FixedSearchClient([SearchResult(title="X", url="https://x.com", snippet="s")]),
    )
    monkeypatch.setattr(collections_module, "get_llm_client", lambda: FixedLLMClient([]))

    collection = await collections_module.generate_daily_digest(workspace_id=workspace_id)
    assert collection is None


def test_format_digest_text_lists_articles():
    from db.models import Collection

    collection = Collection(
        title="Daily digest — Jul 12, 2026",
        theme=collections_module.DAILY_DIGEST_THEME,
        summary_md="",
        articles=[
            {"title": "A", "url": "https://a.com", "description": "desc a"},
            {"title": "B", "url": "https://b.com", "description": ""},
        ],
    )
    text = collections_module.format_digest_text(collection)
    assert "1. A — https://a.com" in text
    assert "desc a" in text
    assert "2. B — https://b.com" in text
