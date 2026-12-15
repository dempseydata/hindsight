"""The shell's JSON, /api/shell (ticket #169; ADR-0047 §3; scenarios S4, S5,
S11, S13): the values the old views' HTML shows, as data, on the same store."""
import contextlib
import html
import http.client
import io
import json
import re
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from test_fixture_store import Served
from test_helpers import build_empty_store, build_fixture_store


class ShellApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.s = Served(*build_fixture_store(Path(cls.tmp.name), breakage=True))
        status, body = cls.s.get("/api/shell")
        assert status == 200, status
        cls.shell = json.loads(body)
        cls.how = cls.s.get("/how")[1]   # the old banner, as How still renders it

    @classmethod
    def tearDownClass(cls):
        cls.s.close()
        cls.tmp.cleanup()

    def request(self, path, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server.server_address[1])
        try:
            c.request("GET", path, headers={"Host": host} if host else {})
            r = c.getresponse()
            return r.status, r.getheader("Content-Type"), r.read()
        finally:
            c.close()

    def test_is_json(self):
        status, ctype, _ = self.request("/api/shell")
        self.assertEqual((status, ctype), (200, "application/json"))

    def test_matches_the_old_header_values(self):
        """S4: chips in token order, hidden, tail, synced-through, range and
        session count, as the old Where's header showed them on this store
        before it cut over (#171; the old page's figures, frozen here)."""
        self.assertEqual(self.shell["chips"], ["atlas", "beacon", "cobalt", "ember", "fjord", "delta"])
        self.assertEqual(self.shell["hidden"], ["ember"])   # the fixture's gone folder (S6)
        self.assertEqual(self.shell["tail"], 2)
        self.assertEqual(self.shell["synced"], "2026-08-31")
        self.assertEqual(self.shell["sessions"], 365)
        self.assertEqual(self.shell["range"], ["2026-03-01", "2026-08-31"])
        self.assertIn("synced through 2026-08-31", self.how)

    def test_carries_the_breakage_banner_as_data(self):
        """S4 (owed from #167): the banner's id, tier, heading and text, the
        same words the old banner shows."""
        old = re.findall(r'<div class="breakage (\w+)">.*?<b>(.*?)</b> (.*?) <code>analyze\.py'
                         r' acknowledge-breakage (\d+)</code>', self.how)
        self.assertEqual(len(old), 1)
        self.assertEqual([(b["tier"], b["heading"], b["text"], str(b["id"])) for b in self.shell["breakage"]],
                         [(t, html.unescape(h), html.unescape(x), i) for t, h, x, i in old])
        self.assertEqual(self.shell["breakage"][0]["condition"], 1)

    def test_refuses_a_rebound_host(self):
        # S11
        status, _, body = self.request("/api/shell", "evil.example")
        self.assertEqual(status, 403)
        self.assertNotIn(b"chips", body)
        self.assertEqual(self.request("/api/shell", "localhost")[0], 200)

    def test_answers_under_a_held_write_and_writes_nothing(self):
        # S13: WAL, so the read never queues behind the writer's lock
        db = Path(self.tmp.name) / "hindsight.db"
        writer = sqlite3.connect(db)
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("INSERT INTO sessions (id, project, transcript_path, date, status)"
                       " VALUES ('held', 'atlas', 'x', '2026-08-31', 'pending')")
        try:
            t0 = time.monotonic()
            status, _, body = self.request("/api/shell")
            self.assertEqual(status, 200)
            self.assertLess(time.monotonic() - t0, 2)
            self.assertEqual(json.loads(body)["sessions"], self.shell["sessions"])
        finally:
            writer.rollback()
            writer.close()

    def test_leaves_one_request_record(self):
        # S13: the stdlib request log is the view-use record; serve.log captures it
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.request("/api/shell")
        lines = [l for l in err.getvalue().splitlines() if '"GET ' in l]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r'"GET /api/shell HTTP/1\.1" 200')


class EmptyShellTest(unittest.TestCase):
    def test_reads_never_without_error(self):
        """S5: no sync yet: synced is null (the shell says never), no chips,
        no banner, and the request succeeds."""
        with tempfile.TemporaryDirectory() as tmp:
            s = Served(build_empty_store(Path(tmp)), tmp)
            try:
                status, body = s.get("/api/shell")
            finally:
                s.close()
        self.assertEqual(status, 200)
        shell = json.loads(body)
        self.assertIsNone(shell["synced"])
        self.assertEqual((shell["chips"], shell["hidden"], shell["breakage"]), ([], [], []))
        self.assertEqual(shell["sessions"], 0)


if __name__ == "__main__":
    unittest.main()
