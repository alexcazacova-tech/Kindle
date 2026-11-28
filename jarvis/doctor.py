"""`jarvis doctor`: checks every free local component and prints the exact fix. Claude Code can drive setup from this."""
from __future__ import annotations

import importlib.util
import json
import shutil
import urllib.request

from . import speech
from .config import CONFIG_DIR, Config


def _mod(n: str) -> bool:
    return importlib.util.find_spec(n) is not None


def run(cfg: Config) -> int:
    rows: list[tuple[str, bool, str]] = []
    prof = (CONFIG_DIR / "profile.yaml").exists()
    rows.append(("config/profile.yaml", prof, "cp config/profile.example.yaml config/profile.yaml and fill it in"))
    try:
        with urllib.request.urlopen(cfg.local_host.rstrip("/") + "/api/tags", timeout=3) as r:
            tags = [m["name"] for m in json.load(r).get("models", [])]
        rows.append(("ollama running", True, ""))
        have = any(t == cfg.local_model or t.split(":")[0] == cfg.local_model for t in tags)
        rows.append((f"model {cfg.local_model}", have, f"ollama pull {cfg.local_model}"))
    except Exception:  # noqa: BLE001
        rows.append(("ollama running", False, "install https://ollama.com then `ollama serve`"))
        rows.append((f"model {cfg.local_model}", False, f"ollama pull {cfg.local_model}"))
    rows.append(("faster-whisper (speech to text)", _mod("faster_whisper"), 'pip install -e ".[voice]"'))
    rows.append(("piper-tts (text to speech)", _mod("piper"), 'pip install -e ".[voice]"'))
    rows.append((f"piper voice {cfg.piper_voice}", speech.voice_path(cfg).exists(), "jarvis setup-voice"))
    rows.append(("openwakeword (hey jarvis)", _mod("openwakeword"), 'pip install -e ".[voice]"'))
    rows.append(("sounddevice (mic/speaker)", _mod("sounddevice"), 'pip install -e ".[voice]" (Linux: apt install libportaudio2)'))
    rows.append(("ffmpeg (optional, browser mic)", bool(shutil.which("ffmpeg")), "install ffmpeg (faster-whisper bundles PyAV, usually fine)"))
    rows.append(("SearXNG (optional, private search)", bool(__import__("os").environ.get("SEARXNG_URL")),
                 "docker compose -f docker/searxng.yml up -d ; export SEARXNG_URL=http://127.0.0.1:8080 (else DuckDuckGo is used)"))
    bad = 0
    for name, ok, fix in rows:
        print(f"[{'OK' if ok else '..'}] {name}" + ("" if ok else f"   -> {fix}"))
        bad += not ok
    print(f"\nbrain={cfg.brain}  channel={cfg.channel_type}")
    return 0
