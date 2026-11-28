import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from jarvis import db, services as sv
from jarvis.config import Config, Limits
from jarvis.local_brain import LocalJarvis
from jarvis.server import Hub, make_handler
from http.server import ThreadingHTTPServer


def fake_ollama(script):
    """script: list of message dicts returned in order."""
    calls = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(body)
            msg = script[min(len(calls) - 1, len(script) - 1)]
            out = json.dumps({"message": msg}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, calls


def tc(fname, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": fname, "arguments": args}}]}


@pytest.fixture
def env():
    con = db.connect(":memory:")
    cfg = Config(limits=Limits(active_hours=(0, 24)))
    return con, cfg


def test_local_brain_delegate_and_tools(env):
    con, cfg = env
    script = [
        tc("delegate", agent="prospector", task="find one lead"),      # orchestrator
        tc("add_lead", name="Ann", profile_url="https://li/ann", score=8),  # prospector uses tool
        {"role": "assistant", "content": "added lead 1"},              # prospector final
        {"role": "assistant", "content": "Done: lead 1 added."},       # orchestrator final
    ]
    srv, calls = fake_ollama(script)
    cfg.local_host = f"http://127.0.0.1:{srv.server_port}"
    import asyncio
    async def go():
        async with LocalJarvis(con, cfg) as j:
            return await j.ask("find me a lead")
    out = asyncio.run(go())
    assert out == "Done: lead 1 added."
    assert sv.list_leads(con)[0]["name"] == "Ann"
    # prospector got only its own tools, and no delegate
    names = {t["function"]["name"] for t in calls[1]["tools"]}
    assert "add_lead" in names and "delegate" not in names and "draft_outreach" not in names


def test_local_brain_cannot_call_forbidden_tool(env):
    con, cfg = env
    sv.add_lead(con, "B", "https://li/b")
    srv, _ = fake_ollama([tc("delegate", agent="prospector", task="x"), tc("draft_outreach", lead_id=1, kind="dm", body="hi"),
                          {"role": "assistant", "content": "ok"}, {"role": "assistant", "content": "fin"}])
    cfg.local_host = f"http://127.0.0.1:{srv.server_port}"
    import asyncio
    async def go():
        async with LocalJarvis(con, cfg) as j:
            await j.ask("go")
    asyncio.run(go())
    assert sv.pending_approvals(con) == []          # prospector isn't allowed to draft


def test_quick_report_skips_model(env):
    con, cfg = env
    cfg.local_host = "http://127.0.0.1:1"            # nothing listening: model must not be called
    import asyncio
    async def go():
        async with LocalJarvis(con, cfg) as j:
            return await j.ask("did you reach out today?")
    assert "Reached out today: NO" in asyncio.run(go())


def test_dashboard_auth_and_actions(env, tmp_path, monkeypatch):
    monkeypatch.setattr("jarvis.server.DATA_DIR", tmp_path)
    con, cfg = env
    lid = sv.add_lead(con, "C", "https://li/c")["id"]
    sv.draft_outreach(con, lid, "connect", "hello")

    class Brain:
        async def __aenter__(self): return self
        async def ask(self, t): return "pong"
    hub = Hub(con, cfg, Brain())
    cfg.dash_port = 0
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(hub))
    cfg.dash_port = srv.server_port
    srv.RequestHandlerClass = make_handler(hub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"

    def req(path, body=None, tok=True, host=None):
        r = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                   headers={**({"X-Token": hub.token} if tok else {}), **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(r) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    assert req("/api/state", tok=False)[0] == 401
    assert req("/api/state", host="evil.com")[0] == 403
    assert req(f"/?token=wrong")[0] == 401
    code, page = req(f"/?token={hub.token}", tok=False)
    assert code == 200 and hub.token.encode() in page
    st = json.loads(req("/api/state")[1])
    assert len(st["queue"]) == 1 and st["agents"]
    assert json.loads(req("/api/chat", {"text": "ping"})[1])["reply"] == "pong"
    assert json.loads(req("/api/action", {"type": "approve", "ids": [1], "edit": {"1": "edited"}})[1])["done"] == [1]
    assert json.loads(req("/api/state")[1])["approved"][0]["body"] == "edited"
    req("/api/action", {"type": "halt"})
    assert json.loads(req("/api/state")[1])["report"]["halted"] is True
