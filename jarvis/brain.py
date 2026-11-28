"""Brain factory. `brain: local` (free, Ollama) or `brain: claude` (Agent SDK, needs Claude auth)."""
from __future__ import annotations

from . import activity, services as sv
from .agents import roster
from .brain_common import system_prompt
from .config import Config
from .tools import SERVER, build_server

DELEGATE = ["Agent", "Task"]  # name differs across CLI versions
BLOCKED = ["Bash", "Write", "Edit", "NotebookEdit", "WebSearch", "WebFetch"]  # only our guarded tools


def build_options(con, cfg: Config):
    from claude_agent_sdk import ClaudeAgentOptions
    server, jtools = build_server(con, cfg)
    return ClaudeAgentOptions(
        system_prompt=system_prompt(con, cfg), model=cfg.model, mcp_servers={SERVER: server},
        allowed_tools=jtools + DELEGATE, disallowed_tools=BLOCKED, agents=roster(jtools, cfg.model),
        setting_sources=[], max_turns=40)


class Jarvis:
    """Claude brain. async with Jarvis(con, cfg) as j: await j.ask('...')"""

    def __init__(self, con, cfg: Config):
        self.con, self.cfg, self._c = con, cfg, None

    async def __aenter__(self):
        from claude_agent_sdk import ClaudeSDKClient
        self._c = ClaudeSDKClient(build_options(self.con, self.cfg))
        await self._c.connect()
        return self

    async def __aexit__(self, *exc):
        if self._c:
            await self._c.disconnect()

    async def ask(self, prompt: str) -> str:
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock
        if sv.is_halted(self.con):
            return "Kill switch is ON. Run `jarvis resume` to wake me."
        activity.set_status("thinking", "jarvis")
        await self._c.query(prompt)
        out: list[str] = []
        try:
            async for m in self._c.receive_response():
                if isinstance(m, AssistantMessage):
                    for b in m.content:
                        if isinstance(b, TextBlock):
                            out.append(b.text)
                        elif isinstance(b, ToolUseBlock) and b.name in DELEGATE:
                            activity.emit("delegate", str(b.input.get("description", ""))[:120],
                                          str(b.input.get("subagent_type", "")))
                elif isinstance(m, ResultMessage) and getattr(m, "is_error", False):
                    out.append(f"[error: {getattr(m, 'result', '') or 'run failed'}]")
        finally:
            activity.set_status("idle")
        sv.log(self.con, "jarvis", "ask", "", None, prompt[:200])
        return "\n".join(out).strip()


def make_brain(con, cfg: Config):
    if cfg.brain == "claude":
        return Jarvis(con, cfg)
    from .local_brain import LocalJarvis
    return LocalJarvis(con, cfg)
