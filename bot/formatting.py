"""Форматирование Telegram-ответов со ссылками. Отправляется с parse_mode
HTML, поэтому весь заголовок/текст экранируется html.escape — доверенная
разметка (<a href=...>) добавляется только вокруг него, никогда вокруг
непроверенного контента напрямую."""

import html
from shared.telegram_markdown import render_telegram_markdown

from db.repository import LinkView as Link
from worker.rag import QAResult

def _link_html(url: str, title: str | None) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(title or url)}</a>'


def render_markdown_links_html(text: str) -> str:
    """Convert model Markdown to Telegram HTML (legacy public function name)."""
    return render_telegram_markdown(text)


def format_qa_reply_html(result: QAResult) -> str:
    """Для /ask — явного запроса к базе: сам ответ уже содержит кликабельные
    ссылки (см. render_markdown_links_html), отдельный список источников под
    ним был бы дублированием."""
    return render_markdown_links_html(result.answer)


def format_link_list_html(links: list[Link]) -> str:
    """Для /search — краткий список ссылок кликабельными заголовками."""
    return "\n".join(f"- {_link_html(link.url, link.title)}" for link in links)
