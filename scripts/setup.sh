#!/usr/bin/env bash
# Jarvis OS local setup (macOS / Linux). Safe to re-run.
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
$PY -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -e ".[voice,dev]"
[ -f config/profile.yaml ] || cp config/profile.example.yaml config/profile.yaml
if command -v ollama >/dev/null; then
  M=$(grep -E '^\s+model:' config/profile.yaml | head -1 | sed -E 's/.*"([^"]+)".*/\1/'); M=${M:-qwen3:8b}
  ollama pull "$M" || echo "!! start Ollama (ollama serve) then: ollama pull $M"
else
  echo "!! Ollama not found. Install from https://ollama.com (mac: brew install ollama; linux: curl -fsSL https://ollama.com/install.sh | sh), then: ollama pull qwen3:8b"
fi
jarvis setup-voice || true
jarvis doctor
echo; echo "Next: edit config/profile.yaml and SOUL.md, then:  source .venv/bin/activate && jarvis serve"
