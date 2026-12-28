"""hindsight views server (ADR-0008, ticket #44).

  serve.py [--port N] [--db PATH] [--log]   run in the foreground (default :8321)

Started at login by launchd (`--log`, #190), by `/hindsight:ops serve|open`, or
by hand, Ctrl-C when done. Strictly read-only over SQLite (mode=ro
URI): never invokes the model, never writes the DB, never grows a run
button. The where-view's metrics refresh is browser reload — every GET
re-queries the DB live. design/tokens.css (the direction contract) is
inlined at render time, so a token edit shows on the next reload.
The restyle's committed bundle (cli/app/, built from ui/) is served under
/app/, its index.html carrying the same live tokens.css (ADR-0047 §2–4).

Every day bucket is the operator's local day, converted at read time from
the stored UTC timestamp (ADR-0014) — `day_sql()` in SQL, `local_day()` in
Python, both from analyze.py so the two can never drift.

The bundle's shell (ADR-0046 §2) carries the filter chrome client-side:
project chips, window presets anchored to the last-synced day, the day-set
selection, kept in sessionStorage (CONTEXT.md, Filter state). The server
assembles no view HTML.

What-view (ticket #45, restyled in the bundle by #170): /what serves the
bundle's index.html and /api/what serves what_data, the cross-project
session ledger the bundle renders (ui/src/views/What.tsx). The server
assembles no What HTML.

Where-view (ticket #48, restyled in the bundle by #171): /where serves the
bundle's index.html and /api/where serves where_data, which the bundle
renders (ui/src/views/Where.tsx) as the panel dashboard — stat cards,
consumer league (dual lens: session-lens hands a consumer every session it
appeared in, message-lens only the API responses that invoked it, joined on
message_id alone per #42; category chips scope the league, mcp+cli+skill on
by default per #55, carried as `cats`), models + latency, MCP servers, CLI
tools, sunk-cost ledger, reliability, hook activity. Pricing/cost columns
are never rendered (ADR-0003).

How-view (ticket #65, ADR-0010/0011/0012, restyled in the bundle by #172):
/how serves the bundle's index.html and /api/how?p= serves how_json, one
declaring project at a time (the selector lists projects whose resolved
declaration is not absent — `local-process.md` reading `none` = no view,
ADR-0032): the status narrative (ADR-0035, marked stale when its ledger
hash no longer matches), the phase runs, the unbucketed trail of an invalid
declaration and the stated-process aside. Stage hues are assigned here by
name (stage_hues, ADR-0046 §5), never in the page.
"""
import argparse
import datetime
import mimetypes
import json
import os
import re
import signal
import sqlite3
import statistics
import sys
from collections import Counter
from urllib.parse import parse_qs, quote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# cli/ is sys.path[0] when run as a script, and importers of this module
# already resolve cli/ — no path insert needed (the #50 shadowing lesson).
import how
from home import log_to, loopback_host
from analyze import (DEFAULT_PROJECTS_DIR, DEFAULT_DB, FAILED, LOST, REPO,  # noqa: E402 — one authority on paths
                     BREAKAGE_COLS, SECTIONS, SIDE_REQUESTS, audit_title, breakage_text,
                     day_sql, local_day, session_day)
from score import BOUNDS, BOUNDS_V2  # noqa: E402 — narrative group names; eval/ on sys.path via analyze

TOKENS_CSS = REPO / "design" / "tokens.css"
# The committed bundle (ADR-0044 §3, ADR-0047 §2–3), served under /app/.
APP = REPO / "cli" / "app"
DEFAULT_PORT = 8321

# Chip policy (judged on real data, resolution of ticket #44): a project
# gets a chip when its encoded name is not a filesystem path (leading "-"
# marks scratchpads, probes and system dirs — unreadable as chips) AND it
# clears >=1% of all-time tokens or >=1% of all-time sessions. The session
# leg keeps ledger-heavy projects whose transcripts were pruned (tokens
# unknown, never zero); all-time so the chip row is stable across window
# changes. Tail projects stay chipless but their data is always counted.
CHIP_SHARE = 0.01


def open_db(db_path):
    # The file is WAL (issue #12), so a read never waits on a writer; the
    # timeout covers the brief checkpoint lock and a db no writer has
    # switched yet, where it means "wait for the write" instead of a 500.
    conn = sqlite3.connect(f"file:{quote(str(db_path))}?mode=ro", uri=True, timeout=30)
    # what and where read a worktree session as its parent project's
    conn.create_function("project_of", 1, how.parent_project, deterministic=True)
    return conn


