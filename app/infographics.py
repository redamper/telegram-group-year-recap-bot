"""Local Wrapped-style PNG infographic generator using Pillow (zero GPU VRAM needed).

Supports both English and Ukrainian localization for all headings, labels, months, and awards.
"""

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

STRINGS: dict[str, dict[str, Any]] = {
    "en": {
        "recap_badge": "{year} RECAP",
        "period": "Jan 1 - Dec 31, {year}",
        "footer": "Telegram Group Year Recap  |  Local AI Analytics",
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        # Card 1
        "c1_tag": "YEAR IN NUMBERS",
        "c1_title": "The Big Picture",
        "kpi_msgs": "TOTAL MESSAGES",
        "kpi_msgs_sub": "Avg {avg} / active day",
        "kpi_words": "TOTAL WORDS",
        "kpi_words_sub": "Typed since Jan 1st",
        "kpi_members": "ACTIVE MEMBERS",
        "kpi_members_sub": "Across {days} active days",
        "kpi_streak": "LONGEST STREAK",
        "kpi_streak_val": "{days} days",
        "kpi_streak_sub": "Consecutive days active",
        "peak_header": "PEAK MOMENTS OF THE YEAR",
        "busiest_day": "Busiest Day",
        "peak_month": "Peak Month",
        "peak_hour": "Peak Hour (UTC)",
        "msgs_unit": "{n} messages",
        # Card 2
        "c2_tag": "ACTIVITY PULSE",
        "c2_title": "When The Chat Was Alive",
        "monthly_hdr": "MONTHLY ACTIVITY (JAN - DEC)",
        "hourly_hdr": "HOURLY RHYTHM (00:00 - 23:00 UTC)",
        "night_zone": "Night Owl Zone (00:00 - 05:00)",
        "peak_hour_leg": "Peak Hour",
        # Card 3
        "c3_tag": "LEADERBOARD",
        "c3_title": "Who Carried The Chat",
        "no_msgs": "No messages recorded for this year yet.",
        "msgs_short": "{n} msgs ({pct}%)",
        "words_short": "{n} words",
        "tag_3am": "3AM: {n}",
        "tag_voice": "Voice: {n}",
        "tag_video": "Videos: {n}",
        "tag_memes": "Memes: {n}",
        "tag_burst": "Burst: {n}",
        # Card 4
        "c4_tag": "HALL OF FAME",
        "c4_title": "Funny Category Awards",
        "no_awards": "Not enough data yet for category awards.",
        "awards": {
            "main_character": ("MVP", "Main Character", "{val} messages", AMBER),
            "night_owl": ("3 AM", "3 AM Menace", "{val} late-night msgs (00:00-05:00)", VIOLET),
            "ghost_lurker": ("GHOST", "Ghost of the Year", "only {val} messages all year", TEXT_MUTED),
            "podcast_host": ("VOICE", "Podcast Host", "{val} voice & video notes", ACCENT),
            "meme_lord": ("MEMES", "Meme & Sticker Lord", "{val} stickers, GIFs & photos", EMERALD),
            "drama_instigator": ("DRAMA", "Reply Magnet / Drama", "{val} replies triggered", ROSE),
            "caps_enthusiast": ("CAPS!", "CAPS LOCK Enthusiast", "{val} ALL-CAPS shouts", AMBER),
            "link_dumper": ("LINKS", "Link Dumper", "{val} links dropped", PRIMARY_LIGHT),
            "monologue_king": ("BURST", "Monologue Champion", "{val} messages in a row", ACCENT_LIGHT),
        },
        "meta_titles": {
            "overview": ("Year in Numbers", "Totals, streak, busiest day & peak hour"),
            "activity": ("Activity Pulse", "Monthly (Jan-Dec) & hourly activity charts"),
            "leaderboard": ("Top Contributors", "Member leaderboard with message share & habits"),
            "awards": ("Funny Category Awards", "Hall of Fame award winners & exact stats"),
        },
    },
    "uk": {
        "recap_badge": "ПІДСУМКИ {year}",
        "period": "1 січ - 31 гру {year}",
        "footer": "Підсумки року Telegram-чату  |  Локальна AI-аналітика",
        "months": ["Січ", "Лют", "Бер", "Кві", "Тра", "Чер", "Лип", "Сер", "Вер", "Жов", "Лис", "Гру"],
        # Card 1
        "c1_tag": "РІК У ЦИФРАХ",
        "c1_title": "Загальна картина",
        "kpi_msgs": "УСЬОГО ПОВІДОМЛЕНЬ",
        "kpi_msgs_sub": "У середньому {avg} / день",
        "kpi_words": "УСЬОГО СЛІВ",
        "kpi_words_sub": "Написано з 1 січня",
        "kpi_members": "АКТИВНИХ УЧАСНИКІВ",
        "kpi_members_sub": "За {days} активних днів",
        "kpi_streak": "НАЙДОВША СЕРІЯ",
        "kpi_streak_val": "{days} днів",
        "kpi_streak_sub": "Днів поспіль у чаті",
        "peak_header": "ПІКОВІ МОМЕНТИ РОКУ",
        "busiest_day": "Найактивніший день",
        "peak_month": "Піковий місяць",
        "peak_hour": "Пікова година (UTC)",
        "msgs_unit": "{n} повідомлень",
        # Card 2
        "c2_tag": "ПУЛЬС АКТИВНОСТІ",
        "c2_title": "Коли чат оживав",
        "monthly_hdr": "АКТИВНІСТЬ ПО МІСЯЦЯХ (СІЧ - ГРУ)",
        "hourly_hdr": "ГОДИННИЙ РИТМ (00:00 - 23:00 UTC)",
        "night_zone": "Нічна зона (00:00 - 05:00)",
        "peak_hour_leg": "Пікова година",
        # Card 3
        "c3_tag": "ЛІДЕРБОРД",
        "c3_title": "Хто тягнув чат",
        "no_msgs": "За цей рік ще немає збережених повідомлень.",
        "msgs_short": "{n} повід. ({pct}%)",
        "words_short": "{n} слів",
        "tag_3am": "Ніч: {n}",
        "tag_voice": "Голос: {n}",
        "tag_video": "Відео: {n}",
        "tag_memes": "Меми: {n}",
        "tag_burst": "Серія: {n}",
        # Card 4
        "c4_tag": "ЗАЛА СЛАВИ",
        "c4_title": "Номінації року",
        "no_awards": "Ще недостатньо даних для номінацій.",
        "awards": {
            "main_character": ("MVP", "Головний герой", "{val} повідомлень", AMBER),
            "night_owl": ("3 AM", "Нічна сова (3 AM)", "{val} нічних повід. (00:00-05:00)", VIOLET),
            "ghost_lurker": ("ПРИВИД", "Привид року", "лише {val} повід. за весь рік", TEXT_MUTED),
            "podcast_host": ("ГОЛОС", "Подкастер року", "{val} голосових і кружечків", ACCENT),
            "meme_lord": ("МЕМИ", "Повелитель мемів", "{val} стікерів, GIF та фото", EMERALD),
            "drama_instigator": ("ДРАМА", "Драматург чату", "{val} відповідей викликав(ла)", ROSE),
            "caps_enthusiast": ("CAPS!", "Фанат CAPS LOCK", "{val} криків КАПСОМ", AMBER),
            "link_dumper": ("ЛІНКИ", "Скидач посилань", "{val} посилань у чат", PRIMARY_LIGHT),
            "monologue_king": ("СЕРІЯ", "Чемпіон монологів", "{val} повідомлень підряд", ACCENT_LIGHT),
        },
        "meta_titles": {
            "overview": ("Рік у цифрах", "Загальна статистика, серія та пікові моменти"),
            "activity": ("Пульс активності", "Графіки активності по місяцях і годинах"),
            "leaderboard": ("Топ учасників", "Лідерборд чату з часткою повідомлень і звичками"),
            "awards": ("Номінації року", "Переможці кумедних категорій і точні цифри"),
        },
    },
}

