"""Tests for the on-demand foreground server (ticket #44).

External behaviour at the HTTP boundary plus the chip policy: GET pages
from a server on an ephemeral port over a fixture DB, assert the chrome
data and the read-only guarantee.
"""
import contextlib
import http.client
import io
import json
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import analyze
import listener
import serve
import test_helpers  # noqa: F401 — the house-master guard (#94)

# Day buckets are the operator's local day (ADR-0014), so the fixtures
# need a pinned zone or they assert whatever the runner's clock says.
os.environ["TZ"] = "America/New_York"
time.tzset()


def fixture_db(path):
    """The real schemas — analyze.init_db plus the listener's otel tables —
    so the fixture can't drift from production DDL (ticket #50)."""
    conn = analyze.init_db(path)
    conn.executescript(listener.SCHEMA)
    sessions = [
        ("s1", "big", "2026-08-01"), ("s2", "big", "2026-08-03"),
        ("s3", "small", "2026-08-02"),
        # ledger-heavy, transcripts pruned: sessions but no usage rows
        ("s4", "pruned", "2026-08-02"), ("s5", "pruned", "2026-08-04"),
        # scratch path: heavy but never a chip
        ("s6", "-private-tmp-scratch", "2026-08-04"),
        # synced but not yet analyzed: no audit row
        ("s7", "big", "2026-08-05"),
    ]
    conn.executemany("INSERT INTO sessions (id, project, transcript_path,"
                     " date, status) VALUES (?, ?, 'x', ?, 'done')", sessions)
    # transcript pruned before it was ever extracted (ticket #78)
    conn.execute("INSERT INTO sessions (id, project, transcript_path, date,"
                 " status) VALUES ('s8', 'pruned', 'x', '2026-08-03', 'lost')")
    # extractor found nothing (#2): no audit row, but not pending either
    conn.execute("INSERT INTO sessions (id, project, transcript_path, date,"
                 " status) VALUES ('s9', 'big', 'x', '2026-08-05', 'empty')")
    usage = [
        ("s1", "m1", "2026-08-01T10:00:00Z", 1000, 200, 50, 90000),
        ("s1", "m1b", "2026-08-01T11:00:00Z", 500, 100, 0, 10000),
        ("s2", "m2", "2026-08-03T10:00:00Z", 2000, 300, 60, 80000),
        # s2 crossing midnight: usage past MAX(sessions.date) (ticket #50)
        ("s2", "m2b", "2026-08-06T12:00:00Z", 100, 10, 0, 0),
        ("s3", "m3", "2026-08-02T10:00:00Z", 10, 5, 0, 100),
        # s3's evening session: 01:00Z is the operator's previous day
        # (ticket #74) — the row that separates local bucketing from a
        # raw UTC slice
        ("s3", "m3b", "2026-08-03T01:00:00Z", 100, 10, 0, 0),
        ("s6", "m6", "2026-08-04T10:00:00Z", 5000, 500, 0, 200000),
    ]
    conn.executemany("""INSERT INTO usage (session_id, message_id, at,
        input_tokens, output_tokens, cache_creation_input_tokens,
        cache_read_input_tokens) VALUES (?, ?, ?, ?, ?, ?, ?)""", usage)
    # s1 spawned one subagent (issue #13): its usage files under s1 with the
    # agent id on the row, and the transcript is recorded against s1
    conn.execute("""INSERT INTO usage (session_id, message_id, at, input_tokens,
        output_tokens, cache_creation_input_tokens, cache_read_input_tokens,
        agent_id) VALUES ('s1', 'ms', '2026-08-01T10:30:00Z', 100, 0, 0, 0, 'ag1')""")
    conn.execute("INSERT INTO subagent_transcripts (session_id, agent_id, path,"
                 " size) VALUES ('s1', 'ag1', 'x', 1)")
    tool_events = [
        # cli call in m1, paired 2s later, ok
        ("s1", "t1", "Bash", "2026-08-01T10:00:00Z", "2026-08-01T10:00:02Z",
         "m1", "cli", "gh", None, 0),
        # mcp call in m1, errored
        ("s1", "t2", "mcp__srv__do", "2026-08-01T10:00:03Z",
         "2026-08-01T10:00:04Z", "m1", "mcp", "srv", "do", 1),
        # skill call never paired: is_error NULL = unknown, no duration
        ("s1", "t3", "Skill", "2026-08-01T11:00:00Z", None,
         "mx", "skill", "grilling", None, None),
        # pruned-transcript row: no grains at all — unknown, not zero
        ("s2", "t4", "Bash", "2026-08-03T10:00:00Z", None,
         None, None, None, None, None),
    ]
    conn.executemany("""INSERT INTO tool_events (session_id, tool_use_id,
        name, at, result_at, message_id, consumer_type, consumer, mcp_tool,
        is_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", tool_events)
    # ADR-0027: failed calls with their result text, one per real header
    # shape (synthetic strings shaped like the corpus — public repo). t2
    # above is the pruned case: is_error=1, error_text NULL.
    errors = [
        ("t5", "mcp__brw__click", "mcp", "brw", "click",
         "### Error\nTimeout 5000ms exceeded while waiting for element"),
        ("t6", "Bash", "cli", "python3", None,
         "Exit code 1\nTraceback (most recent call last):\n"
         '  File "x.py", line 1, in <module>\n'
         "sqlite3.OperationalError: database is locked\n"),
        ("t7", "Skill", "skill", "foo", None,
         "<tool_use_error>Unknown skill: foo</tool_use_error>"),
        ("t8", "Bash", "shell", "bash", None,
         "Exit code 2\nbash: line 1: ${x:y}: bad substitution"),
        ("t9", "mcp__brw__sel", "mcp", "brw", "sel", "### Error"),
    ]
    conn.executemany("""INSERT INTO tool_events (session_id, tool_use_id,
        name, at, result_at, message_id, consumer_type, consumer, mcp_tool,
        is_error, error_text) VALUES ('s3', ?, ?, '2026-08-03T10:01:00Z',
        '2026-08-03T10:01:01Z', NULL, ?, ?, ?, 1, ?)""", errors)
    otel = [
        # latency only, on a session sync never saw: an api_request on s1
        # would make OTel its token source (#90)
        ("api_request", "u1", "2026-08-03T09:00:00Z",
         '{"model": "claude-sonnet-5", "duration_ms": "1500",'
         ' "session.id": "u1"}'),
        # v1's self-instrumentation row: stored, never read (#90)
        ("hindsight.hook", "s1", "2026-08-03T09:00:00Z",
         '{"hook.event": "Stop", "hook.cpu_ms": 80.5,'
         ' "hook.duration_ms": 1.2}'),
        ("hook_execution_complete", "s1", "2026-08-04T09:00:00Z",
         '{"hook_event": "Stop", "total_duration_ms": 80}'),
        # reliability panel (#14): two retries and one exhaustion on s1 —
        # the CLI stringifies numbers on some paths, so one of each shape
        ("api_error", "s1", "2026-08-03T09:00:01Z",
         '{"model": "claude-sonnet-5", "status_code": 429, "attempt": 1,'
         ' "session.id": "s1"}'),
        ("api_error", "s1", "2026-08-03T09:00:02Z",
         '{"model": "claude-sonnet-5", "status_code": "429", "attempt": "2",'
         ' "session.id": "s1"}'),
        ("api_retries_exhausted", "s1", "2026-08-03T09:00:03Z",
         '{"model": "claude-sonnet-5", "status_code": 529, "total_attempts": 11,'
         ' "total_retry_duration_ms": "273269", "session.id": "s1"}'),
        # one server: a failure and a connection in the same session
        ("mcp_server_connection", "s1", "2026-08-03T09:00:00Z",
         '{"server_name": "plugin:gh", "status": "failed", "duration_ms": "12"}'),
        ("mcp_server_connection", "s3", "2026-08-03T10:00:00Z",
         '{"server_name": "plugin:gh", "status": "connected", "duration_ms": 30}'),
        # self-excluded analysis session (x1): must not render. A session
        # OTEL saw but sync never did (u1): kept, project unknown
        ("api_error", "x1", "2026-08-03T09:00:00Z",
         '{"model": "claude-haiku-4-5-20251001", "status_code": 429}'),
        ("mcp_server_connection", "x1", "2026-08-03T09:00:00Z",
         '{"server_name": "plugin:gh", "status": "failed"}'),
        ("mcp_server_connection", "u1", "2026-08-03T11:00:00Z",
         '{"server_name": "plugin:gh", "status": "failed"}'),
    ]
    conn.executemany("""INSERT INTO otel_events (event_name, session_id,
        timestamp, attributes) VALUES (?, ?, ?, ?)""", otel)
    conn.execute("INSERT INTO excluded_sessions VALUES ('x1')")
    sunk = [
        (None, "claude-md", None, "~/.claude/CLAUDE.md", "p", 300),
        ("big", "skill", "plug", "sk", "p", 1000),
        ("big", "command", None, "cmd", "p", 50),
    ]
    conn.executemany("INSERT INTO sunk_cost VALUES (?, ?, ?, ?, ?, ?)", sunk)
    audit = [
        ("s1", "big", "2026-08-01", 0,
         "### Shipped the widget\n- **Did:**\n  - Built it\n  - Tested it\n"
         "- **Decided:**\n  - Ship on Friday", 2),
        ("s2", "big", "2026-08-03", 1, None, None),          # SKIP
        ("s3", "small", "2026-08-02", 0,
         "I'm ready to help, but I don't see a transcript. <!--<script>", None),  # #38 row
        ("s4", "pruned", "2026-08-02", 0,
         "### Paragraph entry\n\n**Did:** Read a; wrote b; shipped c.", None),
        ("s5", "pruned", "2026-08-04", 1, None, None),
        ("s6", "-private-tmp-scratch", "2026-08-04", 1, None, None),
    ]
    conn.executemany("""INSERT INTO audit VALUES (?, ?, ?, ?, 'what-v1',
        'test-model', ?)""", [(a[0], a[1], *a[3:]) for a in audit])  # no audit.date (#86)
    # how-view (ticket #65): "big" declares and has a stored narrative whose
    # hash will not match the live ledger (stale); "small" declares an
    # invalid fence; "pruned" declares nothing and must not be selectable
    conn.executemany("INSERT INTO command_grains (session_id, command, at)"
                     " VALUES (?, ?, ?)", [
        ("s1", "/clear", "2026-08-01T08:59:00Z"),    # a session boundary (#70)
        ("s1", "/grill-me", "2026-08-01T09:00:00Z"),
        ("s1", "/grill-me", "2026-08-01T09:30:00Z"),
        ("s1", "/grill-me", "2026-08-01T09:45:00Z"),
        ("s2", "/implement", "2026-08-03T10:00:00Z"),
        ("s2", "/implement", "2026-08-03T10:30:00Z"),
        ("s2", "/implement", "2026-08-03T10:45:00Z"),
        ("s3", "/implement", "2026-08-02T10:00:00Z")])
    conn.execute("INSERT INTO status_narrative VALUES ('big', 'oldhash',"
                 " ?, 'status-v1', 'test-model', '2026-08-05T00:00:00Z')",
                 ('{"Built": ["Widget shipped — Aug 1"], "Reversed": [],'
                  ' "Now": ["Build, since Aug 3: widget"]}',))
    # Presence as the last analysis run observed it (ticket #57, ADR-0009):
    # `pruned` is a chip whose folder is gone, so it hides; the scratch dir is
    # gone too but never held a chip, so it must not reach the hidden count.
    conn.executemany(
        "INSERT INTO project_presence (folder_identity, name, first_seen,"
        " last_seen, present) VALUES (NULL, ?, '2026-08-05T00:00:00Z',"
        " '2026-08-05T00:00:00Z', ?)",
        [("small", 1), ("pruned", 0), ("-private-tmp-scratch", 0)])
    # `big` was renamed from `old-big` (ticket #6, ADR-0018): one identity,
    # two names in the history; s1 wrote a file under the old root
    conn.executemany(
        "INSERT INTO project_presence (folder_identity, name, first_seen,"
        " last_seen, present) VALUES (7, ?, ?, '2026-08-05T00:00:00Z', ?)",
        [("old-big", "2026-07-01T00:00:00Z", 0), ("big", "2026-08-05T00:00:00Z", 1)])
    conn.execute("UPDATE sessions SET folder_identity = 7 WHERE project = 'big'")
    # breakage (issue #15): one open problem row, one acknowledged
    conn.executemany(
        "INSERT INTO breakage (at, tier, condition, old_version, new_version,"
        " key, old_share, new_share, since, acknowledged_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [("2026-08-05T03:00:00Z", "problem", 1, "2.1.1", "2.1.2",
          "assistant.message.usage", 1.0, 0.12, "2026-08-04", None),
         ("2026-08-04T03:00:00Z", "informational", 2, "2.1.0", "2.1.1",
          "user.effort", 0.0, 0.98, "2026-08-02", "2026-08-04T09:00:00Z")])
    conn.execute("INSERT INTO tool_events (session_id, name, at, file_path,"
                 " consumer_type, consumer) VALUES ('s1', 'Write',"
                 " '2026-08-01T09:50:00Z', ?, 'builtin', 'Write')",
                 (str(Path(path).parent / "old-big" / "notes.md"),))
    # three off-script writes under .claude/ after the Build run: a run of
    # their own, the current one (issue #17)
    conn.executemany("INSERT INTO tool_events (session_id, name, at, file_path,"
                     " consumer_type, consumer) VALUES ('s2', 'Write', ?, ?,"
                     " 'builtin', 'Write')",
                     [(f"2026-08-04T1{i}:00:00Z", str(Path(path).parent / "big" / ".claude" / f))
                      for i, f in enumerate(("skills/x/SKILL.md", "agents/y.md", "my-process.md"))])
    conn.commit()
    conn.close()


DECL = "---\nstages:\n  - name: Ideate\n    commands: [grill-me]\n" \
       "  - name: Build\n    commands: [implement]\n    skills: [grilling]\n---\n"


def fixture_projects(root):
    # "pruned" and the scratch path opt out; without a local file the
    # (here unresolvable) house master would make them invalid, not absent
    for name, text in (("big", DECL), ("small", DECL.replace("commands", "cmds", 1)),
                       ("pruned", "none\n"), ("-private-tmp-scratch", "none\n")):
        d = Path(root) / name
        d.mkdir(parents=True)
        (d / "local-process.md").write_text(text)


class ChipPolicyTest(unittest.TestCase):
    def test_thresholds_and_scratch_exclusion(self):
        projects = [("big", 20, 96_000_000), ("tiny", 1, 40),
                    ("pruned", 80, None), ("-private-tmp-scratch", 100, 900_000_000)]
        chips, tail = serve.chip_rows(projects)
        # big clears the token leg, pruned the session leg (80 of 201
        # sessions, tokens unknown); tiny clears neither at 1%; scratch is
        # heavy on both legs but a filesystem path
        self.assertEqual(chips, ["big", "pruned"])
        self.assertEqual(tail, 2)

    def test_token_order(self):
        projects = [("a", 5, 100), ("b", 5, 900)]
        chips, _ = serve.chip_rows(projects)
        self.assertEqual(chips, ["b", "a"])

    def test_pre_substrate_zero_tokens_disables_token_leg(self):
        """Ticket #50: before the first substrate scan all tokens are 0/None
        — 0 >= 0 must not hand every project a chip via the token leg."""
        chips, tail = serve.chip_rows([("big", 990, None), ("tiny", 5, None)])
        self.assertEqual(chips, ["big"])
        self.assertEqual(tail, 1)


class ParseEntryTest(unittest.TestCase):
    def test_bullet_sections(self):
        e = serve.parse_entry(
            "### Title here\n- **Did:**\n  - one\n  - two\n"
            "- **Decided:**\n  - a call\n- **Setup changes:**\n  - a hook")
        self.assertEqual(e["title"], "Title here")
        names = [(s["name"], s["n"]) for s in e["sections"]]
        self.assertEqual(names, [("Did", 2), ("Decided", 1),
                                 ("Setup changes", 1)])
        self.assertFalse(e["sections"][0]["para"])

    def test_paragraph_sections_count_semicolon_clauses(self):
        e = serve.parse_entry(
            "### T\n\n**Did:** Read a; wrote b; shipped c.\n\n"
            "**Decided:** Just one thing.")
        did = e["sections"][0]
        self.assertTrue(did["para"])
        self.assertEqual(did["n"], 3)
        self.assertEqual(len(did["items"]), 1)     # kept whole for display
        self.assertEqual(e["sections"][1]["n"], 1)

    def test_refusal_text_is_unparseable(self):
        self.assertIsNone(serve.parse_entry("I'm ready to help, but..."))
        self.assertIsNone(serve.parse_entry(None))


class StageHueTest(unittest.TestCase):
    """H4 (ADR-0046 §5): Review and Release by whole name, ignoring case;
    every other declared stage the ramp in declared order, skipping those
    two and cycling past five. Off-script and unbucketed marks take stage-off:
    ServerTest's How JSON tests."""

    def hues(self, *names):
        return [serve.stage_hues(names)[n] for n in names]

    def test_the_house_process(self):
        self.assertEqual(self.hues("Ideate", "Plan", "Design", "Build", "Review", "Release", "Learn"),
                         ["stage-1", "stage-2", "stage-3", "stage-4", "stage-review", "stage-release", "stage-5"])

    def test_neither_review_nor_release(self):
        self.assertEqual(self.hues("Ideate", "Plan", "Build", "Learn"),
                         ["stage-1", "stage-2", "stage-3", "stage-4"])

    def test_more_than_five_other_stages_cycle(self):
        self.assertEqual(self.hues(*"ABCDEFG"), ["stage-1", "stage-2", "stage-3", "stage-4", "stage-5",
                                                 "stage-1", "stage-2"])

    def test_whole_name_ignoring_case(self):
        self.assertEqual(self.hues("Plan", "REVIEW", "review", "Code review", "RELEASE", "Pre-release"),
                         ["stage-1", "stage-review", "stage-review", "stage-2", "stage-release", "stage-3"])


class QuietHowTest(unittest.TestCase):
    """#55 (story 33): a declaring project whose trail is only a session
    boundary has no phase runs — its own tiny DB, so the shared fixture's
    counts stay put."""
    def test_status_dashed_without_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = analyze.init_db(Path(tmp) / "hindsight.db")
            conn.executescript(listener.SCHEMA)
            conn.execute("INSERT INTO sessions (id, project, transcript_path,"
                         " date, status) VALUES ('q1', 'quiet', 'x', '2026-08-02', 'done')")
            conn.execute("INSERT INTO command_grains (session_id, command, at)"
                         " VALUES ('q1', '/clear', '2026-08-02T10:00:00Z')")
            conn.commit()
            conn.close()
            d = Path(tmp) / "quiet"
            d.mkdir(parents=True)
            (d / "local-process.md").write_text(DECL)
            self.server = serve.make_server(0, Path(tmp) / "hindsight.db", tmp)
            self.port = self.server.server_address[1]
            threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            try:
                _, body = ServerTest.get(self, "/api/how?p=quiet")
            finally:
                self.server.shutdown()
                self.server.server_close()
        j = json.loads(body)   # H2: no runs, no narrative: the page dashes Status
        self.assertEqual((j["project"], j["runs"], j["narrative"]), ("quiet", [], None))
        self.assertEqual(j["boundaries"], {"/clear": 1})


class WorktreeFoldTest(unittest.TestCase):
    """A worktree session (stored `<project>--claude-worktrees-<name>`) is
    its parent's on the what- and where-views: renaming a session into a
    worktree of its own project changes no page blob."""

    def test_parent_project(self):
        f = serve.how.parent_project
        self.assertEqual(f("big--claude-worktrees-feat-1a2b"), "big")
        self.assertEqual(f("big"), "big")
        self.assertIsNone(f(None))
        # a scratchpad under a worktree lives outside the workspace: untouched
        tmp = "-private-tmp-claude-501--Users-x-big--claude-worktrees-feat-scratchpad"
        self.assertEqual(f(tmp), tmp)

    def test_views_read_a_worktree_session_as_its_parent(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "hindsight.db"
            fixture_db(db)

            def blobs():
                conn = serve.open_db(db)
                try:
                    return (serve.header_data(conn), serve.what_data(conn),
                            serve.where_data(conn))
                finally:
                    conn.close()
            before = blobs()
            conn = sqlite3.connect(db)
            n = conn.execute("UPDATE sessions SET project = 'big--claude-worktrees-feat'"
                             " WHERE id = (SELECT MIN(id) FROM sessions WHERE project = 'big')"
                             ).rowcount
            conn.commit()
            conn.close()
            self.assertEqual(n, 1)
            self.assertEqual(blobs(), before)


class TokenSourceTest(unittest.TestCase):
    """#90 (ADR-0033 §4, §7): a session OTel saw takes its tokens from
    OTel api_request alone; one it never saw from its usage rows, labelled
    with their provenance. The hook panel reads hook_execution_complete."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        db = Path(cls.tmp.name) / "hindsight.db"
        fixture_db(db)
        conn = sqlite3.connect(db)
        req = ('{"model": "claude-opus-5", "input_tokens": "%d", "output_tokens": %d,'
               ' "cache_read_tokens": %d, "cache_creation_tokens": %d%s}')
        conn.executemany("INSERT INTO otel_events (event_name, session_id, timestamp,"
                         " attributes) VALUES (?, ?, ?, ?)", [
            # s7 has no usage rows; s3 has some, which OTel now overrides
            ("api_request", "s7", "2026-08-05T14:00:00Z", req % (40, 30, 500, 7, "")),
            ("api_request", "s7", "2026-08-05T14:05:00Z",
             req % (4, 3, 50, 0, ', "agent_id": "ag9"')),
            ("api_request", "s3", "2026-08-02T10:00:00Z", req % (1, 2, 3, 4, ""))])
        conn.execute("UPDATE usage SET provenance = 'raw' WHERE session_id = 's2'")
        conn.commit()
        conn.close()
        cls.conn = serve.open_db(db)
        cls.w = serve.where_data(cls.conn)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()

    def test_otel_session_takes_otel_tokens_alone(self):
        sess = {(r["p"], r["d"]): r for r in self.w["sess"]}
        self.assertEqual(sess["big", "2026-08-05"]["t"], [44, 33, 7, 550])
        self.assertEqual(sess["small", "2026-08-02"]["t"], [1, 2, 4, 3])   # usage unread
        self.assertIn({"d": "2026-08-05", "p": "big", "t": [4, 3, 0, 50]}, self.w["subd"])
        self.assertIn("opus-5", {m["m"] for m in self.w["models"]})

    def test_unseen_session_labelled_with_its_usage_source(self):
        sess = {(r["p"], r["d"]): r for r in self.w["sess"]}
        self.assertEqual(sess["big", "2026-08-01"]["t"], [1600, 300, 50, 100000])
        self.assertTrue(all("src" not in r for r in self.w["sess"]))   # page never reads it
        self.assertEqual(self.w["cov"]["src"], {"otel": 2, "raw": 1, "v1": 2})

    def test_header_chart_reads_the_same_source(self):
        days = {(r["d"], r["p"]): r["t"] for r in serve.header_data(self.conn)["days"]}
        self.assertEqual(days["2026-08-02", "small"], [1, 2, 4, 3])
        self.assertNotIn(("2026-08-03", "small"), days)   # s3's usage day, not OTel's


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "hindsight.db"
        fixture_db(cls.db)
        fixture_projects(cls.tmp.name)
        cls.server = serve.make_server(0, cls.db, cls.tmp.name)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", path)
        r = c.getresponse()
        body = r.read().decode()
        c.close()
        return r, body

    def test_rebound_host_refused(self):
        # DNS rebinding: the views are the whole store, readable same-origin by a rebound page.
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            for path in ("/what", "/api/what", "/how", "/api/how"):
                c.request("GET", path, headers={"Host": f"attacker.example:{self.port}"})
                r = c.getresponse()
                self.assertEqual(r.status, 403, path)
                self.assertNotIn(b"Shipped", r.read())
        finally:
            c.close()
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            c.request("GET", "/", headers={"Host": f"localhost:{self.port}"})
            self.assertEqual(c.getresponse().status, 302)
        finally:
            c.close()

    def test_a_served_page_leaves_one_request_record(self):
        # The stdlib request log on stderr is the view-use record (ticket 119); serve.log captures it.
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            r, _ = self.get("/how?p=alpha")
        self.assertEqual(r.status, 200)
        lines = [l for l in err.getvalue().splitlines() if '"GET ' in l]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r'\[\d{2}/\w{3}/\d{4} \d{2}:\d{2}:\d{2}\] "GET /how\?p=alpha HTTP/1\.1" 200')

    def test_a_signal_stop_leaves_one_stop_line(self):
        # The stop line (#130): SIGTERM and SIGHUP end the server cleanly, saying which.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        for sig in (signal.SIGTERM, signal.SIGHUP):
            p = subprocess.Popen([sys.executable, str(Path(serve.__file__)), "--port", str(port),
                                  "--db", str(self.db), "--projects-dir", self.tmp.name],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for _ in range(100):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.1).close()
                    break
                except OSError:
                    time.sleep(0.05)
            p.send_signal(sig)
            out, _ = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0)
            stops = [l for l in out.splitlines() if " views server stop " in l]
            self.assertEqual(len(stops), 1)
            self.assertRegex(stops[0], rf"^\d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d views server stop"
                                       rf" {sig.name} pid {p.pid}$")
            self.assertNotIn('"GET ', stops[0])

    def test_root_redirects_to_what(self):
        r, _ = self.get("/")
        self.assertEqual(r.status, 302)
        self.assertEqual(r.getheader("Location"), "/what")

    def test_views_render_chrome(self):
        """The chips (the session-leg one included, never a scratch path)
        and the synced line are the shell's JSON since the views cut over
        (#169, #171, #172); the shell renders them (harness ui.test.mjs)."""
        shell = json.loads(self.get("/api/shell")[1])
        self.assertEqual(shell["chips"], ["big", "small", "pruned"])
        self.assertEqual(shell["synced"], "2026-08-06")

    def test_contract_carries_grammar_tokens_and_amber_rule(self):
        """#51 (ADR-0029 §5, §8; ADR-0030 §6): the inlined contract carries
        the card grammar's tokens in all four theme blocks at #45's values,
        the stat-card and card shape tokens, and the amber/caution rule. Read
        from the contract itself since the last old view cut over (#172);
        #173 retires the --o-* names."""
        css = serve.TOKENS_CSS.read_text()
        blocks = contract_blocks(css)
        for sel, theme in CONTRACT_BLOCKS.items():
            with self.subTest(block=sel):
                self.assertEqual({k: blocks[sel].get(k) for k in GRAMMAR[theme]},
                                 GRAMMAR[theme])
        root = blocks[":root {"]
        self.assertEqual(root["--o-stat-size"], "24px")
        self.assertEqual(root["--o-radius-card"], "8px")
        self.assertEqual(root["--o-radius"], "6px")
        header = one_line(css[:css.index("*/")])
        self.assertIn(
            "Selection amber never carries text and appears only as a"
            " grid-cell or column fill, or the selection rule, in a header"
            " visual. Caution appears only as text in its -text weight, a"
            " dashed border, or a filled badge carrying its word, never as"
            " an unlabelled swatch. If either side breaks this, the"
            " question reopens.", header)
        self.assertIn("--o-stage-5", header)
        self.assertIn("-on weight", header)

    def how(self, p=None):
        r, body = self.get("/api/how" + (f"?p={p}" if p is not None else ""))
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "application/json"))
        return json.loads(body)

    def test_how_json_renders_the_three_current_state_groups(self):
        """#96, ADR-0035: a status-v2 narrative's groups are Standing /
        Superseded / Now, in that order, the Superseded line as written
        (was the old page's <h3> order, #172)."""
        conn = sqlite3.connect(self.db)
        old = conn.execute("SELECT narrative, prompt_version FROM status_narrative"
                           " WHERE project='big'").fetchone()
        conn.execute("UPDATE status_narrative SET prompt_version='status-v2', narrative=?"
                     " WHERE project='big'", (json.dumps({
                         "Now": ["Build, since Aug 3: widget"],
                         "Superseded": ["Grill widget plan (Aug 1) → widget shipped (Aug 3)"],
                         "Standing": ["Widget shipped — Aug 3"]}),))
        conn.commit()

        def restore():
            conn.execute("UPDATE status_narrative SET narrative=?, prompt_version=?"
                         " WHERE project='big'", old)
            conn.commit()
            conn.close()
        self.addCleanup(restore)
        groups = self.how("big")["narrative"]["groups"]
        self.assertEqual([g for g, _ in groups], ["Standing", "Superseded", "Now"])
        self.assertEqual(dict(groups)["Superseded"], ["Grill widget plan (Aug 1) → widget shipped (Aug 3)"])

    def test_how_json_valid_stale_narrative(self):
        """H1: the default is the busiest declaring project; the selector
        lists declaring projects only; a status-v1 narrative reads in its own
        groups, marked stale; the mechanical status, runs and aside follow."""
        j = self.how()
        self.assertEqual((j["project"], j["unknown"]), ("big", None))
        self.assertEqual(j["projects"], ["big", "small"])       # pruned declares none: no view
        nar = j["narrative"]
        self.assertEqual([g for g, _ in nar["groups"]], ["Built", "Reversed", "Now"])
        self.assertEqual(dict(nar["groups"])["Built"], ["Widget shipped — Aug 1"])
        self.assertTrue(nar["stale"])
        self.assertEqual((nar["written"], nar["model"]), ("2026-08-04", "test-model"))
        runs = j["runs"]
        self.assertEqual([(r["stage"], r["hue"]) for r in runs],
                         [("Ideate", "stage-1"), ("Build", "stage-2"), ("off-script", "stage-off")])
        self.assertEqual((runs[-1]["start"], len(runs)), ("2026-08-04", 3))
        self.assertEqual(runs[1]["names"], ["grilling", "implement"])
        self.assertEqual(j["tally"], {"sessions": 4, "trail": 12, "days": 3,
                                      "span": ["2026-08-01", "2026-08-04"]})
        self.assertEqual(j["declaration"]["source"], "local-process.md")
        self.assertEqual([(s["name"], s["hue"], s["count"]) for s in j["stages"]],
                         [("Ideate", "stage-1", 3), ("Build", "stage-2", 4)])
        self.assertNotIn("off-script", [s["name"] for s in j["stages"]])   # never a stated stage
        self.assertIn({"kind": "write", "name": ".claude/skills/x/SKILL.md", "count": 1}, j["off_script"])

    def test_how_json_off_script_and_boundaries(self):
        """#55, #70: off-script's events and distinct names, the session
        boundaries set aside with their counts (the page collapses the list)."""
        j = self.how("big")
        self.assertEqual((sum(o["count"] for o in j["off_script"]), len(j["off_script"])), (4, 4))
        self.assertEqual(j["boundaries"], {"/clear": 1})

    def test_former_name_on_how_and_nowhere_else(self):
        """Ticket #6 / ADR-0018: How's JSON names the former name once, for
        the page body's "formerly" line; the write under the old root is a
        trail event named relative to the root. Never renamed: none; the
        other views carry no former name."""
        body = self.get("/api/how?p=big")[1]
        self.assertEqual(json.loads(body)["former"], ["old-big"])
        self.assertEqual(body.count("old-big"), 1)
        self.assertIn({"kind": "write", "name": "notes.md", "count": 1}, json.loads(body)["off_script"])
        self.assertEqual(self.how("small")["former"], [])
        for view in ("what", "where", "how", "api/what", "api/where", "api/shell"):
            _, body = self.get(f"/{view}")
            self.assertNotIn("old-big", body)
            self.assertNotIn("formerly", body)

    def test_how_json_invalid_and_unknown(self):
        """H2: an invalid declaration carries its error, its source and the
        unbucketed trail by session, newest first, with no runs and no
        narrative; an unknown project says so and falls back to the busiest."""
        j = self.how("small")
        self.assertEqual(j["declaration"]["state"], "invalid")
        self.assertEqual(j["declaration"]["error"], "line 4: unknown key `cmds` (allowed: commands, skills, paths)")
        self.assertEqual(j["declaration"]["source"], "local-process.md")
        self.assertEqual(j["trail_sessions"], [{"day": "2026-08-02", "events": 2, "title": None, "hue": "stage-off",
                                              "names": ["implement", "foo"]}])
        self.assertEqual((j["runs"], j["narrative"], j["stages"]), ([], None, []))
        self.assertEqual(j["tally"]["days"], 2)     # the tally on invalid too
        j = self.how("nope")
        self.assertEqual((j["project"], j["unknown"]), ("big", "nope"))

    def test_how_serves_the_bundle_not_server_html(self):
        """H1 (ADR-0047 §3): /how and its preview /app/how serve the bundle's
        index.html with the live tokens; no narrative text is in the page."""
        _, app = self.get("/app/")
        for path in ("/how", "/how?p=big", "/app/how"):
            with self.subTest(path=path):
                r, body = self.get(path)
                self.assertEqual((r.status, r.getheader("Content-Type")), (200, "text/html; charset=utf-8"))
                self.assertEqual(body, app)
                self.assertNotIn("Widget shipped", body)

    def test_what_json_is_what_data(self):
        """#170 (W1): /api/what serves what_data as JSON — the ledger rows the
        old page embedded, SKIP, refusal, lost, empty and subagent rows
        included; a hidden project's rows are untouched (ADR-0009)."""
        r, body = self.get("/api/what")
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "application/json"))
        rows = json.loads(body)
        conn = serve.open_db(self.db)
        self.assertEqual(rows, serve.what_data(conn))
        conn.close()
        by_id = {x["id"]: x for x in rows if "cont" not in x}
        self.assertEqual(by_id["s1"]["title"], "Shipped the widget")
        self.assertEqual(by_id["s1"]["adr"], 2)
        self.assertEqual(by_id["s2"]["skip"], 1)          # SKIP rows ride along
        self.assertIn("raw", by_id["s3"])                 # #38 row tolerated
        self.assertEqual(by_id["s8"]["lost"], 1)          # #78
        self.assertEqual(by_id["s9"]["empty"], 1)         # #2
        self.assertEqual(by_id["s1"]["sub"], 1)           # #13
        self.assertEqual(by_id["s1"]["sections"][0]["name"], "Did")   # stored header untouched
        self.assertIn("Paragraph entry", body)            # pruned is hidden, its rows are not

    def test_what_serves_the_bundle_not_server_html(self):
        """#170 (W1, ADR-0047 §3): /what and its preview /app/what serve the
        bundle's index.html with the live tokens; no ledger text is in the
        page, so model text never reaches HTML (the old blob-escape rule)."""
        _, app = self.get("/app/")
        for path in ("/what", "/app/what"):
            with self.subTest(path=path):
                r, body = self.get(path)
                self.assertEqual((r.status, r.getheader("Content-Type")), (200, "text/html; charset=utf-8"))
                self.assertEqual(body, app)
                self.assertIn(serve.TOKENS_CSS.read_text(), body)
                self.assertNotIn("Shipped the widget", body)
                self.assertNotIn("o-card", body)

    def test_what_data_order_and_shape(self):
        conn = serve.open_db(self.db)
        rows = serve.what_data(conn)
        conn.close()
        self.assertEqual(len(rows), 10)            # 9 sessions + s2's #9 continuation
        self.assertEqual([r["d"] for r in rows],
                         sorted([r["d"] for r in rows], reverse=True))
        by_id = {r["id"]: r for r in rows if "cont" not in r}
        self.assertEqual(by_id["s1"]["sections"][0]["n"], 2)
        self.assertNotIn("title", by_id["s3"])     # refusal row -> raw only
        self.assertIn("raw", by_id["s3"])
        self.assertNotIn("raw", by_id["s2"])       # SKIP: no entry at all
        self.assertEqual(by_id["s7"]["pend"], 1)   # unanalyzed still listed
        self.assertEqual(by_id["s8"]["lost"], 1)   # #78: lost, not pending
        self.assertNotIn("pend", by_id["s8"])
        self.assertEqual(by_id["s9"]["empty"], 1)  # #2: empty, not pending
        self.assertNotIn("pend", by_id["s9"])
        # #13: the mechanical "N subagents" note, from the transcripts
        # recorded against the session — only where there are any
        self.assertEqual(by_id["s1"]["sub"], 1)
        self.assertNotIn("sub", by_id["s2"])

    def test_what_ledger_files_a_session_under_each_active_day(self):
        """#9: s2 has usage on 2026-08-03 and 2026-08-06 — the full row
        under the first, a thin continuation with the note under the second,
        each day once; nine distinct ids for the summary line to count."""
        conn = serve.open_db(self.db)
        rows = serve.what_data(conn)
        conn.close()
        s2 = [r for r in rows if r["id"] == "s2"]
        self.assertEqual([r["d"] for r in s2], ["2026-08-06", "2026-08-03"])
        self.assertEqual(s2[0], {"id": "s2", "p": "big", "d": "2026-08-06",
                                 "skip": 1, "cont": "started 2026-08-03 · day 4"})
        self.assertNotIn("cont", s2[1])
        self.assertEqual(len({r["id"] for r in rows}), 9)
        # each day lists the session once; blob order holds within a day
        self.assertEqual([r["id"] for r in rows if r["d"] == "2026-08-03"],
                         ["s8", "s2"])
        self.assertEqual([r["id"] for r in rows if r["d"] == "2026-08-06"],
                         ["s2"])
        # a usage-less session keeps its start day; one row, no note
        self.assertEqual([r["d"] for r in rows if r["id"] == "s4"],
                         ["2026-08-02"])

    def test_model_text_cannot_open_a_script_comment(self):
        """Model text holding `<!--<script>` never reaches a page raw (handover
        preflight, #57). Where's error text and How's narrative ride their
        JSON and never enter a page's HTML: no view is server-assembled (#172)."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "hindsight.db"
            fixture_db(db)
            fixture_projects(tmp)
            conn = sqlite3.connect(db)
            conn.execute("""INSERT INTO tool_events (session_id, tool_use_id, name, at,
                consumer_type, consumer, is_error, error_text) VALUES ('s3', 'tx', 'Bash',
                '2026-08-03T10:02:00Z', 'cli', 'x', 1, 'oops <!--<script>')""")
            conn.execute("UPDATE status_narrative SET prompt_version='status-v2', narrative=?"
                         " WHERE project='big'", (json.dumps({
                             "Now": ["oops <!--<script>"],
                             "Superseded": ["Grill widget plan (Aug 1) → widget shipped (Aug 3)"],
                             "Standing": ["Widget shipped — Aug 3"]}),))
            conn.commit()
            conn.close()
            server = serve.make_server(0, db, tmp)
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            try:
                bodies = {}
                for path in ("/where", "/api/where", "/how?p=big", "/api/how?p=big"):
                    c = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
                    c.request("GET", path)
                    bodies[path] = c.getresponse().read().decode()
                    c.close()
            finally:
                server.shutdown()
                server.server_close()
        self.assertNotIn("oops", bodies["/where"])
        self.assertIn("oops <!--<script>", [e.get("t") for e in json.loads(bodies["/api/where"])["errs"]])
        self.assertNotIn("oops", bodies["/how?p=big"])
        self.assertIn("oops <!--<script>", dict(json.loads(bodies["/api/how?p=big"])["narrative"]["groups"])["Now"])

    def test_where_json_is_where_data(self):
        """#171 (R1): /api/where serves where_data as JSON, the blob the old
        page embedded: tools, the subagent day rows, the error list and the
        reliability events; pricing is never in it (ADR-0003)."""
        r, body = self.get("/api/where")
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "application/json"))
        w = json.loads(body)
        conn = serve.open_db(self.db)
        self.assertEqual(w, serve.where_data(conn))
        conn.close()
        for key in ("tools", "subd", "errs", "retries", "conn", "cats"):
            self.assertIn(key, w)
        self.assertNotIn('"cost', body)

    def test_where_serves_the_bundle_not_server_html(self):
        """#171 (R1, ADR-0047 §3): /where and its preview /app/where serve the
        bundle's index.html; no error text reaches the page."""
        _, app = self.get("/app/")
        for path in ("/where", "/app/where"):
            with self.subTest(path=path):
                r, body = self.get(path)
                self.assertEqual((r.status, r.getheader("Content-Type")), (200, "text/html; charset=utf-8"))
                self.assertEqual(body, app)
                self.assertNotIn("Timeout 5000ms", body)
                self.assertNotIn("o-card", body)

    def test_where_league_category_chips_default_deliberate_adds(self):
        """#55 (R9): the league's five category chips ride in the JSON, in
        their order — mcp/cli/skill on, shell/builtin off — so built-ins
        don't drown the deliberate adds; one chip per consumer type (#81)."""
        w = json.loads(self.get("/api/where")[1])
        self.assertEqual(w["cats"], [{"t": "mcp", "on": True}, {"t": "cli", "on": True},
                                     {"t": "skill", "on": True}, {"t": "shell", "on": False},
                                     {"t": "builtin", "on": False}])
        self.assertEqual(sorted(c["t"] for c in w["cats"]), sorted(analyze.CONSUMER_TYPES))

    def test_error_line_per_header_shape(self):
        """#33 / ADR-0027: two mechanical rules, one assertion per real
        header shape; nothing left after stripping is an empty line."""
        el = serve.error_line
        self.assertEqual(el("### Error\nTimeout 5000ms exceeded"),
                         "Timeout 5000ms exceeded")
        self.assertEqual(el("Exit code 1\nTraceback (most recent call last):\n"
                            '  File "x.py", line 1\nKeyError: \'a\'\n'),
                         "KeyError: 'a'")
        self.assertEqual(el("<tool_use_error>Unknown skill: foo</tool_use_error>"),
                         "Unknown skill: foo")
        self.assertEqual(el("Exit code 2\nbash: line 1: bad substitution"),
                         "bash: line 1: bad substitution")
        self.assertEqual(el("### Error"), "")
        self.assertEqual(el("Exit code 1\n\n"), "")

    def test_where_data_errors(self):
        """#33: one per-call error row, line derived server-side, a NULL
        text shipped with neither line nor text, same day/project keys as
        the tools rows so the client filter applies untouched."""
        conn = serve.open_db(self.db)
        w = serve.where_data(conn)
        conn.close()
        by = {r["sid"] + "|" + r["c"] + "|" + r.get("mt", ""): r for r in w["errs"]}
        self.assertEqual(by["s3|brw|click"]["l"], "Timeout 5000ms exceeded while waiting for element")
        self.assertEqual(by["s3|python3|"]["l"], "sqlite3.OperationalError: database is locked")
        self.assertEqual(by["s3|foo|"]["l"], "Unknown skill: foo")
        self.assertEqual(by["s3|bash|"]["l"], "bash: line 1: ${x:y}: bad substitution")
        self.assertEqual(by["s3|brw|sel"]["l"], "")
        self.assertEqual(by["s3|brw|click"]["t"], "### Error\nTimeout 5000ms exceeded while waiting for element")
        self.assertEqual(by["s1|srv|do"], {"d": "2026-08-01", "p": "big", "ty": "mcp",
                                           "c": "srv", "mt": "do", "sid": "s1"})
        keys = {(r["d"], r["p"], r["ty"], r["c"], r.get("mt")) for r in w["tools"]}
        for r in w["errs"]:
            self.assertIn((r["d"], r["p"], r["ty"], r["c"], r.get("mt")), keys)
        self.assertEqual(len(w["errs"]), 6)

    def test_where_data_shape(self):
        conn = serve.open_db(self.db)
        w = serve.where_data(conn)
        conn.close()
        by = {(r["ty"], r["c"]): r for r in w["tools"]}
        # paired call carries its duration; errors counted per call
        self.assertEqual(by[("cli", "gh")]["durs"], [2000])
        self.assertEqual(by[("cli", "gh")]["e"], 0)
        self.assertEqual(by[("mcp", "srv")]["e"], 1)
        self.assertEqual(by[("mcp", "srv")]["mt"], "do")
        # unpaired call: unknown (nu), no duration, not an error
        self.assertEqual(by[("skill", "grilling")]["nu"], 1)
        self.assertEqual(by[("skill", "grilling")]["durs"], [])
        # pruned-transcript row rides along unclassified, never dropped
        self.assertEqual(by[("", "")]["n"], 1)
        # message lens charges only the invoking response (m1, not m1b)
        lens = {(r["ty"], r["c"]): r["t"] for r in w["lens"]}
        self.assertEqual(lens[("cli", "gh")], [1000, 200, 50, 90000])
        self.assertNotIn(("skill", "grilling"), lens)   # mx has no usage row
        # session lens index reaches every usage row of the session
        cs = {(r["ty"], r["c"]): r["s"] for r in w["cs"]}
        s1_tokens = sum(sum(w["sess"][i]["t"]) for i in cs[("cli", "gh")])
        self.assertEqual(s1_tokens, 1000 + 200 + 50 + 90000 + 500 + 100 + 10000 + 100)
        # #13: the session's subagent count rides on its sess row (absent
        # when none); subagent tokens at day grain, the tiles' own base
        [s1] = [s for s in w["sess"] if s.get("na")]
        self.assertEqual(s1["na"], 1)
        self.assertEqual(s1["t"], [1600, 300, 50, 100000])
        self.assertEqual(w["subd"], [{"d": "2026-08-01", "p": "big",
                                      "t": [100, 0, 0, 0]}])
        # measured median: first usage row per session, per project
        self.assertEqual(w["med"]["big"]["n"], 2)
        self.assertEqual(w["med"]["big"]["med"], (91050 + 82060) // 2)
        # latency from OTEL api_request; coverage + exclusion stated
        self.assertEqual(w["lat"][0]["durs"], [1500])
        self.assertEqual(w["lat"][0]["m"], "sonnet-5")
        self.assertEqual(w["hooks"], [{"d": "2026-08-04", "ev": "Stop", "dur": 80}])
        self.assertEqual(w["cov"]["excluded"], 1)
        self.assertEqual(w["cov"]["usage_sessions"], 4)
        self.assertEqual(w["cov"]["hook"], "2026-08-04")

    def test_where_data_reliability(self):
        """#14: retries and MCP connection health at event grain — day and
        project on every row so the chrome's filters apply, the session id
        as the evidence, numbers coerced whatever shape the CLI sent them
        in, self-excluded sessions dropped, and a session sync never saw
        kept with its project unknown — never silently thinned."""
        conn = serve.open_db(self.db)
        w = serve.where_data(conn)
        conn.close()
        self.assertEqual(w["retries"], [
            {"d": "2026-08-03", "p": "big", "sid": "s1", "m": "sonnet-5",
             "ex": False, "ms": None},
            {"d": "2026-08-03", "p": "big", "sid": "s1", "m": "sonnet-5",
             "ex": False, "ms": None},
            {"d": "2026-08-03", "p": "big", "sid": "s1", "m": "sonnet-5",
             "ex": True, "ms": 273269}])
        self.assertEqual(w["conn"], [
            {"d": "2026-08-03", "p": "big", "sid": "s1", "srv": "plugin:gh",
             "st": "failed", "ms": 12},
            {"d": "2026-08-03", "p": "small", "sid": "s3", "srv": "plugin:gh",
             "st": "connected", "ms": 30},
            {"d": "2026-08-03", "p": None, "sid": "u1", "srv": "plugin:gh",
             "st": "failed", "ms": None}])

    def test_unknown_path_404s(self):
        r, _ = self.get("/nope")
        self.assertEqual(r.status, 404)

    def app_assets(self, body):
        return re.findall(r'(?:src|href)="(/app/assets/[^"]+)"', body)

    def test_app_serves_the_committed_bundle_with_the_live_tokens(self):
        """#168 (S3, ADR-0047 §3–4): /app/ is the bundle's index.html with
        design/tokens.css inlined per request; its assets come from cli/app/."""
        r, body = self.get("/app/")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("Content-Type"), "text/html; charset=utf-8")
        self.assertIn('<div id="root"></div>', body)
        self.assertIn(serve.TOKENS_CSS.read_text(), body)
        assets = self.app_assets(body)
        self.assertEqual({a.rsplit(".", 1)[1] for a in assets}, {"js", "css"})
        for path in assets:
            with self.subTest(path=path):
                c = http.client.HTTPConnection("127.0.0.1", self.port)
                c.request("GET", path)
                a = c.getresponse()
                data = a.read()
                c.close()
                self.assertEqual(a.status, 200)
                self.assertEqual(data, (serve.REPO / "cli" / path.lstrip("/")).read_bytes())
                self.assertRegex(a.getheader("Content-Type"), r"^text/(javascript|css)")

    def test_app_refuses_a_rebound_host(self):
        # S11: the bundle and its assets sit behind the same DNS-rebinding check
        _, body = self.get("/app/")
        for path in ["/app/"] + self.app_assets(body):
            for host, status in ((f"evil.example:{self.port}", 403), (f"localhost:{self.port}", 200)):
                with self.subTest(path=path, host=host):
                    c = http.client.HTTPConnection("127.0.0.1", self.port)
                    try:
                        c.request("GET", path, headers={"Host": host})
                        r = c.getresponse()
                        r.read()
                        self.assertEqual(r.status, status)
                    finally:
                        c.close()

    def test_app_serves_nothing_outside_the_bundle(self):
        """S12: missing files, directories, traversal in any spelling,
        absolute paths and symlinks all 404."""
        link = serve.REPO / "cli" / "app" / ".test-link"
        link.symlink_to(Path(serve.__file__))
        try:
            for path in ("/app/missing.js", "/app/../serve.py", "/app/%2e%2e/serve.py",
                         "/app/..%2fserve.py", "/app/assets/../../serve.py", "/app//etc/passwd",
                         "/app/%2fetc%2fpasswd", "/app/assets", "/app/assets/", "/app/.test-link",
                         "/app", "/apps/"):
                with self.subTest(path=path):
                    r, body = self.get(path)
                    self.assertEqual(r.status, 404)
                    self.assertNotIn("import ", body)
        finally:
            link.unlink()

    def test_header_data_range_and_days(self):
        conn = serve.open_db(self.db)
        data = serve.header_data(conn)
        conn.close()
        # range end and label reach s2's midnight-crossing usage day
        # (2026-08-06), past MAX(sessions.date) = 2026-08-05 (ticket #50)
        self.assertEqual(data["range"], ["2026-08-01", "2026-08-06"])
        self.assertEqual(data["synced"], "2026-08-06")
        # ticket #74: s3's 2026-08-03T01:00Z row is the operator's 08-02,
        # so "small" occupies one local day, not two UTC ones
        self.assertEqual({r["d"] for r in data["days"] if r["p"] == "small"},
                         {"2026-08-02"})
        self.assertEqual(data["sessions"], 9)
        # per (day, project) grain; pruned has sessions but no day rows
        self.assertNotIn("pruned", {r["p"] for r in data["days"]})

    def test_hidden_projects_are_the_chips_whose_folder_is_gone(self):
        """Ticket #57 / ADR-0009: hiding is chips-only, and only chips count
        — the scratch dir is absent too but never held one."""
        conn = serve.open_db(self.db)
        data = serve.header_data(conn)
        conn.close()
        self.assertEqual(data["chips"], ["big", "small", "pruned"])
        self.assertEqual(data["hidden"], ["pruned"])
        self.assertEqual(data["tail"], 1)   # unchanged by hiding
        # ledger, chart and totals never see it: pruned's sessions still count
        self.assertEqual(data["sessions"], 9)

    def test_no_reveal_toggle_when_nothing_is_hidden(self):
        """A db no run has observed yet hides nothing — presence is stored,
        never taken at render time. A db predating the table (upgraded code,
        no run since) must render too: the server cannot create it."""
        for drop in ("DELETE FROM project_presence", "DROP TABLE project_presence"):
            self.assertEqual(json.loads(self.serve_once(drop, "/api/shell"))["hidden"], [])

    def serve_once(self, sql, path="/api/shell"):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "h.db"
            fixture_db(db)
            conn = sqlite3.connect(db)
            conn.executescript(sql)
            conn.close()
            server = serve.make_server(0, db, tmp)
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            try:
                c = http.client.HTTPConnection("127.0.0.1", port)
                c.request("GET", path)
                body = c.getresponse().read().decode()
                c.close()
            finally:
                server.shutdown()
                server.server_close()
        return body

    def test_connection_is_read_only(self):
        conn = serve.open_db(self.db)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE scribble (x)")
        conn.close()

    def test_page_renders_through_a_held_write(self):
        """Issue #12: the db is WAL, so a reader never queues behind a
        writer's lock — a request issued during a long analyze.py
        transaction returns 200 now, not a 500 once the default 5 s
        timeout expires."""
        writer = sqlite3.connect(self.db)
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("INSERT INTO sessions (id, project, transcript_path,"
                       " date, status) VALUES ('held', 'big', 'x',"
                       " '2026-08-06', 'pending')")
        try:
            t0 = time.monotonic()
            r, _ = self.get("/api/what")
            self.assertEqual(r.status, 200)
            self.assertLess(time.monotonic() - t0, 2)
        finally:
            writer.rollback()
            writer.close()

    def test_capture_breakage_banner_says_capture_stopped(self):
        """Condition 6 (#84): capture, not ingest, and it stopped."""
        rows = json.loads(self.serve_once(
            "INSERT INTO breakage (at, tier, condition, source, session_id)"
            " VALUES ('2026-08-06T00:00:00Z', 'problem', 6, 'capture', 'sx');"
            " DELETE FROM project_presence"))["breakage"]
        b = next(b for b in rows if "session sx" in b["text"])
        self.assertNotIn("ingest continued", b["text"])
        self.assertIn("capture stopped appending for this session until resolved", b["text"])
        self.assertEqual(b["heading"], "transcript rewritten")

    def test_cross_check_banner_has_its_own_heading(self):
        """Condition 4 (#89): a token gap, not a shape change."""
        rows = json.loads(self.serve_once(
            "UPDATE breakage SET acknowledged_at = 'x';"
            "INSERT INTO breakage (at, tier, condition, source, day, new_share)"
            " VALUES ('2026-08-06T00:00:00Z', 'problem', 4, 'cross-check',"
            " '2026-08-05', -0.06); DELETE FROM project_presence"))["breakage"]
        self.assertEqual([b["heading"] for b in rows], ["input-side tokens disagree"])

    def test_breakage_banner_on_every_view_open_rows_only(self):
        """Issue #15: the open breakage row is a banner on every view, from
        the shell's JSON (#169; the page: harness ui.test.mjs); the
        acknowledged one is gone."""
        rows = json.loads(self.get("/api/shell")[1])["breakage"]
        self.assertEqual([(b["id"], b["tier"]) for b in rows], [(1, "problem")])
        self.assertIn("assistant.message.usage present in 100% of records"
                      " under 2.1.1, 12% under 2.1.2 — sessions since 2026-08-04", rows[0]["text"])
        self.assertNotIn("user.effort", json.dumps(rows))