def build_tok(conn):
    """Builds `tok`, a temp table in usage's columns plus `src` and `side`
    (ADR-0033 §4): a session's tokens from OTel api_request when OTel saw it,
    else its usage rows labelled with their provenance — never mixed in a
    session. The OTel attributes read are declared in analyze.OTEL_DECLARED.
    Built once per handler: as a CTE it was rebuilt by every query that
    read it (#175)."""
    conn.execute("DROP TABLE IF EXISTS temp.tok")
    conn.execute(f"CREATE TEMP TABLE tok AS {_tok_select(conn)}")


def _tok_select(conn):
    usage = ("SELECT session_id, at, input_tokens, output_tokens,"
             " cache_creation_input_tokens, cache_read_input_tokens, model, agent_id,"
             " provenance AS src, 0 AS side FROM usage")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'otel_events'").fetchone():
        return usage
    n = lambda k: f"ifnull(CAST(json_extract(attributes, '$.{k}') AS INTEGER), 0)"
    side = ", ".join(f"'{q}'" for q in SIDE_REQUESTS)
    return f"""WITH o AS (
        SELECT session_id, timestamp AS at, {n('input_tokens')} AS input_tokens,
               {n('output_tokens')} AS output_tokens,
               {n('cache_creation_tokens')} AS cache_creation_input_tokens,
               {n('cache_read_tokens')} AS cache_read_input_tokens,
               json_extract(attributes, '$.model') AS model,
               json_extract(attributes, '$.agent_id') AS agent_id, 'otel' AS src,
               ifnull(json_extract(attributes, '$.query_source'), '') IN ({side}) AS side
        FROM otel_events WHERE event_name = 'api_request' AND session_id IS NOT NULL)
      SELECT * FROM o UNION ALL {usage}
              WHERE session_id NOT IN (SELECT session_id FROM o)"""


def chip_rows(projects):
    """projects: [(name, sessions, tokens-or-None)] -> chip names, tail count.
    A leg whose total is zero (pre-substrate db) is off, not all-pass —
    0 >= 0 must never hand every project a chip."""
    total_tok = sum(t or 0 for _, _, t in projects)
    total_sess = sum(s for _, s, _ in projects)
    chips = [(p, s, t or 0) for p, s, t in projects
             if not p.startswith("-")
             and ((total_tok and (t or 0) >= total_tok * CHIP_SHARE)
                  or (total_sess and s >= total_sess * CHIP_SHARE))]
    chips.sort(key=lambda r: (-r[2], -r[1], r[0]))
    return [p for p, _, _ in chips], len(projects) - len(chips)


def hidden_projects(conn):
    """Projects whose workspace folder was absent under every name it has
    carried when the last analysis run looked (ADR-0009, extended by
    ADR-0018's presence history: a name is hidden only when none of its
    rows — across whatever identity has held it — says present, so a name
    a rename just vacated never shadows the different project that has
    since taken it up). Read-only: the observation is stored, never taken
    here — no filesystem opinions at render time. Empty until a run has
    observed, so an un-analysed db hides nothing. A db predating the table
    hides nothing either: the server is read-only, so only the next run
    can create it."""
    if not conn.execute("SELECT 1 FROM sqlite_master"
                        " WHERE name = 'project_presence'").fetchone():
        return set()
    return {p for (p,) in conn.execute(
        "SELECT name FROM project_presence GROUP BY name HAVING MAX(present) = 0")}


# condition 4 is the token cross-check (#89), 6 the capture hook's (#84);
# every other condition is a transcript shape change
HEADINGS = {4: "input-side tokens disagree", 6: "transcript rewritten"}


def breakage_rows(conn):
    """The open breakage rows (issue #15) as data: {id, tier, condition,
    heading, text}, oldest first; the banner's words, for the old views'
    HTML and the shell's JSON alike. Empty when none is open, and on a db
    predating the table (read-only: only a run can add it)."""
    if not conn.execute("SELECT 1 FROM sqlite_master"
                        " WHERE name = 'breakage'").fetchone():
        return []
    rows = [dict(zip(BREAKAGE_COLS, r)) for r in conn.execute(
        f"SELECT {', '.join(BREAKAGE_COLS)} FROM breakage WHERE acknowledged_at IS NULL"
        " ORDER BY id")]
    return [{"id": r["id"], "tier": r["tier"], "condition": r["condition"],
             "heading": HEADINGS.get(r["condition"], "transcript shape changed"),
             "text": f"{breakage_text(r)} · "
             + ("capture stopped appending for this session until resolved."
                if r["condition"] == 6 else  # the capture hook's (#84)
                "ingest continued; rows since may be"
                f'{" thin" if r["tier"] == "problem" else " unaffected"}.')}
            for r in rows]


