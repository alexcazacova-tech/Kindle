"""In-memory activity bus the dashboard HUD reads (which agent/tool is working right now)."""
from __future__ import annotations

import threading
import time
from collections import deque

_lock = threading.Lock()
_events: deque = deque(maxlen=60)
_state = {"status": "idle", "agent": "", "since": time.time()}


def emit(kind: str, text: str, agent: str = "") -> None:
    with _lock:
        _events.appendleft({"t": time.strftime("%H:%M:%S"), "kind": kind, "text": text[:200], "agent": agent})


def set_status(status: str, agent: str = "") -> None:
    with _lock:
        _state.update(status=status, agent=agent, since=time.time())


def snapshot() -> dict:
    with _lock:
        return {**_state, "events": list(_events)[:30]}
