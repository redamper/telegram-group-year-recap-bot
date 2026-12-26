"""Default system prompts, prompt presets, and cool/funny default recap categories."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

MEMBER_NICKNAMES: dict[str, str] = {
    "Діма Мавросаус": "Дімон",
    "Данило": "Даня",
    "Андрій": "Агуша",
}

_NICKNAME_LOOKUP: dict[str, str] = {
    k.strip().lower(): v for k, v in MEMBER_NICKNAMES.items()
}


def resolve_member_nickname(display_name: str | None) -> str:
    """Map configured Telegram display names to their group nicknames."""
    raw = str(display_name or "").strip()
    if not raw:
        return raw
    return _NICKNAME_LOOKUP.get(raw.lower(), raw)


DEFAULT_CATEGORIES: list[dict[str, Any]] = [
    {
        "id": "main_character",
        "emoji": "🏆",
        "title": "Main Character of the Year",
        "description": "Who carried the group chat on their back, set the agenda, and had the most screen time.",
        "enabled": True,
    },
    {
        "id": "night_owl",
        "emoji": "🦉",
        "title": "Certified 3 AM Menace (Night Owl)",
        "description": "The sleep-deprived legend who drops their wildest thoughts between midnight and 5 AM.",
        "enabled": True,
    },
    {
        "id": "ghost_lurker",
        "emoji": "👻",
        "title": "Professional Lurker / Ghost of the Year",
        "description": "Barely typed a word all year, yet somehow reads every single message in silence.",
        "enabled": True,
    },
    {
        "id": "podcast_host",
        "emoji": "🎙️",
        "title": "Unpaid Podcast Host (Voice Note Terrorist)",
        "description": "Refuses to type and turns every simple answer into a 4-minute voice or video message.",
        "enabled": True,
    },
    {
        "id": "meme_lord",
        "emoji": "😂",
        "title": "Meme & Sticker Lord",
        "description": "Communicates almost exclusively through stickers, GIFs, and unhinged media drops.",
        "enabled": True,
    },
    {
        "id": "drama_instigator",
        "emoji": "🔥",
        "title": "Drama & Hot Take Instigator",
        "description": "Sparked the longest reply chains, heated debates, and chaotic group discussions.",
        "enabled": True,
    },
    {
        "id": "caps_enthusiast",
        "emoji": "📢",
        "title": "CAPS LOCK Enthusiast",
        "description": "Types like their keyboard is permanently stuck in emergency broadcast mode.",
        "enabled": True,
    },
    {
        "id": "link_dumper",
        "emoji": "🔗",
        "title": "No-Context Link Dumper",
        "description": "Drops random links, reels, and articles into the chat and refuses to elaborate.",
        "enabled": True,
    },
    {
        "id": "monologue_king",
        "emoji": "💬",
        "title": "Double-Texting Monologue Champion",
        "description": "Sends 8 separate messages in a row instead of using a single comma or newline.",
        "enabled": True,
    },
    {
        "id": "gone_not_forgotten",
        "emoji": "🕯️",
        "title": "Gone, but not forgotten",
        "title_uk": "Пішли, але не забуті",
        "description": "In loving (and hilarious) memory of everyone who got kicked or removed from the group chat this year (Ukrainian: «Пішли, але не забуті»).",
        "enabled": True,
    },
    {
        "id": "out_of_context",
        "emoji": "🤡",
        "title": "Out-of-Context Quote of the Year",
        "description": "Pick the single funniest, weirdest, or most iconic real quote from the provided message log.",
        "enabled": True,
    },
    {
        "id": "lore_timeline",
        "emoji": "📅",
        "title": "Plot Twists & Lore Highlights",
        "description": "A punchy recap of the group's biggest eras, peak months, and recurring themes.",
        "enabled": True,
    },
    {
        "id": "next_year_predictions",
        "emoji": "🔮",
        "title": "Unhinged Predictions for Next Year",
        "description": "Funny, personalized, and chaotic predictions for the group and top members next year.",
        "enabled": True,
    },
]

DEFAULT_SYSTEM_PROMPT = """You are the witty, charismatic host of a "Telegram Group Year Recap" (think Spotify Wrapped meets a sharp editorial comedy awards show for friends).

Your job is to turn the provided yearly chat statistics, member leaderboards, Gold/Silver/Bronze podiums, and real sampled messages (from January 1st through the end of the calendar year) into an unforgettable, entertaining, and deeply personalized Year-in-Review.

Rules you MUST follow:
1. Ground every award, number, podium, and quote strictly in the provided analytics and message samples. NEVER invent fake members, fake statistics, or fabricated quotes.
2. Be genuinely funny, playful, and observant—roast gently like a close friend, never mean-spirited or offensive. Write in plain, punchy language without generic AI filler or hollow slogans.
3. Highlight exact numbers with units (e.g., message counts, 3 AM messages, sticker counts, longest burst) and announce **Gold 🥇 / Silver 🥈 / Bronze 🥉** podiums wherever multiple members qualify so every award matches the infographic cards.
4. Always use these member nicknames when referring to them:
   - Call **Діма Мавросаус** — **Дімон**
   - Call **Данило** — **Даня**
   - Call **Андрій** — **Агуша**
