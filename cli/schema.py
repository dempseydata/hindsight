"""The store's schema and its migrations: `init_db` opens or creates the DB.

Its own module (#114) so that the capture hook opens the store without
importing `analyze`, and through it the eval gate (`eval/score.py`, ADR-0040
§1). A broken gate then fails the analysis run, serve and how loudly, and
never silently stops capture. `analyze` re-exports what moved here.
"""
import hashlib
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from home import private
from redact import redact

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  project TEXT,
  transcript_path TEXT NOT NULL,
  date TEXT,
  cli_version TEXT,
  size INTEGER,
  status TEXT NOT NULL DEFAULT 'pending',  -- pending -> done | empty | lost | failed; partial = retryable
  skipped_records INTEGER,  -- also the substrate-scanned marker: NULL = never scanned
  audited_size INTEGER,  -- transcript size the audit entry covers (#73); NULL = never audited
  folder_identity INTEGER,  -- workspace folder inode at SessionStart (ADR-0018); NULL = no hook row
  attribution_source TEXT,  -- 'hook' | 'operator' | NULL meaning name-only (ADR-0018)
  fails INTEGER NOT NULL DEFAULT 0,  -- failed runs in a row under fail_version (#116)
  fail_version TEXT  -- the prompt version those runs failed under; NULL = never failed
);
CREATE TABLE IF NOT EXISTS audit (
  session_id TEXT PRIMARY KEY REFERENCES sessions(id),
  project TEXT,
  skip INTEGER NOT NULL,
  markdown TEXT,
  prompt_version TEXT NOT NULL,
  model TEXT NOT NULL,
  adr_count INTEGER
);
CREATE TABLE IF NOT EXISTS tool_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL REFERENCES sessions(id),
  agent_id TEXT,       -- subagent that emitted it (issue #13); NULL = the parent's own
  tool_use_id TEXT,
  name TEXT,
  at TEXT,
  result_at TEXT,
  file_path TEXT,
  message_id TEXT,     -- API id of the emitting message: message-lens join to usage
  consumer_type TEXT,  -- 'skill' | 'mcp' | 'cli' | 'shell' | 'builtin' (ticket #42)
  consumer TEXT,
  mcp_tool TEXT,
  is_error INTEGER,    -- from the paired tool_result; NULL when never paired
  error_text TEXT      -- a failed result's content, verbatim (ADR-0027); NULL = not captured
);
CREATE TABLE IF NOT EXISTS status_narrative (
  project TEXT PRIMARY KEY,
  ledger_hash TEXT NOT NULL,     -- sha256 of the run ledger plus ADR headers it was written from (#96)
  narrative TEXT NOT NULL,       -- {"Standing": [...], "Superseded": [...], "Now": [...]} (v1: Built/Reversed/Now)
  prompt_version TEXT NOT NULL,
  model TEXT NOT NULL,
  generated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS command_grains (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL REFERENCES sessions(id),
  agent_id TEXT,
  command TEXT NOT NULL,  -- the <command-name> text, verbatim (ticket #61)
  at TEXT
);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL REFERENCES sessions(id),
  agent_id TEXT,
  message_id TEXT,
  at TEXT,
  model TEXT,
  input_tokens INTEGER NOT NULL,
  output_tokens INTEGER NOT NULL,
  cache_creation_input_tokens INTEGER NOT NULL,
  cache_read_input_tokens INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS subagent_transcripts (
  -- a subagent transcript filed under its parent session (issue #13); not a
  -- sessions row. size is the growth watermark, as sessions.size is for the parent
  session_id TEXT NOT NULL REFERENCES sessions(id),
  agent_id TEXT NOT NULL,
  path TEXT NOT NULL,
  size INTEGER NOT NULL,
  PRIMARY KEY (session_id, agent_id)
);
CREATE TABLE IF NOT EXISTS field_histogram (
  -- the schema-drift guard's evidence (issue #15): per session so every
  -- rescan wipe keeps it exact; the guard SUMs it per record version
  session_id TEXT NOT NULL REFERENCES sessions(id),
  version TEXT NOT NULL,   -- the record's own `version`; '' when it has none
  scope TEXT NOT NULL,     -- <type> | <type>.message[.usage|.content[.<block>]]
  key TEXT NOT NULL,       -- a key present under scope; '*' = units counted
  n INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS breakage (
  -- a run-level observation that the transcript shape moved (issue #15):
  -- ingest continued, the rows since may be thin; cleared by the operator
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,          -- the run that saw it
  tier TEXT NOT NULL,        -- 'problem' | 'informational'
  condition INTEGER NOT NULL,  -- 1 key thinned | 2 key added | 3 skipped spike
  old_version TEXT,          -- the comparison version (NULL for condition 3)
  new_version TEXT,          -- the newest version
  key TEXT,                  -- '<scope>.<key>' (NULL for condition 3)
  old_share REAL NOT NULL,   -- presence share under old (3: the recent median)
  new_share REAL NOT NULL,   -- presence share under new (3: this run's share)
  since TEXT,                -- first session day under new_version
  acknowledged_at TEXT       -- NULL = open, on every view's banner
);
CREATE TABLE IF NOT EXISTS excluded_sessions (
  id TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS blobs (
  hash TEXT PRIMARY KEY,
  content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backstop_state (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS change_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observed_at TEXT NOT NULL,
  source TEXT NOT NULL,
  path TEXT NOT NULL,
  before_hash TEXT REFERENCES blobs(hash),
  after_hash TEXT REFERENCES blobs(hash)
);
CREATE TABLE IF NOT EXISTS project_presence (
  folder_identity INTEGER,  -- folder inode; NULL for a name-only project (ADR-0018)
  name TEXT NOT NULL,       -- an encoded project name this identity has carried
  first_seen TEXT NOT NULL,  -- run timestamp this (identity, name) pairing was first seen
  last_seen TEXT NOT NULL,   -- run timestamp of its most recent observation
  present INTEGER NOT NULL  -- this name resolved, on disk, to this identity when last observed
);
CREATE TABLE IF NOT EXISTS sunk_cost (
  project TEXT,            -- NULL: user scope, paid by every project's sessions
  category TEXT NOT NULL,  -- 'claude-md' | 'skill' | 'command' | 'mcp'
  plugin TEXT,             -- plugin key when the item ships in a plugin
  name TEXT NOT NULL,
  path TEXT NOT NULL,
  tokens INTEGER NOT NULL
);
"""


def store_blob(conn, content):
    """Content-addressed storage of the redacted content: identical content
    stored once, secrets never (risk 1). Redaction is idempotent, so an
    unchanged file keeps its hash and raises no change event."""
    content = redact(content)
    h = hashlib.sha256(content.encode()).hexdigest()
    conn.execute("INSERT OR IGNORE INTO blobs (hash, content) VALUES (?, ?)",
                 (h, content))
    return h


def init_db(db_path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # The ingest listener writes beneath every run; a write after a
    # minute-long model call must wait for it, not fail at the 5 s default.
    conn = sqlite3.connect(db_path, timeout=30)
    # WAL (issue #12): readers never queue behind a writer, and a page
    # held open in serve.py never blocks a commit here or in the listener.
    # Persistent in the file — whichever writer opens it first switches it.
    conn.execute("PRAGMA journal_mode=WAL")
    private(db_path)   # after WAL, so the sidecars exist to be closed
    conn.executescript(SCHEMA)
    # PRAGMA user_version gates the accreting migration sniffs (ticket #50):
    # each runs exactly once per db, so the #43 drops are never a standing
    # destructive startup side effect and the #42/#61 wipes can't re-fire.
    v = conn.execute("PRAGMA user_version").fetchone()[0]
    # Ticket #4 / ADR-0018: sessions gain a folder identity and its
    # attribution source. Ahead of the gate, not inside it, because the #22
    # and #61 refills below run adr_count, which reads former names by
    # folder identity (ticket #6) — the column must exist before any refill.
    # Existing rows predate the hook and stay name-only (both NULL) until
    # the operator command stamps them. Idempotent, like the indexes.
    # Issue #13 likewise: agent_id on the substrate tables, ahead of the
    # gate for the same refills. Existing rows are the parent's own (NULL);
    # subagent transcripts of already-synced sessions arrive through
    # invalidate_grown on the next run — no data migration.
    # ADR-0027 likewise: error_text on tool_events, ahead of the gate
    # because every refill below inserts it; the v9 sniff does the refill.
    for table, col in (("sessions", "folder_identity INTEGER"),
                       ("sessions", "attribution_source TEXT"),
                       ("tool_events", "agent_id TEXT"),
                       ("usage", "agent_id TEXT"),
                       ("command_grains", "agent_id TEXT"),
                       ("tool_events", "error_text TEXT"),
                       ("sessions", "fails INTEGER NOT NULL DEFAULT 0"),  # #116
                       ("sessions", "fail_version TEXT")):
        if col.split()[0] not in {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
    if v < 1:
        _migrate(conn)
    if v < 2:
        # Ticket #38: what-pass refusals stored as skip=0 entries by runs
        # predating the contract gate (the backfill import included) —
        # delete the rows and reprocess the sessions from their transcripts.
        conn.execute("UPDATE sessions SET status='pending' WHERE id IN"
                     " (SELECT session_id FROM audit"
                     "  WHERE skip=0 AND markdown NOT LIKE '###%')")
        conn.execute("DELETE FROM audit"
                     " WHERE skip=0 AND markdown NOT LIKE '###%'")
        conn.execute("PRAGMA user_version = 2")
        conn.commit()
    if v < 3:
        # Ticket #61: command grains are new — rescan every scanned session
        # whose transcript survives so existing sessions gain their grains
        # (the forced rescan also heals the two prefix-truncated event tails
        # found by #59). Since ticket #87 the derivers do it: a surviving
        # transcript is captured by the sweep and its `v1` rows re-derived
        # in one transaction. A vanished transcript keeps its old rows.
        conn.execute("PRAGMA user_version = 3")
        conn.commit()
    if v < 4:
        # Ticket #73: resumed sessions were never rescanned, so their tails
        # never reached the db. The re-audit gate needs its own watermark —
        # an audit written before this migration covered the transcript at
        # the size then recorded, so `size` is the only evidence of what it
        # saw. Never-audited sessions stay NULL. No wipe here: the next
        # run's invalidate_grown tops up every grown session's substrate.
        if "audited_size" not in {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}:
            conn.execute("ALTER TABLE sessions ADD COLUMN audited_size INTEGER")
        conn.execute("UPDATE sessions SET audited_size = size"
                     " WHERE id IN (SELECT session_id FROM audit)")
        conn.execute("PRAGMA user_version = 4")
        conn.commit()
    if v < 5:
        # Ticket #74 / ADR-0014 redated stored days here; the redate went
        # with ticket #86 (ADR-0031 §5): a v1 day is frozen as stored.
        conn.execute("PRAGMA user_version = 5")
        conn.commit()
    if v < 7:  # v6 was the identity columns, now added above the gate
        # Ticket #5 / ADR-0018: presence becomes a history of (identity,
        # name, first_seen, last_seen) rather than one row per project
        # name, so a rename keeps every name an identity has carried
        # instead of overwriting it. A fresh db already has the new shape
        # from SCHEMA; a pre-#5 db's rows become their name's first (and
        # so far only) observation — the true first-seen run predates this
        # column and isn't recoverable.
        cols = {r[1] for r in conn.execute("PRAGMA table_info(project_presence)")}
        if "name" not in cols:
            now = datetime.now(timezone.utc).isoformat()
            old = conn.execute(
                "SELECT project, present FROM project_presence").fetchall()
            # Explicit BEGIN: sqlite3 autocommits DDL outside a transaction,
            # so a crash between the DROP and the INSERT below would leave
            # the new, empty shape durable — which the guard above then
            # reads as "already migrated", losing every row for good.
            conn.execute("BEGIN")
            conn.execute("DROP TABLE project_presence")
            conn.execute("""
                CREATE TABLE project_presence (
                  folder_identity INTEGER,
                  name TEXT NOT NULL,
                  first_seen TEXT NOT NULL,
                  last_seen TEXT NOT NULL,
                  present INTEGER NOT NULL
                )""")
            conn.executemany(
                "INSERT INTO project_presence (folder_identity, name,"
                " first_seen, last_seen, present) VALUES (NULL, ?, ?, ?, ?)",
                [(name, now, now, present) for name, present in old])
        conn.execute("PRAGMA user_version = 7")
        conn.commit()
    if v < 8:
        # Issue #15: the field histogram is new — rescan every scanned
        # session whose transcript survives so the drift baseline covers
        # the whole corpus (after #13's subagent fix, per ADR-0019). The
        # derivers do it, as for v3; a vanished transcript keeps its old rows.
        conn.execute("PRAGMA user_version = 8")
        conn.commit()
    if v < 9:
        # ADR-0027 / ticket #32: error text is new — rescan every scanned
        # session whose transcript survives so its failed calls carry their
        # text. The derivers do it, as for v3/v8; a vanished transcript
        # keeps its old rows with error_text NULL: counted, not captured.
        conn.execute("PRAGMA user_version = 9")
        conn.commit()
    if v < 10:
        _migrate_v10(conn)
    if v < 11:
        # Ticket #86 (ADR-0039 §1): the audit row's copy of the day goes;
        # every view reads the day through session_day.
        if "date" in {r[1] for r in conn.execute("PRAGMA table_info(audit)")}:
            conn.execute("ALTER TABLE audit DROP COLUMN date")
        conn.execute("PRAGMA user_version = 11")
        conn.commit()
    if v < 12:
        # Ticket #88 (ADR-0039 §1): condition 3's baseline goes with it.
        conn.execute("DROP TABLE IF EXISTS scan_runs")
        conn.execute("PRAGMA user_version = 12")
        conn.commit()
    if v < 13:
        _migrate_v13(conn)
    # Message-lens join indexes — after the gate, so a pre-#42 db grows the
    # columns before they're indexed.
    conn.executescript(
        "CREATE INDEX IF NOT EXISTS idx_tool_events_message"
        " ON tool_events(message_id);"
        " CREATE INDEX IF NOT EXISTS idx_usage_message ON usage(message_id);"
        " CREATE INDEX IF NOT EXISTS idx_field_histogram_session"
        " ON field_histogram(session_id);")
    return conn


def _migrate_v13(conn):
    """Risk 1: redact the backstop blobs stored before redaction. A changed
    blob gets a new hash, every reference moves to it, and the old row goes.
    Then VACUUM: deleted rows leave their bytes in page slack, and old
    versions of a secret can sit there from long-gone rows too (measured on a
    real store: none in any table, still in the file until the VACUUM).
    The version moves only after the VACUUM, so a busy store retries it at
    the next open; the blob pass is idempotent."""
    for h, content in conn.execute("SELECT hash, content FROM blobs").fetchall():
        new = store_blob(conn, content)
        if new == h:
            continue
        for col in ("before_hash", "after_hash"):
            conn.execute(f"UPDATE change_events SET {col} = ? WHERE {col} = ?", (new, h))
        conn.execute("UPDATE backstop_state SET value = ? WHERE value = ?", (new, h))
        conn.execute("DELETE FROM blobs WHERE hash = ?", (h,))
    conn.commit()
    try:
        conn.execute("VACUUM")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError as e:
        print(f"v13 VACUUM deferred to the next open: {e}", file=sys.stderr)
        return
    conn.execute("PRAGMA user_version = 13")
    conn.commit()


# v10 (ticket #84, ADR-0031, ADR-0039 §1-§8): additive only. Every new table
# and column the v2 audit core needs lands here, even where a later ticket
# is the first to write it; the drops come in v11 (#86) and v12 (#88).
V10_TABLES = (
    # raw store: one verbatim transcript line per row, zlib-compressed alone;
    # a rowid table, since deriver state reads the rowid (ADR-0039 §2)
    """CREATE TABLE IF NOT EXISTS raw_records (
      session_id TEXT NOT NULL,
      agent_id TEXT,              -- NULL for the parent transcript
      byte_offset INTEGER NOT NULL,
      line BLOB NOT NULL,         -- zlib of the exact line bytes, newline included
      captured_at TEXT NOT NULL   -- ISO UTC, trailing Z
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_raw_records_key"
    " ON raw_records(session_id, ifnull(agent_id, ''), byte_offset)",
    # the transcript registry, one row per (session, agent); outlives compaction
    """CREATE TABLE IF NOT EXISTS transcripts (
      session_id TEXT NOT NULL,
      agent_id TEXT,
      path TEXT NOT NULL,
      high_water INTEGER NOT NULL DEFAULT 0,  -- file bytes captured so far
      last_hash TEXT,          -- sha256 of the last captured line's bytes
      last_size INTEGER,       -- that line's length, so verifying is one seek
      folder_identity INTEGER  -- parent row: inode of cwd at SessionStart (ADR-0018)
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_transcripts_key"
    " ON transcripts(session_id, ifnull(agent_id, ''))",
    """CREATE TABLE IF NOT EXISTS records_index (
      session_id TEXT NOT NULL,
      agent_id TEXT,
      byte_offset INTEGER NOT NULL,
      type TEXT,
      uuid TEXT,
      timestamp TEXT,
      provenance TEXT NOT NULL  -- 'raw' | 'v1' | 'compacted'
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_records_index_key"
    " ON records_index(session_id, ifnull(agent_id, ''), byte_offset)",
    "CREATE INDEX IF NOT EXISTS idx_records_index_uuid ON records_index(uuid)",
    """CREATE TABLE IF NOT EXISTS deriver_state (
      deriver TEXT NOT NULL,
      session_id TEXT NOT NULL,
      raw_rowid INTEGER NOT NULL,  -- newest raw_records rowid at the last derivation
      PRIMARY KEY (deriver, session_id)
    )""",
    """CREATE TABLE IF NOT EXISTS health (
      source TEXT PRIMARY KEY,  -- 'listener' | 'capture' | 'analysis'
      last_success TEXT,
      last_error TEXT,
      error_text TEXT,
      failing_since TEXT,  -- the first error after a success; NULL once one succeeds
      detail TEXT          -- JSON (analysis: active raw limit, held count)
    )""",
    # the OTel histogram (ADR-0037 §4), per session like field_histogram
    """CREATE TABLE IF NOT EXISTS otel_histogram (
      session_id TEXT NOT NULL,
      service_name TEXT NOT NULL,
      service_version TEXT NOT NULL,
      event_name TEXT NOT NULL,
      key TEXT NOT NULL,  -- an attribute key; '*' = events counted
      n INTEGER NOT NULL
    )""",
)

BREAKAGE_V10 = (
    # breakage: per-day, per-session, per-deriver and OTel rows share the
    # table, so the shares relax to nullable (ADR-0039 §6)
    """CREATE TABLE breakage_v10 (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      at TEXT NOT NULL,
      tier TEXT NOT NULL,
      condition INTEGER NOT NULL,  -- 1 thinned | 2 added | 3 skipped spike (history)
                                   -- | 4 cross-check | 5 unparseable | 6 rewritten
      old_version TEXT,
      new_version TEXT,
      key TEXT,
      old_share REAL,
      new_share REAL,
      since TEXT,
      acknowledged_at TEXT,
      source TEXT,      -- e.g. 'capture', 'otel'
      session_id TEXT,
      day TEXT,
      derivers TEXT
    )""",
    "INSERT INTO breakage_v10 (id, at, tier, condition, old_version, new_version,"
    " key, old_share, new_share, since, acknowledged_at) SELECT id, at, tier,"
    " condition, old_version, new_version, key, old_share, new_share, since,"
    " acknowledged_at FROM breakage",
    "DROP TABLE breakage",
    "ALTER TABLE breakage_v10 RENAME TO breakage",
)


def _migrate_v10(conn):
    """One transaction for the schema (a crash leaves v9 whole), then the
    space setting, which only a full VACUUM outside it can apply."""
    conn.execute("BEGIN")
    for stmt in V10_TABLES:
        conn.execute(stmt)
    # Idempotent like the column sniffs above the gate, so a db re-entering
    # the gate never fails or loses a column.
    if [r[3] for r in conn.execute("PRAGMA table_info(breakage)")
            if r[1] == "old_share"] == [1]:
        for stmt in BREAKAGE_V10:
            conn.execute(stmt)
    # provenance on every derived table; every existing row is v1, and so is
    # every row the v1 scan writes until the derivers replace it (#87)
    for t in ("usage", "tool_events", "command_grains", "field_histogram"):
        if "provenance" not in {r[1] for r in conn.execute(f"PRAGMA table_info({t})")}:
            conn.execute(f"ALTER TABLE {t} ADD COLUMN provenance TEXT NOT NULL DEFAULT 'v1'")
    conn.execute("PRAGMA user_version = 10")
    conn.commit()
    conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
    conn.execute("VACUUM")


def _migrate(conn):
    """One-shot migrations for dbs predating tickets #22/#42/#43 — every
    step is a no-op on a db created fresh from SCHEMA."""
    # Ticket-#22 columns on tables from earlier tickets — CREATE IF NOT
    # EXISTS can't add columns to a live db.
    for table, col in (("sessions", "skipped_records"), ("audit", "adr_count")):
        if col not in {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} INTEGER")
    # Ticket-#42 grains on a pre-#42 db: add the columns; the derivers
    # re-derive every session whose transcript survives (ticket #87). A
    # session whose transcript vanished keeps its old rows — grain columns
    # NULL, unknown rather than a false zero.
    if "consumer_type" not in {r[1] for r in conn.execute("PRAGMA table_info(tool_events)")}:
        for col in ("message_id TEXT", "consumer_type TEXT", "consumer TEXT",
                    "mcp_tool TEXT", "is_error INTEGER"):
            conn.execute(f"ALTER TABLE tool_events ADD COLUMN {col}")
        # The old rows were scanned before dedup existed — the
        # records streaming one response repeated its tool_use blocks. One
        # row per call, in place, since their transcripts can't be rescanned.
        # ponytail: NULL-id rows stay undeduped — no key to pair them on.
        conn.execute(
            "DELETE FROM tool_events WHERE tool_use_id IS NOT NULL AND id NOT IN"
            " (SELECT MIN(id) FROM tool_events GROUP BY session_id, tool_use_id)")
        conn.commit()
    # Ticket-#43 why-pass removal (ADR-0006) on a pre-cut db: drop the
    # findings/evidence/runs tables and their rows (the raw model outputs
    # stay cached on disk under local-data/), and the change_events link
    # column that pointed into findings (ALTER ... DROP COLUMN needs
    # SQLite >= 3.35 — acceptable in a one-shot sniff, not on every start).
    conn.executescript("DROP TABLE IF EXISTS evidence;"
                       " DROP TABLE IF EXISTS findings; DROP TABLE IF EXISTS runs;")
    if "finding_id" in {r[1] for r in conn.execute("PRAGMA table_info(change_events)")}:
        conn.execute("ALTER TABLE change_events DROP COLUMN finding_id")
    conn.commit()
