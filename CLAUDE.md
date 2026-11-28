# Instructions for Claude Code: set up Jarvis OS for the owner

You are setting this project up on the owner's own computer. Goal: a free, fully local Jarvis (Ollama brain, local voice,
dashboard) that runs LinkedIn outreach and content for their personal brand, with the owner approving every outbound action.

## Do this, in order
1. Detect OS. Run `scripts/setup.sh` (mac/Linux) or `scripts/setup.ps1` (Windows). Fix errors; do not skip steps.
2. Run `jarvis doctor`. Resolve every `[..]` line it prints (install Ollama, pull the model, voice model, etc).
   Pick the model by hardware: <=8 GB VRAM/16 GB RAM -> qwen3:8b; 16 GB VRAM -> qwen3:14b; 24 GB+ -> qwen3:32b. Update `local.model` in config/profile.yaml.
3. Interview the owner (short, one question at a time) and fill `config/profile.yaml` (owner, offer, ICP, proof, limits) and the
   "Voice guide" in `SOUL.md`. Ask them to paste 5-10 of their best LinkedIn posts and 3 DMs that worked; save them under `data/voice/`.
4. Ask which accounts/keys they want. NONE are required. Optional only:
   - Telegram phone control: create a bot via @BotFather, put token in env `TELEGRAM_BOT_TOKEN`, set `telegram.allowed_chat_id`.
   - Private search: `docker compose -f docker/searxng.yml up -d` then `SEARXNG_URL=http://127.0.0.1:8080`.
   - Sending tool: only if they accept ToS risk, set `channel.type: webhook` to their own n8n/sender. Default is `manual`.
   - `brain: claude` only if they want the paid Claude brain; otherwise stay `local`.
   Never ask the owner to paste secrets into chat; have them put them in `.env`/env vars yourself-run commands can read.
5. Start it: `jarvis serve` (HUD in the browser, push-to-talk mic). For hands-free: `jarvis voice` (say "hey jarvis").
   Run `pytest -q` and confirm green.
6. Make it start on login (launchd / systemd --user / Task Scheduler) running `jarvis serve --no-open` so routines run daily.
7. Walk the owner through one full loop: `jarvis ask "find 5 leads"` -> approve in HUD -> send manually -> `jarvis sent <id>` -> `jarvis report`.

## Rules you must not break
- Do not give agents approve/send/publish/resume tools. Humans approve; `services.py` enforces caps, hours, DNC.
- Do not remove or raise the daily caps without the owner saying so. Defaults: 15 connects, 20 DMs per day.
- Do not add LinkedIn scraping, cookie/session automation, or browser bots. Offer the `webhook` channel instead and state the ToS risk.
- Reports must come from the ledger (`report.py`), never from model text.
- Never expose the dashboard beyond 127.0.0.1 unless asked; the token in `data/token` is required.

## Map
`jarvis/services.py` rules+DB logic - `toolspec.py` tools shared by both brains - `agents.py` 8 specialists -
`local_brain.py` Ollama loop (free) - `brain.py` Claude SDK brain + factory - `server.py` + `static/dashboard.html` HUD -
`speech.py`/`voice_loop.py` local voice - `scheduler.py` routines - `doctor.py` health check.
