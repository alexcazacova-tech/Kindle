"""Daemon: runs routines at local HH:MM, dispatches approved outreach, and pings you on Telegram if configured."""
from __future__ import annotations

import asyncio
from datetime import datetime

from . import services as sv
from .brain import make_brain
from .channels import make
from .report import daily_report, render


async def run(con, cfg, notify=lambda text: None, tick: int = 30) -> None:
    channel = make(cfg)
    fired: set[tuple[str, str]] = set()
    async with make_brain(con, cfg) as j:
        while True:
            now = datetime.now()
            hhmm, day = now.strftime("%H:%M"), now.strftime("%Y-%m-%d")
            for r in cfg.routines:
                key = (day, r["name"])
                if r["at"] == hhmm and key not in fired and not sv.is_halted(con):
                    fired.add(key)
                    try:
                        reply = await j.ask(r["prompt"])
                    except Exception as e:  # noqa: BLE001
                        sv.log(con, "scheduler", "routine_failed", "", None, f"{r['name']}: {e}", ok=False)
                        reply = f"routine {r['name']} failed: {e}"
                    notify(f"[{r['name']}] {reply}")
            res = sv.dispatch_due(con, cfg, channel)
            if res.get("sent") or res.get("failed"):
                notify(f"dispatch: {res}")
            await asyncio.sleep(tick)
