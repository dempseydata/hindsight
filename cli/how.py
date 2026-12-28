"""The how-view data pipeline (ticket #63) — everything below rendering.

Per ADR-0010: the process trail is a mechanical date-ordered merge of
command grains, skill invocations and file writes for one workspace
project, with audit titles supplying the prose. Per ADR-0011: the process
declaration is a strict hand-parsed YAML subset, three states (absent /
invalid / valid), whole declaration rejected on any fault. Per ADR-0032
(#94) it is resolved: a root `local-process.md` decides, else the house
master named under `## Process` in the user-level CLAUDE.md;
`.claude/my-process.md` is never read. The checker is deliberately dumb —
presence, first/last-seen per stage, off-script list — no order rules, no
verdicts.

Output of how_data() (the greybox ticket consumes it directly):
  former:      [name]  names the folder carried before this one, oldest
               first (ADR-0018) — the header's "formerly …", rendered
               nowhere else; [] when never renamed
  declaration: {state, error, stages, source}   error = "line N: reason"
               when invalid; source = "local-process.md" or
               "house master <path>" — the view's source line
  trail:       [{at, session_id, kind, name, stage}]  date order;
               kind command|skill|write; stage None when unbucketed
  summary:     [{name, count, first_seen, last_seen}] per declared stage,
               in stated order; count 0 = "nothing observed"
  off_script:  [{kind, name, count, first_seen, last_seen, sessions}]
               first-seen order; sessions = [{id, day, title, steps}] the item
               appeared in, newest first (#194), steps = session_steps()
  boundaries:  {name: count}  unbucketed session boundaries set aside from
               off-script (ticket #70) — stated in the off-script total,
               never silently dropped
  sessions:    {session_id: {date, title}}  title = audit title or None
  runs:        [{stage, start, end, titles}]  the run ledger (ticket #64):
               phase runs in date order, empty unless the declaration is
               valid — with `adrs`, the status narrative's input (ADR-0035).
               stage is a declared name or OFF_SCRIPT (#17); start/end are
               local days (ADR-0014); trail `at` stays UTC
  adrs:        [{number, date, title, status, touches}]  the project's ADR
               headers (ADR-0035 §3), the narrative's second input; [] unless
               the declaration is valid
  run_detail:  [{sessions, events, names, minor}]  parallel to runs — what
               the view shows per run beyond the ledger (ticket #65);
               kept apart so the ledger's content hash stays the narrative's
               key
"""
import hashlib
import json
import re
import sqlite3
from collections import Counter
from itertools import groupby
from pathlib import Path

from analyze import (DEFAULT_PROJECTS_DIR, _git, MODEL, SKILL, STATUS_VERSION,
                     audit_title, local_day, session_day)
from extract import FILE_TOOLS
from score import title_changes  # ADR-0040: shared with the write-time gate
from substrate import former_names

# commands and skills are one name pool seen through two capture paths
# (ADR-0011): /implement typed is a grain, Skill(implement) is a tool event,
# and either is evidence of the stage that declares the name in either list
NAME_KEYS = ("commands", "skills")
MARKER_KEYS = NAME_KEYS + ("paths",)
MIN_RUN = 3  # a shorter band of one stage folds into the run before it (#64)
# issue #17: events no stage claimed band into runs of their own under this
# label — the declaration's rot detector made visible. Never a declared stage.
OFF_SCRIPT = "off-script"
# ticket #70: session boundaries — Claude Code's own /clear, /model and
# /compact (#17), and wayfinder as the house pipeline's session front door —
# open sessions, they don't mark process steps. Applied only to events no
# stage claimed, so a declaration that lists wayfinder under a stage still wins.
SESSION_BOUNDARIES = ("clear", "model", "compact", "wayfinder")
# ADR-0032: the pointer to the house master lives here; a module global so
# tests point it at a synthetic file, never the operator's
USER_CLAUDE_MD = Path.home() / ".claude" / "CLAUDE.md"
LOCAL = "local-process.md"


class DeclarationInvalid(Exception):
    pass


def match_name(marker, stored):
    """ADR-0011: bare marker = whole tail segment after the last colon;
    qualified marker = exact. Case-sensitive, no globs."""
    if ":" in marker:
        return marker == stored
    return marker == stored or stored.endswith(":" + marker)


