"""FastAPI backend powering the Telegram Group Year Recap browser UI and local bot."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.analytics import compute_year_analytics, format_analytics_for_llm
from app.bot import TelegramBotManager
from app.config import get_settings
from app.database import Database
from app.importer import (
    generate_demo_group,
    import_telegram_export,
    import_telegram_export_folder,
)
from app.infographics import (
    generate_infographics,
    get_infographics_dir,
    list_existing_infographics,
    resolve_infographic_paths,
)
from app.llm import LLMConfig, LocalLLMClient, RECOMMENDED_RTX_4070_MODELS
from app.prompts import (
    DEFAULT_SYSTEM_PROMPT,
    PROMPT_PRESETS,
    build_effective_system_prompt,
    get_default_categories,
)
from app.transcriber import TranscriptionConfig, transcriber

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


# ---- Pydantic Schemas ----


class CategoryItem(BaseModel):
    id: str
    emoji: str = "✨"
    title: str
    title_uk: str = ""
    description: str = ""
    enabled: bool = True


class PromptUpdateRequest(BaseModel):
    system_prompt: str = Field(..., min_length=10)
    categories: list[CategoryItem]
    language: str = "auto"


class SettingsUpdateRequest(BaseModel):
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    llm_temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    llm_num_ctx: int | None = Field(default=None, ge=2048, le=131072)
    telegram_bot_token: str | None = None
    downloader_bots: list[str] | None = None
    transcription_enabled: bool | None = None
    transcription_model: str | None = None
    transcription_device: str | None = None
    transcription_transcribe_videos: bool | None = None
    transcription_max_file_mb: int | None = Field(default=None, ge=1, le=200)


class GenerateRecapRequest(BaseModel):
    year: int | None = None
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    language: str | None = None


class SendRecapRequest(BaseModel):
    content: str = ""
    year: int | None = None
    image_ids: list[str] = Field(default_factory=list)


class GenerateInfographicsRequest(BaseModel):
    year: int | None = None
    language: str | None = None


class ImportFolderRequest(BaseModel):
    folder_path: str = Field(..., min_length=1)
    year_filter: int | None = None
    transcribe_media: bool = True


# ---- Application State Helper ----


class AppContext:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.env = get_settings()
        self.db = Database(db_path if db_path is not None else self.env.database_path)
        self.data_dir = self.db.db_path.parent
        self.bot = TelegramBotManager(self.db, self.generate_recap_for_chat)

    def get_llm_config(self) -> LLMConfig:
        return LLMConfig(
            base_url=(self.db.get_setting("llm_base_url") or self.env.llm_base_url).rstrip("/"),
            model=self.db.get_setting("llm_model") or self.env.llm_model,
            api_key=self.db.get_setting("llm_api_key") or self.env.llm_api_key,
            temperature=float(
                self.db.get_setting("llm_temperature") or self.env.llm_temperature
            ),
            num_ctx=int(self.db.get_setting("llm_num_ctx") or self.env.llm_num_ctx),
        )

    def get_bot_token(self) -> str:
        saved = self.db.get_setting("telegram_bot_token")
        if saved is not None:
            return saved.strip()
        return self.env.telegram_bot_token

    async def generate_recap_for_chat(
        self,
        chat_id: int,
        year: int | None = None,
        *,
        model_override: str | None = None,
        temperature_override: float | None = None,
        language_override: str | None = None,
    ) -> dict[str, Any]:
        target_year = year or datetime.now(timezone.utc).year
        analytics = compute_year_analytics(self.db, chat_id, target_year)
        if analytics["overview"]["total_messages"] == 0:
            raise ValueError(
                f"No messages found for this group in {target_year} (since Jan 1, {target_year})."
            )

        base_prompt = self.db.get_system_prompt()
        categories = self.db.get_categories()
        language = language_override or self.db.get_recap_language()
        effective_prompt = build_effective_system_prompt(base_prompt, categories, language)
        digest = format_analytics_for_llm(analytics)

        llm_cfg = self.get_llm_config()
        client = LocalLLMClient(llm_cfg)
        used_model = (model_override or llm_cfg.model).strip()

        content = await client.generate_recap(
            effective_prompt,
            digest,
            model_override=used_model,
            temperature_override=temperature_override,
        )

        recap_id = self.db.save_recap(
            chat_id=chat_id,
            year=target_year,
            model=used_model,
            system_prompt=effective_prompt,
            content=content,
            stats=analytics["overview"],
        )

        return {
            "id": recap_id,
            "chat_id": chat_id,
            "chat_title": analytics["chat_title"],
            "year": target_year,
            "model": used_model,
            "content": content,
            "overview": analytics["overview"],
        }


def create_app(db_path: Path | str | None = None, auto_start_bot: bool = True) -> FastAPI:
    ctx = AppContext(db_path=db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if auto_start_bot:
            token = ctx.get_bot_token()
            if token:
                await ctx.bot.start(token)
        yield
        await ctx.bot.stop()

    application = FastAPI(
        title="Telegram Group Year Recap Bot",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.ctx = ctx

    # ---- Status & Settings ----

    @application.get("/api/status")
    async def get_status() -> dict[str, Any]:
        llm_cfg = ctx.get_llm_config()
        llm_health = await LocalLLMClient(llm_cfg).check_health()
        chats = ctx.db.list_chats()
        t_cfg = ctx.db.get_transcription_config()
        return {
            "current_year": datetime.now(timezone.utc).year,
            "bot": ctx.bot.status,
            "llm": {
                **llm_health,
                "active_model": llm_cfg.model,
                "temperature": llm_cfg.temperature,
                "num_ctx": llm_cfg.num_ctx,
                "recommended_models": RECOMMENDED_RTX_4070_MODELS,
            },
            "transcription": {
                **transcriber.status(),
                "enabled": t_cfg.enabled,
                "model_size": t_cfg.model_size,
                "device": t_cfg.device,
                "transcribe_videos": t_cfg.transcribe_videos,
            },
            "downloader_bots": ctx.db.get_downloader_bots(),
            "chat_count": len(chats),
        }

    @application.get("/api/llm/models")
    async def list_llm_models(base_url: str | None = Query(default=None)) -> dict[str, Any]:
        llm_cfg = ctx.get_llm_config()
        if base_url and base_url.strip():
            llm_cfg = LLMConfig(
                base_url=base_url.strip().rstrip("/"),
                model=llm_cfg.model,
                api_key=llm_cfg.api_key,
                temperature=llm_cfg.temperature,
                num_ctx=llm_cfg.num_ctx,
            )
        health = await LocalLLMClient(llm_cfg).check_health()
        return {
            **health,
            "active_model": llm_cfg.model,
            "recommended_models": RECOMMENDED_RTX_4070_MODELS,
        }

    @application.get("/api/settings")
    async def get_runtime_settings() -> dict[str, Any]:
        llm_cfg = ctx.get_llm_config()
        token = ctx.get_bot_token()
        t_cfg = ctx.db.get_transcription_config()
        masked = f"{token[:6]}...{token[-4:]}" if len(token) > 12 else ("configured" if token else "")
        return {
            "llm_base_url": llm_cfg.base_url,
            "llm_model": llm_cfg.model,
            "llm_api_key": llm_cfg.api_key,
            "llm_temperature": llm_cfg.temperature,
            "llm_num_ctx": llm_cfg.num_ctx,
            "telegram_bot_token_configured": bool(token),
            "telegram_bot_token_masked": masked,
            "bot_status": ctx.bot.status,
            "downloader_bots": ctx.db.get_downloader_bots(),
            "transcription_enabled": t_cfg.enabled,
            "transcription_model": t_cfg.model_size,
            "transcription_device": t_cfg.device,
            "transcription_transcribe_videos": t_cfg.transcribe_videos,
            "transcription_max_file_mb": t_cfg.max_file_mb,
            "transcription_available": transcriber.is_available(),
        }

    @application.put("/api/settings")
    async def update_runtime_settings(payload: SettingsUpdateRequest) -> dict[str, Any]:
        if payload.llm_base_url is not None:
            ctx.db.set_setting("llm_base_url", payload.llm_base_url.strip().rstrip("/"))
        if payload.llm_model is not None:
            ctx.db.set_setting("llm_model", payload.llm_model.strip())
        if payload.llm_api_key is not None:
            ctx.db.set_setting("llm_api_key", payload.llm_api_key.strip())
        if payload.llm_temperature is not None:
            ctx.db.set_setting("llm_temperature", str(payload.llm_temperature))
        if payload.llm_num_ctx is not None:
            ctx.db.set_setting("llm_num_ctx", str(payload.llm_num_ctx))
        if payload.telegram_bot_token is not None:
            ctx.db.set_setting("telegram_bot_token", payload.telegram_bot_token.strip())
        if payload.downloader_bots is not None:
            ctx.db.set_downloader_bots(payload.downloader_bots)

        if any(
            v is not None
            for v in (
                payload.transcription_enabled,
                payload.transcription_model,
                payload.transcription_device,
                payload.transcription_transcribe_videos,
                payload.transcription_max_file_mb,
            )
        ):
            curr = ctx.db.get_transcription_config()
            updated_t = TranscriptionConfig(
                enabled=payload.transcription_enabled if payload.transcription_enabled is not None else curr.enabled,
                model_size=payload.transcription_model.strip() if payload.transcription_model is not None else curr.model_size,
                device=payload.transcription_device.strip() if payload.transcription_device is not None else curr.device,
                language=curr.language,
                transcribe_videos=(
                    payload.transcription_transcribe_videos
                    if payload.transcription_transcribe_videos is not None
                    else curr.transcribe_videos
                ),
                max_file_mb=(
                    payload.transcription_max_file_mb
                    if payload.transcription_max_file_mb is not None
                    else curr.max_file_mb
                ),
            )
            ctx.db.set_transcription_config(updated_t)

        return await get_runtime_settings()

    @application.post("/api/bot/start")
    async def start_bot() -> dict[str, Any]:
        token = ctx.get_bot_token()
        if not token:
            raise HTTPException(
                status_code=400,
                detail="Please save a TELEGRAM_BOT_TOKEN in Settings before starting the bot.",
            )
        return await ctx.bot.start(token)

    @application.post("/api/bot/stop")
    async def stop_bot() -> dict[str, Any]:
        return await ctx.bot.stop()

    # ---- Prompts & Categories ----

    @application.get("/api/prompts")
    async def get_prompts() -> dict[str, Any]:
        system_prompt = ctx.db.get_system_prompt()
        categories = ctx.db.get_categories()
        language = ctx.db.get_recap_language()
        return {
            "system_prompt": system_prompt,
            "categories": categories,
            "language": language,
            "presets": PROMPT_PRESETS,
            "effective_preview": build_effective_system_prompt(
                system_prompt, categories, language
            ),
        }

    @application.put("/api/prompts")
    async def update_prompts(payload: PromptUpdateRequest) -> dict[str, Any]:
        ctx.db.set_system_prompt(payload.system_prompt)
        ctx.db.set_categories([c.model_dump() for c in payload.categories])
        ctx.db.set_recap_language(payload.language)
        return await get_prompts()

    @application.post("/api/prompts/reset")
    async def reset_prompts() -> dict[str, Any]:
        ctx.db.set_system_prompt(DEFAULT_SYSTEM_PROMPT)
        ctx.db.set_categories(get_default_categories())
        ctx.db.set_recap_language("auto")
        return await get_prompts()

    # ---- Chats & Analytics ----

    @application.get("/api/chats")
    async def list_chats() -> dict[str, Any]:
        chats = ctx.db.list_chats()
        current_year = datetime.now(timezone.utc).year
        for c in chats:
            years = ctx.db.get_available_years(c["chat_id"])
            if current_year not in years:
                years = [current_year] + years
            c["available_years"] = sorted(set(years), reverse=True)
        return {"chats": chats, "current_year": current_year}

    @application.delete("/api/chats/{chat_id}")
    async def delete_chat(chat_id: int) -> dict[str, Any]:
        deleted = ctx.db.delete_chat(chat_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Chat not found.")
        return {"deleted": True, "chat_id": chat_id}

    @application.get("/api/chats/{chat_id}/analytics")
    async def get_chat_analytics(
        chat_id: int,
        year: int | None = Query(default=None, ge=2013, le=2100),
    ) -> dict[str, Any]:
        chat = ctx.db.get_chat(chat_id)
        if not chat:
            raise HTTPException(status_code=404, detail="Chat not found.")
        return compute_year_analytics(ctx.db, chat_id, year)

    # ---- Recap Generation & History ----

    @application.post("/api/chats/{chat_id}/recap")
    async def create_recap(
        chat_id: int,
        payload: GenerateRecapRequest | None = None,
    ) -> dict[str, Any]:
        chat = ctx.db.get_chat(chat_id)
        if not chat:
            raise HTTPException(status_code=404, detail="Chat not found.")

        req = payload or GenerateRecapRequest()
        try:
            return await ctx.generate_recap_for_chat(
                chat_id,
                req.year,
                model_override=req.model,
                temperature_override=req.temperature,
                language_override=req.language,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("LLM recap generation failed")
            raise HTTPException(
                status_code=502,
                detail=f"Local LLM error: {exc}. Make sure Ollama (or your local LLM server) is running and the selected model is pulled.",
            ) from exc

    # ---- Infographics (Generate, Review, Serve) ----

    @application.get("/api/chats/{chat_id}/infographics")
    async def get_chat_infographics(
        chat_id: int,
        year: int | None = Query(default=None, ge=2013, le=2100),
        language: str | None = Query(default=None),
    ) -> dict[str, Any]:
        chat = ctx.db.get_chat(chat_id)
        if not chat:
            raise HTTPException(status_code=404, detail="Chat not found.")
        target_year = year or datetime.now(timezone.utc).year
        lang = language or ctx.db.get_recap_language()
        images = list_existing_infographics(ctx.data_dir, chat_id, target_year, language=lang)
        return {"chat_id": chat_id, "year": target_year, "images": images}

    @application.post("/api/chats/{chat_id}/infographics")
    async def create_chat_infographics(
        chat_id: int,
        payload: GenerateInfographicsRequest | None = None,
    ) -> dict[str, Any]:
        chat = ctx.db.get_chat(chat_id)
        if not chat:
            raise HTTPException(status_code=404, detail="Chat not found.")
        target_year = (payload.year if payload and payload.year else None) or datetime.now(timezone.utc).year
        lang = (payload.language if payload and payload.language else None) or ctx.db.get_recap_language()
        analytics = compute_year_analytics(ctx.db, chat_id, target_year)
        try:
            images = generate_infographics(analytics, ctx.data_dir, language=lang)
            return {"chat_id": chat_id, "year": target_year, "images": images}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/infographics/{chat_id}/{year}/{filename}")
    async def serve_infographic_image(chat_id: int, year: int, filename: str) -> FileResponse:
        if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".png"):
            raise HTTPException(status_code=400, detail="Invalid filename.")
        file_path = get_infographics_dir(ctx.data_dir, chat_id, year) / filename
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="Infographic image not found.")
        return FileResponse(file_path, media_type="image/png")

    @application.post("/api/chats/{chat_id}/send-recap")
    async def send_recap(chat_id: int, payload: SendRecapRequest) -> dict[str, Any]:
        target_year = payload.year or datetime.now(timezone.utc).year
        image_paths = (
            resolve_infographic_paths(ctx.data_dir, chat_id, target_year, payload.image_ids)
            if payload.image_ids
            else []
        )
        try:
            result = await ctx.bot.send_recap_to_chat(
                chat_id,
                content=payload.content,
                image_paths=image_paths,
            )
            return {
                "sent": True,
                "images_sent": result["images_sent"],
                "chunks_sent": result["chunks_sent"],
            }
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/recaps")
    async def list_recaps(chat_id: int | None = Query(default=None)) -> dict[str, Any]:
        return {"recaps": ctx.db.list_recaps(chat_id=chat_id, limit=30)}

    # ---- Import & Demo Data ----

    @application.post("/api/import/telegram-json")
    async def upload_telegram_json(
        file: UploadFile = File(...),
        year_filter: int | None = Form(default=None),
        override_chat_id: int | None = Form(default=None),
    ) -> dict[str, Any]:
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        try:
            return import_telegram_export(
                ctx.db,
                raw,
                override_chat_id=override_chat_id,
                year_filter=year_filter,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Import failed: {exc}") from exc

    @application.post("/api/import/telegram-folder")
    async def import_telegram_folder(payload: ImportFolderRequest) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(
                import_telegram_export_folder,
                ctx.db,
                payload.folder_path,
                year_filter=payload.year_filter,
                transcribe_media=payload.transcribe_media,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Folder import failed: {exc}") from exc

    @application.post("/api/demo/load")
    async def load_demo_group(year: int | None = Query(default=None)) -> dict[str, Any]:
        return generate_demo_group(ctx.db, year=year)

    # ---- Browser UI Static Files ----

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/")
    async def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
