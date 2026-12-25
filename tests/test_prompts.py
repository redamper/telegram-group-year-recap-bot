"""Tests for prompt builder, default categories, and Telegram message splitting."""

from app.bot import split_telegram_text
from app.prompts import (
    DEFAULT_SYSTEM_PROMPT,
    PROMPT_PRESETS,
    build_effective_system_prompt,
    get_default_categories,
)


def test_default_categories_and_effective_prompt():
    cats = get_default_categories()
    assert len(cats) >= 10
    assert "roast" in PROMPT_PRESETS
    assert "wholesome" in PROMPT_PRESETS

    # Disable one category and verify it is omitted
    cats[0]["enabled"] = False
    disabled_title = cats[0]["title"]
    enabled_title = cats[1]["title"]

    effective = build_effective_system_prompt(DEFAULT_SYSTEM_PROMPT, cats, language="Ukrainian")
    assert disabled_title not in effective
    assert enabled_title in effective
    assert "Ukrainian" in effective


def test_split_telegram_text_chunks_cleanly():
    long_text = "\n\n".join([f"Paragraph {i}: " + ("word " * 120) for i in range(15)])
    chunks = split_telegram_text(long_text, max_len=1000)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
