"""Tests for prompt builder, default categories, and Telegram message splitting."""

from app.bot import split_telegram_text
from app.prompts import (
    DEFAULT_SYSTEM_PROMPT,
    PROMPT_PRESETS,
    build_effective_system_prompt,
    get_default_categories,
    resolve_member_nickname,
)


def test_default_categories_and_effective_prompt():
    cats = get_default_categories()
    assert len(cats) >= 10
    assert "roast" in PROMPT_PRESETS
    assert "wholesome" in PROMPT_PRESETS

    gone = next((c for c in cats if c["id"] == "gone_not_forgotten"), None)
    assert gone is not None
    assert gone["title"] == "Gone, but not forgotten"
    assert gone["title_uk"] == "Пішли, але не забуті"

    # Disable one category and verify it is omitted
    cats[0]["enabled"] = False
    disabled_title = cats[0]["title"]
    enabled_title = cats[1]["title"]

    effective = build_effective_system_prompt(DEFAULT_SYSTEM_PROMPT, cats, language="Ukrainian")
    assert disabled_title not in effective
    assert enabled_title in effective
    assert "Ukrainian" in effective
    assert "Пішли, але не забуті" in effective
    assert "Дімон" in effective
    assert "Даня" in effective
    assert "Агуша" in effective


def test_member_nickname_resolution():
    assert resolve_member_nickname("Діма Мавросаус") == "Дімон"
    assert resolve_member_nickname("діма мавросаус") == "Дімон"
    assert resolve_member_nickname("Данило") == "Даня"
    assert resolve_member_nickname("Андрій") == "Агуша"
    assert resolve_member_nickname("Олена") == "Олена"


def test_split_telegram_text_chunks_cleanly():
    long_text = "\n\n".join([f"Paragraph {i}: " + ("word " * 120) for i in range(15)])
    chunks = split_telegram_text(long_text, max_len=1000)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
