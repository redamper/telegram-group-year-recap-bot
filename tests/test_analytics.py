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


def test_kicked_members_nicknames_and_podiums(tmp_path):
    import json
    from app.importer import import_telegram_export

    db = Database(tmp_path / "kicked.db")
    export = {
        "name": "Свої Люди",
        "type": "private_supergroup",
        "id": 888001,
        "messages": [
            {
                "id": 1,
                "type": "message",
                "date_unixtime": "1770000000",
                "from": "Діма Мавросаус",
                "from_id": "u_dima",
                "text": "Всім привіт у новому році!",
            },
            {
                "id": 2,
                "type": "message",
                "date_unixtime": "1770000010",
                "from": "Діма Мавросаус",
                "from_id": "u_dima",
                "text": "Як справи народ?",
            },
            {
                "id": 3,
                "type": "message",
                "date_unixtime": "1770000020",
                "from": "Данило",
                "from_id": "u_danya",
                "text": "Норм, тримаємось",
            },
            {
                "id": 4,
                "type": "message",
                "date_unixtime": "1770000030",
                "from": "Андрій",
                "from_id": "u_andriy",
                "text": "Погнали в катку",
            },
            # Kicked event: admin kicks Андрій twice and Данило once
            {
                "id": 5,
                "type": "service",
                "date_unixtime": "1770100000",
                "actor": "Діма Мавросаус",
                "actor_id": "u_dima",
                "action": "remove_members",
                "members": ["Андрій"],
            },
            {
                "id": 6,
                "type": "service",
                "date_unixtime": "1770200000",
                "actor": "Діма Мавросаус",
                "actor_id": "u_dima",
                "action": "remove_members",
                "members": ["Андрій"],
            },
            {
                "id": 7,
                "type": "service",
                "date_unixtime": "1770300000",
                "actor": "Діма Мавросаус",
                "actor_id": "u_dima",
                "action": "remove_members",
                "members": ["Данило"],
            },
            # Self-leave (actor == member) should NOT count as kicked
            {
                "id": 8,
                "type": "service",
                "date_unixtime": "1770400000",
                "actor": "Олег",
                "actor_id": "u_oleg",
                "action": "remove_members",
                "members": ["Олег"],
            },
        ],
    }

    res = import_telegram_export(db, json.dumps(export).encode("utf-8"), year_filter=2026)
    assert res["chats"][0]["kicked_events_imported"] == 3

    analytics = compute_year_analytics(db, 888001, year=2026)
    names = [m["display_name"] for m in analytics["members"]]
    assert "Дімон" in names
    assert "Даня" in names
    assert "Агуша" in names
    assert "Діма Мавросаус" not in names

    # Check Gold / Silver / Bronze podium on Main Character
    mvp = next(a for a in analytics["awards_preview"] if a["id"] == "main_character")
    assert len(mvp["podium"]) == 3
    assert [p["medal"] for p in mvp["podium"]] == ["gold", "silver", "bronze"]
    assert mvp["podium"][0]["name"] == "Дімон"

    # Check Gone, but not forgotten award & kicked_members
    assert len(analytics["kicked_members"]) == 2
    assert analytics["kicked_members"][0]["display_name"] == "Агуша"
    assert analytics["kicked_members"][0]["kicked_count"] == 2
    assert analytics["kicked_members"][0]["kicked_by"] == ["Дімон"]

    gone = next(a for a in analytics["awards_preview"] if a["id"] == "gone_not_forgotten")
    assert gone["winner"] == "Агуша"
    assert len(gone["podium"]) == 2

    digest = format_analytics_for_llm(analytics)
    assert "Пішли, але не забуті" in digest
    assert "Агуша" in digest
    assert "Дімон" in digest
    assert "🥇" in digest and "🥈" in digest and "🥉" in digest