def is_boundary(e):
    return e["kind"] == "command" and any(
        match_name(b, e["name"].lstrip("/")) for b in SESSION_BOUNDARIES)


def match_path(marker, rel):
    """Trailing slash = any write under that subtree; otherwise exact."""
    return rel.startswith(marker) if marker.endswith("/") else rel == marker


def _list(value, n):
    """Inline `[a, b]` list of bare scalars — the only list form allowed."""
    if not (value.startswith("[") and value.endswith("]")):
        raise DeclarationInvalid(f"line {n}: expected an inline list like [a, b]")
    inner = value[1:-1].strip()
    items = [i.strip() for i in inner.split(",")] if inner else []
    if any(not i or i[0] in "\"'[{" for i in items):
        raise DeclarationInvalid(f"line {n}: list items must be bare names")
    return items


def _parse(lines):
    """lines: (1-based number, text) of the fenced body. Grammar: `stages:`
    then `  - name: X` items, each with optional `    <marker>: [..]`.
    Ambiguity is rejected here: a name marker that would match another
    stage's marker (by match_name, so `grilling` vs `x:grilling` collide)
    or a path marker repeated across stages — the same marker in one
    stage's commands and skills is not ambiguous."""
    stages, cur, seen_names, seen_paths = [], None, [], {}
    for n, raw in lines:
        if not raw.strip():
            continue
        indent, line = len(raw) - len(raw.lstrip(" ")), raw.strip()
        if indent == 0:
            if line != "stages:":
                raise DeclarationInvalid(
                    f"line {n}: only a top-level `stages:` key is allowed")
            if stages or cur:
                raise DeclarationInvalid(f"line {n}: `stages:` declared twice")
            continue
        if line.startswith("- "):
            if cur:
                stages.append(cur)
            key, _, value = line[2:].partition(":")
            if key.strip() != "name" or not value.strip():
                raise DeclarationInvalid(
                    f"line {n}: a stage must start with `- name: <name>`")
            if value.strip() in (s["name"] for s in stages):
                raise DeclarationInvalid(
                    f"line {n}: duplicate stage name `{value.strip()}`")
            cur = {"name": value.strip()}
            continue
        if cur is None:
            raise DeclarationInvalid(
                f"line {n}: expected `stages:` then `- name:` items")
        key, sep, value = line.partition(":")
        key = key.strip()
        if not sep or key not in MARKER_KEYS:
            raise DeclarationInvalid(
                f"line {n}: unknown key `{key}` (allowed: {', '.join(MARKER_KEYS)})")
        if key in cur:
            raise DeclarationInvalid(f"line {n}: `{key}` given twice in `{cur['name']}`")
        cur[key] = _list(value.strip(), n)
        for m in cur[key]:
            if key == "paths":
                other = seen_paths.get(m)
                if other and other != cur["name"]:
                    raise DeclarationInvalid(
                        f"line {n}: path `{m}` declared in both `{other}` and `{cur['name']}`")
                seen_paths[m] = cur["name"]
            else:
                for prior, stage in seen_names:
                    if stage != cur["name"] and (match_name(m, prior) or match_name(prior, m)):
                        raise DeclarationInvalid(
                            f"line {n}: `{m}` in `{cur['name']}` collides with"
                            f" `{prior}` in `{stage}`")
                seen_names.append((m, cur["name"]))
    if cur:
        stages.append(cur)
    if not stages:
        raise DeclarationInvalid("line 1: no `stages:` list declared")
    for s in stages:
        for k in MARKER_KEYS:
            s.setdefault(k, [])
    return stages


