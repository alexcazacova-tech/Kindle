"""Config: profile.yaml (falls back to the example) + env overrides."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = Path(os.environ.get("JARVIS_DATA", ROOT / "data"))


@dataclass
class Limits:
    connects_per_day: int = 15
    dms_per_day: int = 20
    posts_per_day: int = 2
    active_hours: tuple[int, int] = (8, 19)
    min_gap_seconds: int = 90


@dataclass
class Config:
    raw: dict = field(default_factory=dict)
    limits: Limits = field(default_factory=Limits)
    channel_type: str = "manual"
    webhook_url: str = ""
    model: str = "sonnet"
    brain: str = "local"            # local (free, Ollama) | claude (Agent SDK)
    local_host: str = "http://127.0.0.1:11434"
    local_model: str = "qwen3:8b"
    local_ctx: int = 8192
    local_think: bool | None = None
    stt_model: str = "small.en"
    piper_voice: str = "en_US-lessac-medium"
    wake_threshold: float = 0.5
    dash_host: str = "127.0.0.1"
    dash_port: int = 8787
    routines: list[dict] = field(default_factory=list)
    telegram_chat_id: int = 0
    db_path: Path = DATA_DIR / "jarvis.db"

    @property
    def owner(self) -> str:
        return self.raw.get("owner", {}).get("name", "the owner")


def load(path: Path | None = None) -> Config:
    path = path or next(
        (p for p in (CONFIG_DIR / "profile.yaml", CONFIG_DIR / "profile.example.yaml") if p.exists()),
        None,
    )
    raw = yaml.safe_load(path.read_text()) if path else {}
    raw = raw or {}
    lim = raw.get("limits", {})
    limits = Limits(
        connects_per_day=int(lim.get("connects_per_day", 15)),
        dms_per_day=int(lim.get("dms_per_day", 20)),
        posts_per_day=int(lim.get("posts_per_day", 2)),
        active_hours=tuple(lim.get("active_hours", (8, 19))),  # type: ignore[arg-type]
        min_gap_seconds=int(lim.get("min_gap_seconds", 90)),
    )
    ch = raw.get("channel", {})
    loc, vo, dsh = raw.get("local", {}), raw.get("voice", {}), raw.get("dashboard", {})
    return Config(
        raw=raw,
        limits=limits,
        channel_type=ch.get("type", "manual"),
        webhook_url=ch.get("webhook_url", ""),
        model=os.environ.get("JARVIS_MODEL", raw.get("model", "sonnet")),
        routines=raw.get("routines", []),
        telegram_chat_id=int(raw.get("telegram", {}).get("allowed_chat_id", 0) or 0),
        brain=os.environ.get("JARVIS_BRAIN", raw.get("brain", "local")),
        local_host=os.environ.get("OLLAMA_HOST_URL", loc.get("host", "http://127.0.0.1:11434")),
        local_model=os.environ.get("JARVIS_LOCAL_MODEL", loc.get("model", "qwen3:8b")),
        local_ctx=int(loc.get("num_ctx", 8192)),
        local_think=loc.get("think"),
        stt_model=vo.get("stt_model", "small.en"),
        piper_voice=vo.get("piper_voice", "en_US-lessac-medium"),
        wake_threshold=float(vo.get("wake_threshold", 0.5)),
        dash_host=dsh.get("host", "127.0.0.1"),
        dash_port=int(dsh.get("port", 8787)),
    )
