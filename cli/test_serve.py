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
                _, body = ServerTest.get(self, "/how?p=quiet")
            finally:
                self.server.shutdown()
                self.server.server_close()
        self.assertIn('<div class="o-stage-panel status none"><h2>', body)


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

    def test_where_view_labels_transcript_tokens_and_the_undercount(self):
        page = serve.render("where", self.conn)
        [line] = [ln for ln in page.splitlines()
                  if ln.startswith('document.getElementById("wcov")')]
        self.assertIn("from transcript usage", line)
        self.assertIn("output tokens undercounted", line)
        [hnote] = [ln for ln in page.splitlines()
                   if ln.startswith('document.getElementById("hnote")')]
        self.assertIn("hook_execution_complete", hnote)
        [mnote] = [ln for ln in page.splitlines()
                   if ln.startswith('document.getElementById("mnote")')]
        self.assertIn("from OTEL api_request where OTEL saw the session, else from transcript"
                      " usage", mnote)
        self.assertNotIn("transcript scan (full span)", mnote)
        [snote] = [ln for ln in page.splitlines()
                   if ln.startswith('document.getElementById("snote")')]
        self.assertNotIn("first usage row", snote)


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
            c.request("GET", "/what", headers={"Host": f"attacker.example:{self.port}"})
            self.assertEqual(c.getresponse().status, 403)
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
        for view in ("what", "where"):
            r, body = self.get(f"/{view}")
            self.assertEqual(r.status, 200)
            self.assertIn("--o-bg", body)            # tokens.css inlined
            self.assertIn('data-p="big"', body)      # chip
            self.assertIn('data-p="pruned"', body)   # session-leg chip
            self.assertNotIn("-private-tmp-scratch</button>", body)
            self.assertIn("synced through 2026-08-06", body)

    def test_theme_toggle_in_shared_chrome(self):
        """#83 (ADR-0017): three-state theme pin — the toggle button and the
        pre-paint pin script render in every view; the light token set rides
        in the inlined contract behind the media guard and the pin blocks."""
        for view in ("what", "where", "how"):
            _, body = self.get(f"/{view}")
            self.assertIn('<button id="theme"></button>', body)
            self.assertIn('localStorage.getItem("theme")', body)
            self.assertIn("prefers-color-scheme: light", body)
            self.assertIn(':root[data-theme="light"]', body)
            self.assertIn(':root[data-theme="dark"]', body)

    def test_contract_carries_grammar_tokens_and_amber_rule(self):
        """#51 (ADR-0029 §5, §8; ADR-0030 §6): the inlined contract carries
        the card grammar's tokens in all four theme blocks at #45's values,
        the stat-card and card shape tokens, and the amber/caution rule."""
        for view in ("what", "where", "how"):
            _, body = self.get(f"/{view}")
            css = body[body.index("<style>"):]
            blocks = contract_blocks(css)
            for sel, theme in CONTRACT_BLOCKS.items():
                with self.subTest(view=view, block=sel):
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

    def test_how_view_renders_the_three_current_state_groups(self):
        """#96, ADR-0035: a status-v2 card renders Standing / Superseded /
        Now, in that order, the Superseded line as written."""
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
        body = self.get("/how?p=big")[1]
        heads = [body.index(f"<h3>{g}</h3>") for g in ("Standing", "Superseded", "Now")]
        self.assertEqual(heads, sorted(heads))
        self.assertNotIn("<h3>Built</h3>", body)
        self.assertIn("Grill widget plan (Aug 1) → widget shipped (Aug 3)", body)

    def test_how_view_valid_stale_narrative(self):
        r, body = self.get("/how")                 # default: busiest declaring
        self.assertEqual(r.status, 200)
        self.assertIn('aria-current=page>big</a>', body)
        self.assertIn('href="/how?p=small"', body)
        self.assertNotIn("?p=pruned", body)        # undeclared: no view
        self.assertIn("Widget shipped", body)      # narrative shown...
        self.assertIn("stale", body)               # ...but marked stale
        self.assertIn("<b>off-script</b> since 2026-08-04 · 3 runs", body)
        self.assertIn("Ideate ×1 · Build ×1 · off-script ×1</p>", body)
        # stage hue on both sides, current run badged (ticket #71); the
        # off-script run carries no --stage, so it wears the off hue (#17)
        # runs are headerless cards (#55, #44), the now marker a filled ok badge
        self.assertIn('class="o-card run"><div class="o-card-body"><div class="who">'
                      '<b>off-script<span class="o-badge o-ok">now</span>', body)
        self.assertIn('class="o-card run" style="--stage: var(--o-stage-2)">'
                      '<div class="o-card-body"><div class="who"><b>Build</b>', body)
        self.assertIn('class="o-stage-panel stage" style="--stage: var(--o-stage-2)"><b>Build', body)
        self.assertIn("write .claude/skills/x/SKILL.md ×1", body)   # still in the aside's list
        self.assertNotIn('class="o-stage-panel stage"><b>off-script', body)  # never a stated stage
        self.assertNotIn('class="panel', body)
        self.assertIn("used: grilling, implement", body)
        self.assertIn("Stated process", body)
        # the source line beside the stated-process panel (#94, ADR-0032)
        self.assertIn('Stated process</h2><p class="note">process: <code>local-process.md</code></p>',
                      body)
        self.assertNotIn('id="chart"', body)       # no shared filter chrome
        self.assertNotIn("const DATA", body)       # no filter data blob (#83:
        # the theme pin script is shared chrome and does render here)

    def test_how_chassis_off_script_card_and_stage_hues(self):
        """#55 (ADR-0029 §4, #44): Status and the stated-process aside are
        stage panels (6px, a 3px stage-hue rule, dashed when nothing is
        observed), runs and off-script are cards; the section titles carry
        #47's glyphs; off-script's list is collapsed behind `show list`,
        its exclusion note visible. Stage hues are non-text marks only
        (ADR-0007, #71 amendment): every declaration using one is a border."""
        _, body = self.get("/how?p=big")
        self.assertIn('<div class="o-stage-panel status"><h2>'
                      '<span data-icon="clock" aria-hidden="true"></span>Status</h2>', body)
        self.assertIn('<h2><span data-icon="list-check" aria-hidden="true"></span>'
                      "Stated process</h2>", body)
        self.assertIn('<div class="o-card"><div class="o-card-head"><div>'
                      '<h2 class="o-card-title"><span data-icon="route-slash" aria-hidden="true">'
                      '</span>Off-script</h2><p class="o-card-sub">4 events · 4 distinct</p>'
                      '</div></div><div class="o-card-body">', body)
        off = body[body.index("Off-script</h2>"):]
        self.assertLess(off.index('<p class="mk">'), off.index("<details><summary>show list</summary>"))
        self.assertNotIn("<details open", off)
        css = body[body.index("<style>"):body.index("</style>")]
        self.assertRegex(css, r"\.o-stage-panel \{[^}]*border-radius: var\(--o-radius\);"
                              r"[^}]*box-shadow: var\(--o-elev\);")
        self.assertRegex(css, r"\.o-stage-panel \{[^}]*"
                              r"border-left: 3px solid var\(--stage, var\(--o-stage-off\)\);")
        self.assertRegex(css, r"\.o-stage-panel\.none \{[^}]*border-style: dashed;")
        self.assertRegex(css, r"#how \.run \{[^}]*"
                              r"border-left: 3px solid var\(--stage, var\(--o-stage-off\)\);")
        uses = re.findall(r"([\w-]+)\s*:[^;{}]*var\(--(?:o-)?stage", css)
        self.assertTrue(uses)
        for prop in uses:
            self.assertTrue(prop.startswith("border"), prop)
        _, small = self.get("/how?p=small")
        self.assertIn('<div class="warn">', small)
        self.assertRegex(small, r"#how \.warn \{[^}]*border: 1px dashed var\(--o-caution\);")

    def test_former_name_on_how_page_body_and_nowhere_else(self):
        """Ticket #6 / ADR-0018: the how-view's page body says "formerly
        old-big" under the selector for the renamed project; the write under
        the old root is a trail event named relative to the root, so the
        former name appears in that note line only. A never-renamed project has no such line,
        and the ledger, chips and where-view render no former name."""
        _, body = self.get("/how?p=big")
        self.assertIn("formerly old-big", body)
        self.assertEqual(body.count("old-big"), 1)
        self.assertIn("write notes.md ×1", body)   # under the former root
        _, body = self.get("/how?p=small")
        self.assertNotIn("formerly", body)
        for view in ("what", "where"):
            _, body = self.get(f"/{view}")
            self.assertNotIn("old-big", body)
            self.assertNotIn("formerly", body)

    def test_how_view_invalid_and_unknown(self):
        _, body = self.get("/how?p=small")
        self.assertIn("Declaration invalid", body)
        self.assertIn("line 4: unknown key `cmds`", body)
        self.assertIn('</div><p class="note">process: <code>local-process.md</code></p>', body)
        self.assertIn("unbucketed", body)
        self.assertIn("used: implement", body)     # trail still shown
        # the unbucketed lane takes the run's card, in the off hue (#55)
        self.assertIn('<div class="o-card run"><div class="o-card-body"><div class="who">', body)
        self.assertIn('<div class="warn"><b>', body)  # the dashed box, not a card
        self.assertNotIn("Status", body)
        self.assertNotIn('class="o-stage-panel', body)
        _, body = self.get("/how?p=nope")
        self.assertIn('aria-current=page>big</a>', body)  # falls back
        self.assertIn("nope declares no process", body)
        self.assertIn("active days", body)              # tally on invalid too

    def test_what_view_embeds_ledger(self):
        _, body = self.get("/what")
        self.assertIn('"title": "Shipped the widget"', body)
        self.assertIn('"adr": 2', body)
        self.assertIn('"skip": 1', body)           # SKIP rows ride along
        self.assertIn('"raw"', body)               # #38 row tolerated
        self.assertIn('id="ledger"', body)
        self.assertIn('"lost": 1', body)
        self.assertIn("unrecoverable", body)      # #78 one-liner + summary term
        self.assertIn('"empty": 1', body)          # #2 empty row rides along
        self.assertIn('"sub": 1', body)            # #13 subagent note
        self.assertIn("subagents", body)           # what.js renders the note
        self.assertNotIn('"title": "Shipped the widget"',
                         self.get("/where")[1])    # blob is what-view only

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

    def test_blob_cannot_open_a_script_comment(self):
        """A model's text holding `<!--<script>` must not reach the inline
        script raw: the HTML parser would enter script-data-escaped state
        and swallow the page's own closing tag (handover preflight, #57)."""
        _, body = self.get("/what")
        self.assertNotIn("<!--", body)
        self.assertIn(r"\u003c!--\u003cscript>", body)

    def test_where_view_embeds_blob(self):
        _, body = self.get("/where")
        self.assertIn('id="league"', body)
        self.assertIn('"tools"', body)
        self.assertIn('"subd"', body)                 # #13 stat-card data
        self.assertIn("% of tokens", body)            # where.js renders the card's dim line
        self.assertIn("unknown`", body)               # #36 errors card: +n unknown on its dim line
        self.assertNotIn('"cost', body)          # pricing never rendered

    def test_where_league_category_chips_default_deliberate_adds(self):
        """#55: the league renders five category chips — mcp/cli/skill on,
        shell/builtin off — so built-ins don't drown the deliberate adds."""
        _, body = self.get("/where")
        for cat in ("mcp", "cli", "skill"):
            self.assertIn(f'<button class="on" aria-pressed="true"'
                          f' data-t="{cat}">{cat}<span class="ec"></span></button>', body)
        for cat in ("shell", "builtin"):
            self.assertIn(f'<button aria-pressed="false"'
                          f' data-t="{cat}">{cat}<span class="ec"></span></button>', body)
        self.assertIn('"errs"', body)     # #33: the error list rides in the blob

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

    def test_where_view_has_reliability_card(self):
        _, body = self.get("/where")
        card = body[body.index("Reliability</h2>"):body.index("Hook activity</h2>")]
        self.assertIn('id="retries"', card)
        self.assertIn('id="conn"', card)
        self.assertIn('"retries"', body)
        self.assertIn('"conn"', body)

    def test_where_sections_are_cards(self):
        """#56 (ADR-0029 §2, ADR-0030 §3, §4, §10): every where section is a
        titled card with #47's glyph; the tabular ones are card-tables (a
        tinted uppercase header row, .75rem cells, the outer ones at the
        card's 20px); the league's category chips sit in its card header's
        actions, right of the title; the incumbent panel is gone."""
        _, where = self.get("/where")
        sections = (("trophy", "Consumer league"), ("cpu", "Models"),
                    ("plug", "MCP servers"), ("terminal", "CLI tools"),
                    ("hourglass", "Session-start sunk cost"),
                    ("activity", "Reliability"), ("bolt", "Hook activity"))
        for glyph, title in sections:
            self.assertIn(f'<h2 class="o-card-title"><span data-icon="{glyph}"'
                          f' aria-hidden="true"></span>{title}</h2>', where)
        self.assertEqual(where.count('<div class="o-card o-card-table'), 6)   # sunk is a list
        self.assertNotIn('class="panel', where)
        head = where[where.index("Consumer league</h2>"):where.index('id="league"')]
        self.assertIn('<div class="o-card-actions"><div id="cats">', head)
        self.assertIn('<div class="o-card-table-head">', where)          # league rows
        self.assertIn('<summary class="o-card-table-row">', where)
        css = where[where.index("<style>"):where.index("</style>")]
        self.assertRegex(css, r"#where th \{[^}]*background: var\(--o-bg\);[^}]*"
                              r"text-transform: uppercase;")
        # one header type across the card-table grammar: <th> matches the
        # chrome's .o-card-table-head, numeric columns included (#57)
        self.assertRegex(css, r"#where th \{[^}]*font: 500 11px var\(--o-font\);"
                              r"[^}]*letter-spacing: \.04em;")
        self.assertRegex(css, r"#where th\.num \{ font: 500 11px var\(--o-font\); \}")
        self.assertRegex(css, r"#where td \{[^}]*padding: \.75rem;")
        self.assertRegex(css, r"#where :is\(th, td\):first-child \{ padding-left: 20px; \}")
        self.assertNotRegex(css, r"(^|\})\s*\.panel[ ,{]")
        self.assertIn('<span class="o-badge o-ok">${o.ty}</span>', where)
        self.assertNotIn('o-badge o-neutral', where)
        self.assertNotIn('class="pchip"', where)

    def test_where_help_popovers_keep_coverage_gaps_visible(self):
        """#56 (ADR-0030 §4): long notes sit behind each card's help `?` —
        the shared popover markup — and the notes the view fills by id keep
        their ids inside it. Sentences stating a capture start, the shaded
        pre-coverage region or an unknown stay visible under the card title."""
        _, where = self.get("/where")
        for pid in ("lhelp", "mhelp", "mcphelp", "clihelp", "shelp", "rhelp", "hhelp"):
            self.assertIn(serve._help(pid, "")[:-len("</div>")], where)
        for pid, nid in (("mhelp", "mnote"), ("shelp", "snote"),
                         ("rhelp", "rnote"), ("hhelp", "hnote")):
            self.assertIn(f'<div class="o-pop" id="{pid}" popover><span id="{nid}">'
                          "</span></div>", where)
        for cid in ("mcov", "rcov", "hcov"):
            self.assertIn(f'<p class="o-card-sub" id="{cid}"></p>', where)
        fills = {ln.split('"')[1]: ln for ln in where.splitlines()
                 if ln.startswith('document.getElementById("')}
        self.assertIn("capture began ${WHERE.cov.otel", fills["mcov"])
        self.assertIn("capture began ${WHERE.cov.otel", fills["rcov"])
        self.assertIn("the shaded spark region predates it", fills["rcov"])
        self.assertIn("counts with its project unknown", fills["rcov"])
        self.assertIn("Capture began ${WHERE.cov.hook", fills["hcov"])
        self.assertIn("the shaded spark region predates it", fills["hcov"])
        for nid in ("mnote", "rnote", "hnote", "snote"):
            for gap in ("apture began", "predates it", "unknown"):
                self.assertNotIn(gap, fills[nid], nid)
        for sub in ('<p class="o-card-sub">Session lens covers sessions with known usage only',
                    '<p class="o-card-sub">unpaired calls count but carry no duration'):
            self.assertIn(sub, where)
        self.assertIn('<p class="note" id="wcov"></p>', where)

    def test_where_scope_statements_stay_visible(self):
        """#56 review: a card whose scope differs from the filters' — hooks
        (user-scope), sunk cost (all-time) — states it outside the `?`, so a
        project chip never reads as having filtered it."""
        _, where = self.get("/where")
        fills = {ln.split('"')[1]: ln for ln in where.splitlines()
                 if ln.startswith('document.getElementById("')}
        self.assertIn("Hooks are user-scope: project chips don't apply", fills["hcov"])
        self.assertNotIn("user-scope", fills["hnote"])
        sunk = where[where.index("Session-start sunk cost</h2>"):where.index('class="o-card-actions"',
                     where.index("Session-start sunk cost</h2>"))]
        self.assertIn('<p class="o-card-sub">Reads today\'s filesystem, all-time — the window'
                      " doesn't apply, project chips do.</p>", sunk)
        self.assertNotIn("all-time", fills["snote"])

    def test_where_group_rule_only_between_reliability_groups(self):
        """#56 review: the rule above a card-table group row is drawn only where
        a group follows a table — never under the card head's own border."""
        _, where = self.get("/where")
        css = where[where.index("<style>"):where.index("</style>")]
        self.assertIn("#where #retries + .o-card-table-group { border-top:", css)
        self.assertNotIn("div + .o-card-table-group", css)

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

    def test_hidden_chip_renders_marked_with_a_reveal_toggle(self):
        for view in ("what", "where"):
            _, body = self.get(f"/{view}")
            self.assertIn('<button data-p="pruned" data-hidden>', body)
            self.assertIn('<button data-p="big">', body)
            self.assertIn("show hidden (1)", body)
            # the "data still counted" note is unamended (ADR-0009)
            self.assertIn("their data is still counted", body)
            self.assertIn("1 projects have no chip", body)
            # hidden by default, revealed by an ephemeral class, and
            # un-revealing drops the filter it would otherwise leave invisible
            self.assertIn("#chips button[data-hidden] { display: none; }", body)
            self.assertIn('classList.toggle("reveal", S.reveal)', body)
            self.assertIn("S.active.delete(b.dataset.p)", body)
        # a hidden project's ledger rows are untouched
        self.assertIn("Paragraph entry", self.get("/what")[1])

    def test_no_reveal_toggle_when_nothing_is_hidden(self):
        """A db no run has observed yet hides nothing — presence is stored,
        never taken at render time. A db predating the table (upgraded code,
        no run since) must render too: the server cannot create it."""
        for drop in ("DELETE FROM project_presence", "DROP TABLE project_presence"):
            self.assertNotIn("show hidden", self.serve_once(drop))

    def serve_once(self, sql):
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
                c.request("GET", "/what")
                body = c.getresponse().read().decode()
                c.close()
            finally:
                server.shutdown()
                server.server_close()
        self.assertNotIn("data-hidden>", body)   # the CSS rule always ships
        return body

    def test_filter_state_rides_session_storage_across_views(self):
        """Issue #10: chips, window, preset and the reveal state are saved
        per tab on every change and restored before the first render, so a
        what ↔ where switch keeps the filter. On restore a hidden project's
        chip comes back active only with the reveal state that showed it
        (ADR-0009). The how-view has no filter chrome, but its ?p= writes
        the active chip, so the project looked at is selected on return."""
        for view in ("what", "where"):
            _, body = self.get(f"/{view}")
            self.assertIn('sessionStorage.setItem("filter"', body)
            self.assertIn('sessionStorage.getItem("filter")', body)
            self.assertIn('S.reveal ? "#chips button" : "#chips button:not([data-hidden])"', body)
            self.assertIn('restore() || applyPreset("14")', body)
            # the how-view is chosen by ?p=, so the nav link carries the active chip
            self.assertIn("""querySelector('header nav a[href^="/how"]').href""", body)
        self.assertIn('active: [p]', self.get("/how")[1])

    def test_chart_columns_keyboard_accessible(self):
        """Ticket #50 P2: day columns and cells are focusable buttons with
        an Enter/Space handler — presets are not the only time filter."""
        for view in ("what", "where"):
            _, body = self.get(f"/{view}")
            self.assertIn('tabindex="0" role="button"', body)
            self.assertIn('addEventListener("keydown"', body)

    def test_header_visual_per_view_over_one_day_set(self):
        """ADR-0028 (#35): the what view mounts a session heatmap keyed by
        four radio stat cards where the where view mounts the token chart; the
        selection is one set of days on both, saved with the filter, and
        the rendered vocabulary is actions / decisions, never did / decided
        (the stored headers and the blob keep Did / Decided)."""
        _, what = self.get("/what")
        _, where = self.get("/where")
        self.assertIn("function renderHeat()", what)
        self.assertNotIn("function renderChart()", what)
        self.assertIn("function renderChart()", where)
        self.assertNotIn("function renderHeat()", where)
        self.assertIn('id="wtiles"', what)
        self.assertNotIn('id="wsum"', what)
        self.assertIn('["adrs", "ADRs"]', what)
        for body in (what, where):
            self.assertIn("days: [...S.days]", body)      # the set rides sessionStorage
            self.assertIn("toggleDay(col.dataset.date, e.shiftKey)", body)
            self.assertIn("shift-click for a range", body)
            self.assertNotIn("a second bar", body)
            self.assertNotIn(" did \\u00b7", body)
            self.assertNotIn("decided`", body)
        self.assertIn('SECTION_LABEL = { Did: "Actions", Decided: "Decisions" }', what)
        self.assertIn('"name": "Did"', what)                # stored header untouched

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
            r, _ = self.get("/what")
            self.assertEqual(r.status, 200)
            self.assertLess(time.monotonic() - t0, 2)
        finally:
            writer.rollback()
            writer.close()

    def test_one_shell_on_every_view(self):
        """#52 (ADR-0029 §1, ADR-0030 §1, §3): what, where and how render
        through one shell — a top bar (brand, theme toggle), a nav row with a
        glyph per view and the current one marked, a page header (pretitle,
        title, description, actions slot), then the page body."""
        titles = {"what": "What", "where": "Where", "how": "How"}
        pretitle = {"what": "synced through 2026-08-06 · 9 sessions",
                    "where": "synced through 2026-08-06 · 9 sessions",
                    "how": "synced through 2026-08-06"}
        for view in VIEW_NAMES:
            with self.subTest(view=view):
                _, body = self.get(f"/{view}")
                marks = ['<header>', '<div class="o-topbar">', '<b class="o-brand">hindsight</b>',
                         '<button id="theme"></button>', '<nav class="o-navrow">',
                         '<div class="o-page-head">',
                         f'<div class="o-pretitle">{pretitle[view]}</div>',
                         f'<h1 class="o-page-title">{titles[view]}</h1>',
                         '<p class="o-page-desc">', '<div class="o-actions"',
                         '<main class="o-page-body">']
                at = [body.index(m) for m in marks]
                self.assertEqual(at, sorted(at))
                self.assertLess(body.index("</nav>"), body.index("</header>"))
                # the nav: hrefs exactly /what /where /how, each with its
                # glyph — the how link stays relative, or the control sync's
                # `header nav a[href^="/how"]` lookup finds nothing (#45)
                nav = body[body.index('<nav class="o-navrow">'):body.index("</nav>")]
                for v, glyph in VIEW_NAMES.items():
                    self.assertRegex(nav, rf'<a href="/{v}"[^>]*><span data-icon="{glyph}"'
                                          rf' aria-hidden="true"></span>{v}</a>')
                self.assertIn(f'<a href="/{view}" aria-current=page>', nav)
                self.assertEqual(nav.count("aria-current"), 1)
                self.assertNotIn("//", nav)
        self.assertIn("the process actually followed", self.get("/how")[1])

    def test_actions_slot_holds_the_window_controls_except_on_how(self):
        """#52: presets, clear and hide cache reads sit in the page header's
        actions slot on what and where; on how the slot is empty."""
        for view in ("what", "where"):
            _, body = self.get(f"/{view}")
            head = body[body.index('<div class="o-page-head">'):body.index("<main")]
            self.assertIn('<div class="o-actions" id="ctl">', head)
            for w in ("7", "14", "28", "90", "all"):
                self.assertIn(f'<button data-w="{w}">{w}</button>', head)
            self.assertIn('<button id="tclear">clear</button>', head)
            self.assertIn('id="hidecr"> hide cache reads', head)
        _, body = self.get("/how")
        self.assertIn('<div class="o-actions"></div>', body)
        self.assertNotIn('id="ctl"', body)

    def test_page_body_order(self):
        """#52 (ADR-0029 §1, ADR-0030 §4): banners, then the project chips
        with their note, then — on what and where — the header visual as the
        first card, titled with its glyph and the hint as subtitle, holding
        the chart mount; the view's own sections follow. Where's coverage
        line sits after the chips. On how the selector is the chip row."""
        cards = {"what": ("calendar", "Sessions per day", 'id="wtiles"'),
                 "where": ("chart-bar", "Tokens per day", 'id="tiles"')}
        for view, (glyph, title, content) in cards.items():
            with self.subTest(view=view):
                _, body = self.get(f"/{view}")
                page = body[body.index('<main class="o-page-body">'):]
                card = (f'<div class="o-card"><div class="o-card-head"><div>'
                        f'<h2 class="o-card-title"><span data-icon="{glyph}"'
                        f' aria-hidden="true"></span>{title}</h2>'
                        f'<p class="o-card-sub">click a day to filter to it')
                order = ['class="breakage problem"', '<div id="chips">',
                         "projects have no chip", card, "shift-click for a range",
                         '<div class="o-card-body"><div id="chart"></div></div></div>',
                         content]
                at = [page.index(m) for m in order]
                self.assertEqual(at, sorted(at))
                self.assertNotIn("o-card", page[:page.index(card)])   # the first card
        _, where = self.get("/where")
        self.assertLess(where.index('<div id="chips">'), where.index('id="wcov"'))
        self.assertLess(where.index('id="wcov"'), where.index("Tokens per day"))
        _, how = self.get("/how")
        page = how[how.index('<main class="o-page-body">'):]
        self.assertLess(page.index('class="breakage problem"'), page.index('<div id="hsel">'))
        self.assertNotIn('id="chips"', how)

    def test_card_chassis_in_shared_chrome(self):
        """#52 (ADR-0029 §2, §4): the card chassis rides the shared chrome on
        every view — the card radius and elevation tokens, the 65px ruled
        header, 20px body — inside the 1320px container."""
        for view in VIEW_NAMES:
            _, body = self.get(f"/{view}")
            css = body[body.index("<style>"):body.index("</style>")]
            for rule in ("border-radius: var(--o-radius-card)", "box-shadow: var(--o-elev)",
                         "min-height: 65px", "max-width: 1320px"):
                self.assertIn(rule, css, view)

    def test_stat_cards_on_what_and_where(self):
        """#53 (ADR-0029 §2, §5, §6; ADR-0030 §3, §7, §8): stat cards replace
        the tiles on both views — label, value, a delta against the prior
        window, a dim line for the extras, a trend spark split into runs.
        Cost cards (where's four token cards and errors) hue their delta,
        up problem and down ok; every other delta is dim; caution never."""
        for view, grid in (("what", "wtiles"), ("where", "tiles")):
            with self.subTest(view=view):
                _, body = self.get(f"/{view}")
                css = body[body.index("<style>"):body.index("</style>")]
                self.assertIn(f'<div class="o-stat-grid" id="{grid}"></div>', body)
                self.assertNotIn('class="tile', body)
                self.assertNotIn(".tile", css)
                for mark in ('class="o-stat-card"', 'class="o-delta', 'class="o-trend-spark"',
                             "<small>", 'data-icon="arrow-', "\\u2014"):
                    self.assertIn(mark, body)
                # the spark breaks between non-adjacent days and at gaps; a lone day is a dot
                self.assertIn("addDays(days[i - 1], 1) !== d", body)
                self.assertIn('class="dot"', body)
                # no prior window under a day set or all, or reaching before the first synced day
                self.assertIn("if (S.days.size || !S.tFrom || !first) return null;", body)
                self.assertIn("if (from < first) return null;", body)
                # the arrow glyphs replace their fallback once the cards render
                self.assertIn(f'fillIcons(document.getElementById("{grid}"))', body)
                self.assertIn("font: 600 var(--o-stat-size)", css)
                self.assertIn(".o-stat-card { margin: 0; padding: 20px;", css)
                self.assertRegex(css, r"\.o-delta \{[^}]*color: var\(--o-dim\)")
                self.assertIn(".o-delta.o-up { color: var(--o-problem-text); }", css)
                self.assertIn(".o-delta.o-down { color: var(--o-ok-text); }", css)
                self.assertNotRegex(css, r"\.o-delta[^{]*\{[^}]*caution")
                self.assertRegex(css, r"\.o-trend-spark \.area \{[^}]*fill-opacity: var\(--o-wash-spark\)")
        _, what = self.get("/what")
        css = what[what.index("<style>"):what.index("</style>")]
        # what's four cards stay the radio group keying the heat; the pressed one wears a 2px top bar
        self.assertIn('data-k="${c.k}" aria-pressed="${c.pressed}"', what)
        self.assertIn("hs.statCard({ k, label: l, pressed: k === heatKey,", what)
        self.assertRegex(css, r'button\.o-stat-card\[aria-pressed="true"\]::before \{[^}]*height: 2px;')
        self.assertIn("unrecoverable", what)
        # the analysis cards gap a day whose sessions are all pending
        self.assertIn("if (!r.pend) c.live.add(r.id);", what)
        # §8: undated rows can't be windowed — never counted in the prior window
        self.assertIn("totals(ROWS.filter(r => r.d && hs.inProj(r.p) && pw(r.d)))[0]", what)
        _, where = self.get("/where")
        self.assertIn("(d ? win(d) : undated)", where)
        self.assertIn("t = sum(hs.inWin, true), prev = pw && sum(pw)", where)
        self.assertIn("const all = val4(t);", where)
        # the delta hue rides the four token cards and errors only
        self.assertIn('["input", 0, 1], ["output", 1, 1], ["cache create", 2, 1],'
                      ' ["cache read", 3, 1], ["sessions", 4], ["tool calls", 5],'
                      ' ["errors", 6, 1], ["subagents", 7]', where)

    def test_breakage_tier_is_a_filled_badge(self):
        """#52 (ADR-0030 §9): the tier is a filled badge on its banner —
        problem on the problem fill, informational on the ok fill."""
        for view in VIEW_NAMES:
            _, body = self.get(f"/{view}")
            self.assertIn('<div class="breakage problem"><span class="o-badge o-problem">'
                          "problem</span>", body)
            css = body[body.index("<style>"):body.index("</style>")]
            self.assertRegex(css, r"\.o-badge \{[^}]*border-radius: var\(--o-radius\);")
            # every role styled on its fill/on pair (#54 owed caution and neutral)
            for role in ("ok", "caution", "problem", "neutral"):
                self.assertRegex(css, rf"\.o-badge\.o-{role} \{{ background: var\(--o-{role}-fill\);"
                                      rf" color: var\(--o-{role}-on\); \}}")
        body = self.serve_once("UPDATE breakage SET acknowledged_at = NULL;"
                               " DELETE FROM project_presence")
        self.assertIn('<div class="breakage informational"><span class="o-badge o-ok">'
                      "informational</span>", body)

    def test_capture_breakage_banner_says_capture_stopped(self):
        """Condition 6 (#84): capture, not ingest, and it stopped."""
        body = self.serve_once(
            "INSERT INTO breakage (at, tier, condition, source, session_id)"
            " VALUES ('2026-08-06T00:00:00Z', 'problem', 6, 'capture', 'sx');"
            " DELETE FROM project_presence")
        banner = body[body.index("session sx"):]
        banner = banner[:banner.index("</div>")]
        self.assertNotIn("ingest continued", banner)
        self.assertIn("capture stopped appending for this session until resolved", banner)
        self.assertIn("<b>transcript rewritten</b>", body)
        self.assertNotIn("transcript shape changed", banner)

    def test_cross_check_banner_has_its_own_heading(self):
        """Condition 4 (#89): a token gap, not a shape change."""
        body = self.serve_once(
            "UPDATE breakage SET acknowledged_at = 'x';"
            "INSERT INTO breakage (at, tier, condition, source, day, new_share)"
            " VALUES ('2026-08-06T00:00:00Z', 'problem', 4, 'cross-check',"
            " '2026-08-05', -0.06); DELETE FROM project_presence")
        self.assertIn("<b>input-side tokens disagree</b>", body)
        self.assertNotIn("transcript shape changed", body)

    def test_what_ledger_is_one_card_table(self):
        """#54 (ADR-0029 §2, ADR-0030 §10): the ledger is one card-table —
        a tinted uppercase header row, day headings as tinted group rows,
        .75rem cells with the outer ones at the card's 20px — over the same
        <details> rows, so the session anchor (ADR-0023) and its
        outside-filter line are untouched."""
        _, what = self.get("/what")
        css = what[what.index("<style>"):what.index("</style>")]
        self.assertIn('<div class="o-card o-card-table"><div class="o-card-table-head">'
                      "<span>project</span><span>session</span><span>entry</span></div>"
                      '<div id="ledger"></div></div>', what)
        self.assertIn('out += `<h2 class="o-card-table-group">${day ?? "undated"}</h2>`', what)
        self.assertNotIn('class="day"', what)
        for sel in (r"\.o-card-table-head", r"\.o-card-table-group"):
            self.assertRegex(css, sel + r"[^{]*\{[^}]*background: var\(--o-bg\);[^}]*"
                                        r"text-transform: uppercase;")
        self.assertRegex(css, r"\.o-card-table-row \{[^}]*display: grid;[^}]*"
                              r"padding: \.75rem 20px;[^}]*column-gap: 1\.5rem;")
        self.assertIn('<summary class="o-card-table-row">', what)
        self.assertIn('<div class="row srow o-card-table-row">', what)
        # the session anchor and the open-row handling, unchanged in substance
        self.assertIn('querySelectorAll("#ledger details[open]")', what)
        self.assertIn('document.querySelector(`#ledger details[data-id="${CSS.escape(want)}"]`)', what)
        self.assertIn("el.open = true; el.scrollIntoView(); anchored = true;", what)
        self.assertIn("is outside the current filter", what)

    def test_what_status_marks_are_filled_badges(self):
        """#54 (ADR-0029 §2, §8; #48): each session status is a filled badge
        carrying its word before the row text — pending on caution, lost and
        refused on problem; empty, the project, the continuation and
        subagent notes and the ADR count on ok — the neutral grey read too
        dark behind its text, so no record chip carries it."""
        _, what = self.get("/what")
        for role, word in (("caution", "pending"), ("problem", "lost"), ("problem", "refused"),
                           ("ok", "empty")):
            self.assertIn(f'<span class="o-badge o-{role}">{word}</span>', what)
        for mark in ('<span class="o-badge o-ok" title="${esc(r.p)}">${esc(r.p)}</span>',
                     '<span class="o-badge o-ok">${r.cont}</span>',
                     '<span class="o-badge o-ok" title="subagent transcripts',
                     '<span class="o-badge o-ok">${r.adr} ADR</span>'):
            self.assertIn(mark, what)
        for old in ('class="pchip"', 'class="cont"', 'class="adr"'):
            self.assertNotIn(old, what)
        self.assertNotIn('o-badge o-neutral', what)

    def test_what_leaves_trivial_sessions_out_and_says_how_many(self):
        """Trivial (what-pass SKIP) sessions are left out of what's ledger,
        heat and cards; the chip note, after the hidden mention, counts the
        ones the current filter leaves out. Where still counts their tokens."""
        _, what = self.get("/what")
        _, where = self.get("/where")
        note = what[what.index('projects have no chip'):]
        self.assertLess(note.index('<span id="trivial"></span>'), note.index("</p>"))
        self.assertNotIn('id="trivial"', where)
        self.assertIn("const ROWS = WHAT.filter(r => !trivial(r));", what)
        self.assertIn("trivial session${nt === 1 ? \"\" : \"s\"} excluded", what)
        self.assertNotIn('o-ok">trivial</span>', what)   # no trivial row is drawn

    def test_help_popover_on_what_not_on_how(self):
        """#54 (ADR-0029 §2, ADR-0030 §4, §5): what's `?` sits in the
        Sessions per day card's actions, the hint stays its subtitle, and
        the popover carries ADR-0028 §3's counting rule verbatim. The
        platform popover opens and dismisses it (no script), floating at
        --o-elev-float; the `?` is the fallback the glyph replaces."""
        _, what = self.get("/what")
        card = what[what.index('<div class="o-card">'):what.index('<div class="o-card-body">')]
        self.assertLess(card.index('<p class="o-card-sub">click a day'),
                        card.index('<div class="o-card-actions">'))
        self.assertIn('<button class="o-help" popovertarget="whelp" aria-label="help">'
                      '<span data-icon="help-circle" aria-hidden="true">?</span></button>'
                      '<div class="o-pop" id="whelp" popover>', card)
        pop = card[card.index('id="whelp" popover>'):]
        pop = pop[pop.index(">") + 1:pop.index("</div>")]
        adr = next((serve.REPO / "docs" / "adr").glob("0028-*.md")).read_text()
        rule = next(ln for ln in adr.splitlines() if ln.startswith("3. "))[3:]
        self.assertEqual(re.sub(r"<[^>]+>", "", pop), re.sub(r"\*\*|`", "", rule))
        css = what[what.index("<style>"):what.index("</style>")]
        self.assertRegex(css, r"\.o-pop \{[^}]*box-shadow: var\(--o-elev-float\);")
        self.assertRegex(css, r"\.o-card-actions \{[^}]*margin-left: auto;")
        self.assertNotIn("showPopover", what)
        self.assertNotIn('class="o-help"', self.get("/how")[1])

    def test_icons_asset_inlined_with_its_tabler_notice(self):
        """#52 (ADR-0029 §7, ADR-0030 §2): every glyph of #47's table, keyed
        by its Tabler name, in one inlined asset whose header credits Tabler
        Icons; placeholders are filled as 16px stroke-2 inline SVG."""
        for view in VIEW_NAMES:
            _, body = self.get(f"/{view}")
            notice = one_line(body[:body.index("const ICONS = {")][-600:])
            for part in ("3.48.0", "Paweł Kuna", "MIT", "derived from Tabler Icons"):
                self.assertIn(part, notice, view)
            self.assertIn("const ICONS = {", body)
            for name, path in GLYPHS.items():
                self.assertIn(f'"{name}": "{path}"', body, name)
            self.assertIn('viewBox="0 0 24 24" width="16" height="16" fill="none"'
                          ' stroke="currentColor" stroke-width="2"'
                          ' stroke-linecap="round" stroke-linejoin="round"', body)
            self.assertIn("[data-icon]", body)
            # own glyphs only: an inherited key (toString, __proto__) keeps the fallback
            self.assertIn("Object.hasOwn(ICONS, el.dataset.icon) && ICONS[el.dataset.icon]", body)
        _, how = self.get("/how?p=small")
        self.assertIn('<span data-icon="alert-triangle" aria-hidden="true"></span>'
                      "Declaration invalid", how)

    def test_breakage_banner_on_every_view_open_rows_only(self):
        """Issue #15: the open breakage row is a tier-coloured banner on
        what, where and how; the acknowledged one is gone."""
        for view in ("what", "where", "how"):
            _, body = self.get(f"/{view}")
            self.assertIn('class="breakage problem"', body, view)
            self.assertIn("assistant.message.usage present in 100% of records"
                          " under 2.1.1, 12% under 2.1.2 — sessions since 2026-08-04",
                          body, view)
            self.assertIn("acknowledge-breakage 1", body, view)
            self.assertNotIn("user.effort", body, view)


