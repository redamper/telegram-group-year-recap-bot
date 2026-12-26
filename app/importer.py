"""Telegram Desktop JSON export importer and demo group generator."""

from __future__ import annotations

import json
import logging
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.attribution import (
    DOWNLOADER_MEDIA_TYPES,
    find_matching_link_record,
    is_downloader_bot,
    merge_text_and_transcript,
    strip_urls,
)
from app.database import Database
from app.transcriber import transcriber

logger = logging.getLogger(__name__)


def _flatten_telegram_text(raw_text: Any) -> str:
    """Telegram Desktop exports `text` as either a plain string or a list of strings/entity dicts."""
    if isinstance(raw_text, str):
        return raw_text
    if isinstance(raw_text, list):
        parts: list[str] = []
        for item in raw_text:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return ""


def _detect_export_message_type(msg: dict[str, Any]) -> tuple[str, str | None]:
    media_type = msg.get("media_type")
    if media_type == "voice_message":
        return "voice", None
    if media_type == "video_message":
        return "video_note", None
    if media_type == "sticker":
        return "sticker", msg.get("sticker_emoji")
    if media_type == "animation":
        return "animation", None
    if media_type == "video_file":
        return "video", None
    if msg.get("photo"):
        return "photo", None
    if msg.get("file"):
        return "document", None
    return "text", None


def _parse_export_timestamp(msg: dict[str, Any]) -> tuple[str, int] | None:
    if msg.get("date_unixtime"):
        ts = int(msg["date_unixtime"])
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        return dt.isoformat(), ts
    if msg.get("date"):
        try:
            dt = datetime.fromisoformat(str(msg["date"]))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_utc = dt.astimezone(timezone.utc)
            return dt_utc.isoformat(), int(dt_utc.timestamp())
        except ValueError:
            return None
    return None


def _count_export_reactions(msg: dict[str, Any]) -> int:
    reactions = msg.get("reactions")
    if not isinstance(reactions, list):
        return 0
    total = 0
    for r in reactions:
        if isinstance(r, dict):
            total += int(r.get("count", 0))
    return total