def header_data(conn):
    build_tok(conn)
    days = [{"d": d, "p": p, "t": [i, o, cc, cr]} for d, p, i, o, cc, cr in
            conn.execute(f"""
        SELECT {day_sql("u.at")}, project_of(s.project),
               SUM(u.input_tokens), SUM(u.output_tokens),
               SUM(u.cache_creation_input_tokens), SUM(u.cache_read_input_tokens)
        FROM tok u JOIN sessions s ON s.id = u.session_id
        WHERE u.at IS NOT NULL GROUP BY 1, 2""")]
    projects = list(conn.execute(f"""
        SELECT project_of(s.project), COUNT(DISTINCT s.id),
               SUM(u.input_tokens + u.output_tokens
                   + u.cache_creation_input_tokens + u.cache_read_input_tokens)
        FROM sessions s LEFT JOIN tok u ON u.session_id = s.id
        GROUP BY project_of(s.project)"""))
    chips, tail = chip_rows(projects)
    # Hiding is chips-only: `tail`, the chart, the ledger, the league and the
    # totals never see it — a hidden project's data behaves like a chipless
    # tail project's (ADR-0009).
    hidden = hidden_projects(conn)
    end = synced_through(conn)
    first_day = min((r["d"] for r in days), default=end)
    return {"days": days, "range": [first_day, end], "chips": chips,
            "hidden": [p for p in chips if p in hidden], "tail": tail,
            "sessions": sum(s for _, s, _ in projects), "synced": end}


def synced_through(conn):
    """Latest local day with data: a session's start day or a usage row's.
    A session's day is its *start* day, so a session crossing midnight (ticket
    #50) or resumed days later puts usage past it — the label, the chart and
    the window presets must still reach that work."""
    return conn.execute(f"""
        SELECT MAX(d) FROM (SELECT MAX({session_day()}) AS d FROM sessions
                            UNION ALL SELECT MAX({day_sql("at")}) FROM usage)
        """).fetchone()[0]


_SECTION_RE = {
    name: re.compile(
        rf"\*\*{name}:\*\*(.*?)(?=\n\s*[-*]?\s*\*\*(?:{'|'.join(SECTIONS)}):\*\*|\Z)",
        re.S)
    for name in SECTIONS}


def parse_entry(md):
    """Audit markdown -> {title, sections}; None when unparseable (#38 rows).

    Section names are the audit format locked by ADR-0004, not free prompt
    text — a prompt edit that reshapes them is a format change and goes
    through that ADR, at which point this parser moves with it.

    Two shapes exist in the corpus: bullet sections (`- **Did:**` with
    nested items) and paragraph sections (`**Did:** a; b; c`). Items are
    the nested bullets, or the semicolon-separated clauses of a paragraph
    (kept as one block for display, counted for the row).
    """
    title = audit_title(md)
    if title is None:
        return None
    sections = []
    for name in SECTIONS:
        sm = _SECTION_RE[name].search(md)
        if not sm:
            continue
        body = sm.group(1).strip()
        items = [i.strip() for i in re.findall(r"^\s*[-*]\s+(.*\S)", body, re.M)]
        if items:
            sections.append({"name": name, "items": items, "para": False,
                             "n": len(items)})
        elif body:
            sections.append({"name": name, "items": [body], "para": True,
                             "n": len([c for c in re.split(r";\s+", body) if c.strip()])})
    return {"title": title, "sections": sections}


def subagent_counts(conn):
    """{session_id: subagent transcripts filed under it} (issue #13) — the
    mechanical count both views' "N subagents" read; sessions with none absent.
    The registry knows them since ticket #87; v1's table keeps the rest."""
    return dict(conn.execute(
        "SELECT session_id, COUNT(*) FROM (SELECT session_id, agent_id FROM transcripts"
        " WHERE agent_id IS NOT NULL UNION SELECT session_id, agent_id"
        " FROM subagent_transcripts) GROUP BY session_id"))


