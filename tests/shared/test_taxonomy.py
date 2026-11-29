from shared.tag_normalizer import normalize_tags
from shared.taxonomy import AREA_CHOICES, matches_query, normalize_area


def test_fixed_areas_and_legacy_aliases():
    assert AREA_CHOICES == ["ai", "design", "development", "marketing", "product-business", "other"]
    assert normalize_area("coding") == normalize_area("Разработка") == "development"
    assert normalize_area("Product & Business") == "product-business"
    assert normalize_area("invented-category") == "other"


def test_four_specific_tags_no_duplicate_area():
    assert normalize_tags(
        ["AI", "агенты", "ai-agents", "гайд", "n8n", "автоматизация", "extra"], area="ai"
    ) == ["agents", "tutorial", "n8n", "automation"]
    assert normalize_tags(["dev", "postgres", "деплой"], area="coding") == [
        "postgresql",
        "deployment",
    ]


def test_search_understands_known_russian_aliases():
    assert matches_query("агенты инструкция", "agents tutorial n8n")
    assert matches_query("дизайн системы", "design-systems typography")
    assert not matches_query("агенты postgres", "agents tutorial n8n")


def test_filter_tags_are_not_silently_capped():
    assert len(normalize_tags(["agents", "tutorial", "n8n", "mobile", "search"], limit=None)) == 5
