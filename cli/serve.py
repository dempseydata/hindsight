"""hindsight on-demand foreground server (ADR-0008, ticket #44).

  serve.py [--port N] [--db PATH]   run in the foreground (default :8321)

Started to look, Ctrl-C when done. Strictly read-only over SQLite (mode=ro
URI): never invokes the model, never writes the DB, never grows a run
button. The where-view's metrics refresh is browser reload — every GET
re-queries the DB live. design/tokens.css (the direction contract) is
inlined at render time, so a token edit shows on the next reload.
The restyle's committed bundle (cli/app/, built from ui/) is served under
/app/, its index.html carrying the same live tokens.css (ADR-0047 §2–4).

Every day bucket is the operator's local day, converted at read time from
the stored UTC timestamp (ADR-0014) — `day_sql()` in SQL, `local_day()` in
Python, both from analyze.py so the two can never drift.

One shell for all three views (ADR-0029 §1, #52): top bar, nav row, page
header, page body. Filter chrome (what and where): project chips that
filter, never switch, heading the page body; window presets 7/14/28/90/all, default 14, anchored to the
last-synced day, and a hide-cache-reads toggle, in the page header's
actions slot; and a `#chart` mount in the first card whose visual is the view's own (ADR-0028) — a session heatmap on what, the
stacked per-day token chart on where — both calendar-continuous,
scrollable, newest at right. A click on a day toggles it in a selection
set, shift-click adds a range from the last-clicked day; the set, when
non-empty, is the window. Views mount by registering a re-render
callback via `hs.onFilter(fn)` in page JS.

What-view (ticket #45): the cross-project session ledger — one collapsed
row per audit entry (project chip · title · n actions / n decisions · ADR
badge when nonzero), day roll-up as render-time grouping only, expanding
via native <details> to the full Actions / Decisions / Setup-changes entry
(the stored headers stay Did / Decided; the rename is at render). Four
tiles above it — sessions, actions, decisions, ADRs over the window — are
a radio group keying the heatmap's hue. SKIP
sessions render as dim one-liners; #38's malformed refusal rows are
tolerated (dim row, raw text in the expansion), never repaired here.

Where-view (ticket #48): the panel dashboard — tiles, consumer league
(dual lens: session-lens hands a consumer every session it appeared in,
message-lens only the API responses that invoked it, joined on message_id
alone per #42; category chips scope the league, mcp+cli+skill on by
default per #55), models + latency, MCP servers, CLI tools, sunk-cost
ledger, hook activity. Sparks share one 30-calendar-day axis; errors/day
render beneath calls; OTEL-fed sparks shade the pre-coverage region.
Pricing/cost columns are never rendered (ADR-0003).

How-view (ticket #65, ADR-0010/0011/0012): one declaring project at a time
(`?p=`; the selector lists projects whose resolved declaration is not
absent — `local-process.md` reading `none` = no view, ADR-0032), rendered server-side with no script: the
status card (model-written Standing / Superseded / Now from `status_narrative`, ADR-0035,
marked stale when its ledger hash no longer matches the live ledger, the
mechanical line when absent) over the phase runs newest first, beside the
stated-process panel. It takes the shell with an empty actions slot and
the selector as the chip row; the chips / chart / window chrome does not
appear — the choice switches, it never filters. An invalid declaration
renders its line-numbered error and the trail grouped by session.
"""
import argparse
import datetime
import html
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
from home import loopback_host
from analyze import (DEFAULT_PROJECTS_DIR, DEFAULT_DB, LOST, REPO,  # noqa: E402 — one authority on paths
                     BREAKAGE_COLS, SECTIONS, SIDE_REQUESTS, audit_title, breakage_text,
                     day_sql, local_day, session_day)
from score import BOUNDS, BOUNDS_V2  # noqa: E402 — narrative group names; eval/ on sys.path via analyze

TOKENS_CSS = REPO / "design" / "tokens.css"
# View CSS/JS/HTML, one file per extracted constant (ticket #80). The CSS is
# tokens only — every colour via var(--o-*), chart ink on the ink palette,
# selection on the compare hue (floor rules, tokens.css).
ASSETS = REPO / "cli" / "assets"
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


