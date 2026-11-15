"""Human-maintained areas and spelling dictionary. No taxonomy tables required."""

AREA_LABELS = {
    "ai": "AI",
    "design": "Design",
    "development": "Development",
    "marketing": "Marketing",
    "product-business": "Product & Business",
    "other": "Other",
}
AREA_CHOICES = list(AREA_LABELS)
AREA_ALIASES = {
    "ии": "ai",
    "artificial intelligence": "ai",
    "дизайн": "design",
    "coding": "development",
    "tech": "development",
    "dev": "development",
    "разработка": "development",
    "маркетинг": "marketing",
    "business": "product-business",
    "product": "product-business",
    "product & business": "product-business",
    "бизнес": "product-business",
    "продукт": "product-business",
    "другое": "other",
}
TAG_SYNONYMS = {
    **AREA_ALIASES,
    "нейросети": "ai",
    "нейросеть": "ai",
    "artificial-intelligence": "ai",
    "агент": "agents",
    "агенты": "agents",
    "ai-agents": "agents",
    "ai-agent": "agents",
    "agent": "agents",
    "ии-агенты": "agents",
    "агенты ии": "agents",
    "инструкция": "tutorial",
    "урок": "tutorial",
    "обучение": "tutorial",
    "гайд": "tutorial",
    "guide": "tutorial",
    "tutorials": "tutorial",
    "кейс": "case-study",
    "кейсы": "case-study",
    "case study": "case-study",
    "онбординг": "onboarding",
    "мобильный": "mobile",
    "мобильные": "mobile",
    "деплой": "deployment",
    "развертывание": "deployment",
    "deploy": "deployment",
    "postgres": "postgresql",
    "постгрес": "postgresql",
    "постгресql": "postgresql",
    "автоматизация": "automation",
    "автоматизации": "automation",
    "промпты": "prompting",
    "промпт": "prompting",
    "prompts": "prompting",
    "поиск": "search",
    "новости": "news",
    "инструменты": "tools",
    "tool": "tools",
    "дизайн-система": "design-systems",
    "design-system": "design-systems",
    "design systems": "design-systems",
    "дизайн системы": "design-systems",
    "типографика": "typography",
    "брендинг": "branding",
    "исследования": "research",
    "безопасность": "security",
    "аналитика": "analytics",
    "контент": "content",
    "ai радар": "ai radar",
    "ии радар": "ai radar",
}
SEED_TAGS = [
    "agents",
    "n8n",
    "automation",
    "tutorial",
    "case-study",
    "onboarding",
    "mobile",
    "postgresql",
    "deployment",
    "prompting",
    "rag",
    "llm",
    "research",
    "branding",
    "design-systems",
    "typography",
    "security",
    "analytics",
    "content",
    "search",
    "news",
]
MAX_TAGS = 4


def normalize_area(raw: str | None) -> str:
    value = (raw or "").strip().casefold().replace("ё", "е")
    value = AREA_ALIASES.get(value, value)
    return value if value in AREA_LABELS else "other"


def searchable_text(value: str) -> str:
    """Expand known Russian/English aliases without interpreting arbitrary user text."""
    import re

    folded = value.casefold().replace("ё", "е")
    expanded = folded
    for alias, canonical in sorted(TAG_SYNONYMS.items(), key=lambda item: -len(item[0])):
        expanded = re.sub(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", canonical, expanded)
    return expanded.replace("-", " ")


def matches_query(query: str, content: str) -> bool:
    import re

    words = re.findall(r"\w+", searchable_text(query))
    haystack = searchable_text(content)
    return all(word in haystack for word in words)
