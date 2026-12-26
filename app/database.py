"""SQLite persistence layer for chats, members, messages, settings, and generated recaps."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.attribution import DEFAULT_DOWNLOADER_BOTS
from app.prompts import DEFAULT_SYSTEM_PROMPT, get_default_categories
from app.transcriber import TranscriptionConfig


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thread-safe SQLite database wrapper with WAL mode enabled."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chats (
                    chat_id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    chat_type TEXT NOT NULL DEFAULT 'supergroup',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS members (
                    chat_id INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    username TEXT,
                    display_name TEXT NOT NULL,
                    is_bot INTEGER NOT NULL DEFAULT 0,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    PRIMARY KEY (chat_id, user_id),
                    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS messages (
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    user_display_name TEXT NOT NULL,
                    username TEXT,
                    text TEXT NOT NULL DEFAULT '',
                    message_type TEXT NOT NULL DEFAULT 'text',
                    media_emoji TEXT,
                    reply_to_message_id INTEGER,
                    forwarded_from TEXT,
                    reactions_count INTEGER NOT NULL DEFAULT 0,
                    sent_at TEXT NOT NULL,
                    sent_timestamp INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, message_id),
                    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_chat_time
                    ON messages(chat_id, sent_timestamp);

                CREATE INDEX IF NOT EXISTS idx_messages_chat_user
                    ON messages(chat_id, user_id);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS recaps (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    system_prompt TEXT NOT NULL,
                    content TEXT NOT NULL,
                    stats_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_recaps_chat_year
                    ON recaps(chat_id, year, created_at DESC);

                CREATE TABLE IF NOT EXISTS chat_events (
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    target_name TEXT NOT NULL,
                    target_user_id TEXT,
                    actor_name TEXT,
                    actor_user_id TEXT,
                    sent_at TEXT NOT NULL,
                    sent_timestamp INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, message_id, event_type, target_name),
                    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chat_events_chat_time
                    ON chat_events(chat_id, sent_timestamp);
                """
            )

    # ---- Settings ----

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    def get_system_prompt(self) -> str:
        return self.get_setting("system_prompt", DEFAULT_SYSTEM_PROMPT) or DEFAULT_SYSTEM_PROMPT

    def set_system_prompt(self, prompt: str) -> None:
        self.set_setting("system_prompt", prompt)

    def get_categories(self) -> list[dict[str, Any]]:
        raw = self.get_setting("categories")
        if not raw:
            return get_default_categories()
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass
        return get_default_categories()

    def set_categories(self, categories: list[dict[str, Any]]) -> None:
        self.set_setting("categories", json.dumps(categories, ensure_ascii=False))

    def get_recap_language(self) -> str:
        return self.get_setting("recap_language", "auto") or "auto"

    def set_recap_language(self, language: str) -> None:
        self.set_setting("recap_language", language.strip() or "auto")

    def get_downloader_bots(self) -> list[str]:
        raw = self.get_setting("downloader_bots")
        if raw is None:
            return list(DEFAULT_DOWNLOADER_BOTS)
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass
        return list(DEFAULT_DOWNLOADER_BOTS)

    def set_downloader_bots(self, bots: list[str]) -> None:
        cleaned = [b.strip() for b in bots if b and b.strip()]
        self.set_setting("downloader_bots", json.dumps(cleaned, ensure_ascii=False))

    def get_transcription_config(self) -> TranscriptionConfig:
        raw = self.get_setting("transcription_config")
        if not raw:
            return TranscriptionConfig()
        try:
            d = json.loads(raw)
            return TranscriptionConfig(
                enabled=bool(d.get("enabled", True)),
                model_size=str(d.get("model_size", "large-v3-turbo")),
                device=str(d.get("device", "auto")),
                language=d.get("language") or None,
                transcribe_videos=bool(d.get("transcribe_videos", False)),
                max_file_mb=int(d.get("max_file_mb", 25)),
            )
        except Exception:
            return TranscriptionConfig()

    def set_transcription_config(self, cfg: TranscriptionConfig) -> None:
        self.set_setting(
            "transcription_config",
            json.dumps(
                {
                    "enabled": cfg.enabled,
                    "model_size": cfg.model_size,
                    "device": cfg.device,
                    "language": cfg.language,
                    "transcribe_videos": cfg.transcribe_videos,
                    "max_file_mb": cfg.max_file_mb,
                },
                ensure_ascii=False,
            ),
        )

    # ---- Chats & Members ----

    def upsert_chat(self, chat_id: int, title: str, chat_type: str = "supergroup") -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chats (chat_id, title, chat_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = excluded.title,
                    chat_type = excluded.chat_type,
                    updated_at = excluded.updated_at
                """,
                (chat_id, title or f"Group {chat_id}", chat_type, now, now),
            )

    def upsert_member(
        self,
        chat_id: int,
        user_id: str,
        display_name: str,
        username: str | None = None,
        is_bot: bool = False,
        seen_at: str | None = None,
    ) -> None:
        ts = seen_at or utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO members (chat_id, user_id, username, display_name, is_bot, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    username = COALESCE(excluded.username, members.username),
                    display_name = excluded.display_name,
                    is_bot = excluded.is_bot,
                    last_seen = CASE WHEN excluded.last_seen > members.last_seen THEN excluded.last_seen ELSE members.last_seen END
                """,
                (chat_id, str(user_id), username, display_name, int(is_bot), ts, ts),
            )

    def list_chats(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.chat_id,
                    c.title,
                    c.chat_type,
                    c.updated_at,
                    COUNT(m.message_id) AS total_messages,
                    COUNT(DISTINCT m.user_id) AS member_count,
                    MIN(m.sent_at) AS first_message_at,
                    MAX(m.sent_at) AS last_message_at
                FROM chats c
                LEFT JOIN messages m ON c.chat_id = m.chat_id
                GROUP BY c.chat_id
                ORDER BY total_messages DESC, c.updated_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_chat(self, chat_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM chats WHERE chat_id = ?", (chat_id,)
            ).fetchone()
            return dict(row) if row else None

    def delete_chat(self, chat_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))
            return cur.rowcount > 0

    # ---- Messages ----

    def save_message(
        self,
        *,
        chat_id: int,
        message_id: int,
        user_id: str,
        user_display_name: str,
        username: str | None,
        text: str,
        message_type: str,
        sent_at: datetime,
        media_emoji: str | None = None,
        reply_to_message_id: int | None = None,
        forwarded_from: str | None = None,
        reactions_count: int = 0,
        chat_title: str | None = None,
        chat_type: str = "supergroup",
        is_bot: bool = False,
    ) -> None:
        if sent_at.tzinfo is None:
            sent_at = sent_at.replace(tzinfo=timezone.utc)
        sent_iso = sent_at.astimezone(timezone.utc).isoformat()
        sent_ts = int(sent_at.timestamp())
        now = utc_now_iso()

        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chats (chat_id, title, chat_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = CASE WHEN ? IS NOT NULL AND ? != '' THEN ? ELSE chats.title END,
                    updated_at = excluded.updated_at
                """,
                (
                    chat_id,
                    chat_title or f"Group {chat_id}",
                    chat_type,
                    now,
                    now,
                    chat_title,
                    chat_title,
                    chat_title,
                ),
            )
            conn.execute(
                """
                INSERT INTO members (chat_id, user_id, username, display_name, is_bot, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    username = COALESCE(excluded.username, members.username),
                    display_name = excluded.display_name,
                    last_seen = CASE WHEN excluded.last_seen > members.last_seen THEN excluded.last_seen ELSE members.last_seen END
                """,
                (chat_id, str(user_id), username, user_display_name, int(is_bot), sent_iso, sent_iso),
            )
            conn.execute(
                """
                INSERT INTO messages (
                    chat_id, message_id, user_id, user_display_name, username,
                    text, message_type, media_emoji, reply_to_message_id,
                    forwarded_from, reactions_count, sent_at, sent_timestamp
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, message_id) DO UPDATE SET
                    text = excluded.text,
                    reactions_count = MAX(messages.reactions_count, excluded.reactions_count)
                """,
                (
                    chat_id,
                    message_id,
                    str(user_id),
                    user_display_name,
                    username,
                    text,
                    message_type,
                    media_emoji,
                    reply_to_message_id,
                    forwarded_from,
                    reactions_count,
                    sent_iso,
                    sent_ts,
                ),
            )

    def bulk_insert_messages(
        self,
        chat_id: int,
        chat_title: str,
        chat_type: str,
        records: list[dict[str, Any]],
    ) -> int:
        """Fast batch insert for Telegram JSON export imports."""
        now = utc_now_iso()
        if not records:
            self.upsert_chat(chat_id, chat_title, chat_type)
            return 0

        member_map: dict[str, dict[str, Any]] = {}
        msg_rows = []
        for rec in records:
            uid = str(rec["user_id"])
            sent_iso = rec["sent_at"]
            if uid not in member_map:
                member_map[uid] = {
                    "user_id": uid,
                    "username": rec.get("username"),
                    "display_name": rec["user_display_name"],
                    "first_seen": sent_iso,
                    "last_seen": sent_iso,
                }
            else:
                if sent_iso < member_map[uid]["first_seen"]:
                    member_map[uid]["first_seen"] = sent_iso
                if sent_iso > member_map[uid]["last_seen"]:
                    member_map[uid]["last_seen"] = sent_iso
                if rec.get("username"):
                    member_map[uid]["username"] = rec["username"]

            msg_rows.append(
                (
                    chat_id,
                    int(rec["message_id"]),
                    uid,
                    rec["user_display_name"],
                    rec.get("username"),
                    rec.get("text", ""),
                    rec.get("message_type", "text"),
                    rec.get("media_emoji"),
                    rec.get("reply_to_message_id"),
                    rec.get("forwarded_from"),
                    int(rec.get("reactions_count", 0)),
                    sent_iso,
                    int(rec["sent_timestamp"]),
                )
            )

        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chats (chat_id, title, chat_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = excluded.title,
                    chat_type = excluded.chat_type,
                    updated_at = excluded.updated_at
                """,
                (chat_id, chat_title, chat_type, now, now),
            )
            conn.executemany(
                """
                INSERT INTO members (chat_id, user_id, username, display_name, is_bot, first_seen, last_seen)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    username = COALESCE(excluded.username, members.username),
                    display_name = excluded.display_name,
                    first_seen = MIN(members.first_seen, excluded.first_seen),
                    last_seen = MAX(members.last_seen, excluded.last_seen)
                """,
                [
                    (
                        chat_id,
                        m["user_id"],
                        m["username"],
                        m["display_name"],
                        m["first_seen"],
                        m["last_seen"],
                    )
                    for m in member_map.values()
                ],
            )
            conn.executemany(
                """
                INSERT INTO messages (
                    chat_id, message_id, user_id, user_display_name, username,
                    text, message_type, media_emoji, reply_to_message_id,
                    forwarded_from, reactions_count, sent_at, sent_timestamp
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, message_id) DO UPDATE SET
                    text = excluded.text,
                    reactions_count = MAX(messages.reactions_count, excluded.reactions_count)
                """,
                msg_rows,
            )
        return len(msg_rows)

    def get_recent_messages(
        self,
        chat_id: int,
        before_ts: int,
        window_seconds: int = 180,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        """Fetch recent messages in chronological order for downloader-bot link matching."""
        min_ts = before_ts - window_seconds
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM messages
                WHERE chat_id = ?
                  AND sent_timestamp >= ?
                  AND sent_timestamp <= ?
                ORDER BY sent_timestamp ASC, message_id ASC
                LIMIT ?
                """,
                (chat_id, min_ts, before_ts, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_message_by_id(self, chat_id: int, message_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM messages WHERE chat_id = ? AND message_id = ?",
                (chat_id, message_id),
            ).fetchone()
            return dict(row) if row else None

    def delete_message(self, chat_id: int, message_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM messages WHERE chat_id = ? AND message_id = ?",
                (chat_id, message_id),
            )
            return cur.rowcount > 0

    def get_messages_for_year(self, chat_id: int, year: int) -> list[dict[str, Any]]:
        """Fetch all messages in a chat from Jan 1st 00:00:00 UTC to Dec 31st 23:59:59 UTC of `year`."""
        start_ts = int(datetime(year, 1, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp())
        end_ts = int(datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp())
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM messages
                WHERE chat_id = ?
                  AND sent_timestamp >= ?
                  AND sent_timestamp < ?
                ORDER BY sent_timestamp ASC, message_id ASC
                """,
                (chat_id, start_ts, end_ts),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_available_years(self, chat_id: int) -> list[int]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT CAST(substr(sent_at, 1, 4) AS INTEGER) AS yr
                FROM messages
                WHERE chat_id = ?
                ORDER BY yr DESC
                """,
                (chat_id,),
            ).fetchall()
            return [int(r["yr"]) for r in rows if r["yr"] is not None]

    # ---- Chat Events (Kicked / Removed Members) ----

    def save_chat_event(
        self,
        *,
        chat_id: int,
        message_id: int,
        event_type: str,
        target_name: str,
        sent_at: datetime,
        target_user_id: str | None = None,
        actor_name: str | None = None,
        actor_user_id: str | None = None,
        chat_title: str | None = None,
        chat_type: str = "supergroup",
    ) -> None:
        if sent_at.tzinfo is None:
            sent_at = sent_at.replace(tzinfo=timezone.utc)
        sent_iso = sent_at.astimezone(timezone.utc).isoformat()
        sent_ts = int(sent_at.timestamp())
        now = utc_now_iso()

        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chats (chat_id, title, chat_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = CASE WHEN ? IS NOT NULL AND ? != '' THEN ? ELSE chats.title END,
                    updated_at = excluded.updated_at
                """,
                (
                    chat_id,
                    chat_title or f"Group {chat_id}",
                    chat_type,
                    now,
                    now,
                    chat_title,
                    chat_title,
                    chat_title,
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO chat_events (
                    chat_id, message_id, event_type, target_name, target_user_id,
                    actor_name, actor_user_id, sent_at, sent_timestamp
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_id,
                    int(message_id),
                    event_type,
                    target_name,
                    target_user_id,
                    actor_name,
                    actor_user_id,
                    sent_iso,
                    sent_ts,
                ),
            )

    def bulk_insert_chat_events(
        self,
        chat_id: int,
        chat_title: str,
        chat_type: str,
        events: list[dict[str, Any]],
    ) -> int:
        if not events:
            return 0
        now = utc_now_iso()
        rows = [
            (
                chat_id,
                int(ev["message_id"]),
                ev["event_type"],
                ev["target_name"],
                ev.get("target_user_id"),
                ev.get("actor_name"),
                ev.get("actor_user_id"),
                ev["sent_at"],
                int(ev["sent_timestamp"]),
            )
            for ev in events
        ]
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chats (chat_id, title, chat_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = excluded.title,
                    chat_type = excluded.chat_type,
                    updated_at = excluded.updated_at
                """,
                (chat_id, chat_title, chat_type, now, now),
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO chat_events (
                    chat_id, message_id, event_type, target_name, target_user_id,
                    actor_name, actor_user_id, sent_at, sent_timestamp
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def get_chat_events_for_year(
        self,
        chat_id: int,
        year: int,
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        start_ts = int(datetime(year, 1, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp())
        end_ts = int(datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp())
        with self.connect() as conn:
            if event_type:
                rows = conn.execute(
                    """
                    SELECT *
                    FROM chat_events
                    WHERE chat_id = ?
                      AND event_type = ?
                      AND sent_timestamp >= ?
                      AND sent_timestamp < ?
                    ORDER BY sent_timestamp ASC, message_id ASC
                    """,
                    (chat_id, event_type, start_ts, end_ts),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT *
                    FROM chat_events
                    WHERE chat_id = ?
                      AND sent_timestamp >= ?
                      AND sent_timestamp < ?
                    ORDER BY sent_timestamp ASC, message_id ASC
                    """,
                    (chat_id, start_ts, end_ts),
                ).fetchall()
            return [dict(r) for r in rows]

    # ---- Recaps ----

    def save_recap(
        self,
        *,
        chat_id: int,
        year: int,
        model: str,
        system_prompt: str,
        content: str,
        stats: dict[str, Any],
    ) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO recaps (chat_id, year, model, system_prompt, content, stats_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_id,
                    year,
                    model,
                    system_prompt,
                    content,
                    json.dumps(stats, ensure_ascii=False),
                    now,
                ),
            )
            return int(cur.lastrowid)

    def list_recaps(self, chat_id: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if chat_id is not None:
                rows = conn.execute(
                    """
                    SELECT r.id, r.chat_id, c.title AS chat_title, r.year, r.model,
                           r.content, r.created_at
                    FROM recaps r
                    LEFT JOIN chats c ON r.chat_id = c.chat_id
                    WHERE r.chat_id = ?
                    ORDER BY r.created_at DESC
                    LIMIT ?
                    """,
                    (chat_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT r.id, r.chat_id, c.title AS chat_title, r.year, r.model,
                           r.content, r.created_at
                    FROM recaps r
                    LEFT JOIN chats c ON r.chat_id = c.chat_id
                    ORDER BY r.created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_recap(self, recap_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT r.*, c.title AS chat_title
                FROM recaps r
                LEFT JOIN chats c ON r.chat_id = c.chat_id
                WHERE r.id = ?
                """,
                (recap_id,),
            ).fetchone()
            return dict(row) if row else None