def tok_sql(conn):
    """A `tok` CTE in usage's columns plus `src` and `side` (ADR-0033 §4):
    a session's tokens from OTel api_request when OTel saw it, else its
    usage rows labelled with their provenance — never mixed in a session.
    The OTel attributes read are declared in analyze.OTEL_DECLARED."""
    usage = ("SELECT session_id, at, input_tokens, output_tokens,"
             " cache_creation_input_tokens, cache_read_input_tokens, model, agent_id,"
             " provenance AS src, 0 AS side FROM usage")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'otel_events'").fetchone():
        return f"WITH tok AS ({usage})"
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
        FROM otel_events WHERE event_name = 'api_request' AND session_id IS NOT NULL),
      tok AS (SELECT * FROM o UNION ALL {usage}
              WHERE session_id NOT IN (SELECT session_id FROM o))"""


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


def breakage_banner(conn):
    """One banner per open breakage row, on every view — it shows wherever
    the operator lands. Tier-coloured with the semantic roles; the
    acknowledge command is on the banner because that is the one place the
    operator meets the id."""
    # the tier as a filled badge (ADR-0030 §9): problem on the problem fill,
    # informational on the ok fill — red pairs with blue
    return "".join(
        f'<div class="breakage {r["tier"]}"><span class="o-badge'
        f' o-{"problem" if r["tier"] == "problem" else "ok"}">{r["tier"]}</span>'
        f" <b>{r['heading']}</b> {html.escape(r['text'])} "
        f"<code>analyze.py acknowledge-breakage {r['id']}</code> to close</div>"
        for r in breakage_rows(conn))


def header_data(conn):
    tok = tok_sql(conn)
    days = [{"d": d, "p": p, "t": [i, o, cc, cr]} for d, p, i, o, cc, cr in
            conn.execute(f"""{tok}
        SELECT {day_sql("u.at")}, project_of(s.project),
               SUM(u.input_tokens), SUM(u.output_tokens),
               SUM(u.cache_creation_input_tokens), SUM(u.cache_read_input_tokens)
        FROM tok u JOIN sessions s ON s.id = u.session_id
        WHERE u.at IS NOT NULL GROUP BY 1, 2""")]
    projects = list(conn.execute(f"""{tok}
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
    — id, project, day, the status flags and a `cont` note — that what.js
    resolves to the entry by id. A session with no usage keeps its start day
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
            # the blob key is the serve<->what.js contract (pinned by
            # test_serve's rendering asserts), not the status vocabulary —
            # equal to it only by coincidence, so a literal like "pend" below
            r["lost"] = 1
        elif status == "empty":  # #2: nothing extractable, never an audit row
            r["empty"] = 1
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
            flags = {k: 1 for k in ("skip", "pend", "lost", "empty") if r.get(k)}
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
    tok = tok_sql(conn)
    sess, sidx, srcs = [], {}, Counter()
    for sid, p, d, src, i, o, cc, cr in conn.execute(f"""{tok}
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
            for d, p, i, o, cc, cr in conn.execute(f"""{tok}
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
              for d, p, m, n, i, o, cc, cr in conn.execute(f"""{tok}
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
    # wall clock over all matching hooks; v1's hindsight.hook rows stay unread
    hooks = []
    for ts, attrs in conn.execute("""
            SELECT timestamp, attributes FROM otel_events
            WHERE event_name = 'hook_execution_complete'""") if has_otel else []:
        a = json.loads(attrs)
        hooks.append({"d": local_day(ts), "ev": a.get("hook_event") or "?",
                      "dur": _ms(a.get("total_duration_ms"))})

    sunk = [{"p": p, "cat": cat, "pl": pl, "name": n, "tok": t}
            for p, cat, pl, n, t in conn.execute(
                "SELECT project, category, plugin, name, tokens "
                "FROM sunk_cost")]
    med = {}
    for p, v in conn.execute(f"""{tok}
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
               f"{tok} SELECT MIN({day_sql('at')}), MAX({day_sql('at')})"
               " FROM tok").fetchone()),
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
            "sunk": sunk, "med": medians, "cov": cov}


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


