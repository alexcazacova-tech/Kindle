"""The orchestrator: one persistent Claude session + specialist subagents + guarded tools."""
from __future__ import annotations

import yaml
from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, TextBlock)

from . import services as sv
from .agents import roster
from .config import ROOT, Config
from .tools import build_server, SERVER

WEB = ["WebSearch", "WebFetch"]
DELEGATE = ["Agent", "Task"]  # tool name differs across CLI versions
BLOCKED = ["Bash", "Write", "Edit", "NotebookEdit"]  # no shell or file writes: Jarvis acts only via its tools


def system_prompt(con, cfg: Config) -> str:
    soul = (ROOT / "SOUL.md").read_text() if (ROOT / "SOUL.md").exists() else ""
    mem = sv.recall(con, "", 30)
    mem_txt = "\n".join(f"- [{m['kind']}] {m['content']}" for m in mem) or "(none yet)"
    return (f"{soul}\n\n## Owner profile\n{yaml.safe_dump(cfg.raw.get('owner', {}))}"
            f"\n## Offer / ICP\n{yaml.safe_dump(cfg.raw.get('offer', {}))}"
            f"\n## Approved memory\n{mem_txt}\n"
            f"\n## Today's hard limits\n{yaml.safe_dump(cfg.raw.get('limits', {}))}")


def build_options(con, cfg: Config) -> ClaudeAgentOptions:
    server, jtools = build_server(con, cfg)
    return ClaudeAgentOptions(
        system_prompt=system_prompt(con, cfg),
        model=cfg.model,
        mcp_servers={SERVER: server},
        allowed_tools=jtools + WEB + DELEGATE,
        disallowed_tools=BLOCKED,
        agents=roster(jtools, cfg.model),
        setting_sources=[],
        max_turns=40,
    )


class Jarvis:
    """async with Jarvis(con, cfg) as j: print(await j.ask('did you reach out today?'))"""

    def __init__(self, con, cfg: Config):
        self.con, self.cfg = con, cfg
        self._c: ClaudeSDKClient | None = None

    async def __aenter__(self) -> "Jarvis":
        self._c = ClaudeSDKClient(build_options(self.con, self.cfg))
        await self._c.connect()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._c:
            await self._c.disconnect()

    async def ask(self, prompt: str) -> str:
        if sv.is_halted(self.con):
            return "Kill switch is ON. Run `jarvis resume` to wake me."
        assert self._c
        await self._c.query(prompt)
        out: list[str] = []
        async for m in self._c.receive_response():
            if isinstance(m, AssistantMessage):
                out += [b.text for b in m.content if isinstance(b, TextBlock)]
            elif isinstance(m, ResultMessage) and getattr(m, "is_error", False):
                out.append(f"[error: {getattr(m, 'result', '') or 'run failed'}]")
        sv.log(self.con, "jarvis", "ask", "", None, prompt[:200])
        return "\n".join(out).strip()