def parse_declaration(text):
    """-> (state, stages, error). Absent = no `---` at line 1 (a fence
    elsewhere is prose). Invalid = fence present but body fails the subset;
    stages is then [] — no partial salvage."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return "absent", [], None
    try:
        close = next(i for i, l in enumerate(lines[1:], 1) if l.strip() == "---")
    except StopIteration:
        return "invalid", [], "line 1: unclosed frontmatter fence"
    try:
        return "valid", _parse(list(enumerate(lines[1:close], 2))), None
    except DeclarationInvalid as e:
        return "invalid", [], str(e)


def house_master(claude_md):
    """-> (path, None), or (None, reason) naming claude_md. The pointer is
    the first backticked token ending `my-process.md` under `## Process`,
    `~` expanded; a relative one is read from claude_md's folder."""
    try:
        text = Path(claude_md).read_text()
    except OSError as e:
        return None, f"cannot read {claude_md}: {e.strerror}"
    section = re.search(r"^## Process[ \t]*$(.*?)(?=^#{1,2} |\Z)", text, re.M | re.S)
    if not section:
        return None, f"no `## Process` heading in {claude_md}"
    m = re.search(r"`([^`\n]*my-process\.md)`", section.group(1))
    if not m:
        return None, f"no `my-process.md` pointer under `## Process` in {claude_md}"
    return Path(claude_md).parent / Path(m.group(1)).expanduser(), None


def resolve_declaration(root, claude_md=None):
    """-> (state, stages, error, source), ADR-0032. One winner: a root
    local-process.md (trimmed `none` = absent, a fence at line 1, anything
    else invalid), else the house master — unresolvable is invalid with its
    path and reason, never absent. Nothing hides."""
    try:
        text = (Path(root) / LOCAL).read_text()
    except FileNotFoundError:
        text = None
    except OSError as e:
        return "invalid", [], f"line 0: cannot read {LOCAL}: {e.strerror}", LOCAL
    if text is not None:
        if text.strip() == "none":
            return "absent", [], None, LOCAL
        state, stages, error = parse_declaration(text)
        if state == "absent":  # no fence at line 1, an empty file included
            return "invalid", [], "line 1: expected `none` or a frontmatter fence", LOCAL
        return state, stages, error, LOCAL
    path, reason = house_master(claude_md or USER_CLAUDE_MD)
    if reason:
        return "invalid", [], f"house master: {reason}", "house master"
    source = f"house master {path}"
    try:
        text = path.read_text()
    except OSError as e:
        return "invalid", [], f"cannot read {source}: {e.strerror}", source
    state, stages, error = parse_declaration(text)
    if state != "valid":
        return "invalid", [], f"{source}: {error or 'no frontmatter fence at line 1'}", source
    return state, stages, None, source


def stage_for(stages, kind, name):
    """Stage name owning this event, or None (off-script). Grain names carry
    their leading slash verbatim (#62) — stripped here. Nested path
    subtrees: longest matching prefix wins (ADR-0011 amendment)."""
    if kind == "write":
        best = max(((len(m), s["name"]) for s in stages for m in s["paths"]
                    if match_path(m, name)), default=None)
        return best[1] if best else None
    stored = name.lstrip("/") if kind == "command" else name
    for s in stages:
        if any(match_name(m, stored) for k in NAME_KEYS for m in s[k]):
            return s["name"]
    return None


# A worktree session (cwd <root>/.claude/worktrees/<name>) is the parent
# project's work. Its transcript dirname, and so its stored project, is
# "<project>--claude-worktrees-<name>"; the stored name stays as synced
# (ADR-0018 would re-key it back), so the fold is here, at read time.
IN_PROJECT = "(s.project = ? OR s.project GLOB ?)"
WORKTREE_SEP = "--claude-worktrees-"


def parent_project(name):
    """A worktree's stored name -> its project; any other name unchanged.
    A name outside the workspace (leading '-', e.g. a scratchpad under a
    worktree) is not a worktree of a project and is left alone. serve.py
    registers this as SQL `project_of` for the what- and where-views."""
    head, sep, _ = (name or "").partition(WORKTREE_SEP)
    return head if sep and head and not head.startswith("-") else name
WORKTREE_DIR = re.compile(r"^\.claude/worktrees/[^/]+/")


def project_args(project):
    """Bind values for one IN_PROJECT."""
    return project, project + WORKTREE_SEP + "*"


