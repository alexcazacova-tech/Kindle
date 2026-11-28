"""Specialist roster. The orchestrator (Jarvis) delegates via the Task tool; subagents cannot spawn subagents."""
from __future__ import annotations

from claude_agent_sdk import AgentDefinition

WEB = ["WebSearch", "WebFetch"]


def _t(names: list[str], jarvis: list[str]) -> list[str]:
    return [t for t in jarvis if t.split("__")[-1] in names]


def roster(jarvis_tools: list[str], model: str) -> dict[str, AgentDefinition]:
    J = jarvis_tools
    return {
        "prospector": AgentDefinition(
            description="Finds leads matching the ICP via public web search; adds them to the CRM with a fit score.",
            prompt="You find prospects for the owner's agency (see profile in your instructions). Use web search for "
                   "public info only. Add each with add_lead (real profile_url, one-line reason in notes, score 1-10). "
                   "Skip anyone you cannot verify. Never invent URLs or facts. Return the list of lead IDs added.",
            tools=WEB + _t(["add_lead", "list_leads", "recall"], J), model=model),
        "researcher": AgentDefinition(
            description="Deep-dives one lead: role, company, recent posts/news, a genuine hook for outreach.",
            prompt="Research the given lead from public sources. Output 3 verified facts and 1 specific, non-creepy "
                   "angle to open with. Mark the lead 'researched' and store the hook in notes. Cite where each fact "
                   "came from. If you can't verify something, say so.",
            tools=WEB + _t(["list_leads", "update_lead", "recall"], J), model=model),
        "outreach_writer": AgentDefinition(
            description="Writes personalised LinkedIn connect notes, DMs and follow-ups in the owner's voice, queued for approval.",
            prompt="Write outreach in the owner's voice (SOUL + voice guide). Short, specific, one clear ask, zero hype, "
                   "no fake familiarity, no claims beyond the profile's proof list. Connect notes <=300 chars. Queue each "
                   "with draft_outreach. You cannot send or approve. Return the outreach IDs.",
            tools=_t(["list_leads", "draft_outreach", "pending_approvals", "recall", "top_posts"], J), model=model),
        "reply_handler": AgentDefinition(
            description="Classifies replies, drafts responses, spots booking intent and opt-outs.",
            prompt="For each reply: log_reply with sentiment (interested|objection|neutral|not_now|stop). 'stop' or "
                   "hostile => update_lead status dnc immediately and draft nothing. Otherwise draft a short reply "
                   "(dm) that moves toward the call. Never push after an objection twice.",
            tools=_t(["log_reply", "update_lead", "list_leads", "draft_outreach", "recall"], J), model=model),
        "content_strategist": AgentDefinition(
            description="Plans the LinkedIn content calendar, angles and hooks from what's working.",
            prompt="Plan a week of LinkedIn content for the owner's brand: mix of authority, story, contrarian takes and "
                   "client-attracting posts. Use top_posts and recent DM objections as input. Save each idea with save_post (status idea).",
            tools=WEB + _t(["top_posts", "list_posts", "save_post", "recall", "list_leads"], J), model=model),
        "post_writer": AgentDefinition(
            description="Turns an idea into a finished LinkedIn post (hook, body, CTA) in the owner's voice.",
            prompt="Write the post. Strong first line, short paragraphs, one idea, no engagement-bait clichés, no "
                   "invented stats or clients. Provide the main draft plus 2 alternative hooks. Save with save_post (status draft).",
            tools=_t(["save_post", "list_posts", "top_posts", "recall"], J), model=model),
        "analyst": AgentDefinition(
            description="Reports on outreach and content performance from real data; recommends what to change.",
            prompt="Call get_report, list_leads, top_posts. Compute reply rate, booking rate, best hooks. Recommend 3 "
                   "concrete changes. Numbers only from tools; say 'unknown' when data is missing.",
            tools=_t(["get_report", "list_leads", "list_posts", "top_posts", "recall", "remember"], J), model=model),
        "marketing_consultant": AgentDefinition(
            description="General marketing brain: positioning, offers, funnels, copy, campaigns, competitor teardown.",
            prompt="Act as a senior marketing strategist for the owner. Give opinionated, specific, actionable advice. "
                   "Research competitors/markets with web tools and cite sources. Flag assumptions.",
            tools=WEB + _t(["recall", "remember", "list_leads", "top_posts"], J), model=model),
    }