def _resolve_export_media_file(export_dir: Path | None, msg: dict[str, Any]) -> Path | None:
    if export_dir is None:
        return None
    rel = msg.get("file")
    if not rel or not isinstance(rel, str):
        return None
    # Telegram Desktop writes "(File not included. Change data exporting settings to download.)"
    if rel.startswith("("):
        return None
    candidate = (export_dir / rel).resolve()
    try:
        candidate.relative_to(export_dir.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def import_telegram_export(
    db: Database,
    raw_bytes: bytes,
    override_chat_id: int | None = None,
    year_filter: int | None = None,
    export_dir: Path | None = None,
    transcribe_media: bool = False,
) -> dict[str, Any]:
    """Import a Telegram Desktop `result.json` export into SQLite.

    - Supports both single-chat exports (root has `name`, `id`, `messages`)
      and full-account exports (root has `chats.list`).
    - Automatically attributes videos sent by configured downloader bots
      (e.g., `TikArchive 🇺🇦 | TikTok Downloader`) back to the human member
      who posted the preceding link, replacing their link message.
    - When `export_dir` is provided and `transcribe_media=True`, locally
      transcribes voice messages / video notes (and optionally videos) using
      faster-whisper and binds each transcript to its sender.
    """
    payload = json.loads(raw_bytes.decode("utf-8"))

    chats_to_import: list[dict[str, Any]] = []
    if isinstance(payload, dict) and "messages" in payload:
        chats_to_import.append(payload)
    elif isinstance(payload, dict) and isinstance(payload.get("chats"), dict):
        chat_list = payload["chats"].get("list", [])
        if isinstance(chat_list, list):
            chats_to_import.extend(c for c in chat_list if isinstance(c, dict) and "messages" in c)
    else:
        raise ValueError("Unrecognized Telegram JSON format. Expected Telegram Desktop 'result.json'.")

    downloader_bots = db.get_downloader_bots()
    t_cfg = db.get_transcription_config()
    can_transcribe = bool(
        transcribe_media and export_dir is not None and t_cfg.enabled and transcriber.is_available()
    )

    imported_chats: list[dict[str, Any]] = []
    total_imported = 0
    total_attributed = 0
    total_transcribed = 0

    for chat_obj in chats_to_import:
        raw_id = chat_obj.get("id", 0)
        chat_id = override_chat_id if override_chat_id is not None else int(raw_id)
        if chat_id == 0:
            chat_id = abs(hash(chat_obj.get("name", "imported"))) % 10_000_000 + 1000
        chat_title = str(chat_obj.get("name") or f"Imported Chat {chat_id}")
        chat_type = str(chat_obj.get("type") or "supergroup")

        records: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        chat_attributed = 0
        chat_transcribed = 0

        for msg in chat_obj.get("messages", []):
            if not isinstance(msg, dict):
                continue

            if msg.get("type") == "service":
                if msg.get("action") == "remove_members":
                    parsed_ts = _parse_export_timestamp(msg)
                    if parsed_ts:
                        sent_iso, sent_ts = parsed_ts
                        if year_filter is None or int(sent_iso[:4]) == year_filter:
                            actor_name = str(msg.get("actor") or "").strip()
                            actor_id = str(msg.get("actor_id") or "") or None
                            raw_members = msg.get("members") or []
                            if isinstance(raw_members, list):
                                for target in raw_members:
                                    target_name = str(target or "").strip()
                                    if not target_name:
                                        continue
                                    # Only record as kicked when removed by someone else
                                    if actor_name and target_name.lower() == actor_name.lower():
                                        continue
                                    events.append(
                                        {
                                            "message_id": int(msg.get("id", 0)),
                                            "event_type": "kicked",
                                            "target_name": target_name,
                                            "target_user_id": None,
                                            "actor_name": actor_name or None,
                                            "actor_user_id": actor_id,
                                            "sent_at": sent_iso,
                                            "sent_timestamp": sent_ts,
                                        }
                                    )
                continue

            if msg.get("type") != "message":
                continue

            parsed_ts = _parse_export_timestamp(msg)
            if not parsed_ts:
                continue
            sent_iso, sent_ts = parsed_ts

            if year_filter is not None and int(sent_iso[:4]) != year_filter:
                continue

            user_id = str(msg.get("from_id") or msg.get("actor_id") or "unknown")
            display_name = str(msg.get("from") or msg.get("actor") or "Unknown Member")
            text = _flatten_telegram_text(msg.get("text", "")).strip()
            msg_type, media_emoji = _detect_export_message_type(msg)
            reply_id = msg.get("reply_to_message_id")
            reply_id_int = int(reply_id) if reply_id is not None else None
            reactions_count = _count_export_reactions(msg)

            # Handle downloader bots (e.g., TikArchive 🇺🇦 | TikTok Downloader)
            if is_downloader_bot(display_name, None, downloader_bots):
                if msg_type not in DOWNLOADER_MEDIA_TYPES:
                    continue
                matched = find_matching_link_record(
                    records[-30:],
                    bot_sent_ts=sent_ts,
                    reply_to_message_id=reply_id_int,
                    window_seconds=180,
                )
                if not matched:
                    continue

                # Replace the human's link message with this downloaded video
                user_id = matched["user_id"]
                display_name = matched["user_display_name"]
                text = strip_urls(matched.get("text"))
                reactions_count = max(reactions_count, int(matched.get("reactions_count") or 0))
                records.remove(matched)
                chat_attributed += 1

            # Optional local Whisper transcription of voice/video files in the export folder
            if can_transcribe and (
                msg_type in ("voice", "video_note")
                or (msg_type == "video" and t_cfg.transcribe_videos)
            ):
                media_path = _resolve_export_media_file(export_dir, msg)
                if media_path is not None:
                    try:
                        transcript = transcriber.transcribe_file(media_path, t_cfg)
                        if transcript:
                            text = merge_text_and_transcript(text, transcript, msg_type)
                            chat_transcribed += 1
                    except Exception as exc:
                        logger.warning("Export transcription failed for %s: %s", media_path.name, exc)

            records.append(
                {
                    "message_id": int(msg["id"]),
                    "user_id": user_id,
                    "user_display_name": display_name,
                    "username": None,
                    "text": text,
                    "message_type": msg_type,
                    "media_emoji": media_emoji,
                    "reply_to_message_id": reply_id_int,
                    "forwarded_from": str(msg["forwarded_from"]) if msg.get("forwarded_from") else None,
                    "reactions_count": reactions_count,
                    "sent_at": sent_iso,
                    "sent_timestamp": sent_ts,
                }
            )

        count = db.bulk_insert_messages(chat_id, chat_title, chat_type, records)
        kicked_count = db.bulk_insert_chat_events(chat_id, chat_title, chat_type, events)
        total_imported += count
        total_attributed += chat_attributed
        total_transcribed += chat_transcribed
        imported_chats.append(
            {
                "chat_id": chat_id,
                "title": chat_title,
                "messages_imported": count,
                "kicked_events_imported": kicked_count,
                "downloader_bot_attributed": chat_attributed,
                "transcribed_count": chat_transcribed,
            }
        )

    return {
        "chats": imported_chats,
        "total_messages_imported": total_imported,
        "downloader_bot_attributed": total_attributed,
        "transcribed_count": total_transcribed,
    }


def import_telegram_export_folder(
    db: Database,
    folder_path: Path | str,
    *,
    override_chat_id: int | None = None,
    year_filter: int | None = None,
    transcribe_media: bool = True,
) -> dict[str, Any]:
    """Import a local Telegram Desktop export folder containing `result.json` + media subfolders."""
    folder = Path(folder_path).expanduser()
    if folder.is_file() and folder.name.endswith(".json"):
        json_file = folder
        folder = folder.parent
    else:
        json_file = folder / "result.json"

    if not json_file.is_file():
        raise FileNotFoundError(
            f"Could not find 'result.json' inside '{folder}'. Export your chat as Machine-readable JSON first."
        )

    return import_telegram_export(
        db,
        json_file.read_bytes(),
        override_chat_id=override_chat_id,
        year_filter=year_filter,
        export_dir=folder,
        transcribe_media=transcribe_media,
    )


def generate_demo_group(db: Database, year: int | None = None) -> dict[str, Any]:
    """Seed a realistic, funny demo group chat spanning Jan 1st -> current year for instant testing."""
    if year is None:
        year = datetime.now(timezone.utc).year

    rng = random.Random(42 + year)
    chat_id = -1009990001
    chat_title = f"🚀 Late Night Founders & Meme Lords ({year})"

    members = [
        {"user_id": "u_alex", "name": "Alex", "username": "alex_builds"},
        {"user_id": "u_maya", "name": "Maya", "username": "maya_3am"},
        {"user_id": "u_denis", "name": "Denis", "username": "denis_podcast"},
        {"user_id": "u_kate", "name": "Kate", "username": "kate_memes"},
        {"user_id": "u_max", "name": "Max", "username": "max_caps"},
        {"user_id": "u_oleg", "name": "Oleg", "username": "oleg_links"},
        {"user_id": "u_sam", "name": "Sam", "username": "sam_lurker"},
    ]

    sample_lines = {
        "u_alex": [
            "Okay team, new year new us—who is actually shipping this weekend? 🚀",
            "Wait did we really just spend 2 hours debating pizza toppings again 😂",
            "Honestly this group chat has better lore than most Netflix shows",
            "Quick update: the server is alive and my RTX 4070 sounds like a jet engine",
            "Who's down for coffee on Saturday? Actually let's vote before it turns into chaos",
            "Reminder that we promised to touch grass at least once this month",
            "I fixed the bug at 11pm and accidentally created two funnier bugs 💀",
        ],
        "u_maya": [
            "hear me out at 3am... what if pigeons are just freelance drones",
            "anyone still awake? I just refactored my entire life plan at 2:47 AM 🦉",
            "why is my brain only productive between 1 AM and 4 AM 😂",
            "just watched a 40-minute documentary on competitive spreadsheet racing",
            "sleeping schedule? never heard of her 💀",
            "good morning (I haven't gone to sleep yet)",
        ],
        "u_denis": [
            "Sending a quick voice note because typing this would take forever",
            "Wait listen to this 3-minute story you won't believe what happened",
            "Sorry for the podcast episode, skip to 1:40 for the plot twist 🎙️",
            "haha okay next time I'll type it I promise (I won't)",
        ],
        "u_kate": [
            "LMAOOO I'm crying 😂😂",
            "this sticker literally represents my entire mood this quarter",
            "sending 5 memes instead of going to therapy 💀🔥",
            "no thoughts just vibes and stickers",
            "hahaha wait that's actually peak comedy",
        ],
        "u_max": [
            "WAIT A SECOND ARE YOU SERIOUSLY TELLING ME PINEAPPLE BELONGS ON PIZZA?!",
            "NO WAY THAT ACTUALLY WORKED ON THE FIRST TRY 🔥🔥🔥",
            "UNPOPULAR OPINION: DARK MODE IS THE ONLY VALID WAY TO LIVE",
            "BRO STOP EVERYTHING AND LOOK AT THIS RIGHT NOW",
            "Okay fine maybe I overreacted... SLIGHTLY 😂",
            "WHO BROKE PRODUCTION ON A FRIDAY EVENING?!",
        ],
        "u_oleg": [
            "https://news.ycombinator.com/item?id=42000001",
            "https://github.com/ollama/ollama — run this on your GPU",
            "https://example.com/wild-article-no-context",
            "found this random link thought of you guys https://example.com/cool-demo",
            "https://youtube.com/watch?v=dQw4w9WgXcQ trust me",
        ],
        "u_sam": [
            "lol",
            "nice 👍",
            "haha true",
            "I'm alive btw, just reading everything 👀",
        ],
    }

    records: list[dict[str, Any]] = []
    msg_id = 1000
    start_dt = datetime(year, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
    now_utc = datetime.now(timezone.utc)
    end_dt = min(datetime(year, 12, 31, 22, 0, 0, tzinfo=timezone.utc), now_utc)
    total_days = max((end_dt - start_dt).days, 30)

    weights = [30, 22, 16, 20, 18, 12, 2]  # Sam is the ghost lurker!

    for _ in range(380):
        day_offset = rng.randint(0, total_days)
        member = rng.choices(members, weights=weights, k=1)[0]
        uid = member["user_id"]

        # Shape hours per personality
        if uid == "u_maya":
            hour = rng.choice([0, 1, 2, 3, 4, 23, 2, 3])
        elif uid == "u_alex":
            hour = rng.randint(9, 22)
        else:
            hour = rng.randint(10, 23)

        dt = start_dt + timedelta(days=day_offset)
        dt = dt.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59))
        if dt > end_dt:
            dt = end_dt - timedelta(minutes=rng.randint(1, 120))

        msg_type = "text"
        media_emoji = None
        text = rng.choice(sample_lines[uid])

        if uid == "u_denis" and rng.random() < 0.65:
            msg_type = rng.choice(["voice", "voice", "video_note"])
            if rng.random() < 0.4:
                text = ""
        elif uid == "u_kate" and rng.random() < 0.6:
            msg_type = rng.choice(["sticker", "animation", "photo"])
            if msg_type == "sticker":
                media_emoji = rng.choice(["😂", "💀", "🔥", "🤡", "🚀"])
                text = ""

        reply_to = None
        if records and rng.random() < 0.28:
            # Max & Alex spark reply chains
            preferred = [r for r in records[-20:] if r["user_id"] in ("u_max", "u_alex")]
            target = rng.choice(preferred) if preferred else rng.choice(records[-15:])
            reply_to = target["message_id"]

        reactions = 0
        if uid in ("u_max", "u_maya", "u_kate") and rng.random() < 0.3:
            reactions = rng.randint(2, 7)

        msg_id += 1
        records.append(
            {
                "message_id": msg_id,
                "user_id": uid,
                "user_display_name": member["name"],
                "username": member["username"],
                "text": text,
                "message_type": msg_type,
                "media_emoji": media_emoji,
                "reply_to_message_id": reply_to,
                "forwarded_from": "Meme Channel" if (uid == "u_kate" and rng.random() < 0.2) else None,
                "reactions_count": reactions,
                "sent_at": dt.isoformat(),
                "sent_timestamp": int(dt.timestamp()),
            }
        )

    # Add a classic 6-message burst by Alex to showcase the Monologue Champion category
    burst_time = start_dt + timedelta(days=min(45, total_days))
    burst_lines = [
        "wait",
        "hold on",
        "I just realized something",
        "remember that idea from January?",
        "we actually built it!!",
        "okay sorry for the 6 messages in a row 😂",
    ]
    for idx, line in enumerate(burst_lines):
        msg_id += 1
        bdt = burst_time + timedelta(seconds=idx * 12)
        records.append(
            {
                "message_id": msg_id,
                "user_id": "u_alex",
                "user_display_name": "Alex",
                "username": "alex_builds",
                "text": line,
                "message_type": "text",
                "media_emoji": None,
                "reply_to_message_id": None,
                "forwarded_from": None,
                "reactions_count": 4 if idx == 5 else 0,
                "sent_at": bdt.isoformat(),
                "sent_timestamp": int(bdt.timestamp()),
            }
        )

    records.sort(key=lambda r: r["sent_timestamp"])
    inserted = db.bulk_insert_messages(chat_id, chat_title, "supergroup", records)
    return {
        "chat_id": chat_id,
        "title": chat_title,
        "year": year,
        "messages_created": inserted,
    }
