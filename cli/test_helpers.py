"""Shared fixtures for the cli/ seam tests (ticket #82): transcript
builders, canned model outputs, the replay stub and store-query helpers.

Imported by test_analyze, test_substrate, test_sunk_cost and
test_import_backfill. The TZ pin runs at import time: day buckets are the
operator's local day (ADR-0014), so fixtures need a pinned zone or they
assert whatever the runner's clock says.
"""
import contextlib
import io
import json
import os
import sqlite3
import tempfile
import time
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

import how
from substrate import LIVE_WINDOW_S

# never the operator's real house master (#94): a CLAUDE.md that cannot exist
how.USER_CLAUDE_MD = Path(os.devnull) / "CLAUDE.md"

os.environ["TZ"] = "America/New_York"
time.tzset()
# Fixtures are dated 2026-08: past the default raw limit, so a run would
# compact them. Compaction tests set HINDSIGHT_RAW_DAYS themselves.
os.environ["HINDSIGHT_RAW_DAYS"] = "0"

SKIP_MD = "SKIP"
REFUSAL_MD = ("I'm ready to generate audit-log entries, but I don't see a"
              " session transcript to analyze.")
ENTRY_A = "### Did a thing\n- **Did:** wrote a file"
ENTRY_B = "### Did another thing\n- **Did:** wrote a second file"
MERGED_ENTRY = "### Merged session\n- **Did:** wrote two files"

# Four-turn fixture conversation — also the extract content in
# test_import_backfill's fixtures.
FIXTURE_TURNS = [
    ("user", "we removed the openspec tool and switched to using to-spec instead for all specs"),
    ("assistant", "acknowledged, done"),
    ("user", "the migration to to-spec happened because openspec overlapped with existing tooling"),
    ("assistant", "noted"),
]


def write_transcript(path, turns, date="2026-08-01T10:00:00Z", version=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, (role, text) in enumerate(turns):
        entry = {"type": role, "uuid": f"{path.stem}-{i}", "timestamp": date}
        if version:
            entry["version"] = version
        entry["message"] = ({"content": text} if role == "user"
                             else {"content": [{"type": "text", "text": text}]})
        lines.append(json.dumps(entry))
    path.write_text("\n".join(lines) + "\n")
    _backdate(path)


def _backdate(path):
    """Fixture transcripts are finished sessions: age their mtime past the
    live-session guard (ticket #29). Live-guard tests re-touch to now."""
    t = time.time() - 2 * LIVE_WINDOW_S
    os.utime(path, (t, t))


def _aged_stamp():
    t = datetime.now(timezone.utc) - timedelta(seconds=2 * LIVE_WINDOW_S)
    return t.isoformat().replace("+00:00", "Z")


def captured_earlier():
    """Fixture transcripts are finished sessions the hook captured as they
    ended: the run's own sweep stamps its captures past the what-pass live
    guard (issue #79). Live-guard tests run without it."""
    return unittest.mock.patch("capture.now", _aged_stamp)


def settle_captures(db):
    """Time passes: every captured record is older than the live guard."""
    conn = sqlite3.connect(db)
    try:
        conn.execute("UPDATE raw_records SET captured_at=?", (_aged_stamp(),))
        conn.commit()
    finally:
        conn.close()


def write_records(path, records):
    """Raw JSONL fixture — dicts are serialized, str items written verbatim
    (for malformed-line fixtures)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(r if isinstance(r, str) else json.dumps(r)
                              for r in records) + "\n")
    _backdate(path)


def rec(role, uuid, ts, content, **msg):
    """One transcript record; extra kwargs (usage, model, id) land on the
    message object, as the CLI writes them."""
    return {"type": role, "uuid": uuid, "timestamp": ts,
            "message": {"content": content, **msg}}


USAGE = {"input_tokens": 10, "output_tokens": 20,
         "cache_creation_input_tokens": 30, "cache_read_input_tokens": 40}


def big_turns(n=140, size=2000):
    """Enough content to blow through the 180K chunk cap and force a
    multi-part extract."""
    turns = []
    for i in range(n):
        role = "user" if i % 2 == 0 else "assistant"
        turns.append((role, f"turn {i} " + "x" * size))
    return turns


def run_hook(main, stdin, env=None):
    """A hook entrypoint's main(argv) in-process, as Claude Code fires it:
    `stdin` (str) on stdin, `env` over os.environ. Returns (stdout, stderr).
    The subprocess spawn is Claude Code's, not ours (#93: suite cost)."""
    with tempfile.TemporaryFile() as f, \
            unittest.mock.patch.dict(os.environ, env or {}), \
            unittest.mock.patch("sys.stdin", f), \
            contextlib.redirect_stdout(io.StringIO()) as out, \
            contextlib.redirect_stderr(io.StringIO()) as err:
        f.write(stdin.encode())
        f.seek(0)
        main([])
    return out.getvalue(), err.getvalue()


def fire_capture(db, payload):
    """Fire the capture hook (ticket #84) through its main(argv) with the
    payload on stdin, against the store at `db`, which must be named
    hindsight.db: its directory stands in for Hindsight home."""
    import capture
    assert Path(db).name == "hindsight.db"
    run_hook(capture.main, json.dumps(payload), {"HINDSIGHT_HOME": str(Path(db).parent)})


def session_start(db, transcript, cwd):
    """The capture hook's SessionStart firing for one transcript."""
    fire_capture(db, {"hook_event_name": "SessionStart", "source": "startup",
                      "transcript_path": str(transcript), "cwd": str(cwd)})


class StubRunner:
    """Replays canned model outputs in call order; an Exception instance in
    the queue is raised instead of returned. Records every prompt it saw."""

    def __init__(self, actions):
        self._it = iter(actions)
        self.calls = []

    def __call__(self, prompt):
        self.calls.append(prompt)
        action = next(self._it)
        if isinstance(action, Exception):
            raise action
        return action


class DbHelpers:
    """Store-query helpers over self.db — shared with test_import_backfill."""

    def rows(self, sql, params=()):
        conn = sqlite3.connect(self.db)
        try:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(sql, params)]
        finally:
            conn.close()

    def audit_rows(self):
        return {r["session_id"]: r for r in self.rows("SELECT * FROM audit")}

    def session_statuses(self):
        conn = sqlite3.connect(self.db)
        try:
            return dict(conn.execute("SELECT id, status FROM sessions"))
        finally:
            conn.close()


