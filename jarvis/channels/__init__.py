"""Outbound channels. `manual` never sends (you do, then `jarvis sent <id>`); `webhook` hands approved
items to a sender you control (n8n/Zapier/your own tool). No LinkedIn scraping or session-cookie hacks."""
from __future__ import annotations

import json
import urllib.request

from ..config import Config


class ManualChannel:
    name = "manual"
    autosend = False

    def send(self, item: dict) -> tuple[bool, str]:  # never called
        return False, "manual channel"


class WebhookChannel:
    name = "webhook"
    autosend = True

    def __init__(self, url: str):
        self.url = url

    def send(self, item: dict) -> tuple[bool, str]:
        req = urllib.request.Request(self.url, data=json.dumps(item).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return (200 <= r.status < 300), f"http {r.status}"
        except Exception as e:  # noqa: BLE001
            return False, str(e)


def make(cfg: Config):
    if cfg.channel_type == "webhook":
        if not cfg.webhook_url:
            raise ValueError("channel.type=webhook needs channel.webhook_url")
        return WebhookChannel(cfg.webhook_url)
    return ManualChannel()
