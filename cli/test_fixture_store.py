"""The synthetic fixture store (ticket #167): built by test_helpers, served
through make_server, it holds what restyle-scenarios.md's Test data
requirements list. Asserted at the HTTP boundary, on the pages and the
JSON the bundle renders."""
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

import how
import serve
from test_helpers import build_empty_store, build_fixture_store


def blob(page, name):
    start = page.index(f"const {name} = ") + len(f"const {name} = ")
    return json.JSONDecoder().raw_decode(page, start)[0]


class Served:
    """A server over one built store, the house master pointed at its own."""

    def __init__(self, db, projects_dir, claude_md=None):
        self.server = serve.make_server(0, db, projects_dir)
        self.patch = unittest.mock.patch.object(how, "USER_CLAUDE_MD", claude_md or how.USER_CLAUDE_MD)
        self.patch.start()
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01},
                         daemon=True).start()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1])
        c.request("GET", path)
        r = c.getresponse()
        body = r.read().decode()
        c.close()
        return r.status, body

    def close(self):
        self.patch.stop()
        self.server.shutdown()
        self.server.server_close()


class FixtureStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.s = Served(*build_fixture_store(Path(cls.tmp.name)))
        cls.data = json.loads(cls.s.get("/api/shell")[1])
        cls.what = json.loads(cls.s.get("/api/what")[1])
        cls.where = json.loads(cls.s.get("/api/where")[1])

    @classmethod
    def tearDownClass(cls):
        cls.s.close()
        cls.tmp.cleanup()

    def test_views_serve(self):
        for path in ("/what", "/where", "/how"):
            self.assertEqual(self.s.get(path)[0], 200, path)

    def test_pending_sessions_form_a_backlog(self):
        # W5: the backlog's figures, as /api/what exposes them: what the
        # insight strip computes (harness ui.test.mjs checks the page)
        pend = [r for r in self.what if r.get("pend")]
        self.assertEqual(len({r["id"] for r in pend}), 7)
        self.assertEqual(min(r["d"] for r in pend), "2026-08-28")

    def test_only_the_last_days_are_pending(self):
        conn = sqlite3.connect(Path(self.tmp.name) / "hindsight.db")
        pending = [d for (d,) in conn.execute("SELECT date FROM sessions WHERE status = 'pending'")]
        conn.close()
        self.assertTrue(pending)
        self.assertGreater(min(pending), "2026-08-27")

    def test_the_default_store_has_no_open_breakage(self):
        self.assertEqual(self.data["breakage"], [])

    def test_synced_range_gives_the_90_day_window_a_whole_prior_window(self):
        first, last = self.data["range"]
        self.assertEqual((first, last), ("2026-03-01", "2026-08-31"))
        self.assertEqual(self.data["synced"], "2026-08-31")

    def test_a_gap_day_and_a_zero_token_day(self):
        days = {r["d"]: r["t"] for r in self.data["days"]}
        self.assertNotIn("2026-07-15", days)
        self.assertNotIn("2026-07-15", {r["d"] for r in self.what})
        self.assertEqual(days["2026-07-20"], [0, 0, 0, 0])

    def test_chips_a_tail_a_hidden_project_and_a_worktree(self):
        self.assertEqual(set(self.data["chips"]),
                         {"atlas", "beacon", "cobalt", "delta", "ember", "fjord"})
        self.assertEqual(self.data["tail"], 2)              # gamma and the scratch path
        self.assertEqual(self.data["hidden"], ["ember"])
        self.assertNotIn("atlas--claude-worktrees-spike", {r["p"] for r in self.what})

    def test_status_variety_on_the_ledger(self):
        for flag in ("lost", "empty", "skip", "raw", "sub", "adr"):
            self.assertTrue(any(r.get(flag) for r in self.what), flag)

    def test_token_source_changes_inside_the_range(self):
        cov = self.where["cov"]
        self.assertGreater(cov["src"]["otel"], 0)
        self.assertGreater(cov["src"]["v1"], 0)
        self.assertEqual(cov["otel"], "2026-04-01")
        self.assertEqual(cov["hook"], "2026-04-15")

    def test_consumers_errors_connections_latency_hooks_and_sunk_cost(self):
        calls = {}
        for r in self.where["tools"]:
            calls[r["c"]] = calls.get(r["c"], 0) + r["n"]
        self.assertEqual((calls["four-calls"], calls["five-calls"]), (4, 5))
        self.assertGreaterEqual(len({e["c"] for e in self.where["errs"]}), 2)
        self.assertIn("failed", {c["st"] for c in self.where["conn"]})
        self.assertTrue(self.where["lat"])
        self.assertTrue(self.where["retries"])
        self.assertTrue(self.where["hooks"])
        self.assertGreater(len({s["cat"] for s in self.where["sunk"]}), 1)

    def how(self, p):
        status, body = self.s.get(f"/api/how?p={p}")
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_how_house_master_off_script_boundaries_and_a_stale_narrative(self):
        j = self.how("atlas")
        self.assertTrue(j["declaration"]["source"].startswith("house master "))
        self.assertEqual([(s["name"], s["hue"]) for s in j["stages"]], [
            ("Ideate", "stage-1"), ("Plan", "stage-2"), ("Design", "stage-3"), ("Build", "stage-4"),
            ("Review", "stage-review"), ("Release", "stage-release"), ("Learn", "stage-5")])
        self.assertTrue(all(s["count"] for s in j["stages"]))
        off = {r["hue"] for r in j["runs"] if r["stage"] == "off-script"}
        self.assertEqual(off, {"stage-off"})                      # H4: off-script marks
        self.assertEqual(list(j["boundaries"]), ["/clear"])
        items = {o["name"]: o for o in j["off_script"]}           # #194: each with its sessions
        self.assertEqual(items["/tidy"]["sessions"][:2], [
            {"id": "fx0243", "day": "2026-06-30", "title": "Fixture work item 243 on atlas", "steps": ["tidy"]},
            {"id": "fx0221", "day": "2026-06-19", "title": None, "steps": ["tidy", "tdd"]}])
        self.assertEqual(items["notes/scratch.md"]["sessions"], [
            {"id": "fx0341", "day": "2026-08-19", "title": "Fixture work item 341 on atlas", "steps": []}])
        nar = j["narrative"]
        self.assertEqual(dict(nar["groups"])["Superseded"], ["Batch export (Jun 1) → streamed export (Jul 2)"])
        self.assertTrue(nar["stale"])

    def test_how_local_processes(self):
        beacon = self.how("beacon")
        self.assertEqual(beacon["declaration"]["source"], "local-process.md")
        self.assertEqual([s["hue"] for s in beacon["stages"]], ["stage-1", "stage-2", "stage-3", "stage-4"])
        self.assertEqual(dict(beacon["narrative"]["groups"])["Now"], [])     # invalid narrative: nothing
        cobalt = {s["name"]: s["hue"] for s in self.how("cobalt")["stages"]}
        self.assertEqual((cobalt["Ship"], cobalt["Reflect"]), ("stage-1", "stage-3"))   # the ramp cycles
        delta = {s["name"]: (s["hue"], s["count"]) for s in self.how("delta")["stages"]}
        self.assertEqual(delta["REVIEW"][0], "stage-review")
        self.assertEqual(delta["review"][0], "stage-review")
        self.assertEqual(delta["Code review"], ("stage-3", 0))              # nothing observed

    def test_how_invalid_declaration_and_no_runs(self):
        fjord = self.how("fjord")
        self.assertEqual(fjord["declaration"]["state"], "invalid")
        self.assertEqual({t["hue"] for t in fjord["trail_sessions"]}, {"stage-off"})   # unbucketed marks
        gamma = self.how("gamma")
        self.assertEqual((gamma["runs"], gamma["narrative"]), ([], None))
        self.assertEqual(self.how("")["projects"], ["atlas", "beacon", "cobalt", "delta", "fjord", "gamma"])


