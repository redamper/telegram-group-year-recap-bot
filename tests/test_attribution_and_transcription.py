"""Tests for TikArchive downloader-bot attribution, Whisper voice/video transcription binding, and Ukrainian infographics."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from PIL import Image

from app.analytics import compute_year_analytics
from app.bot import TelegramBotManager
from app.database import Database
from app.importer import import_telegram_export, import_telegram_export_folder
from app.infographics import generate_infographics, resolve_infographic_locale
from app.transcriber import transcriber


def test_tikarchive_downloader_bot_attribution_in_export(tmp_path):
    """When a member posts a TikTok/Reels link and TikArchive sends the video right after,
    the video must be attributed to that member instead of the link."""
    db = Database(tmp_path / "tik.db")

    export = {
        "name": "Друзі та Меми",
        "type": "private_supergroup",
        "id": 555001,
        "messages": [
            # Case 1: Pure link followed 5 seconds later by TikArchive video
            {
                "id": 100,
                "type": "message",
                "date_unixtime": "1770000000",
                "from": "Олександр",
                "from_id": "user_oleksandr",
                "text": "https://vm.tiktok.com/ZM6abc123/",
            },
            {
                "id": 101,
                "type": "message",
                "date_unixtime": "1770000005",
                "from": "TikArchive 🇺🇦 | TikTok Downloader",
                "from_id": "user_tikarchive",
                "media_type": "video_file",
                "text": "Downloaded by @TikArchiveBot",
            },
            # Case 2: Link with human commentary followed by TikArchive video reply
            {
                "id": 102,
                "type": "message",
                "date_unixtime": "1770000100",
                "from": "Марія",
                "from_id": "user_maria",
                "text": "Ахах гляньте це https://www.instagram.com/reel/Cx12345/",
            },
            {
                "id": 103,
                "type": "message",
                "date_unixtime": "1770000104",
                "from": "TikArchive 🇺🇦 | TikTok Downloader",
                "from_id": "user_tikarchive",
                "media_type": "video_file",
                "reply_to_message_id": 102,
                "text": "",
            },
            # Case 3: Bot status text message should be ignored completely
            {
                "id": 104,
                "type": "message",
                "date_unixtime": "1770000110",
                "from": "TikArchive 🇺🇦 | TikTok Downloader",
                "from_id": "user_tikarchive",
                "text": "⏳ Завантажую відео...",
            },
        ],
    }

    res = import_telegram_export(db, json.dumps(export).encode("utf-8"))
    assert res["downloader_bot_attributed"] == 2
    assert res["total_messages_imported"] == 2

    msgs = db.get_messages_for_year(555001, 2026)
    assert len(msgs) == 2

    # Zero messages attributed to TikArchive
    assert all("TikArchive" not in m["user_display_name"] for m in msgs)

    # Oleksandr's pure link was replaced by a video with empty text (no link counted!)
    m0 = msgs[0]
    assert m0["user_id"] == "user_oleksandr"
    assert m0["message_type"] == "video"
    assert m0["text"] == ""

    # Maria's commentary was preserved, URL stripped, and counted as a video!
    m1 = msgs[1]
    assert m1["user_id"] == "user_maria"
    assert m1["message_type"] == "video"
    assert m1["text"] == "Ахах гляньте це"

    analytics = compute_year_analytics(db, 555001, year=2026)
    assert analytics["overview"]["active_members"] == 2
    oleks = next(m for m in analytics["members"] if m["user_id"] == "user_oleksandr")
    assert oleks["video_count"] == 1
    assert oleks["link_count"] == 0


def test_folder_import_transcribes_voice_and_video_notes_bound_to_sender(tmp_path):
    """Voice and round video transcripts must be bound to the exact member who sent them."""
    db = Database(tmp_path / "voice.db")
    export_dir = tmp_path / "ChatExport"
    (export_dir / "voice_messages").mkdir(parents=True)
    (export_dir / "round_video_messages").mkdir(parents=True)

    voice_file = export_dir / "voice_messages" / "audio_1.ogg"
    video_note_file = export_dir / "round_video_messages" / "round_1.mp4"
    voice_file.write_bytes(b"fake-ogg-audio")
    video_note_file.write_bytes(b"fake-mp4-video")

    export = {
        "name": "Київський Чат",
        "type": "private_supergroup",
        "id": 777001,
        "messages": [
            {
                "id": 1,
                "type": "message",
                "date_unixtime": "1770001000",
                "from": "Денис",
                "from_id": "user_denis",
                "media_type": "voice_message",
                "file": "voice_messages/audio_1.ogg",
                "text": "",
            },
            {
                "id": 2,
                "type": "message",
                "date_unixtime": "1770001060",
                "from": "Олена",
                "from_id": "user_olena",
                "media_type": "video_message",
                "file": "round_video_messages/round_1.mp4",
                "text": "Дивіться де я",
            },
        ],
    }
    (export_dir / "result.json").write_text(json.dumps(export), encoding="utf-8")

    def fake_transcribe(path, cfg):
        if str(path).endswith("audio_1.ogg"):
            return "Привіт усім, сьогодні збираємося на каву!"
        return "Я вже на місці біля метро"

    with (
        patch.object(transcriber, "is_available", return_value=True),
        patch.object(transcriber, "transcribe_file", side_effect=fake_transcribe),
    ):
        res = import_telegram_export_folder(db, export_dir, transcribe_media=True)

    assert res["transcribed_count"] == 2
    msgs = db.get_messages_for_year(777001, 2026)
    assert len(msgs) == 2

    assert msgs[0]["user_display_name"] == "Денис"
    assert "Привіт усім, сьогодні збираємося на каву!" in msgs[0]["text"]
    assert msgs[0]["text"].startswith("[Voice]")

    assert msgs[1]["user_display_name"] == "Олена"
    assert "Дивіться де я" in msgs[1]["text"]
    assert "[Video Note] Я вже на місці біля метро" in msgs[1]["text"]

    # Also test Ukrainian infographic generation & auto-detection on this Ukrainian chat
    analytics = compute_year_analytics(db, 777001, year=2026)
    assert resolve_infographic_locale(analytics, "auto") == "uk"
    cards = generate_infographics(analytics, tmp_path, language="Ukrainian")
    assert len(cards) == 4
    assert all(c["locale"] == "uk" for c in cards)
    assert cards[0]["title"] == "Рік у цифрах"
    for c in cards:
        p = tmp_path / "infographics" / "777001_2026" / c["filename"]
        with Image.open(p) as im:
            assert im.size == (1080, 1350)


@pytest.mark.asyncio
async def test_live_bot_tikarchive_attribution(tmp_path):
    """Live Telegram bot replaces human link with TikArchive video attributed to the human."""
    db = Database(tmp_path / "live_tik.db")
    bot = TelegramBotManager(db, AsyncMock())

    chat = SimpleNamespace(id=-1004242, title="Live Group", type="supergroup")

    # 1. Human posts TikTok link
    human = SimpleNamespace(id=111, full_name="Тарас", username="taras_ua", is_bot=False)
    human_msg = SimpleNamespace(
        message_id=50,
        text="https://vm.tiktok.com/ZM999/",
        caption=None,
        voice=None,
        video_note=None,
        sticker=None,
        animation=None,
        photo=None,
        video=None,
        document=None,
        reply_to_message=None,
        forward_origin=None,
        date=datetime(2026, 5, 1, 14, 0, 0, tzinfo=timezone.utc),
    )
    upd1 = SimpleNamespace(effective_message=human_msg, effective_chat=chat, effective_user=human)
    await bot._on_group_message(upd1, None)

    # 2. TikArchive bot posts downloaded video 4 seconds later
    tik_bot = SimpleNamespace(
        id=999999,
        full_name="TikArchive 🇺🇦 | TikTok Downloader",
        username="TikArchiveBot",
        is_bot=True,
    )
    bot_msg = SimpleNamespace(
        message_id=51,
        text=None,
        caption="@TikArchiveBot",
        voice=None,
        video_note=None,
        sticker=None,
        animation=None,
        photo=None,
        video=SimpleNamespace(file_size=1024),
        document=None,
        reply_to_message=None,
        forward_origin=None,
        date=datetime(2026, 5, 1, 14, 0, 4, tzinfo=timezone.utc),
    )
    upd2 = SimpleNamespace(effective_message=bot_msg, effective_chat=chat, effective_user=tik_bot)
    await bot._on_group_message(upd2, None)

    msgs = db.get_messages_for_year(-1004242, 2026)
    assert len(msgs) == 1
    assert msgs[0]["user_id"] == "111"
    assert msgs[0]["user_display_name"] == "Тарас"
    assert msgs[0]["message_type"] == "video"
    assert msgs[0]["text"] == ""
