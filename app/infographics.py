"""Local editorial PNG infographic generator using Pillow (zero GPU VRAM needed).

Designed with the Warm Editorial Almanac visual system documented in DESIGN.md
and governed by the project's taste-skill and impeccable design skills:
- Self-hosted OFL typography (Unbounded, IBM Plex Sans, IBM Plex Mono) with full Latin & Ukrainian support
- Matte charcoal-ink ground, single decisive vermilion accent, warm metallic Gold/Silver/Bronze & muted sage data encoding
- Asymmetric editorial hierarchy without pill eyebrows, corner glows, nested cards, or side-bar clichés
- Full English and Ukrainian localization including Gold/Silver/Bronze podiums and Gone, but not forgotten
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.prompts import resolve_member_nickname

CARD_WIDTH = 1080
CARD_HEIGHT = 1350
MARGIN_X = 72
CONTENT_W = CARD_WIDTH - MARGIN_X * 2
TOTAL_SLIDES = 5

# Warm Editorial Almanac palette (high-contrast matte ink & paper — see DESIGN.md)
PAPER_DARK = (20, 19, 17)       # #141311
SURFACE = (28, 26, 23)          # #1C1A17
SURFACE_ALT = (38, 35, 31)      # #26231F
NIGHT_BAND = (26, 34, 33)       # Subtle muted sage-tinted band for 00:00-05:00
RULE = (49, 45, 40)             # #312D28
RULE_SUBTLE = (38, 35, 31)      # #26231F

INK_PRIMARY = (245, 241, 232)   # #F5F1E8 (16.7:1 on PAPER_DARK)
INK_MUTED = (168, 161, 150)     # #A8A196 (7.2:1 on PAPER_DARK)
INK_DIM = (122, 116, 107)       # #7A746B

VERMILION = (232, 93, 63)       # #E85D3F — single decisive primary accent
GOLD = (228, 178, 82)           # #E4B252 — Gold / 1st place & peak hour
SILVER = (198, 192, 183)        # #C6C0B7 — Warm editorial Silver / 2nd place
BRONZE = (196, 131, 88)         # #C48358 — Warm editorial Bronze / 3rd place
MEDAL_COLORS = (GOLD, SILVER, BRONZE)
OCHRE = GOLD                    # Alias for chart peak highlight
SAGE = (111, 158, 149)          # #6F9E95 — night-owl data series
STONE_BAR = (84, 78, 70)        # #544E46 — baseline data bars

FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"

STRINGS: dict[str, dict[str, Any]] = {
    "en": {
        "period": "Jan 1 – Dec 31, {year}",
        "footer": "Telegram Group Annual",
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "medals": ["GOLD", "SILVER", "BRONZE"],
        "medal_short": ["1st", "2nd", "3rd"],
        # Card 1
        "c1_title": "Year in Numbers",
        "kpi_msgs": "Total messages",
        "kpi_msgs_sub": "{avg} messages per active day across {days} active days",
        "kpi_words": "Words typed",
        "kpi_words_sub": "Since Jan 1",
        "kpi_members": "Active members",
        "kpi_members_sub": "Joined the conversation",
        "kpi_streak": "Longest streak",
        "kpi_streak_val": "{days} days",
        "kpi_streak_sub": "Consecutive days active",
        "peak_header": "Peak moments",
        "busiest_day": "Busiest day",
        "peak_month": "Peak month",
        "peak_hour": "Peak hour (UTC)",
        "msgs_unit": "{n} messages",
        # Card 2
        "c2_title": "When the Chat Was Alive",
        "monthly_hdr": "Monthly activity",
        "monthly_peak_leg": "Peak month",
        "hourly_hdr": "Hourly rhythm (UTC)",
        "night_zone": "Night (00–05)",
        "peak_hour_leg": "Peak hour",
        # Card 3
        "c3_title": "Who Carried the Chat",
        "no_msgs": "No messages recorded for this year yet.",
        "msgs_short": "{n} msgs",
        "share_short": "{pct}%",
        "words_short": "{n} words",
        "tag_3am": "3 AM: {n}",
        "tag_voice": "Voice: {n}",
        "tag_video": "Videos: {n}",
        "tag_memes": "Memes: {n}",
        "tag_burst": "Burst: {n}",
        # Card 4
        "c4_title": "Year-End Honors",
        "no_awards": "Not enough data yet for category awards.",
        "awards": {
            "main_character": ("Main Character", "{val} msgs"),
            "night_owl": ("3 AM Menace", "{val} at 3AM"),
            "ghost_lurker": ("Ghost of the Year", "{val} msgs"),
            "podcast_host": ("Podcast Host", "{val} voice"),
            "meme_lord": ("Meme & Sticker Lord", "{val} memes"),
            "drama_instigator": ("Reply Magnet", "{val} replies"),
            "caps_enthusiast": ("CAPS LOCK Enthusiast", "{val} CAPS"),
            "link_dumper": ("Link Dumper", "{val} links"),
            "monologue_king": ("Monologue Champion", "{val} in a row"),
            "gone_not_forgotten": ("Gone, but not forgotten", "{val}x kicked"),
        },
        # Card 5
        "c5_title": "Most Discussed Themes",
        "themes_src_text": "Text",
        "themes_src_voice": "Voice",
        "themes_src_video": "Video",
        "themes_mentions": "{n} mentions",
        "themes_empty": "Not enough text, voice, or video transcripts to extract themes yet.",
        "themes_breakdown": "Text {t} · Voice {v} · Video {vid}",
        "meta_titles": {
            "overview": ("Year in Numbers", "Totals, streak, busiest day & peak hour"),
            "activity": ("Activity Pulse", "Monthly (Jan-Dec) & hourly activity charts"),
            "leaderboard": ("Top Contributors", "Gold, Silver & Bronze podium + full leaderboard"),
            "awards": ("Funny Category Awards", "Gold, Silver & Bronze winners across categories"),
            "themes": ("Most Discussed Themes", "Top topics from text, voice & video transcripts"),
        },
    },
    "uk": {
        "period": "1 січ – 31 гру {year}",
        "footer": "Підсумки Telegram-чату",
        "months": ["Січ", "Лют", "Бер", "Кві", "Тра", "Чер", "Лип", "Сер", "Вер", "Жов", "Лис", "Гру"],
        "medals": ["ЗОЛОТО", "СРІБЛО", "БРОНЗА"],
        "medal_short": ["1-е", "2-е", "3-є"],
        # Card 1
        "c1_title": "Рік у цифрах",
        "kpi_msgs": "Усього повідомлень",
        "kpi_msgs_sub": "У середньому {avg} за активний день ({days} активних днів)",
        "kpi_words": "Написано слів",
        "kpi_words_sub": "З 1 січня",
        "kpi_members": "Активних учасників",
        "kpi_members_sub": "Долучилися до чату",
        "kpi_streak": "Найдовша серія",
        "kpi_streak_val": "{days} днів",
        "kpi_streak_sub": "Днів поспіль у чаті",
        "peak_header": "Пікові моменти",
        "busiest_day": "Найактивніший день",
        "peak_month": "Піковий місяць",
        "peak_hour": "Пікова година (UTC)",
        "msgs_unit": "{n} повідомлень",
        # Card 2
        "c2_title": "Коли чат оживав",
        "monthly_hdr": "Активність по місяцях",
        "monthly_peak_leg": "Піковий місяць",
        "hourly_hdr": "Годинний ритм (UTC)",
        "night_zone": "Ніч (00–05)",
        "peak_hour_leg": "Пікова година",
        # Card 3
        "c3_title": "Хто тягнув чат",
        "no_msgs": "За цей рік ще немає збережених повідомлень.",
        "msgs_short": "{n} повід.",
        "share_short": "{pct}%",
        "words_short": "{n} слів",
        "tag_3am": "Ніч: {n}",
        "tag_voice": "Голос: {n}",
        "tag_video": "Відео: {n}",
        "tag_memes": "Меми: {n}",
        "tag_burst": "Серія: {n}",
        # Card 4
        "c4_title": "Номінації року",
        "no_awards": "Ще недостатньо даних для номінацій.",
        "awards": {
            "main_character": ("Головний герой", "{val} повід."),
            "night_owl": ("Нічна сова", "{val} вночі"),
            "ghost_lurker": ("Привид року", "{val} повід."),
            "podcast_host": ("Подкастер року", "{val} голос."),
            "meme_lord": ("Повелитель мемів", "{val} мемів"),
            "drama_instigator": ("Драматург чату", "{val} відп."),
            "caps_enthusiast": ("Фанат CAPS LOCK", "{val} КАПС"),
            "link_dumper": ("Скидач посилань", "{val} лінків"),
            "monologue_king": ("Чемпіон монологів", "{val} підряд"),
            "gone_not_forgotten": ("Пішли, але не забуті", "{val}x кік"),
        },
        # Card 5
        "c5_title": "Найобговорюваніші теми",
        "themes_src_text": "Текст",
        "themes_src_voice": "Голос",
        "themes_src_video": "Відео",
        "themes_mentions": "{n} згадок",
        "themes_empty": "Ще недостатньо текстових, голосових чи відеоповідомлень для тем.",
        "themes_breakdown": "Текст {t} · Голос {v} · Відео {vid}",
        "meta_titles": {
            "overview": ("Рік у цифрах", "Загальна статистика, серія та пікові моменти"),
            "activity": ("Пульс активності", "Графіки активності по місяцях і годинах"),
            "leaderboard": ("Топ учасників", "Подіум Золото/Срібло/Бронза та лідерборд"),
            "awards": ("Номінації року", "Золото, Срібло та Бронза в кожній категорії"),
            "themes": ("Найобговорюваніші теми", "Головні теми з тексту, голосових та відео"),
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


def _find_system_font(bold: bool = False, mono: bool = False) -> str | None:
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    elif bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:\\Windows\\Fonts\\segoeuib.ttf",
            "C:\\Windows\\Fonts\\arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:\\Windows\\Fonts\\segoeui.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _load_display_font(size: int, weight: int = 700) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load self-hosted Unbounded display font (variable weight, Latin + Ukrainian)."""
    path = FONTS_DIR / "unbounded" / "Unbounded.ttf"
    if path.is_file():
        try:
            font = ImageFont.truetype(str(path), size=size)
            try:
                font.set_variation_by_axes([weight])
            except (OSError, ValueError):
                pass
            return font
        except OSError:
            pass
    return _load_sans_font(size=size, weight=weight)