# ---- the synthetic fixture store (ticket #167) --------------------------
# One store for the unit tests and the floor harness (ADR-0047 §1, §9): it
# holds what restyle-scenarios.md's "Test data requirements" list. Every
# name, figure and line below is invented; nothing is drawn from a session.
FIXTURE_FIRST, FIXTURE_LAST = "2026-03-01", "2026-08-31"   # 184 synced days:
# the 90-day window needs 180 for a whole prior window (priorWin, ui/src/lib/filter.ts)
FIXTURE_OTEL_FROM = "2026-04-01"   # March is pre-capture: transcript tokens only
FIXTURE_HOOKS_FROM = "2026-04-15"
FIXTURE_GAP_DAY = "2026-07-15"     # inside coverage, no data at all (W14)
FIXTURE_ZERO_DAY = "2026-07-20"    # observed, zero tokens (W4)

HOUSE_STAGES = [("Ideate", "grill-me"), ("Plan", "to-spec"), ("Design", "shape"),
                ("Build", "implement"), ("Review", "code-review"),
                ("Release", "ship"), ("Learn", "retro")]
# project -> (local-process.md text or None for the house master, stages, weight)
FIXTURE_PROJECTS = {
    "atlas": (None, HOUSE_STAGES, 6),
    # a local process with neither Review nor Release
    "beacon": ("local", [("Ideate", "brainstorm"), ("Plan", "plan"), ("Build", "build"),
                         ("Learn", "learn")], 4),
    # more than five other stages: the ramp cycles
    "cobalt": ("local", [("Discover", "discover"), ("Frame", "frame"), ("Sketch", "sketch"),
                         ("Prototype", "prototype"), ("Test", "test"), ("Ship", "deploy"),
                         ("Measure", "measure"), ("Reflect", "reflect")], 3),
    # the case-insensitive whole-name rule; "Code review" is never observed
    "delta": ("local", [("Plan", "outline"), ("Build", "make"), ("REVIEW", "inspect"),
                        ("review", "audit"), ("Code review", "pr-review")], 2),
    "ember": (None, HOUSE_STAGES, 2),     # its workspace folder is gone: hidden chip
    "fjord": ("invalid", [("Build", "forge")], 2),
    "gamma": ("local", [("Build", "assemble")], 0),   # declares; only boundaries, no runs
}
FIXTURE_CONSUMERS = [  # (type, consumer, mcp tool, weight); calls placed by weight
    ("mcp", "playwright", "click", 6), ("mcp", "playwright", "navigate", 4),
    ("mcp", "github", "search", 3), ("cli", "gh", None, 5), ("cli", "git", None, 8),
    ("cli", "npm", None, 2), ("skill", "grilling", None, 2), ("skill", "tdd", None, 2),
    ("shell", "ls", None, 6), ("shell", "cat", None, 4),
    ("builtin", "Read", None, 10), ("builtin", "Edit", None, 6)]