def _hue(d, stage):
    """Inline `--stage` for a declared stage: -1..-5 in declaration order,
    cycling past five (tokens.css). An off-script run (#17) sets nothing, so
    how.css's `var(--stage, …)` falls back to the contract's `--o-stage-off`."""
    names = [s["name"] for s in d["declaration"]["stages"]]
    if stage not in names:
        return ""
    return f' style="--stage: var(--o-stage-{names.index(stage) % 5 + 1})"'


def _span(a, b):
    """Day-granular date or range, escaped like everything from the DB."""
    a, b = html.escape(local_day(a) or "?"), html.escape(local_day(b) or "?")
    return a if a == b else f"{a} → {b}"


def _status(conn, d):
    """The status card: how.narrative's row (already judged stale or not —
    the data seam lives beside the writer, #81), else the mechanical line —
    nothing generated here (ADR-0008), and no SQL here either."""
    runs = d["runs"]
    nar = how.narrative(conn, d["project"], d)
    # a stage panel (#55): its rule is the current run's stage
    hue = _hue(d, runs[-1]["stage"]) if runs else ""
    out = [f'<div class="o-stage-panel status{"" if runs else " none"}"{hue}><h2>{_icon("clock")}Status</h2>']
    if nar:
        out.append('<div class="facts">')
        # the contract's group names, in contract order; a status-v1 row stays
        # readable (marked stale) until the next run replaces it (#96)
        for g in BOUNDS if nar["prompt_version"] == "status-v1" else BOUNDS_V2:
            items = nar["facts"].get(g) or []
            out.append(f"<div><h3>{g}</h3><ul>" + ("".join(
                f"<li>{html.escape(x)}</li>" for x in items)
                or '<li class="none">nothing</li>') + "</ul></div>")
        out.append("</div>")
        out.append(f'<p class="mech">narrative written {html.escape(nar["written_day"])}'
                   f" by {html.escape(nar['model'])}"
                   + (' · <span class="stale">stale — the ledger or the ADRs have moved'
                      " since; the next analysis run regenerates it</span>"
                      if nar["stale"] else "")
                   + "</p>")
    else:
        out.append('<p>No status narrative yet — it is written by the analysis'
                   " run once this project has phase runs.</p>")
    if runs:
        now, tally = runs[-1], Counter(r["stage"] for r in runs)
        out.append(f'<p class="mech"><b>{html.escape(now["stage"])}</b> since {html.escape(now["start"])}'
                   f" · {len(runs)} runs · {len(d['sessions'])} sessions"
                   f" · {_span(d['trail'][0]['at'], d['trail'][-1]['at'])} · "
                   + " · ".join(f"{html.escape(s['name'])} ×{tally.get(s['name'], 0)}"
                                     for s in d["declaration"]["stages"])
                   + (f" · {how.OFF_SCRIPT} ×{tally[how.OFF_SCRIPT]}" if tally[how.OFF_SCRIPT] else "")
                   + "</p>")
    out.append("</div>")
    return "".join(out)


def _runs(d):
    """Phase-run bands, newest first: headerless cards (#55), each ruled in
    its stage hue; the current run wears the filled `now` badge (#71)."""
    out = ["<h2>Phase runs · newest first</h2>"]
    last, badge = len(d["runs"]) - 1, '<span class="o-badge o-ok">now</span>'
    for i, (r, x) in reversed(list(enumerate(zip(d["runs"], d["run_detail"])))):
        titles = "".join(f"<li>{html.escape(t)}</li>" for t in r["titles"])
        if not titles:
            titles = '<li class="dim">no audit titles in this run</li>'
        meta = ""
        if x["names"]:
            meta += f'<p class="meta">used: {html.escape(", ".join(x["names"]))}</p>'
        if x["minor"]:
            meta += '<p class="meta">also: ' + html.escape(" · ".join(
                f"{k} {n}" for k, n in x["minor"].items())) + "</p>"
        out.append(
            f'<div class="o-card run"{_hue(d, r["stage"])}><div class="o-card-body">'
            f'<div class="who"><b>{html.escape(r["stage"])}'
            f'{badge if i == last else ""}</b>'
            f'<small>{_span(r["start"], r["end"])}</small>'
            f'<small>{x["sessions"]} session{"s" * (x["sessions"] != 1)} · {x["events"]} events</small></div>'
            f"<div><ul>{titles}</ul>{meta}</div></div></div>")
    return "".join(out)


