"""Entry point to launch the Telegram Group Year Recap backend, browser UI, and bot."""

import uvicorn

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    print(f"Starting Telegram Group Year Recap Bot UI at http://{settings.app_host}:{settings.app_port}")
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
