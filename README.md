# 🎉 Telegram Group Year Recap Bot

A local-first **Python + Browser UI** Telegram bot that analyzes your Telegram group's messages and members starting from **January 1st of the current calendar year**, computes rich deterministic chat statistics, and uses a **local LLM / SLM** (tuned for an **NVIDIA RTX 4070 12 GB**) to generate a hilarious, personalized Year-in-Review.

---

## ✨ Features

- **Jan 1st → Dec 31st Calendar-Year Analytics**: Tracks messages, word counts, active days, streaks, monthly & hourly activity, 3 AM messages, voice/video notes, stickers/GIFs, CAPS LOCK shouts, links, reply chains, bursts, and top emojis.
- **Runs 100% Locally on Your PC**: Python (`FastAPI` + `python-telegram-bot` + `SQLite`) + local LLM via **Ollama** (or any OpenAI-compatible server like LM Studio / vLLM / llama.cpp). No cloud API keys or paid subscriptions needed.
- **Modern Browser UI**: Sleek dark dashboard at `http://127.0.0.1:8000` to view leaderboards, charts, fun award previews, edit prompts, import history, generate recaps & infographics, review everything, and send them directly to your Telegram group.
- **Wrapped-Style Infographic PNGs (English & Ukrainian, Review Before Sending)**: Locally renders 4 high-resolution (`1080×1350`) PNG cards (*Year in Numbers*, *Activity Pulse*, *Top Contributors*, and *Funny Category Awards*) in **English or Ukrainian** using `Pillow` (zero GPU VRAM needed). Zoom in and review every image in the browser UI, check/uncheck which cards to include, download PNGs, and send the selected images as a Telegram photo album together with your text recap.
- **Local Voice & Video Transcription (`faster-whisper`)**: Locally transcribes spoken **Ukrainian, Russian & English** in voice messages and round video circles on your RTX 4070 (`large-v3-turbo`) and binds every transcript directly to the member who sent it (works for both live bot messages and local Telegram Desktop export folders).
- **Downloader-Bot Video Attribution (`TikArchive 🇺🇦 | TikTok Downloader`)**: When a member sends a TikTok / Instagram Reels / YouTube Shorts link and a downloader bot (default: `TikArchive 🇺🇦 | TikTok Downloader`, customizable in Settings) posts the downloaded video right after, the video is automatically attributed to that member—replacing their link as if they sent the video directly.
- **Customizable System Prompt & Metrics**: Edit the system prompt right in the browser, switch between tone presets (*Balanced & Funny*, *Savage Roast Mode 🔥*, *Wholesome & Nostalgic 💛*, *Corporate Annual Report 📊*), and add/edit/toggle categories.
- **12 Cool & Funny Default Categories**:
  - 🏆 Main Character of the Year
  - 🦉 Certified 3 AM Menace (Night Owl)
  - 👻 Professional Lurker / Ghost of the Year
  - 🎙️ Unpaid Podcast Host (Voice Note Terrorist)
  - 😂 Meme & Sticker Lord
  - 🔥 Drama & Hot Take Instigator
  - 📢 CAPS LOCK Enthusiast
  - 🔗 No-Context Link Dumper
  - 💬 Double-Texting Monologue Champion
  - 🤡 Out-of-Context Quote of the Year
  - 📅 Plot Twists & Lore Highlights
  - 🔮 Unhinged Predictions for Next Year
- **Live Bot + Jan 1st History Backfill**: Logs all new group messages automatically AND supports uploading Telegram Desktop `result.json` exports so you can include messages sent from Jan 1st before the bot joined.

---

## ⚡ Recommended Local Models for RTX 4070 (12 GB VRAM)

This project defaults to **Ollama** (`http://localhost:11434`) with **`qwen2.5:14b`**, which fits comfortably inside 12 GB VRAM and excels at humor, structured recaps, and multilingual chats (English, Ukrainian, Russian, etc.):

| Model | Approx. VRAM (Q4_K_M) | Best For | Pull Command |
| :--- | :--- | :--- | :--- |
| **`qwen2.5:14b`** *(Default)* | ~9.0 GB | Best overall humor, instruction following & multilingual chats | `ollama pull qwen2.5:14b` |
| **`gemma3:12b`** | ~8.1 GB | Creative, witty storytelling with comfortable VRAM headroom | `ollama pull gemma3:12b` |
| **`mistral-nemo:12b`** | ~7.1 GB | Strong 12B model with long context support | `ollama pull mistral-nemo:12b` |
| **`llama3.1:8b`** | ~4.9 GB | Ultra-fast SLM (leaves GPU headroom for multitasking/gaming) | `ollama pull llama3.1:8b` |
| **`qwen2.5:7b`** | ~4.7 GB | Fast multilingual SLM | `ollama pull qwen2.5:7b` |

> **Using LM Studio or llama.cpp instead of Ollama?**  
> In the Browser UI (**Bot, LLM & Import** tab) or `.env`, set `LLM_BASE_URL` to your OpenAI-compatible endpoint ending in `/v1` (for example, `http://localhost:1234/v1`).