def what_data(conn):
    """One row per session, newest day first — the cross-project ledger.

    LEFT JOIN so synced-but-unanalyzed sessions still get a (pending) row:
    the ledger must never silently omit a session the coverage line counts.
    A `lost` session (ticket #78) is the one place status is a view input:
    without it, "not yet" and "never" render identically.

    A session is filed under every local day it had usage (issue #9), so
    the ledger and the chart agree on which days are empty: the full row
    under its first active day, then a thin continuation row per later day
    — id, project, day, the status flags and a `cont` note — that the
    bundle's What (ui/src/lib/what.ts) resolves to the entry by id. A session with no usage keeps its start day
    alone; an undated one can't be windowed and stays one always-shown row.

    `sub` is the count of subagent transcripts filed under the session
    (issue #13) — a mechanical note so a large total has a visible cause;
    absent when there are none.
    """
    days = {sid: sorted(ds.split(",")) for sid, ds in conn.execute(f"""
            SELECT session_id, GROUP_CONCAT(d) FROM (
                SELECT DISTINCT session_id, {day_sql("at")} AS d
                FROM usage WHERE at IS NOT NULL)
            GROUP BY session_id""")}
    subs = subagent_counts(conn)
    rows = []
    for sid, project, date, skip, md, adr, pend, status in conn.execute(f"""
            SELECT s.id, project_of(s.project), {session_day('s')}, a.skip, a.markdown, a.adr_count,
                   a.session_id IS NULL, s.status
            FROM sessions s LEFT JOIN audit a ON a.session_id = s.id
            ORDER BY 3 DESC, s.rowid DESC"""):
        r = {"id": sid, "p": project, "d": date, "skip": skip, "adr": adr}
        if sid in subs:
            r["sub"] = subs[sid]
        if status == LOST and pend:  # an entry always outranks the status
            # the key is the /api/what <-> bundle contract (pinned by
            # test_serve's JSON asserts), not the status vocabulary —
            # equal to it only by coincidence, so a literal like "pend" below
            r["lost"] = 1
        elif status == "empty":  # #2: nothing extractable, never an audit row
            r["empty"] = 1
        elif status == FAILED and pend:  # #116: parked, not awaiting a run
            r["fail"] = 1
        elif pend:
            r["pend"] = 1
        elif not skip:
            entry = parse_entry(md)
            if entry is None:
                r["raw"] = md or ""
            else:
                r.update(entry)
        rows.append(r)
        active = days.get(sid) if date else None
        if active:
            r["d"] = first = active[0]
            flags = {k: 1 for k in ("skip", "pend", "lost", "empty", "fail") if r.get(k)}
            for day in active[1:]:   # day N counts calendar days, not resumes
                n = (datetime.date.fromisoformat(day)
                     - datetime.date.fromisoformat(first)).days + 1
                rows.append({"id": sid, "p": project, "d": day, **flags,
                             "cont": f"started {first} · day {n}"})
    # newest day first, undated last; stable, so a continuation lists after
    # the sessions that actually started that day
    rows.sort(key=lambda r: r["d"] or "", reverse=True)
    return rows