def _events(conn, project, roots):
    """The raw trail: grains, skill calls and first-touch writes under any
    of the project's roots — current first, then former names' (ADR-0018:
    a re-keyed session's paths still say the old name) — date-ordered.
    ponytail: project scoping is a path-prefix match on projects_dir/<name>,
    the same ceiling adr_count carries — a project whose name is a mangled
    transcript dirname outside the workspace contributes no writes."""
    prefixes = [str(r) + "/" for r in roots]
    marks = ", ".join("?" * len(FILE_TOOLS))
    under = " OR ".join("substr(t.file_path, 1, ?) = ?" for _ in prefixes)

    def rel(path):  # a worktree's file reads as the parent's same file
        return WORKTREE_DIR.sub("", next(path[len(p):] for p in prefixes
                                         if path.startswith(p)), count=1)
    # writes: one event per (session, file) — the first touch; a file edited
    # forty times in a session is one step on the trail, not forty
    # ponytail: grouped on the absolute path, so a file touched under both
    # the old and new root inside one session (a rename mid-session) is two
    # steps; dedupe on the relative name if that ever shows
    rows = [{"at": at, "session_id": sid, "kind": kind,
             "name": rel(name) if kind == "write" else name}
            for kind, sid, at, name in conn.execute(f"""
        SELECT 'command', g.session_id, g.at, g.command FROM command_grains g
          JOIN sessions s ON s.id = g.session_id WHERE {IN_PROJECT}
        UNION ALL
        SELECT 'skill', t.session_id, t.at, t.consumer FROM tool_events t
          JOIN sessions s ON s.id = t.session_id
          WHERE {IN_PROJECT} AND t.consumer_type = '{SKILL}'
        UNION ALL
        SELECT 'write', t.session_id, MIN(t.at), t.file_path FROM tool_events t
          JOIN sessions s ON s.id = t.session_id
          WHERE {IN_PROJECT} AND t.name IN ({marks}) AND ({under})
          GROUP BY t.session_id, t.file_path""",
                (*project_args(project) * 3, *sorted(FILE_TOOLS),
                 *(x for p in prefixes for x in (len(p), p))))]
    rows.sort(key=lambda r: (r["at"] or "", r["kind"], r["name"]))
    return rows


def _agg(rows, key):
    out = {}
    for r in rows:
        a = out.setdefault(key(r), {"count": 0, "first_seen": r["at"], "last_seen": r["at"]})
        a["count"] += 1
        a["last_seen"] = r["at"]
    return out


def lane(e):
    """The run label an event bands under: its stage, else OFF_SCRIPT (#17)."""
    return e["stage"] or OFF_SCRIPT


def used_names(events):
    """Distinct command/skill names in first-seen order, slash stripped."""
    return list(dict.fromkeys(e["name"].lstrip("/") for e in events if e["kind"] != "write"))


def session_steps(events):
    """Command/skill names in trail order, slash stripped: back-to-back
    repeats are one step, a later return is another (#194). Unclaimed session
    boundaries are no step."""
    names = [e["name"].lstrip("/") for e in events
             if e["kind"] != "write" and (e["stage"] or not is_boundary(e))]
    return [n for n, _ in groupby(names)]


def run_ledger(trail, sessions, detail=False):
    """Phase runs over the bucketed trail (ticket #64, CONTEXT "Phase run"):
    consecutive same-stage events form a run — off-script events under
    their own label (#17) — and a band shorter than MIN_RUN folds into the
    preceding run (the first band always opens one). A
    session straddling runs is titled only in the run holding most of its
    events (ties to the newest). Dates are day-granular; a run's titles
    are its majority sessions' audit titles, in order of first appearance.
    detail=True returns (ledger, run_detail) — see the module docstring."""
    bands, cur = [], None
    for e in trail:
        # no timestamp, no date — a run's start/end is a day, and an undated
        # event cannot supply one; a session boundary opens a session, it is
        # no step. Both stay in the trail and the aggregates; only the band
        # skips them. Unclaimed events band under OFF_SCRIPT (#17).
        if not e["at"] or (not e["stage"] and is_boundary(e)):
            continue
        stage = lane(e)
        if cur and cur[0] == stage:
            cur[1].append(e)
        else:
            cur = (stage, [e]); bands.append(cur)
    runs = []
    for stage, es in bands:
        if runs and (len(es) < MIN_RUN or runs[-1]["stage"] == stage):
            runs[-1]["events"].extend(es)
        else:
            runs.append({"stage": stage, "events": list(es)})
    majority = {}  # session -> (count, run index); >= so a later run wins ties
    for i, r in enumerate(runs):
        per = {}
        for e in r["events"]:
            per[e["session_id"]] = per.get(e["session_id"], 0) + 1
        for sid, n in per.items():
            if n >= majority.get(sid, (0, -1))[0]:
                majority[sid] = (n, i)
    out = []
    for i, r in enumerate(runs):
        sids = list(dict.fromkeys(e["session_id"] for e in r["events"]))
        titles = [sessions[sid]["title"] for sid in sids
                  if majority[sid][1] == i and sid in sessions and sessions[sid]["title"]]
        out.append({"stage": r["stage"], "start": local_day(r["events"][0]["at"]),
                    "end": local_day(r["events"][-1]["at"]), "titles": titles})
    if not detail:
        return out
    extra = []  # sessions counted where titled (majority), events in full
    for i, r in enumerate(runs):
        extra.append({
            "sessions": sum(v[1] == i for v in majority.values()),
            "events": len(r["events"]),
            "names": used_names(r["events"]),
            "minor": dict(Counter(lane(e) for e in r["events"] if lane(e) != r["stage"]))})
    return out, extra


