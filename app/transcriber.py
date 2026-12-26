"""Local speech-to-text transcription for Telegram voice and video messages using faster-whisper."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

RECOMMENDED_WHISPER_MODELS: list[dict[str, str]] = [
    {
        "name": "large-v3-turbo",
        "vram": "~2.5 GB (float16)",
        "note": "Best accuracy & speed for Ukrainian + Russian mixed speech on RTX 4070.",
    },
    {
        "name": "medium",
        "vram": "~1.8 GB (float16)",
        "note": "Great accuracy for Ukrainian & Russian with smaller download.",
    },
    {
        "name": "small",
        "vram": "~0.9 GB",
        "note": "Very fast lightweight model (good on CPU too).",
    },
    {
        "name": "base",
        "vram": "~0.4 GB",
        "note": "Fastest minimal model for quick testing.",
    },
]


@dataclass
class TranscriptionConfig:
    enabled: bool = True
    model_size: str = "large-v3-turbo"
    device: str = "auto"  # auto | cuda | cpu
    language: str | None = None  # None = auto-detect (handles UK + RU mixed speech!)
    transcribe_videos: bool = False  # Always transcribes voice & video_note; optionally regular videos too
    max_file_mb: int = 25


class LocalTranscriber:
    """Thread-safe lazy loader for faster-whisper (CUDA on RTX 4070 with automatic CPU fallback)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Any = None
        self._loaded_key: tuple[str, str] | None = None
        self._available: bool | None = None
        self._last_error: str | None = None

    def is_available(self) -> bool:
        if self._available is None:
            try:
                import faster_whisper  # noqa: F401
                self._available = True
            except Exception as exc:
                self._available = False
                self._last_error = str(exc)
        return self._available

    def status(self) -> dict[str, Any]:
        return {
            "available": self.is_available(),
            "loaded_model": self._loaded_key[0] if self._loaded_key else None,
            "loaded_device": self._loaded_key[1] if self._loaded_key else None,
            "last_error": self._last_error,
            "recommended_models": RECOMMENDED_WHISPER_MODELS,
        }

    def _ensure_model(self, model_size: str, device: str) -> Any:
        if not self.is_available():
            raise RuntimeError(
                "faster-whisper is not installed. Run `pip install faster-whisper` to enable voice/video transcription."
            )

        from faster_whisper import WhisperModel

        requested_device = (device or "auto").lower()
        key = (model_size, requested_device)

        with self._lock:
            if self._model is not None and self._loaded_key == key:
                return self._model

            # Try CUDA float16 first when auto or cuda is requested, fall back cleanly to CPU int8
            candidates: list[tuple[str, str]]
            if requested_device == "cpu":
                candidates = [("cpu", "int8")]
            elif requested_device == "cuda":
                candidates = [("cuda", "float16"), ("cuda", "int8_float16")]
            else:
                candidates = [("cuda", "float16"), ("cpu", "int8")]

            last_exc: Exception | None = None
            for dev, compute_type in candidates:
                try:
                    logger.info("Loading faster-whisper model '%s' on %s (%s)...", model_size, dev, compute_type)
                    self._model = WhisperModel(model_size, device=dev, compute_type=compute_type)
                    self._loaded_key = (model_size, requested_device)
                    self._last_error = None
                    return self._model
                except Exception as exc:
                    last_exc = exc
                    logger.warning("Failed to load faster-whisper on %s (%s): %s", dev, compute_type, exc)

            self._last_error = str(last_exc)
            raise RuntimeError(f"Could not initialize faster-whisper: {last_exc}")

    def transcribe_file(
        self,
        file_path: Path | str,
        config: TranscriptionConfig,
    ) -> str:
        """Transcribe an audio or video file (OGG/MP3/MP4/WEBM) into plain text."""
        path = Path(file_path)
        if not path.is_file():
            return ""
        max_bytes = max(config.max_file_mb, 1) * 1024 * 1024
        if path.stat().st_size > max_bytes:
            logger.info("Skipping transcription for %s (exceeds %d MB limit)", path.name, config.max_file_mb)
            return ""

        model = self._ensure_model(config.model_size, config.device)
        lang = config.language if config.language and config.language.lower() != "auto" else None

        with self._lock:
            segments, _info = model.transcribe(
                str(path),
                language=lang,
                beam_size=5,
                vad_filter=True,
            )
            parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
        return " ".join(parts).strip()


# Shared singleton instance
transcriber = LocalTranscriber()
