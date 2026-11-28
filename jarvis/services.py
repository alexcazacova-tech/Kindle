"""Business logic. Plain functions over a sqlite connection, so they are testable without an LLM.

Safety model:
- Agents can only DRAFT. Approval, sending and kill-switch release are human-only (CLI/Telegram).
- Daily caps, active hours and DNC are enforced here in code, not in prompts.
- Every state change writes to the append-only ledger; reports read only the ledger.
"""
from __future__ import annotations

import json
import random
import sqlite3
import time
from datetime import datetime
from typing import Callable

from .config import Config

LEAD_STATUSES = {"new", "researched", "drafted", "approved", "sent", "replied", "booked", "won", "lost", "dnc"}
KINDS = {"connect": "connects_per_day", "dm": "dms_per_day", "followup": "dms_per_day"}
CONNECT_NOTE_MAX = 300


class Halted(Exception):
    pass


class Refused(Exception):
    pass


# ---------- ledger / kill switch ----------
def log(con: sqlite3.Connection, actor: str, action: str, target_type: str = "", target_id: int | None = None,
        detail: dict | str = "", ok: bool = True) -> int:
    d = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)
    cur = con.execute(
        "INSERT INTO ledger(actor,action,target_type,target_id,detail,ok) VALUES(?,?,?,?,?,?)",
        (actor, action, target_type, target_id, d, int(ok)),
    )
    con.commit()
    return cur.lastrowid


def is_halted(con) -> bool:
    r = con.execute("SELECT value FROM kv WHERE key='halt'").fetchone()
    return bool(r and r["value"] == "1")


def set_halt(con, on: bool, actor: str = "human") -> None:
    con.execute("INSERT INTO kv(key,value) VALUES('halt',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                ("1" if on else "0",))
    con.commit()
    log(con, actor, "halt" if on else "resume")


def _guard(con) -> None:
    if is_halted(con):
        raise Halted("Kill switch is ON. All writes are blocked until the owner runs `jarvis resume`.")


# ---------- leads ----------
def add_lead(con, name: str, profile_url: str = "", headline: str = "", company: str = "", source: str = "",
             score: int = 0, notes: str = "", actor: str = "agent") -> dict:
    _guard(con)
    if profile_url:
        ex = con.execute("SELECT id,status FROM leads WHERE profile_url=?", (profile_url,)).fetchone()
        if ex:
            return {"duplicate": True, "id": ex["id"], "status": ex["status"]}
    cur = con.execute(
        "INSERT INTO leads(name,profile_url,headline,company,source,score,notes) VALUES(?,?,?,?,?,?,?)",
        (name, profile_url or None, headline, company, source, score, notes),
    )
    con.commit()
    log(con, actor, "lead_added", "lead", cur.lastrowid, {"name": name})
    return {"duplicate": False, "id": cur.lastrowid}


def update_lead(con, lead_id: int, status: str | None = None, notes: str | None = None, score: int | None = None,
                actor: str = "agent") -> dict:
    _guard(con)
    if status and status not in LEAD_STATUSES:
        raise Refused(f"bad status {status}; allowed: {sorted(LEAD_STATUSES)}")
    if status in {"approved", "sent"} and actor != "human":
        raise Refused("agents cannot set approved/sent; those come from the approval + dispatch flow")
    sets, vals = [], []
    for col, v in (("status", status), ("notes", notes), ("score", score)):
        if v is not None:
            sets.append(f"{col}=?")
            vals.append(v)
    if not sets:
        return {"updated": False}
    con.execute(f"UPDATE leads SET {','.join(sets)}, updated_at=datetime('now') WHERE id=?", (*vals, lead_id))
    con.commit()
    log(con, actor, "lead_updated", "lead", lead_id, {"status": status, "score": score})
    return {"updated": True}


def list_leads(con, status: str | None = None, limit: int = 25) -> list[dict]:
    q, a = "SELECT id,name,headline,company,profile_url,status,score,notes FROM leads", []
    if status:
        q += " WHERE status=?"
        a.append(status)
    q += " ORDER BY score DESC, id DESC LIMIT ?"
    return [dict(r) for r in con.execute(q, (*a, limit))]


# ---------- outreach ----------
def draft_outreach(con, lead_id: int, kind: str, body: str, actor: str = "agent") -> dict:
    _guard(con)
    if kind not in KINDS:
        raise Refused(f"kind must be one of {sorted(KINDS)}")
    lead = con.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    if not lead:
        raise Refused(f"no lead {lead_id}")
    if lead["status"] in {"dnc", "lost", "won"}:
        raise Refused(f"lead {lead_id} is {lead['status']}; do not contact")
    if kind == "connect" and len(body) > CONNECT_NOTE_MAX:
        raise Refused(f"connect note is {len(body)} chars; max {CONNECT_NOTE_MAX}")
    if not body.strip():
        raise Refused("empty body")
    dup = con.execute("SELECT id FROM outreach WHERE lead_id=? AND kind=? AND status IN ('draft','approved')",
                      (lead_id, kind)).fetchone()
    if dup:
        raise Refused(f"open {kind} already exists for lead {lead_id} (outreach #{dup['id']})")
    if kind == "connect" and con.execute(
            "SELECT 1 FROM outreach WHERE lead_id=? AND kind='connect' AND status='sent'", (lead_id,)).fetchone():
        raise Refused("connection request already sent to this lead")
    cur = con.execute("INSERT INTO outreach(lead_id,kind,body) VALUES(?,?,?)", (lead_id, kind, body))
    con.execute("UPDATE leads SET status='drafted', updated_at=datetime('now') "
                "WHERE id=? AND status IN ('new','researched')", (lead_id,))
    con.commit()
    log(con, actor, "outreach_drafted", "outreach", cur.lastrowid, {"lead_id": lead_id, "kind": kind})
    return {"outreach_id": cur.lastrowid, "status": "draft"}


def pending_approvals(con) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT o.id,o.kind,o.body,l.name,l.company,l.profile_url FROM outreach o JOIN leads l ON l.id=o.lead_id "
        "WHERE o.status='draft' ORDER BY o.id")]