CONTRACT_BLOCKS = {                      # selector → theme (tokens.css)
    ":root {": "dark",
    ':root:not([data-theme="dark"]) {': "light",
    ':root[data-theme="light"] {': "light",
    ':root[data-theme="dark"] {': "dark",
}
# The card grammar's tokens, as judged in #45 (spec #50, ADR-0029 §5).
GRAMMAR = {
    "dark": {"--o-ok-fill": "#7c9bff", "--o-ok-on": "#0b0d14",
             "--o-caution-fill": "#e3b859", "--o-caution-on": "#0b0d14",
             "--o-problem-fill": "#f27878", "--o-problem-on": "#0b0d14",
             "--o-neutral-fill": "#6c7491", "--o-neutral-on": "#ffffff",
             "--o-elev-float": "0 8px 24px rgba(0, 0, 0, 0.45)",
             "--o-wash-spark": "0.16"},
    "light": {"--o-ok-fill": "#2f4fc9", "--o-ok-on": "#ffffff",
              "--o-caution-fill": "#a87d08", "--o-caution-on": "#14182a",
              "--o-problem-fill": "#c23c3c", "--o-problem-on": "#ffffff",
              "--o-neutral-fill": "#7a829c", "--o-neutral-on": "#14182a",
              "--o-elev-float": "0 8px 24px rgba(18, 18, 23, 0.12)",
              "--o-wash-spark": "0.2"},
}


