"""`jarvis` command. `jarvis` alone (or `jarvis chat`) opens the conversation."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from . import config as C, db, services as sv
from .report import daily_report, render


def _ctx():
    cfg = C.load()
    return db.connect(cfg.db_path), cfg


def _ids(xs):
    return [int(x) for x in xs]


async def _chat(con, cfg, speak: bool):
    from .brain import make_brain
    from .voice import speak as say
    print("Jarvis online. Ctrl-D to exit. (try: did you reach out today?)")
    async with make_brain(con, cfg) as j:
        # Proactive greeting = the deterministic report, before any model call.
        print("\n" + render(daily_report(con, cfg)) + "\n")
        while True:
            try:
                line = await asyncio.get_running_loop().run_in_executor(None, lambda: input("you> "))
            except EOFError:
                break
            if not line.strip():
                continue
            out = await j.ask(line)
            print(f"\njarvis> {out}\n")
            if speak:
                say(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="jarvis")
    s = p.add_subparsers(dest="cmd")
    c = s.add_parser("chat"); c.add_argument("--voice", action="store_true", help="speak replies (ElevenLabs)")
    a = s.add_parser("ask"); a.add_argument("prompt", nargs="+")
    s.add_parser("report")
    s.add_parser("queue")
    for n in ("approve", "reject", "sent"):
        x = s.add_parser(n); x.add_argument("ids", nargs="+")
    s.add_parser("approve-all")
    ld = s.add_parser("leads"); ld.add_argument("--status")
    po = s.add_parser("posts"); po.add_argument("--status")
    pa = s.add_parser("post-approve"); pa.add_argument("id")
    pp = s.add_parser("posted"); pp.add_argument("id"); pp.add_argument("url", nargs="?", default="")
    pm = s.add_parser("post-metrics"); pm.add_argument("id"); pm.add_argument("impressions"); pm.add_argument("reactions"); pm.add_argument("comments")
    m = s.add_parser("memory"); m.add_argument("--approve", nargs="*")
    s.add_parser("halt"); s.add_parser("resume")
    s.add_parser("dispatch")
    s.add_parser("daemon")
    s.add_parser("telegram")
    sv_ = s.add_parser("serve"); sv_.add_argument("--no-open", action="store_true")
    s.add_parser("voice")
    s.add_parser("setup-voice")
    s.add_parser("doctor")
    args = p.parse_args(argv)
    con, cfg = _ctx()
    cmd = args.cmd or "chat"

    if cmd == "chat":
        asyncio.run(_chat(con, cfg, getattr(args, "voice", False)))
    elif cmd == "ask":
        from .brain import make_brain
        async def go():
            async with make_brain(con, cfg) as j:
                print(await j.ask(" ".join(args.prompt)))
        asyncio.run(go())
    elif cmd == "report":
        print(render(daily_report(con, cfg)))
    elif cmd == "queue":
        q = sv.pending_approvals(con)
        for o in q:
            print(f"#{o['id']} [{o['kind']}] {o['name']} @ {o['company']}\n  {o['body']}\n")
        print(f"{len(q)} waiting. `jarvis approve <ids>` / `jarvis approve-all` / `jarvis reject <ids>`")
    elif cmd == "approve":
        print("approved", sv.approve_outreach(con, _ids(args.ids)))
    elif cmd == "approve-all":
        print("approved", sv.approve_outreach(con, [o["id"] for o in sv.pending_approvals(con)]))
    elif cmd == "reject":
        print("rejected", sv.reject_outreach(con, _ids(args.ids)))
    elif cmd == "sent":
        print("marked sent", [i for i in _ids(args.ids) if sv.mark_sent(con, i, "manual", "human")])
    elif cmd == "leads":
        print(json.dumps(sv.list_leads(con, args.status, 100), indent=1))
    elif cmd == "posts":
        print(json.dumps(sv.list_posts(con, args.status), indent=1))
    elif cmd == "post-approve":
        print(sv.approve_post(con, int(args.id)))
    elif cmd == "posted":
        print(sv.mark_posted(con, int(args.id), args.url))
    elif cmd == "post-metrics":
        sv.record_post_metrics(con, int(args.id), int(args.impressions), int(args.reactions), int(args.comments))
    elif cmd == "memory":
        if args.approve:
            print("approved", sv.approve_memory(con, _ids(args.approve)))
        for r in con.execute("SELECT id,kind,content,approved FROM memory ORDER BY id DESC LIMIT 30"):
            print(f"#{r['id']} {'OK ' if r['approved'] else 'PENDING'} [{r['kind']}] {r['content']}")
    elif cmd == "halt":
        sv.set_halt(con, True); print("Kill switch ON")
    elif cmd == "resume":
        sv.set_halt(con, False); print("Kill switch OFF")
    elif cmd == "dispatch":
        from .channels import make
        print(sv.dispatch_due(con, cfg, make(cfg)))
    elif cmd == "daemon":
        from . import scheduler
        notify = lambda t: print(t, flush=True)  # noqa: E731
        asyncio.run(scheduler.run(con, cfg, notify))
    elif cmd == "telegram":
        from .brain import make_brain
        from .interfaces.telegram import Telegram
        from . import scheduler
        tg = Telegram(cfg)
        async def go():
            async with make_brain(con, cfg) as j:
                await asyncio.gather(tg.serve(con, j), scheduler.run(con, cfg, tg.send))
        asyncio.run(go())
    elif cmd == "serve":
        from .brain import make_brain
        from .server import serve
        serve(con, cfg, make_brain(con, cfg), open_browser=not args.no_open)
    elif cmd == "voice":
        from .brain import make_brain
        from . import voice_loop
        async def go():
            async with make_brain(con, cfg) as j:
                await voice_loop.run(con, cfg, j)
        asyncio.run(go())
    elif cmd == "setup-voice":
        from . import speech
        print("voice model:", "ok" if speech.tts_available(cfg) or speech.download_voice(cfg) else "FAILED (check network)")
    elif cmd == "doctor":
        from .doctor import run as doctor
        return doctor(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