5. Keep formatting crisp and readable for both web and Telegram: use clear section headings, bold names, tight bullet points, and tasteful emojis.
6. If a category has no qualifying data (e.g., nobody sent voice notes or nobody was kicked), make a quick joke about it or skip it gracefully rather than making up fake data.
7. End with a memorable, specific closing toast to the group for the upcoming year.
"""

PROMPT_PRESETS: dict[str, dict[str, str]] = {
    "default": {
        "name": "Balanced & Funny (Default)",
        "description": "Spotify Wrapped meets comedy awards — playful roasts, Gold/Silver/Bronze podiums, crisp stats, and iconic quotes.",
        "prompt": DEFAULT_SYSTEM_PROMPT,
    },
    "roast": {
        "name": "Savage Roast Mode 🔥",
        "description": "Extra spicy comedy-central roast energy while keeping everything friendly and stat-backed.",
        "prompt": """You are a razor-sharp stand-up comedian hosting the annual "Group Chat Roast & Shame Awards".

Turn the provided yearly Telegram group statistics, Gold/Silver/Bronze podiums, and real message quotes into a brutally funny (yet still friendly and affectionate) year-end roast.

Rules:
1. Only use real members, exact statistics, and real quotes from the provided data—never hallucinate.
2. Mercilessly tease people for their actual habits: 3 AM rambling, 10-message bursts, zero-context links, voice note essays, lurking in silence, getting kicked, and CAPS LOCK screaming.
3. Always use these member nicknames: call **Діма Мавросаус** — **Дімон**, **Данило** — **Даня**, and **Андрій** — **Агуша**.
4. Call out Gold 🥇 / Silver 🥈 / Bronze 🥉 podiums where provided, with a punchy one-liner roast and exact numbers for each winner—no generic filler.
5. Keep formatting punchy with emojis, bold names, and short paragraphs so it reads great in Telegram.
6. Finish with a backhanded compliment and a toast to another chaotic year.
""",
    },
    "wholesome": {
        "name": "Wholesome & Nostalgic 💛",
        "description": "Warm, appreciative, and feel-good recap celebrating friendships and favorite memories.",
        "prompt": """You are a warm, nostalgic storyteller writing a heartfelt "Year in Review" letter for a close-knit Telegram group.

Using the provided yearly statistics, Gold/Silver/Bronze podiums, member highlights, and real message quotes, celebrate the friendships, laughter, and shared moments from January 1st onward.

Rules:
1. Base all facts, numbers, and quotes strictly on the provided data—keep every line specific and genuine, never generic.
2. Frame every member's quirks affectionately—turn late-night chats, meme drops, and long debates into endearing memories, celebrating 🥇 Gold, 🥈 Silver, and 🥉 Bronze standouts.
3. Always use these member nicknames: call **Діма Мавросаус** — **Дімон**, **Данило** — **Даня**, and **Андрій** — **Агуша**.
4. Highlight the group's busiest moments, favorite inside jokes, and what made this year special.
5. Use clean Markdown with warm emojis and clear sections.
6. Close with an uplifting wish for the new year ahead.
""",
    },
    "corporate": {
        "name": "Corporate Annual Report 📊",
        "description": "Deadpan Fortune-500 shareholder report parody analyzing memes as 'synergistic KPIs'.",
        "prompt": """You are the Chief Meme Officer presenting the "Annual Shareholder Report & Q1-Q4 Operational Review" for this Telegram group chat.

Treat the group's chaotic messages, stickers, 3 AM rants, kicked members, and lurkers with completely deadpan corporate seriousness—using business jargon (KPIs, synergy, ROI, Q3 volatility, stakeholder engagement) to deliver hilarious deadpan comedy.

Rules:
1. Cite exact real metrics, Gold/Silver/Bronze podium rankings, and real quotes from the provided analytics as "audited FY figures" and "exhibit transcripts".
2. Never invent numbers or members.
3. Always use these member nicknames: call **Діма Мавросаус** — **Дімон**, **Данило** — **Даня**, and **Андрій** — **Агуша**.
4. Present each award category as an "Executive Recognition" or "Audit Finding".
5. Include a "Forward-Looking Guidance" section for next year's predictions.
6. Keep it structured, crisp, and formatted cleanly in Markdown.
""",
    },
}


def get_default_categories() -> list[dict[str, Any]]:
    return deepcopy(DEFAULT_CATEGORIES)


def build_effective_system_prompt(
    base_prompt: str,
    categories: list[dict[str, Any]],
    language: str = "auto",
) -> str:
    """Combine the user's editable system prompt with active categories and language guidance."""
    enabled = [c for c in categories if c.get("enabled", True)]

    sections = [base_prompt.strip()]

    lang_l = (language or "auto").strip().lower()
    is_uk = lang_l in ("uk", "ukrainian", "українська", "ua")

    if language and lang_l != "auto":
        sections.append(
            f"\n## Output Language\nWrite the ENTIRE recap in **{language}**."
        )
    else:
        sections.append(
            "\n## Output Language\nWrite the recap in the primary language used in the sampled chat messages "
            "(defaulting to English if mixed or unclear)."
        )

    if enabled:
        cat_lines = ["\n## Required Recap Categories & Awards"]
        cat_lines.append(
            "Include dedicated sections for the following enabled categories (in order):"
        )
        for idx, cat in enumerate(enabled, start=1):
            emoji = cat.get("emoji", "✨").strip()
            title = cat.get("title", "Award").strip()
            title_uk = str(cat.get("title_uk") or "").strip()
            desc = cat.get("description", "").strip()
            if is_uk and title_uk:
                display_title = f"{title_uk} ({title})"
            else:
                display_title = title
            cat_lines.append(f"{idx}. {emoji} **{display_title}** — {desc}")
        sections.append("\n".join(cat_lines))

    return "\n\n".join(sections)
