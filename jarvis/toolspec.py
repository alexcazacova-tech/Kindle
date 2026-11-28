"""One tool registry, two brains (Claude SDK + local Ollama). Note what is ABSENT on purpose: approve, send,
mark_posted, resume. Those are human-only. Agents propose; you dispose."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from . import services as sv, web
from .config import Config
from .report import daily_report, render


@dataclass
class Spec:
    name: str
    desc: str
    props: dict[str, str]          # field -> "string" | "integer"
    required: list[str]
    fn: Callable[[dict], object]

    def schema(self) -> dict:
        return {"type": "object", "properties": {k: {"type": t} for k, t in self.props.items()},
                "required": self.required}


def build_specs(con, cfg: Config, actor: str = "agent") -> list[Spec]:
    S: list[Spec] = []

    def reg(name, desc, props, required=()):
        def deco(fn):
            S.append(Spec(name, desc, props, list(required), fn))
            return fn
        return deco

    @reg("add_lead", "Add a prospect to the CRM (dedupes on profile_url).",
         {"name": "string", "profile_url": "string", "headline": "string", "company": "string", "source": "string",
          "score": "integer", "notes": "string"}, ["name"])
    def _(a):
        return sv.add_lead(con, a["name"], a.get("profile_url", ""), a.get("headline", ""), a.get("company", ""),
                           a.get("source", ""), int(a.get("score", 0) or 0), a.get("notes", ""), actor)

    @reg("update_lead", "Update a lead: status (new|researched|replied|booked|won|lost|dnc), score, notes. "
                        "You cannot set approved/sent.",
         {"lead_id": "integer", "status": "string", "score": "integer", "notes": "string"}, ["lead_id"])
    def _(a):
        return sv.update_lead(con, int(a["lead_id"]), a.get("status"), a.get("notes"), a.get("score"), actor)

    @reg("list_leads", "List leads, optionally filtered by status.", {"status": "string", "limit": "integer"})
    def _(a):
        return sv.list_leads(con, a.get("status") or None, int(a.get("limit", 25) or 25))

    @reg("draft_outreach", "Queue an outreach draft (kind: connect|dm|followup) for HUMAN approval. Does not send. "
                           "Connect notes max 300 chars.",
         {"lead_id": "integer", "kind": "string", "body": "string"}, ["lead_id", "kind", "body"])
    def _(a):
        return sv.draft_outreach(con, int(a["lead_id"]), a["kind"], a["body"], actor)

    @reg("pending_approvals", "List outreach drafts waiting for the owner.", {})
    def _(a):
        return sv.pending_approvals(con)

    @reg("log_reply", "Record a reply received from a lead.",
         {"lead_id": "integer", "body": "string", "sentiment": "string"}, ["lead_id", "body"])
    def _(a):
        return sv.log_reply(con, int(a["lead_id"]), a["body"], a.get("sentiment", ""), actor)

    @reg("save_post", "Save a LinkedIn post idea or draft (status idea|draft). Owner approves and publishes.",
         {"topic": "string", "hook": "string", "body": "string", "status": "string"}, ["topic"])
    def _(a):
        return sv.save_post(con, a.get("topic", ""), a.get("hook", ""), a.get("body", ""), a.get("status", "draft"), actor)

    @reg("list_posts", "List posts by status (idea|draft|approved|posted).", {"status": "string", "limit": "integer"})
    def _(a):
        return sv.list_posts(con, a.get("status") or None, int(a.get("limit", 20) or 20))

    @reg("top_posts", "Best-performing published posts (learn hooks from these).", {"limit": "integer"})
    def _(a):
        return sv.top_posts(con, int(a.get("limit", 5) or 5))

    @reg("remember", "Propose a durable lesson/fact. It becomes memory only after the owner approves.",
         {"content": "string", "kind": "string"}, ["content"])
    def _(a):
        return sv.remember(con, a["content"], a.get("kind", "fact"), actor)

    @reg("recall", "Search approved memory.", {"query": "string"})
    def _(a):
        return sv.recall(con, a.get("query", ""))

    @reg("get_report", "Ground-truth activity report from the ledger. ALWAYS use this to answer 'what did you do "
                       "today' and quote it; never answer from recollection.", {})
    def _(a):
        r = daily_report(con, cfg)
        return {"report": render(r), "data": r}

    @reg("web_search", "Search the web (private SearXNG if configured, else DuckDuckGo). Returns titles, urls, snippets.",
         {"query": "string"}, ["query"])
    def _(a):
        return web.search(a["query"])

    @reg("fetch_url", "Fetch a public web page as plain text (private/internal addresses are blocked).",
         {"url": "string"}, ["url"])
    def _(a):
        return web.fetch(a["url"])

    return S
