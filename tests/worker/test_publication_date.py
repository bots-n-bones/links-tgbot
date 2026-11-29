from datetime import UTC, datetime
from bs4 import BeautifulSoup
from worker.fetcher import extract_publication_date


def test_publication_date_ignores_modified_and_parses_graph():
    soup = BeautifulSoup(
        """<meta property="article:modified_time" content="2026-10-28"><script type="application/ld+json">{"@graph":[{"datePublished":"2026-10-27T20:00:00+03:00"}]}</script>""",
        "html.parser",
    )
    assert extract_publication_date(soup) == datetime(2026, 10, 27, 17, tzinfo=UTC)
    assert (
        extract_publication_date(
            BeautifulSoup(
                '<meta property="article:modified_time" content="2026-10-28">', "html.parser"
            )
        )
        is None
    )