---

## 🤖 Step-by-Step: Create a Telegram Bot & Connect It to Your Backend

### 1. Create the Bot with `@BotFather`
1. Open Telegram and search for **`@BotFather`** (verified blue checkmark).
2. Send `/newbot`.
3. Choose a **display name** for your bot (e.g., `Our Group Year Recap`).
4. Choose a **username** ending in `bot` (e.g., `our_group_recap_bot`).
5. `@BotFather` will reply with your **HTTP API Token** (looks like `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`). Copy it and keep it private!

### 2. Disable Group Privacy Mode (CRITICAL!)
By default, Telegram bots in groups can only see `/` commands and replies to themselves. To let your bot analyze all group messages:
1. In `@BotFather`, send `/setprivacy`.
2. Select your new bot.
3. Choose **`Disable`**.
4. *(Optional)* Set bot commands in `@BotFather` with `/setcommands`:
   ```text
   recap - Generate the current calendar year AI recap
   stats - Show instant Jan 1st group stats & leaderboard
   recap_status - Check bot logging status
   ```

### 3. Add the Bot to Your Telegram Group
1. Open your Telegram group → **Group Info** → **Add Members** → search for your bot's `@username` and add it.
2. *(Optional)* Make the bot an admin if your group restricts regular members/bots.
3. Send `/recap_status` in the group once the backend is running to confirm it is logging messages.

### 4. Connect the Bot to Your Local Backend
You can connect your token in **either** of two ways:

- **Option A — Browser UI (Easiest)**:
  1. Start the backend (`python run.py`) and open `http://127.0.0.1:8000`.
  2. Go to **⚙️ Bot, LLM & Import**.
  3. Paste your `@BotFather` token into **Telegram Bot Token**, click **💾 Save Token**, then click **▶ Start Bot**.
- **Option B — `.env` File (Auto-starts on launch)**:
  1. Copy `.env.example` to `.env`:
     ```bash
     cp .env.example .env
     ```
  2. Paste your token into `TELEGRAM_BOT_TOKEN=...`.
  3. Run `python run.py` — the bot will automatically connect using long polling (no webhooks, port forwarding, or public domain needed!).

---

## 📥 Including Older Messages from January 1st (Backfill)

> **Why is this needed?** Telegram's Bot API does not allow bots to read messages sent *before* the bot joined a group.

To analyze the entire calendar year starting from **January 1st** even if you just added the bot today:
1. Open **Telegram Desktop** (Windows/macOS/Linux).
2. Open your group chat → click the **⋮** menu (top right) → **Export chat history**.
3. Uncheck photos/videos/files if you want a fast, small export, and set **Format** to **`Machine-readable JSON`**.
4. Click **Export** — this creates a `result.json` file.
5. In the Browser UI (`http://127.0.0.1:8000`), go to **⚙️ Bot, LLM & Import** → select `result.json` → click **⬆️ Import JSON**.

All messages are deduplicated and merged with live messages collected by the bot!

---

## 🚀 Local PC Quickstart

### Prerequisites
- **Python 3.10+** (tested on Python 3.12)
- **Ollama** installed from [ollama.com](https://ollama.com) (with NVIDIA drivers for your RTX 4070)

### 1. Pull a Local Model
```bash
ollama pull qwen2.5:14b
```

### 2. Install Python Dependencies
```bash
git clone https://github.com/redamper/telegram-group-year-recap-bot.git
cd telegram-group-year-recap-bot

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Run the Backend & Browser UI
```bash
python run.py
```
Then open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser!

> **Want to test immediately without a bot token?**  
> Click **🚀 Load Demo Group** on the Dashboard to seed a sample year-long group chat and try out the analytics, prompt editor, and local LLM recap generation right away.

---

## 🧠 Customizing System Prompt & Recap Metrics

Open the **🧠 System Prompt & Categories** tab in the browser UI to:
- Edit the full **System Prompt** sent to your local LLM.
- Switch between built-in presets (*Balanced & Funny*, *Savage Roast Mode*, *Wholesome & Nostalgic*, *Corporate Annual Report*).
- Toggle any of the 12 default categories on/off, edit their descriptions, or add your own custom inside-joke categories.
- Preview the exact effective system prompt before generating.

Changes are saved to your local SQLite database (`data/recap.db`) and automatically apply to both Browser UI recaps and `/recap` commands in Telegram.

---

## 💬 In-Group Telegram Commands

| Command | Description |
| :--- | :--- |
| `/recap` | Generates a full AI Year Recap for the current calendar year (Jan 1 – Dec 31) and posts it to the group |
| `/recap 2025` | Generates a recap for a specific calendar year |
| `/stats` | Posts instant deterministic stats, top contributors, and fun award leaders |
| `/recap_status` | Verifies the bot is active and shows how many messages are logged since Jan 1st |

---

## 🧪 Running Tests

```bash
pytest -v
```
