"""Deterministic report. Reads ONLY the ledger/tables, never model output, so "did you reach out today?"
can't be hallucinated."""
from __future__ import annotations

from .config import Config
from . import services as sv


def daily_report(con, cfg: Config, day: str | None = None) -> dict:
    day_sql = f"'{day}'" if day else "date('now','localtime')"

    def n(q: str, *a) -> int:
        return con.execute(q, a).fetchone()[0]

    def led(action: str) -> int:
        return n(f"SELECT COUNT(*) FROM ledger WHERE action=? AND date(ts)={day_sql}", action)

    sent = {k: n(f"SELECT COUNT(*) FROM outreach WHERE status='sent' AND kind=? AND date(sent_at,'localtime')={day_sql}", k)
            for k in sv.KINDS}
    rem = sv.caps_remaining(con, cfg)
    pipeline = {r["status"]: r["c"] for r in con.execute("SELECT status,COUNT(*) c FROM leads GROUP BY status")}
    return {
        "day": day or "today",
        "halted": sv.is_halted(con),
        "sent": sent,
        "caps_left": rem,
        "drafted": led("outreach_drafted"),
        "approved": led("outreach_approved"),
        "awaiting_approval": n("SELECT COUNT(*) FROM outreach WHERE status='draft'"),
        "approved_not_sent": n("SELECT COUNT(*) FROM outreach WHERE status='approved'"),
        "failed_sends": led("outreach_send_failed"),
        "leads_added": led("lead_added"),
        "replies": led("reply_logged"),
        "booked_total": pipeline.get("booked", 0),
        "posts_published": led("post_published"),
        "posts_awaiting_approval": n("SELECT COUNT(*) FROM posts WHERE status='draft'"),
        "posts_approved_unpublished": n("SELECT COUNT(*) FROM posts WHERE status='approved'"),
        "pipeline": pipeline,
    }


def render(r: dict) -> str:
    total_sent = sum(r["sent"].values())
    L = []
    if r["halted"]:
        L.append("!! KILL SWITCH ON: nothing is running")
    L.append(f"Outreach {r['day']}: {total_sent} sent "
             f"(connects {r['sent']['connect']}, DMs {r['sent']['dm']}, follow-ups {r['sent']['followup']})")
    L.append("Reached out today: " + ("YES" if total_sent else "NO"))
    L.append(f"Drafted {r['drafted']} | approved {r['approved']} | waiting on you {r['awaiting_approval']} | "
             f"approved but not sent {r['approved_not_sent']} | failed {r['failed_sends']}")
    L.append(f"Caps left today: connects {r['caps_left']['connects_per_day']}, DMs {r['caps_left']['dms_per_day']}")
    L.append(f"New leads {r['leads_added']} | replies {r['replies']} | booked (total) {r['booked_total']}")
    L.append(f"Content: published {r['posts_published']} | drafts to review {r['posts_awaiting_approval']} | "
             f"approved, not yet posted {r['posts_approved_unpublished']}")
    if r["pipeline"]:
        L.append("Pipeline: " + ", ".join(f"{k} {v}" for k, v in sorted(r["pipeline"].items())))
    L.append("(source: ledger; counts are verified actions, not model claims)")
    return "\n".join(L)