def where_data(conn):
    """The where-view blob, at (day, project) grain so the chrome's filters
    reshape every panel client-side.

    Pruned-transcript tool rows (NULL grains) ride along with ty '' —
    unknown, never dropped or reclassified at render time. Durations come
    from tool_use->tool_result pairing; unpaired calls count but carry no
    duration and read unknown (nu), not ok.
    """
    tools = []
    for d, p, ty, c, mt, n, e, nu, durs in conn.execute(f"""
            SELECT {day_sql("t.at")}, project_of(s.project),
                   COALESCE(t.consumer_type, ''), COALESCE(t.consumer, ''),
                   COALESCE(t.mcp_tool, ''), COUNT(*),
                   COALESCE(SUM(t.is_error), 0), SUM(t.is_error IS NULL),
                   GROUP_CONCAT(CASE WHEN t.result_at >= t.at THEN
                       CAST((julianday(t.result_at) - julianday(t.at))
                            * 86400000 AS INTEGER) END)
            FROM tool_events t JOIN sessions s ON s.id = t.session_id
            GROUP BY 1, 2, 3, 4, 5"""):
        r = {"d": d, "p": p, "ty": ty, "c": c, "n": n, "e": e, "nu": nu,
             "durs": sorted(int(x) for x in durs.split(",")) if durs else []}
        if mt:
            r["mt"] = mt
        tools.append(r)

    # message lens: distinct (consumer, message) pairs joined to usage on
    # message_id alone (globally unique — the #42 join contract)
    lens = [{"ty": ty, "c": c, "d": d, "p": p, "t": [i, o, cc, cr]}
            for ty, c, d, p, i, o, cc, cr in conn.execute(f"""
            SELECT g.consumer_type, g.consumer, {day_sql("u.at")},
                   project_of(s.project), SUM(u.input_tokens), SUM(u.output_tokens),
                   SUM(u.cache_creation_input_tokens),
                   SUM(u.cache_read_input_tokens)
            FROM (SELECT DISTINCT consumer_type, consumer, message_id
                  FROM tool_events
                  WHERE consumer_type IS NOT NULL
                    AND message_id IS NOT NULL) g
            JOIN usage u ON u.message_id = g.message_id
            JOIN sessions s ON s.id = u.session_id
            GROUP BY 1, 2, 3, 4""")]

    # session lens: sessions with known usage only (pruned = unknown). A
    # session's subagent count rides along as `na` (issue #13) — the tile's
    # agent count, attributed to the session's first day like the sessions
    # tile beside it; absent when none.
    subs = subagent_counts(conn)
    build_tok(conn)
    sess, sidx, srcs = [], {}, Counter()
    for sid, p, d, src, i, o, cc, cr in conn.execute(f"""
            SELECT u.session_id, project_of(s.project), MIN({day_sql("u.at")}), MIN(u.src),
                   SUM(u.input_tokens), SUM(u.output_tokens),
                   SUM(u.cache_creation_input_tokens),
                   SUM(u.cache_read_input_tokens)
            FROM tok u JOIN sessions s ON s.id = u.session_id
            GROUP BY u.session_id"""):
        sidx[sid] = len(sess)
        srcs[src] += 1
        sess.append({"p": p, "d": d, "t": [i, o, cc, cr],
                     **({"na": subs[sid]} if sid in subs else {})})
    # subagent tokens at (day, project) grain — the same base as the header's
    # day rows the tiles sum, so the tile's share is a true ratio in any window
    subd = [{"d": d, "p": p, "t": [i, o, cc, cr]}
            for d, p, i, o, cc, cr in conn.execute(f"""
            SELECT {day_sql("u.at")}, project_of(s.project),
                   SUM(u.input_tokens), SUM(u.output_tokens),
                   SUM(u.cache_creation_input_tokens),
                   SUM(u.cache_read_input_tokens)
            FROM tok u JOIN sessions s ON s.id = u.session_id
            WHERE u.agent_id IS NOT NULL GROUP BY 1, 2""")]
    cs = {}
    for ty, c, sid in conn.execute("""
            SELECT DISTINCT consumer_type, consumer, session_id
            FROM tool_events WHERE consumer_type IS NOT NULL"""):
        if sid in sidx:
            cs.setdefault((ty, c), []).append(sidx[sid])
    cons_sess = [{"ty": ty, "c": c, "s": v} for (ty, c), v in cs.items()]

    models = [{"d": d, "p": p, "m": m.replace("claude-", ""), "n": n,
               "t": [i, o, cc, cr]}
              for d, p, m, n, i, o, cc, cr in conn.execute(f"""
            SELECT {day_sql("u.at")}, project_of(s.project), u.model, COUNT(*),
                   SUM(u.input_tokens), SUM(u.output_tokens),
                   SUM(u.cache_creation_input_tokens),
                   SUM(u.cache_read_input_tokens)
            FROM tok u JOIN sessions s ON s.id = u.session_id
            WHERE u.model IS NOT NULL AND u.model != '<synthetic>'
            GROUP BY 1, 2, 3""")]

    # A db the listener never touched has no otel tables — latency and hook
    # panels read empty, coverage reads "—", nothing raises (ticket #50).
    has_otel = conn.execute("SELECT 1 FROM sqlite_master"
                            " WHERE name = 'otel_events'").fetchone()

    proj = dict(conn.execute("SELECT id, project_of(project) FROM sessions"))
    lat = {}
    for ts, attrs in conn.execute("""
            SELECT timestamp, attributes FROM otel_events
            WHERE event_name = 'api_request'""") if has_otel else []:
        a = json.loads(attrs)
        dur = _ms(a.get("duration_ms"))
        if dur is None:
            continue
        key = (local_day(ts), proj.get(a.get("session.id")),
               (a.get("model") or "?").replace("claude-", ""))
        lat.setdefault(key, []).append(dur)
    lat_rows = [{"d": d, "p": p, "m": m, "durs": sorted(v)}
                for (d, p, m), v in lat.items()]

    # reliability panel (#14): retries and MCP connection health at event
    # grain, the session id as the evidence. Self-excluded analysis sessions
    # drop out, as the coverage line promises; a session OTEL saw but sync
    # never did keeps its rows with the project unknown (NULL), like the
    # latency rows above — never dropped.
    retries, mcp_conn = [], []
    for name, ts, sid, p, attrs in conn.execute("""
            SELECT o.event_name, o.timestamp, o.session_id, project_of(s.project),
                   o.attributes
            FROM otel_events o LEFT JOIN sessions s ON s.id = o.session_id
            WHERE o.event_name IN ('api_error', 'api_retries_exhausted',
                                   'mcp_server_connection')
              AND o.session_id NOT IN (SELECT id FROM excluded_sessions)
            ORDER BY o.timestamp""") if has_otel else []:
        a = json.loads(attrs)
        r = {"d": local_day(ts), "p": p, "sid": sid}
        if name == "mcp_server_connection":
            mcp_conn.append({**r, "srv": a.get("server_name") or "?",
                             "st": a.get("status") or "?",
                             "ms": _ms(a.get("duration_ms"))})
        else:
            ex = name == "api_retries_exhausted"
            retries.append({**r, "m": (a.get("model") or "?").replace("claude-", ""),
                            "ex": ex,
                            "ms": _ms(a.get("total_retry_duration_ms")) if ex else None})

    # hook timing from OTel (ADR-0033 §7): total_duration_ms is the firing's
    # wall clock over all matching hooks; v1's hindsight.hook rows stay unread.
    # Grouped at (day, event) in SQL like tools (#176): ~100k firings, no
    # per-row json.loads; each duration still goes through _ms. Stored order
    # (rowid), as before: the panel's stable sort breaks count ties by it
    hooks = []
    for d, ev, n, durs in conn.execute(f"""
            SELECT {day_sql("timestamp")},
                   COALESCE(NULLIF(json_extract(attributes, '$.hook_event'), ''), '?'),
                   COUNT(*), GROUP_CONCAT(json_extract(attributes, '$.total_duration_ms'))
            FROM otel_events WHERE event_name = 'hook_execution_complete'
            GROUP BY 1, 2 ORDER BY MIN(rowid)""") if has_otel else []:
        ms = (_ms(x) for x in (durs or "").split(","))
        hooks.append({"d": d, "ev": ev, "n": n, "durs": sorted(x for x in ms if x is not None)})

    sunk = [{"p": p, "cat": cat, "pl": pl, "name": n, "tok": t}
            for p, cat, pl, n, t in conn.execute(
                "SELECT project, category, plugin, name, tokens "
                "FROM sunk_cost")]
    med = {}
    for p, v in conn.execute(f"""
            SELECT project_of(s.project), f.v FROM sessions s JOIN (
              SELECT session_id, input_tokens + cache_read_input_tokens
                     + cache_creation_input_tokens v,
                     ROW_NUMBER() OVER (PARTITION BY session_id
                                        ORDER BY at) rn
              FROM tok WHERE NOT side) f ON f.session_id = s.id AND f.rn = 1"""):
        med.setdefault(p, []).append(v)
    medians = {p: {"med": int(statistics.median(v)), "n": len(v)}
               for p, v in med.items()}

    one = lambda sql: conn.execute(sql).fetchone()[0]
    cov = {"usage_sessions": len(sess), "src": dict(srcs),
           "sessions": one("SELECT COUNT(*) FROM sessions"),
           "span": list(conn.execute(
               f"SELECT MIN({day_sql('at')}), MAX({day_sql('at')})"
               " FROM tok").fetchone()),
           # each token source's first and last day (ADR-0049 §1, §2)
           "src_span": {s: [a, b] for s, a, b in conn.execute(
               f"SELECT src, MIN({day_sql('at')}), MAX({day_sql('at')})"
               " FROM tok GROUP BY src")},
           "otel": (local_day(one("SELECT MIN(timestamp) FROM otel_events"))
                    if has_otel else ""),
           "hook": min((h["d"] for h in hooks), default=None),
           "excluded": one("SELECT COUNT(*) FROM excluded_sessions")}
    # errors behind the count (#33, ADR-0027): one row per failed call at
    # the tools rows' (day, project) keys so the client filter applies
    # untouched; the error line is derived here, the client only groups.
    # A NULL text ships with neither line nor text — counted, not captured.
    errs = []
    for d, p, ty, c, mt, sid, text in conn.execute(f"""
            SELECT {day_sql("t.at")}, project_of(s.project),
                   COALESCE(t.consumer_type, ''), COALESCE(t.consumer, ''),
                   t.mcp_tool, t.session_id, t.error_text
            FROM tool_events t JOIN sessions s ON s.id = t.session_id
            WHERE t.is_error = 1 ORDER BY t.at"""):
        r = {"d": d, "p": p, "ty": ty, "c": c, "sid": sid}
        if mt:
            r["mt"] = mt
        if text is not None:
            r["l"], r["t"] = error_line(text), text
        errs.append(r)

    return {"tools": tools, "lens": lens, "sess": sess, "subd": subd, "cs": cons_sess,
            "models": models, "lat": lat_rows, "hooks": hooks,
            "retries": retries, "conn": mcp_conn, "errs": errs,
            "sunk": sunk, "med": medians, "cov": cov, "cats": LEAGUE_CATS}


