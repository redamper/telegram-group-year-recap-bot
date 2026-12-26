"""Downloader-bot attribution helpers (e.g., TikArchive 🇺🇦 | TikTok Downloader).

When a member sends a Reels/Shorts/TikTok link and a downloader bot immediately replies
or posts the downloaded video, these helpers attribute that video directly to the human
member who sent the link—replacing the link message as if they sent the video themselves.
"""

from __future__ import annotations

import re
from typing import Any

DEFAULT_DOWNLOADER_BOTS: list[str] = [
    "TikArchive 🇺🇦 | TikTok Downloader",
    "TikArchive",
]

URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
SOCIAL_VIDEO_URL_RE = re.compile(
    r"https?://(?:www\.|m\.|vm\.|vt\.)?"
    r"(?:tiktok\.com|instagram\.com/(?:reel|reels|p|share)|youtube\.com/shorts|youtu\.be|"
    r"twitter\.com|x\.com|facebook\.com/reel|fb\.watch|reddit\.com|threads\.net|pin\.it|pinterest\.com|twitch\.tv)\S*",
    re.IGNORECASE,
)

# Media types that downloader bots send back after a user posts a link
DOWNLOADER_MEDIA_TYPES = {"video", "animation", "photo"}


def is_downloader_bot(
    display_name: str | None,
    username: str | None,
    configured_bots: list[str] | None = None,
) -> bool:
    """Return True if the sender matches any configured media-downloader bot name or username."""
    bots = configured_bots if configured_bots is not None else DEFAULT_DOWNLOADER_BOTS
    name_l = (display_name or "").strip().lower()
    user_l = (username or "").strip().lstrip("@").lower()

    for raw_pattern in bots:
        pat = raw_pattern.strip().lstrip("@").lower()
        if not pat:
            continue
        if name_l and (pat == name_l or pat in name_l):
            return True
        if user_l and (pat == user_l or pat in user_l):
            return True
    return False


def has_url(text: str | None) -> bool:
    return bool(text and URL_RE.search(text))


def has_social_video_url(text: str | None) -> bool:
    return bool(text and SOCIAL_VIDEO_URL_RE.search(text))


def strip_urls(text: str | None) -> str:
    """Remove URLs from a message, leaving only the human's extra commentary (if any)."""
    if not text:
        return ""
    cleaned = URL_RE.sub("", text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def find_matching_link_record(
    recent_messages: list[dict[str, Any]],
    *,
    bot_sent_ts: int,
    reply_to_message_id: int | None = None,
    window_seconds: int = 180,
) -> dict[str, Any] | None:
    """Find the human link message in `recent_messages` that triggered a downloader bot's video.

    Priority:
    1. Direct reply target (`reply_to_message_id`) if present.
    2. Most recent message within `window_seconds` containing a social video link (TikTok/Reels/Shorts).
    3. Most recent message within `window_seconds` containing any URL.
    """
    if reply_to_message_id is not None:
        for msg in reversed(recent_messages):
            if int(msg["message_id"]) == int(reply_to_message_id):
                return msg

    min_ts = bot_sent_ts - window_seconds
    any_url_fallback: dict[str, Any] | None = None

    for msg in reversed(recent_messages):
        ts = int(msg.get("sent_timestamp") or 0)
        if ts > bot_sent_ts:
            continue
        if ts < min_ts:
            break
        txt = msg.get("text") or ""
        if has_social_video_url(txt):
            return msg
        if any_url_fallback is None and has_url(txt):
            any_url_fallback = msg

    return any_url_fallback


def merge_text_and_transcript(base_text: str, transcript: str, msg_type: str) -> str:
    """Combine a message's caption/commentary with its Whisper speech-to-text transcript."""
    base = (base_text or "").strip()
    trans = (transcript or "").strip()
    if not trans:
        return base
    tag = "[Voice]" if msg_type == "voice" else ("[Video Note]" if msg_type == "video_note" else "[Video]")
    if base:
        return f"{base}\n{tag} {trans}"
    return f"{tag} {trans}"