class OtherStoresTest(unittest.TestCase):
    def test_no_backlog_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Served(*build_fixture_store(Path(tmp), backlog=False))
            try:
                what = json.loads(s.get("/api/what")[1])
            finally:
                s.close()
            conn = sqlite3.connect(Path(tmp) / "hindsight.db")
            pending = conn.execute("SELECT COUNT(*) FROM sessions WHERE status = 'pending'").fetchone()[0]
            conn.close()
        self.assertFalse(any(r.get("pend") for r in what))
        self.assertEqual(pending, 0)

    def test_an_opt_in_breakage_shows_its_banner(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Served(*build_fixture_store(Path(tmp), breakage=True))
            try:
                rows = json.loads(s.get("/api/shell")[1])["breakage"]
            finally:
                s.close()
        self.assertEqual([b["tier"] for b in rows], ["problem"])
        self.assertIn("present in 90% of records under 9.1.0, 40% under 9.2.0", rows[0]["text"])

    def test_empty_store_pages_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Served(build_empty_store(Path(tmp)), tmp)
            try:
                for path in ("/what", "/where", "/how"):
                    self.assertEqual(s.get(path)[0], 200, path)
                self.assertIsNone(json.loads(s.get("/api/shell")[1])["synced"])
            finally:
                s.close()