def contract_blocks(css):
    """The contract's four theme blocks as {selector: {token: value}}."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = {}
    for sel in CONTRACT_BLOCKS:
        start = css.index(sel) + len(sel)
        body = css[start:css.index("}", start)]
        out[sel] = dict(re.findall(r"(--o-[\w-]+):\s*([^;]+);", body))
    return out


def one_line(text):
    """Contract comment text with the ` * ` gutters and wrapping removed."""
    return " ".join(re.sub(r"\n\s*\*(?!/)", " ", text).split())


def contrast(tokens, a, b):
    """WCAG 2.x contrast ratio of two #rrggbb colour tokens, by name."""
    def lum(name):
        v = tokens[name]
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", v), \
            f"{name}: {v} is not #rrggbb; the floor check reads nothing else"
        c = [int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
                   for x in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def floor_ratios(css):
    """{(selector, role): contrast} for every -fill role in the contract,
    each of which must have its -on partner."""
    out = {}
    for sel, t in contract_blocks(css).items():
        for role in re.findall(r"--o-(\w+)-fill", " ".join(t)):
            fill, on = f"--o-{role}-fill", f"--o-{role}-on"
            assert on in t, f"{sel} {fill} has no {on} partner"
            out[sel, role] = contrast(t, fill, on)
    return out


class ContractTest(unittest.TestCase):
    """#51 (spec #50, ADR-0029 §5, ADR-0030 §6): the direction contract as
    a floor check — every badge's fill/on pair is AA in both themes, and
    each theme's two blocks agree."""

    def setUp(self):
        self.css = serve.TOKENS_CSS.read_text()
        self.blocks = contract_blocks(self.css)

    def test_fill_on_pairs_meet_aa_in_both_themes(self):
        for key, ratio in floor_ratios(self.css).items():
            with self.subTest(pair=key):
                self.assertGreaterEqual(ratio, 4.5)

    def test_floor_refuses_a_colour_it_cannot_read(self):
        """Only #rrggbb is read; alpha, shorthand, functions and names fail
        naming the token, never pass on a partial read."""
        for bad in ("#ffffff20", "#fff", "rgba(255, 255, 255, 1)", "white",
                    "var(--o-ink)"):
            with self.subTest(value=bad):
                css = self.css.replace("--o-neutral-on: #ffffff;",
                                       f"--o-neutral-on: {bad};", 1)
                with self.assertRaisesRegex(
                        AssertionError, re.escape(f"--o-neutral-on: {bad}")):
                    floor_ratios(css)

    def test_floor_roles_come_from_the_contract(self):
        """A fifth -fill role is checked, and a -fill without its -on fails."""
        css = self.css.replace(
            "--o-ok-fill: #7c9bff;",
            "--o-info-fill: #000000;\n  --o-info-on: #111111;\n"
            "  --o-ok-fill: #7c9bff;", 1)
        self.assertLess(floor_ratios(css)[":root {", "info"], 4.5)
        css = self.css.replace("--o-ok-on: #0b0d14;", "", 1)
        with self.assertRaisesRegex(AssertionError,
                                    "--o-ok-fill has no --o-ok-on"):
            floor_ratios(css)

    def test_each_themes_blocks_agree(self):
        root, media, light, dark = self.blocks.values()
        self.assertEqual(media, light)       # the light set, twice (ADR-0017)
        self.assertEqual(set(dark), set(light))   # the pin restates them all
        self.assertEqual(dark, {k: root[k] for k in dark})   # with root's values


class GuardsTest(unittest.TestCase):
    """Ticket #50: degenerate DBs must degrade to a message or an empty
    state, never a traceback or dead page JS."""

    def test_empty_analysis_db_pages_render(self):
        """Zero sessions, listener never ran (no otel tables): both views
        still return 200, range embeds as [null, null] for the JS guard."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "empty.db"
            analyze.init_db(db).close()
            server = serve.make_server(0, db, tmp)
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            try:
                for view in ("api/what", "api/where", "api/shell", "api/how", "what", "where", "how"):
                    c = http.client.HTTPConnection("127.0.0.1", port)
                    c.request("GET", f"/{view}")
                    r = c.getresponse()
                    body = r.read().decode()
                    c.close()
                    self.assertEqual(r.status, 200)
                    if view == "api/what":
                        self.assertEqual(json.loads(body), [])
                    if view == "api/shell":
                        self.assertEqual(json.loads(body)["range"], [None, None])
                    if view == "api/where":
                        self.assertEqual(json.loads(body)["tools"], [])
                    if view == "api/how":   # the page: "No project declares a process"
                        self.assertEqual(json.loads(body), {"projects": [], "project": None, "unknown": None})
            finally:
                server.shutdown()
                server.server_close()

    def test_db_missing_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"
            self.assertIn("no database", serve.db_missing(db))
            listener.init_db(db)   # listener-only db: file exists, no sessions
            self.assertIn("run an analysis first", serve.db_missing(db))
            analyze.init_db(db).close()
            self.assertIsNone(serve.db_missing(db))


class OpenDbQuotingTest(unittest.TestCase):
    def test_uri_characters_in_the_path_keep_the_open_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "odd?mode=rw#%41" / "hindsight.db"
            db.parent.mkdir()
            sqlite3.connect(db).execute("CREATE TABLE t (x)").connection.close()
            conn = serve.open_db(db)
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("INSERT INTO t VALUES (1)")
            finally:
                conn.close()
            self.assertEqual(sorted(p.name for p in db.parent.iterdir()), ["hindsight.db"])


if __name__ == "__main__":
    unittest.main()
