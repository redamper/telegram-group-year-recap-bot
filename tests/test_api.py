"""End-to-end API tests for FastAPI backend, prompt customization, and recap generation."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import create_app


def test_full_api_workflow(tmp_path):
    app = create_app(db_path=tmp_path / "api_test.db", auto_start_bot=False)

    with TestClient(app) as client:
        # 1. Browser UI serves index.html
        r = client.get("/")
        assert r.status_code == 200
        assert "Telegram Group Year Recap" in r.text

        # 2. Load demo group
        r = client.post("/api/demo/load?year=2026")
        assert r.status_code == 200
        demo = r.json()
        chat_id = demo["chat_id"]
        assert demo["messages_created"] > 300

        # 3. List chats & analytics
        r = client.get("/api/chats")
        assert r.status_code == 200
        assert len(r.json()["chats"]) == 1

        r = client.get(f"/api/chats/{chat_id}/analytics?year=2026")
        assert r.status_code == 200
        analytics = r.json()
        assert analytics["overview"]["total_messages"] == demo["messages_created"]

        # 4. Edit system prompt & categories
        r = client.get("/api/prompts")
        assert r.status_code == 200
        prompts_data = r.json()
        custom_prompt = "You are a pirate captain announcing the annual crew awards with exact stats."
        cats = prompts_data["categories"]
        cats.append(
            {
                "id": "custom_coffee",
                "emoji": "☕",
                "title": "Caffeine Overlord",
                "description": "Mentions coffee the most.",
                "enabled": True,
            }
        )
        r = client.put(
            "/api/prompts",
            json={
                "system_prompt": custom_prompt,
                "categories": cats,
                "language": "English",
            },
        )
        assert r.status_code == 200
        updated = r.json()
        assert updated["system_prompt"] == custom_prompt
        assert "Caffeine Overlord" in updated["effective_preview"]

        # 5. Generate recap with mocked local LLM
        mock_recap_md = "# 🏆 2026 Year Recap\n\nAhoy! **Alex** is the Main Character!"
        with patch(
            "app.llm.LocalLLMClient.generate_recap",
            new=AsyncMock(return_value=mock_recap_md),
        ) as mocked_gen:
            r = client.post(
                f"/api/chats/{chat_id}/recap",
                json={"year": 2026, "model": "qwen2.5:14b", "temperature": 0.7},
            )
            assert r.status_code == 200
            recap = r.json()
            assert recap["content"] == mock_recap_md
            assert recap["model"] == "qwen2.5:14b"
            assert mocked_gen.await_count == 1
            called_sys_prompt = mocked_gen.await_args.args[0]
            assert custom_prompt in called_sys_prompt
            assert "Caffeine Overlord" in called_sys_prompt

        # 6. Verify saved recap appears in history
        r = client.get(f"/api/recaps?chat_id={chat_id}")
        assert r.status_code == 200
        assert len(r.json()["recaps"]) == 1

        # 7. Reset prompts to defaults
        r = client.post("/api/prompts/reset")
        assert r.status_code == 200
        assert "Caffeine Overlord" not in r.json()["effective_preview"]

        # 8. Settings update
        r = client.put(
            "/api/settings",
            json={"llm_model": "gemma3:12b", "llm_num_ctx": 16384},
        )
        assert r.status_code == 200
        assert r.json()["llm_model"] == "gemma3:12b"
