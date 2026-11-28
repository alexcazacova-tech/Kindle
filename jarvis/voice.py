"""Voice hook. TTS via ElevenLabs REST if ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID are set; otherwise silent.
Full duplex wake-word voice (Pipecat/ElevenLabs Agents) plugs in here later: the brain only needs text in/out."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.request


def speak(text: str) -> bool:
    key, voice = os.environ.get("ELEVENLABS_API_KEY"), os.environ.get("ELEVENLABS_VOICE_ID")
    if not (key and voice):
        return False
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        data=json.dumps({"text": text[:1500], "model_id": "eleven_turbo_v2_5"}).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r, tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(r.read())
        for player in (["afplay"], ["mpv", "--no-video", "--really-quiet"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
            try:
                subprocess.run([*player, f.name], check=True)
                return True
            except (FileNotFoundError, subprocess.CalledProcessError):
                continue
    except Exception:  # noqa: BLE001
        pass
    return False
