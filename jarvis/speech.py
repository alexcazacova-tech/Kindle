"""Local speech: faster-whisper (STT) + Piper (TTS). Everything optional; each function degrades cleanly."""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .config import DATA_DIR, Config

VOICES = DATA_DIR / "voices"
_whisper = None


def stt_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def transcribe_file(cfg: Config, path: str) -> str:
    global _whisper
    from faster_whisper import WhisperModel
    if _whisper is None:
        _whisper = WhisperModel(cfg.stt_model, device="auto", compute_type="int8",
                                download_root=str(DATA_DIR / "whisper"))
    segs, _ = _whisper.transcribe(path, language="en" if cfg.stt_model.endswith(".en") else None,
                                  vad_filter=True, beam_size=1)
    return " ".join(s.text.strip() for s in segs).strip()


def transcribe_bytes(cfg: Config, data: bytes, suffix: str = ".webm") -> str:
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
    try:
        return transcribe_file(cfg, f.name)
    finally:
        os.unlink(f.name)


def voice_path(cfg: Config) -> Path:
    return VOICES / f"{cfg.piper_voice}.onnx"


def tts_available(cfg: Config) -> bool:
    try:
        import piper  # noqa: F401
    except ImportError:
        return False
    return voice_path(cfg).exists()


def download_voice(cfg: Config) -> bool:
    VOICES.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, "-m", "piper.download_voices", cfg.piper_voice, "--download-dir", str(VOICES)],
                       capture_output=True, text=True)
    return r.returncode == 0 and voice_path(cfg).exists()


def synthesize_wav(cfg: Config, text: str) -> bytes | None:
    """Return WAV bytes via the Piper CLI (stable interface across piper versions)."""
    if not tts_available(cfg):
        return None
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        out = f.name
    try:
        r = subprocess.run([sys.executable, "-m", "piper", "-m", str(voice_path(cfg)), "-f", out],
                           input=text[:1500], capture_output=True, text=True, timeout=120)
        return Path(out).read_bytes() if r.returncode == 0 and Path(out).stat().st_size > 44 else None
    finally:
        if os.path.exists(out):
            os.unlink(out)


def play_wav(data: bytes, stop=lambda: False) -> None:
    """Play WAV with sounddevice in small chunks so `stop()` can barge in."""
    import numpy as np
    import sounddevice as sd
    with wave.open(io.BytesIO(data)) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch)
    with sd.OutputStream(samplerate=sr, channels=ch, dtype="int16") as s:
        step = sr // 10
        for i in range(0, len(pcm), step):
            if stop():
                break
            s.write(pcm[i:i + step])
