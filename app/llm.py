"""Local LLM / SLM client optimized for Ollama and OpenAI-compatible servers on RTX 4070 (12GB VRAM)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

RECOMMENDED_RTX_4070_MODELS: list[dict[str, str]] = [
    {
        "name": "gemma4:12b",
        "vram": "~8.0 GB (Q4_K_M)",
        "tier": "Best Overall",
        "note": "Native system prompt support, sharp humor, and strong Ukrainian/Russian & English on RTX 4070.",
    },
    {
        "name": "qwen2.5:14b",
        "vram": "~9.0 GB (Q4_K_M)",
        "tier": "Recommended",
        "note": "Strong instruction following and multilingual support (EN/UK/RU) on RTX 4070.",
    },
    {
        "name": "gemma3:12b",
        "vram": "~8.1 GB (Q4_K_M)",
        "tier": "Creative",
        "note": "Great witty writing and storytelling with comfortable VRAM headroom.",
    },
    {
        "name": "mistral-nemo:12b",
        "vram": "~7.1 GB (Q4_K_M)",
        "tier": "Long Context",
        "note": "12B model with strong long-context handling.",
    },
    {
        "name": "llama3.1:8b",
        "vram": "~4.9 GB (Q4_K_M)",
        "tier": "Fast SLM",
        "note": "Blazing fast generation; leaves plenty of VRAM free while gaming or multitasking.",
    },
    {
        "name": "qwen2.5:7b",
        "vram": "~4.7 GB (Q4_K_M)",
        "tier": "Fast Multilingual SLM",
        "note": "Lightweight multilingual SLM for instant recaps.",
    },
]


@dataclass
class LLMConfig:
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:14b"
    api_key: str = "ollama"
    temperature: float = 0.8
    num_ctx: int = 16384


class LocalLLMClient:
    """Async client that talks to local Ollama or any OpenAI-compatible server (LM Studio, vLLM, llama.cpp)."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    @property
    def is_openai_compat(self) -> bool:
        url = self.config.base_url.rstrip("/")
        return url.endswith("/v1")

    async def check_health(self) -> dict[str, Any]:
        """Check if the local LLM server is reachable and list installed models."""
        base = self.config.base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                if self.is_openai_compat:
                    headers = {}
                    if self.config.api_key:
                        headers["Authorization"] = f"Bearer {self.config.api_key}"
                    resp = await client.get(f"{base}/models", headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                    models = [m.get("id") for m in data.get("data", []) if m.get("id")]
                    return {
                        "online": True,
                        "provider": "openai-compatible",
                        "base_url": base,
                        "models": models,
                        "error": None,
                    }
                else:
                    resp = await client.get(f"{base}/api/tags")
                    resp.raise_for_status()
                    data = resp.json()
                    models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                    return {
                        "online": True,
                        "provider": "ollama",
                        "base_url": base,
                        "models": models,
                        "error": None,
                    }
        except Exception as exc:
            return {
                "online": False,
                "provider": "openai-compatible" if self.is_openai_compat else "ollama",
                "base_url": base,
                "models": [],
                "error": str(exc),
            }

    async def generate_recap(
        self,
        system_prompt: str,
        analytics_digest: str,
        *,
        model_override: str | None = None,
        temperature_override: float | None = None,
    ) -> str:
        """Generate the year recap text from the local LLM."""
        base = self.config.base_url.rstrip("/")
        model = (model_override or self.config.model).strip()
        temperature = (
            temperature_override
            if temperature_override is not None
            else self.config.temperature
        )

        user_prompt = (
            "Here is the complete Telegram group chat analytics digest and sampled real messages "
            "from January 1st through the end of the calendar year.\n\n"
            f"{analytics_digest}\n\n"
            "Now write the full Year Recap following all instructions and categories in your system prompt."
        )

        # Local 12B-14B models on RTX 4070 typically take 10-60s depending on length & cold load
        timeout = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)

        async with httpx.AsyncClient(timeout=timeout) as client:
            if self.is_openai_compat:
                headers = {"Content-Type": "application/json"}
                if self.config.api_key:
                    headers["Authorization"] = f"Bearer {self.config.api_key}"
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "stream": False,
                }
                resp = await client.post(
                    f"{base}/chat/completions", json=payload, headers=headers
                )
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise RuntimeError("Local LLM returned an empty response.")
                return str(choices[0]["message"]["content"]).strip()
            else:
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_ctx": self.config.num_ctx,
                    },
                }
                resp = await client.post(f"{base}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                content = (data.get("message") or {}).get("content", "")
                if not content:
                    raise RuntimeError("Ollama returned an empty response.")
                return str(content).strip()
