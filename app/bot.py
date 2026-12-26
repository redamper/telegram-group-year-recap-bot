"""Telegram Bot listener and command handler powered by python-telegram-bot."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from telegram import InputMediaPhoto, Message, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.analytics import compute_year_analytics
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

TELEGRAM_MAX_MESSAGE_LEN = 4000


def split_telegram_text(text: str, max_len: int = TELEGRAM_MAX_MESSAGE_LEN) -> list[str]:
    """Split long recaps cleanly on paragraph or newline boundaries for Telegram's 4096-char limit."""
    text = text.strip()
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_len:
        cut = remaining.rfind("\n\n", 0, max_len)
        if cut < max_len // 3:
            cut = remaining.rfind("\n", 0, max_len)
        if cut < max_len // 3:
            cut = max_len
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _extract_message_type(msg: Message) -> tuple[str, str | None]:
    if msg.voice:
        return "voice", None
    if msg.video_note:
        return "video_note", None
    if msg.sticker:
        return "sticker", msg.sticker.emoji
    if msg.animation:
        return "animation", None
    if msg.photo:
        return "photo", None
    if msg.video:
        return "video", None
    if msg.document:
        return "document", None
    return "text", None


def _extract_forward_label(msg: Message) -> str | None:
    origin = getattr(msg, "forward_origin", None)
    if origin is None:
        return None
    sender_user = getattr(origin, "sender_user", None)
    if sender_user:
        return sender_user.full_name
    sender_name = getattr(origin, "sender_user_name", None)
    if sender_name:
        return str(sender_name)
    chat = getattr(origin, "chat", None)
    if chat and getattr(chat, "title", None):
        return str(chat.title)
    return "forwarded"


