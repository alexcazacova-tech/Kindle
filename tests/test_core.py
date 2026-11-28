from datetime import datetime

import pytest

from jarvis import db, services as sv
from jarvis.config import Config, Limits
from jarvis.report import daily_report, render


class FakeChannel:
    name, autosend = "fake", True

    def __init__(self, ok=True):
        self.ok, self.calls = ok, []

    def send(self, item):
        self.calls.append(item["id"])
        return (True, "") if self.ok else (False, "boom")


@pytest.fixture
def env():
    con = db.connect(":memory:")
    cfg = Config(limits=Limits(connects_per_day=2, dms_per_day=1, active_hours=(0, 24), min_gap_seconds=0))
    return con, cfg


def lead(con, n="A", url=None):
    return sv.add_lead(con, n, url or f"https://li/{n}")["id"]


def approved_connect(con, lid):
    oid = sv.draft_outreach(con, lid, "connect", "hi")["outreach_id"]
    sv.approve_outreach(con, [oid])
    return oid


def test_dedupe_and_dnc(env):
    con, _ = env
    a = lead(con)
    assert sv.add_lead(con, "A", "https://li/A")["duplicate"]
    sv.update_lead(con, a, status="dnc")
    with pytest.raises(sv.Refused):
        sv.draft_outreach(con, a, "connect", "hi")


def test_agent_cannot_approve_or_send(env):
    con, _ = env
    with pytest.raises(sv.Refused):
        sv.update_lead(con, lead(con), status="approved")
    with pytest.raises(sv.Refused):
        sv.save_post(con, status="approved")


def test_connect_limit_and_duplicate_draft(env):
    con, _ = env
    l = lead(con)
    with pytest.raises(sv.Refused):
        sv.draft_outreach(con, l, "connect", "x" * 301)
    sv.draft_outreach(con, l, "connect", "ok")
    with pytest.raises(sv.Refused):
        sv.draft_outreach(con, l, "connect", "again")


def test_dispatch_respects_caps_and_report_truth(env):
    con, cfg = env
    ids = [approved_connect(con, lead(con, str(i))) for i in range(4)]
    ch = FakeChannel()
    res = sv.dispatch_due(con, cfg, ch, now=datetime(2026, 1, 1, 10), sleep=lambda s: None)
    assert res["sent"] == 2 and len(res["held"]) == 2      # cap = 2 connects
    assert sv.dispatch_due(con, cfg, ch, now=datetime(2026, 1, 1, 10), sleep=lambda s: None)["sent"] == 0
    r = daily_report(con, cfg)
    assert r["sent"]["connect"] == 2 and r["approved_not_sent"] == 2
    assert "Reached out today: YES" in render(r)


def test_manual_channel_never_sends(env):
    from jarvis.channels import ManualChannel
    con, cfg = env
    approved_connect(con, lead(con))
    res = sv.dispatch_due(con, cfg, ManualChannel(), now=datetime(2026, 1, 1, 10))
    assert res["sent"] == 0 and len(res["held"]) == 1
    assert "Reached out today: NO" in render(daily_report(con, cfg))


def test_failed_send_is_ledgered(env):
    con, cfg = env
    approved_connect(con, lead(con))
    res = sv.dispatch_due(con, cfg, FakeChannel(ok=False), now=datetime(2026, 1, 1, 10))
    assert res["failed"] == 1 and daily_report(con, cfg)["failed_sends"] == 1


def test_active_hours(env):
    con, cfg = env
    cfg.limits.active_hours = (8, 19)
    approved_connect(con, lead(con))
    assert "outside" in sv.dispatch_due(con, cfg, FakeChannel(), now=datetime(2026, 1, 1, 3))["skipped"]


def test_kill_switch(env):
    con, cfg = env
    l = lead(con)
    approved_connect(con, l)
    sv.set_halt(con, True)
    with pytest.raises(sv.Halted):
        sv.add_lead(con, "B")
    assert sv.dispatch_due(con, cfg, FakeChannel())["skipped"] == "halted"
    sv.set_halt(con, False)
    sv.add_lead(con, "B")


def test_memory_needs_approval(env):
    con, _ = env
    m = sv.remember(con, "short hooks win")["memory_id"]
    assert sv.recall(con, "hooks") == []
    sv.approve_memory(con, [m])
    assert len(sv.recall(con, "hooks")) == 1


def test_post_flow(env):
    con, cfg = env
    p = sv.save_post(con, "t", "h", "b")["post_id"]
    assert not sv.mark_posted(con, p)            # must be approved first
    assert sv.approve_post(con, p) and sv.mark_posted(con, p, "u")
    sv.record_post_metrics(con, p, 1000, 50, 10)
    assert sv.top_posts(con)[0]["id"] == p


def test_tools_and_agents_build(env):
    from jarvis.agents import roster
    from jarvis.tools import build_server
    con, cfg = env
    _, names = build_server(con, cfg)
    assert "mcp__jarvis__draft_outreach" in names
    assert not any(n.endswith(("approve", "send", "mark_sent", "resume")) for n in names)
    assert len(roster(names, "sonnet")) == 8