def _sessions(d):
    """Invalid declaration: no stages, so no runs — the trail grouped by
    session, newest first, is the unbucketed lane (#64)."""
    per = {}
    for e in d["trail"]:
        per.setdefault(e["session_id"], []).append(e)
    out = ["<h2>Trail by session · newest first · unbucketed</h2>"]
    for sid, es in sorted(per.items(), key=lambda kv: kv[1][0]["at"] or "", reverse=True):
        t = d["sessions"].get(sid, {}).get("title")
        names = how.used_names(es)
        out.append(
            f'<div class="o-card run"><div class="o-card-body"><div class="who">'
            f'<b>{local_day(es[0]["at"]) or "?"}</b>'
            f"<small>{len(es)} events</small></div><div><ul>"
            + (f"<li>{html.escape(t)}</li>" if t else '<li class="dim">no audit title</li>')
            + "</ul>" + (f'<p class="meta">used: {html.escape(", ".join(names))}</p>'
                         if names else "") + "</div></div></div>")
    return "".join(out)


def _aside(d):
    """Stated-process panel (valid) or the invalidity banner; the trail
    tally closes both."""
    dec = d["declaration"]
    # the source line (ADR-0032): whose declaration this is
    source = f'<p class="note">process: <code>{html.escape(dec["source"])}</code></p>'
    tally = (f'<p class="note">{len(d["sessions"])} sessions · {len(d["trail"])} trail events'
             f" · {len({local_day(e['at']) for e in d['trail']})} active days</p>")
    if dec["state"] == "invalid":
        return (f'<div class="warn"><b>{_icon("alert-triangle")}Declaration invalid — ignored whole.</b>'
                f"<br>{html.escape(dec['error'])}</div>" + source + tally)
    out = [f'<h2>{_icon("list-check")}Stated process</h2>', source]
    for s, agg in zip(dec["stages"], d["summary"]):
        mk = " · ".join(f"{k}: {', '.join(s[k])}" for k in how.MARKER_KEYS if s[k])
        if agg["count"]:
            out.append(f'<div class="o-stage-panel stage"{_hue(d, s["name"])}><b>{html.escape(s["name"])}</b>'
                       f'<small>{agg["count"]} events · {_span(agg["first_seen"], agg["last_seen"])}</small>'
                       f'<span class="mk">{html.escape(mk)}</span></div>')
        else:
            out.append(f'<div class="o-stage-panel stage none"{_hue(d, s["name"])}><b>{html.escape(s["name"])}</b>'
                       f'<small>nothing observed</small><span class="mk">{html.escape(mk)}</span></div>')
    off, bounds = d["off_script"], d["boundaries"]
    # the exclusion rides a note, not the h2: the label style is uppercase and
    # a command name is an identifier — /model must not read as /MODEL (#69)
    excluded = (f'<p class="mk">{sum(bounds.values())} session-boundary events excluded: '
                + ", ".join(f"{html.escape(n)} ×{c}" for n, c in bounds.items()) + "</p>"
                if bounds else "")
    # a card titled Off-script (#55, #44): note visible, list collapsed
    out.append('<div class="o-card"><div class="o-card-head"><div><h2 class="o-card-title">'
               f'{_icon("route-slash")}Off-script</h2><p class="o-card-sub">'
               f'{sum(o["count"] for o in off)} events · {len(off)} distinct</p></div></div>'
               f'<div class="o-card-body">{excluded}<details><summary>show list</summary>'
               '<ul class="off">' + "".join(
                   f'<li>{html.escape(o["kind"])} {html.escape(o["name"])} ×{o["count"]}</li>' for o in off)
               + "</ul></details></div></div>")
    out.append(tally)
    return "".join(out)