def approve_outreach(con, ids: list[int], body_edit: dict[int, str] | None = None) -> list[int]:
    """Human only (CLI/Telegram). Not exposed as an agent tool."""
    _guard(con)
    done = []
    for i in ids:
        r = con.execute("SELECT id,lead_id,status FROM outreach WHERE id=?", (i,)).fetchone()
        if not r or r["status"] != "draft":
            continue
        if body_edit and i in body_edit:
            con.execute("UPDATE outreach SET body=? WHERE id=?", (body_edit[i], i))
        con.execute("UPDATE outreach SET status='approved', approved_at=datetime('now') WHERE id=?", (i,))
        con.execute("UPDATE leads SET status='approved', updated_at=datetime('now') WHERE id=?", (r["lead_id"],))
        log(con, "human", "outreach_approved", "outreach", i)
        done.append(i)
    con.commit()
    return done


def reject_outreach(con, ids: list[int], reason: str = "") -> list[int]:
    done = []
    for i in ids:
        cur = con.execute("UPDATE outreach SET status='rejected' WHERE id=? AND status IN ('draft','approved')", (i,))
        if cur.rowcount:
            log(con, "human", "outreach_rejected", "outreach", i, reason)
            done.append(i)
    con.commit()
    return done


def sent_today(con, kind_col: str) -> int:
    kinds = [k for k, c in KINDS.items() if c == kind_col]
    q = ",".join("?" * len(kinds))
    return con.execute(
        f"SELECT COUNT(*) c FROM outreach WHERE status='sent' AND kind IN ({q}) AND date(sent_at,'localtime')=date('now','localtime')",
        kinds).fetchone()["c"]


def caps_remaining(con, cfg: Config) -> dict[str, int]:
    lim = cfg.limits
    return {
        "connects_per_day": max(0, lim.connects_per_day - sent_today(con, "connects_per_day")),
        "dms_per_day": max(0, lim.dms_per_day - sent_today(con, "dms_per_day")),
    }


def mark_sent(con, outreach_id: int, channel: str, actor: str = "human") -> bool:
    r = con.execute("SELECT id,lead_id,status FROM outreach WHERE id=?", (outreach_id,)).fetchone()
    if not r or r["status"] != "approved":
        return False
    con.execute("UPDATE outreach SET status='sent', sent_at=datetime('now'), channel=? WHERE id=?", (channel, outreach_id))
    con.execute("UPDATE leads SET status='sent', updated_at=datetime('now') WHERE id=?", (r["lead_id"],))
    con.commit()
    log(con, actor, "outreach_sent", "outreach", outreach_id, {"channel": channel})
    return True