def ledger(d):
    """The narrative's input (ADR-0012, ADR-0035 §3, ADR-0040): the run ledger,
    the project's ADR headers and the title changes derived from the runs — the exact object sent and hashed into
    `status_narrative.ledger_hash`, so an edited ADR status line makes the
    stored card stale just as a new run does (#96)."""
    return {"project": d["project"], "as_of": d["runs"][-1]["end"],
            "stages": [s["name"] for s in d["declaration"]["stages"]],
            "runs": d["runs"], "adrs": d["adrs"], "changes": title_changes(d["runs"])}


def ledger_hash(d):
    """Over the ledger's content, never the project's name: a rename re-keys
    the stored row (ADR-0018) and the narrative must survive it without a
    model call, so the name — part of the prompt, not of the runs — stays
    out of the staleness key."""
    content = {k: v for k, v in ledger(d).items() if k != "project"}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def narrative(conn, project, d):
    """The status-narrative read (ticket #81), beside ledger_hash so the
    writer gate (analyze.refresh_narratives) and this reader share the same
    regeneration key triple: stale when (ledger_hash, prompt_version, model)
    no longer matches what the next run would write (ADR-0012 amendment).
    None when nothing is stored; never stale without runs to compare to."""
    row = conn.execute(
        "SELECT narrative, ledger_hash, generated_at, model, prompt_version"
        " FROM status_narrative WHERE project = ?", (project,)).fetchone()
    if row is None:
        return None
    facts, h, at, model, pv = row
    stale = bool(d["runs"]) and (h, pv, model) != (
        ledger_hash(d), STATUS_VERSION, MODEL)
    return {"facts": json.loads(facts), "written_day": local_day(at),
            "model": model, "prompt_version": pv, "stale": stale}


ADR_FILE = re.compile(r"^(\d{4})-.*\.md$")
ADR_LINKS = ("Supersedes", "Amends", "Touches")


def _plain(s):
    """Markdown link → its text, emphasis dropped: the header as read."""
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s).replace("*", "").strip()


def adr_header(name, text, added=None):
    """One ADR's header (ADR-0035 §3): number from the filename, title from
    the first `# ` line, date and status from the `**Date:** · **Status:**`
    line or a `status:` frontmatter key, touches as the verbatim
    Supersedes/Amends/Touches fields. `added` is the date of the commit that
    added the file, used when the header carries none."""
    lines = text.splitlines()
    title = next((l[2:] for l in lines if l.startswith("# ")), "")
    fields = {}
    for l in lines:
        if "**Date:**" in l or "**Status:**" in l:
            for part in l.split(" · "):
                m = re.match(r"\*\*(\w+):\*\*\s*(.*)", part.strip())
                if m:
                    fields[m[1]] = _plain(m[2])
            break
    if not fields.get("Status") and lines[:1] == ["---"]:
        m = re.search(r"^status:\s*(.+)$", text.split("\n---", 1)[0], re.M)
        fields["Status"] = m[1].strip() if m else ""
    return {"number": f"ADR-{ADR_FILE.match(name)[1]}",
            "date": fields.get("Date") or added,
            "title": _plain(re.sub(r"^ADR-\d+:\s*", "", title)),
            "status": fields.get("Status", ""),
            "touches": " · ".join(f"{k}: {fields[k]}" for k in ADR_LINKS if k in fields)}