def how_html(conn, project, projects_dir):
    """Selector + the one project's view; an unknown `?p=` says so and
    falls back to the busiest declaring project."""
    projects = declaring_projects(conn, projects_dir)
    if not projects:
        return ("<p>No project declares a process — every project's root"
                " <code>local-process.md</code> reads <code>none</code> (ADR-0032).</p>")
    unknown = ""
    if project not in projects:
        if project:
            unknown = (f'<p class="note">{html.escape(project)} declares no process'
                       " — showing the busiest declaring project</p>")
        project = projects[0]
    sel = "".join(f'<a href="/how?p={html.escape(p)}"{" aria-current=page" if p == project else ""}>'
                  f"{html.escape(p)}</a>" for p in projects)
    d = how.how_data(conn, project, projects_dir)
    body = (_status(conn, d) + _runs(d)) if d["declaration"]["state"] == "valid" else _sessions(d)
    if not d["trail"]:
        body = "<p>No trail events for this project.</p>"
    # the one place a former name is rendered (ADR-0018)
    formerly = (f'<p class="note">formerly {html.escape(", ".join(d["former"]))}</p>'
                if d["former"] else "")
    return (f'<div id="hsel">{sel}</div>{unknown}{formerly}<p class="note">the choice switches the view'
            f" — workspace folders that declare a process; worktree sessions count toward their project</p>"
            f'<section id="how"><aside>{_aside(d)}</aside><div>{body}</div></section>')

VIEWS = ("what", "where", "how")


def _asset(name):
    """Read a cli/assets file per request — the tokens.css seam (ticket #80)."""
    return (ASSETS / name).read_text()


def _blob(obj):
    """JSON safe to embed in a <script> tag: model text can hold "</script>"
    or "<!--", so every "<" goes out as its JSON escape."""
    return json.dumps(obj).replace("<", "\\u003c")


def _icon(name, fallback=""):
    """A glyph placeholder (ADR-0030 §2): icons.js fills it with inline SVG,
    replacing the fallback text."""
    return f'<span data-icon="{name}" aria-hidden="true">{fallback}</span>'


def _help(pid, note):
    """A card's help `?` and its popover (ADR-0029 §2, ADR-0030 §4): the
    platform popover, so open, Esc and click-outside need no script. `note`
    is trusted markup; a note a view fills by id keeps its id inside it."""
    return (f'<button class="o-help" popovertarget="{pid}" aria-label="help">'
            f'{_icon("help-circle", "?")}</button><div class="o-pop" id="{pid}" popover>{note}</div>')


NAV_GLYPH = {"what": "list", "where": "chart-pie", "how": "route"}
# the header visual's card per view: glyph and title (ADR-0029 §1)
VISUAL = {"what": ("calendar", "Sessions per day"), "where": ("chart-bar", "Tokens per day")}
# what's help note: ADR-0028 §3's counting rule, verbatim (ADR-0030 §5)
COUNTING_RULE = ("<b>The heatmap follows the ledger rule.</b> A session counts on every local"
                 " day it had usage (#9's rule); actions, decisions and ADRs count on the"
                 " session's first day, where the entry lives. The heatmap and the ledger agree"
                 " on which days are empty, under any project filter — the same invariant"
                 " <code>what_data</code> already states for the chart.")


def _nav(view):
    """The nav row, current view marked. Hrefs stay exactly /what /where /how
    inside <header> (ADR-0030 §1): chrome.js finds the how link by
    `header nav a[href^="/how"]`."""
    return "".join(f'<a href="/{v}"{" aria-current=page" if v == view else ""}>'
                   f"{_icon(NAV_GLYPH[v])}{v}</a>" for v in VIEWS)