def _load_sans_font(size: int, weight: int = 400) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load self-hosted IBM Plex Sans body font (variable weight + width, Latin + Ukrainian)."""
    path = FONTS_DIR / "ibm-plex-sans" / "IBMPlexSans.ttf"
    if path.is_file():
        try:
            font = ImageFont.truetype(str(path), size=size)
            try:
                # IBMPlexSans axes order: [Weight (100..700), Width (75..100)]
                font.set_variation_by_axes([min(max(weight, 100), 700), 100])
            except (OSError, ValueError):
                pass
            return font
        except OSError:
            pass
    fallback = _find_system_font(bold=weight >= 600)
    if fallback:
        try:
            return ImageFont.truetype(fallback, size=size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _load_mono_font(size: int, semibold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load self-hosted IBM Plex Mono for tabular figures, dates, and measurements."""
    fname = "IBMPlexMono-SemiBold.ttf" if semibold else "IBMPlexMono-Regular.ttf"
    path = FONTS_DIR / "ibm-plex-mono" / fname
    if path.is_file():
        try:
            return ImageFont.truetype(str(path), size=size)
        except OSError:
            pass
    fallback = _find_system_font(bold=semibold, mono=True)
    if fallback:
        try:
            return ImageFont.truetype(fallback, size=size)
        except OSError:
            pass
    return _load_sans_font(size=size, weight=600 if semibold else 400)


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: Any) -> float:
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> str:
    clean = _clean_text(text)
    if _text_width(draw, clean, font) <= max_width:
        return clean
    ellipsis = "…"
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _text_width(draw, clean[:mid].rstrip() + ellipsis, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (clean[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis


def _make_canvas() -> Image.Image:
    """Create a clean matte editorial charcoal-ink canvas with no decorative glow blobs."""
    return Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), PAPER_DARK)


def _draw_header(
    draw: ImageDraw.ImageDraw,
    *,
    title: str,
    chat_title: str,
    year: int,
    t: dict[str, Any],
) -> int:
    """Draw a restrained editorial masthead: chat context, folio year, display title, and rule."""
    f_meta = _load_sans_font(22, weight=500)
    f_year = _load_mono_font(22, semibold=True)
    f_title = _load_display_font(48, weight=700)
    f_period = _load_sans_font(22, weight=400)

    # Top folio row: group name left, year right (no pill badges or kickers)
    year_str = str(year)
    yw = _text_width(draw, year_str, f_year)
    draw.text((CARD_WIDTH - MARGIN_X - yw, 56), year_str, fill=VERMILION, font=f_year)

    chat_str = _fit_text(draw, chat_title, f_meta, CONTENT_W - int(yw) - 32)
    draw.text((MARGIN_X, 56), chat_str, fill=INK_MUTED, font=f_meta)

    # Display title directly — generous breathing room above, tighter below
    title_str = _fit_text(draw, title, f_title, CONTENT_W)
    draw.text((MARGIN_X, 108), title_str, fill=INK_PRIMARY, font=f_title)

    # Date range subtitle
    period_str = t["period"].format(year=year)
    draw.text((MARGIN_X, 178), period_str, fill=INK_DIM, font=f_period)

    # Clean structural hairline rule
    draw.line([(MARGIN_X, 224), (CARD_WIDTH - MARGIN_X, 224)], fill=RULE, width=1)
    return 258


def _draw_footer(draw: ImageDraw.ImageDraw, slide_num: int, total_slides: int, t: dict[str, Any]) -> None:
    f_foot = _load_sans_font(20, weight=400)
    f_page = _load_mono_font(20, semibold=True)
    draw.line([(MARGIN_X, CARD_HEIGHT - 84), (CARD_WIDTH - MARGIN_X, CARD_HEIGHT - 84)], fill=RULE, width=1)
    draw.text((MARGIN_X, CARD_HEIGHT - 60), t["footer"], fill=INK_DIM, font=f_foot)
    page = f"{slide_num:02d} / {total_slides:02d}"
    pw = _text_width(draw, page, f_page)
    draw.text((CARD_WIDTH - MARGIN_X - pw, CARD_HEIGHT - 60), page, fill=INK_MUTED, font=f_page)


# ---- Card 1: Year Overview ----

def _render_overview_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas()
    draw = ImageDraw.Draw(img)
    ov = analytics["overview"]

    y = _draw_header(
        draw,
        title=t["c1_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
    )

    # 1. Dominant Hero Metric — open typographic space (no box, no left bar)
    f_hero_lbl = _load_sans_font(24, weight=500)
    f_hero_val = _load_display_font(124, weight=700)
    f_hero_sub = _load_sans_font(24, weight=400)

    hero_y = y + 18
    draw.text((MARGIN_X, hero_y), t["kpi_msgs"], fill=VERMILION, font=f_hero_lbl)

    total_str = f"{ov['total_messages']:,}"
    while _text_width(draw, total_str, f_hero_val) > CONTENT_W and f_hero_val.size > 64:
        f_hero_val = _load_display_font(f_hero_val.size - 12, weight=700)
    draw.text((MARGIN_X, hero_y + 40), total_str, fill=INK_PRIMARY, font=f_hero_val)

    hero_sub = t["kpi_msgs_sub"].format(
        avg=ov["avg_messages_per_active_day"],
        days=ov["active_days"],
    )
    draw.text((MARGIN_X, hero_y + 206), _fit_text(draw, hero_sub, f_hero_sub, CONTENT_W), fill=INK_MUTED, font=f_hero_sub)

    # Structural divider
    strip_rule_y = hero_y + 276
    draw.line([(MARGIN_X, strip_rule_y), (CARD_WIDTH - MARGIN_X, strip_rule_y)], fill=RULE, width=1)

    # 2. Secondary 3-column typographic strip separated by vertical hairlines
    strip_y = strip_rule_y + 40
    secondary = [
        (t["kpi_words"], f"{ov['total_words']:,}", t["kpi_words_sub"]),
        (t["kpi_members"], f"{ov['active_members']}", t["kpi_members_sub"]),
        (t["kpi_streak"], t["kpi_streak_val"].format(days=ov["longest_streak_days"]), t["kpi_streak_sub"]),
    ]
    f_sec_lbl = _load_sans_font(21, weight=500)
    f_sec_val = _load_display_font(44, weight=700)
    f_sec_sub = _load_sans_font(20, weight=400)

    col_w = CONTENT_W // 3
    for idx, (lbl, val, sub) in enumerate(secondary):
        cx = MARGIN_X + idx * col_w
        if idx > 0:
            draw.line([(cx - 20, strip_y + 4), (cx - 20, strip_y + 158)], fill=RULE, width=1)
        pad_l = 12 if idx > 0 else 0
        avail = col_w - pad_l - 24
        draw.text((cx + pad_l, strip_y), _fit_text(draw, lbl, f_sec_lbl, avail), fill=INK_MUTED, font=f_sec_lbl)
        draw.text((cx + pad_l, strip_y + 42), _fit_text(draw, val, f_sec_val, avail), fill=INK_PRIMARY, font=f_sec_val)
        draw.text((cx + pad_l, strip_y + 120), _fit_text(draw, sub, f_sec_sub, avail), fill=INK_DIM, font=f_sec_sub)

    # 3. Peak Moments Ledger — single calm elevated panel with Swiss-aligned tabular columns
    panel_y0 = strip_y + 218
    panel_y1 = CARD_HEIGHT - 122
    draw.rounded_rectangle((MARGIN_X, panel_y0, CARD_WIDTH - MARGIN_X, panel_y1), radius=14, fill=SURFACE, outline=RULE, width=1)

    f_ph = _load_sans_font(24, weight=600)
    f_row_lbl = _load_sans_font(23, weight=400)
    f_row_val = _load_mono_font(28, semibold=True)
    f_row_sub = _load_mono_font(21, semibold=False)

    draw.text((MARGIN_X + 36, panel_y0 + 30), t["peak_header"], fill=INK_PRIMARY, font=f_ph)
    draw.line([(MARGIN_X + 36, panel_y0 + 76), (CARD_WIDTH - MARGIN_X - 36, panel_y0 + 76)], fill=RULE, width=1)

    busiest_day = ov.get("busiest_day")
    peak_month = ov.get("peak_month")
    busiest_hour = ov.get("busiest_hour")

    peak_month_name = "—"
    if peak_month:
        en_months = STRINGS["en"]["months"]
        try:
            m_idx = en_months.index(peak_month["month"])
            peak_month_name = t["months"][m_idx]
        except ValueError:
            peak_month_name = peak_month["month"]

    highlights = [
        (t["busiest_day"], f"{busiest_day['date']}" if busiest_day else "—", t["msgs_unit"].format(n=busiest_day["count"]) if busiest_day else "", VERMILION),
        (t["peak_month"], peak_month_name, t["msgs_unit"].format(n=peak_month["count"]) if peak_month else "", OCHRE),
        (t["peak_hour"], f"{busiest_hour['hour']}" if busiest_hour else "—", t["msgs_unit"].format(n=busiest_hour["count"]) if busiest_hour else "", INK_PRIMARY),
    ]

    row_area_top = panel_y0 + 96
    row_step = (panel_y1 - row_area_top - 24) // 3
    for i, (h_lbl, h_val, h_sub, val_color) in enumerate(highlights):
        ry = row_area_top + i * row_step
        if i > 0:
            draw.line([(MARGIN_X + 36, ry - 12), (CARD_WIDTH - MARGIN_X - 36, ry - 12)], fill=RULE_SUBTLE, width=1)
        draw.text((MARGIN_X + 36, ry + 12), h_lbl, fill=INK_MUTED, font=f_row_lbl)

        sub_w = _text_width(draw, h_sub, f_row_sub)
        val_w = _text_width(draw, h_val, f_row_val)
        sub_right = CARD_WIDTH - MARGIN_X - 36
        val_right = sub_right - 236
        draw.text((sub_right - sub_w, ry + 15), h_sub, fill=INK_DIM, font=f_row_sub)
        draw.text((val_right - val_w, ry + 9), h_val, fill=val_color, font=f_row_val)

    _draw_footer(draw, 1, TOTAL_SLIDES, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 2: Activity Pulse (Monthly & Hourly Charts) ----

def _render_activity_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas()
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        title=t["c2_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
    )

    f_sec = _load_sans_font(25, weight=600)
    f_leg = _load_sans_font(19, weight=400)
    f_axis = _load_mono_font(18, semibold=False)
    f_val = _load_mono_font(17, semibold=True)
    f_month = _load_sans_font(19, weight=500)

    # --- Panel 1: Monthly Activity ---
    m_y0, m_y1 = y + 4, y + 452
    draw.rounded_rectangle((MARGIN_X, m_y0, CARD_WIDTH - MARGIN_X, m_y1), radius=14, fill=SURFACE, outline=RULE, width=1)
    draw.text((MARGIN_X + 34, m_y0 + 28), t["monthly_hdr"], fill=INK_PRIMARY, font=f_sec)

    leg_m = t["monthly_peak_leg"]
    lm_w = _text_width(draw, leg_m, f_leg)
    draw.rectangle((CARD_WIDTH - MARGIN_X - 34 - lm_w - 22, m_y0 + 36, CARD_WIDTH - MARGIN_X - 34 - lm_w - 10, m_y0 + 48), fill=VERMILION)
    draw.text((CARD_WIDTH - MARGIN_X - 34 - lm_w, m_y0 + 30), leg_m, fill=INK_MUTED, font=f_leg)

    months = analytics["monthly_activity"]
    max_m = max((m["count"] for m in months), default=1) or 1
    chart_x0 = MARGIN_X + 34
    chart_x1 = CARD_WIDTH - MARGIN_X - 34
    chart_top = m_y0 + 108
    chart_bottom = m_y1 - 66
    chart_h = chart_bottom - chart_top

    mid_y = chart_top + chart_h // 2
    draw.line([(chart_x0, mid_y), (chart_x1, mid_y)], fill=RULE_SUBTLE, width=1)
    draw.line([(chart_x0, chart_bottom), (chart_x1, chart_bottom)], fill=RULE, width=1)

    bar_gap = 14
    bar_w = (chart_x1 - chart_x0 - bar_gap * 11) // 12
    total_bars_w = bar_w * 12 + bar_gap * 11
    start_x = chart_x0 + (chart_x1 - chart_x0 - total_bars_w) // 2

    for i, m in enumerate(months):
        bx0 = start_x + i * (bar_w + bar_gap)
        bx1 = bx0 + bar_w
        ratio = m["count"] / max_m
        bh = max(int(ratio * chart_h), 6 if m["count"] > 0 else 2)
        by0 = chart_bottom - bh

        is_peak = m["count"] == max_m and max_m > 0
        color = VERMILION if is_peak else STONE_BAR
        draw.rounded_rectangle((bx0, by0, bx1, chart_bottom), radius=4, fill=color)
        if bh >= 6:
            draw.rectangle((bx0, chart_bottom - 4, bx1, chart_bottom), fill=color)

        if m["count"] > 0:
            v_txt = str(m["count"])
            vw = _text_width(draw, v_txt, f_val)
            draw.text(
                (bx0 + (bar_w - vw) / 2, by0 - 26),
                v_txt,
                fill=INK_PRIMARY if is_peak else INK_DIM,
                font=f_val,
            )

        m_lbl = t["months"][i] if i < len(t["months"]) else m["month"]
        lw = _text_width(draw, m_lbl, f_month)
        draw.text(
            (bx0 + (bar_w - lw) / 2, chart_bottom + 16),
            m_lbl,
            fill=INK_PRIMARY if is_peak else INK_MUTED,
            font=f_month,
        )

    # --- Panel 2: Hourly Rhythm ---
    h_y0, h_y1 = m_y1 + 28, CARD_HEIGHT - 122
    draw.rounded_rectangle((MARGIN_X, h_y0, CARD_WIDTH - MARGIN_X, h_y1), radius=14, fill=SURFACE, outline=RULE, width=1)
    draw.text((MARGIN_X + 34, h_y0 + 28), t["hourly_hdr"], fill=INK_PRIMARY, font=f_sec)

    leg_peak = t["peak_hour_leg"]
    leg_night = t["night_zone"]
    lp_w = _text_width(draw, leg_peak, f_leg)
    ln_w = _text_width(draw, leg_night, f_leg)

    peak_x = CARD_WIDTH - MARGIN_X - 34 - lp_w
    draw.rectangle((peak_x - 20, h_y0 + 36, peak_x - 8, h_y0 + 48), fill=OCHRE)
    draw.text((peak_x, h_y0 + 30), leg_peak, fill=INK_MUTED, font=f_leg)

    night_x = peak_x - 46 - ln_w
    draw.rectangle((night_x - 20, h_y0 + 36, night_x - 8, h_y0 + 48), fill=SAGE)
    draw.text((night_x, h_y0 + 30), leg_night, fill=INK_MUTED, font=f_leg)

    hours = analytics["hourly_activity"]
    max_h = max((h["count"] for h in hours), default=1) or 1
    h_top = h_y0 + 108
    h_bottom = h_y1 - 68
    h_h = h_bottom - h_top
    h_gap = 8
    h_bar_w = (chart_x1 - chart_x0 - h_gap * 23) // 24
    total_h_w = h_bar_w * 24 + h_gap * 23
    h_start_x = chart_x0 + (chart_x1 - chart_x0 - total_h_w) // 2

    night_band_x1 = h_start_x + 5 * h_bar_w + 4 * h_gap + 4
    draw.rectangle((h_start_x - 4, h_top - 10, night_band_x1, h_bottom), fill=NIGHT_BAND)

    h_mid_y = h_top + h_h // 2
    draw.line([(chart_x0, h_mid_y), (chart_x1, h_mid_y)], fill=RULE_SUBTLE, width=1)
    draw.line([(chart_x0, h_bottom), (chart_x1, h_bottom)], fill=RULE, width=1)

    for i, h in enumerate(hours):
        bx0 = h_start_x + i * (h_bar_w + h_gap)
        bx1 = bx0 + h_bar_w
        ratio = h["count"] / max_h
        bh = max(int(ratio * h_h), 5 if h["count"] > 0 else 2)
        by0 = h_bottom - bh

        is_peak = h["count"] == max_h and max_h > 0
        if is_peak:
            color = OCHRE
        elif 0 <= i < 5:
            color = SAGE
        else:
            color = STONE_BAR

        draw.rounded_rectangle((bx0, by0, bx1, h_bottom), radius=3, fill=color)
        if bh >= 5:
            draw.rectangle((bx0, h_bottom - 3, bx1, h_bottom), fill=color)

        if is_peak:
            v_txt = str(h["count"])
            vw = _text_width(draw, v_txt, f_val)
            draw.text((bx0 + (h_bar_w - vw) / 2, by0 - 25), v_txt, fill=OCHRE, font=f_val)

        if i % 3 == 0:
            lbl = f"{i:02d}"
            lw = _text_width(draw, lbl, f_axis)
            draw.text((bx0 + (h_bar_w - lw) / 2, h_bottom + 18), lbl, fill=INK_MUTED, font=f_axis)

    _draw_footer(draw, 2, TOTAL_SLIDES, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 3: Top Contributors Leaderboard (Gold / Silver / Bronze + Ledger) ----

def _format_member_habits(m: dict[str, Any], t: dict[str, Any]) -> str:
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
    return " · ".join(tags)


def _render_leaderboard_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas()
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        title=t["c3_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
    )

    members = analytics["members"][:8]
    max_msgs = max((m["message_count"] for m in members), default=1) or 1

    f_spot_rank = _load_display_font(44, weight=700)
    f_spot_medal = _load_mono_font(15, semibold=True)
    f_spot_name = _load_display_font(34, weight=700)
    f_spot_stat = _load_mono_font(23, semibold=True)
    f_spot_meta = _load_sans_font(20, weight=400)

    f_rank = _load_mono_font(23, semibold=True)
    f_medal_lbl = _load_mono_font(15, semibold=True)
    f_name = _load_sans_font(26, weight=600)
    f_stat = _load_mono_font(21, semibold=True)
    f_share = _load_mono_font(20, semibold=False)
    f_meta = _load_sans_font(19, weight=400)

    if not members:
        draw.text((MARGIN_X, y + 40), t["no_msgs"], fill=INK_MUTED, font=f_name)
    else:
        # 1. Gold Lead Contributor Spotlight (#1)
        lead = members[0]
        sp_y0, sp_y1 = y + 4, y + 182
        draw.rounded_rectangle((MARGIN_X, sp_y0, CARD_WIDTH - MARGIN_X, sp_y1), radius=14, fill=SURFACE, outline=RULE, width=1)

        draw.text((MARGIN_X + 30, sp_y0 + 24), "01", fill=GOLD, font=f_spot_rank)
        draw.text((MARGIN_X + 32, sp_y0 + 82), t["medals"][0], fill=GOLD, font=f_spot_medal)

        stat_str = f"{t['msgs_short'].format(n=f'{lead['message_count']:,}')} · {t['share_short'].format(pct=lead['share_pct'])}"
        sw = _text_width(draw, stat_str, f_spot_stat)
        draw.text((CARD_WIDTH - MARGIN_X - 30 - sw, sp_y0 + 38), stat_str, fill=GOLD, font=f_spot_stat)

        spot_x = MARGIN_X + 146
        name_max_w = (CARD_WIDTH - MARGIN_X - 30 - int(sw) - 24) - spot_x
        lead_name = resolve_member_nickname(lead["display_name"]) or lead["display_name"]
        draw.text((spot_x, sp_y0 + 30), _fit_text(draw, lead_name, f_spot_name, max(name_max_w, 180)), fill=INK_PRIMARY, font=f_spot_name)

        bar_x0 = spot_x
        bar_x1 = CARD_WIDTH - MARGIN_X - 30
        bar_y0 = sp_y0 + 98
        draw.rounded_rectangle((bar_x0, bar_y0, bar_x1, bar_y0 + 8), radius=4, fill=GOLD)

        habits = _format_member_habits(lead, t)
        draw.text((bar_x0, sp_y0 + 124), _fit_text(draw, habits, f_spot_meta, bar_x1 - bar_x0), fill=INK_MUTED, font=f_spot_meta)

        # 2. Ranks 2..8 (Silver, Bronze, then Stone editorial ledger)
        rest = members[1:]
        list_y0 = sp_y1 + 24
        avail_h = (CARD_HEIGHT - 116) - list_y0
        row_h = min(108, avail_h // max(len(rest), 1))

        for idx, m in enumerate(rest, start=2):
            ry = list_y0 + (idx - 2) * row_h
            if idx > 2:
                draw.line([(MARGIN_X, ry), (CARD_WIDTH - MARGIN_X, ry)], fill=RULE_SUBTLE, width=1)

            rank_color = MEDAL_COLORS[idx - 1] if idx <= 3 else INK_DIM
            draw.text((MARGIN_X + 8, ry + 16), f"{idx:02d}", fill=rank_color, font=f_rank)
            if idx <= 3:
                draw.text((MARGIN_X + 8, ry + 48), t["medal_short"][idx - 1], fill=rank_color, font=f_medal_lbl)

            cnt_str = t["msgs_short"].format(n=f"{m['message_count']:,}")
            pct_str = t["share_short"].format(pct=m["share_pct"])
            pct_w = _text_width(draw, pct_str, f_share)
            cnt_w = _text_width(draw, cnt_str, f_stat)

            draw.text((CARD_WIDTH - MARGIN_X - pct_w, ry + 20), pct_str, fill=INK_DIM, font=f_share)
            draw.text((CARD_WIDTH - MARGIN_X - pct_w - 22 - cnt_w, ry + 19), cnt_str, fill=INK_PRIMARY, font=f_stat)

            name_x = MARGIN_X + 78
            name_avail = (CARD_WIDTH - MARGIN_X - int(pct_w) - int(cnt_w) - 44) - name_x
            member_name = resolve_member_nickname(m["display_name"]) or m["display_name"]
            draw.text((name_x, ry + 16), _fit_text(draw, member_name, f_name, max(name_avail, 160)), fill=INK_PRIMARY, font=f_name)

            b_x0 = name_x
            b_x1 = CARD_WIDTH - MARGIN_X
            b_y0 = ry + 56
            draw.rounded_rectangle((b_x0, b_y0, b_x1, b_y0 + 6), radius=3, fill=SURFACE_ALT)
            fill_w = max(int((b_x1 - b_x0) * (m["message_count"] / max_msgs)), 12)
            bar_color = MEDAL_COLORS[idx - 1] if idx <= 3 else STONE_BAR
            draw.rounded_rectangle((b_x0, b_y0, b_x0 + fill_w, b_y0 + 6), radius=3, fill=bar_color)

            draw.text((name_x, ry + 70), _fit_text(draw, _format_member_habits(m, t), f_meta, b_x1 - b_x0), fill=INK_MUTED, font=f_meta)

    _draw_footer(draw, 3, TOTAL_SLIDES, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 4: Year-End Honors (Gold / Silver / Bronze per Category) ----

def _select_awards_for_card(raw_awards: list[dict[str, Any]], max_tiles: int = 8) -> list[dict[str, Any]]:
    """Select up to `max_tiles` awards, ensuring `gone_not_forgotten` is included when present."""
    if len(raw_awards) <= max_tiles:
        return raw_awards
    selected = list(raw_awards[:max_tiles])
    if not any(a["id"] == "gone_not_forgotten" for a in selected):
        gone = next((a for a in raw_awards if a["id"] == "gone_not_forgotten"), None)
        if gone is not None:
            selected[-1] = gone
    return selected


def _localize_award_spec(award: dict[str, Any], t: dict[str, Any]) -> tuple[str, str]:
    loc = t["awards"].get(award["id"])
    if loc:
        title, detail_tpl = loc
        return title, detail_tpl
    return award["title"], "{val}"


def _award_podium(award: dict[str, Any]) -> list[dict[str, Any]]:
    podium = award.get("podium")
    if podium:
        return podium[:3]
    return [{"place": 1, "medal": "gold", "name": award["winner"], "value": award["value"]}]


def _render_awards_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas()
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        title=t["c4_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
    )

    awards = _select_awards_for_card(analytics.get("awards_preview", []), max_tiles=8)

    f_cat = _load_sans_font(21, weight=600)
    f_gold_name = _load_display_font(24, weight=700)
    f_runner_name = _load_sans_font(20, weight=500)
    f_medal = _load_mono_font(16, semibold=True)
    f_val_gold = _load_mono_font(18, semibold=True)
    f_val_sub = _load_mono_font(17, semibold=False)

    if not awards:
        draw.text((MARGIN_X, y + 40), t["no_awards"], fill=INK_MUTED, font=f_gold_name)
    else:
        grid_y0 = y + 4
        grid_y1 = CARD_HEIGHT - 116
        has_closing = len(awards) % 2 == 1
        paired = awards[:-1] if has_closing else awards
        closing = awards[-1] if has_closing else None

        num_rows = len(paired) // 2 + (1 if closing else 0)
        row_h = min(240, (grid_y1 - grid_y0) // max(num_rows, 1))
        col_gap = 48
        col_w = (CONTENT_W - col_gap) // 2
        mid_x = MARGIN_X + col_w + col_gap // 2

        def _draw_award_block(x0: int, y0: int, width: int, award: dict[str, Any], is_lead: bool = False) -> None:
            a_title, detail_tpl = _localize_award_spec(award, t)
            cat_color = VERMILION if is_lead else INK_MUTED
            draw.text((x0, y0 + 18), _fit_text(draw, a_title, f_cat, width), fill=cat_color, font=f_cat)

            podium = _award_podium(award)
            row_offsets = (58, 108, 148)
            for p_idx, entry in enumerate(podium[:3]):
                ry = y0 + row_offsets[p_idx]
                m_color = MEDAL_COLORS[p_idx]
                rank_tag = f"{p_idx + 1:02d}"

                draw.text((x0, ry + (5 if p_idx == 0 else 4)), rank_tag, fill=m_color, font=f_medal)

                val_str = detail_tpl.format(val=entry["value"])
                v_font = f_val_gold if p_idx == 0 else f_val_sub
                vw = _text_width(draw, val_str, v_font)
                val_x = x0 + width - vw
                draw.text((val_x, ry + (5 if p_idx == 0 else 4)), val_str, fill=m_color if p_idx == 0 else INK_DIM, font=v_font)

                name_x = x0 + 38
                name_max = max(int(val_x - name_x - 16), 80)
                n_font = f_gold_name if p_idx == 0 else f_runner_name
                n_color = INK_PRIMARY if p_idx == 0 else INK_MUTED
                entry_name = resolve_member_nickname(entry["name"]) or entry["name"]
                draw.text((name_x, ry), _fit_text(draw, entry_name, n_font, name_max), fill=n_color, font=n_font)

        # Render paired 2-column hairline-ruled editorial honors
        for idx, award in enumerate(paired):
            col = idx % 2
            row = idx // 2
            x0 = MARGIN_X + col * (col_w + col_gap)
            y0 = grid_y0 + row * row_h

            if row > 0 and col == 0:
                draw.line([(MARGIN_X, y0), (CARD_WIDTH - MARGIN_X, y0)], fill=RULE, width=1)

            _draw_award_block(x0, y0, col_w, award, is_lead=(idx == 0))

        num_pair_rows = len(paired) // 2
        if num_pair_rows > 0:
            draw.line([(mid_x, grid_y0 + 14), (mid_x, grid_y0 + num_pair_rows * row_h - 14)], fill=RULE, width=1)

        if closing is not None:
            cy0 = grid_y0 + num_pair_rows * row_h
            if num_pair_rows > 0:
                draw.line([(MARGIN_X, cy0), (CARD_WIDTH - MARGIN_X, cy0)], fill=RULE, width=1)
            _draw_award_block(MARGIN_X, cy0, CONTENT_W, closing, is_lead=(num_pair_rows == 0))

    _draw_footer(draw, 4, TOTAL_SLIDES, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Card 5: Most Discussed Themes (Text + Voice + Video) ----

def _draw_stacked_modality_bar(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    height: int,
    *,
    text_n: int,
    voice_n: int,
    video_n: int,
    max_total: int,
    is_lead: bool = False,
) -> None:
    """Draw a clean proportional stacked bar encoding Text (Vermilion/Stone), Voice (Sage), Video (Gold)."""
    radius = max(height // 2, 2)
    draw.rounded_rectangle((x0, y0, x1, y0 + height), radius=radius, fill=SURFACE_ALT)

    total = text_n + voice_n + video_n
    if total <= 0 or max_total <= 0:
        return

    full_w = max(int((x1 - x0) * (total / max_total)), 18)
    segments = [
        (text_n, VERMILION if is_lead else STONE_BAR),
        (voice_n, SAGE),
        (video_n, GOLD),
    ]
    active = [(n, col) for n, col in segments if n > 0]
    if not active:
        return

    # Allocate widths cleanly so sum == full_w and non-zero segments remain visible
    raw_widths = [max(int(round(full_w * (n / total))), 6) for n, _ in active]
    diff = full_w - sum(raw_widths)
    if diff != 0:
        raw_widths[0] = max(raw_widths[0] + diff, 4)

    cx = x0
    for idx, ((_, col), seg_w) in enumerate(zip(active, raw_widths)):
        sx1 = min(cx + seg_w, x0 + full_w)
        if sx1 <= cx:
            continue
        if len(active) == 1:
            draw.rounded_rectangle((cx, y0, sx1, y0 + height), radius=radius, fill=col)
        else:
            draw.rectangle((cx, y0, sx1, y0 + height), fill=col)
            if idx == 0:
                draw.rounded_rectangle((cx, y0, min(cx + radius * 2, sx1), y0 + height), radius=radius, fill=col)
            if idx == len(active) - 1:
                draw.rounded_rectangle((max(sx1 - radius * 2, cx), y0, sx1, y0 + height), radius=radius, fill=col)
        cx = sx1


def _render_themes_card(analytics: dict[str, Any], out_path: Path, t: dict[str, Any]) -> None:
    img = _make_canvas()
    draw = ImageDraw.Draw(img)

    y = _draw_header(
        draw,
        title=t["c5_title"],
        chat_title=analytics["chat_title"],
        year=analytics["year"],
        t=t,
    )

    is_uk = t is STRINGS["uk"]
    themes = (analytics.get("discussed_themes") or [])[:6]
    sources = analytics.get("theme_sources") or {"text": 0, "voice": 0, "video": 0, "total": 0}

    # 1. Source Modality Strip (Text / Voice / Video analyzed counts + color key)
    f_src_lbl = _load_sans_font(20, weight=500)
    f_src_val = _load_mono_font(24, semibold=True)

    src_y = y + 4
    src_items = [
        (t["themes_src_text"], sources.get("text", 0), VERMILION),
        (t["themes_src_voice"], sources.get("voice", 0), SAGE),
        (t["themes_src_video"], sources.get("video", 0), GOLD),
    ]
    col_w = CONTENT_W // 3
    for idx, (lbl, cnt, color) in enumerate(src_items):
        cx = MARGIN_X + idx * col_w
        if idx > 0:
            draw.line([(cx - 18, src_y + 4), (cx - 18, src_y + 52)], fill=RULE, width=1)
        pad_l = 12 if idx > 0 else 0
        draw.rectangle((cx + pad_l, src_y + 16, cx + pad_l + 12, src_y + 28), fill=color)
        draw.text((cx + pad_l + 22, src_y + 10), lbl, fill=INK_MUTED, font=f_src_lbl)
        cnt_str = f"{cnt:,}"
        cw = _text_width(draw, cnt_str, f_src_val)
        right_edge = CARD_WIDTH - MARGIN_X if idx == 2 else cx + col_w - 28
        draw.text((right_edge - cw, src_y + 8), cnt_str, fill=INK_PRIMARY, font=f_src_val)

    draw.line([(MARGIN_X, src_y + 66), (CARD_WIDTH - MARGIN_X, src_y + 66)], fill=RULE, width=1)

    content_y = src_y + 90
    f_spot_rank = _load_display_font(42, weight=700)
    f_spot_title = _load_display_font(30, weight=700)
    f_spot_stat = _load_mono_font(22, semibold=True)
    f_spot_meta = _load_sans_font(19, weight=400)
    f_spot_split = _load_mono_font(17, semibold=False)

    f_rank = _load_mono_font(22, semibold=True)
    f_title = _load_sans_font(24, weight=600)
    f_stat = _load_mono_font(20, semibold=True)
    f_meta = _load_sans_font(18, weight=400)
    f_split = _load_mono_font(16, semibold=False)

    if not themes:
        draw.text((MARGIN_X, content_y + 30), _fit_text(draw, t["themes_empty"], f_title, CONTENT_W), fill=INK_MUTED, font=f_title)
    else:
        max_mentions = max((th["total_mentions"] for th in themes), default=1) or 1

        # 2. Lead Theme Spotlight (#1)
        lead = themes[0]
        lead_title = lead["title_uk"] if is_uk else lead["title_en"]
        sp_y0, sp_y1 = content_y, content_y + 190
        draw.rounded_rectangle((MARGIN_X, sp_y0, CARD_WIDTH - MARGIN_X, sp_y1), radius=14, fill=SURFACE, outline=RULE, width=1)

        draw.text((MARGIN_X + 30, sp_y0 + 26), "01", fill=VERMILION, font=f_spot_rank)

        stat_str = t["themes_mentions"].format(n=f"{lead['total_mentions']:,}")
        sw = _text_width(draw, stat_str, f_spot_stat)
        draw.text((CARD_WIDTH - MARGIN_X - 30 - sw, sp_y0 + 36), stat_str, fill=VERMILION, font=f_spot_stat)

        spot_x = MARGIN_X + 132
        title_avail = (CARD_WIDTH - MARGIN_X - 30 - int(sw) - 24) - spot_x
        draw.text((spot_x, sp_y0 + 30), _fit_text(draw, lead_title, f_spot_title, max(title_avail, 180)), fill=INK_PRIMARY, font=f_spot_title)

        bar_x1 = CARD_WIDTH - MARGIN_X - 30
        _draw_stacked_modality_bar(
            draw,
            spot_x,
            sp_y0 + 96,
            bar_x1,
            10,
            text_n=lead.get("text_mentions", 0),
            voice_n=lead.get("voice_mentions", 0),
            video_n=lead.get("video_mentions", 0),
            max_total=max_mentions,
            is_lead=True,
        )

        split_str = t["themes_breakdown"].format(
            t=lead.get("text_mentions", 0),
            v=lead.get("voice_mentions", 0),
            vid=lead.get("video_mentions", 0),
        )
        spw = _text_width(draw, split_str, f_spot_split)
        draw.text((bar_x1 - spw, sp_y0 + 132), split_str, fill=INK_DIM, font=f_spot_split)

        kw_str = " · ".join(lead.get("top_keywords", [])[:3])
        if kw_str:
            draw.text(
                (spot_x, sp_y0 + 130),
                _fit_text(draw, kw_str, f_spot_meta, max(int(bar_x1 - spw - spot_x - 20), 100)),
                fill=INK_MUTED,
                font=f_spot_meta,
            )

        # 3. Remaining Themes (#2..#6) in clean hairline-separated editorial ledger
        rest = themes[1:]
        if rest:
            list_y0 = sp_y1 + 24
            avail_h = (CARD_HEIGHT - 116) - list_y0
            row_h = min(134, avail_h // max(len(rest), 1))

            for idx, th in enumerate(rest, start=2):
                ry = list_y0 + (idx - 2) * row_h
                if idx > 2:
                    draw.line([(MARGIN_X, ry), (CARD_WIDTH - MARGIN_X, ry)], fill=RULE_SUBTLE, width=1)

                th_title = th["title_uk"] if is_uk else th["title_en"]
                draw.text((MARGIN_X + 8, ry + 20), f"{idx:02d}", fill=INK_DIM, font=f_rank)

                cnt_str = t["themes_mentions"].format(n=f"{th['total_mentions']:,}")
                cw = _text_width(draw, cnt_str, f_stat)
                draw.text((CARD_WIDTH - MARGIN_X - cw, ry + 22), cnt_str, fill=INK_PRIMARY, font=f_stat)

                name_x = MARGIN_X + 74
                name_avail = (CARD_WIDTH - MARGIN_X - int(cw) - 24) - name_x
                draw.text((name_x, ry + 18), _fit_text(draw, th_title, f_title, max(name_avail, 160)), fill=INK_PRIMARY, font=f_title)

                _draw_stacked_modality_bar(
                    draw,
                    name_x,
                    ry + 62,
                    CARD_WIDTH - MARGIN_X,
                    7,
                    text_n=th.get("text_mentions", 0),
                    voice_n=th.get("voice_mentions", 0),
                    video_n=th.get("video_mentions", 0),
                    max_total=max_mentions,
                    is_lead=False,
                )

                r_split = t["themes_breakdown"].format(
                    t=th.get("text_mentions", 0),
                    v=th.get("voice_mentions", 0),
                    vid=th.get("video_mentions", 0),
                )
                rsw = _text_width(draw, r_split, f_split)
                draw.text((CARD_WIDTH - MARGIN_X - rsw, ry + 84), r_split, fill=INK_DIM, font=f_split)

                r_kw = " · ".join(th.get("top_keywords", [])[:3])
                if r_kw:
                    draw.text(
                        (name_x, ry + 82),
                        _fit_text(draw, r_kw, f_meta, max(int(CARD_WIDTH - MARGIN_X - rsw - name_x - 20), 100)),
                        fill=INK_MUTED,
                        font=f_meta,
                    )

    _draw_footer(draw, 5, TOTAL_SLIDES, t)
    img.save(out_path, format="PNG", optimize=True)


# ---- Public API ----

CARD_SPECS = [
    ("overview", "01_overview.png", _render_overview_card),
    ("activity", "02_activity.png", _render_activity_card),
    ("leaderboard", "03_leaderboard.png", _render_leaderboard_card),
    ("awards", "04_awards.png", _render_awards_card),
    ("themes", "05_themes.png", _render_themes_card),
]


def get_infographics_dir(base_data_dir: Path, chat_id: int, year: int) -> Path:
    return base_data_dir / "infographics" / f"{chat_id}_{year}"


def generate_infographics(
    analytics: dict[str, Any],
    base_data_dir: Path,
    language: str = "auto",
) -> list[dict[str, Any]]:
    """Generate all 4 editorial PNG infographic cards for a chat & year."""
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