# #55: the league's category chips in order, and their defaults — shell and
# builtin (ubiquitous, unprunable) start off so the deliberate adds read first
LEAGUE_CATS = [{"t": t, "on": t not in ("shell", "builtin")}
               for t in ("mcp", "cli", "skill", "shell", "builtin")]


_ERR_HEADER = re.compile(r"^(### Error|Exit code \d+)$")


def error_line(text):
    """The one line an error is listed and grouped by (ADR-0027 §3): under
    a Python traceback header the last non-empty line; otherwise the first
    non-empty line after dropping the fixed header set (`### Error`,
    `Exit code N`) and the <tool_use_error> wrapper, which is stripped
    from around the text rather than counted as a line. Nothing left is
    ''. A display key, never a class.
    """
    # ponytail: a traceback followed by stray script output groups under
    # that output (4 of 24 real ones); upgrade path is to scan backwards
    # for the last `Name: message` line.
    if "Traceback (most recent call last)" in text:
        return next((l.strip() for l in reversed(text.splitlines()) if l.strip()), "")
    lines = text.replace("<tool_use_error>", "").replace("</tool_use_error>", "").splitlines()
    return next((l for l in map(str.strip, lines) if l and not _ERR_HEADER.match(l)), "")


def _ms(v):
    """An OTEL millisecond attribute as an int, or None — the CLI sends
    numbers as ints on some paths and as strings on others."""
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None




