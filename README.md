# Jarvis OS

Free, local Jarvis for personal-brand growth: orchestrator + 8 specialist agents, HUD dashboard, local voice ("hey jarvis"),
LinkedIn outreach/content queue with human approval and a ground-truth report.

**Setup:** unzip, run `claude`, say "Read CLAUDE.md and set Jarvis up for me." (details: SETUP.md)

## Run
```
jarvis serve          # HUD in browser (approve drafts, chat, push-to-talk, kill switch)
jarvis voice          # hands-free: say "hey jarvis"
jarvis                # terminal chat (opens with the day's report)
jarvis report | queue | approve 1 2 | approve-all | reject 3 | sent 4 | halt | resume | doctor
jarvis daemon | telegram    # routines / phone control
```

## Stack (all free, all local)
Brain Ollama (qwen3) or Claude SDK (optional) · STT faster-whisper · TTS Piper · wake openWakeWord · search SearXNG/DuckDuckGo · SQLite · stdlib HUD.

## Agents
prospector, researcher, outreach_writer, reply_handler, content_strategist, post_writer, analyst, marketing_consultant.

## Safety (enforced in code, not prompts)
Agents only draft. Approve/send/publish/resume are human-only. Daily caps, active hours, DNC, 300-char connect limit, kill switch,
localhost-only token-protected dashboard, SSRF-blocked fetch, reports from the ledger. Manual send by default; LinkedIn's terms restrict
automation, so keep volume low and use the webhook channel only if you accept that risk.

## Borrowed from
jarvis-ai (specialist roster, ground-truth verification, approval-gated memory), OpenClaw (SOUL.md, daemon, routines),
awesome-jarvis (hands-free + oversight + kill switch), chuchote-style local voice stack (openWakeWord + Whisper + Piper + Ollama).

## Status
Tested here: services, caps, ledger, local brain tool loop + delegation (fake Ollama), dashboard auth/actions, Claude brain, Piper->Whisper round trip.
Not tested (needs your hardware): real Ollama quality, wake word + mic loop, browser push-to-talk, Telegram, webhook sending.
