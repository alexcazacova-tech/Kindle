"""Telegram front end (stdlib only). Set TELEGRAM_BOT_TOKEN and telegram.allowed_chat_id; all other chats are ignored.
Commands: /report /queue /approve 1 2 3 /approve_all /reject 4 /sent 5 /halt /resume. Plain text goes to Jarvis."""
from __future__ import annotations

import asyncio
import json
import os
import urllib.parse
import urllib.request

from .. import services as sv
from ..report import daily_report, render


class Telegram:
    def __init__(self, cfg, token: str | None = None):
        self.cfg = cfg
        self.token = token or os.environ["TELEGRAM_BOT_TOKEN"]
        self.chat = cfg.telegram_chat_id
        if not self.chat:
            raise SystemExit("set telegram.allowed_chat_id in config/profile.yaml")

    def _call(self, method: str, **params):
        data = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(f"https://api.telegram.org/bot{self.token}/{method}", data, timeout=70) as r:
            return json.load(r)

    def send(self, text: str) -> None:
        for i in range(0, len(text), 3800):
            self._call("sendMessage", chat_id=self.chat, text=text[i:i + 3800])

    def command(self, con, text: str) -> str | None:
        """Human-only commands. Returns reply text, or None if not a command."""
        if not text.startswith("/"):
            return None
        cmd, *args = text.split()
        ids = [int(a) for a in args if a.isdigit()]
        if cmd == "/report":
            return render(daily_report(con, self.cfg))
        if cmd == "/queue":
            q = sv.pending_approvals(con)
            return "\n\n".join(f"#{o['id']} [{o['kind']}] {o['name']} ({o['company']})\n{o['body']}" for o in q) or "Nothing waiting."
        if cmd == "/approve":
            return f"approved {sv.approve_outreach(con, ids)}"
        if cmd == "/approve_all":
            return f"approved {sv.approve_outreach(con, [o['id'] for o in sv.pending_approvals(con)])}"
        if cmd == "/reject":
            return f"rejected {sv.reject_outreach(con, ids)}"
        if cmd == "/sent":
            return f"marked sent {[i for i in ids if sv.mark_sent(con, i, 'manual')]}"
        if cmd == "/halt":
            sv.set_halt(con, True)
            return "Kill switch ON."
        if cmd == "/resume":
            sv.set_halt(con, False)
            return "Kill switch OFF."
        return "Unknown command."

    async def serve(self, con, jarvis) -> None:
        offset = 0
        loop = asyncio.get_running_loop()
        while True:
            try:
                res = await loop.run_in_executor(None, lambda: self._call("getUpdates", offset=offset, timeout=50))
            except Exception:  # noqa: BLE001
                await asyncio.sleep(5)
                continue
            for u in res.get("result", []):
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                if msg.get("chat", {}).get("id") != self.chat or "text" not in msg:
                    continue  # ignore strangers
                reply = self.command(con, msg["text"])
                if reply is None:
                    reply = await jarvis.ask(msg["text"])
                self.send(reply or "(no reply)")
