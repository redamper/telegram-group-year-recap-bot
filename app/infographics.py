"""Local Wrapped-style PNG infographic generator using Pillow (zero GPU VRAM needed)."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

CARD_WIDTH = 1080
CARD_HEIGHT = 1350

# Color palette (Dark Wrapped / Telegram obsidian theme)
BG_TOP = (11, 15, 25)
BG_BOTTOM = (19, 27, 48)
CARD_BG = (22, 31, 51)
CARD_BG_ALT = (16, 23, 40)
BORDER = (43, 58, 88)
TEXT_WHITE = (241, 245, 249)
TEXT_MUTED = (148, 163, 184)
PRIMARY = (99, 102, 241)
PRIMARY_LIGHT = (129, 140, 248)
ACCENT = (6, 182, 212)
ACCENT_LIGHT = (34, 211, 238)
AMBER = (245, 158, 11)
EMERALD = (16, 185, 129)
ROSE = (244, 63, 94)
VIOLET = (168, 85, 247)

AWARD_BADGES: dict[str, tuple[str, tuple[int, int, int]]] = {
    "main_character": ("MVP", AMBER),
    "night_owl": ("3 AM", VIOLET),
    "ghost_lurker": ("GHOST", TEXT_MUTED),
    "podcast_host": ("VOICE", ACCENT),
    "meme_lord": ("MEMES", EMERALD),
    "drama_instigator": ("DRAMA", ROSE),
    "caps_enthusiast": ("CAPS!", AMBER),
    "link_dumper": ("LINKS", PRIMARY_LIGHT),
    "monologue_king": ("BURST", ACCENT_LIGHT),
}

# Remove supplementary-plane emojis/symbols that standard TrueType fonts render as tofu boxes
_NON_BMP_RE = re.compile(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+")


def _clean_text(text: str) -> str:
    cleaned = _NON_BMP_RE.sub("", str(text or "")).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned or "—"


def _find_font_path(bold: bool = False) -> str | None:
    if bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:\\Windows\\Fonts\\segoeuib.ttf",
            "C:\\Windows\\Fonts\\arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:\\Windows\\Fonts\\segoeui.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _find_font_path(bold=bold)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: Any) -> float:
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> str:
    clean = _clean_text(text)
    if _text_width(draw, clean, font) <= max_width:
        return clean
    ellipsis = "..."
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _text_width(draw, clean[:mid].rstrip() + ellipsis, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (clean[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis


def _make_canvas(accent_color: tuple[int, int, int] = PRIMARY) -> Image.Image:
    """Create a smooth dark vertical gradient background with subtle top/bottom corner glow."""
    img = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), BG_TOP)
    draw = ImageDraw.Draw(img)

    # Vertical gradient
    for y in range(CARD_HEIGHT):
        ratio = y / CARD_HEIGHT
        r = int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * ratio)
        g = int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * ratio)
        b = int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * ratio)
        draw.line([(0, y), (CARD_WIDTH, y)], fill=(r, g, b))

    # Subtle translucent glow overlay
    overlay = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse(
        (CARD_WIDTH - 460, -180, CARD_WIDTH + 220, 480),
        fill=(accent_color[0], accent_color[1], accent_color[2], 42),
    )
    odraw.ellipse(
        (-220, CARD_HEIGHT - 460, 440, CARD_HEIGHT + 200),
        fill=(ACCENT[0], ACCENT[1], ACCENT[2], 32),
    )
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    return img


def _draw_header(
    draw: ImageDraw.ImageDraw,
    *,
    tag: str,
    title: str,
    chat_title: str,
    year: int,
    accent: tuple[int, int, int] = PRIMARY,
) -> int:
    """Draw consistent Wrapped-style header and return Y coordinate below header."""
    f_tag = _load_font(22, bold=True)
    f_year = _load_font(24, bold=True)
    f_title = _load_font(54, bold=True)
    f_sub = _load_font(28, bold=False)

    # Top pill tag
    tag_w = int(_text_width(draw, tag, f_tag)) + 40
    draw.rounded_rectangle((64, 58, 64 + tag_w, 102), radius=22, fill=accent)
    draw.text((84, 68), tag, fill=(255, 255, 255), font=f_tag)

    # Right year badge
    year_txt = f"{year} RECAP"
    yw = int(_text_width(draw, year_txt, f_year)) + 36
    draw.rounded_rectangle(
        (CARD_WIDTH - 64 - yw, 58, CARD_WIDTH - 64, 102),
        radius=22,
        fill=CARD_BG,
        outline=BORDER,
        width=2,
    )
    draw.text((CARD_WIDTH - 64 - yw + 18, 67), year_txt, fill=ACCENT_LIGHT, font=f_year)

    # Main title
    draw.text((64, 128), _fit_text(draw, title, f_title, CARD_WIDTH - 128), fill=TEXT_WHITE, font=f_title)

    # Group name subtitle
    sub = f"{_clean_text(chat_title)}  |  Jan 1 - Dec 31, {year}"
    draw.text((64, 200), _fit_text(draw, sub, f_sub, CARD_WIDTH - 128), fill=TEXT_MUTED, font=f_sub)

    # Divider line
    draw.line([(64, 252), (CARD_WIDTH - 64, 252)], fill=BORDER, width=2)
    return 284


def _draw_footer(draw: ImageDraw.ImageDraw, slide_num: int, total_slides: int) -> None:
    f_foot = _load_font(22, bold=False)
    draw.line([(64, CARD_HEIGHT - 84), (CARD_WIDTH - 64, CARD_HEIGHT - 84)], fill=BORDER, width=2)
    draw.text((64, CARD_HEIGHT - 62), "Telegram Group Year Recap  |  Local AI Analytics", fill=TEXT_MUTED, font=f_foot)
    page = f"{slide_num} / {total_slides}"
    pw = _text_width(draw, page, f_foot)
    draw.text((CARD_WIDTH - 64 - pw, CARD_HEIGHT - 62), page, fill=ACCENT_LIGHT, font=f_foot)


# ---- Card 1: Year Overview ----

def _render_overview_card(analytics: dict[str, Any], out_path: Path) -> None:
    img = _make_canvas(PRIMARY)
    draw = ImageDraw.Draw(img)
    ov = analytics["overview"]

    y = _draw_header(
        draw,
        tag="YEAR IN NUMBERS",
        title="The Big Picture",
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        accent=PRIMARY,
    )

    kpis = [
        ("TOTAL MESSAGES", f"{ov['total_messages']:,}", f"Avg {ov['avg_messages_per_active_day']} / active day", PRIMARY_LIGHT),
        ("TOTAL WORDS", f"{ov['total_words']:,}", "Typed since Jan 1st", ACCENT_LIGHT),
        ("ACTIVE MEMBERS", f"{ov['active_members']}", f"Across {ov['active_days']} active days", EMERALD),
        ("LONGEST STREAK", f"{ov['longest_streak_days']} days", "Consecutive days active", AMBER),
    ]

    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(62, bold=True)
    f_sub = _load_font(24, bold=False)

    col_w = (CARD_WIDTH - 128 - 28) // 2
    tile_h = 250

    for idx, (lbl, val, sub, color) in enumerate(kpis):
        col = idx % 2
        row = idx // 2
        x0 = 64 + col * (col_w + 28)
        y0 = y + row * (tile_h + 28)
        x1 = x0 + col_w
        y1 = y0 + tile_h

        draw.rounded_rectangle((x0, y0, x1, y1), radius=24, fill=CARD_BG, outline=BORDER, width=2)
        draw.rounded_rectangle((x0 + 28, y0 + 28, x0 + 36, y0 + 62), radius=4, fill=color)
        draw.text((x0 + 50, y0 + 32), lbl, fill=TEXT_MUTED, font=f_lbl)
        draw.text((x0 + 28, y0 + 88), _fit_text(draw, val, f_val, col_w - 56), fill=TEXT_WHITE, font=f_val)
        draw.text((x0 + 28, y0 + 186), _fit_text(draw, sub, f_sub, col_w - 56), fill=color, font=f_sub)

    # Bottom highlight banner
    by0 = y + 2 * (tile_h + 28) + 12
    by1 = CARD_HEIGHT - 120
    draw.rounded_rectangle((64, by0, CARD_WIDTH - 64, by1), radius=26, fill=CARD_BG_ALT, outline=BORDER, width=2)

    f_bh = _load_font(28, bold=True)
    f_bv = _load_font(34, bold=True)
    f_bs = _load_font(24, bold=False)

    draw.text((98, by0 + 30), "PEAK MOMENTS OF THE YEAR", fill=ACCENT_LIGHT, font=f_bh)

    busiest_day = ov.get("busiest_day")
    peak_month = ov.get("peak_month")
    busiest_hour = ov.get("busiest_hour")

    highlights = [
        ("Busiest Day", f"{busiest_day['date']}" if busiest_day else "—", f"{busiest_day['count']} messages" if busiest_day else ""),
        ("Peak Month", f"{peak_month['month']}" if peak_month else "—", f"{peak_month['count']} messages" if peak_month else ""),
        ("Peak Hour (UTC)", f"{busiest_hour['hour']}" if busiest_hour else "—", f"{busiest_hour['count']} messages" if busiest_hour else ""),
    ]

    hx_step = (CARD_WIDTH - 196) // 3
    for i, (h_lbl, h_val, h_sub) in enumerate(highlights):
        hx = 98 + i * hx_step
        draw.text((hx, by0 + 96), h_lbl, fill=TEXT_MUTED, font=f_bs)
        draw.text((hx, by0 + 136), h_val, fill=TEXT_WHITE, font=f_bv)
        draw.text((hx, by0 + 188), h_sub, fill=PRIMARY_LIGHT, font=f_bs)

    _draw_footer(draw, 1, 4)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 2: Activity Pulse (Monthly & Hourly Charts) ----

def _render_activity_card(analytics: dict[str, Any], out_path: Path) -> None:
    img = _make_canvas(ACCENT)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag="ACTIVITY PULSE",
        title="When The Chat Was Alive",
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        accent=ACCENT,
    )

    f_sec = _load_font(28, bold=True)
    f_lbl = _load_font(20, bold=False)
    f_val = _load_font(18, bold=True)

    # Panel 1: Monthly bar chart
    m_y0, m_y1 = y, y + 440
    draw.rounded_rectangle((64, m_y0, CARD_WIDTH - 64, m_y1), radius=24, fill=CARD_BG, outline=BORDER, width=2)
    draw.text((96, m_y0 + 26), "MONTHLY ACTIVITY (JAN - DEC)", fill=TEXT_WHITE, font=f_sec)

    months = analytics["monthly_activity"]
    max_m = max((m["count"] for m in months), default=1) or 1
    chart_x0, chart_x1 = 96, CARD_WIDTH - 96
    chart_top = m_y0 + 96
    chart_bottom = m_y1 - 66
    chart_h = chart_bottom - chart_top
    bar_gap = 14
    bar_w = (chart_x1 - chart_x0 - bar_gap * 11) // 12

    for i, m in enumerate(months):
        bx0 = chart_x0 + i * (bar_w + bar_gap)
        bx1 = bx0 + bar_w
        ratio = m["count"] / max_m
        bh = max(int(ratio * chart_h), 8 if m["count"] > 0 else 4)
        by0 = chart_bottom - bh

        color = ACCENT_LIGHT if m["count"] == max_m and max_m > 0 else PRIMARY
        draw.rounded_rectangle((bx0, by0, bx1, chart_bottom), radius=8, fill=color)

        if m["count"] > 0:
            v_txt = str(m["count"])
            vw = _text_width(draw, v_txt, f_val)
            draw.text((bx0 + (bar_w - vw) / 2, by0 - 26), v_txt, fill=TEXT_WHITE if color == ACCENT_LIGHT else TEXT_MUTED, font=f_val)

        lw = _text_width(draw, m["month"], f_lbl)
        draw.text((bx0 + (bar_w - lw) / 2, chart_bottom + 14), m["month"], fill=TEXT_MUTED, font=f_lbl)

    # Panel 2: Hourly 24h bar chart
    h_y0, h_y1 = m_y1 + 32, CARD_HEIGHT - 120
    draw.rounded_rectangle((64, h_y0, CARD_WIDTH - 64, h_y1), radius=24, fill=CARD_BG, outline=BORDER, width=2)
    draw.text((96, h_y0 + 26), "HOURLY RHYTHM (00:00 - 23:00 UTC)", fill=TEXT_WHITE, font=f_sec)

    hours = analytics["hourly_activity"]
    max_h = max((h["count"] for h in hours), default=1) or 1
    h_top = h_y0 + 96
    h_bottom = h_y1 - 74
    h_h = h_bottom - h_top
    h_gap = 8
    h_bar_w = (chart_x1 - chart_x0 - h_gap * 23) // 24

    for i, h in enumerate(hours):
        bx0 = chart_x0 + i * (h_bar_w + h_gap)
        bx1 = bx0 + h_bar_w
        ratio = h["count"] / max_h
        bh = max(int(ratio * h_h), 6 if h["count"] > 0 else 3)
        by0 = h_bottom - bh

        # Highlight night owl hours (00:00 - 04:59) in violet
        if 0 <= i < 5:
            color = VIOLET
        elif h["count"] == max_h and max_h > 0:
            color = AMBER
        else:
            color = ACCENT

        draw.rounded_rectangle((bx0, by0, bx1, h_bottom), radius=5, fill=color)
        if i % 3 == 0:
            lbl = f"{i:02d}"
            lw = _text_width(draw, lbl, f_lbl)
            draw.text((bx0 + (h_bar_w - lw) / 2, h_bottom + 14), lbl, fill=TEXT_MUTED, font=f_lbl)

    # Legend for 3AM hours
    f_leg = _load_font(20, bold=False)
    draw.rounded_rectangle((96, h_y1 - 36, 114, h_y1 - 18), radius=4, fill=VIOLET)
    draw.text((124, h_y1 - 40), "Night Owl Zone (00:00 - 05:00)", fill=TEXT_MUTED, font=f_leg)
    draw.rounded_rectangle((460, h_y1 - 36, 478, h_y1 - 18), radius=4, fill=AMBER)
    draw.text((488, h_y1 - 40), "Peak Hour", fill=TEXT_MUTED, font=f_leg)

    _draw_footer(draw, 2, 4)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 3: Top Contributors Leaderboard ----

def _render_leaderboard_card(analytics: dict[str, Any], out_path: Path) -> None:
    img = _make_canvas(VIOLET)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag="LEADERBOARD",
        title="Who Carried The Chat",
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        accent=VIOLET,
    )

    members = analytics["members"][:8]
    max_msgs = max((m["message_count"] for m in members), default=1) or 1

    f_rank = _load_font(28, bold=True)
    f_name = _load_font(28, bold=True)
    f_stat = _load_font(22, bold=True)
    f_meta = _load_font(20, bold=False)

    rank_colors = [AMBER, (203, 213, 225), (217, 119, 6)]
    row_h = 104
    gap = 14

    if not members:
        draw.text((64, y + 40), "No messages recorded for this year yet.", fill=TEXT_MUTED, font=f_name)
    else:
        for idx, m in enumerate(members):
            ry0 = y + idx * (row_h + gap)
            ry1 = ry0 + row_h
            draw.rounded_rectangle((64, ry0, CARD_WIDTH - 64, ry1), radius=18, fill=CARD_BG, outline=BORDER, width=2)

            # Rank badge
            r_col = rank_colors[idx] if idx < 3 else PRIMARY
            draw.rounded_rectangle((84, ry0 + 22, 144, ry0 + 82), radius=14, fill=r_col)
            r_txt = f"#{idx + 1}"
            rw = _text_width(draw, r_txt, f_rank)
            draw.text((84 + (60 - rw) / 2, ry0 + 34), r_txt, fill=(11, 15, 25) if idx < 3 else TEXT_WHITE, font=f_rank)

            # Name + count
            name_str = _fit_text(draw, m["display_name"], f_name, 460)
            draw.text((168, ry0 + 16), name_str, fill=TEXT_WHITE, font=f_name)

            count_str = f"{m['message_count']:,} msgs ({m['share_pct']}%)"
            cw = _text_width(draw, count_str, f_stat)
            draw.text((CARD_WIDTH - 88 - cw, ry0 + 20), count_str, fill=ACCENT_LIGHT, font=f_stat)

            # Proportional bar
            bar_x0 = 168
            bar_x1 = CARD_WIDTH - 88
            bar_y0 = ry0 + 58
            bar_y1 = ry0 + 72
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x1, bar_y1), radius=7, fill=CARD_BG_ALT)
            fill_w = max(int((bar_x1 - bar_x0) * (m["message_count"] / max_msgs)), 18)
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x0 + fill_w, bar_y1), radius=7, fill=r_col if idx < 3 else PRIMARY)

            # Sub-metrics line
            tags = [f"{m['word_count']:,} words"]
            if m.get("night_owl_count", 0) > 0:
                tags.append(f"3AM: {m['night_owl_count']}")
            if m.get("podcast_total", 0) > 0:
                tags.append(f"Voice: {m['podcast_total']}")
            if m.get("meme_total", 0) > 0:
                tags.append(f"Memes: {m['meme_total']}")
            if m.get("longest_burst", 0) >= 3:
                tags.append(f"Burst: {m['longest_burst']}")
            draw.text((168, ry0 + 76), _fit_text(draw, "  |  ".join(tags), f_meta, bar_x1 - bar_x0), fill=TEXT_MUTED, font=f_meta)

    _draw_footer(draw, 3, 4)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 4: Funny Category Awards ----

def _render_awards_card(analytics: dict[str, Any], out_path: Path) -> None:
    img = _make_canvas(AMBER)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag="HALL OF FAME",
        title="Funny Category Awards",
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        accent=AMBER,
    )

    awards = analytics.get("awards_preview", [])[:8]
    f_badge = _load_font(20, bold=True)
    f_title = _load_font(24, bold=True)
    f_winner = _load_font(34, bold=True)
    f_detail = _load_font(22, bold=False)

    col_w = (CARD_WIDTH - 128 - 24) // 2
    tile_h = 212
    gap_y = 22

    if not awards:
        draw.text((64, y + 40), "Not enough data yet for category awards.", fill=TEXT_MUTED, font=f_winner)
    else:
        for idx, award in enumerate(awards):
            col = idx % 2
            row = idx // 2
            x0 = 64 + col * (col_w + 24)
            y0 = y + row * (tile_h + gap_y)
            x1 = x0 + col_w
            y1 = y0 + tile_h

            badge_label, badge_color = AWARD_BADGES.get(award["id"], ("AWARD", PRIMARY_LIGHT))

            draw.rounded_rectangle((x0, y0, x1, y1), radius=22, fill=CARD_BG, outline=BORDER, width=2)

            # Badge pill
            bw = int(_text_width(draw, badge_label, f_badge)) + 28
            draw.rounded_rectangle((x0 + 24, y0 + 22, x0 + 24 + bw, y0 + 54), radius=14, fill=badge_color)
            draw.text((x0 + 38, y0 + 27), badge_label, fill=(11, 15, 25), font=f_badge)

            # Category title
            draw.text(
                (x0 + 24, y0 + 68),
                _fit_text(draw, award["title"], f_title, col_w - 48),
                fill=TEXT_MUTED,
                font=f_title,
            )

            # Winner name
            draw.text(
                (x0 + 24, y0 + 106),
                _fit_text(draw, award["winner"], f_winner, col_w - 48),
                fill=TEXT_WHITE,
                font=f_winner,
            )

            # Exact metric detail
            draw.text(
                (x0 + 24, y0 + 160),
                _fit_text(draw, award["detail"], f_detail, col_w - 48),
                fill=badge_color,
                font=f_detail,
            )

    _draw_footer(draw, 4, 4)
    img.save(out_path, format="PNG", optimize=True)


# ---- Public API ----

CARD_SPECS = [
    ("overview", "01_overview.png", "Year in Numbers", "Totals, streak, busiest day & peak hour", _render_overview_card),
    ("activity", "02_activity.png", "Activity Pulse", "Monthly (Jan–Dec) & hourly activity charts", _render_activity_card),
    ("leaderboard", "03_leaderboard.png", "Top Contributors", "Member leaderboard with message share & habits", _render_leaderboard_card),
    ("awards", "04_awards.png", "Funny Category Awards", "Hall of Fame award winners & exact stats", _render_awards_card),
]


def get_infographics_dir(base_data_dir: Path, chat_id: int, year: int) -> Path:
    return base_data_dir / "infographics" / f"{chat_id}_{year}"


def generate_infographics(
    analytics: dict[str, Any],
    base_data_dir: Path,
) -> list[dict[str, Any]]:
    """Generate all 4 Wrapped-style PNG infographic cards for a chat & year."""
    if analytics["overview"]["total_messages"] == 0:
        raise ValueError(
            f"No messages found for this group in {analytics['year']} (since Jan 1, {analytics['year']})."
        )

    chat_id = analytics["chat_id"]
    year = analytics["year"]
    out_dir = get_infographics_dir(base_data_dir, chat_id, year)
    out_dir.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    cache_bust = int(datetime.now(timezone.utc).timestamp())
    results: list[dict[str, Any]] = []

    for card_id, filename, title, subtitle, renderer in CARD_SPECS:
        file_path = out_dir / filename
        renderer(analytics, file_path)
        results.append(
            {
                "id": card_id,
                "filename": filename,
                "title": title,
                "subtitle": subtitle,
                "url": f"/api/infographics/{chat_id}/{year}/{filename}?v={cache_bust}",
                "width": CARD_WIDTH,
                "height": CARD_HEIGHT,
                "created_at": now_iso,
            }
        )

    return results


def list_existing_infographics(
    base_data_dir: Path,
    chat_id: int,
    year: int,
) -> list[dict[str, Any]]:
    """Return metadata for any already-generated infographic PNGs for a chat & year."""
    out_dir = get_infographics_dir(base_data_dir, chat_id, year)
    if not out_dir.exists():
        return []

    results: list[dict[str, Any]] = []
    for card_id, filename, title, subtitle, _ in CARD_SPECS:
        file_path = out_dir / filename
        if file_path.is_file():
            mtime = int(file_path.stat().st_mtime)
            results.append(
                {
                    "id": card_id,
                    "filename": filename,
                    "title": title,
                    "subtitle": subtitle,
                    "url": f"/api/infographics/{chat_id}/{year}/{filename}?v={mtime}",
                    "width": CARD_WIDTH,
                    "height": CARD_HEIGHT,
                    "created_at": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
                }
            )
    return results


def resolve_infographic_paths(
    base_data_dir: Path,
    chat_id: int,
    year: int,
    image_ids: list[str],
) -> list[Path]:
    """Resolve requested card IDs to existing PNG paths in display order."""
    out_dir = get_infographics_dir(base_data_dir, chat_id, year)
    id_to_file = {card_id: filename for card_id, filename, _, _, _ in CARD_SPECS}
    paths: list[Path] = []
    for cid in image_ids:
        filename = id_to_file.get(cid)
        if not filename:
            continue
        fp = out_dir / filename
        if fp.is_file():
            paths.append(fp)
    return paths