VIEW_NAMES = {"what": "list", "where": "chart-pie", "how": "route"}   # view → nav glyph
# #47's glyph table, verbatim (spec #50), keyed by Tabler name (ADR-0030 §2)
GLYPHS = {
    "list": "M9 6h11M9 12h11M9 18h11M5 6v.01M5 12v.01M5 18v.01",
    "chart-pie": "M10 3.2a9 9 0 1 0 10.8 10.8a1 1 0 0 0-1-1h-6.8a2 2 0 0 1-2-2v-7a.9 .9 0 0 0-1-.8M15 3.5a9 9 0 0 1 5.5 5.5h-4.5a1 1 0 0 1-1-1v-4.5",
    "route": "M3 19a2 2 0 1 0 4 0a2 2 0 0 0-4 0M19 7a2 2 0 1 0 0-4a2 2 0 0 0 0 4M11 19h5.5a3.5 3.5 0 0 0 0-7h-8a3.5 3.5 0 0 1 0-7h4.5",
    "calendar": "M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-12a2 2 0 0 1-2-2zM16 3v4M8 3v4M4 11h16",
    "chart-bar": "M3 13h6v7h-6zM15 8h6v12h-6zM9 4h6v16h-6z",
    "trophy": "M8 21h8M12 17v4M7 4h10M17 4v8a5 5 0 0 1-10 0v-8M3 9a2 2 0 1 0 4 0a2 2 0 1 0-4 0M17 9a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    "cpu": "M5 5h14v14h-14zM9 9h6v6h-6zM3 10h2M3 14h2M10 3v2M14 3v2M21 10h-2M21 14h-2M14 21v-2M10 21v-2",
    "plug": "M9.8 6l8.2 8.2l-2 2a5.8 5.8 0 1 1-8.2-8.2zM4 20l3.5-3.5M15 4l-3.5 3.5M20 9l-3.5 3.5",
    "terminal": "M5 7l5 5l-5 5M12 19h7",
    "hourglass": "M6.5 7h11M6 20v-2a6 6 0 1 1 12 0v2a1 1 0 0 1-1 1h-10a1 1 0 0 1-1-1zM6 4v2a6 6 0 1 0 12 0v-2a1 1 0 0 0-1-1h-10a1 1 0 0 0-1 1z",
    "activity": "M3 12h4l3 8l4-16l3 8h4",
    "bolt": "M13 3v7h6l-8 11v-7h-6l8-11",
    "clock": "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 8v4l3 3",
    "list-check": "M3.5 5.5l1.5 1.5l2.5-2.5M3.5 11.5l1.5 1.5l2.5-2.5M3.5 17.5l1.5 1.5l2.5-2.5M11 6h9M11 12h9M11 18h9",
    "route-slash": "M3 19a2 2 0 1 0 4 0a2 2 0 0 0-4 0M19 7a2 2 0 1 0 0-4a2 2 0 0 0 0 4M11 19h5.5a3.5 3.5 0 0 0 0-7h-8a3.5 3.5 0 0 1 0-7h4.5M3 3l18 18",
    "alert-triangle": "M12 9v4M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636-2.87l-8.106-13.536a1.914 1.914 0 0 0-3.274 0zM12 16h.01",
    "help-circle": "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 17v.01M12 13.5a1.5 1.5 0 0 1 1-1.5a2.6 2.6 0 1 0-3-4",
    "arrow-up": "M12 5v14M18 11l-6-6M6 11l6-6",
    "arrow-down": "M12 5v14M18 13l-6 6M6 13l6 6",
}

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


class DriftTest(unittest.TestCase):
    """Ticket #81: the static where.html can't import the vocabulary (kept
    uninterpolated by design, #80) — detect divergence instead, the same
    pattern as the model-pin test in test_analyze."""

    def test_where_html_category_buttons_are_the_consumer_types(self):
        buttons = re.findall(r'data-t="([^"]+)"',
                             (serve.ASSETS / "where.html").read_text())
        self.assertEqual(sorted(buttons), sorted(analyze.CONSUMER_TYPES))
        self.assertEqual(len(buttons), len(set(buttons)))   # one chip each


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
                for view in ("what", "where", "how"):
                    c = http.client.HTTPConnection("127.0.0.1", port)
                    c.request("GET", f"/{view}")
                    r = c.getresponse()
                    body = r.read().decode()
                    c.close()
                    self.assertEqual(r.status, 200)
                    if view != "how":
                        self.assertIn('"range": [null, null]', body)
                self.assertIn("synced through never", body)
                self.assertIn("No project declares a process", body)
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