def declaring_projects(conn, projects_dir):
    """Selector entries: projects in the DB that are a folder under
    projects_dir today and whose resolved declaration is not absent (#64
    addendum, ADR-0032 — `none` = no view), busiest first. The house-master
    fallback declares for any name, so the folder check is what keeps out
    deleted projects, temp dirs, worktrees (folded into their parent by
    how.py) and paths outside the workspace."""
    root = Path(projects_dir)
    return [p for (p,) in conn.execute(
        "SELECT project FROM sessions WHERE project IS NOT NULL"
        " GROUP BY project ORDER BY COUNT(*) DESC, project")
        if (root / p).is_dir() and how.resolve_declaration(root / p)[0] != "absent"]


def stage_hues(names):
    """{stage name: hue token} for a declaration's stages (ADR-0046 §5): a
    whole name of Review or Release, ignoring case, takes its own hue; every
    other stage the ramp stage-1..stage-5 in declared order, skipping those
    two and cycling past five. A name not in it (off-script, the unbucketed
    lane) is `stage-off`."""
    out, n = {}, 0
    for name in names:
        if name.lower() in ("review", "release"):
            out[name] = f"stage-{name.lower()}"
        else:
            out[name] = f"stage-{n % 5 + 1}"
            n += 1
    return out


def how_json(conn, project, projects_dir):
    """How's JSON (#172, ADR-0047 §3): one declaring project's status
    narrative, phase runs (date order), unbucketed trail and stated-process
    aside, each stage mark named by its hue token. An unknown `p` says so
    and falls back to the busiest declaring project; with none declaring,
    the project is null. Days are local (ADR-0014); text is data, escaped by
    the page."""
    projects = declaring_projects(conn, projects_dir)
    out = {"projects": projects, "project": None, "unknown": None}
    if not projects:
        return out
    if project not in projects:
        out["unknown"] = project or None
        project = projects[0]
    d = how.how_data(conn, project, projects_dir)
    dec = d["declaration"]
    hues = stage_hues(s["name"] for s in dec["stages"])
    hue = lambda name: hues.get(name, "stage-off")  # noqa: E731
    trail = d["trail"]
    nar = how.narrative(conn, project, d) if dec["state"] == "valid" else None
    per = {}   # the unbucketed lane, by session (#64)
    for e in trail:
        per.setdefault(e["session_id"], []).append(e)
    return {**out, "project": project, "former": d["former"],
            "declaration": {k: dec[k] for k in ("state", "error", "source")},
            # a status-v1 row stays readable (marked stale) until the next run replaces it (#96)
            "narrative": nar and {
                "groups": [[g, nar["facts"].get(g) or []]
                           for g in (BOUNDS if nar["prompt_version"] == "status-v1" else BOUNDS_V2)],
                "written": nar["written_day"], "model": nar["model"], "stale": nar["stale"]},
            "runs": [{**r, **x, "hue": hue(r["stage"])} for r, x in zip(d["runs"], d["run_detail"])],
            "trail_sessions": [] if dec["state"] == "valid" else [
                {"day": local_day(es[0]["at"]) or "?", "events": len(es),
                 "title": d["sessions"].get(sid, {}).get("title"), "names": how.used_names(es),
                 "hue": "stage-off"}
                for sid, es in sorted(per.items(), key=lambda kv: kv[1][0]["at"] or "", reverse=True)],
            "stages": [{"name": s["name"], "hue": hue(s["name"]), "count": a["count"],
                        "first": local_day(a["first_seen"]), "last": local_day(a["last_seen"]),
                        "markers": {k: s[k] for k in how.MARKER_KEYS if s[k]}}
                       for s, a in zip(dec["stages"], d["summary"])],
            "off_script": [{k: o[k] for k in ("kind", "name", "count", "sessions")} for o in d["off_script"]],
            "boundaries": d["boundaries"],
            "tally": {"sessions": len(d["sessions"]), "trail": len(trail),
                      "days": len({local_day(e["at"]) for e in trail}),
                      "span": [local_day(trail[0]["at"]) or "?", local_day(trail[-1]["at"]) or "?"]
                      if trail else None}}