# Remove supplementary-plane emojis/symbols that standard TrueType fonts render as tofu boxes
_NON_BMP_RE = re.compile(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+")
_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁіїєґІЇЄҐ]")
_UKRAINIAN_CHAR_RE = re.compile(r"[іїєґІЇЄҐ]")


def resolve_infographic_locale(analytics: dict[str, Any], language: str = "auto") -> str:
    """Resolve 'uk' or 'en' locale based on user setting or automatic chat language detection."""
    lang_l = (language or "auto").strip().lower()
    if lang_l in ("uk", "ukrainian", "українська", "ua"):
        return "uk"
    if lang_l in ("en", "english"):
        return "en"

    # Auto-detect from group title & notable messages
    sample_parts = [str(analytics.get("chat_title") or "")]
    for q in analytics.get("notable_messages", [])[:20]:
        sample_parts.append(str(q.get("text") or ""))
    blob = " ".join(sample_parts)
    if _UKRAINIAN_CHAR_RE.search(blob):
        return "uk"
    cyr = len(_CYRILLIC_RE.findall(blob))
    if cyr >= 20:
        return "uk"
    return "en"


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

    for y in range(CARD_HEIGHT):
        ratio = y / CARD_HEIGHT
        r = int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * ratio)
        g = int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * ratio)
        b = int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * ratio)
        draw.line([(0, y), (CARD_WIDTH, y)], fill=(r, g, b))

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
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _draw_header(
    draw: ImageDraw.ImageDraw,
    *,
    tag: str,
    title: str,
    chat_title: str,
    year: int,
    t: dict[str, Any],
    accent: tuple[int, int, int] = PRIMARY,
) -> int:
    f_tag = _load_font(22, bold=True)
    f_year = _load_font(22, bold=True)
    f_title = _load_font(52, bold=True)
    f_sub = _load_font(27, bold=False)

    tag_w = int(_text_width(draw, tag, f_tag)) + 40
    draw.rounded_rectangle((64, 58, 64 + tag_w, 102), radius=22, fill=accent)
    draw.text((84, 68), tag, fill=(255, 255, 255), font=f_tag)

    year_txt = t["recap_badge"].format(year=year)
    yw = int(_text_width(draw, year_txt, f_year)) + 36
    draw.rounded_rectangle(
        (CARD_WIDTH - 64 - yw, 58, CARD_WIDTH - 64, 102),
        radius=22,
        fill=CARD_BG,
        outline=BORDER,
        width=2,
    )
    draw.text((CARD_WIDTH - 64 - yw + 18, 68), year_txt, fill=ACCENT_LIGHT, font=f_year)

    draw.text((64, 128), _fit_text(draw, title, f_title, CARD_WIDTH - 128), fill=TEXT_WHITE, font=f_title)

    sub = f"{_clean_text(chat_title)}  |  {t['period'].format(year=year)}"
    draw.text((64, 198), _fit_text(draw, sub, f_sub, CARD_WIDTH - 128), fill=TEXT_MUTED, font=f_sub)

    draw.line([(64, 252), (CARD_WIDTH - 64, 252)], fill=BORDER, width=2)
    return 284