def adr_headers(root):
    """The project's ADR headers, by number, from <root>/docs/adr only (the
    repo convention; #95 keeps thisisme's build/docs/adr out). [] when absent."""
    d = Path(root) / "docs" / "adr"
    if not d.is_dir():
        return []
    # One log for the folder (#175: a log per file walked the history each
    # time, 18 s on 47 ADRs). Newest first, so a file's oldest add wins.
    added, date = {}, None
    for line in (_git(d, "log", "--diff-filter=A", "--name-only", "--relative",
                      "--format=%x00%ad", "--date=short", "--", ".") or "").splitlines():
        if line.startswith("\0"):
            date = line[1:]
        elif line:
            added[Path(line).name] = date
    return [adr_header(f.name, f.read_text(), added.get(f.name))
            for f in sorted(d.glob("*.md")) if ADR_FILE.match(f.name)]


def how_data(conn, project, projects_dir=DEFAULT_PROJECTS_DIR, claude_md=None):
    """The how-view blob for one project — see the module docstring for
    the shape. Declaration state drives the checker: without a valid
    declaration every event is unbucketed and summary/off_script are empty
    (the raw ungrouped trail, ADR-0010's degradation)."""
    root = Path(projects_dir) / project
    # the live folder's (ADR-0018); claude_md None = USER_CLAUDE_MD
    state, stages, error, source = resolve_declaration(root, claude_md)
    former = former_names(conn, project)
    trail = _events(conn, project, [root, *(Path(projects_dir) / n for n in former)])
    for e in trail:
        e["stage"] = stage_for(stages, e["kind"], e["name"]) if stages else None
    by_stage = _agg([e for e in trail if e["stage"]], lambda e: e["stage"])
    loose = [e for e in trail if not e["stage"]]
    off = _agg([e for e in loose if not is_boundary(e)], lambda e: (e["kind"], e["name"]))
    bounds = Counter(e["name"] for e in loose if is_boundary(e))
    sessions = {}
    for sid, date, md in conn.execute(
            f"SELECT s.id, {session_day('s')}, a.markdown FROM sessions s"
            " LEFT JOIN audit a ON a.session_id = s.id AND a.skip = 0"
            f" WHERE {IN_PROJECT}", project_args(project)):
        sessions[sid] = {"date": date, "title": audit_title(md)}
    per = {}  # session -> its events, in trail order
    for e in trail:
        per.setdefault(e["session_id"], []).append(e)
    # newest first: by day, then by the session's first trail event
    drill = [({(e["kind"], e["name"]) for e in es},
              {"id": sid, "day": sessions[sid]["date"], "title": sessions[sid]["title"],
               "steps": session_steps(es)})
             for sid, es in sorted(per.items(), reverse=True, key=lambda kv: (
                 sessions[kv[0]]["date"] or "", kv[1][0]["at"] or ""))]
    runs, detail = (run_ledger(trail, sessions, detail=True)
                    if state == "valid" else ([], []))
    return {
        "project": project,
        "former": former,
        "declaration": {"state": state, "error": error, "stages": stages,
                        "source": source},
        "trail": trail,
        "summary": [{"name": s["name"], **by_stage.get(
            s["name"], {"count": 0, "first_seen": None, "last_seen": None})}
            for s in stages],
        "off_script": [{"kind": k, "name": n, **a,
                        "sessions": [s for items, s in drill if (k, n) in items]}
                       for (k, n), a in off.items()]
                      if stages else [],
        "boundaries": dict(bounds) if stages else {},
        "sessions": sessions,
        "runs": runs,
        "run_detail": detail,
        # the narrative's second input (#96); only a declaring project has one
        "adrs": adr_headers(root) if state == "valid" else [],
    }


if __name__ == "__main__":  # real-data smoke: python3 how.py [project]
    import json
    import sys

    from urllib.parse import quote

    from analyze import DEFAULT_DB
    conn = sqlite3.connect(f"file:{quote(str(DEFAULT_DB))}?mode=ro", uri=True, timeout=30)
    d = how_data(conn, sys.argv[1] if len(sys.argv) > 1 else "hindsight")
    print(json.dumps({k: v for k, v in d.items() if k not in ("trail", "sessions")}, indent=1))
    print(len(d["trail"]), "trail events")
