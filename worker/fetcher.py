"""Fetch метаданных страницы (TZ F-20/F-21/F-25, retry NF-02)."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlencode, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from shared.redact import redact_text
from worker.safe_http import public_get, public_transport

TEXT_LIMIT = 4000  # F-25: 3000-5000 символов
REQUEST_TIMEOUT = 10.0
MAX_ATTEMPTS = 3  # NF-02


class FetchError(Exception):
    """Fetch исчерпал попытки — вызывающий код переходит на fallback (F-21)."""


@dataclass
class PageMeta:
    title: str | None
    description: str | None
    favicon_url: str | None
    domain: str
    raw_text: str
    published_at: datetime | None = None


def extract_publication_date(soup):
    values = []
    for key in ("article:published_time", "datePublished", "pubdate", "publish-date"):
        tag = soup.find("meta", property=key) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            values.append(tag["content"])

    def walk(value):
        if isinstance(value, dict):
            if value.get("datePublished"):
                values.append(value["datePublished"])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(tag.string or tag.get_text()))
        except (ValueError, TypeError):
            pass
    for value in values:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        except ValueError:
            pass
    return None


def _extract_domain(url: str) -> str:
    return urlparse(url).netloc


def _extract_favicon(soup: BeautifulSoup, base_url: str) -> str | None:
    icon = soup.find("link", rel=lambda v: bool(v) and "icon" in v.lower())
    href = icon.get("href") if icon else None
    if href:
        return urljoin(base_url, href)
    return urljoin(base_url, "/favicon.ico")


def _extract_text(soup: BeautifulSoup, limit: int) -> str:
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = " ".join(soup.get_text(separator=" ").split())
    return text[:limit]


@retry(
    stop=stop_after_attempt(MAX_ATTEMPTS),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception_type(httpx.HTTPError),
    reraise=True,
)
async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    return await public_get(client, url, timeout=REQUEST_TIMEOUT)


async def fetch_metadata(url: str, *, text_limit: int = TEXT_LIMIT) -> PageMeta:
    """title/og:description/favicon/domain + текст страницы.

    Raises FetchError после исчерпания retry (403/timeout/paywall и т.п.) —
    вызывающий код (worker/tasks.py) переходит на fallback из контекста
    Telegram-сообщения (F-21).
    """
    try:
        async with httpx.AsyncClient(transport=public_transport(), trust_env=False, headers={"User-Agent": "LinkCollectorBot/1.0"}) as client:
            response = await _get(client, url)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        # InvalidURL — не подкласс HTTPError (голый Exception), но всё равно
        # "не смогли зафетчить", а не повод ронять всю Celery-задачу: раньше
        # кривой URL (напр. из-за офсетного бага в bot/extractors.py — уже
        # исправлен) вылетал необработанным и портил счётчик consecutive
        # failures в _record_outcome (NF-04 алерт админу).
        raise FetchError(redact_text(f"fetch failed for {url}: {exc}")) from exc

    soup = BeautifulSoup(response.text, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None
    if urlparse(url).hostname in {"youtu.be", "youtube.com", "www.youtube.com", "m.youtube.com"}:
        try:
            async with httpx.AsyncClient(transport=public_transport(), trust_env=False) as client:
                video = await _get(client, "https://www.youtube.com/oembed?" + urlencode({"url": url, "format": "json"}))
            title = video.json().get("title") or title
        except (httpx.HTTPError, FetchError, ValueError):
            pass
        if title and title.strip(" -–—").lower() == "youtube":
            title = "YouTube"
    og_desc = soup.find("meta", property="og:description") or soup.find(
        "meta", attrs={"name": "description"}
    )
    description = None
    if og_desc is not None:
        content = og_desc.get("content")
        description = content.strip() if content else None

    return PageMeta(
        title=title,
        description=description,
        favicon_url=_extract_favicon(soup, str(response.url)),
        domain=_extract_domain(str(response.url)),
        published_at=extract_publication_date(soup),
        raw_text=_extract_text(soup, text_limit),
    )
