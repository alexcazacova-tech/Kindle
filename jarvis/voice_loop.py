"""Hands-free voice: say "hey jarvis" -> speak -> it answers aloud. Interrupt it by saying "hey jarvis" again.
Stack (all local/free): openWakeWord + faster-whisper + Piper + your brain. Needs a microphone, so run on your PC."""
from __future__ import annotations

import asyncio
import queue
import threading
import time

from . import activity, speech
from .config import Config

SR = 16000
FRAME = 1280            # 80 ms, what openWakeWord expects
SILENCE_S = 1.0
MAX_UTTER_S = 20
ENERGY = 450            # int16 RMS threshold; raise if your room is noisy


def _rms(frame) -> float:
    import numpy as np
    return float(np.sqrt(np.mean(frame.astype("float32") ** 2)))


async def run(con, cfg: Config, brain) -> None:
    import numpy as np
    import sounddevice as sd
    from openwakeword.model import Model

    wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    q: "queue.Queue" = queue.Queue()
    speaking = threading.Event()
    barge = threading.Event()

    def cb(indata, frames, t, status):  # noqa: ANN001
        q.put(indata[:, 0].copy())

    def heard_wake(frame) -> bool:
        scores = wake.predict(frame)
        return any(v >= cfg.wake_threshold for k, v in scores.items() if "jarvis" in k)

    def listen_utterance() -> "np.ndarray":
        buf, quiet, t0, started = [], 0.0, time.time(), False
        while time.time() - t0 < MAX_UTTER_S:
            f = q.get()
            buf.append(f)
            loud = _rms(f) > ENERGY
            started = started or loud
            quiet = 0.0 if loud else quiet + FRAME / SR
            if started and quiet >= SILENCE_S:
                break
            if not started and time.time() - t0 > 6:
                break
        return np.concatenate(buf) if buf else np.zeros(0, dtype="int16")

    def speak(text: str) -> None:
        wav = speech.synthesize_wav(cfg, text)
        if not wav:
            print(f"jarvis> {text}")
            return
        speaking.set()
        barge.clear()
        try:
            speech.play_wav(wav, stop=barge.is_set)
        finally:
            speaking.clear()

    loop = asyncio.get_running_loop()
    print('Listening for "hey jarvis" ... (Ctrl-C to stop)')
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=FRAME, callback=cb):
        while True:
            frame = await loop.run_in_executor(None, q.get)
            if not heard_wake(frame):
                continue
            if speaking.is_set():          # barge-in
                barge.set()
                continue
            wake.reset() if hasattr(wake, "reset") else None
            activity.set_status("listening", "jarvis")
            audio = await loop.run_in_executor(None, listen_utterance)
            if audio.size < SR // 2:
                activity.set_status("idle")
                continue
            import tempfile
            import wave
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                with wave.open(f, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(audio.tobytes())
            text = await loop.run_in_executor(None, speech.transcribe_file, cfg, f.name)
            if not text:
                activity.set_status("idle")
                continue
            print(f"you> {text}")
            reply = await brain.ask(text)
            print(f"jarvis> {reply}")
            def say_then_idle(t=reply):
                activity.set_status("speaking", "jarvis")
                speak(t)
                activity.set_status("idle")
            loop.run_in_executor(None, say_then_idle)   # don't await: keep reading frames so barge-in works
