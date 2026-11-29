"""Render Markdown using only Telegram-supported HTML tags."""
import html
from urllib.parse import urlsplit

from markdown_it import MarkdownIt

_parser = MarkdownIt("commonmark").enable(["strikethrough", "table"])


def render_telegram_markdown(text: str) -> str:
    def render(tokens):
        result = []
        lists = []
        links = []
        quote_depth = 0
        for token in tokens:
            kind = token.type
            if kind == "inline":
                result.append(render(token.children or []))
            elif kind in {"text", "html_inline", "html_block"}:
                result.append(html.escape(token.content))
            elif kind in {"strong_open", "strong_close", "em_open", "em_close", "s_open", "s_close"}:
                tag = {"strong": "b", "em": "i", "s": "s"}[kind.rsplit("_", 1)[0]]
                result.append(f"<{'' if token.nesting == 1 else '/'}{tag}>")
            elif kind == "code_inline":
                result.append(f"<code>{html.escape(token.content)}</code>")
            elif kind in {"fence", "code_block"}:
                result.append(f"<pre>{html.escape(token.content)}</pre>\n\n")
            elif kind == "link_open":
                url = token.attrGet("href") or ""
                safe = urlsplit(url).scheme.lower() in {"http", "https", "mailto", "tg"}
                links.append(safe)
                result.append(f'<a href="{html.escape(url, quote=True)}">' if safe else "")
            elif kind == "link_close":
                if links.pop():
                    result.append("</a>")
            elif kind == "image":
                result.append(html.escape(token.content))
            elif kind == "heading_open":
                result.append("<b>")
            elif kind == "heading_close":
                result.append("</b>\n\n")
            elif kind == "blockquote_open":
                if not quote_depth:
                    result.append("<blockquote>")
                quote_depth += 1
            elif kind == "blockquote_close":
                quote_depth -= 1
                if not quote_depth:
                    result.append("</blockquote>\n\n")
            elif kind in {"ordered_list_open", "bullet_list_open"}:
                lists.append(int(token.attrGet("start") or 1) if kind == "ordered_list_open" else None)
            elif kind == "list_item_open":
                number = lists[-1]
                result.append(f"{number}. " if number is not None else "• ")
                if number is not None:
                    lists[-1] += 1
            elif kind == "list_item_close":
                result.append("\n")
            elif kind in {"ordered_list_close", "bullet_list_close"}:
                lists.pop()
                result.append("\n")
            elif kind == "paragraph_close" and not token.hidden:
                result.append("\n\n")
            elif kind in {"softbreak", "hardbreak"}:
                result.append("\n")
            elif kind == "hr":
                result.append("────────\n\n")
            elif kind in {"td_close", "th_close"}:
                result.append(" | ")
            elif kind == "tr_close":
                result.append("\n")
        return "".join(result)

    return render(_parser.parse(text)).strip()
