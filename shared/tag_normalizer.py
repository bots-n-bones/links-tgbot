"""Нормализация тегов (TZ F-23) и линия обороны NF-13 против prompt injection:
любой тег, не прошедший allowlist, отбрасывается — теги никогда не содержат
произвольный текст, вернувшийся из LLM."""

import re

from shared.taxonomy import MAX_TAGS, TAG_SYNONYMS, normalize_area

_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,29}$")
MAX_TAG_LENGTH = 30


def normalize_tag(raw: str, synonyms: dict[str, str] | None = None) -> str | None:
    """Возвращает канонический тег или None, если raw не проходит валидацию.

    synonyms — дополнительные переопределения общего словаря написаний
    (например {"ии": "ai", "дизайн": "design"}).
    """
    if not raw:
        return None

    candidate = raw.strip().casefold().replace("ё", "е")
    candidate = {**TAG_SYNONYMS, **(synonyms or {})}.get(candidate, candidate)

    candidate = candidate.strip().lower()[:MAX_TAG_LENGTH]

    if not _TAG_RE.match(candidate):
        return None

    return candidate


def normalize_tags(
    raw_tags: list[str],
    synonyms: dict[str, str] | None = None,
    *,
    area: str | None = None,
    limit: int | None = MAX_TAGS,
) -> list[str]:
    """Нормализует список тегов, отбрасывает невалидные, убирает дубликаты (порядок сохраняется)."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in raw_tags:
        normalized = normalize_tag(raw, synonyms)
        if (
            normalized
            and normalized not in seen
            and normalized != (normalize_area(area) if area else None)
        ):
            seen.add(normalized)
            result.append(normalized)
            if limit is not None and len(result) == limit:
                break
    return result
