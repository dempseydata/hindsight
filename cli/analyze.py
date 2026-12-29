#!/usr/bin/env python3
"""Hindsight analysis-run entrypoint — the what-pass (ticket #17).

On-demand, end to end: syncs new sessions from a transcript archive into
`sessions` (hindsight's own `claude -p` analysis sessions excluded by prompt
signature, ADR-0003), extracts per ADR-0002 (indexed pieces, sidecar uuid
map, 180K chunk cap — cli/extract.py), then per session runs the frozen
what-pass over the extract (-> `audit`; multi-part sessions get the merge
call). The why-pass and its findings/evidence/runs tables were removed
wholesale per ADR-0006 (ticket #43) — v1 is two views, what and where.

Derivation fills the where-view measurement substrate (tickets #22, #42)
from the raw store, one versioned deriver per table (ticket #87): every
session with newly captured records is parsed whole into `tool_events` (tool_use/tool_result paired by
id, deduped across streamed records, each call carrying its consumer
classification, error flag, and emitting message id — the message-lens join
to usage), `usage` (per-API-response token counts by model, deduped by
message id), and `command_grains` (ticket #61: user-typed slash commands,
parsed verbatim from <command-name> markers — a typed command injects its
skill with no Skill tool call, so it is invisible to tool_events), making
tokens per session/day/project plain-SQL questions regardless of OTEL
coverage. Unknown record types are counted-and-skipped, never fatal.
The mechanical ADR count (ADR-0004) is computed from tool_events onto each
audit row at assemble time — "ADRs touched", never model-derived; NULL, not
a false zero, when a session was never scanned.

After the session loop the status-narrative pass runs (ADR-0012, ticket
#68): per declaring project, the how-view run ledger plus the project's
ADR headers (cli/how.py, ADR-0035) is hashed, and when it, the prompt
version or the model changed, one model call writes a Standing/Superseded/
Now card into `status_narrative` (#96) —
write-time gated by the eval's floors (eval/score.py), never on page load.

Then the silent-change backstop runs (ticket #21):
snapshots of the ~/.claude text-config surface, structural
installed_plugins.json diffs, and project `.claude` git commits, stored as
content-addressed blobs with one change_events table (diffs are render-time,
not stored). The first capture is a silent baseline. Renders nowhere in v1
(ADR-0006) — capture only.

The sunk-cost scan (ticket #24) then rebuilds `sunk_cost`: what a session
pays at start before the first prompt — the CLAUDE.md chain with @-imports
expanded, skill and command descriptions, MCP config — itemised per project
(user-scope rows carry NULL project), plugins as a grouping level, the
plugin registry keyed by install path so a skill behind duplicate install
records counts once. Full replace per run.

Idempotent: a session already `done` is never reprocessed. Model outputs are
cached on disk; an invalid/failed output is left uncached so the next run
retries it. Subscription-limit exhaustion (the model runner raises
LimitExhausted) pauses the run cleanly — sessions not yet reached stay
`pending`/`partial` and the next run resumes them. A session with no parent
raw records and no cached extract is `lost` — terminal, never retried
(ticket #78, ADR-0015, revised by issue #79).

Every day bucket is the operator's local day off the stored UTC instant
(ADR-0014); `HINDSIGHT_TZ=<IANA name>` pins that zone, unset is the host's
(issue #1). A session's day is read through `session_day` alone: a `v1`
session's stored day, else the local day of its earliest records-index
timestamp (ADR-0031 §5, ticket #86).

Compaction (ADR-0034, ticket #92) deletes a session's raw records once its
newest record is `HINDSIGHT_RAW_DAYS` old (default 90, `0` never) and no
deriver or the what-pass still holds it; a bad value compacts nothing and
errors the run.

The schema-drift guard (issue #15, ADR-0020) runs once derivation has left
no session due (ADR-0038 §3): the histogram deriver counts every key it sees
per record `version` into `field_histogram`, and check_drift compares the
newest version's shape with the nearest earlier one against FIELD_CONTRACT,
the union of the derivers' declarations (ADR-0037 §3). A trip is a
`breakage` row — banner on every view, notification when the rows may be
thin — and the run carries on; `acknowledge-breakage` closes it. The CLI's
own version is a log line per run, never a trigger.

Usage: analyze.py [--root DIR] [--db PATH] [--work-dir DIR] [--log]
       analyze.py attribute <synced-name> <folder> [--before ISO-8601]
                            [--db PATH] [--projects-dir DIR]
                                stamp a folder's identity onto pre-hook sessions
                                (ADR-0018); the next run re-keys them
       analyze.py acknowledge-breakage <id> [--db PATH]
                                close one breakage row; its new version is the
                                drift comparison's baseline from then. Never rescans

The nightly is a scheduled *invocation* of this on-demand command, not a
background process (ADR-0001 amendment 2026-08-24). launchd calendar jobs
run on wake if the Mac was asleep at 03:00, and are skipped if powered off.
`/hindsight:ops install` writes it (hindsight.py); it runs with `--log`.
"""
import argparse
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import zlib
import tempfile
import zoneinfo
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
from substrate import (  # noqa: E402
    COMMAND_GRAINS_REQUIRES, COMMAND_GRAINS_VERSION, FIELD_HISTOGRAM_REQUIRES,
    FIELD_HISTOGRAM_VERSION, TOOL_EVENTS_REQUIRES, TOOL_EVENTS_VERSION,
    USAGE_REQUIRES, USAGE_VERSION, _is_live, adr_count, derive_command_grains,
    derive_field_histogram, derive_tool_events, derive_usage, NotSynced, record_count)
import extract  # noqa: E402
from sunk_cost import PLUGINS_FILE, plugin_entries, scan_sunk_cost  # noqa: E402
from home import PAUSED, TOKEN_VAR, home, log_to, oauth_token  # noqa: E402
from schema import SCHEMA, init_db, store_blob  # noqa: E402  #114: the store's own module, re-exported
from capture import (REWRITTEN, capture, now as stamp, transcript_key,  # noqa: E402
                     write_health)

DEFAULT_TRANSCRIPTS = Path.home() / ".claude" / "projects"
DEFAULT_DB = home() / "hindsight.db"
# Rebuildable caches live in the plugin data directory (ADR-0036, amended for
# #79); the nightly plist carries CLAUDE_PLUGIN_DATA. Unset — a run from a
# working copy — keeps them in the gitignored local-data/.
DEFAULT_WORK_DIR = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or REPO / "local-data") / "analysis"
DEFAULT_CLAUDE_DIR = Path.home() / ".claude"
# The workspace layout (each dir one project repo) — CLI-overridable.
DEFAULT_PROJECTS_DIR = Path.home() / "Documents" / "Claude"


# Day bucketing (ADR-0014, ticket #74): timestamps are stored UTC, every
# calendar-day bucket is the operator's local day. One SQL fragment and one
# Python equivalent, so the two can never drift apart.
def day_sql(col):
    return f"substr(datetime({col}, 'localtime'), 1, 10)"


