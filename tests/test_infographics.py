"""Tests for PNG infographic generation, serving, and reviewed Telegram album sending."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app.analytics import compute_year_analytics
from app.database import Database
from app.importer import generate_demo_group
from app.infographics import (
    FONTS_DIR,
    PAPER_DARK,
    generate_infographics,
    resolve_infographic_paths,
)
from app.main import create_app


def test_bundled_ofl_fonts_exist():
    expected_files = [
        FONTS_DIR / "unbounded" / "Unbounded.ttf",
        FONTS_DIR / "unbounded" / "OFL.txt",
        FONTS_DIR / "ibm-plex-sans" / "IBMPlexSans.ttf",
        FONTS_DIR / "ibm-plex-sans" / "OFL.txt",
        FONTS_DIR / "ibm-plex-mono" / "IBMPlexMono-Regular.ttf",
        FONTS_DIR / "ibm-plex-mono" / "IBMPlexMono-SemiBold.ttf",
        FONTS_DIR / "ibm-plex-mono" / "OFL.txt",
    ]
    for fp in expected_files:
        assert fp.is_file(), f"Missing bundled font asset: {fp}"


def test_generate_infographics_creates_valid_pngs(tmp_path):
    db = Database(tmp_path / "info.db")
    demo = generate_demo_group(db, year=2026)
    analytics = compute_year_analytics(db, demo["chat_id"], year=2026)

    cards = generate_infographics(analytics, tmp_path)
    assert len(cards) == 5

    expected_ids = ["overview", "activity", "leaderboard", "awards", "themes"]
    assert [c["id"] for c in cards] == expected_ids

    paths = resolve_infographic_paths(tmp_path, demo["chat_id"], 2026, expected_ids)
    assert len(paths) == 5

    for p in paths:
        assert p.is_file()
        assert p.stat().st_size > 10_000
        with Image.open(p) as im:
            assert im.format == "PNG"
            assert im.size == (1080, 1350)
            # Matte editorial ground in all four corners (no neon glow blobs)
            for corner in ((4, 4), (1075, 4), (4, 1345), (1075, 1345)):
                assert im.getpixel(corner) == PAPER_DARK


def test_infographics_api_review_and_send_package(tmp_path):
    app = create_app(db_path=tmp_path / "api_info.db", auto_start_bot=False)

    with TestClient(app) as client:
        demo = client.post("/api/demo/load?year=2026").json()
        chat_id = demo["chat_id"]

        # Initially empty
        r = client.get(f"/api/chats/{chat_id}/infographics?year=2026")
        assert r.status_code == 200
        assert r.json()["images"] == []

        # Generate 5 PNG cards
        r = client.post(f"/api/chats/{chat_id}/infographics", json={"year": 2026})
        assert r.status_code == 200
        images = r.json()["images"]
        assert len(images) == 5

        # Verify each image URL serves a real PNG
        for img in images:
            resp = client.get(img["url"])
            assert resp.status_code == 200
            assert resp.headers["content-type"] == "image/png"
            assert resp.content[:8] == b"\x89PNG\r\n\x1a\n"

        # Verify reviewed package (selected 2 images + text) passes resolved PNG paths to bot
        with patch.object(
            app.state.ctx.bot,
            "send_recap_to_chat",
            new=AsyncMock(return_value={"images_sent": 2, "chunks_sent": 1}),
        ) as mocked_send:
            r = client.post(
                f"/api/chats/{chat_id}/send-recap",
                json={
                    "content": "# 2026 Recap\nReviewed and ready!",
                    "year": 2026,
                    "image_ids": ["overview", "awards"],
                },
            )
            assert r.status_code == 200
            body = r.json()
            assert body["sent"] is True
            assert body["images_sent"] == 2
            assert body["chunks_sent"] == 1

            assert mocked_send.await_count == 1
            kwargs = mocked_send.await_args.kwargs
            assert len(kwargs["image_paths"]) == 2
            assert all(p.is_file() for p in kwargs["image_paths"])


def test_end_to_end_remade_prompt_skills_nicknames_podiums_and_infographics(tmp_path):
    """Verify remade system prompt, nicknames, kicked members, podiums, skills, and editorial PNGs work together."""
    from pathlib import Path

    from app.analytics import format_analytics_for_llm
    from app.prompts import (
        DEFAULT_SYSTEM_PROMPT,
        build_effective_system_prompt,
        get_default_categories,
    )

    repo_root = Path(__file__).resolve().parent.parent
    for skill_file in (
        repo_root / ".agents" / "skills" / "design-taste-frontend" / "SKILL.md",
        repo_root / ".agents" / "skills" / "taste-copywriting" / "SKILL.md",
        repo_root / ".agents" / "skills" / "impeccable" / "SKILL.md",
        repo_root / "DESIGN.md",
    ):
        assert skill_file.is_file(), f"Missing skill/design asset: {skill_file}"

    # Verify remade system prompt in both English and Ukrainian
    cats = get_default_categories()
    eff_en = build_effective_system_prompt(DEFAULT_SYSTEM_PROMPT, cats, language="English")
    eff_uk = build_effective_system_prompt(DEFAULT_SYSTEM_PROMPT, cats, language="Ukrainian")

    for prompt_text in (eff_en, eff_uk):
        assert "Дімон" in prompt_text
        assert "Даня" in prompt_text
        assert "Агуша" in prompt_text
        assert "Gold" in prompt_text and "Silver" in prompt_text and "Bronze" in prompt_text

    assert "Gone, but not forgotten" in eff_en
    assert "Пішли, але не забуті" in eff_uk

    # Build a realistic chat with nicknamed members + kicked members and run analytics -> LLM payload -> EN/UK PNGs
    from datetime import datetime, timezone

    db = Database(tmp_path / "e2e.db")
    chat_id = -100555111
    db.upsert_chat(chat_id, "Чат Друзів")

    members = [
        ("u1", "Діма Мавросаус", 5),
        ("u2", "Данило", 3),
        ("u3", "Андрій", 2),
    ]
    msg_id = 1
    for uid, name, count in members:
        for i in range(count):
            db.save_message(
                chat_id=chat_id,
                message_id=msg_id,
                user_id=uid,
                user_display_name=name,
                username=None,
                text=f"Привіт усім, повідомлення номер {msg_id}",
                message_type="text",
                sent_at=datetime(2026, 3, 10 + i, 12, 0, tzinfo=timezone.utc),
                chat_title="Чат Друзів",
            )
            msg_id += 1

    db.save_chat_event(
        chat_id=chat_id,
        message_id=900,
        event_type="kicked",
        target_name="Андрій",
        target_user_id="u3",
        actor_name="Діма Мавросаус",
        actor_user_id="u1",
        sent_at=datetime(2026, 6, 1, 15, 0, tzinfo=timezone.utc),
        chat_title="Чат Друзів",
    )

    analytics = compute_year_analytics(db, chat_id, year=2026)
    llm_payload = format_analytics_for_llm(analytics)
    assert "Дімон" in llm_payload
    assert "Даня" in llm_payload
    assert "Агуша" in llm_payload
    assert "Gone, but not forgotten" in llm_payload
    assert "🥇" in llm_payload and "🥈" in llm_payload and "🥉" in llm_payload

    for lang, expected_locale in (("English", "en"), ("Ukrainian", "uk")):
        out_dir = tmp_path / expected_locale
        cards = generate_infographics(analytics, out_dir, language=lang)
        assert len(cards) == 5
        assert all(c["locale"] == expected_locale for c in cards)
        for c in cards:
            fp = out_dir / "infographics" / f"{chat_id}_2026" / c["filename"]
            assert fp.is_file()
            with Image.open(fp) as im:
                assert im.size == (1080, 1350)
                assert im.getpixel((4, 4)) == PAPER_DARK


def test_discussed_themes_combines_text_voice_and_video(tmp_path):
    """Themes extractor and 05_themes.png aggregate text, voice transcripts, and video/video_note transcripts."""
    from datetime import datetime, timezone

    from app.analytics import format_analytics_for_llm

    db = Database(tmp_path / "themes.db")
    chat_id = -100777222
    db.upsert_chat(chat_id, "Київський Чат")

    samples = [
        ("text", "Хто йде на каву і піцу після роботи?"),
        ("voice", "[Voice] Я вже біля кав'ярні, замовляю каву та бургер"),
        ("video_note", "[Video Note] Дивіться яку смачну піцу принесли в кафе"),
        ("video", "[Video] Поїздка потягом до Львова і готель у Карпатах"),
        ("voice", "[Voice] Деплой на сервер пройшов без багів, реліз готовий"),
    ]
    for idx, (mtype, text) in enumerate(samples, start=1):
        db.save_message(
            chat_id=chat_id,
            message_id=idx,
            user_id="u1",
            user_display_name="Данило",
            username=None,
            text=text,
            message_type=mtype,
            sent_at=datetime(2026, 5, idx, 14, 0, tzinfo=timezone.utc),
            chat_title="Київський Чат",
        )

    analytics = compute_year_analytics(db, chat_id, year=2026)
    assert analytics["theme_sources"] == {"text": 1, "voice": 2, "video": 2, "total": 5}

    food = next(th for th in analytics["discussed_themes"] if th["id"] == "food_coffee")
    assert food["total_mentions"] == 3
    assert food["text_mentions"] == 1
    assert food["voice_mentions"] == 1
    assert food["video_mentions"] == 1

    travel = next(th for th in analytics["discussed_themes"] if th["id"] == "travel_places")
    assert travel["video_mentions"] == 1

    work = next(th for th in analytics["discussed_themes"] if th["id"] == "work_tech")
    assert work["voice_mentions"] == 1

    llm_summary = format_analytics_for_llm(analytics)
    assert "Most Discussed Themes" in llm_summary
    assert "Food, Coffee & Drinks" in llm_summary

    cards = generate_infographics(analytics, tmp_path, language="Ukrainian")
    themes_card = next(c for c in cards if c["id"] == "themes")
    assert themes_card["filename"] == "05_themes.png"
    assert themes_card["title"] == "Найобговорюваніші теми"
    fp = tmp_path / "infographics" / f"{chat_id}_2026" / "05_themes.png"
    assert fp.is_file()
    with Image.open(fp) as im:
        assert im.size == (1080, 1350)


