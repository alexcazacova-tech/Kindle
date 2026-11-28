"""Claude Agent SDK wrapper over the shared tool registry."""
from __future__ import annotations

import json

from . import activity, services as sv
from .config import Config
from .toolspec import build_specs

SERVER = "jarvis"


def _wrap(spec):
    from claude_agent_sdk import tool
    async def run(args):
        activity.emit("tool", f"{spec.name} {json.dumps(args, ensure_ascii=False)[:100]}")
        try:
            data = spec.fn(args)
            return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}]}
        except (sv.Halted, sv.Refused) as e:
            return {"content": [{"type": "text", "text": f"REFUSED: {e}"}], "is_error": True}
        except Exception as e:  # noqa: BLE001
            return {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "is_error": True}
    return tool(spec.name, spec.desc, spec.schema())(run)


def build_server(con, cfg: Config, actor: str = "agent"):
    from claude_agent_sdk import create_sdk_mcp_server
    tools = [_wrap(s) for s in build_specs(con, cfg, actor)]
    return create_sdk_mcp_server(SERVER, "1.0.0", tools), [f"mcp__{SERVER}__{t.name}" for t in tools]