def _declaration(stages):
    return "---\nstages:\n" + "".join(
        f"  - name: {n}\n    commands: [{c}]\n" for n, c in stages) + "---\n"


def build_empty_store(root):
    """A store with the production schema and no rows (S5)."""
    import analyze
    import listener
    db = Path(root) / "hindsight.db"
    conn = analyze.init_db(db)
    conn.executescript(listener.SCHEMA)
    conn.commit()
    conn.close()
    return db


# The *flags* store's planted error changes (spec #177; bottleneck-flag-
# scenarios.md, Test data): (consumer, project, [(day, calls, errors)]).
# Skill consumers, so no other panel moves. At 14 days the prior window is
# 08-04 – 08-17 and the current 08-18 – 08-31; at 90, 03-05 – 06-02 and
# 06-03 – 08-31. No plant has calls in both halves of the 7-day pair
# (08-18 – 08-24, 08-25 – 08-31), so none flags at 7 or 28 days.
FLAG_PLANTS = [
    ("deploy-check", "atlas", [("2026-08-12", 30, 3), ("2026-08-27", 30, 6)]),    # A: 14 days, 2× errors
    ("release-notes", "beacon", [("2026-08-12", 25, 0), ("2026-08-27", 25, 3)]),  # B: 14 days, new errors
    ("nm-ratio", "atlas", [("2026-08-12", 30, 1), ("2026-08-27", 30, 2)]),        # 1 → 2: never
    ("nm-zero", "atlas", [("2026-08-12", 25, 0), ("2026-08-27", 25, 2)]),         # 0 → 2: never
    ("nm-floor", "atlas", [("2026-08-12", 19, 2), ("2026-08-27", 20, 5)]),        # 19 prior calls: never
    ("nightly-sync", "atlas", [("2026-04-11", 40, 2), ("2026-06-20", 40, 8)]),    # 90 days only: 4× errors
]
# Its latency plants: (type, consumer, mcp tool, project, [(day, calls,
# paired, ms)]), on the same days as the error plants, no errors. New
# consumers, so no other row moves. Model opus-5's api_request durations are
# doubled from 08-18 instead: slower at 14 days, both halves alike at 7.
LATENCY_PLANTS = [
    ("mcp", "docs", "lookup", "atlas", [("2026-08-12", 30, 30, 1200), ("2026-08-27", 30, 30, 2400)]),   # slower
    ("cli", "make", None, "atlas", [("2026-08-12", 30, 30, 3000), ("2026-08-27", 30, 30, 1200)]),       # faster
    ("cli", "nm-samples", None, "atlas", [("2026-08-12", 29, 29, 1200), ("2026-08-27", 30, 30, 1800)]),  # 1.5×, 29 samples: never
    ("cli", "nm-unpaired", None, "atlas", [("2026-08-12", 40, 25, 1200), ("2026-08-27", 40, 40, 2400)]),  # 25 paired: never
    ("cli", "bench", None, "atlas", [("2026-04-11", 30, 30, 1200), ("2026-06-20", 30, 30, 2400)]),      # 90 days only: slower
    ("mcp", "docs", "search", "atlas", [("2026-04-11", 30, 30, 1200), ("2026-06-20", 30, 30, 2400)]),   # 90 days only: slower
]

