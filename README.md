# Jarvis OS

Personal-brand Jarvis: one orchestrator + 8 specialist agents, built on the Claude Agent SDK.
Goal: run LinkedIn outreach + content while you ask "did you reach out today?" and get a verified answer.

## Quick start
```
pip install -e .            # needs Claude Code auth (ANTHROPIC_API_KEY or login)
cp config/profile.example.yaml config/profile.yaml   # fill in; also fill SOUL.md voice guide
jarvis                      # chat (opens with the ledger report)
jarvis report | queue | approve 1 2 | approve-all | reject 3 | sent 4
jarvis daemon               # scheduled routines + dispatch
TELEGRAM_BOT_TOKEN=... jarvis telegram   # phone control
jarvis halt / resume        # kill switch
```

## Agents
prospector, researcher, outreach_writer, reply_handler, content_strategist, post_writer, analyst, marketing_consultant.

## What was taken from where
- jarvis-ai: specialist roster, ground-truth verification (report reads ledger, not the model), approval-gated memory.
- OpenClaw: SOUL.md persona, messaging gateway, daemon/routines. Rejected: auto-run defaults, self-saved skills.
- awesome-jarvis: hands-free approvals, oversight + kill switch, voice as a pluggable layer.
- Kashef command center: Agent SDK + Telegram + multi-agent triage.

## Safety (enforced in code)
Agents only draft. Approve/send/publish/resume are human-only. Daily caps, active hours, DNC, 300-char connect limit, kill switch.
Channel `manual` = you send then `jarvis sent <id>`. Channel `webhook` = your own compliant sender. No scraping or cookie automation:
LinkedIn's terms restrict automation, so keep volume low. Check Anthropic's terms before offering this as a paid service.

## Status
Tested: services, caps, ledger, report, tools, live orchestrator report. Not yet tested live: subagent delegation, Telegram, ElevenLabs voice, webhook channel.
Next: LinkedIn inbound replies feed, wake-word voice, dashboard/HUD, calendar/email connectors.
