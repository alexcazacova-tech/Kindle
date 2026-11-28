"""Local dashboard + API (stdlib only, no CDN, works offline). Binds 127.0.0.1 by default.
Security: random token (data/token) injected into the page and required as X-Token on every API call;
Host header must be localhost (DNS-rebinding guard); no CORS."""
from __future__ import annotations

import asyncio
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import activity, services as sv, speech
from .agents import SPECS
from .channels import make as make_channel
from .config import DATA_DIR, Config
from .report import daily_report, render

STATIC = Path(__file__).parent / "static"


def get_token() -> str:
    f = DATA_DIR / "token"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text(secrets.token_urlsafe(24))
        f.chmod(0o600)
    return f.read_text().strip()


class Hub:
    """Owns the brain on a dedicated asyncio thread so HTTP handlers can call it."""

    def __init__(self, con, cfg: Config, brain_ctx):
        self.con, self.cfg, self.token = con, cfg, get_token()
        self.loop = asyncio.new_event_loop()
        self.lock = threading.Lock()  # sqlite connection shared across threads
        self.brain = None
        ready = threading.Event()

        def run():
            asyncio.set_event_loop(self.loop)

            async def boot():
                self.brain = await brain_ctx.__aenter__()
                ready.set()
            self.loop.run_until_complete(boot())
            self.loop.run_forever()
        threading.Thread(target=run, daemon=True).start()
        ready.wait(60)

    def ask(self, text: str) -> str:
        return asyncio.run_coroutine_threadsafe(self.brain.ask(text), self.loop).result(900)

    def state(self) -> dict:
        with self.lock:
            con = self.con
            rep = daily_report(con, self.cfg)
            return {
                "report": rep, "report_text": render(rep),
                "queue": sv.pending_approvals(con),
                "approved": [dict(r) for r in con.execute(
                    "SELECT o.id,o.kind,o.body,l.name,l.profile_url FROM outreach o JOIN leads l ON l.id=o.lead_id "
                    "WHERE o.status='approved' ORDER BY o.id")],
                "leads": sv.list_leads(con, None, 60),
                "posts": sv.list_posts(con, None, 20),
                "ledger": [dict(r) for r in con.execute(
                    "SELECT ts,actor,action,target_type,target_id,detail,ok FROM ledger ORDER BY id DESC LIMIT 40")],
                "memory": [dict(r) for r in con.execute("SELECT id,kind,content,approved FROM memory ORDER BY id DESC LIMIT 20")],
                "activity": activity.snapshot(),
                "agents": {k: v["description"] for k, v in SPECS.items()},
                "brain": f"{self.cfg.brain}:{self.cfg.local_model if self.cfg.brain == 'local' else self.cfg.model}",
                "voice": {"stt": speech.stt_available(), "tts": speech.tts_available(self.cfg)},
            }

    def action(self, a: dict) -> dict:
        t, ids = a.get("type"), [int(i) for i in a.get("ids", [])]
        with self.lock:
            con = self.con
            if t == "approve":
                edit = {int(k): v for k, v in (a.get("edit") or {}).items()}
                return {"done": sv.approve_outreach(con, ids, edit)}
            if t == "approve_all":
                return {"done": sv.approve_outreach(con, [o["id"] for o in sv.pending_approvals(con)])}
            if t == "reject":
                return {"done": sv.reject_outreach(con, ids)}
            if t == "sent":
                return {"done": [i for i in ids if sv.mark_sent(con, i, "manual", "human")]}
            if t == "post_approve":
                return {"done": [i for i in ids if sv.approve_post(con, i)]}
            if t == "posted":
                return {"done": [i for i in ids if sv.mark_posted(con, i, a.get("url", ""))]}
            if t == "memory_approve":
                return {"done": sv.approve_memory(con, ids)}
            if t == "halt":
                sv.set_halt(con, True)
                return {"halted": True}
            if t == "resume":
                sv.set_halt(con, False)
                return {"halted": False}
            if t == "dispatch":
                return sv.dispatch_due(con, self.cfg, make_channel(self.cfg))
        return {"error": "unknown action"}


