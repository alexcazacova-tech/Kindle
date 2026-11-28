"""MCP tools exposed to agents (in-process). Note what is ABSENT on purpose: approve, send, mark_posted,
resume. Those are human-only. Agents propose; you dispose."""
from __future__ import annotations

import json

from claude_agent_sdk import create_sdk_mcp_server, tool

from . import services as sv
from .config import Config
from .report import daily_report, render

SERVER = "jarvis"


def _ok(data) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}]}


def _err(msg: str) -> dict:
    return {"content": [{"type": "text", "text": f"REFUSED: {msg}"}], "is_error": True}


def build_server(con, cfg: Config, actor: str = "agent"):
    def guarded(fn):
        async def run(args):
            try:
                return _ok(fn(args))
            except (sv.Halted, sv.Refused) as e:
                return _err(str(e))
            except Exception as e:  # noqa: BLE001
                return _err(f"{type(e).__name__}: {e}")
        return run

    T = []

    def reg(name, desc, schema):
        def deco(fn):
            T.append(tool(name, desc, schema)(guarded(fn)))
            return fn
        return deco

    @reg("add_lead", "Add a prospect to the CRM (dedupes on profile_url).",
         {"name": str, "profile_url": str, "headline": str, "company": str, "source": str, "score": int, "notes": str})
    def _(a):
        return sv.add_lead(con, a["name"], a.get("profile_url", ""), a.get("headline", ""), a.get("company", ""),
                           a.get("source", ""), int(a.get("score", 0)), a.get("notes", ""), actor)

    @reg("update_lead", "Update a lead's status (new|researched|replied|booked|won|lost|dnc), score or notes. "
                        "You cannot set approved/sent.", {"lead_id": int, "status": str, "score": int, "notes": str})
    def _(a):
        return sv.update_lead(con, int(a["lead_id"]), a.get("status"), a.get("notes"), a.get("score"), actor)

    @reg("list_leads", "List leads, optionally by status.", {"status": str, "limit": int})
    def _(a):
        return sv.list_leads(con, a.get("status") or None, int(a.get("limit", 25)))

    @reg("draft_outreach", "Queue an outreach draft (kind: connect|dm|followup) for HUMAN approval. Does not send. "
                           "Connect notes max 300 chars.", {"lead_id": int, "kind": str, "body": str})
    def _(a):
        return sv.draft_outreach(con, int(a["lead_id"]), a["kind"], a["body"], actor)

    @reg("pending_approvals", "List outreach drafts waiting for the owner.", {})
    def _(a):
        return sv.pending_approvals(con)

    @reg("log_reply", "Record a reply received from a lead (owner pastes it, or a channel feeds it).",
         {"lead_id": int, "body": str, "sentiment": str})
    def _(a):
        return sv.log_reply(con, int(a["lead_id"]), a["body"], a.get("sentiment", ""), actor)

    @reg("save_post", "Save a LinkedIn post idea or draft (status idea|draft). Owner approves and publishes.",
         {"topic": str, "hook": str, "body": str, "status": str})
    def _(a):
        return sv.save_post(con, a.get("topic", ""), a.get("hook", ""), a.get("body", ""), a.get("status", "draft"), actor)

    @reg("list_posts", "List posts by status (idea|draft|approved|posted).", {"status": str, "limit": int})
    def _(a):
        return sv.list_posts(con, a.get("status") or None, int(a.get("limit", 20)))

    @reg("top_posts", "Best-performing published posts (learn hooks from these).", {"limit": int})
    def _(a):
        return sv.top_posts(con, int(a.get("limit", 5)))

    @reg("remember", "Propose a durable lesson/fact. It only becomes memory after the owner approves it.",
         {"content": str, "kind": str})
    def _(a):
        return sv.remember(con, a["content"], a.get("kind", "fact"), actor)

    @reg("recall", "Search approved memory.", {"query": str})
    def _(a):
        return sv.recall(con, a.get("query", ""))

    @reg("get_report", "Ground-truth activity report from the ledger. ALWAYS use this to answer 'what did you do today' "
                       "and quote it; never answer from your own recollection.", {})
    def _(a):
        r = daily_report(con, cfg)
        return {"report": render(r), "data": r}

    return create_sdk_mcp_server(SERVER, "1.0.0", T), [f"mcp__{SERVER}__{t.name}" for t in T]
