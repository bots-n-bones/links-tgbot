import hashlib
import html
import re
from pathlib import Path

from fastapi.templating import Jinja2Templates

from api.changelog import CURRENT_VERSION
from api.metric_help import METRIC_HELP
from shared.taxonomy import AREA_CHOICES, AREA_LABELS

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Детерминированный цвет тега по его имени (не по позиции в списке) — один и
# тот же тег выглядит одинаково на всех карточках. Значения — CSS custom
# properties, объявленные в base.html.
_TAG_COLOR_VARS = ["--peach", "--cyan", "--yellow", "--green", "--lilac"]


def tag_color(name: str) -> str:
    # md5 вместо суммы кодов символов — короткие похожие английские слова
    # (ai/ml/dev/backend...) давали почти одинаковую сумму и коллапсировали
    # в 1-2 цвета из 5.
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    idx = int(digest, 16) % len(_TAG_COLOR_VARS)
    return _TAG_COLOR_VARS[idx]


def clicks_label(count: int) -> str:
    return "click" if count == 1 else "clicks"


# Area — небольшой фиксированный набор (worker.llm.AREA_CHOICES), поэтому цвет
# закреплён вручную, а не по хешу — так каждая area узнаваема с первого взгляда.
_AREA_COLOR_MAP = {
    "ai": "--cyan",
    "design": "--lilac",
    "development": "--yellow",
    "marketing": "--green",
    "product-business": "--peach",
    "other": "--text-faint",
}


def area_color(area: str | None) -> str:
    return _AREA_COLOR_MAP.get(area or "other", "--text-faint")


templates.env.globals["tag_color"] = tag_color
templates.env.globals["area_color"] = area_color
templates.env.globals["clicks_label"] = clicks_label
templates.env.globals["current_version"] = CURRENT_VERSION
templates.env.globals["area_choices"] = AREA_CHOICES
templates.env.globals["swatch_colors"] = _TAG_COLOR_VARS

templates.env.globals["area_label"] = lambda area: AREA_LABELS.get(area, area or "Other")

templates.env.globals["metric_help"] = METRIC_HELP


def digest_markdown(value: str) -> str:
    """Render the small Markdown subset used by generated digest descriptions."""
    def inline(raw: str) -> str:
        escaped = html.escape(raw)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        return re.sub(
            r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
            lambda match: f'<a href="{html.escape(html.unescape(match.group(2)), quote=True)}" target="_blank" rel="noopener">{match.group(1)}</a>',
            escaped,
        )

    result: list[str] = []
    list_kind: str | None = None
    for raw in value.splitlines():
        line = raw.strip()
        if not line:
            continue
        numbered = re.match(r"^\d+\.\s+(.+)$", line)
        bullet = re.match(r"^[-*]\s+(.+)$", line)
        if numbered or bullet:
            kind = "ol" if numbered else "ul"
            if list_kind != kind:
                if list_kind:
                    result.append(f"</{list_kind}>")
                result.append(f"<{kind}>")
                list_kind = kind
            result.append(f"<li>{inline((numbered or bullet).group(1))}</li>")
            continue
        if list_kind:
            result.append(f"</{list_kind}>")
            list_kind = None
        if line:
            result.append(f"<p>{inline(line)}</p>")
    if list_kind:
        result.append(f"</{list_kind}>")
    return "".join(result)


templates.env.globals["digest_markdown"] = digest_markdown