class TelegramBotManager:
    """Manages the lifecycle of the Telegram bot inside the FastAPI asyncio event loop."""

    def __init__(
        self,
        db: Database,
        recap_generator: Callable[[int, int], Awaitable[dict[str, Any]]],
    ) -> None:
        self.db = db
        self.recap_generator = recap_generator
        self._app: Application | None = None
        self._running: bool = False
        self._bot_username: str | None = None
        self._last_error: str | None = None
        self._token: str = ""

    @property
    def status(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "configured": bool(self._token),
            "bot_username": self._bot_username,
            "last_error": self._last_error,
        }

    async def start(self, token: str) -> dict[str, Any]:
        token = token.strip()
        self._token = token
        if not token:
            self._last_error = "No TELEGRAM_BOT_TOKEN configured."
            return self.status

        if self._running:
            await self.stop()

        try:
            app = Application.builder().token(token).build()
            app.add_handler(CommandHandler("start", self._cmd_status))
            app.add_handler(CommandHandler("recap_status", self._cmd_status))
            app.add_handler(CommandHandler("stats", self._cmd_stats))
            app.add_handler(CommandHandler("recap", self._cmd_recap))
            app.add_handler(
                MessageHandler(
                    filters.ChatType.GROUPS & (~filters.COMMAND),
                    self._on_group_message,
                )
            )

            await app.initialize()
            me = await app.bot.get_me()
            self._bot_username = me.username
            await app.start()
            if app.updater:
                await app.updater.start_polling(
                    allowed_updates=["message", "edited_message"],
                    drop_pending_updates=False,
                )

            self._app = app
            self._running = True
            self._last_error = None
            logger.info("Telegram bot @%s started.", self._bot_username)
        except Exception as exc:
            self._running = False
            self._app = None
            self._bot_username = None
            self._last_error = str(exc)
            logger.exception("Failed to start Telegram bot")

        return self.status

    async def stop(self) -> dict[str, Any]:
        if self._app is not None:
            try:
                if self._app.updater and self._app.updater.running:
                    await self._app.updater.stop()
                await self._app.stop()
                await self._app.shutdown()
            except Exception as exc:
                logger.warning("Error stopping Telegram bot: %s", exc)
            finally:
                self._app = None
                self._running = False
        return self.status

    async def send_recap_to_chat(
        self,
        chat_id: int,
        content: str = "",
        image_paths: list[Path] | None = None,
    ) -> dict[str, int]:
        """Send reviewed infographic images (as a Telegram album) and/or text recap to a group."""
        if not self._running or self._app is None:
            raise RuntimeError("Telegram bot is not running. Start the bot with a valid token first.")

        valid_images = [p for p in (image_paths or []) if p.is_file()]
        text = (content or "").strip()

        if not valid_images and not text:
            raise ValueError("Nothing to send: provide recap text and/or select at least one infographic.")

        images_sent = 0
        if len(valid_images) == 1:
            with valid_images[0].open("rb") as fh:
                await self._app.bot.send_photo(chat_id=chat_id, photo=fh)
            images_sent = 1
        elif len(valid_images) > 1:
            # Telegram media groups support 2–10 photos per album
            for i in range(0, len(valid_images), 10):
                batch = valid_images[i : i + 10]
                handles = [p.open("rb") for p in batch]
                try:
                    media = [InputMediaPhoto(media=fh) for fh in handles]
                    await self._app.bot.send_media_group(chat_id=chat_id, media=media)
                    images_sent += len(batch)
                finally:
                    for fh in handles:
                        fh.close()

        chunks_sent = 0
        if text:
            chunks = split_telegram_text(text)
            for chunk in chunks:
                await self._app.bot.send_message(chat_id=chat_id, text=chunk)
            chunks_sent = len(chunks)

        return {"images_sent": images_sent, "chunks_sent": chunks_sent}

    # ---- Telegram Handlers ----

    async def _maybe_transcribe_telegram_media(
        self,
        msg: Message,
        msg_type: str,
    ) -> str:
        """Download and locally transcribe voice/video messages if enabled in settings."""
        cfg = self.db.get_transcription_config()
        if not cfg.enabled or not transcriber.is_available():
            return ""

        should_transcribe = msg_type in ("voice", "video_note") or (
            msg_type == "video" and cfg.transcribe_videos
        )
        if not should_transcribe:
            return ""

        media_obj = msg.voice or msg.video_note or msg.video
        if not media_obj:
            return ""

        max_bytes = max(cfg.max_file_mb, 1) * 1024 * 1024
        file_size = getattr(media_obj, "file_size", None) or 0
        if file_size > max_bytes:
            return ""

        suffix = ".ogg" if msg_type == "voice" else ".mp4"
        tmp_path: Path | None = None
        try:
            tg_file = await media_obj.get_file()
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp_path = Path(tmp.name)
            await tg_file.download_to_drive(custom_path=str(tmp_path))
            return await asyncio.to_thread(transcriber.transcribe_file, tmp_path, cfg)
        except Exception as exc:
            logger.warning("Failed to transcribe %s message %s: %s", msg_type, msg.message_id, exc)
            return ""
        finally:
            if tmp_path and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    async def _on_group_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        msg = update.effective_message
        chat = update.effective_chat
        user = update.effective_user
        if not msg or not chat or not user:
            return

        msg_type, media_emoji = _extract_message_type(msg)
        reply_to = msg.reply_to_message.message_id if msg.reply_to_message else None
        forwarded_from = _extract_forward_label(msg)
        sent_at = msg.date or datetime.now(timezone.utc)
        if sent_at.tzinfo is None:
            sent_at = sent_at.replace(tzinfo=timezone.utc)
        sent_ts = int(sent_at.timestamp())

        target_user_id = str(user.id)
        target_display_name = user.full_name or user.username or str(user.id)
        target_username = user.username
        text = (msg.text or msg.caption or "").strip()

        left_member = getattr(msg, "left_chat_member", None)
        if left_member is not None:
            if left_member.id != user.id:
                kicked_name = left_member.full_name or left_member.username or str(left_member.id)
                self.db.save_chat_event(
                    chat_id=chat.id,
                    message_id=msg.message_id,
                    event_type="kicked",
                    target_name=kicked_name,
                    target_user_id=str(left_member.id),
                    actor_name=target_display_name,
                    actor_user_id=target_user_id,
                    sent_at=sent_at,
                    chat_title=chat.title or f"Group {chat.id}",
                    chat_type=str(chat.type),
                )
            return

        if user.is_bot:
            downloader_bots = self.db.get_downloader_bots()
            if not (
                is_downloader_bot(target_display_name, target_username, downloader_bots)
                and msg_type in DOWNLOADER_MEDIA_TYPES
            ):
                return

            # Match back to the human who posted the TikTok/Reels/Shorts link
            matched: dict[str, Any] | None = None
            if reply_to is not None:
                matched = self.db.get_message_by_id(chat.id, reply_to)
            if matched is None:
                recent = self.db.get_recent_messages(chat.id, before_ts=sent_ts, window_seconds=180)
                matched = find_matching_link_record(
                    recent,
                    bot_sent_ts=sent_ts,
                    reply_to_message_id=reply_to,
                    window_seconds=180,
                )
            if not matched:
                return

            # Attribute this downloaded video to the human who sent the link,
            # replacing their link message as if they sent the video directly.
            target_user_id = str(matched["user_id"])
            target_display_name = str(matched["user_display_name"])
            target_username = matched.get("username")
            human_commentary = strip_urls(matched.get("text"))
            text = human_commentary
            self.db.delete_message(chat.id, int(matched["message_id"]))

        # Transcribe voice / video_note (and optionally video) locally and bind to target person
        transcript = await self._maybe_transcribe_telegram_media(msg, msg_type)
        if transcript:
            text = merge_text_and_transcript(text, transcript, msg_type)

        self.db.save_message(
            chat_id=chat.id,
            message_id=msg.message_id,
            user_id=target_user_id,
            user_display_name=target_display_name,
            username=target_username,
            text=text,
            message_type=msg_type,
            media_emoji=media_emoji,
            reply_to_message_id=reply_to,
            forwarded_from=forwarded_from,
            reactions_count=0,
            sent_at=sent_at,
            chat_title=chat.title or f"Group {chat.id}",
            chat_type=str(chat.type),
            is_bot=False,
        )

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        msg = update.effective_message
        if not chat or not msg:
            return

        year = datetime.now(timezone.utc).year
        if chat.type in ("group", "supergroup"):
            self.db.upsert_chat(chat.id, chat.title or f"Group {chat.id}", str(chat.type))
            messages = self.db.get_messages_for_year(chat.id, year)
            await msg.reply_text(
                f"Year Recap Bot is active in {chat.title}!\n"
                f"Logged {len(messages)} messages since Jan 1, {year}.\n\n"
                f"Commands:\n"
                f"/stats - Instant {year} leaderboard & fun stats\n"
                f"/recap - Generate full AI Year Recap using your local LLM\n\n"
                f"Tip: To include older messages from Jan 1st before I joined, "
                f"export this chat as JSON in Telegram Desktop and upload it in the local web UI."
            )
        else:
            await msg.reply_text(
                "Add me to a Telegram group (and disable Group Privacy in @BotFather via /setprivacy -> Disable) "
                "so I can analyze messages from Jan 1st and generate your Year Recap!"
            )

    async def _cmd_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        msg = update.effective_message
        if not chat or not msg:
            return

        year = datetime.now(timezone.utc).year
        if context.args and context.args[0].isdigit():
            year = int(context.args[0])

        analytics = compute_year_analytics(self.db, chat.id, year)
        ov = analytics["overview"]
        if ov["total_messages"] == 0:
            await msg.reply_text(
                f"No messages logged for {year} yet! Keep chatting or import a Telegram Desktop JSON export in the web UI."
            )
            return

        lines = [
            f"📊 {analytics['chat_title']} — {year} Quick Stats (since Jan 1)",
            f"💬 Messages: {ov['total_messages']} | ✍️ Words: {ov['total_words']} | 👥 Active: {ov['active_members']}",
            f"🔥 Longest streak: {ov['longest_streak_days']} days",
        ]
        if ov["busiest_day"]:
            lines.append(f"📅 Busiest day: {ov['busiest_day']['date']} ({ov['busiest_day']['count']} msgs)")

        lines.append("\n🏆 Top Contributors:")
        for idx, m in enumerate(analytics["members"][:5], start=1):
            lines.append(f"{idx}. {m['display_name']} — {m['message_count']} msgs ({m['share_pct']}%)")

        if analytics["awards_preview"]:
            lines.append("\n🎖️ Fun Award Leaders:")
            for a in analytics["awards_preview"][:5]:
                lines.append(f"{a['emoji']} {a['title']}: {a['winner']} ({a['detail']})")

        await msg.reply_text("\n".join(lines))

    async def _cmd_recap(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        msg = update.effective_message
        if not chat or not msg:
            return

        year = datetime.now(timezone.utc).year
        if context.args and context.args[0].isdigit():
            year = int(context.args[0])

        status_msg = await msg.reply_text(
            f"🎬 Generating {year} Year Recap (Jan 1 – Dec 31) with your local LLM... Hang tight!"
        )
        try:
            result = await self.recap_generator(chat.id, year)
            chunks = split_telegram_text(result["content"])
            await status_msg.edit_text(chunks[0])
            for extra in chunks[1:]:
                await msg.reply_text(extra)
        except Exception as exc:
            await status_msg.edit_text(f"Could not generate recap: {exc}")
