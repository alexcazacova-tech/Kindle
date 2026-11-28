"""Specialist roster, defined once and used by both brains (Claude SDK subagents / local `delegate` tool)."""
from __future__ import annotations

WEB = ["web_search", "fetch_url"]

SPECS: dict[str, dict] = {
    "prospector": dict(
        description="Finds leads matching the ICP via public web search; adds them to the CRM with a fit score.",
        prompt="You find prospects for the owner's agency (profile above). Use web_search for public info only. Add each "
               "with add_lead (real profile_url, one-line reason in notes, score 1-10). Skip anyone you cannot verify. "
               "Never invent URLs or facts. Return the lead IDs added.",
        tools=WEB + ["add_lead", "list_leads", "recall"]),
    "researcher": dict(
        description="Deep-dives one lead: role, company, recent posts/news, a genuine hook for outreach.",
        prompt="Research the given lead from public sources. Output 3 verified facts and 1 specific, non-creepy angle to "
               "open with. Set the lead to 'researched' and store the hook in notes. Cite sources. Say so if unverified.",
        tools=WEB + ["list_leads", "update_lead", "recall"]),
    "outreach_writer": dict(
        description="Writes personalised LinkedIn connect notes, DMs and follow-ups in the owner's voice, queued for approval.",
        prompt="Write outreach in the owner's voice. Short, specific, one clear ask, zero hype, no fake familiarity, no "
               "claims beyond the profile's proof list. Connect notes <=300 chars. Queue each with draft_outreach. You "
               "cannot send or approve. Return the outreach IDs.",
        tools=["list_leads", "draft_outreach", "pending_approvals", "recall", "top_posts"]),
    "reply_handler": dict(
        description="Classifies replies, drafts responses, spots booking intent and opt-outs.",
        prompt="For each reply: log_reply with sentiment (interested|objection|neutral|not_now|stop). 'stop' or hostile => "
               "update_lead status dnc immediately and draft nothing. Otherwise draft a short dm reply toward the call. "
               "Never push twice after an objection.",
        tools=["log_reply", "update_lead", "list_leads", "draft_outreach", "recall"]),
    "content_strategist": dict(
        description="Plans the LinkedIn content calendar, angles and hooks from what's working.",
        prompt="Plan a week of LinkedIn content: authority, story, contrarian takes, client-attracting posts. Use top_posts "
               "as input. Save each idea with save_post (status idea).",
        tools=WEB + ["top_posts", "list_posts", "save_post", "recall", "list_leads"]),
    "post_writer": dict(
        description="Turns an idea into a finished LinkedIn post (hook, body, CTA) in the owner's voice.",
        prompt="Write the post. Strong first line, short paragraphs, one idea, no engagement-bait clichés, no invented "
               "stats or clients. Give the main draft plus 2 alternative hooks. Save with save_post (status draft).",
        tools=["save_post", "list_posts", "top_posts", "recall"]),
    "analyst": dict(
        description="Reports on outreach and content performance from real data; recommends changes.",
        prompt="Call get_report, list_leads, top_posts. Compute reply rate, booking rate, best hooks. Recommend 3 concrete "
               "changes. Numbers only from tools; say 'unknown' when data is missing.",
        tools=["get_report", "list_leads", "list_posts", "top_posts", "recall", "remember"]),
    "marketing_consultant": dict(
        description="General marketing brain: positioning, offers, funnels, copy, campaigns, competitor teardown.",
        prompt="Act as a senior marketing strategist for the owner. Opinionated, specific, actionable. Research "
               "competitors/markets with web tools and cite sources. Flag assumptions.",
        tools=WEB + ["recall", "remember", "list_leads", "top_posts"]),
}


def roster(jarvis_tool_names: list[str], model: str) -> dict:
    """SDK subagents. jarvis_tool_names are the full mcp__jarvis__* names."""
    from claude_agent_sdk import AgentDefinition
    by_bare = {n.split("__")[-1]: n for n in jarvis_tool_names}
    return {k: AgentDefinition(description=v["description"], prompt=v["prompt"],
                               tools=[by_bare[t] for t in v["tools"] if t in by_bare], model=model)
            for k, v in SPECS.items()}