def make_handler(hub: Hub):
    host_ok = {f"127.0.0.1:{hub.cfg.dash_port}", f"localhost:{hub.cfg.dash_port}", f"[::1]:{hub.cfg.dash_port}"}
    if hub.cfg.dash_host not in ("127.0.0.1", "localhost"):
        host_ok = None  # user opted into LAN exposure; token still required

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _ok(self) -> bool:
            return host_ok is None or self.headers.get("Host", "") in host_ok

        def _send(self, code: int, body: bytes, ctype: str = "application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, default=str).encode())

        def _authed(self) -> bool:
            return secrets.compare_digest(self.headers.get("X-Token", ""), hub.token)

        def do_GET(self):
            if not self._ok():
                return self._json({"error": "bad host"}, 403)
            u = urlparse(self.path)
            if u.path == "/":
                tok = parse_qs(u.query).get("token", [""])[0]
                if not secrets.compare_digest(tok, hub.token):
                    return self._send(401, b"Open the URL printed by `jarvis serve` (it includes ?token=...)", "text/plain")
                html = (STATIC / "dashboard.html").read_text().replace("__TOKEN__", hub.token)
                return self._send(200, html.encode(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                return self._json(hub.state()) if self._authed() else self._json({"error": "auth"}, 401)
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            if not self._ok() or not self._authed():
                return self._json({"error": "auth"}, 401)
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(min(n, 25_000_000))
            u = urlparse(self.path).path
            try:
                if u == "/api/chat":
                    text = json.loads(raw)["text"]
                    return self._json({"reply": hub.ask(text)})
                if u == "/api/action":
                    return self._json(hub.action(json.loads(raw)))
                if u == "/api/stt":
                    if not speech.stt_available():
                        return self._json({"error": "faster-whisper not installed"}, 501)
                    return self._json({"text": speech.transcribe_bytes(hub.cfg, raw)})
                if u == "/api/tts":
                    wav = speech.synthesize_wav(hub.cfg, json.loads(raw)["text"])
                    return self._send(200, wav, "audio/wav") if wav else self._send(204, b"")
            except Exception as e:  # noqa: BLE001
                return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            self._json({"error": "not found"}, 404)

    return H


def serve(con, cfg: Config, brain_ctx, open_browser: bool = True, routines: bool = True) -> None:
    hub = Hub(con, cfg, brain_ctx)
    srv = ThreadingHTTPServer((cfg.dash_host, cfg.dash_port), make_handler(hub))
    url = f"http://{'127.0.0.1' if cfg.dash_host in ('0.0.0.0', '') else cfg.dash_host}:{cfg.dash_port}/?token={hub.token}"
    print(f"Jarvis HUD: {url}")
    if routines and cfg.routines:
        asyncio.run_coroutine_threadsafe(_sched(con, cfg, hub), hub.loop)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


async def _sched(con, cfg, hub: Hub):
    """Routines + dispatch inside the same process, using the hub's already-running brain."""
    from datetime import datetime
    fired: set = set()
    channel = make_channel(cfg)
    while True:
        now = datetime.now()
        for r in cfg.routines:
            key = (now.strftime("%Y-%m-%d"), r["name"])
            if r["at"] == now.strftime("%H:%M") and key not in fired and not sv.is_halted(con):
                fired.add(key)
                activity.emit("routine", r["name"], "scheduler")
                try:
                    await hub.brain.ask(r["prompt"])
                except Exception as e:  # noqa: BLE001
                    sv.log(con, "scheduler", "routine_failed", "", None, f"{r['name']}: {e}", ok=False)
        await asyncio.get_running_loop().run_in_executor(None, sv.dispatch_due, con, cfg, channel)
        await asyncio.sleep(30)
