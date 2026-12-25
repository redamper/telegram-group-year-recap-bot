"""Tests for Telegram Desktop JSON export importer and demo group generator."""

import json

from app.analytics import compute_year_analytics
from app.database import Database
from app.importer import generate_demo_group, import_telegram_export


def test_import_telegram_desktop_json_and_dedup(tmp_path):
    db = Database(tmp_path / "import.db")
    sample_export = {
        "name": "Dev Squad",
        "type": "private_supergroup",
        "id": 987654321,
        "messages": [
            {
                "id": 10,
                "type": "service",
                "date": "2026-01-01T00:00:00",
                "actor": "Alex",
                "action": "create_group",
            },
            {
                "id": 11,
                "type": "message",
                "date": "2026-02-10T12:00:00",
                "date_unixtime": "1770724800",
                "from": "Alex",
                "from_id": "user101",
                "text": [
                    "Check this out ",
                    {"type": "link", "text": "https://ollama.com"},
                ],
                "reactions": [{"emoji": "🔥", "count": 4}],
            },
            {
                "id": 12,
                "type": "message",
                "date": "2026-02-10T12:05:00",
                "date_unixtime": "1770725100",
                "from": "Maya",
                "from_id": "user102",
                "media_type": "voice_message",
                "reply_to_message_id": 11,
                "text": "",
            },
            {
                "id": 13,
                "type": "message",
                "date": "2025-11-01T12:00:00",
                "from": "Maya",
                "from_id": "user102",
                "text": "Old 2025 message",
            },
        ],
    }

    raw = json.dumps(sample_export).encode("utf-8")
    res = import_telegram_export(db, raw, year_filter=2026)
    assert res["total_messages_imported"] == 2

    # Re-importing same file should deduplicate cleanly
    res2 = import_telegram_export(db, raw, year_filter=2026)
    assert res2["total_messages_imported"] == 2

    msgs = db.get_messages_for_year(987654321, 2026)
    assert len(msgs) == 2
    assert "https://ollama.com" in msgs[0]["text"]
    assert msgs[0]["reactions_count"] == 4
    assert msgs[1]["message_type"] == "voice"


def test_generate_demo_group(tmp_path):
    db = Database(tmp_path / "demo.db")
    res = generate_demo_group(db, year=2026)
    assert res["messages_created"] > 300

    analytics = compute_year_analytics(db, res["chat_id"], year=2026)
    assert analytics["overview"]["active_members"] == 7
    assert len(analytics["awards_preview"]) >= 6
    assert len(analytics["notable_messages"]) > 10