def render(view, conn, query="", projects_dir=DEFAULT_PROJECTS_DIR):
    """One shell for every view (ADR-0029 §1, #52): top bar, nav row, page
    header (pretitle, title, description, actions slot), then the page body
    — banners, the chip row, and on what/where the header visual card."""
    head_js, view_css, tail = _asset("icons.js"), _asset(f"{view}.css"), ""
    if view == "how":
        project = parse_qs(query).get("p", [""])[0]
        synced = synced_through(conn)
        pretitle = f"synced through {synced or 'never'}"
        desc = ("the process actually followed, per project: a status over phase runs"
                " beside the stated process — no order rules, no verdicts (ADR-0010)")
        actions = '<div class="o-actions"></div>'
        # how_html opens with the project selector: the page body's chip row
        body = how_html(conn, project, projects_dir)
        head_js += _asset("how.js")
    else:
        data = header_data(conn)
        pretitle = f'synced through {data["synced"] or "never"} · {data["sessions"]} sessions'
        desc = ("token usage per session from OTel, else the transcript's — days without"
                " data render as gaps;"
                " pruned transcripts read unknown, never zero")
        actions = ('<div class="o-actions" id="ctl">window:'
                   + "".join(f' <button data-w="{w}">{w}</button>'
                             for w in ("7", "14", "28", "90", "all"))
                   + ' <button id="tclear">clear</button>'
                   ' <label><input type="checkbox" id="hidecr"> hide cache reads</label></div>')
        hidden = set(data["hidden"])
        chips = "".join(
            f'<button data-p="{html.escape(p)}"'
            f'{" data-hidden" if p in hidden else ""}>{html.escape(p)}</button>'
            for p in data["chips"])
        hidden_note = (f' · {len(hidden)} hidden — workspace folder gone at the last'
                       f' analysis run (ADR-0009): <button id="reveal"'
                       f' aria-pressed="false">show hidden ({len(hidden)})</button>'
                       if hidden else "")
        glyph, title = VISUAL[view]
        # what.js fills it: trivial sessions left out under the current filter
        trivial_note = '<span id="trivial"></span>' if view == "what" else ""
        # where's coverage line stays visible after the chips (ADR-0030 §4)
        wcov = '<p class="note" id="wcov"></p>' if view == "where" else ""
        blob = what_data(conn) if view == "what" else where_data(conn)
        body = (f'<div id="chips">{chips}</div>'
                f'<p class="note">{data["tail"]} projects have no chip (scratch dirs, probes,'
                f" low volume) — their data is still counted; chips filter, never switch."
                f"{hidden_note}{trivial_note}</p>{wcov}"
                f'<div class="o-card"><div class="o-card-head"><div>'
                f'<h2 class="o-card-title">{_icon(glyph)}{title}</h2>'
                '<p class="o-card-sub">click a day to filter to it, more days to add them,'
                " shift-click for a range, a selected day again to remove it — a preset or"
                " clear empties the selection</p></div>"
                + (f'<div class="o-card-actions">{_help("whelp", COUNTING_RULE)}</div>'
                   if view == "what" else "") + "</div>"
                '<div class="o-card-body"><div id="chart"></div></div></div>'
                + _asset(f"{view}.html"))
        tail = (f"<script>const DATA = {_blob(data)};{_asset('chrome.js')}"
                f"const {view.upper()} = {_blob(blob)};{_asset(f'{view}.js')}</script>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>hindsight · {view}</title>
<link rel="icon" href="data:,">
<script>{_asset("theme.js")}{head_js}</script>
<style>{TOKENS_CSS.read_text()}{_asset("chrome.css")}{view_css}</style></head><body>
<header>
<div class="o-topbar"><div class="o-container"><b class="o-brand">hindsight</b><button id="theme"></button></div></div>
<nav class="o-navrow"><div class="o-container">{_nav(view)}</div></nav>
</header>
<div class="o-page-head"><div class="o-container"><div>
<div class="o-pretitle">{pretitle}</div>
<h1 class="o-page-title">{view.capitalize()}</h1>
<p class="o-page-desc">{desc}</p></div>{actions}</div></div>
<main class="o-page-body"><div class="o-container">{breakage_banner(conn)}{body}</div></main>
{tail}</body></html>"""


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
            view = path.lstrip("/")
            if path.startswith("/app/"):
                found = app_file(path.removeprefix("/app/"))
                if found is None:
                    self.send_error(404)
                    return
                body, ctype = found
            elif path == "/api/shell":
                conn = open_db(db_path)
                try:
                    body = json.dumps({**header_data(conn), "breakage": breakage_rows(conn)}).encode()
                finally:
                    conn.close()
                ctype = "application/json"
            elif view in VIEWS:
                conn = open_db(db_path)
                try:
                    body = render(view, conn, query, projects_dir).encode()
                finally:
                    conn.close()
                ctype = "text/html; charset=utf-8"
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
    args = ap.parse_args(argv)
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
