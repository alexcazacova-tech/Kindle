"""Free, fully local brain: Ollama tool-calling loop with the same tools, same agents (via `delegate`), same guards.
Smaller local models fabricate more, so the report path is deterministic (see QUICK)."""
from __future__ import annotations

import asyncio
import json
import re
import urllib.request

from . import activity, services as sv
from .agents import SPECS
from .brain_common import QUICK_REPORT, system_prompt
from .config import Config
from .report import daily_report, render
from .toolspec import build_specs

MAX_STEPS = 14


class OllamaError(RuntimeError):
    pass


def chat(cfg: Config, messages: list[dict], tools: list[dict]) -> dict:
    body = {"model": cfg.local_model, "messages": messages, "stream": False, "tools": tools,
            "options": {"num_ctx": cfg.local_ctx, "temperature": 0.4}}
    if cfg.local_think is not None:
        body["think"] = cfg.local_think
    req = urllib.request.Request(cfg.local_host.rstrip("/") + "/api/chat", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)
    except Exception as e:  # noqa: BLE001
        raise OllamaError(f"Ollama at {cfg.local_host} failed ({e}). Is it running? `ollama serve` and "
                          f"`ollama pull {cfg.local_model}`") from e


class LocalJarvis:
    def __init__(self, con, cfg: Config):
        self.con, self.cfg = con, cfg
        self.specs = {s.name: s for s in build_specs(con, cfg)}
        self.history: list[dict] = []
        self.sys = system_prompt(con, cfg)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    # --- tool plumbing ---
    def _tool_defs(self, names: list[str], delegate: bool) -> list[dict]:
        defs = [{"type": "function", "function": {"name": n, "description": self.specs[n].desc,
                                                   "parameters": self.specs[n].schema()}} for n in names if n in self.specs]
        if delegate:
            defs.append({"type": "function", "function": {
                "name": "delegate",
                "description": "Hand a task to a specialist. Agents: " + "; ".join(f"{k} ({v['description']})" for k, v in SPECS.items()),
                "parameters": {"type": "object", "properties": {"agent": {"type": "string", "enum": list(SPECS)},
                                                                 "task": {"type": "string"}}, "required": ["agent", "task"]}}})
        return defs

    def _exec(self, name: str, args: dict, allowed: set[str], depth: int) -> str:
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:  # noqa: BLE001
                args = {}
        if name == "delegate" and depth == 0:
            agent = SPECS.get(args.get("agent", ""))
            if not agent:
                return f"unknown agent; choose from {list(SPECS)}"
            activity.set_status("working", args["agent"])
            activity.emit("delegate", args.get("task", "")[:120], args["agent"])
            out = self._loop(f"{self.sys}\n\n## You are the {args['agent']} specialist\n{agent['prompt']}",
                             [{"role": "user", "content": args["task"]}], agent["tools"], False, depth + 1)
            activity.emit("done", out[:120], args["agent"])
            activity.set_status("working", "jarvis")
            return out
        if name not in allowed or name not in self.specs:
            return f"tool {name} not available to you"
        activity.emit("tool", f"{name} {json.dumps(args, ensure_ascii=False)[:100]}")
        try:
            return json.dumps(self.specs[name].fn(args), ensure_ascii=False, default=str)[:6000]
        except (sv.Halted, sv.Refused) as e:
            return f"REFUSED: {e}"
        except Exception as e:  # noqa: BLE001
            return f"{type(e).__name__}: {e}"

    def _loop(self, system: str, messages: list[dict], tool_names: list[str], delegate: bool, depth: int) -> str:
        tools = self._tool_defs(tool_names, delegate)
        allowed = set(tool_names)
        for _ in range(MAX_STEPS):
            msg = chat(self.cfg, [{"role": "system", "content": system}] + messages, tools)["message"]
            messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
            calls = msg.get("tool_calls") or []
            if not calls:
                return re.sub(r"<think>.*?</think>", "", msg.get("content", ""), flags=re.S).strip()
            for c in calls:
                f = c["function"]
                messages.append({"role": "tool", "tool_name": f["name"],
                                 "content": self._exec(f["name"], f.get("arguments", {}), allowed, depth)})
        return "(stopped: too many steps)"

    def _ask_sync(self, prompt: str) -> str:
        if QUICK_REPORT.search(prompt):                       # deterministic: never trust a small model for this
            return render(daily_report(self.con, self.cfg))
        self.history.append({"role": "user", "content": prompt})
        self.history[:] = self.history[-24:]
        activity.set_status("thinking", "jarvis")
        try:
            out = self._loop(self.sys, self.history, list(self.specs), True, 0)
        finally:
            activity.set_status("idle")
        return out

    async def ask(self, prompt: str) -> str:
        if sv.is_halted(self.con):
            return "Kill switch is ON. Run `jarvis resume` to wake me."
        try:
            out = await asyncio.get_running_loop().run_in_executor(None, self._ask_sync, prompt)
        except OllamaError as e:
            return str(e)
        sv.log(self.con, "jarvis", "ask", "", None, prompt[:200])
        return out
