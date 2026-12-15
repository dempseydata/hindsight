"""Dev-only launcher (ADR-0047 §9): serves the synthetic fixture store for
the floor harness. Never shipped, never run by the plugin.

  python3 harness/serve_fixture.py [full|full-breakage|flags|no-backlog|empty]

Builds the store in a temp dir, prints the base URL as its first line, and
serves until killed. test_helpers pins the time zone at import; the house
master is the store's own, never the operator's. serve.py gains no flags.
"""
import signal
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cli"))
import how  # noqa: E402
import serve  # noqa: E402
from test_helpers import build_empty_store, build_fixture_store  # noqa: E402 — pins TZ

store = (sys.argv[1:] or ["full"])[0]
signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))   # kill() unwinds, so the temp dir goes
with tempfile.TemporaryDirectory() as tmp:
    if store == "empty":
        db, projects = build_empty_store(Path(tmp)), tmp
    elif store in ("full", "full-breakage", "flags", "no-backlog"):
        db, projects, how.USER_CLAUDE_MD = build_fixture_store(
            Path(tmp), backlog=store != "no-backlog", breakage=store == "full-breakage", flags=store == "flags")
    else:
        sys.exit(f"unknown store {store!r}: full, full-breakage, flags, no-backlog or empty")
    server = serve.make_server(0, db, projects)
    server.RequestHandlerClass.log_message = lambda *a: None   # quiet: its access lines would go to stderr
    print(f"http://127.0.0.1:{server.server_address[1]}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
