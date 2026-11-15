"""Evidence-based prose for report sections; classifications remain AI estimates."""

from collections import Counter

LABELS = {
    "bold_claim": "смелое утверждение",
    "none": "без отдельного приёма",
    "rhetorical_question": "риторический вопрос",
    "number_stat": "число или статистика",
    "personal_anecdote": "личная история",
    "scene_setting": "описание ситуации",
    "quote": "цитата",
    "direct_address": "прямое обращение",
    "cta_question": "вопрос к читателю",
    "cta_link": "призыв перейти по ссылке",
    "open_loop": "открытый вопрос или продолжение",
    "summary": "подведение итога",
    "provocative_statement": "провокационное утверждение",
    "bullet_list": "маркированный список",
    "numbered_list": "нумерованный список",
    "mixed": "смешанная структура",
    "single_block": "единый блок",
    "story_arc": "история",
    "argument_chain": "цепочка аргументов",
}


def ground_sections(sections, metrics, analyses, profile):
    n = len(analyses)

    def distribution(field):
        counts = Counter(getattr(a, field) for a in analyses)
        return (
            "; ".join(f"{LABELS.get(k, k)} — {v}/{n} ({v/n:.0%})" for k, v in counts.most_common())
            if n
            else "Нет классификаций."
        )

    sections.structure.opening_moves = (
        "Классификация начала постов ИИ: " + distribution("hook_type") + "."
    )
    sections.structure.closing_moves = (
        "Классификация завершения постов ИИ: " + distribution("close_type") + "."
    )
    sections.structure.structural_dna = (
        "Классификация структуры ИИ: "
        + distribution("body_structure")
        + f". Отдельная текстовая эвристика обнаружила списки в {metrics.list_post_ratio:.0%} постов; её правила отличаются от классификации ИИ."
    )
    sections.structure.rhythm_analysis = f"Короткие предложения: {metrics.short_sentence_ratio:.1%}; длинные: {metrics.long_sentence_ratio:.1%}. Разброс длины предложений: {metrics.slv:.2f} слова (стандартное отклонение). Rhythm — условный индекс max(0, 100 − 4 × разброс), ограниченный диапазоном 0–100. Ноль означает достижение нижней границы формулы. URL исключены из слов. Предложения разделяются завершающими знаками (. ! ? …), а не абзацами или пунктами списка. Текст без завершающего знака учитывается как одно предложение. Сокращения, инициалы и десятичные числа защищены от разбиения; слова через дефис считаются одним словом. Средняя длина — число слов в предложениях поста, делённое на число предложений. Влияние на чтение не измерялось."
    sections.summary.successful_formats = (
        "Частота форматов: "
        + distribution("body_structure")
        + ". Сравнение эффективности форматов не проводилось."
    )
    sections.summary.tone_of_voice = "Интерпретация ИИ: " + profile.tone_of_voice
    words = ", ".join(str(item.get("word", "")) for item in metrics.top_words[:10])
    sections.content.lexical_profile = "Частые слова по текстовой статистике: " + words + "."
    sections.content.rhetoric_strategy = "Риторические приёмы описаны классификациями начала и завершения постов. Их влияние на убеждение аудитории не измерялось."
    sections.content.engagement_patterns = "Вопросы и призывы к действию отражены в распределении завершений. Данных о кликах и ответах читателей для оценки эффекта нет."
    sections.content.content_strategy = (
        "Темы и их доли на графике — оценка ИИ по выборке, а не точный подсчёт публикаций по темам."
    )
    sections.insights.hidden_patterns = []
    sections.insights.under_the_hood.cognitive_patterns = (
        "По текстам нельзя надёжно установить мышление или намерения автора."
    )
    sections.insights.under_the_hood.taboos = []
    sections.insights.recommendations = [
        "Гипотеза для проверки: сравнить два формата на сопоставимых темах и измерить просмотры, реакции и ответы через одинаковый срок после публикации."
    ]
    return sections