def dispatch_due(con, cfg: Config, channel, now: datetime | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> dict:
    """Send approved items through `channel`, honoring kill switch, active hours and daily caps.
    A 'manual' channel never sends; it returns the items for the human to send."""
    if is_halted(con):
        return {"sent": 0, "skipped": "halted"}
    now = now or datetime.now()
    lo, hi = cfg.limits.active_hours
    if not (lo <= now.hour < hi):
        return {"sent": 0, "skipped": f"outside active hours {lo}-{hi}"}
    remaining = caps_remaining(con, cfg)
    rows = con.execute("SELECT o.id,o.kind,o.body,l.name,l.profile_url FROM outreach o JOIN leads l ON l.id=o.lead_id "
                       "WHERE o.status='approved' ORDER BY o.id").fetchall()
    sent, failed, held = 0, 0, []
    for r in rows:
        col = KINDS[r["kind"]]
        if remaining[col] <= 0:
            held.append(r["id"])
            continue
        if not channel.autosend:
            held.append(r["id"])
            continue
        if sent:
            sleep(cfg.limits.min_gap_seconds + random.uniform(0, cfg.limits.min_gap_seconds / 2))
        ok, err = channel.send(dict(r))
        if ok:
            mark_sent(con, r["id"], channel.name, actor="dispatcher")
            remaining[col] -= 1
            sent += 1
        else:
            con.execute("UPDATE outreach SET error=? WHERE id=?", (err[:300], r["id"]))
            con.commit()
            log(con, "dispatcher", "outreach_send_failed", "outreach", r["id"], err[:300], ok=False)
            failed += 1
    return {"sent": sent, "failed": failed, "held": held}


# ---------- replies ----------
def log_reply(con, lead_id: int, body: str, sentiment: str = "", actor: str = "agent") -> dict:
    _guard(con)
    if not con.execute("SELECT 1 FROM leads WHERE id=?", (lead_id,)).fetchone():
        raise Refused(f"no lead {lead_id}")
    cur = con.execute("INSERT INTO replies(lead_id,body,sentiment) VALUES(?,?,?)", (lead_id, body, sentiment))
    con.execute("UPDATE leads SET status='replied', updated_at=datetime('now') WHERE id=? AND status NOT IN ('booked','won')",
                (lead_id,))
    con.commit()
    log(con, actor, "reply_logged", "lead", lead_id, {"sentiment": sentiment})
    return {"reply_id": cur.lastrowid}


# ---------- content ----------
def save_post(con, topic: str = "", hook: str = "", body: str = "", status: str = "draft", actor: str = "agent") -> dict:
    _guard(con)
    if status not in {"idea", "draft"}:
        raise Refused("agents may only save ideas or drafts")
    cur = con.execute("INSERT INTO posts(topic,hook,body,status) VALUES(?,?,?,?)", (topic, hook, body, status))
    con.commit()
    log(con, actor, f"post_{status}", "post", cur.lastrowid, {"topic": topic})
    return {"post_id": cur.lastrowid, "status": status}


def approve_post(con, post_id: int) -> bool:
    cur = con.execute("UPDATE posts SET status='approved', approved_at=datetime('now') WHERE id=? AND status='draft'",
                      (post_id,))
    con.commit()
    if cur.rowcount:
        log(con, "human", "post_approved", "post", post_id)
    return bool(cur.rowcount)


def mark_posted(con, post_id: int, url: str = "") -> bool:
    cur = con.execute("UPDATE posts SET status='posted', posted_at=datetime('now'), url=? WHERE id=? AND status='approved'",
                      (url, post_id))
    con.commit()
    if cur.rowcount:
        log(con, "human", "post_published", "post", post_id, {"url": url})
    return bool(cur.rowcount)


def record_post_metrics(con, post_id: int, impressions: int, reactions: int, comments: int) -> None:
    con.execute("UPDATE posts SET impressions=?,reactions=?,comments=? WHERE id=?",
                (impressions, reactions, comments, post_id))
    con.commit()
    log(con, "human", "post_metrics", "post", post_id, {"impressions": impressions})


def list_posts(con, status: str | None = None, limit: int = 20) -> list[dict]:
    q, a = "SELECT id,topic,hook,body,status,impressions,reactions,comments,url FROM posts", []
    if status:
        q += " WHERE status=?"
        a.append(status)
    q += " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in con.execute(q, (*a, limit))]


def top_posts(con, limit: int = 5) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT id,hook,topic,impressions,reactions,comments FROM posts WHERE status='posted' "
        "ORDER BY (reactions+comments*3) DESC LIMIT ?", (limit,))]


# ---------- memory (lessons need human approval) ----------
def remember(con, content: str, kind: str = "fact", actor: str = "agent") -> dict:
    _guard(con)
    cur = con.execute("INSERT INTO memory(kind,content,approved) VALUES(?,?,0)", (kind, content))
    con.commit()
    log(con, actor, "memory_proposed", "memory", cur.lastrowid, content[:120])
    return {"memory_id": cur.lastrowid, "approved": False}


def approve_memory(con, ids: list[int]) -> int:
    n = 0
    for i in ids:
        n += con.execute("UPDATE memory SET approved=1 WHERE id=?", (i,)).rowcount
    con.commit()
    for i in ids:
        log(con, "human", "memory_approved", "memory", i)
    return n


def recall(con, query: str = "", limit: int = 10) -> list[dict]:
    like = f"%{query}%"
    return [dict(r) for r in con.execute(
        "SELECT id,kind,content FROM memory WHERE approved=1 AND content LIKE ? ORDER BY id DESC LIMIT ?", (like, limit))]
