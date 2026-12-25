"""Tests for Jan 1st calendar-year analytics engine and LLM digest formatting."""

from datetime import datetime, timezone

from app.analytics import compute_year_analytics, format_analytics_for_llm
from app.database import Database


def test_jan_first_filtering_and_member_metrics(tmp_path):
    db = Database(tmp_path / "test.db")
    chat_id = -100123456

    # Previous year message (Dec 31, 2025) - MUST be excluded from 2026 recap
    db.save_message(
        chat_id=chat_id,
        message_id=1,
        user_id="u1",
        user_display_name="Alice",
        username="alice",
        text="Happy early new year from 2025",
        message_type="text",
        sent_at=datetime(2025, 12, 31, 23, 59, 0, tzinfo=timezone.utc),
        chat_title="Test Crew",
    )

    # Jan 1, 2026 02:30 UTC (Night owl + CAPS)
    db.save_message(
        chat_id=chat_id,
        message_id=2,
        user_id="u1",
        user_display_name="Alice",
        username="alice",
        text="HAPPY NEW YEAR EVERYONE!! https://example.com 🔥",
        message_type="text",
        sent_at=datetime(2026, 1, 1, 2, 30, 0, tzinfo=timezone.utc),
        chat_title="Test Crew",
    )

    # Burst messages by Alice
    db.save_message(
        chat_id=chat_id,
        message_id=3,
        user_id="u1",
        user_display_name="Alice",
        username="alice",
        text="wait one more thing",
        message_type="text",
        sent_at=datetime(2026, 1, 1, 2, 31, 0, tzinfo=timezone.utc),
    )
    db.save_message(
        chat_id=chat_id,
        message_id=4,
        user_id="u1",
        user_display_name="Alice",
        username="alice",
        text="seriously haha 😂",
        message_type="text",
        sent_at=datetime(2026, 1, 1, 2, 32, 0, tzinfo=timezone.utc),
    )

    # Bob sends a voice note replying to Alice
    db.save_message(
        chat_id=chat_id,
        message_id=5,
        user_id="u2",
        user_display_name="Bob",
        username="bob",
        text="",
        message_type="voice",
        reply_to_message_id=2,
        sent_at=datetime(2026, 3, 15, 14, 0, 0, tzinfo=timezone.utc),
    )

    # Charlie sends a sticker
    db.save_message(
        chat_id=chat_id,
        message_id=6,
        user_id="u3",
        user_display_name="Charlie",
        username=None,
        text="",
        message_type="sticker",
        media_emoji="💀",
        sent_at=datetime(2026, 6, 10, 18, 0, 0, tzinfo=timezone.utc),
    )

    analytics = compute_year_analytics(db, chat_id, year=2026)

    assert analytics["overview"]["total_messages"] == 5
    assert analytics["overview"]["active_members"] == 3
    assert analytics["period_start"] == "2026-01-01"

    alice = next(m for m in analytics["members"] if m["user_id"] == "u1")
    bob = next(m for m in analytics["members"] if m["user_id"] == "u2")
    charlie = next(m for m in analytics["members"] if m["user_id"] == "u3")

    assert alice["message_count"] == 3
    assert alice["night_owl_count"] == 3
    assert alice["caps_count"] == 1
    assert alice["link_count"] == 1
    assert alice["longest_burst"] == 3
    assert alice["replies_received"] == 1

    assert bob["podcast_total"] == 1
    assert charlie["meme_total"] == 1
    assert "💀" in charlie["top_emojis"]

    digest = format_analytics_for_llm(analytics)
    assert "Test Crew" in digest
    assert "Alice" in digest
    assert "HAPPY NEW YEAR EVERYONE" in digest
