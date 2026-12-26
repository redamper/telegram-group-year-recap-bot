"""Deterministic yearly analytics engine for Telegram group chats (Jan 1st -> Dec 31st)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.database import Database
from app.prompts import resolve_member_nickname

URL_RE = re.compile(r"https?://\S+|www\.\S+|t\.me/\S+", re.IGNORECASE)
_MEDIA_TAG_RE = re.compile(
    r"\[(?:voice|video\s*note|video|sticker|photo|gif|animation|audio|document)\]",
    re.IGNORECASE,
)
WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁіїєґІЇЄҐ0-9']{3,}")
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "]"
)
LAUGH_RE = re.compile(
    r"(?:haha+|hehe+|lmao+|lmfao+|rofl+|lol+|ахах+|хаха+|ржу|кек|😂|🤣|💀)",
    re.IGNORECASE,
)

STOPWORDS = {
    # English
    "the", "and", "for", "that", "this", "with", "you", "are", "was", "have",
    "from", "not", "but", "what", "all", "were", "when", "your", "can", "just",
    "like", "about", "they", "out", "get", "one", "would", "there", "been",
    "will", "more", "some", "into", "than", "then", "them", "only", "also",
    "its", "really", "very", "here", "how", "why", "who", "did", "does", "dont",
    "don't", "cant", "can't", "thats", "that's", "youre", "going", "know",
    "yeah", "okay", "still", "even", "much", "many", "well", "good", "nice",
    "wait", "look", "need", "want", "make", "made", "time", "today", "tomorrow",
    "yesterday", "could", "should", "their", "where", "back", "over", "think",
    "right", "actually", "literally", "someone", "something", "everyone",
    "voice", "video", "note", "sticker", "photo", "message", "messages", "sent",
    # Russian
    "что", "это", "как", "так", "для", "или", "все", "уже", "еще", "ещё", "просто",
    "если", "там", "тут", "вот", "был", "была", "было", "были", "будет", "меня",
    "тебя", "привет", "хорошо", "можно", "надо", "сейчас", "потом", "очень",
    "вообще", "кстати", "типа", "короче", "давай", "когда", "почему", "тоже",
    # Ukrainian
    "але", "що", "це", "як", "для", "або", "вже", "ще", "якщо", "привіт", "добре",
    "давай", "можна", "треба", "буде", "мене", "тебе", "його", "вона", "вони",
    "коли", "куди", "чому", "також", "було", "були", "буду", "немає", "тільки",
    "через", "після", "перед", "зараз", "потім", "завжди", "ніколи", "усім",
    "всім", "дуже", "може", "сьогодні", "завтра", "вчора", "просто", "навіть",
    "повідомлення", "номер",
}

# Semantic theme definitions (EN + UK + RU keyword stems)
THEME_DEFINITIONS: list[dict[str, Any]] = [
    {
        "id": "work_tech",
        "title_en": "Work, Tech & Coding",
        "title_uk": "Робота, IT та код",
        "exact": {"git", "api", "sql", "llm", "gpu", "cpu", "bug", "dev", "код", "баг"},
        "prefixes": (
            "deploy", "prod", "code", "codin", "server", "work", "office", "meeting",
            "deadline", "startup", "project", "client", "salary", "zoom", "jira",
            "python", "docker", "release", "commit", "feature", "founder", "launch",
            "робот", "офіс", "проєкт", "проект", "дедлайн", "сервер", "зарплат",
            "мітинг", "клієнт", "бізнес", "стартап", "працю", "запуск", "реліз",
            "работ", "офис", "клиент", "бизнес", "созвон",
        ),
    },
    {
        "id": "food_coffee",
        "title_en": "Food, Coffee & Drinks",
        "title_uk": "Їжа, кава та напої",
        "exact": {"bar", "pub", "eat", "tea", "бар", "паб", "їжа", "їсти", "чай"},
        "prefixes": (
            "coffee", "pizza", "sushi", "burger", "beer", "wine", "lunch", "dinner",
            "breakfast", "food", "restaurant", "drink", "cafe", "ramen", "taco",
            "кав", "піц", "суш", "бургер", "пив", "вин", "обід", "вечер", "снідан",
            "ресторан", "кафе", "шаурм", "борщ", "вареник", "смачн",
            "кофе", "пицц", "ужин", "завтрак", "вкусн",
        ),
    },
    {
        "id": "travel_places",
        "title_en": "Travel, Trips & Places",
        "title_uk": "Подорожі та локації",
        "exact": {"map", "bus", "car", "kyiv", "lviv", "київ", "львів", "море", "гори"},
        "prefixes": (
            "trip", "travel", "flight", "hotel", "train", "metro", "taxi", "uber",
            "airport", "vacation", "beach", "mountain", "europe", "city", "park",
            "поїздк", "подорож", "літак", "готель", "потяг", "метро", "такс",
            "відпустк", "карпат", "вокзал", "аеропорт", "квиток", "дорог",
            "поездк", "путешеств", "самолет", "отпуск", "билет",
        ),
    },
    {
        "id": "entertainment",
        "title_en": "Movies, Music & Games",
        "title_uk": "Кіно, музика та ігри",
        "exact": {"cs2", "dota", "film", "song", "game", "кіно", "гра", "ігри", "ігор", "кино"},
        "prefixes": (
            "movie", "series", "netflix", "youtube", "music", "concert", "gaming",
            "steam", "playstation", "xbox", "anime", "podcast", "tiktok", "reels",
            "track", "album", "spotify", "trailer", "episode", "cinema",
            "фільм", "серіал", "музик", "пісн", "концерт", "стім", "аніме",
            "подкаст", "тікток", "рілс", "трек", "альбом", "грати", "гейм",
            "фильм", "сериал", "музык", "песн", "игр",
        ),
    },
    {
        "id": "sports_health",
        "title_en": "Sports, Gym & Sleep",
        "title_uk": "Спорт, зал і здоров'я",
        "exact": {"gym", "run", "fit", "зал", "біг", "сон", "бег"},
        "prefixes": (
            "workout", "running", "football", "soccer", "tennis", "sleep", "tired",
            "doctor", "health", "sport", "bike", "swim", "marathon", "training",
            "тренув", "футбол", "теніс", "спати", "втом", "лікар", "здоров",
            "спорт", "велик", "басейн", "пробіжк",
            "тренир", "врач", "здоров",
        ),
    },
    {
        "id": "memes_chaos",
        "title_en": "Memes, Jokes & Chaos",
        "title_uk": "Меми, жарти та хаос",
        "exact": {"meme", "joke", "wtf", "bruh", "lol", "мем", "меми", "хаос", "крінж"},
        "prefixes": (
            "memes", "funny", "cringe", "chaos", "drama", "roast", "based", "hilarious",
            "troll", "banter", "unhinged",
            "мемн", "жарт", "прикол", "драм", "смішн", "рофл", "трол",
            "шутк", "смешн", "кринж",
        ),
    },
    {
        "id": "money_shopping",
        "title_en": "Money, Crypto & Shopping",
        "title_uk": "Гроші, покупки та крипто",
        "exact": {"btc", "eth", "usd", "eur", "buy", "pay", "цін", "банк"},
        "prefixes": (
            "money", "price", "bought", "crypto", "bitcoin", "stock", "invest",
            "bank", "card", "shop", "order", "delivery", "discount", "budget",
            "грош", "ціна", "купи", "крипт", "біткоїн", "картк", "замов",
            "доставк", "знижк", "покупк", "витрат", "долар", "гривн",
            "деньг", "купил", "доставк",
        ),
    },
    {
        "id": "plans_weekend",
        "title_en": "Plans, Hangouts & Weekend",
        "title_uk": "Плани та зустрічі",
        "exact": {"plan", "meet", "pub", "план"},
        "prefixes": (
            "weekend", "friday", "saturday", "sunday", "party", "hangout", "plans",
            "tonight", "birthday", "gathering", "invite", "drinks",
            "вихідн", "п'ятниц", "субот", "неділ", "тусовк", "вечірк", "зустріч",
            "збира", "народж", "компані", "гулят",
            "выходн", "пятниц", "воскресен", "встреч", "гулят",
        ),
    },
]

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _is_caps_message(text: str) -> bool:
    cleaned = URL_RE.sub("", text)
    letters = [ch for ch in cleaned if ch.isalpha()]
    if len(letters) < 6:
        return False
    upper = sum(1 for ch in letters if ch.isupper())
    return (upper / len(letters)) >= 0.75


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_year_analytics(db: Database, chat_id: int, year: int | None = None) -> dict[str, Any]:
    """Analyze all messages in `chat_id` starting from Jan 1st of `year` (current calendar year by default)."""
    if year is None:
        year = datetime.now(timezone.utc).year

    chat = db.get_chat(chat_id)
    chat_title = chat["title"] if chat else f"Group {chat_id}"
    messages = db.get_messages_for_year(chat_id, year)
    kicked_events = db.get_chat_events_for_year(chat_id, year, event_type="kicked")
    kicked_members = _aggregate_kicked_members(kicked_events)

    monthly_counts = [0] * 12
    hourly_counts = [0] * 24
    weekday_counts = [0] * 7
    daily_counts: Counter[str] = Counter()

    if not messages:
        return {
            "chat_id": chat_id,
            "chat_title": chat_title,
            "year": year,
            "period_start": f"{year}-01-01",
            "period_end": f"{year}-12-31",
            "overview": {
                "total_messages": 0,
                "total_words": 0,
                "active_members": 0,
                "active_days": 0,
                "avg_messages_per_active_day": 0.0,
                "busiest_day": None,
                "busiest_hour": None,
                "peak_month": None,
                "longest_streak_days": 0,
                "first_message_at": None,
                "last_message_at": None,
            },
            "monthly_activity": [
                {"month": MONTH_NAMES[i], "count": 0} for i in range(12)
            ],
            "hourly_activity": [
                {"hour": f"{h:02d}:00", "count": 0} for h in range(24)
            ],
            "weekday_activity": [
                {"day": WEEKDAY_NAMES[d], "count": 0} for d in range(7)
            ],
            "members": [],
            "kicked_members": kicked_members,
            "awards_preview": _build_awards_preview([], kicked_members),
            "discussed_themes": [],
            "theme_sources": {"text": 0, "voice": 0, "video": 0, "total": 0},
            "notable_messages": [],
        }

    msg_by_id: dict[int, dict[str, Any]] = {}
    reply_counts_by_msg: Counter[int] = Counter()

    for m in messages:
        msg_by_id[m["message_id"]] = m
        r_id = m.get("reply_to_message_id")
        if r_id is not None:
            reply_counts_by_msg[int(r_id)] += 1

    # Per-member accumulators
    member_stats: dict[str, dict[str, Any]] = {}
    member_words: dict[str, Counter[str]] = defaultdict(Counter)
    member_emojis: dict[str, Counter[str]] = defaultdict(Counter)

    total_words = 0
    prev_user_id: str | None = None
    current_burst = 0

    for m in messages:
        uid = str(m["user_id"])
        dt = _parse_iso(m["sent_at"])
        text = (m.get("text") or "").strip()
        msg_type = m.get("message_type") or "text"
        resolved_name = resolve_member_nickname(m["user_display_name"]) or m["user_display_name"]

        monthly_counts[dt.month - 1] += 1
        hourly_counts[dt.hour] += 1
        weekday_counts[dt.weekday()] += 1
        daily_counts[dt.strftime("%Y-%m-%d")] += 1

        if uid not in member_stats:
            member_stats[uid] = {
                "user_id": uid,
                "display_name": resolved_name,
                "username": m.get("username"),
                "message_count": 0,
                "word_count": 0,
                "night_owl_count": 0,
                "early_bird_count": 0,
                "voice_count": 0,
                "video_note_count": 0,
                "sticker_count": 0,
                "photo_count": 0,
                "video_count": 0,
                "gif_count": 0,
                "media_total": 0,
                "link_count": 0,
                "question_count": 0,
                "caps_count": 0,
                "laugh_count": 0,
                "emoji_count": 0,
                "replies_sent": 0,
                "replies_received": 0,
                "forwarded_count": 0,
                "reactions_received": 0,
                "longest_burst": 0,
            }

        ms = member_stats[uid]
        ms["display_name"] = resolved_name
        if m.get("username"):
            ms["username"] = m["username"]
        ms["message_count"] += 1

        # Burst tracking
        if uid == prev_user_id:
            current_burst += 1
        else:
            prev_user_id = uid
            current_burst = 1
        if current_burst > ms["longest_burst"]:
            ms["longest_burst"] = current_burst

        # Time-of-day buckets
        if 0 <= dt.hour < 5:
            ms["night_owl_count"] += 1
        elif 5 <= dt.hour < 9:
            ms["early_bird_count"] += 1

        # Media types
        if msg_type == "voice":
            ms["voice_count"] += 1
            ms["media_total"] += 1
        elif msg_type == "video_note":
            ms["video_note_count"] += 1
            ms["media_total"] += 1
        elif msg_type == "sticker":
            ms["sticker_count"] += 1
            ms["media_total"] += 1
            if m.get("media_emoji"):
                member_emojis[uid][m["media_emoji"]] += 1
                ms["emoji_count"] += 1
        elif msg_type == "photo":
            ms["photo_count"] += 1
            ms["media_total"] += 1
        elif msg_type == "video":
            ms["video_count"] += 1
            ms["media_total"] += 1
        elif msg_type == "animation":
            ms["gif_count"] += 1
            ms["media_total"] += 1
        elif msg_type not in ("text",):
            ms["media_total"] += 1

        if m.get("forwarded_from"):
            ms["forwarded_count"] += 1

        if m.get("reply_to_message_id") is not None:
            ms["replies_sent"] += 1
            parent = msg_by_id.get(int(m["reply_to_message_id"]))
            if parent and str(parent["user_id"]) in member_stats:
                member_stats[str(parent["user_id"])]["replies_received"] += 1

        ms["reactions_received"] += int(m.get("reactions_count") or 0)

        if text:
            words = text.split()
            wc = len(words)
            ms["word_count"] += wc
            total_words += wc

            if URL_RE.search(text):
                ms["link_count"] += len(URL_RE.findall(text))
            if "?" in text:
                ms["question_count"] += 1
            if _is_caps_message(text):
                ms["caps_count"] += 1
            if LAUGH_RE.search(text):
                ms["laugh_count"] += 1

            emojis = EMOJI_RE.findall(text)
            if emojis:
                ms["emoji_count"] += len(emojis)
                member_emojis[uid].update(emojis)

            cleaned = _MEDIA_TAG_RE.sub(" ", URL_RE.sub("", text))
            for token in WORD_RE.findall(cleaned.lower()):
                if token not in STOPWORDS and not token.isdigit():
                    member_words[uid][token] += 1

    total_messages = len(messages)

    # Finalize member list
    members_list: list[dict[str, Any]] = []
    for uid, ms in member_stats.items():
        count = ms["message_count"]
        ms["share_pct"] = round((count / total_messages) * 100, 1)
        ms["avg_words_per_msg"] = round(ms["word_count"] / count, 1) if count else 0.0
        ms["podcast_total"] = ms["voice_count"] + ms["video_note_count"]
        ms["meme_total"] = ms["sticker_count"] + ms["gif_count"] + ms["photo_count"]
        ms["top_emojis"] = [e for e, _ in member_emojis[uid].most_common(5)]
        ms["top_words"] = [w for w, _ in member_words[uid].most_common(6)]
        members_list.append(ms)

    members_list.sort(key=lambda x: x["message_count"], reverse=True)

    # Streak calculation
    sorted_days = sorted(date.fromisoformat(d) for d in daily_counts.keys())
    longest_streak = 0
    curr_streak = 0
    prev_day: date | None = None
    for d in sorted_days:
        if prev_day and (d - prev_day) == timedelta(days=1):
            curr_streak += 1
        else:
            curr_streak = 1
        if curr_streak > longest_streak:
            longest_streak = curr_streak
        prev_day = d

    busiest_day_str, busiest_day_count = daily_counts.most_common(1)[0]
    busiest_hour_idx = max(range(24), key=lambda h: hourly_counts[h])
    peak_month_idx = max(range(12), key=lambda i: monthly_counts[i])

    # Pre-computed fun award leaders (with Gold/Silver/Bronze podiums) for dashboard cards & LLM grounding
    awards_preview = _build_awards_preview(members_list, kicked_members)

    # Most discussed themes across text, voice transcripts, and video/video-note transcripts
    discussed_themes, theme_sources = _extract_discussed_themes(messages)

    # Sample iconic & representative messages across the year
    notable_messages = _sample_notable_messages(messages, reply_counts_by_msg, max_total=45)

    return {
        "chat_id": chat_id,
        "chat_title": chat_title,
        "year": year,
        "period_start": f"{year}-01-01",
        "period_end": f"{year}-12-31",
        "overview": {
            "total_messages": total_messages,
            "total_words": total_words,
            "active_members": len(members_list),
            "active_days": len(daily_counts),
            "avg_messages_per_active_day": round(total_messages / max(len(daily_counts), 1), 1),
            "busiest_day": {"date": busiest_day_str, "count": busiest_day_count},
            "busiest_hour": {"hour": f"{busiest_hour_idx:02d}:00", "count": hourly_counts[busiest_hour_idx]},
            "peak_month": {"month": MONTH_NAMES[peak_month_idx], "count": monthly_counts[peak_month_idx]},
            "longest_streak_days": longest_streak,
            "first_message_at": messages[0]["sent_at"],
            "last_message_at": messages[-1]["sent_at"],
        },
        "monthly_activity": [
            {"month": MONTH_NAMES[i], "count": monthly_counts[i]} for i in range(12)
        ],
        "hourly_activity": [
            {"hour": f"{h:02d}:00", "count": hourly_counts[h]} for h in range(24)
        ],
        "weekday_activity": [
            {"day": WEEKDAY_NAMES[d], "count": weekday_counts[d]} for d in range(7)
        ],
        "members": members_list,
        "kicked_members": kicked_members,
        "awards_preview": awards_preview,
        "discussed_themes": discussed_themes,
        "theme_sources": theme_sources,
        "notable_messages": notable_messages,
    }


def _aggregate_kicked_members(kicked_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kicked_map: dict[str, dict[str, Any]] = {}
    for ev in kicked_events:
        name = resolve_member_nickname(ev.get("target_name")) or str(ev.get("target_name") or "Unknown")
        key = name.lower()
        if key not in kicked_map:
            kicked_map[key] = {
                "display_name": name,
                "kicked_count": 0,
                "kicked_by": [],
                "dates": [],
            }
        entry = kicked_map[key]
        entry["kicked_count"] += 1
        actor = resolve_member_nickname(ev.get("actor_name"))
        if actor and actor not in entry["kicked_by"]:
            entry["kicked_by"].append(actor)
        sent_at = str(ev.get("sent_at") or "")
        if sent_at:
            entry["dates"].append(sent_at[:10])
    return sorted(
        kicked_map.values(),
        key=lambda x: (-x["kicked_count"], x["dates"][0] if x["dates"] else "", x["display_name"]),
    )


_MEDALS = ("gold", "silver", "bronze")


def _build_awards_preview(
    members: list[dict[str, Any]],
    kicked_members: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    awards: list[dict[str, Any]] = []

    def add_top(
        award_id: str,
        emoji: str,
        title: str,
        key: str,
        unit: str,
        *,
        reverse: bool = True,
        min_val: int = 1,
        detail_prefix: str = "",
    ) -> None:
        candidates = [m for m in members if m.get(key, 0) >= min_val]
        if not candidates:
            return
        ranked = sorted(candidates, key=lambda x: x.get(key, 0), reverse=reverse)[:3]
        winner = ranked[0]
        podium = [
            {
                "place": idx + 1,
                "medal": _MEDALS[idx],
                "name": m["display_name"],
                "value": m[key],
                "detail": f"{detail_prefix}{m[key]} {unit}",
            }
            for idx, m in enumerate(ranked)
        ]
        awards.append(
            {
                "id": award_id,
                "emoji": emoji,
                "title": title,
                "winner": winner["display_name"],
                "value": winner[key],
                "detail": f"{detail_prefix}{winner[key]} {unit}",
                "podium": podium,
            }
        )

    if members:
        add_top("main_character", "🏆", "Main Character", "message_count", "messages")
        add_top("night_owl", "🦉", "3 AM Menace", "night_owl_count", "late-night msgs (00:00–05:00)")
        if len(members) >= 2:
            ranked_lurkers = sorted(members, key=lambda x: x["message_count"])[:3]
            lurker = ranked_lurkers[0]
            awards.append(
                {
                    "id": "ghost_lurker",
                    "emoji": "👻",
                    "title": "Ghost of the Year",
                    "winner": lurker["display_name"],
                    "value": lurker["message_count"],
                    "detail": f"only {lurker['message_count']} messages all year",
                    "podium": [
                        {
                            "place": idx + 1,
                            "medal": _MEDALS[idx],
                            "name": m["display_name"],
                            "value": m["message_count"],
                            "detail": f"only {m['message_count']} messages all year",
                        }
                        for idx, m in enumerate(ranked_lurkers)
                    ],
                }
            )
        add_top("podcast_host", "🎙️", "Podcast Host", "podcast_total", "voice & video notes")
        add_top("meme_lord", "😂", "Meme & Sticker Lord", "meme_total", "stickers, GIFs & photos")
        add_top("drama_instigator", "🔥", "Reply Magnet / Drama", "replies_received", "replies triggered")
        add_top("caps_enthusiast", "📢", "CAPS LOCK Enthusiast", "caps_count", "ALL-CAPS shouts")
        add_top("link_dumper", "🔗", "Link Dumper", "link_count", "links dropped")
        add_top("monologue_king", "💬", "Monologue Champion", "longest_burst", "messages in a row")

    if kicked_members:
        ranked_kicked = kicked_members[:3]
        top_k = ranked_kicked[0]
        awards.append(
            {
                "id": "gone_not_forgotten",
                "emoji": "🕯️",
                "title": "Gone, but not forgotten",
                "winner": top_k["display_name"],
                "value": top_k["kicked_count"],
                "detail": f"kicked {top_k['kicked_count']}x this year",
                "podium": [
                    {
                        "place": idx + 1,
                        "medal": _MEDALS[idx],
                        "name": km["display_name"],
                        "value": km["kicked_count"],
                        "detail": f"kicked {km['kicked_count']}x this year",
                    }
                    for idx, km in enumerate(ranked_kicked)
                ],
            }
        )

    return awards


def _sample_notable_messages(
    messages: list[dict[str, Any]],
    reply_counts: Counter[int],
    max_total: int = 45,
) -> list[dict[str, Any]]:
    """Select a diverse, high-signal sample of real quotes across the year for LLM context."""
    text_msgs = [m for m in messages if (m.get("text") or "").strip() and len(m["text"].strip()) >= 8]
    if not text_msgs:
        return []

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for m in text_msgs:
        txt = m["text"].strip()
        replies = reply_counts.get(m["message_id"], 0)
        reactions = int(m.get("reactions_count") or 0)
        dt = _parse_iso(m["sent_at"])
        score = 0.0
        tags: list[str] = []

        if replies >= 2:
            score += replies * 4.0
            tags.append(f"{replies} replies")
        if reactions >= 2:
            score += reactions * 3.0
            tags.append(f"{reactions} reactions")
        if _is_caps_message(txt):
            score += 3.5
            tags.append("CAPS")
        if 0 <= dt.hour < 5:
            score += 2.5
            tags.append("3AM")
        if LAUGH_RE.search(txt):
            score += 1.5
        if 20 <= len(txt) <= 220:
            score += 1.5
        if score > 0:
            scored.append((score, ", ".join(tags) or "highlight", m))

    scored.sort(key=lambda x: x[0], reverse=True)

    picked_ids: set[int] = set()
    selected: list[dict[str, Any]] = []

    def add_msg(m: dict[str, Any], reason: str) -> None:
        mid = m["message_id"]
        if mid in picked_ids:
            return
        picked_ids.add(mid)
        selected.append(
            {
                "date": m["sent_at"][:10],
                "time": m["sent_at"][11:16],
                "author": resolve_member_nickname(m["user_display_name"]) or m["user_display_name"],
                "text": m["text"].strip()[:280],
                "reason": reason,
            }
        )

    # 1. Top high-engagement / funny / chaotic messages
    for _, reason, m in scored[: max_total // 2]:
        add_msg(m, reason)

    # 2. Ensure monthly timeline coverage (up to 2 messages per active month)
    by_month: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for m in text_msgs:
        month = int(m["sent_at"][5:7])
        by_month[month].append(m)

    for month in sorted(by_month.keys()):
        if len(selected) >= max_total:
            break
        bucket = by_month[month]
        # Pick the most replied/reacted or middle-length message of that month
        bucket_sorted = sorted(
            bucket,
            key=lambda m: (
                reply_counts.get(m["message_id"], 0) * 3
                + int(m.get("reactions_count") or 0) * 2
                + (1 if 25 <= len(m["text"]) <= 180 else 0)
            ),
            reverse=True,
        )
        for cand in bucket_sorted[:2]:
            if len(selected) >= max_total:
                break
            add_msg(cand, f"{MONTH_NAMES[month - 1]} moment")

    selected.sort(key=lambda x: (x["date"], x["time"]))
    return selected[:max_total]


def format_analytics_for_llm(analytics: dict[str, Any]) -> str:
    """Render analytics into a compact, structured prompt payload for local LLMs."""
    ov = analytics["overview"]
    lines: list[str] = [
        f"# Telegram Group Data: {analytics['chat_title']} ({analytics['year']} Calendar Year)",
        f"Period analyzed: {analytics['period_start']} to {analytics['period_end']}",
        "",
        "## Group Overview",
        f"- Total messages: {ov['total_messages']}",
        f"- Total words: {ov['total_words']}",
        f"- Active members: {ov['active_members']}",
        f"- Active days: {ov['active_days']} (avg {ov['avg_messages_per_active_day']} msgs/active day)",
        f"- Longest daily streak: {ov['longest_streak_days']} days",
    ]
    if ov["busiest_day"]:
        lines.append(f"- Busiest day: {ov['busiest_day']['date']} ({ov['busiest_day']['count']} messages)")
    if ov["peak_month"]:
        lines.append(f"- Peak month: {ov['peak_month']['month']} ({ov['peak_month']['count']} messages)")
    if ov["busiest_hour"]:
        lines.append(f"- Peak hour (UTC): {ov['busiest_hour']['hour']} ({ov['busiest_hour']['count']} messages)")

    # Monthly trend
    month_str = ", ".join(
        f"{m['month']}: {m['count']}" for m in analytics["monthly_activity"] if m["count"] > 0
    )
    lines.append(f"- Monthly breakdown: {month_str}")

    # Award leaders (Gold / Silver / Bronze)
    if analytics["awards_preview"]:
        lines.append("\n## Computed Stat Leaders (Gold / Silver / Bronze)")
        medal_icons = ("🥇", "🥈", "🥉")
        for a in analytics["awards_preview"]:
            podium = a.get("podium") or []
            if len(podium) > 1:
                podium_parts = [
                    f"{medal_icons[i]} **{p['name']}** ({p['detail'] if i == 0 else p['value']})"
                    for i, p in enumerate(podium[:3])
                ]
                lines.append(f"- {a['emoji']} {a['title']}: " + " | ".join(podium_parts))
            else:
                lines.append(f"- {a['emoji']} {a['title']}: 🥇 **{a['winner']}** ({a['detail']})")

    # Kicked members ("Gone, but not forgotten" / "Пішли, але не забуті")
    kicked = analytics.get("kicked_members") or []
    if kicked:
        lines.append("\n## Gone, but not forgotten / Пішли, але не забуті (Kicked Members This Year)")
        for km in kicked:
            by_str = f" by {', '.join(km['kicked_by'])}" if km.get("kicked_by") else ""
            dates_str = f" on {', '.join(km['dates'])}" if km.get("dates") else ""
            lines.append(
                f"- 🕯️ **{km['display_name']}**: kicked {km['kicked_count']}x{by_str}{dates_str}"
            )

    # Most discussed themes (text + voice transcripts + video/video-note transcripts)
    themes = analytics.get("discussed_themes") or []
    if themes:
        src = analytics.get("theme_sources") or {}
        lines.append(
            f"\n## Most Discussed Themes (Text: {src.get('text', 0)}, "
            f"Voice: {src.get('voice', 0)}, Video: {src.get('video', 0)})"
        )
        for th in themes[:6]:
            kw_str = ", ".join(th.get("top_keywords", [])[:3])
            lines.append(
                f"- **{th['title_en']}** ({th['title_uk']}): {th['total_mentions']} mentions "
                f"(text={th['text_mentions']}, voice={th['voice_mentions']}, video={th['video_mentions']})"
                + (f" — keywords: {kw_str}" if kw_str else "")
            )

    # Member breakdown (top 20 to keep token budget tight on 12GB GPU)
    lines.append("\n## Member Profiles (Top 20)")
    for idx, m in enumerate(analytics["members"][:20], start=1):
        handle = f" (@{m['username']})" if m.get("username") else ""
        emojis = " ".join(m["top_emojis"][:4]) if m["top_emojis"] else "none"
        words = ", ".join(m["top_words"][:5]) if m["top_words"] else "none"
        lines.append(
            f"{idx}. **{m['display_name']}**{handle}: {m['message_count']} msgs ({m['share_pct']}%), "
            f"{m['word_count']} words (avg {m['avg_words_per_msg']}/msg), "
            f"3AM={m['night_owl_count']}, voice/video_notes={m['podcast_total']}, "
            f"videos/reels={m['video_count']}, stickers/GIFs/photos={m['meme_total']}, links={m['link_count']}, "
            f"CAPS={m['caps_count']}, replies_recv={m['replies_received']}, "
            f"reactions_recv={m['reactions_received']}, max_burst={m['longest_burst']}, "
            f"top_emojis=[{emojis}], top_words=[{words}]"
        )

    # Sampled real quotes
    if analytics["notable_messages"]:
        lines.append("\n## Sampled Real Messages & Iconic Quotes")
        for q in analytics["notable_messages"]:
            lines.append(
                f"- [{q['date']} {q['time']}] {q['author']} ({q['reason']}): \"{q['text']}\""
            )

    return "\n".join(lines)


def _classify_theme_modality(msg_type: str) -> str:
    if msg_type == "voice":
        return "voice"
    if msg_type in ("video", "video_note"):
        return "video"
    return "text"


def _token_matches_theme(token: str, theme_def: dict[str, Any]) -> bool:
    if token in theme_def["exact"]:
        return True
    return any(token.startswith(pref) for pref in theme_def["prefixes"])


def _extract_discussed_themes(
    messages: list[dict[str, Any]],
    max_themes: int = 8,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Extract most discussed themes across text, voice transcripts, and video/video-note transcripts."""
    sources = {"text": 0, "voice": 0, "video": 0, "total": 0}

    bucket_counts: dict[str, dict[str, int]] = {
        td["id"]: {"text": 0, "voice": 0, "video": 0} for td in THEME_DEFINITIONS
    }
    bucket_keywords: dict[str, Counter[str]] = {td["id"]: Counter() for td in THEME_DEFINITIONS}

    emergent_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"text": 0, "voice": 0, "video": 0})
    emergent_forms: dict[str, Counter[str]] = defaultdict(Counter)

    for m in messages:
        raw_text = (m.get("text") or "").strip()
        if not raw_text:
            continue

        cleaned = _MEDIA_TAG_RE.sub(" ", URL_RE.sub(" ", raw_text)).strip()
        if not cleaned:
            continue

        modality = _classify_theme_modality(m.get("message_type") or "text")
        sources[modality] += 1
        sources["total"] += 1

        raw_tokens = WORD_RE.findall(cleaned)
        lower_tokens = [tok.lower() for tok in raw_tokens if not tok.isdigit()]
        if not lower_tokens:
            continue

        matched_tokens: set[str] = set()
        for td in THEME_DEFINITIONS:
            hits = [tok for tok in lower_tokens if _token_matches_theme(tok, td)]
            if hits:
                bucket_counts[td["id"]][modality] += 1
                bucket_keywords[td["id"]].update(hits)
                matched_tokens.update(hits)

        # Track emergent chat-specific keywords (deduplicated per message)
        seen_emergent: set[str] = set()
        for orig_tok in raw_tokens:
            tok = orig_tok.lower()
            if (
                len(tok) < 4
                or tok.isdigit()
                or tok in STOPWORDS
                or tok in matched_tokens
                or tok in seen_emergent
            ):
                continue
            seen_emergent.add(tok)
            emergent_counts[tok][modality] += 1
            emergent_forms[tok][orig_tok] += 1

    themes: list[dict[str, Any]] = []
    for td in THEME_DEFINITIONS:
        c = bucket_counts[td["id"]]
        total = c["text"] + c["voice"] + c["video"]
        if total <= 0:
            continue
        themes.append(
            {
                "id": td["id"],
                "title_en": td["title_en"],
                "title_uk": td["title_uk"],
                "total_mentions": total,
                "text_mentions": c["text"],
                "voice_mentions": c["voice"],
                "video_mentions": c["video"],
                "top_keywords": [w for w, _ in bucket_keywords[td["id"]].most_common(3)],
                "emergent": False,
            }
        )

    themes.sort(key=lambda x: x["total_mentions"], reverse=True)

    # Supplement with emergent chat-specific topics if fewer than 6 semantic themes matched
    if len(themes) < 6 and emergent_counts:
        min_hits = 2 if sources["total"] >= 10 else 1
        emergent_ranked = sorted(
            emergent_counts.items(),
            key=lambda kv: kv[1]["text"] + kv[1]["voice"] + kv[1]["video"],
            reverse=True,
        )
        for tok, c in emergent_ranked:
            if len(themes) >= 6:
                break
            total = c["text"] + c["voice"] + c["video"]
            if total < min_hits:
                continue
            label = emergent_forms[tok].most_common(1)[0][0].capitalize()
            themes.append(
                {
                    "id": f"topic_{tok}",
                    "title_en": label,
                    "title_uk": label,
                    "total_mentions": total,
                    "text_mentions": c["text"],
                    "voice_mentions": c["voice"],
                    "video_mentions": c["video"],
                    "top_keywords": [tok],
                    "emergent": True,
                }
            )

    themes.sort(key=lambda x: x["total_mentions"], reverse=True)
    themes = themes[:max_themes]

    total_mentions_sum = sum(t["total_mentions"] for t in themes) or 1
    for th in themes:
        th["share_pct"] = round((th["total_mentions"] / total_mentions_sum) * 100, 1)

    return themes, sources