def app_file(rel):
    """The bundle's bytes and type for `rel` (the path under /app/), or None.
    Only regular files found by walking cli/app/ are served, so traversal in
    any spelling, absolute paths, directories and symlinks match nothing. The
    index carries the live tokens.css, inlined per request (ADR-0047 §4)."""
    rel = rel or "index.html"
    for root, _, files in os.walk(APP):
        for f in files:
            full = Path(root, f)
            if full.relative_to(APP).as_posix() == rel and not full.is_symlink():
                if rel == "index.html":
                    page = full.read_text().replace(
                        "</head>", f"<style>{TOKENS_CSS.read_text()}</style></head>", 1)
                    return page.encode(), "text/html; charset=utf-8"
                return full.read_bytes(), mimetypes.guess_type(f)[0] or "application/octet-stream"
    return None


# Routes the bundle answers, and its JSON (ADR-0047 §3). The /app/<view>
# previews retired once all three views cut over (#173); /app/ stays the
# bundle's asset path and serves its index.html as the bare shell.
BUNDLE_VIEWS = ("/what", "/where", "/how")
API = {"/api/shell": lambda conn, q, _: {**header_data(conn), "breakage": breakage_rows(conn)},
       "/api/what": lambda conn, q, _: what_data(conn),
       "/api/where": lambda conn, q, _: where_data(conn),
       "/api/how": lambda conn, q, projects_dir: how_json(
           conn, parse_qs(q).get("p", [""])[0], projects_dir)}


def make_server(port, db_path, projects_dir=DEFAULT_PROJECTS_DIR):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # DNS rebinding: a page whose domain resolves to 127.0.0.1 is same-origin here.
            if not loopback_host(self.headers.get("Host")):
                self.send_error(403)
                return
            path, _, query = self.path.partition("?")
            if path == "/":
                self.send_response(302)
                self.send_header("Location", "/what")
                self.end_headers()
                return
            if path in BUNDLE_VIEWS:   # the view is picked from the pathname (ADR-0047 §3)
                body, ctype = app_file("index.html")
            elif path.startswith("/app/"):
                found = app_file(path.removeprefix("/app/"))
                if found is None:
                    self.send_error(404)
                    return
                body, ctype = found
            elif path in API:
                conn = open_db(db_path)
                try:
                    body = json.dumps(API[path](conn, query, projects_dir)).encode()
                finally:
                    conn.close()
                ctype = "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def db_missing(db):
    """Startup guard: the reason this db can't serve, or None when it can.
    A DB file the listener created alone (otel rows only) has no sessions
    table — the same "run an analysis first" answer as no file at all."""
    if not Path(db).exists():
        return f"no database at {db} — run an analysis first"
    conn = open_db(db)
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master"
                            " WHERE name = 'sessions'").fetchone():
            return f"no analysis tables in {db} — run an analysis first"
    finally:
        conn.close()
    return None


def stop_on_signal(signum, frame):
    """The stop line of the view-use record (#130). SIGKILL can't be caught, so a
    start with no stop line before the next start means SIGKILL or a crash."""
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} views server stop"
          f" {signal.Signals(signum).name} pid {os.getpid()}", flush=True)
    raise SystemExit(0)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--projects-dir", type=Path, default=DEFAULT_PROJECTS_DIR)
    ap.add_argument("--log", action="store_true",
                    help="log to Hindsight home's logs/serve.log (the launchd job)")
    args = ap.parse_args(argv)
    if args.log:
        log_to("serve.log")
    # The start line of the view-use record (#130), before any reason not to serve.
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} views server start pid {os.getpid()}",
          flush=True)
    port, db = args.port, args.db
    msg = db_missing(db)
    if msg:
        print(msg)
        return 1
    server = make_server(port, db, args.projects_dir)
    print(f"hindsight · http://127.0.0.1:{server.server_address[1]}/what · Ctrl-C to stop")
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop_on_signal)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