# Its MCP connection plants: (server, [(day, status, events)]), on atlas
# sessions. Each server's current failures straddle the 7-day pair's halves
# (08-20 | 08-27) so none flags at 7 days; at 28 every prior failure is
# current, so ledger, vault and nm-flaky read new failures there.
CONN_PLANTS = [
    ("ledger", [("2026-08-20", "failed", 2), ("2026-08-27", "failed", 1)]),            # 0 → 3: new failures
    ("vault", [("2026-08-12", "failed", 2), ("2026-08-20", "failed", 3),
               ("2026-08-27", "failed", 2)]),                                            # 2 → 5: 2.5× failures
    ("nm-flaky", [("2026-08-12", "failed", 1), ("2026-08-20", "failed", 1),
                  ("2026-08-27", "failed", 1)]),                                         # 1 → 2: never
    ("nm-closes", [("2026-08-12", "connected", 2), ("2026-08-20", "connected", 1),
                   ("2026-08-27", "connected", 1), ("2026-08-27", "disconnected", 40)]),  # disconnects: never
]

# Its token plants: each OTel api_request token count from 08-18 times its
# factor, set against the store's own 14-day movement (input −11%, output
# +20%, cache read −0%) so the cards read input +40% (never), output +60%
# and cache read +80%; the numeral +74% with cache reads shown, +14% hidden.
TOKEN_PLANTS = {"input_tokens": 1.57, "output_tokens": 1.33, "cache_read_tokens": 1.81}


def _plant_flags(conn, sessions):
    """The *flags* store's error plants, each call on one session of its
    project and day, paired, an error carrying its text (ADR-0027); then its
    latency plants, an unpaired call with no result and no error flag."""
    sid_of = {(p, d): s for s, p, d in reversed(sessions)}   # each (project, day)'s first session
    lat = []
    for ty, c, mt, p, days in LATENCY_PLANTS:
        for day, n, paired, ms in days:
            at = datetime.fromisoformat(f"{day}T16:00:00")
            res = (at + timedelta(milliseconds=ms)).isoformat(timespec="milliseconds") + "Z"
            lat += [(sid_of[p, day], f"tu-{c}-{day}-{x}", f"mcp__{c}__{mt}" if mt else "Bash", f"{day}T16:00:00Z",
                     res if x < paired else None, ty, c, mt, 0 if x < paired else None) for x in range(n)]
    conn.executemany("INSERT INTO tool_events (session_id, tool_use_id, name, at, result_at,"
                     " consumer_type, consumer, mcp_tool, is_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", lat)
    conn.execute("UPDATE otel_events SET attributes = json_set(attributes, '$.duration_ms',"
                 " json_extract(attributes, '$.duration_ms') * 2) WHERE event_name = 'api_request'"
                 " AND json_extract(attributes, '$.model') = 'claude-opus-5' AND timestamp >= '2026-08-18'")
    # the token plants, every api_request from 08-18 alike, so the 7-day pair's halves keep their ratio
    conn.execute("UPDATE otel_events SET attributes = json_set(attributes, "
                 + ", ".join(f"'$.{k}', CAST(json_extract(attributes, '$.{k}') * {x} AS INTEGER)"
                             for k, x in TOKEN_PLANTS.items())
                 + ") WHERE event_name = 'api_request' AND timestamp >= '2026-08-18'")
    rows = []
    for c, p, days in FLAG_PLANTS:
        for day, n, e in days:
            sid = next(s for s, sp, d in sessions if sp == p and d == day)
            rows += [(sid, f"tu-{c}-{day}-{x}", "Skill", f"{day}T16:00:00Z", f"{day}T16:00:01Z",
                      "skill", c, int(x < e), f"Exit code 1\nerror: {c} target unreachable" if x < e else None)
                     for x in range(n)]
    conn.executemany("INSERT INTO tool_events (session_id, tool_use_id, name, at, result_at,"
                     " consumer_type, consumer, is_error, error_text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.executemany("INSERT INTO otel_events (event_name, session_id, timestamp, attributes)"
                     " VALUES ('mcp_server_connection', ?, ?, ?)", [
                         (sid_of["atlas", day], f"{day}T16:00:00Z", json.dumps(
                             {"server_name": srv, "status": st, "duration_ms": 40}))
                         for srv, days in CONN_PLANTS for day, st, n in days for _ in range(n)])


