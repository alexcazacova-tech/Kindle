from __future__ import annotations

import re

import yaml

from . import services as sv
from .config import ROOT, Config

# "did you reach out today / report / status": answered from the ledger, not by a model
QUICK_REPORT = re.compile(r"(did you|have you).{0,30}(reach|send|sent|outreach|dm).{0,30}today|^\s*(daily )?(report|status)\s*\??\s*$", re.I)


def system_prompt(con, cfg: Config) -> str:
    soul = (ROOT / "SOUL.md").read_text() if (ROOT / "SOUL.md").exists() else ""
    mem = sv.recall(con, "", 30)
    mem_txt = "\n".join(f"- [{m['kind']}] {m['content']}" for m in mem) or "(none yet)"
    return (f"{soul}\n\n## Owner profile\n{yaml.safe_dump(cfg.raw.get('owner', {}))}"
            f"\n## Offer / ICP\n{yaml.safe_dump(cfg.raw.get('offer', {}))}"
            f"\n## Approved memory\n{mem_txt}\n"
            f"\n## Today's hard limits\n{yaml.safe_dump(cfg.raw.get('limits', {}))}")