def _draw_footer(draw: ImageDraw.ImageDraw, slide_num: int, total_slides: int, t: dict[str, Any]) -> None:
    f_foot = _load_font(21, bold=False)
    draw.line([(64, CARD_HEIGHT - 84), (CARD_WIDTH - 64, CARD_HEIGHT - 84)], fill=BORDER, width=2)
    draw.text((64, CARD_HEIGHT - 62), t["footer"], fill=TEXT_MUTED, font=f_foot)
    page = f"{slide_num} / {total_slides}"
    pw = _text_width(draw, page, f_foot)
    draw.text((CARD_WIDTH - 64 - pw, CARD_HEIGHT - 62), page, fill=ACCENT_LIGHT, font=f_foot)


# ---- Card 1: Year Overview ----

def _render_overview_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas(PRIMARY)
    draw = ImageDraw.Draw(img)
    ov = analytics["overview"]

    y = _draw_header(
        draw,
        tag=t["c1_tag"],
        title=t["c1_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
        accent=PRIMARY,
    )

    kpis = [
        (t["kpi_msgs"], f"{ov['total_messages']:,}", t["kpi_msgs_sub"].format(avg=ov["avg_messages_per_active_day"]), PRIMARY_LIGHT),
        (t["kpi_words"], f"{ov['total_words']:,}", t["kpi_words_sub"], ACCENT_LIGHT),
        (t["kpi_members"], f"{ov['active_members']}", t["kpi_members_sub"].format(days=ov["active_days"]), EMERALD),
        (t["kpi_streak"], t["kpi_streak_val"].format(days=ov["longest_streak_days"]), t["kpi_streak_sub"], AMBER),
    ]

    f_lbl = _load_font(20, bold=True)
    f_val = _load_font(58, bold=True)
    f_sub = _load_font(23, bold=False)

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
        draw.text((x0 + 50, y0 + 33), _fit_text(draw, lbl, f_lbl, col_w - 72), fill=TEXT_MUTED, font=f_lbl)
        draw.text((x0 + 28, y0 + 90), _fit_text(draw, val, f_val, col_w - 56), fill=TEXT_WHITE, font=f_val)
        draw.text((x0 + 28, y0 + 186), _fit_text(draw, sub, f_sub, col_w - 56), fill=color, font=f_sub)

    by0 = y + 2 * (tile_h + 28) + 12
    by1 = CARD_HEIGHT - 120
    draw.rounded_rectangle((64, by0, CARD_WIDTH - 64, by1), radius=26, fill=CARD_BG_ALT, outline=BORDER, width=2)

    f_bh = _load_font(26, bold=True)
    f_bv = _load_font(33, bold=True)
    f_bs = _load_font(23, bold=False)

    draw.text((98, by0 + 30), t["peak_header"], fill=ACCENT_LIGHT, font=f_bh)

    busiest_day = ov.get("busiest_day")
    peak_month = ov.get("peak_month")
    busiest_hour = ov.get("busiest_hour")

    # Map English month name to localized month name
    peak_month_name = "—"
    if peak_month:
        en_months = STRINGS["en"]["months"]
        try:
            m_idx = en_months.index(peak_month["month"])
            peak_month_name = t["months"][m_idx]
        except ValueError:
            peak_month_name = peak_month["month"]

    highlights = [
        (t["busiest_day"], f"{busiest_day['date']}" if busiest_day else "—", t["msgs_unit"].format(n=busiest_day["count"]) if busiest_day else ""),
        (t["peak_month"], peak_month_name, t["msgs_unit"].format(n=peak_month["count"]) if peak_month else ""),
        (t["peak_hour"], f"{busiest_hour['hour']}" if busiest_hour else "—", t["msgs_unit"].format(n=busiest_hour["count"]) if busiest_hour else ""),
    ]

    hx_step = (CARD_WIDTH - 196) // 3
    for i, (h_lbl, h_val, h_sub) in enumerate(highlights):
        hx = 98 + i * hx_step
        draw.text((hx, by0 + 96), _fit_text(draw, h_lbl, f_bs, hx_step - 16), fill=TEXT_MUTED, font=f_bs)
        draw.text((hx, by0 + 136), h_val, fill=TEXT_WHITE, font=f_bv)
        draw.text((hx, by0 + 188), _fit_text(draw, h_sub, f_bs, hx_step - 16), fill=PRIMARY_LIGHT, font=f_bs)

    _draw_footer(draw, 1, 4, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 2: Activity Pulse (Monthly & Hourly Charts) ----

def _render_activity_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas(ACCENT)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag=t["c2_tag"],
        title=t["c2_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
        accent=ACCENT,
    )

    f_sec = _load_font(26, bold=True)
    f_lbl = _load_font(20, bold=False)
    f_val = _load_font(18, bold=True)

    m_y0, m_y1 = y, y + 440
    draw.rounded_rectangle((64, m_y0, CARD_WIDTH - 64, m_y1), radius=24, fill=CARD_BG, outline=BORDER, width=2)
    draw.text((96, m_y0 + 26), t["monthly_hdr"], fill=TEXT_WHITE, font=f_sec)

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

        m_lbl = t["months"][i] if i < len(t["months"]) else m["month"]
        lw = _text_width(draw, m_lbl, f_lbl)
        draw.text((bx0 + (bar_w - lw) / 2, chart_bottom + 14), m_lbl, fill=TEXT_MUTED, font=f_lbl)

    h_y0, h_y1 = m_y1 + 32, CARD_HEIGHT - 120
    draw.rounded_rectangle((64, h_y0, CARD_WIDTH - 64, h_y1), radius=24, fill=CARD_BG, outline=BORDER, width=2)
    draw.text((96, h_y0 + 26), t["hourly_hdr"], fill=TEXT_WHITE, font=f_sec)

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

    f_leg = _load_font(20, bold=False)
    draw.rounded_rectangle((96, h_y1 - 36, 114, h_y1 - 18), radius=4, fill=VIOLET)
    draw.text((124, h_y1 - 40), t["night_zone"], fill=TEXT_MUTED, font=f_leg)
    draw.rounded_rectangle((490, h_y1 - 36, 508, h_y1 - 18), radius=4, fill=AMBER)
    draw.text((518, h_y1 - 40), t["peak_hour_leg"], fill=TEXT_MUTED, font=f_leg)

    _draw_footer(draw, 2, 4, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 3: Top Contributors Leaderboard ----

def _render_leaderboard_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas(VIOLET)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag=t["c3_tag"],
        title=t["c3_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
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
        draw.text((64, y + 40), t["no_msgs"], fill=TEXT_MUTED, font=f_name)
    else:
        for idx, m in enumerate(members):
            ry0 = y + idx * (row_h + gap)
            ry1 = ry0 + row_h
            draw.rounded_rectangle((64, ry0, CARD_WIDTH - 64, ry1), radius=18, fill=CARD_BG, outline=BORDER, width=2)

            r_col = rank_colors[idx] if idx < 3 else PRIMARY
            draw.rounded_rectangle((84, ry0 + 22, 144, ry0 + 82), radius=14, fill=r_col)
            r_txt = f"#{idx + 1}"
            rw = _text_width(draw, r_txt, f_rank)
            draw.text((84 + (60 - rw) / 2, ry0 + 34), r_txt, fill=(11, 15, 25) if idx < 3 else TEXT_WHITE, font=f_rank)

            name_str = _fit_text(draw, m["display_name"], f_name, 440)
            draw.text((168, ry0 + 16), name_str, fill=TEXT_WHITE, font=f_name)

            count_str = t["msgs_short"].format(n=f"{m['message_count']:,}", pct=m["share_pct"])
            cw = _text_width(draw, count_str, f_stat)
            draw.text((CARD_WIDTH - 88 - cw, ry0 + 20), count_str, fill=ACCENT_LIGHT, font=f_stat)

            bar_x0 = 168
            bar_x1 = CARD_WIDTH - 88
            bar_y0 = ry0 + 58
            bar_y1 = ry0 + 72
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x1, bar_y1), radius=7, fill=CARD_BG_ALT)
            fill_w = max(int((bar_x1 - bar_x0) * (m["message_count"] / max_msgs)), 18)
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x0 + fill_w, bar_y1), radius=7, fill=r_col if idx < 3 else PRIMARY)

            tags = [t["words_short"].format(n=f"{m['word_count']:,}")]
            if m.get("night_owl_count", 0) > 0:
                tags.append(t["tag_3am"].format(n=m["night_owl_count"]))
            if m.get("podcast_total", 0) > 0:
                tags.append(t["tag_voice"].format(n=m["podcast_total"]))
            if m.get("video_count", 0) > 0:
                tags.append(t["tag_video"].format(n=m["video_count"]))
            if m.get("meme_total", 0) > 0:
                tags.append(t["tag_memes"].format(n=m["meme_total"]))
            if m.get("longest_burst", 0) >= 3:
                tags.append(t["tag_burst"].format(n=m["longest_burst"]))
            draw.text((168, ry0 + 76), _fit_text(draw, "  |  ".join(tags), f_meta, bar_x1 - bar_x0), fill=TEXT_MUTED, font=f_meta)

    _draw_footer(draw, 3, 4, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 4: Funny Category Awards ----

def _render_awards_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas(AMBER)
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        tag=t["c4_tag"],
        title=t["c4_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
        accent=AMBER,
    )

    awards = analytics.get("awards_preview", [])[:8]
    f_badge = _load_font(19, bold=True)
    f_title = _load_font(23, bold=True)
    f_winner = _load_font(34, bold=True)
    f_detail = _load_font(21, bold=False)

    col_w = (CARD_WIDTH - 128 - 24) // 2
    tile_h = 212
    gap_y = 22

    if not awards:
        draw.text((64, y + 40), t["no_awards"], fill=TEXT_MUTED, font=f_winner)
    else:
        for idx, award in enumerate(awards):
            col = idx % 2
            row = idx // 2
            x0 = 64 + col * (col_w + 24)
            y0 = y + row * (tile_h + gap_y)
            x1 = x0 + col_w
            y1 = y0 + tile_h

            loc_award = t["awards"].get(award["id"])
            if loc_award:
                badge_label, loc_title, detail_tpl, badge_color = loc_award
                loc_detail = detail_tpl.format(val=award["value"])
            else:
                badge_label, loc_title, loc_detail, badge_color = (
                    "AWARD",
                    award["title"],
                    award["detail"],
                    PRIMARY_LIGHT,
                )

            draw.rounded_rectangle((x0, y0, x1, y1), radius=22, fill=CARD_BG, outline=BORDER, width=2)

            bw = int(_text_width(draw, badge_label, f_badge)) + 28
            draw.rounded_rectangle((x0 + 24, y0 + 22, x0 + 24 + bw, y0 + 54), radius=14, fill=badge_color)
            draw.text((x0 + 38, y0 + 27), badge_label, fill=(11, 15, 25), font=f_badge)

            draw.text(
                (x0 + 24, y0 + 68),
                _fit_text(draw, loc_title, f_title, col_w - 48),
                fill=TEXT_MUTED,
                font=f_title,
            )

            draw.text(
                (x0 + 24, y0 + 106),
                _fit_text(draw, award["winner"], f_winner, col_w - 48),
                fill=TEXT_WHITE,
                font=f_winner,
            )

            draw.text(
                (x0 + 24, y0 + 160),
                _fit_text(draw, loc_detail, f_detail, col_w - 48),
                fill=badge_color,
                font=f_detail,
            )

    _draw_footer(draw, 4, 4, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Public API ----

CARD_SPECS = [
    ("overview", "01_overview.png", _render_overview_card),
    ("activity", "02_activity.png", _render_activity_card),
    ("leaderboard", "03_leaderboard.png", _render_leaderboard_card),
    ("awards", "04_awards.png", _render_awards_card),
]


def get_infographics_dir(base_data_dir: Path, chat_id: int, year: int) -> Path:
    return base_data_dir / "infographics" / f"{chat_id}_{year}"


def generate_infographics(
    analytics: dict[str, Any],
    base_data_dir: Path,
    language: str = "auto",
) -> list[dict[str, Any]]:
    """Generate all 4 Wrapped-style PNG infographic cards for a chat & year."""
    if analytics["overview"]["total_messages"] == 0:
        raise ValueError(
            f"No messages found for this group in {analytics['year']} (since Jan 1, {analytics['year']})."
        )

    locale = resolve_infographic_locale(analytics, language=language)
    t = STRINGS[locale]

    chat_id = analytics["chat_id"]
    year = analytics["year"]
    out_dir = get_infographics_dir(base_data_dir, chat_id, year)
    out_dir.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    cache_bust = int(datetime.now(timezone.utc).timestamp())
    results: list[dict[str, Any]] = []

    for card_id, filename, renderer in CARD_SPECS:
        file_path = out_dir / filename
        renderer(analytics, file_path, t)
        title, subtitle = t["meta_titles"][card_id]
        results.append(
            {
                "id": card_id,
                "filename": filename,
                "title": title,
                "subtitle": subtitle,
                "locale": locale,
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
    language: str = "en",
) -> list[dict[str, Any]]:
    """Return metadata for any already-generated infographic PNGs for a chat & year."""
    out_dir = get_infographics_dir(base_data_dir, chat_id, year)
    if not out_dir.exists():
        return []

    locale = "uk" if (language or "").strip().lower() in ("uk", "ukrainian", "українська", "ua") else "en"
    t = STRINGS[locale]

    results: list[dict[str, Any]] = []
    for card_id, filename, _ in CARD_SPECS:
        file_path = out_dir / filename
        if file_path.is_file():
            mtime = int(file_path.stat().st_mtime)
            title, subtitle = t["meta_titles"][card_id]
            results.append(
                {
                    "id": card_id,
                    "filename": filename,
                    "title": title,
                    "subtitle": subtitle,
                    "locale": locale,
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
    id_to_file = {card_id: filename for card_id, filename, _ in CARD_SPECS}
    paths: list[Path] = []
    for cid in image_ids:
        filename = id_to_file.get(cid)
        if not filename:
            continue
        fp = out_dir / filename
        if fp.is_file():
            paths.append(fp)
    return paths
