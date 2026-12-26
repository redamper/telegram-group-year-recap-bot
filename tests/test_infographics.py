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
    assert len(cards) == 4

    expected_ids = ["overview", "activity", "leaderboard", "awards"]
    assert [c["id"] for c in cards] == expected_ids

    paths = resolve_infographic_paths(tmp_path, demo["chat_id"], 2026, expected_ids)
    assert len(paths) == 4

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

        # Generate 4 PNG cards
        r = client.post(f"/api/chats/{chat_id}/infographics", json={"year": 2026})
        assert r.status_code == 200
        images = r.json()["images"]
        assert len(images) == 4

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