def apply_tz():
    """`HINDSIGHT_TZ` (issue #1, ADR-0014 amended): an IANA name pins the
    day-bucket zone; unset is the host's. SQLite's `localtime` and Python's
    `astimezone()` both read libc, so one `TZ` + `tzset()` moves both
    bucket paths together. An unknown name is one stderr line and the host
    zone, never a crash — libc would otherwise take it silently as UTC."""
    # ponytail: process-global — every localtime call in this process and
    # the `claude -p` child it spawns moves with it, not just the buckets
    # (nothing else here reads local time; timestamps are written UTC-aware).
    # A ZoneInfo-aware local_day plus a registered SQLite function is the
    # scoped upgrade if that ever matters.
    name = os.environ.get("HINDSIGHT_TZ")
    if not name:
        return
    try:
        zoneinfo.ZoneInfo(name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        print(f"HINDSIGHT_TZ={name!r} is not an IANA zone name; using the"
              " host zone", file=sys.stderr)
        return
    os.environ["TZ"] = name
    time.tzset()


# At import, before any query: every entrypoint that buckets a day imports
# this module (serve, how, import_backfill), so the pin applies to all.
apply_tz()


def local_day(ts):
    """Local calendar day of a stored UTC timestamp. A bare `YYYY-MM-DD` is
    already a bucket and passes through untouched — converting one twice
    would shift it a day west. Anything unparseable keeps the old prefix
    slice rather than vanishing."""
    s = str(ts or "")
    if "T" not in s:
        return s[:10]
    dt = parse_ts(s)
    return dt.astimezone().strftime("%Y-%m-%d") if dt else s[:10]


def parse_ts(s):
    """Aware datetime of an ISO-8601 stamp (a trailing 'Z' accepted, a naive
    stamp read as UTC), or None when unparseable."""
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

# The ~/.claude text-config surface (ticket #21): the top-level operator-
# editable text configs. Plugins are diffed structurally from their own file;
# transcripts, caches and binaries are not config.
# ponytail: a fixed filename list — widen (agents/, hooks/, commands/) if a
# silent change ever lands outside it.
BACKSTOP_SURFACE = ("CLAUDE.md", "settings.json", "settings.local.json",
                    "keybindings.json", "mcp.json")
# backstop_state marker key: present once the silent baseline is recorded.
BASELINE_KEY = "__baseline__"

# what-v3 (ticket #79, ADR-0016): the extract is bracketed by the
# instructions — framed as data, output contract restated after it — so the
# model audits the transcript's last turn instead of answering it. Gated by
# eval/what_run.py. what-v2 carried the #19 ride-along repairs (firmer SKIP,
# stated-rationale Decided lines), unmeasured by design.
PROMPT_VERSION = "what-v3"
STATUS_VERSION = "status-v2"  # the how-view current-state card (ADR-0035, #96); v1 kept as the record
# The ADR-0002 model pin. Was single-sourced from eval/corpus.json; the eval
# harness retired with the why-pass (ADR-0006), so the pin lives here now.
MODEL = "claude-haiku-4-5-20251001"
PROMPTS_DIR = REPO / "cli" / "prompts"
WHAT_PROMPT = (PROMPTS_DIR / f"{PROMPT_VERSION}.txt").read_text()
MERGE_PROMPT = (PROMPTS_DIR / "merge-v1.txt").read_text()
STATUS_PROMPT = (PROMPTS_DIR / f"{STATUS_VERSION}.txt").read_text()
EXTRACT_SLOT = "{{EXTRACT}}"


def what_prompt(extract, template=None):
    """Assemble the what-pass call. A template carrying EXTRACT_SLOT brackets
    the extract (what-v3+); one without is a pure prefix (what-v1/v2). Shared
    with eval/what_run.py so the eval runs exactly what production sends."""
    template = WHAT_PROMPT if template is None else template
    if EXTRACT_SLOT in template:
        return template.replace(EXTRACT_SLOT, extract, 1)
    return template + "\n" + extract


sys.path.insert(0, str(REPO / "eval"))
from score import contract_v2, ledger_prompt, parse  # noqa: E402  the eval's floors are the write-time gate
CALL_TIMEOUT = 300

# ADR-0003 self-exclusion: hindsight's own claude -p analysis sessions are
# recognised by prompt signature and never enter the inventory.
ANALYSIS_SIGS = (
    "You are generating one audit-log entry",
    "The following are audit-log entries",
    "You are analyzing a transcript extract",
    "You are writing the status card",
)

# One home per analyze<->serve contract fact (ticket #81). Python consumers
# import these; the rest (Where's category chips, serve.LEAGUE_CATS, in their
# display order; the what-prompt's section names as prose) are pinned by drift
# tests instead —
# detect divergence, don't prevent it (the model-pin pattern).
STATUSES = ("pending", "partial", "done", "empty", "lost", "failed")
# Selectable = retryable, i.e. awaiting (re)analysis — which is why the
# what-view rendering `partial` as "synced, not yet analyzed" is deliberate,
# not an oversight.
SELECTABLE = ("pending", "partial")
SELECTABLE_SQL = "(" + ", ".join(f"'{s}'" for s in SELECTABLE) + ")"
LOST = "lost"  # what serve.py reads: no parent raw records, no cached extract (#79)
# #116: MAX_FAILS failed runs in a row park a session `failed` under that
# prompt version. A new prompt or a grown transcript retries it; a limit
# pause never counts. Not `lost`: its records are there, the call fails.
FAILED = "failed"
MAX_FAILS = 3
# tool_events.consumer_type (ticket #42) — classify() emits exactly these
CONSUMER_TYPES = ("skill", "mcp", "cli", "shell", "builtin")
SKILL = "skill"  # the member the how-trail selects by name — never by index
# The audit-entry section names, locked by ADR-0004: a prompt edit that
# reshapes them is a format change and goes through that ADR.
SECTIONS = ("Did", "Decided", "Setup changes")

# The schema-drift guard (issue #15). A version needs this many units in a
# scope before its shares mean anything.
MIN_RECORDS = 20
THINNED_BEFORE, THINNED_AFTER = 0.9, 0.5  # condition 1: >90% before, <50% after
ADDED = 0.5             # condition 2: absent before, >50% after
SPIKE = 3               # condition 3 (retired, ADR-0037 §6): its rows' text only
# The breakage row as the guard writes it and the banner reads it (serve.py).
BREAKAGE_COLS = ("id", "at", "tier", "condition", "old_version", "new_version",
                 "key", "old_share", "new_share", "since", "session_id", "derivers", "day")


class LimitExhausted(Exception):
    """Raised by a model runner on subscription-limit exhaustion (ADR-0003):
    a designed pause, not a failure — the run stops cleanly and every session
    not yet reached stays pending/partial for the next run to resume."""


class OperatorNeeded(LimitExhausted):
    """A pause that no reset ends (#187): the login was refused, or there is no
    `claude`. The message is the fix; it goes on the analysis health row."""


class ExtractionFailed(Exception):
    """cli/extract.py exited non-zero — retryable, per-session, next run."""


def audit_title(md):
    """The `### title` heading of an audit entry (ADR-0004), or None."""
    m = re.match(r"#+\s+(.+)", md or "")
    return m.group(1).strip() if m else None


def project_name(dirname, projects_dir=DEFAULT_PROJECTS_DIR):
    # Claude Code names a transcript dir by its cwd with every non-alphanumeric char as '-'
    prefix = re.sub(r"[^A-Za-z0-9]", "-", str(projects_dir)) + "-"
    return dirname[len(prefix):] if dirname.startswith(prefix) else dirname


def head_scan(lines):
    """(first user text, first record timestamp, cli version) from a
    transcript's head lines — what self-exclusion, inventory metadata and
    the attribute command's --before bound read, without a full parse."""
    text, first_ts, version = "", "", None
    for i, line in enumerate(lines):
        if i > 50 or (text and first_ts and version):
            break
        try:
            e = json.loads(line)
        except ValueError:  # bytes from the raw store may not even decode
            continue
        if not isinstance(e, dict):
            continue
        if not first_ts and e.get("timestamp"):
            first_ts = e["timestamp"]
        if version is None and e.get("version"):
            version = e["version"]
        if not text and e.get("type") == "user" and not e.get("isMeta"):
            c = (e.get("message") or {}).get("content")
            if isinstance(c, str):
                text = c
            elif isinstance(c, list):
                text = next((x.get("text", "") for x in c
                             if isinstance(x, dict) and x.get("type") == "text"), "")
    return text, first_ts, version


def session_day(s="sessions"):
    """The one day expression every view reads (ADR-0031 §5, ticket #86),
    as SQL over the sessions table aliased `s`: a `v1` session's stored
    day, else the local day of the earliest records-index timestamp across
    its parent and subagents. A `raw` session stores no day."""
    return (f"coalesce({s}.date, (SELECT {day_sql('MIN(timestamp)')}"
            f" FROM records_index WHERE session_id = {s}.id))")


def sweep(conn, root):
    """The catch-up for a missed firing (ADR-0033 §1, ticket #86): the
    capture hook's own function over every transcript under `root` — parent
    and subagent — past its registry high-water or with no registry row.
    Returns the count of lines stored."""
    known = {(sid, aid): hw for sid, aid, hw in conn.execute(
        "SELECT session_id, agent_id, high_water FROM transcripts")}
    stored, failed = 0, []
    for path in sorted([*Path(root).glob("*/*.jsonl"),
                        *Path(root).glob("*/*/subagents/agent-*.jsonl")]):
        if not path.is_file():
            continue  # a directory named *.jsonl is not a transcript
        try:
            if path.stat().st_size > known.get(transcript_key(path), -1):
                stored += capture(conn, path)
        except FileNotFoundError:
            pass  # gone between the listing and the read: nothing to catch up
        except OSError as e:
            conn.rollback()
            failed.append(f"{path}: {type(e).__name__}: {e}")
    if failed:
        raise RuntimeError(f"sweep failed on {len(failed)} transcript(s): "
                           + "; ".join(failed))
    return stored


def sync_sessions(conn):
    """Project bookkeeping's session rows, from the transcript registry
    (ticket #86), replacing the v1 directory scan: every parent transcript
    with captured records and no `sessions` row gets one, named from its
    transcript directory, with no stored day (session_day dates it).
    Self-excluded sessions (ADR-0003, read from the stored head) never
    enter it, and are remembered in `excluded_sessions`. A new session's
    folder identity and attribution source ('hook') are filled from the
    capture hook's SessionStart identity when one exists (ADR-0018); one
    with none is synced name-only. Returns the count inserted."""
    rows, excluded = [], []
    for sid, path, hw, fid in conn.execute(
            "SELECT session_id, path, high_water, folder_identity FROM transcripts"
            " WHERE agent_id IS NULL AND high_water > 0"
            " AND session_id NOT IN (SELECT id FROM sessions)"
            " AND session_id NOT IN (SELECT id FROM excluded_sessions)"
            " ORDER BY session_id").fetchall():
        head, _, version = head_scan(zlib.decompress(line) for (line,) in conn.execute(
            "SELECT line FROM raw_records WHERE session_id=? AND agent_id IS NULL"
            " ORDER BY byte_offset LIMIT 52", (sid,)))
        if any(sig in head[:3000] for sig in ANALYSIS_SIGS):
            excluded.append((sid,))
            continue
        # size is the registry high-water, file bytes captured (ADR-0039 §7)
        rows.append((sid, project_name(Path(path).parent.name), path, version,
                     hw, fid, "hook" if fid is not None else None))
    conn.executemany(
        "INSERT INTO sessions (id, project, transcript_path, cli_version,"
        " size, status, folder_identity, attribution_source)"
        " VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)", rows)
    conn.executemany("INSERT INTO excluded_sessions (id) VALUES (?)", excluded)
    conn.commit()
    return len(rows)


def fill_hook_identity(conn):
    """The hook-row race (ticket #7): a session synced before the capture
    hook recorded its SessionStart identity was filled name-only by
    sync_sessions and would otherwise never be revisited. Each run, every
    identity-less session the hook has since stamped is filled. A session
    with no identity recorded is the attribute command's job."""
    conn.execute("UPDATE sessions SET attribution_source='hook', folder_identity ="
                 " (SELECT t.folder_identity FROM transcripts t WHERE"
                 "  t.session_id = sessions.id AND t.agent_id IS NULL)"
                 " WHERE folder_identity IS NULL AND id IN (SELECT session_id"
                 "  FROM transcripts WHERE agent_id IS NULL"
                 "  AND folder_identity IS NOT NULL)")
    conn.commit()


def attribute_sessions(conn, name, folder, before=None,
                       projects_dir=DEFAULT_PROJECTS_DIR):
    """The operator's escape hatch (ADR-0018, ticket #7): stamp `folder`'s
    live identity onto every name-only session currently under `name` —
    pre-hook history, or a move the filesystem cannot show (cross-volume,
    copy). With `before` (an ISO-8601 instant), only the sessions whose
    transcript's first record precedes it. A session whose transcript is
    gone falls back to its stored day bucket, derived from that same first
    record: a day strictly before the bound's local day is decisive, the
    bound's own day is not, and the session is left alone — which, in a
    two-call repair, means the next unbounded call claims it. A session
    already carrying an identity is never touched, so a second identical
    call changes nothing.

    The folder's *current* name is recorded as a presence observation at
    the same time — the one live fact the operator's path supplies. Without
    it a folder no hook-stamped session has yet opened would have no name
    confirmed live, and canonicalisation would (rightly) leave the stamped
    rows where they are. Does not re-key: the next run does, through the
    ordinary path. Raises OSError for a folder that is not there or lies
    outside the workspace root (no encoded name can exist for it). Returns
    the row count changed."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"no such folder: {folder}")
    try:
        rel = folder.resolve().relative_to(Path(projects_dir).resolve())
    except ValueError:
        raise NotADirectoryError(f"{folder} is not under the workspace root"
                                 f" {projects_dir} (--projects-dir)") from None
    # Not _folder_identity(): that swallows a stat race into None, and the
    # escape hatch must refuse rather than stamp nothing silently.
    identity = folder.stat().st_ino
    if before is not None:
        before = parse_ts(before)
        if before is None:
            raise ValueError("--before is not an ISO-8601 instant")
    rows = conn.execute(f"SELECT id, transcript_path, {session_day()} FROM sessions"
                        " WHERE project = ? AND folder_identity IS NULL",
                        (name,)).fetchall()
    if before is not None:
        bound_day = local_day(before.isoformat())

        def precedes(path, date):
            if Path(path).exists():
                with open(path, "rb") as f:
                    ts = parse_ts(head_scan(f)[1])
                return ts is not None and ts < before
            # ponytail: the bucket is the local day (ADR-0014) except for a
            # transcript already gone at the v5 migration, which kept its
            # UTC day — off by at most one, so only a bound within a day of
            # such a session is affected; west of UTC the strict compare
            # then under-stamps, east of it it could mis-stamp. Re-derive
            # those rows' day from the backfill archive if one ever is.
            return bool(date) and date < bound_day
        rows = [(sid, p, d) for sid, p, d in rows if precedes(p, d)]
    conn.executemany("UPDATE sessions SET folder_identity=?,"
                     " attribution_source='operator' WHERE id=?",
                     [(identity, sid) for sid, _, _ in rows])
    _record_presence(conn, identity, "-".join(rel.parts), True,
                     datetime.now(timezone.utc).isoformat())
    conn.commit()
    return len(rows)


# Ticket #73: how much of the current transcript the audit entry must be
# blind to before it is rewritten. Below it the entry still fairly describes
# the session and the model call is waste; above it the entry is reporting a
# prefix as the whole. Chosen on the 17 grown sessions found on 2026-08-29.
REAUDIT_SHARE = 0.25


def invalidate_grown(conn, work_dir):
    """Ticket #29's straddle case, widened to resumed sessions by #73: a
    transcript that grew since sync still carries caches from the smaller
    prefix. The derived tables need nothing here since ticket #87: a grown
    session is due for every deriver and re-derived whole.

    The audit entry stays prefix-semantic (CONTEXT.md): a model-written
    summary is fairly "as of" its run, and it is rewritten only once
    REAUDIT_SHARE of the current transcript is unseen. That share is
    measured against `audited_size`, not `size`: `size` moves to the high-water
    on every growth, so measuring against it would reset the gap on every
    run and a session resumed in small increments would drift forever
    without ever tripping the threshold. The extract reads the parent
    alone, so a subagent appearing or growing never rewrites the audit.

    A transcript that *shrank* is left alone — pruning means unknown. So is
    a *live* one: the what-pass would not take it this run anyway.

    v2 (issue #79, ADR-0039 §7): growth and the share are measured on the
    parent's captured bytes, the registry high-water, which `size` now
    holds. A transcript pruned after capture can still be re-audited from
    its records."""
    # a compacted session's records are gone: its standing entry is the
    # lasting output (ADR-0034), never rewritten from a tail
    compacted = {s for (s,) in conn.execute(
        "SELECT DISTINCT session_id FROM records_index WHERE provenance='compacted'")}
    rows = conn.execute("SELECT s.id, s.transcript_path, s.size, s.status,"
                        " s.audited_size, t.high_water"
                        " FROM sessions s JOIN transcripts t ON t.session_id = s.id"
                        " AND t.agent_id IS NULL").fetchall()
    for sid, path, size, status, audited, now in rows:
        if size is None or now <= size or (Path(path).exists() and _is_live(path)):
            continue
        conn.execute("UPDATE sessions SET size=? WHERE id=?", (now, sid))
        reaudit = (status == "done" and sid not in compacted
                   and audited is not None and now > audited
                   and (now - audited) / now >= REAUDIT_SHARE)
        if status != "done" or reaudit:
            for f in [*(Path(work_dir) / "extracts").glob(f"{sid}.*"),
                      *(Path(work_dir) / PROMPT_VERSION).glob(f"{sid}.*")]:
                f.unlink()
        if reaudit:
            conn.execute("UPDATE sessions SET status='pending' WHERE id=?", (sid,))
        if status == FAILED:   # new material: a fresh run of tries (#116)
            conn.execute("UPDATE sessions SET status='partial', fails=0 WHERE id=?", (sid,))
    conn.commit()


# The records index (ADR-0031 §3, ticket #86), the first deriver: each
# record's type, uuid and timestamp. Bump the version to rebuild its `raw`
# rows from the raw store.
RECORDS_INDEX_VERSION = 1
RECORDS_INDEX_REQUIRES = tuple((t, k) for t in ("user", "assistant")
                               for k in ("type", "uuid", "timestamp"))
UNPARSEABLE = 5  # breakage condition: a stored record that is not a JSON object


def index_records(conn, sid, records):
    """Records-index rows for one session from its raw records, given as
    [(agent_id, byte_offset, line bytes)]. A line that is not a JSON object
    is indexed nowhere and writes one open condition-5 breakage for the
    session (ADR-0037 §6): capture stores complete lines only, so any such
    line is a breakage, with no floor."""
    bad = False
    for aid, offset, line in records:
        try:
            r = json.loads(line)
        except ValueError:
            r = None
        if not isinstance(r, dict):
            bad = True
            continue
        vals = [v if isinstance(v, str) else None
                for v in (r.get("type"), r.get("uuid"), r.get("timestamp"))]
        conn.execute("INSERT INTO records_index (session_id, agent_id, byte_offset,"
                     " type, uuid, timestamp, provenance) VALUES (?, ?, ?, ?, ?, ?, 'raw')",
                     (sid, aid, offset, *vals))
    if bad and not conn.execute("SELECT 1 FROM breakage WHERE acknowledged_at IS NULL"
                                " AND condition=? AND session_id=?",
                                (UNPARSEABLE, sid)).fetchone():
        conn.execute("INSERT INTO breakage (at, tier, condition, source, session_id,"
                     " derivers) VALUES (?, 'problem', ?, 'derivation', ?, 'records_index')",
                     (stamp(), UNPARSEABLE, sid))


def derive(conn, name, version, fn):
    """The deriver loop (ADR-0031 §6, ticket #86) for the deriver `fn`,
    whose table is `name`. A session is due when its newest raw rowid
    exceeds the one stored at its last derivation; its `raw` rows are
    deleted and re-derived from all its raw records, parent and subagents
    together, in one transaction. A failure rolls back that session alone
    and leaves it due; the loop carries on, then raises naming each failed
    session, so the run stays errored while one does (ADR-0038 §4). State
    is keyed `name@version`: a bump finds no state, clears the old, and so
    rebuilds every session through this same loop, `v1` and `compacted`
    rows untouched."""
    key = f"{name}@{version}"
    conn.execute("DELETE FROM deriver_state WHERE deriver GLOB ? AND deriver != ?",
                 (f"{name}@*", key))
    conn.commit()
    done = dict(conn.execute("SELECT session_id, raw_rowid FROM deriver_state"
                             " WHERE deriver=?", (key,)))
    failed = []
    for sid, top in conn.execute("SELECT session_id, MAX(rowid) FROM raw_records"
                                 " GROUP BY session_id").fetchall():
        if top <= done.get(sid, 0):
            continue
        try:
            conn.execute(f"DELETE FROM {name} WHERE session_id=? AND provenance='raw'",
                         (sid,))
            fn(conn, sid, [(aid, off, zlib.decompress(line)) for aid, off, line in
                           conn.execute("SELECT agent_id, byte_offset, line FROM raw_records"
                                        " WHERE session_id=? AND rowid <= ?"
                                        " ORDER BY ifnull(agent_id, ''), byte_offset",
                                        (sid, top)).fetchall()])
            conn.execute("INSERT OR REPLACE INTO deriver_state (deriver, session_id,"
                         " raw_rowid) VALUES (?, ?, ?)", (key, sid, top))
            conn.commit()
        except NotSynced:
            conn.rollback()  # no sessions row yet: stays due, derives next run
        except Exception as e:
            conn.rollback()
            failed.append(f"{sid}: {type(e).__name__}: {e}")
    if failed:
        raise RuntimeError(f"{name} failed on {len(failed)} session(s): "
                           + "; ".join(failed))


def derivers():
    """Every deriver over the raw store as (table, version, fn), the records
    index first. Read at call time, so a version bump takes effect at once."""
    return [("records_index", RECORDS_INDEX_VERSION, index_records),
            ("usage", USAGE_VERSION, derive_usage),
            ("tool_events", TOOL_EVENTS_VERSION, derive_tool_events),
            ("command_grains", COMMAND_GRAINS_VERSION, derive_command_grains),
            ("field_histogram", FIELD_HISTOGRAM_VERSION, derive_field_histogram)]


# The field contract (issue #15, ADR-0037 §3): the union of what every
# reader of the raw records declares it requires present — the derivers
# and the what-pass's extract. The drift guard checks exactly these keys,
# and a thinned key's row names the readers that declared it.
DECLARED = {"records_index": RECORDS_INDEX_REQUIRES, "usage": USAGE_REQUIRES,
            "tool_events": TOOL_EVENTS_REQUIRES,
            "command_grains": COMMAND_GRAINS_REQUIRES,
            "field_histogram": FIELD_HISTOGRAM_REQUIRES, "extract": extract.REQUIRES}
FIELD_CONTRACT = tuple(dict.fromkeys(k for keys in DECLARED.values() for k in keys))

# The OTel histogram (ADR-0037 §4): per session.id, attribute-key counts per
# (service.name, service.version, event name) from otel_events. Never on the
# raw store or compacted, so it has no provenance; a version bump rebuilds
# every session. Each reader of otel_events declares the (event, attribute)
# pairs it requires present, as the raw-store readers do above.
OTEL_HISTOGRAM_VERSION = 1
OTEL_DECLARED = {
    # serve.py's latency panel (where view)
    "latency": (("api_request", "model"), ("api_request", "duration_ms")),
    # serve.py's reliability panel (where view)
    "reliability": (("api_error", "model"), ("api_retries_exhausted", "model"),
                    ("api_retries_exhausted", "total_retry_duration_ms"),
                    ("mcp_server_connection", "server_name"),
                    ("mcp_server_connection", "status"),
                    ("mcp_server_connection", "duration_ms")),
    # serve.py's token source (ADR-0033 §4): every token panel for a session
    # OTel saw; agent_id is absent on main-session requests, so undeclared
    "tokens": (("api_request", "input_tokens"), ("api_request", "output_tokens"),
               ("api_request", "cache_read_tokens"), ("api_request", "cache_creation_tokens"),
               ("api_request", "model")),
    # serve.py's hook panel (ADR-0033 §7)
    "hooks": (("hook_execution_complete", "hook_event"),
              ("hook_execution_complete", "total_duration_ms")),
    # the input-side token cross-check (ADR-0033 §5)
    "cross-check": (("api_request", "input_tokens"), ("api_request", "cache_read_tokens"),
                    ("api_request", "cache_creation_tokens"),
                    ("api_request", "query_source")),
}


def derive_otel_histogram(conn):
    """The OTel histogram deriver: a session is due when its newest
    otel_events id exceeds the one stored at its last derivation (deriver
    state `otel_histogram@<version>`, the id in raw_rowid). Events with no
    session are outside it."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='otel_events'").fetchone():
        return  # the listener never ran against this store
    key = f"otel_histogram@{OTEL_HISTOGRAM_VERSION}"
    if conn.execute("DELETE FROM deriver_state WHERE deriver GLOB 'otel_histogram@*'"
                    " AND deriver != ?", (key,)).rowcount:
        conn.execute("DELETE FROM otel_histogram")  # a bump rebuilds every session
    done = dict(conn.execute("SELECT session_id, raw_rowid FROM deriver_state"
                             " WHERE deriver=?", (key,)))
    for sid, top in conn.execute("SELECT session_id, MAX(id) FROM otel_events"
                                 " WHERE session_id IS NOT NULL GROUP BY 1").fetchall():
        if top <= done.get(sid, 0):
            continue
        counts = {}
        for name, attrs in conn.execute("SELECT event_name, attributes FROM otel_events"
                                        " WHERE session_id=? AND id <= ?", (sid, top)):
            a = json.loads(attrs)
            c = counts.setdefault((a.get("service.name") or "",
                                   a.get("service.version") or "", name or ""), {})
            for k in ("*", *a):
                c[k] = c.get(k, 0) + 1
        conn.execute("DELETE FROM otel_histogram WHERE session_id=?", (sid,))
        conn.executemany("INSERT INTO otel_histogram (session_id, service_name,"
                         " service_version, event_name, key, n) VALUES (?, ?, ?, ?, ?, ?)",
                         [(sid, *g, k, n) for g, c in counts.items() for k, n in c.items()])
        conn.execute("INSERT OR REPLACE INTO deriver_state (deriver, session_id,"
                     " raw_rowid) VALUES (?, ?, ?)", (key, sid, top))
        conn.commit()


def any_due(conn):
    """Whether any session is still due for any deriver — the drift guard's
    gate (ADR-0038 §3): a half-derived store would trip it falsely."""
    tops = conn.execute("SELECT session_id, MAX(rowid) FROM raw_records"
                        " GROUP BY session_id").fetchall()
    for name, version, _ in derivers():
        done = dict(conn.execute("SELECT session_id, raw_rowid FROM deriver_state"
                                 " WHERE deriver=?", (f"{name}@{version}",)))
        if any(top > done.get(sid, 0) for sid, top in tops):
            return True
    return False


def _vkey(v):
    """Record-version order: numeric dotted, so 2.1.91 < 2.1.233. '' (records
    carrying no version) sorts oldest."""
    return tuple(int(x) for x in re.findall(r"\d+", v))


def version_histogram(conn):
    """{version: {scope: {key: n}}} — the field histogram per record
    version, the per-session rows summed (issue #15)."""
    h = {}
    for v, s, k, n in conn.execute("SELECT version, scope, key, SUM(n)"
                                   " FROM field_histogram GROUP BY 1, 2, 3"):
        h.setdefault(v, {}).setdefault(s, {})[k] = n
    return h


def _pair(h, baseline, count):
    """The comparison (ADR-0020 §2): the newest version of `h` with
    MIN_RECORDS units against the nearest earlier one, none below the
    acknowledged baseline. Returns (old, new, share); new is None when
    there is nothing to compare."""
    versions = sorted((v for v in h if count(h[v]) >= MIN_RECORDS
                       and _vkey(v) >= _vkey(baseline)), key=_vkey)
    if len(versions) < 2:
        return None, None, None
    old, new = versions[-2:]

    def share(v, scope, key):
        s = h[v].get(scope, {})
        return s.get(key, 0) / s["*"] if s.get("*", 0) >= MIN_RECORDS else None
    return old, new, share


def _thinned(share, old, new, declared):
    """Condition 1 over every declared (scope, key): (scope.key, old share,
    new share, the readers that declared it)."""
    readers = {}
    for name, keys in declared.items():
        for k in keys:
            readers.setdefault(k, []).append(name)
    out = []
    for (scope, key), names in readers.items():
        a, b = share(old, scope, key), share(new, scope, key)
        if a is not None and b is not None and a > THINNED_BEFORE and b < THINNED_AFTER:
            out.append((f"{scope}.{key}", a, b, ", ".join(names)))
    return out


def check_drift(conn, at, notify=False):
    """The schema-drift guard (issue #15, ADR-0020): a histogram delta
    between record versions, never a version pin. The newest version with
    MIN_RECORDS records is compared with the nearest earlier one that has
    them; an acknowledged breakage makes its new version the comparison
    baseline, so the versions below it are never the comparison again. Trips:

    1. a FIELD_CONTRACT key present in >90% of a scope's units under the
       comparison version and <50% under the newest — *problem*, the rows
       since may be thin;
    2. a top-level key absent under the comparison version present in >50%
       of a record type's units under the newest — *informational*,
       upstream added something, the rows cannot be wrong.

    Condition 3, the run's skipped share, is retired (ADR-0037 §6): the
    scan it measured is gone. Its rows stay as history.

    The OTel histogram is compared the same way per service, against
    OTEL_DECLARED, under condition 1 only (ADR-0037 §4); its rows carry
    source 'otel' and the service in each version. A thinned key's row
    names the readers that declared it; *since* is the earliest day of any
    session whose histogram holds the new version.

    One breakage row per trip — except that the keys added under one version
    pair are one row (issue #30), its key the sorted list and its share the
    lowest — deduplicated against the open rows, carrying the two versions,
    the key, the shares and the first session day under the newest version.
    Ingest never halts: this runs after derivation and the run carries on.
    A macOS notification for condition 1 only, when `notify` — a
    notification always means a decision is needed. Returns the rows
    written."""
    h = version_histogram(conn)
    baseline = max((v for (v,) in conn.execute(
        "SELECT new_version FROM breakage WHERE acknowledged_at IS NOT NULL"
        " AND new_version IS NOT NULL AND ifnull(source, '') != 'otel'")),
        key=_vkey, default="")
    trips = []
    old, new, share = _pair(h, baseline, record_count)
    if new:
        # ADR-0037 §2: the earliest day of any session whose histogram holds
        # the new version — a session resumed under it included
        since = conn.execute(f"SELECT MIN({session_day()}) FROM sessions WHERE id IN"
                             " (SELECT session_id FROM field_histogram WHERE version=?)",
                             (new,)).fetchone()[0]
        trips += [("problem", 1, old, new, k, a, b, since, None, d)
                  for k, a, b, d in _thinned(share, old, new, DECLARED)]
        added = {}
        for scope in h[new]:
            if "." in scope:
                continue  # a record type's own top-level keys only
            for key in h[new][scope]:
                a, b = share(old, scope, key), share(new, scope, key)
                if key != "*" and a == 0 and b is not None and b > ADDED:
                    added[f"{scope}.{key}"] = b
        if added:  # issue #30: a release adds several keys at once — one row
            trips.append(("informational", 2, old, new, ", ".join(sorted(added)),
                          0.0, min(added.values()), since, None, None))
    # The OTel histogram, per service (each has its own version series),
    # condition 1 only: an added attribute on a documented interface is noise.
    acked = [v for (v,) in conn.execute(
        "SELECT new_version FROM breakage WHERE acknowledged_at IS NOT NULL"
        " AND source='otel'")]
    for (svc,) in conn.execute("SELECT DISTINCT service_name FROM otel_histogram").fetchall():
        oh = {}
        for v, e, k, n in conn.execute("SELECT service_version, event_name, key, SUM(n)"
                                       " FROM otel_histogram WHERE service_name=?"
                                       " GROUP BY 1, 2, 3", (svc,)):
            oh.setdefault(v, {}).setdefault(e, {})[k] = n
        base = max((v.removeprefix(f"{svc} ") for v in acked if v.startswith(f"{svc} ")),
                   key=_vkey, default="")
        old, new, share = _pair(oh, base, lambda es: sum(e.get("*", 0) for e in es.values()))
        if new:
            since = conn.execute(f"SELECT MIN({session_day()}) FROM sessions WHERE id IN"
                                 " (SELECT session_id FROM otel_histogram"
                                 " WHERE service_name=? AND service_version=?)",
                                 (svc, new)).fetchone()[0]
            trips += [("problem", 1, f"{svc} {old}", f"{svc} {new}", k, a, b, since,
                       "otel", d) for k, a, b, d in _thinned(share, old, new, OTEL_DECLARED)]
    written = []
    for tier, cond, old, new, key, a, b, since, source, derivers in trips:
        # Condition 2 dedups on the version pair: a key first seen on a later
        # run joins nothing, the open row is the operator's one judgement.
        if conn.execute("SELECT 1 FROM breakage WHERE acknowledged_at IS NULL"
                        " AND condition=? AND old_version IS ? AND new_version IS ?"
                        " AND (condition=2 OR key IS ?)", (cond, old, new, key)).fetchone():
            continue
        cur = conn.execute(
            "INSERT INTO breakage (at, tier, condition, old_version, new_version,"
            " key, old_share, new_share, since, source, derivers)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (at, tier, cond, old, new, key, a, b, since, source, derivers))
        written.append(dict(zip(BREAKAGE_COLS, (cur.lastrowid, at, tier, cond, old,
                                                new, key, a, b, since, None, derivers))))
    conn.commit()
    loud = [r for r in written if r["condition"] == 1]
    if notify and loud:
        _notify(f"{len(loud)} breakage(s) — {breakage_text(loud[0])}")
    return written


# The cross-check (ADR-0033 §5, frozen there): OTel requests that never reach
# the transcript. A new side source trips the check; add it here, in code.
# side_question / app_side_question: the CLI's and the desktop app's side
# questions, never in a transcript (first seen 2026-11-19 / 2026-12-02)
# auto_mode / agent_classifier / compact / hook_prompt: never in a transcript
# either; the first three together tripped 2026-12-26
SIDE_REQUESTS = ("prompt_suggestion", "generate_session_title", "web_search_tool",
                 "web_fetch_apply", "away_summary", "agent_summary",
                 "side_question", "app_side_question", "auto_mode",
                 "agent_classifier", "compact", "hook_prompt")
CROSS_CHECK_FLOOR = 50   # shared requests a day needs before it is compared
CROSS_CHECK_GAP = 0.05   # absolute gap, against OTel, that trips condition 4
CROSS_CHECK = 4


def cross_check(conn, at):
    """Condition 4 (ADR-0033 §5): per completed local day, OTel input-side
    tokens (side requests excluded) against the transcript's, over sessions
    both sources saw that day. A gap above CROSS_CHECK_GAP writes one *problem* row
    for that day. A day that has a row, open or acknowledged, is never
    checked again, so acknowledging closes that day and shifts nothing
    else. Returns the rows written."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='otel_events'").fetchone():
        return []
    deny = ", ".join("?" * len(SIDE_REQUESTS))
    tok = lambda k: f"ifnull(CAST(json_extract(attributes, '$.{k}') AS INTEGER), 0)"
    # per (day, session): a day compares only sessions both sources saw that
    # day, so a listener outage drops a session rather than tripping the day
    transcript = {(d, s): t for d, s, t in conn.execute(
        f"SELECT {day_sql('at')}, session_id, SUM(input_tokens + cache_read_input_tokens"
        " + cache_creation_input_tokens) FROM usage WHERE at IS NOT NULL GROUP BY 1, 2")}
    otel = {}
    for d, s, n, o in conn.execute(
            f"SELECT {day_sql('timestamp')}, session_id, COUNT(*), SUM({tok('input_tokens')}"
            f" + {tok('cache_read_tokens')} + {tok('cache_creation_tokens')})"
            " FROM otel_events WHERE event_name='api_request' AND timestamp IS NOT NULL"
            f" AND ifnull(json_extract(attributes, '$.query_source'), '') NOT IN ({deny})"
            " GROUP BY 1, 2", SIDE_REQUESTS):
        if (d, s) in transcript:
            day = otel.setdefault(d, [0, 0, 0])
            day[0] += n
            day[1] += o
            day[2] += transcript[d, s]
    done = {d for (d,) in conn.execute("SELECT day FROM breakage WHERE condition=?",
                                       (CROSS_CHECK,))}
    written = []
    for day, (n, o, t) in otel.items():
        if day >= local_day(at) or day in done or n < CROSS_CHECK_FLOOR or not o:
            continue
        gap = (t - o) / o
        if abs(gap) <= CROSS_CHECK_GAP:
            continue
        r = {"at": at, "tier": "problem", "condition": CROSS_CHECK,
             "key": "input-side tokens", "new_share": gap, "day": day,
             "source": "cross-check"}
        r["id"] = conn.execute(f"INSERT INTO breakage ({', '.join(r)}) VALUES"
                               f" ({', '.join('?' * len(r))})", tuple(r.values())).lastrowid
        written.append(r)
    conn.commit()
    return written


def breakage_text(r):
    """One breakage row as one line — the banner's and the notification's."""
    if r["condition"] == UNPARSEABLE:  # written by the records index (#86)
        return (f"session {r['session_id']} holds a stored record that is not JSON;"
                f" the rows derived from it may be thin — seen {r['at'][:10]}")
    if r["condition"] == 6:  # written by the capture hook (#84)
        return (f"session {r['session_id']}'s transcript no longer matches what"
                f" was captured; capture of it stopped — seen {r['at'][:10]}")
    if r["condition"] == CROSS_CHECK:
        return (f"input-side tokens on {r['day']}: transcripts {r['new_share']:+.1%}"
                " against OTel over sessions both saw — a source has moved, or a"
                " new side-request source belongs on the denylist")
    if r["condition"] == 3:
        return (f"skipped records are {r['new_share']:.0%} of this run's, over {SPIKE}×"
                f" the recent median {r['old_share']:.0%} — run {r['at'][:10]}")
    since = f"sessions since {r['since'] or '?'}"
    if r["condition"] == 1:
        thin = f"; {r['derivers']} rows may be thin" if r.get("derivers") else ""
        return (f"{r['key']} present in {r['old_share']:.0%} of records under"
                f" {r['old_version']}, {r['new_share']:.0%} under {r['new_version']}"
                f" — {since}{thin}")
    keys = r["key"].split(", ")
    if len(keys) == 1:
        return (f"{r['key']} is new under {r['new_version']} ({r['new_share']:.0%} of"
                f" records; absent under {r['old_version']}) — {since}")
    return (f"{len(keys)} keys are new under {r['new_version']} (each in"
            f" ≥ {r['new_share']:.0%} of records; absent under {r['old_version']})"
            f" — {since}: {r['key']}")


def _notify(text):
    """A macOS notification (issue #15). Only when the run was told to
    notify; tests never pop one."""
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.run(["osascript", "-e",
                        f'display notification "{text}" with title "hindsight"'],
                       capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # no osascript: the banner still shows; never halt the run


def acknowledge_breakage(conn, bid):
    """The operator closes a breakage row (issue #15): a judgement about the
    alert and nothing else. From then the row's new version is the
    comparison baseline (check_drift). Never a rescan — a parser fix ships as
    a code change plus a schema-version bump, which rescans through the
    existing mechanism. Returns whether an open row was closed."""
    cur = conn.execute("UPDATE breakage SET acknowledged_at=? WHERE id=?"
                       " AND acknowledged_at IS NULL",
                       (datetime.now(timezone.utc).isoformat(), bid))
    conn.commit()
    return cur.rowcount == 1


def part_files(extracts_dir, session_id):
    """A session's extract parts in part-number order — shared with the
    backfill history import (ticket #20)."""
    return sorted(Path(extracts_dir).glob(f"{session_id}.part*.txt"),
                  key=lambda p: int(re.search(r"part(\d+)", p.name)[1]))


def parent_lines(conn, session_id):
    """The parent transcript's captured bytes: its raw records (agent NULL)
    in offset order, which rebuild the file prefix (ADR-0039 §3)."""
    return b"".join(zlib.decompress(line) for (line,) in conn.execute(
        "SELECT line FROM raw_records WHERE session_id=? AND agent_id IS NULL"
        " ORDER BY byte_offset", (session_id,)))


def run_extract(data, prefix):
    """The frozen cli/extract.py over `data`, fed as its file: it reads
    /dev/stdin exactly as it reads a transcript, so the extract and map are
    the file-built ones byte for byte (issue #79). Raises ExtractionFailed
    (retryable) if it exits non-zero."""
    r = subprocess.run([sys.executable, str(REPO / "cli" / "extract.py"),
                        "/dev/stdin", str(prefix)], input=data, capture_output=True)
    if r.returncode != 0:
        raise ExtractionFailed(r.stderr.decode(errors="replace").strip())


def extract_session(conn, work_dir, session_id):
    """Indexed extract + sidecar map (ADR-0002) from the parent's raw
    records, cached in the work directory."""
    extracts_dir = Path(work_dir) / "extracts"
    prefix = extracts_dir / session_id
    if not Path(f"{prefix}.map.json").exists():
        extracts_dir.mkdir(parents=True, exist_ok=True)
        # The first write into the work dir: extracts and model output are
        # transcript text, so owner-only whatever the umask; 0700 bars subdirs.
        Path(work_dir).chmod(0o700)
        run_extract(parent_lines(conn, session_id), prefix)
    return part_files(extracts_dir, session_id)


def is_lost(conn, work_dir, session_id):
    """ADR-0015 as revised by issue #79: no parent raw records and no cached
    extract — no retry can ever succeed. An explicit existence test, never
    inferred from ExtractionFailed, which stays retryable. A pruned
    transcript alone no longer loses a captured session."""
    return (not conn.execute("SELECT 1 FROM raw_records WHERE session_id=?"
                             " AND agent_id IS NULL LIMIT 1", (session_id,)).fetchone()
            and not (Path(work_dir) / "extracts" / f"{session_id}.map.json").exists())


def held_live(conn, session_id):
    """The what-pass live guard (issues #79, #189): one of the session's
    transcripts, parent or subagent, was written within the window, so its
    extract would be mid-flight. Never judged by `captured_at`: the run's own
    sweep stamps a finished session's late lines as captured now. Paths come
    from the registry, which follows a moved transcript. Derivation has no
    guard."""
    return any(_is_live(path) for (path,) in conn.execute(
        "SELECT path FROM transcripts WHERE session_id=?", (session_id,)))


def classify_and_extract(conn, work_dir):
    """The greedy pass ahead of the model loop (ticket #78): every selectable,
    quiet session is either marked `lost` or has its extract cached before a
    single model call is made — so compaction or pruning after this point
    loses nothing, and the backlog drains to `lost` on first contact with no
    migration. ExtractionFailed is swallowed: the session stays retryable."""
    rows = conn.execute(
        "SELECT s.id, a.session_id IS NOT NULL"
        " FROM sessions s LEFT JOIN audit a ON a.session_id = s.id"
        f" WHERE s.status IN {SELECTABLE_SQL}").fetchall()
    for sid, audited in rows:
        if held_live(conn, sid):
            continue
        if is_lost(conn, work_dir, sid):
            # A re-audit (ADR-0013) that lost its records before the
            # rewrite keeps the standing entry: prefix-semantic, not lost.
            _mark(conn, sid, "done" if audited else "lost")
            continue
        try:
            extract_session(conn, work_dir, sid)
        except ExtractionFailed:
            pass


def strip_fences(s):
    """Tolerates and strips a leading/trailing ``` fence, with or without a
    `markdown` language tag — ADR-0002."""
    return re.sub(r"^```(?:markdown)?\s*|\s*```$", "", s.strip())


def valid_entry(md):
    """The write-time contract gate (ticket #38): a what/merge output is an
    entry (opens ###; four-section shape per ADR-0004) or a SKIP verdict.
    Anything else — refusal prose like "I don't see a transcript" — is a
    failed call, never stored as an audit row."""
    md = strip_fences(md).strip()
    return md.startswith("SKIP") or md.startswith("###")


def call_cached(model_runner, prompt, out_path):
    """Reuse a valid cached output; otherwise call the runner and cache on
    success. Empty or contract-violating output (ticket #38) returns None,
    uncached, so the next run retries it; a poisoned cached file fails the
    gate the same way and is overwritten when the retry succeeds.
    LimitExhausted propagates."""
    if out_path.exists() and out_path.stat().st_size > 0:
        cached = out_path.read_text()
        if valid_entry(cached):
            return cached
    text = model_runner(prompt)
    if not text or not text.strip() or not valid_entry(text):
        # Ticket #79: a rejection was silent and retried nightly unseen.
        head = " ".join((text or "").split())[:80]
        print(f"rejected {out_path.name}: {head!r}", file=sys.stderr)
        return None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text)
    return text


def _mark(conn, sid, status):
    conn.execute("UPDATE sessions SET status=? WHERE id=?", (status, sid))
    conn.commit()


def _fail(conn, sid):
    """One failed run (#116): `partial` to retry, or parked `failed` once it
    is the MAX_FAILS-th in a row under the current prompt version."""
    conn.execute("UPDATE sessions SET fails = CASE WHEN fail_version IS ? THEN fails + 1"
                 " ELSE 1 END, fail_version = ? WHERE id=?", (PROMPT_VERSION, PROMPT_VERSION, sid))
    conn.execute("UPDATE sessions SET status = CASE WHEN fails >= ? THEN ? ELSE 'partial' END"
                 " WHERE id=?", (MAX_FAILS, FAILED, sid))
    conn.commit()


def insert_results(conn, session, skip, md, what_version, model):
    """The audit row for one completed session. Shared by the analysis run
    and the backfill history import (ticket #20) — which is why prompt
    version and model are parameters, not the module constants. The
    mechanical adr_count (ADR-0004) is computed onto the audit row here,
    at assemble time — NULL if the session's substrate isn't scanned yet
    (the import path; the tool-events deriver stamps it once it is)."""
    conn.execute(
        "INSERT OR REPLACE INTO audit"
        " (session_id, project, skip, markdown, prompt_version, model, adr_count)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (session["id"], session["project"], skip,
         None if skip else md, what_version, model, adr_count(conn, session["id"])))


def process_session(conn, work_dir, session, model_runner):
    """Runs the what-pass (+ merge call for multi-part) for one session,
    writing its audit row on success. Raises LimitExhausted through
    uncaught, leaving the session's status untouched (still pending/partial)
    for the next run."""
    sid = session["id"]
    # Cache dir is keyed by prompt version: a version bump never reuses a
    # stale cached output under the new label.
    what_dir = Path(work_dir) / PROMPT_VERSION
    try:
        parts = extract_session(conn, work_dir, sid)
    except ExtractionFailed:
        _fail(conn, sid)
        return
    if not parts:
        _mark(conn, sid, "empty")
        return

    what_texts = []
    for part in parts:
        text = call_cached(model_runner, what_prompt(part.read_text()),
                            what_dir / f"{part.stem}.md")
        if text is None:
            _fail(conn, sid)
            return
        what_texts.append(text)

    if len(what_texts) > 1:
        joined = "\n\n---\n\n".join(what_texts)
        md = call_cached(model_runner, MERGE_PROMPT + "\n\n" + joined,
                          what_dir / f"{sid}.merged.md")
        if md is None:
            _fail(conn, sid)
            return
    else:
        md = what_texts[0]
    md = strip_fences(md).strip()
    skip = md.startswith("SKIP")

    insert_results(conn, session, skip, md, PROMPT_VERSION, MODEL)
    # #73's watermark: *this* pipeline audited *this* transcript at this
    # size. Set here and not in insert_results, which the backfill import
    # also calls with a size that is archive metadata, not a measurement —
    # an imported session keeps a NULL watermark and is never re-audited on
    # size grounds, since nothing records what its audit actually saw.
    conn.execute("UPDATE sessions SET audited_size = size, fails = 0 WHERE id=?", (sid,))
    _mark(conn, sid, "done")


def refresh_narratives(conn, projects_dir, model_runner):
    """The status-narrative pass (ADR-0012, ticket #68; status-v2 per
    ADR-0035, #96): one current-state card per declaring project, synthesised
    from the run ledger plus the project's ADR headers and stored in
    `status_narrative`. Runs after the session loop (the ledger
    is made of audit titles) and only when the ledger's or ADR headers'
    content, the prompt version or the model has changed — so a quiet project costs nothing and a
    page load never calls the model (ADR-0008). Write-time gate: the eval's
    ground-truth-free floors (M3–M6, eval/score.py `contract_v2`) — a refusal,
    non-JSON or off-contract output is not stored; the previous narrative
    (if any) stays, its hash no longer matching, and the next run retries.
    LimitExhausted propagates to the caller's pause."""
    import how  # sibling module; imports analyze, so bound late
    # fetchall: an open read cursor across a minute-long model call holds a
    # SHARED lock the listener's pending write deadlocks against.
    for (project,) in conn.execute("SELECT DISTINCT project FROM sessions"
                                   " WHERE project IS NOT NULL ORDER BY 1").fetchall():
        # No valid declaration: no how-view, no narrative (#64). Asked via
        # resolve_declaration (ADR-0032), the view's own resolution — a
        # second check here could drift from it (#72). Still a short-circuit:
        # how_data scans every event for the project, which a project
        # without a valid declaration should not pay on every run.
        if how.resolve_declaration(Path(projects_dir) / project)[0] != "valid":
            continue
        d = how.how_data(conn, project, projects_dir)
        if not d["runs"]:
            continue
        ledger, h = how.ledger(d), how.ledger_hash(d)
        if conn.execute("SELECT 1 FROM status_narrative WHERE project=?"
                        " AND ledger_hash=? AND prompt_version=? AND model=?",
                        (project, h, STATUS_VERSION, MODEL)).fetchone():
            continue
        text = model_runner(ledger_prompt(STATUS_PROMPT, ledger))
        try:
            out = parse(text or "")
        except ValueError:
            continue
        if not isinstance(out, dict) or not contract_v2(d["runs"], d["adrs"], out)[0]["ok"]:
            continue
        conn.execute("INSERT OR REPLACE INTO status_narrative (project, ledger_hash,"
                     " narrative, prompt_version, model, generated_at)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (project, h, json.dumps(out), STATUS_VERSION, MODEL,
                      datetime.now(timezone.utc).isoformat()))
        conn.commit()


# The prompt carries transcript text, so the child gets no tools and no MCP,
# and runs from an empty folder rather than the repo (no project settings,
# permissions or CLAUDE.md). Fixed, not per call: each cwd is a projects folder.
MODEL_CWD = Path(tempfile.gettempdir()) / "hindsight-model-cwd"
# disableAllHooks: the operator's own hooks (a plugin's SessionStart text) must
# not steer the call; --bare would too, but drops subscription auth (ADR-0003)
MODEL_FLAGS = ["--tools", "", "--strict-mcp-config", "--settings", '{"disableAllHooks": true}']


# The CLI's own usage-stop lines (read from claude 2.1.329's strings): its composed
# "You've hit your ... limit" family, the server's billing message, or a bare 429
# under "API Error". A bare "limit" also matched context, size and nesting limits.
# An expired login fails every call alike, so it pauses too ("Failed to
# authenticate", printed to stdout with stderr empty).
LIMIT_RE = re.compile(r"you.ve (?:hit|reached) your|usage limit reached|spend limit reached"
                      r"|out of (?:extra )?usage|credit balance (?:is )?too low"
                      r"|api error: 429|rate_limit_error|billing_error"
                      r"|failed to authenticate", re.I)
LOGIN_FIX = "claude login refused — run `claude auth login`, or replace the token in <home>/.env"
PATH_FIX = "claude not found on PATH — re-run `/hindsight:ops install` from a shell that finds it"


def default_model_runner(prompt, model=MODEL):  # model: eval/run_v2.py's comparison override
    MODEL_CWD.mkdir(exist_ok=True)
    token = oauth_token()
    env = {**os.environ, TOKEN_VAR: token} if token else None  # None: inherit, the CLI's login
    try:
        r = subprocess.run(["claude", "-p", "--model", model, *MODEL_FLAGS], input=prompt,
                           capture_output=True, text=True, timeout=CALL_TIMEOUT, cwd=MODEL_CWD,
                           env=env)
    except subprocess.TimeoutExpired:
        print(f"model call timed out after {CALL_TIMEOUT}s", file=sys.stderr)
        return None
    except FileNotFoundError:
        # No `claude` on PATH — a machine state, not a session failure
        # (launchd's stripped default PATH is the known case; ticket #84).
        # Same designed pause as limit exhaustion: sessions stay
        # pending/partial, the mechanical tail still runs, the next run
        # with `claude` resolvable resumes.
        print("claude CLI not found on PATH — model calls paused this run",
              file=sys.stderr)
        raise OperatorNeeded(PATH_FIX)
    if r.returncode != 0:
        # Either stream: -p prints the composed limit line as its result.
        said = f"{r.stderr or ''}\n{r.stdout or ''}".strip()
        # the line that matched: a warning can come ahead of it (#187)
        stop = next((ln for ln in said.splitlines() if LIMIT_RE.search(ln)), None)
        if stop:
            print(f"model calls paused this run: {stop[:200]}", file=sys.stderr)
            if "failed to authenticate" in stop.lower():
                raise OperatorNeeded(LOGIN_FIX)
            raise LimitExhausted(stop)
        print(f"model call exited {r.returncode}: {said[:200]}", file=sys.stderr)
        return None
    return r.stdout


def add_event(conn, observed_at, source, path, before, after):
    conn.execute(
        "INSERT INTO change_events (observed_at, source, path, before_hash,"
        " after_hash) VALUES (?, ?, ?, ?, ?)",
        (observed_at, source, path, before, after))


def _set_state(conn, key, value):
    """backstop_state is the diff-against memory: a surface filename -> its
    last snapshot's blob hash, PLUGINS_FILE -> ditto, git:<repo> -> the last
    processed commit sha, BASELINE_KEY -> when the baseline was taken."""
    conn.execute("INSERT OR REPLACE INTO backstop_state (key, value)"
                 " VALUES (?, ?)", (key, value))


def _git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _capture_project_git(conn, repo, state):
    """Change events from commits touching a project's .claude — commits
    only, never the working tree. A repo seen for the first time is its own
    silent baseline: its history predates tracking."""
    key = f"git:{repo.name}"
    head = (_git(repo, "log", "-1", "--format=%H", "--", ".claude") or "").strip()
    if not head:
        return
    prev = state.get(key)
    if prev == head:
        return
    if prev is not None:
        log = _git(repo, "log", "--reverse", "--format=%H %cI",
                   f"{prev}..{head}", "--", ".claude")
        # ponytail: prev unreachable (history rewritten) rebaselines silently;
        # walk the full log with dedupe if rewritten history ever matters.
        for line in (log or "").splitlines():
            sha, cdate = line.split()
            files = _git(repo, "diff-tree", "--no-commit-id", "--name-only",
                         "-r", sha, "--", ".claude") or ""
            for path in files.splitlines():
                before = _git(repo, "show", f"{sha}^:{path}")
                after = _git(repo, "show", f"{sha}:{path}")
                add_event(conn, cdate, "project-git", f"{repo.name}/{path}",
                          None if before is None else store_blob(conn, before),
                          None if after is None else store_blob(conn, after))
    _set_state(conn, key, head)


def _capture_plugins(conn, claude_dir, state, observed_at, baseline):
    """Structural installed_plugins.json diff: one event per plugin whose
    entry changed (install/update/remove), source `plugins-structural`.
    Before/after hashes are the whole-file blobs; the diff itself is
    render-time. Non-structural edits update the stored hash, no events."""
    pf = Path(claude_dir) / PLUGINS_FILE
    prev = state.get(PLUGINS_FILE)
    if not pf.exists():
        if prev is not None:
            add_event(conn, observed_at, "plugins-structural", PLUGINS_FILE,
                      prev, None)
            conn.execute("DELETE FROM backstop_state WHERE key=?",
                         (PLUGINS_FILE,))
        return
    content = pf.read_text()
    h = store_blob(conn, content)
    if prev is not None and prev != h:
        before = plugin_entries(conn.execute(
            "SELECT content FROM blobs WHERE hash=?", (prev,)).fetchone()[0]) or {}
        after = plugin_entries(content) or {}
        for name in sorted(set(before) | set(after)):
            if before.get(name) != after.get(name):
                add_event(conn, observed_at, "plugins-structural", name,
                          prev if name in before else None,
                          h if name in after else None)
    elif prev is None and not baseline:
        add_event(conn, observed_at, "plugins-structural", PLUGINS_FILE,
                  None, h)
    _set_state(conn, PLUGINS_FILE, h)


def capture_backstop(conn, claude_dir, projects_dir, observed_at):
    """The silent-change backstop (ticket #21), run once per analysis run:
    the mechanical owner of setup changes no conversation mentions. The
    first capture records state silently (the silent baseline); later
    captures turn every difference into a change event."""
    state = dict(conn.execute("SELECT key, value FROM backstop_state"))
    baseline = BASELINE_KEY not in state

    for name in BACKSTOP_SURFACE:
        f = Path(claude_dir) / name
        prev = state.get(name)
        if f.exists():
            h = store_blob(conn, f.read_text())
            if prev is None and not baseline:
                add_event(conn, observed_at, "snapshot", name, None, h)
            elif prev is not None and prev != h:
                add_event(conn, observed_at, "snapshot", name, prev, h)
            _set_state(conn, name, h)
        elif prev is not None:
            add_event(conn, observed_at, "snapshot", name, prev, None)
            conn.execute("DELETE FROM backstop_state WHERE key=?", (name,))

    _capture_plugins(conn, claude_dir, state, observed_at, baseline)

    if Path(projects_dir).is_dir():
        for repo in sorted(Path(projects_dir).iterdir()):
            if (repo / ".git").exists():
                _capture_project_git(conn, repo, state)

    if baseline:
        _set_state(conn, BASELINE_KEY, observed_at)
    conn.commit()


def resolve_folder(projects_dir, name):
    """ADR-0009: the directory an encoded project name resolves to, if any —
    *any* decoding of its dashes that reaches an existing directory under
    projects_dir. The encoding is lossy — `my-os-my-logs` is a session run in
    `my-os/my-logs`, a subdirectory of a live project — so ambiguity must
    favour finding a match over reporting there is none."""
    def walk(base, parts):
        if not parts:
            return base
        for i in range(1, len(parts) + 1):
            child = base / "-".join(parts[:i])
            if child.is_dir():
                found = walk(child, parts[i:])
                if found is not None:
                    return found
        return None

    return walk(Path(projects_dir), name.split("-"))


def _folder_identity(path):
    """The live inode of an on-disk directory, or None on a stat race — the
    directory vanishing between the is_dir() check and this call. Presence
    observation must never raise over a filesystem changing under it."""
    try:
        return path.stat().st_ino
    except OSError:
        return None


def _record_presence(conn, identity, name, present, observed_at):
    """Upsert one (identity, name) presence row (ADR-0018), matched by
    identity IS name equality rather than a NULL-safe PRIMARY KEY — SQLite
    never treats two NULLs as equal, so every name-only project would
    otherwise accrete a fresh row each run instead of updating its one."""
    cur = conn.execute(
        "UPDATE project_presence SET last_seen=?, present=?"
        " WHERE name=? AND folder_identity IS ?",
        (observed_at, int(present), name, identity))
    if cur.rowcount == 0:
        conn.execute(
            "INSERT INTO project_presence"
            " (folder_identity, name, first_seen, last_seen, present)"
            " VALUES (?, ?, ?, ?, ?)",
            (identity, name, observed_at, observed_at, int(present)))


def observe_presence(conn, projects_dir, observed_at=None):
    """ADR-0009, extended by ADR-0018: every (folder identity, name) pair
    currently referenced by a session is checked against the live
    filesystem and its observation recorded — a history, not a per-run
    rewrite, so a name this run doesn't see keeps its last-known present
    flag rather than losing it. A name-only project (no hook identity ever
    recorded) is judged present by the name alone, as before — the
    coverage-window rule applied to identity, a known and stated ceiling.
    An identified project's own name counts only when it resolves, right
    now, to *that* identity, so a name released by a rename and taken by a
    different folder (name reuse) is never double-counted.

    The workspace root is also read the other way round — inode to name —
    so a known identity's *current* name is observed the run after a
    rename, before any session has opened under it (ADR-0018's run-cadence
    inode detection). Otherwise a live, renamed folder would sit under its
    old name, chip hidden, until one did."""
    if not Path(projects_dir).is_dir():
        return  # could not look — not the same as every folder being gone
    observed_at = observed_at or datetime.now(timezone.utc).isoformat()
    pairs = conn.execute(
        "SELECT DISTINCT folder_identity, project FROM sessions"
        " WHERE project IS NOT NULL").fetchall()
    for identity, name in pairs:
        path = resolve_folder(projects_dir, name)
        present = path is not None and (
            identity is None or _folder_identity(path) == identity)
        _record_presence(conn, identity, name, present, observed_at)
    # ponytail: top-level folders only — a renamed *nested* project folder
    # is still found through its sessions once one opens under the new
    # name; walk deeper if that ceiling is ever hit.
    by_inode = {_folder_identity(p): p.name
                for p in Path(projects_dir).iterdir() if p.is_dir()}
    for identity in {i for i, _ in pairs if i is not None}:
        if identity in by_inode:
            _record_presence(conn, identity, by_inode[identity], True,
                             observed_at)
    conn.commit()


def canonicalize_projects(conn):
    """ADR-0018: re-key every session whose identity's current name — the
    name observe_presence just confirmed live on disk — differs from what
    is stored, carrying its status-narrative row along so a good narrative
    survives without a model call. Rename is observed, never declared. An
    identity with no name confirmed live this run (its folder deleted, or
    moved out of the workspace root) is left exactly as it was: the safest
    guess is no guess. A name-only session (no hook
    identity ever recorded) is never re-keyed — it keeps the name it was
    synced under, the coverage-window rule applied to identity."""
    current = dict(conn.execute(
        "SELECT folder_identity, name FROM project_presence"
        " WHERE folder_identity IS NOT NULL AND present = 1"))
    for identity, name in current.items():
        stale = [row[0] for row in conn.execute(
            "SELECT DISTINCT project FROM sessions"
            " WHERE folder_identity = ? AND project != ?", (identity, name))]
        if not stale:
            continue
        conn.execute("UPDATE sessions SET project = ?"
                     " WHERE folder_identity = ? AND project != ?",
                     (name, identity, name))
        for old_name in stale:
            if conn.execute("SELECT 1 FROM status_narrative WHERE project=?",
                            (name,)).fetchone():
                conn.execute("DELETE FROM status_narrative WHERE project=?",
                             (old_name,))
            else:
                conn.execute("UPDATE status_narrative SET project=?"
                             " WHERE project=?", (name, old_name))
    conn.commit()


def raw_days():
    """HINDSIGHT_RAW_DAYS (ADR-0034 §2): days of raw records kept past a
    session's newest record, default 90, `0` forever. A negative or
    non-numeric value raises: bad configuration stops deletion, never
    triggers it, and never falls back to the default."""
    v = os.environ.get("HINDSIGHT_RAW_DAYS", "90")
    try:
        days = int(v)
    except ValueError:
        days = -1
    if days < 0:
        raise ValueError(f"HINDSIGHT_RAW_DAYS={v!r} is not a whole number of"
                         " days >= 0; nothing compacted")
    return days


def compact(conn, work_dir, report):
    """Compaction (ADR-0034, ticket #92): delete the raw records of every
    session whose newest record is older than the raw limit, unless a
    current deriver still has it due or the what-pass holds it
    pending/partial/failed — those are counted as held. Per session, one
    transaction: its raw records go, its `raw` derived rows (records index
    included) become `compacted`, and its cached extract and part outputs
    are deleted; the registry row and audit row stay. A session with no
    timestamped record has no newest record and is kept. Fills `report`
    with the active limit and the held count for the health row."""
    days = raw_days()
    report.update(raw_days=days, held=0)
    if not days:
        return
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    except OverflowError:
        return  # a limit past the calendar's start: nothing is ever that old
    tables = [name for name, _, _ in derivers()]
    keys = [f"{name}@{version}" for name, version, _ in derivers()]
    state = {(d, s): r for d, s, r in conn.execute(
        "SELECT deriver, session_id, raw_rowid FROM deriver_state")}
    status = dict(conn.execute("SELECT id, status FROM sessions"))
    # an open rewrite breakage refers to the captured prefix: keep it
    rewritten = {s for (s,) in conn.execute(
        "SELECT session_id FROM breakage WHERE acknowledged_at IS NULL"
        " AND condition=?", (REWRITTEN,))}
    newest = {}
    for sid, ts in conn.execute("SELECT session_id, timestamp FROM records_index"
                                " WHERE timestamp IS NOT NULL"):
        dt = parse_ts(ts)
        if dt and (sid not in newest or dt > newest[sid]):
            newest[sid] = dt
    compacted, failed = 0, []
    for sid, top in conn.execute("SELECT session_id, MAX(rowid) FROM raw_records"
                                 " GROUP BY session_id").fetchall():
        if sid not in newest or newest[sid] >= cutoff:
            continue
        # a parked session (#116) keeps its records for the next prompt's retry
        if (status.get(sid) in (*SELECTABLE, FAILED) or sid in rewritten
                or any(state.get((k, sid), 0) < top for k in keys)):
            report["held"] += 1
            continue
        try:
            conn.execute("DELETE FROM raw_records WHERE session_id=?", (sid,))
            # the freed rowids are reused, so state naming them would read a
            # resumed tail as derived; the next derivation deletes only `raw` rows
            conn.execute("DELETE FROM deriver_state WHERE session_id=?"
                         " AND deriver NOT GLOB 'otel_histogram@*'", (sid,))
            for t in tables:
                conn.execute(f"UPDATE {t} SET provenance='compacted'"
                             " WHERE session_id=? AND provenance='raw'", (sid,))
            # files cannot roll back, but they are rebuildable caches: a
            # failure past here still leaves the raw records intact
            for f in [*(Path(work_dir) / "extracts").glob(f"{sid}.*"),
                      *(Path(work_dir) / PROMPT_VERSION).glob(f"{sid}.*")]:
                f.unlink()
            conn.commit()
            compacted += 1
        except Exception as e:
            conn.rollback()
            failed.append(f"{sid}: {type(e).__name__}: {e}")
    if compacted:
        conn.execute("PRAGMA incremental_vacuum").fetchall()
    print(f"compaction: {compacted} session(s) compacted, {report['held']} held"
          f" past the {days}-day raw limit")
    if failed:
        raise RuntimeError(f"compaction failed on {len(failed)} session(s): "
                           + "; ".join(failed))


def run_analysis(root=DEFAULT_TRANSCRIPTS, db_path=DEFAULT_DB,
                  work_dir=DEFAULT_WORK_DIR, model_runner=None,
                  claude_dir=DEFAULT_CLAUDE_DIR, projects_dir=DEFAULT_PROJECTS_DIR,
                  notify=False):
    """One ordered job list, each job failing alone, single-flight (ADR-0038).

    `notify`: pop a macOS notification on a thin-rows breakage (issue
    #15) — on from the command line, off by default so no test pops one."""
    model_runner = model_runner or default_model_runner
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # The lock sits beside the db, which is Hindsight home unless --db moves
    # it. Held by this process's open file, so a crash never leaves it held.
    lock = open(db_path.parent / "analysis.lock", "w")
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("analysis run already in progress; exiting", file=sys.stderr)
            return
        _run_jobs(root, db_path, work_dir, model_runner, claude_dir,
                  projects_dir, notify)
    finally:
        lock.close()


def _run_jobs(root, db_path, work_dir, model_runner, claude_dir, projects_dir,
              notify):
    conn = init_db(db_path)  # migration: a failure here runs nothing else
    failed = {}
    needs_operator = []

    def job(name, fn):
        try:
            return fn()
        except Exception as e:
            conn.rollback()  # never let a later job's commit keep half of this one
            failed[name] = f"{type(e).__name__}: {e}"
            print(f"{name} failed: {e!r}", file=sys.stderr)

    def bookkeeping():
        # Sessions from the registry, identity fill, presence, then
        # canonicalisation, ahead of everything that reads sessions.project
        # — the model loop and narrative writer must see a rename already
        # applied (ADR-0018).
        sync_sessions(conn)
        fill_hook_identity(conn)
        observe_presence(conn, projects_dir)
        canonicalize_projects(conn)

    def derivation():
        invalidate_grown(conn, work_dir)
        # Each deriver runs whatever the others did (ADR-0038 §3).
        errors = []
        for name, version, fn in derivers():
            try:
                derive(conn, name, version, fn)
            except Exception as e:
                errors.append(str(e))
        try:
            derive_otel_histogram(conn)
        except Exception as e:
            conn.rollback()
            errors.append(f"otel_histogram: {type(e).__name__}: {e}")
        if errors:
            raise RuntimeError("; ".join(errors))

    def drift_guard():
        if not any_due(conn):  # due sessions: a designed skip, never an error
            check_drift(conn, datetime.now(timezone.utc).isoformat(), notify)

    def cross_check_job():
        if not any_due(conn):  # the same designed skip as the guard
            rows = cross_check(conn, datetime.now(timezone.utc).isoformat())
            if notify and rows:
                _notify(f"{len(rows)} breakage(s) — {breakage_text(rows[0])}")

    def what_pass():
        # #116: a parked session gets a fresh run of tries under a new prompt
        conn.execute("UPDATE sessions SET status='partial' WHERE status=?"
                     " AND fail_version IS NOT ?", (FAILED, PROMPT_VERSION))
        conn.commit()
        classify_and_extract(conn, work_dir)
        todo = conn.execute(
            "SELECT id, project, transcript_path FROM sessions"
            f" WHERE status IN {SELECTABLE_SQL} ORDER BY id").fetchall()
        # ponytail: serial, one claude -p call at a time; parallelize if a
        # large run's wall-clock becomes the bottleneck — kept serial here
        # for a clean, testable limit-exhaustion pause boundary.
        for sid, project, path in todo:
            if held_live(conn, sid):
                continue  # live session: stays pending for the next run
            session = {"id": sid, "project": project, "transcript_path": path}
            try:
                process_session(conn, work_dir, session, model_runner)
            except LimitExhausted as e:
                print(f"{PAUSED}{str(e)[:200]}", file=sys.stderr)
                if isinstance(e, OperatorNeeded):
                    needs_operator.append(f"{PAUSED}{e}")
                return True  # designed pause — remaining sessions stay pending/partial
        return False

    def narrative():
        try:
            refresh_narratives(conn, projects_dir, model_runner)
        except OperatorNeeded as e:
            needs_operator.append(f"{PAUSED}{e}")
        except LimitExhausted:
            pass  # ledgers unchanged, so the next run retries

    try:
        job("sweep", lambda: sweep(conn, root))
        job("project bookkeeping", bookkeeping)
        job("derivation", derivation)
        if "derivation" not in failed:  # a half-derived store trips the guard falsely
            job("drift guard", drift_guard)
            job("cross-check", cross_check_job)
        paused = job("what-pass", what_pass)
        if not paused:  # the narrative would only hit the same limit
            job("how narrative", narrative)
        job("backstop", lambda: capture_backstop(
            conn, claude_dir, projects_dir, datetime.now(timezone.utc).isoformat()))
        job("sunk-cost scan", lambda: scan_sunk_cost(conn, claude_dir, projects_dir))
        report = {"raw_days": None, "held": None}
        job("compaction", lambda: compact(conn, work_dir, report))
        errors = [f"{n}: {m}" for n, m in failed.items()] + needs_operator
        write_health(conn, "; ".join(errors) or None, source="analysis", detail=report)
    finally:
        conn.close()


def attribute_main(argv):
    ap = argparse.ArgumentParser(
        prog="analyze.py attribute",
        description="Stamp a folder's identity onto the name-only sessions"
                    " synced under a name (ADR-0018). The next analysis run"
                    " re-keys them to the folder's current name.")
    ap.add_argument("name", help="the encoded name the sessions were synced under")
    ap.add_argument("folder", type=Path, help="the workspace folder they ran in")
    ap.add_argument("--before", metavar="ISO-8601",
                    help="only sessions whose first record precedes this instant")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--projects-dir", type=Path, default=DEFAULT_PROJECTS_DIR)
    args = ap.parse_args(argv)

    def refuse(why):
        print(f"attribute: refused, nothing written — {why}", file=sys.stderr)
        sys.exit(1)

    if not args.db.exists():
        refuse(f"no database at {args.db}; run an analysis first")
    conn = init_db(args.db)
    try:
        n = attribute_sessions(conn, args.name, args.folder, args.before,
                               args.projects_dir)
    except (OSError, ValueError) as e:
        refuse(e)
    finally:
        conn.close()
    print(f"attribute: stamped {n} session(s) under '{args.name}'"
          f" with the identity of {args.folder}")


def acknowledge_main(argv):
    ap = argparse.ArgumentParser(
        prog="analyze.py acknowledge-breakage",
        description="Close one breakage row (issue #15). Its new version is"
                    " the drift comparison's baseline from then on. Never rescans.")
    ap.add_argument("id", type=int, help="the row id shown on the banner")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = ap.parse_args(argv)
    if not args.db.exists():
        print(f"no database at {args.db}", file=sys.stderr)
        sys.exit(1)
    conn = init_db(args.db)
    try:
        closed = acknowledge_breakage(conn, args.id)
    finally:
        conn.close()
    if not closed:
        print(f"acknowledge-breakage: no open breakage row {args.id}", file=sys.stderr)
        sys.exit(1)
    print(f"acknowledge-breakage: closed breakage {args.id}")


def cli_version_line():
    """The installed CLI's version, one log line per run (issue #15). A
    record, never a trigger: the guard fires on the transcript shape, not
    on the version string — seven versions in three months would be noise."""
    try:
        v = subprocess.run(["claude", "--version"], capture_output=True,
                           text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        v = ""
    print(f"claude --version: {v or 'unavailable'}")


def main(argv):
    if argv[:1] == ["attribute"]:
        return attribute_main(argv[1:])
    if argv[:1] == ["acknowledge-breakage"]:
        return acknowledge_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=DEFAULT_TRANSCRIPTS)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    ap.add_argument("--claude-dir", type=Path, default=DEFAULT_CLAUDE_DIR)
    ap.add_argument("--projects-dir", type=Path, default=DEFAULT_PROJECTS_DIR)
    ap.add_argument("--log", action="store_true",
                    help="append output to <Hindsight home>/logs/analyze.log (the nightly)")
    args = ap.parse_args(argv)
    if args.log:
        log_to("analyze.log")
    cli_version_line()
    run_analysis(args.root, args.db, args.work_dir,
                 claude_dir=args.claude_dir, projects_dir=args.projects_dir,
                 notify=True)


if __name__ == "__main__":
    main(sys.argv[1:])