def build_fixture_store(root, backlog=True, breakage=False, flags=False):
    """Build the synthetic store under root -> (db, projects_dir, claude_md).
    claude_md points at the store's own house master (seven stages); a caller
    sets how.USER_CLAUDE_MD to it. backlog=False analyses every session, so
    the analysis backlog is empty (W6). breakage=True adds one open breakage,
    so every old view renders its banner (S4); off by default, as the floor
    is measured without a transient banner. flags=True makes the *flags*
    store; off, the store is byte-identical to before it existed. It adds
    FLAG_PLANTS (error flags at 14 days; nightly-sync at 90 only), then
    LATENCY_PLANTS (docs/lookup slower and make faster at 14 days; bench and
    docs/search slower at 90 only; nm-samples and nm-unpaired never), and
    doubles opus-5's api_request durations from 08-18 (slower at 14 days;
    no baseline at 90, its prior window starting before OTEL coverage), then
    CONN_PLANTS (ledger new failures and vault 2.5× failures at 14 days, both
    with nm-flaky new failures at 28; nm-closes never; no baseline at 90),
    then TOKEN_PLANTS (output, cache read and the numeral at 14 days, the
    numeral not with cache reads hidden; input never; no baseline at 90)."""
    import random
    root = Path(root)
    rnd = random.Random(167)
    db = build_empty_store(root)
    projects_dir, house = root / "projects", root / "house"
    house.mkdir(parents=True)
    (house / "my-process.md").write_text(_declaration(HOUSE_STAGES))
    claude_md = house / "CLAUDE.md"
    claude_md.write_text("# Fixture\n\n## Process\nThe house process is `my-process.md`.\n")
    for p, (kind, stages, _) in FIXTURE_PROJECTS.items():
        if p == "ember":
            continue
        (projects_dir / p).mkdir(parents=True)
        if kind == "local":
            (projects_dir / p / "local-process.md").write_text(_declaration(stages))
        elif kind == "invalid":
            (projects_dir / p / "local-process.md").write_text(
                "---\nstages:\n  - name: Build\n    tools: [forge]\n---\n")

    conn = sqlite3.connect(db)
    day0 = datetime.fromisoformat(FIXTURE_FIRST)
    n_days = (datetime.fromisoformat(FIXTURE_LAST) - day0).days + 1
    weighted = [p for p, (_, _, w) in FIXTURE_PROJECTS.items() for _ in range(w)]
    consumers = [c for c in FIXTURE_CONSUMERS for _ in range(c[3])]
    sessions, usage, otel, tools, grains, audit, subs = [], [], [], [], [], [], []
    k = 0
    for i in range(n_days):
        day = (day0 + timedelta(days=i)).date().isoformat()
        if day == FIXTURE_GAP_DAY:
            continue
        for j in range(1 + (i * 7 + 3) % 3):   # 1-3 sessions a day
            k += 1
            sid = f"fx{k:04d}"
            p = weighted[(i * 5 + j * 3) % len(weighted)]
            if day == FIXTURE_ZERO_DAY:
                p = "atlas"
            elif k % 150 == 0:
                p = "-private-tmp-scratch"   # a path: never a chip
            elif k % 120 == 0:
                p = "gamma"                  # low volume: the chip tail
            stored = p
            if k == 40:
                stored = "atlas--claude-worktrees-spike"   # one worktree session
            sessions.append((sid, stored, day))
            zero = day == FIXTURE_ZERO_DAY
            for m in range(2 + k % 3):   # messages, 11:00 local onwards
                at = f"{day}T{15 + m}:{(k * 7) % 60:02d}:00Z"
                t = [0, 0, 0, 0] if zero else [rnd.randint(200, 4000), rnd.randint(300, 6000),
                                              rnd.randint(1000, 30000), rnd.randint(20000, 400000)]
                model = "claude-opus-5" if (k + m) % 3 else "claude-sonnet-5"
                agent = "ag1" if k % 17 == 0 and m == 1 else None
                mid = f"msg-{sid}-{m}"
                usage.append((sid, agent, mid, at, model, *t, "v1" if day < FIXTURE_OTEL_FROM else "raw"))
                if day >= FIXTURE_OTEL_FROM:
                    otel.append(("api_request", sid, at, json.dumps({
                        "model": model, "input_tokens": t[0], "output_tokens": t[1],
                        "cache_creation_tokens": t[2], "cache_read_tokens": t[3],
                        "duration_ms": 800 + (k * 37 + m * 11) % 9000, "session.id": sid,
                        **({"agent_id": agent} if agent else {})})))
                if zero or p == "gamma":   # gamma's trail stays boundaries alone
                    continue
                for n in range(2):   # tool calls in this message
                    ty, c, mt, _ = consumers[(k * 3 + m * 5 + n) % len(consumers)]
                    err = 1 if (k + m + n) % 23 == 0 and ty in ("mcp", "cli") else 0
                    paired = (k + n) % 29 != 0
                    name = {"mcp": f"mcp__{c}__{mt}", "cli": "Bash", "shell": "Bash",
                            "skill": "Skill", "builtin": c}[ty]
                    text = ("### Error\nTimeout 5000ms exceeded waiting for element" if ty == "mcp"
                            else "Exit code 1\nerror: pathspec 'nope' did not match") if err else None
                    tools.append((sid, f"tu-{sid}-{m}-{n}", name, at,
                                  f"{day}T{15 + m}:{(k * 7) % 60:02d}:0{1 + n}Z" if paired else None,
                                  mid, ty, c, mt, err if paired else None, text))
            if k % 17 == 0:
                subs.append((sid, "ag1", "x", 1))
            # the trail: a stage's command three times, walking the declaration over the weeks
            stages = FIXTURE_PROJECTS.get(p, (None, [("", "scratch")]))[1]
            if p == "gamma":
                grains.append((sid, "/clear", f"{day}T14:00:00Z"))
            else:
                name = stages[(i // 9) % len(stages)][1]
                if p == "atlas" and i % 11 == 0:
                    name = "tidy"   # off-script: no stage declares it
                if p == "delta" and name == "pr-review":
                    name = "inspect"   # Code review stays unobserved
                grains.append((sid, "/clear", f"{day}T14:30:00Z"))   # a session boundary
                if k != 341:   # the write-only session: no skills or commands
                    grains += [(sid, f"/{name}", f"{day}T14:4{x}:00Z") for x in range(3)]
            # status and entry
            pending = backlog and day > "2026-08-27"
            if k == 3:
                conn.execute("INSERT INTO sessions (id, project, transcript_path, date, status)"
                             " VALUES (?, ?, 'x', ?, 'lost')", (sid, stored, day))
                sessions.pop()
            elif k == 7:
                conn.execute("INSERT INTO sessions (id, project, transcript_path, date, status)"
                             " VALUES (?, ?, 'x', ?, 'empty')", (sid, stored, day))
                sessions.pop()
            elif pending:
                pass
            elif k % 13 == 0:
                audit.append((sid, stored, 1, None, None))   # trivial: SKIP
            elif k == 11:
                audit.append((sid, stored, 0, "I'm ready to help, but I don't see a transcript.", None))
            else:
                n_did = 1 + k % 4
                audit.append((sid, stored, 0, f"### Fixture work item {k} on {p}\n- **Did:**\n"
                              + "".join(f"  - step {x + 1} of item {k}\n" for x in range(n_did))
                              + ("- **Decided:**\n  - chose option A\n" if k % 3 else ""),
                              1 if k % 19 == 0 else None))
    conn.executemany("INSERT INTO sessions (id, project, transcript_path, date, status)"
                     " VALUES (?, ?, 'x', ?, 'done')", sessions)
    conn.executemany("INSERT INTO usage (session_id, agent_id, message_id, at, model, input_tokens,"
                     " output_tokens, cache_creation_input_tokens, cache_read_input_tokens,"
                     " provenance) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", usage)
    conn.executemany("INSERT INTO subagent_transcripts VALUES (?, ?, ?, ?)", subs)
    conn.executemany("INSERT INTO tool_events (session_id, tool_use_id, name, at, result_at,"
                     " message_id, consumer_type, consumer, mcp_tool, is_error, error_text)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", tools)
    # R6's league floor: one consumer at 4 all-time calls, one at 5
    for c, n in (("four-calls", 4), ("five-calls", 5)):
        conn.executemany("INSERT INTO tool_events (session_id, tool_use_id, name, at, result_at,"
                         " consumer_type, consumer, is_error) VALUES (?, ?, 'Bash', ?, ?, 'cli', ?, 0)",
                         [(sessions[-20 - x][0], f"tu-{c}-{x}", f"{sessions[-20 - x][2]}T16:00:00Z",
                           f"{sessions[-20 - x][2]}T16:00:01Z", c) for x in range(n)])
    conn.executemany("INSERT INTO command_grains (session_id, command, at) VALUES (?, ?, ?)", grains)
    conn.executemany("INSERT INTO audit VALUES (?, ?, ?, ?, 'what-v1', 'fixture-model', ?)", audit)
    conn.execute("UPDATE sessions SET status = 'pending' WHERE id NOT IN"
                 " (SELECT session_id FROM audit) AND status = 'done'")
    # its edits are one off-script write path (#194)
    conn.execute("UPDATE tool_events SET file_path = ? WHERE session_id = 'fx0341' AND name = 'Edit'",
                 (str(projects_dir / "atlas" / "notes" / "scratch.md"),))
    if breakage:
        conn.execute("INSERT INTO breakage (at, tier, condition, old_version, new_version, key,"
                     " old_share, new_share, since) VALUES ('2026-08-30T07:00:00Z', 'problem', 1,"
                     " '9.1.0', '9.2.0', 'assistant.message.usage.fixture_key', 0.9, 0.4, '2026-08-29')")
    # OTel beyond tokens: retries, MCP connection health, hook timing
    for i, (sid, _, day) in enumerate(s for s in sessions if s[2] >= FIXTURE_OTEL_FROM):
        if i % 9 == 0:
            otel.append(("api_error", sid, f"{day}T15:30:00Z", json.dumps(
                {"model": "claude-opus-5", "status_code": 429, "attempt": 1, "session.id": sid})))
        if i % 40 == 0:
            otel.append(("api_retries_exhausted", sid, f"{day}T15:31:00Z", json.dumps(
                {"model": "claude-opus-5", "status_code": 529, "total_attempts": 11,
                 "total_retry_duration_ms": 120000 + i, "session.id": sid})))
        otel.append(("mcp_server_connection", sid, f"{day}T14:59:00Z", json.dumps(
            {"server_name": "plugin:playwright" if i % 2 else "github",
             "status": "failed" if i % 15 == 0 else "connected", "duration_ms": 20 + i % 90})))
        if day >= FIXTURE_HOOKS_FROM:
            otel.append(("hook_execution_complete", sid, f"{day}T18:00:00Z", json.dumps(
                {"hook_event": ("Stop", "SessionStart", "PreToolUse")[i % 3],
                 "total_duration_ms": 40 + i % 200})))
    conn.executemany("INSERT INTO otel_events (event_name, session_id, timestamp, attributes)"
                     " VALUES (?, ?, ?, ?)", otel)
    if flags:
        _plant_flags(conn, sessions)
    conn.executemany("INSERT INTO sunk_cost VALUES (?, ?, ?, ?, 'p', ?)", [
        (None, "claude-md", None, "~/.claude/CLAUDE.md", 900),
        (None, "skill", "toolkit", "grilling", 400), ("atlas", "skill", None, "tdd", 650),
        ("atlas", "command", None, "ship", 120), (None, "mcp", None, "playwright", 2100),
        ("beacon", "claude-md", None, "CLAUDE.md", 300)])
    conn.executemany("INSERT INTO project_presence (folder_identity, name, first_seen, last_seen,"
                     " present) VALUES (NULL, ?, '2026-08-31T07:00:00Z', '2026-08-31T07:00:00Z', ?)",
                     [(p, int(p != "ember")) for p in FIXTURE_PROJECTS])
    # narratives: atlas valid but stale (its hash is no ledger's) with a
    # superseded item; beacon's breaks the status-v2 contract (no Now group)
    conn.executemany("INSERT INTO status_narrative VALUES (?, 'stale-hash', ?, 'status-v2',"
                     " 'fixture-model', '2026-08-20T07:00:00Z')", [
        ("atlas", json.dumps({"Standing": ["Fixture pipeline shipped (Jun 3)",
                                           "Reader view live (Jul 9)", "Exports settled (Aug 2)"],
                              "Superseded": ["Batch export (Jun 1) → streamed export (Jul 2)"],
                              "Now": ["Learn, since Aug 25: retro"]})),
        ("beacon", json.dumps({"Standing": ["Only one group"]}))])
    conn.commit()
    conn.close()
    return db, projects_dir, claude_md
