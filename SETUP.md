# Setup (10 minutes)
1. Unzip, open a terminal in the folder, and start Claude Code: `claude`
2. Tell it: **"Read CLAUDE.md and set Jarvis up for me."** It installs everything, checks `jarvis doctor`, interviews you, fills the config.
3. Or do it yourself: `scripts/setup.sh` (mac/Linux) / `scripts/setup.ps1` (Windows), edit `config/profile.yaml` + `SOUL.md`, `jarvis serve`.

Everything is free and local: Ollama (brain), faster-whisper (ears), Piper (voice), openWakeWord ("hey jarvis"), SQLite, optional SearXNG.
Needs: Python 3.11+, Ollama, ~8 GB RAM minimum (16 GB+ recommended), a mic for voice.

Daily use: `jarvis serve` -> HUD. Ask "did you reach out today?" (answered from the ledger). Approve drafts, send them (manual) and click "I sent it".
