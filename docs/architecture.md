# Architecture — C4

Local observability over Claude Code history for one operator. Three levels: who and what
it talks to, the runnable pieces and the store between them, and the Python modules behind
the hooks, the analysis run and the server.

**Basis:** the code in `cli/` at schema version 12 (`PRAGMA user_version`, `schema.init_db`),
plugin version 2.1.0, module docstrings, and ADR-0001 → 0041. Where this document and the code
disagree, the code is right; re-derive when a module is added, split, or gains a cross-directory
import. Vocabulary is in [CONTEXT.md](../CONTEXT.md); each decision cited below is in [adr/](adr/).

**Key assumptions the whole design rests on:** one operator, one macOS machine, one Unix user
(launchd domain `gui/<uid>`, `home.py:15-16`); transcripts under `~/.claude/projects/**/*.jsonl`
are append-only, and the raw store copies them as they grow; the model is reachable only as the
`claude` CLI on `PATH`; Hindsight opens no outbound connection of its own — the only data that
leaves the machine is the extract it hands `claude -p`, which goes to the model provider under
the operator's own subscription.

## L1 — System context

<details>
<summary>Mermaid source (text form, for agents and diffs)</summary>

```mermaid
C4Context
  title Hindsight — system context
  UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")

  Person(op, "Operator", "Solo, skill-heavy Claude Code user. Installs with /hindsight:ops, opens the views, reads the trail and the SessionStart health line.")

  System(hs, "Hindsight", "Where tokens went, what was done, how the process ran. Runs on the operator's machine; only model-call extracts leave it, via claude -p.")

  System_Ext(cc, "Claude Code", "Writes session transcripts (JSONL) under ~/.claude/projects, emits OTEL logs + metrics when configured, loads hindsight as a plugin and fires its capture and health hooks.")
  System_Ext(cli, "claude -p", "Headless model call to the model provider. Carries the what-pass and the status narrative; hindsight's own sessions are excluded from analysis by prompt signature (ADR-0003).")
  System_Ext(launchd, "launchd", "Keeps the ingest listener up (com.hindsight.ingest); nightly analysis run (com.hindsight.nightly); starts the views server at login (com.hindsight.views).")
  System_Ext(git, "git", "Commits touching a project's .claude/ become change events; ADR added-dates for the how view.")

  Rel(op, hs, "/hindsight:ops; python3 cli/analyze.py; browser on :8321", "skill, CLI, HTTP")
  Rel(cc, hs, "OTLP/HTTP JSON logs + metrics", "127.0.0.1:4318")
  Rel(cc, hs, "hook payload: SessionStart, Stop, SubagentStop", "stdin")
  Rel(hs, cc, "copies transcripts verbatim; reads settings, skills, MCP config", "filesystem, read-only")
  Rel(hs, op, "health problems as a systemMessage", "SessionStart hook stdout")
  Rel(hs, cli, "frozen prompt over the indexed extract", "subprocess")
  Rel(launchd, hs, "starts listener, views server; nightly run", "plist")
  Rel(hs, git, "git -C <repo> log / show", "subprocess")
```

</details>

- **Two resident processes, one of them a writer.** ADR-0001 (as amended): the ingest listener is the one sanctioned background writer, and the read-only views server starts at login (#190). The hooks are per-event processes, and the nightly is a scheduled invocation of the on-demand run.
- **The model is a subprocess, not a service.** No API key, no SDK — `claude -p` on PATH, serial, one call at a time, with no tools, no MCP, hooks disabled and an empty cwd (`analyze.py:1625-1656`). Missing CLI or a usage limit pauses the run rather than crashing it.
- **Nothing is written back to Claude Code.** Transcripts and config are read; the hooks' only output is the health check's `systemMessage` line, shown to the operator, never to the model.
- **Three views, not four.** The so-what view (ADR-0021 → 0025) was designed and then dropped after its dry run (ADR-0026). Nothing of it exists in `cli/` or `eval/`. CONTEXT.md keeps its terms as history only.

## L2 — Containers

![Hindsight on one machine: Claude Code feeds the capture hook, health check and OTel listener; the nightly analysis run reads the raw store, sends extracts to the model provider through claude -p (the only path off the machine) and writes facts to hindsight.db; the views server reads it read-only on loopback](diagrams/architecture.svg)

The picture is an [Archify](https://github.com/tt-a1i/archify) export (SVG · Auto, follows light/dark) of [diagrams/architecture.archify.json](diagrams/architecture.archify.json), checked against the code with source evidence pinned to a commit (`meta.repository.revision`). The nightly sweep, backstop, sunk-cost scans, logs and the `current` symlink are on its side cards, not drawn. Re-derive it when a container is added or removed: `archify finalize architecture docs/diagrams/architecture.archify.json <out.html> --repo-root . --quality showcase`, then Export → SVG · Auto. The interactive HTML is not committed. The Mermaid below is the same view in text form.

<details>
<summary>Mermaid source (text form, for agents and diffs)</summary>

```mermaid
C4Container
  title Hindsight — containers
  UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")

  Person(op, "Operator", "")
  System_Ext(cc, "Claude Code", "transcripts · OTEL · hooks")
  System_Ext(cli, "claude -p", "model")

  Container_Boundary(hs, "Hindsight (this machine)") {
    Container(listener, "Ingest listener", "Python stdlib http.server · launchd · :4318", "POST /v1/logs and /v1/metrics → otel_events, otel_metrics, plus its listener health row. JSON only, 8 MiB cap, chunked and gzip bodies handled, per-row count-and-skip, 200 once read, 503 when the store fails so the exporter resends. GET /health is a liveness probe.")
    Container(capture, "Capture hook", "Python · plugin hook, async · SessionStart, Stop, SubagentStop", "Stop: appends every complete transcript line past the high-water to raw_records, verbatim and zlib-compressed, after verifying the last line's sha256; a mismatch is a condition-6 breakage. SubagentStop: agent transcript and parent. SessionStart: cwd inode as folder identity. Never parses JSON; never raises (ADR-0033).")
    Container(health, "Health check", "Python · plugin hook, sync, 5 s timeout · SessionStart", "Silent when healthy; otherwise one systemMessage: not installed, a source failing since, or capture behind OTel. Re-points <home>/current to the running plugin root and kickstarts the listener. Reads the store mode=ro (ADR-0036 §6).")
    Container(analyze, "Analysis run", "Python CLI · on demand or nightly · flock single-flight", "Ordered jobs, each failing alone (ADR-0038): sweep → bookkeeping → derivation → drift guard + cross-check → what-pass → status narrative → backstop → sunk-cost → compaction → analysis health row.")
    Container(backfill, "Backfill importer", "Python CLI · one-off", "Assembles cached v1 model outputs from local-data/backfill into the store under their original prompt version. Import, not re-extraction.")
    Container(prompts, "Prompts", "text · cli/prompts", "Live: what-v3, merge-v1, status-v2. Frozen and versioned; the version is stored on every audit and narrative row.")
    Container(evalgate, "Eval floors", "Python · eval/score.py", "contract_v2, parse, ledger_prompt, title_changes, BOUNDS / BOUNDS_V2 — the eval's floors are the write-time gate; the analysis run, serve and how all import them.")
    ContainerDb(db, "Store", "SQLite · ~/.hindsight/hindsight.db (Hindsight home) · WAL · user_version 13", "Raw store: raw_records, transcripts. Derived: records_index, usage, tool_events, command_grains, field_histogram, deriver_state, otel_histogram. Analysis: sessions, audit, status_narrative, excluded_sessions, project_presence, sunk_cost. Backstop: blobs, backstop_state, change_events. Ops: health, breakage. Legacy: subagent_transcripts. OTel: otel_events, otel_metrics (listener.py).")
    Container(serve, "Serve", "Python stdlib http.server · :8321", "Read-only (mode=ro URI). GET /what /where /how serve the committed bundle's index.html with tokens.css inlined per request; /app/* serves its files; GET /api/shell /api/what /api/where /api/how?p= re-query the DB on every request and answer JSON. Derives each error's error line server-side. Never invokes the model; the how view runs git log per ADR file.")
    Container(ops, "Ops command", "Python stdlib · /hindsight:ops, user-invoked only", "install [--from] / uninstall write and remove the three launchd plists, run through <home>/current; start / stop the ingest job; serve / open start serve.py detached. Never edits settings.json, never deletes the database (ADR-0036).")
    Container(views, "Views", "React · Tailwind · shadcn/ui single-page bundle, built by Vite from ui/ and committed to cli/app/ (ADR-0044, ADR-0047)", "Slate / cobalt direction (ADR-0046), lucide icons, faces bundled. Fetches only its own /api/* JSON. what (ledger, /what#<sid> session anchor) · where (league with errors behind each count) · how (phase runs incl. off-script, status card, off-script items opening to their sessions). Shared shell: project chips, window presets, a day-set selection, kept client-side; the header visual is per view (ADR-0028). Two token sets, dark and light (ADR-0017).")
  }

  Rel(cc, listener, "OTLP/HTTP JSON", ":4318")
  Rel(cc, capture, "hook payload on stdin; reads the named transcript", "")
  Rel(cc, health, "SessionStart payload on stdin", "")
  Rel(capture, db, "INSERT raw_records, transcripts, breakage, health", "sqlite3")
  Rel(health, db, "SELECT health, otel_events, raw_records", "sqlite3 mode=ro")
  Rel(health, listener, "kickstart -k after re-pointing current", "launchctl")
  Rel(health, op, "systemMessage, or silence", "stdout")
  Rel(listener, db, "INSERT otel_events, otel_metrics, health", "sqlite3")
  Rel(cc, analyze, "~/.claude/projects/**/*.jsonl (sweep), ~/.claude config", "read")
  Rel(analyze, cli, "prompt + extract on stdin", "subprocess")
  Rel(analyze, prompts, "reads frozen prompt text", "")
  Rel(analyze, evalgate, "parse / contract_v2 gate output before write", "import")
  Rel(analyze, db, "every table except the two otel_* ones; owns schema and migrations", "sqlite3")
  Rel(backfill, db, "audit rows, sessions as done or pending", "sqlite3")
  Rel(serve, db, "SELECT only", "sqlite3 mode=ro")
  Rel(serve, evalgate, "BOUNDS / BOUNDS_V2, title_changes (via how)", "import")
  Rel(serve, views, "serves the bundle; answers its /api/* JSON per request", "")
  Rel(op, views, "browser", "HTTP :8321")
  Rel(op, ops, "/hindsight:ops install, uninstall, start, stop, serve, open", "skill")
  Rel(ops, listener, "plist, bootstrap / bootout", "launchctl")
  Rel(ops, serve, "starts detached; GET / to check", "Popen · HTTP")
  Rel(op, analyze, "runs", "CLI")
```

</details>

- **Write and read never share a process.** Capture, ingest and analysis write; serve and the health check open the DB read-only and serve has no run button (ADR-0008). Refresh is a browser reload.
- **Three ingest paths, one store.** Transcript lines arrive through the capture hook on Stop, with the run's sweep as the catch-up for a missed firing (`analyze.py:759-782`); OTEL arrives live through the listener; derivation then parses the raw store, never the files (ADR-0031). The where view joins OTEL and derived rows.
- **Single-flight analysis.** `run_analysis` takes a non-blocking `flock` on `analysis.lock` beside the DB; a second run (manual during the nightly) prints one line and exits (`analyze.py:2000-2010`). Each job's failure rolls back, is logged, and lands in the `analysis` health row (`analyze.py:2019-2025`, `2103-2104`), which the health check reports at the next SessionStart.
- **`eval/` is a runtime dependency, not just a test suite.** `analyze.py` puts `eval/` on `sys.path` and imports `score`; `serve.py:75` and `how.py:53` import from it on the back of that path insert. The capture hook opens the store through `schema.init_db`, never through `analyze`, so it never loads `eval/score.py` (#114). These are the only cross-directory imports.
- **The design contract is inlined, not linked.** `design/tokens.css` is read by serve per request and inlined into the bundle's `index.html` (`serve.app_file`), so a token edit shows on next reload with no rebuild; the bundle compiles in token names only (ADR-0047 §4).
- **Schema and migrations live in one place.** `SCHEMA` plus the `user_version`-gated steps in `init_db`, in `cli/schema.py` (#114; `analyze` re-exports it). v10 adds the raw store, registry, records index, deriver state, health and OTel histogram tables, then switches to incremental auto-vacuum with a full `VACUUM` (`_migrate_v10`); v11 drops `audit.date`; v12 drops `scan_runs`; v13 redacts the stored backstop blobs and runs a full `VACUUM`, moving the version only once the `VACUUM` succeeds (`_migrate_v13`). The listener creates only its two `otel_*` tables (`listener.py:34-61`). Because the capture hook opens the store through `init_db`, a hook firing can be the process that migrates it.

## L3 — Components: the `cli/` Python modules

<details>
<summary>Mermaid source (text form, for agents and diffs)</summary>

```mermaid
C4Component
  title Hindsight — cli/ modules (import edges)
  UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")

  Container_Boundary(run, "Analysis run") {
    Component(analyze, "analyze.py", "entrypoint · 66 functions", "Sweep, bookkeeping (identity, presence, rename canonicalisation — ADR-0018), the four versioned derivers' driver, drift guard (ADR-0037), OTel cross-check, what-pass, status narrative, backstop, compaction (ADR-0034), `attribute` and `acknowledge-breakage` subcommands. Owns day_sql() and local_day() (ADR-0014).")
    Component(extract, "extract.py", "indexed extractor", "Keeps user and assistant text plus one-line Edit/Write target markers, drops tool results, numbers every piece [n] ROLE, 1,500 chars a piece, writes a piece→uuid sidecar map. 180K chunk cap (ADR-0002). Run as a subprocess over the raw records on stdin.")
    Component(substrate, "substrate.py", "leaf · transcript grammar", "Parses a session's raw records and its subagents' (ADR-0019) → tool_events (paired, deduped, consumer-classified, error_text on failed calls — ADR-0027), usage, command_grains, field_histogram; mechanical adr_count, live-session window.")
    Component(sunk, "sunk_cost.py", "leaf · stdlib only", "What a session pays before the first prompt: CLAUDE.md chain with @-imports expanded, skill and command descriptions, MCP config, per project, plugins as a grouping level.")
    Component(schema, "schema.py", "leaf · the store's schema", "SCHEMA, init_db and every user_version migration, store_blob. Imports only home and redact, so opening the store never loads eval/ (#114).")
    Component(backfill, "import_backfill.py", "one-off importer", "Re-derives each cached session's status from the files alone; idempotent.")
  }

  Container_Boundary(srv, "Serve") {
    Component(serve, "serve.py", "http.server · read-only", "Routes / → what; /what /where /how serve the bundle's index.html, /app/* its files, /api/* its JSON; its stdlib request log is the view-use record (serve.log). Shell data, day buckets, tokens.css inlining, breakage rows, error_line() (ADR-0027 §3).")
    Component(how, "how.py", "how-view data pipeline", "Declaration resolution (local-process.md over the house master — ADR-0032; strict YAML subset — ADR-0011), mechanical trail merge (ADR-0010), run ledger with off-script runs, ADR headers (ADR-0035), status narrative inputs.")
  }

  Container_Boundary(ing, "Hooks and ingest") {
    Component(capture, "capture.py", "per-event process · async hook", "Raw capture, folder identity, write_health(). Imports home at load; schema.init_db only once the payload is accepted.")
    Component(health, "health.py", "per-event process · sync hook", "launchctl print for the ingest and nightly jobs, re-point current, read-only health queries, one systemMessage line.")
    Component(listener, "listener.py", "http.server · launchd", "OTLP JSON in, rows out. Imports capture.write_health and home.")
  }

  Container_Boundary(ctl, "Install and control") {
    Component(ops, "hindsight.py", "/hindsight:ops", "install [--from] / uninstall / start / stop / serve / open: writes the three plists against <home>/current, launchctl, serve.py detached.")
    Component(home, "home.py", "leaf · Hindsight home", "home() — ~/.hindsight or HINDSIGHT_HOME; launchd labels and domain; log_to() points a job's stdout/stderr at <home>/logs/<name>.")
  }

  Component_Ext(score, "eval/score.py", "eval floors", "contract_v2, parse, ledger_prompt, title_changes, BOUNDS, BOUNDS_V2")
  ComponentDb(db, "hindsight.db", "SQLite", "")

  Rel(analyze, extract, "subprocess.run(extract.py); import extract", "")
  Rel(analyze, substrate, "from substrate import …", "")
  Rel(analyze, sunk, "from sunk_cost import …", "")
  Rel(analyze, capture, "capture, transcript_key, write_health", "sweep + health row")
  Rel(analyze, score, "contract_v2, ledger_prompt, parse", "")
  Rel(analyze, how, "import how (late, in refresh_narratives)", "")
  Rel(substrate, extract, "FILE_TOOLS", "the only substrate import")
  Rel(backfill, analyze, "import analyze", "")
  Rel(how, analyze, "from analyze import …", "")
  Rel(how, extract, "FILE_TOOLS", "")
  Rel(how, substrate, "former_names", "")
  Rel(how, score, "title_changes", "")
  Rel(serve, how, "import how", "how_data()")
  Rel(serve, analyze, "day_sql, local_day, session_day, paths", "")
  Rel(serve, score, "BOUNDS, BOUNDS_V2", "")
  Rel(capture, schema, "init_db (deferred)", "")
  Rel(analyze, schema, "SCHEMA, init_db, store_blob (re-exported)", "")
  Rel(capture, home, "home", "")
  Rel(health, home, "home, labels, domain", "")
  Rel(listener, capture, "write_health", "")
  Rel(listener, home, "home, log_to", "")
  Rel(analyze, home, "home, log_to", "")
  Rel(ops, home, "home, labels, domain", "")
  Rel(ops, serve, "subprocess (detached)", "")
  Rel(capture, db, "write", "")
  Rel(analyze, db, "write", "")
  Rel(listener, db, "write", "")
  Rel(serve, db, "read", "mode=ro")
  Rel(health, db, "read", "mode=ro")
```

</details>

- **Import direction is enforced by design, not tooling.** `substrate.py`, `sunk_cost.py`, `schema.py` and `home.py` are leaves: others import them, never the reverse. Substrate's one `cli/` import is `FILE_TOOLS` from extract. `analyze` ↔ `how` is a cycle broken by a late import in `analyze`. Capture's import of `schema` is late too, but only to keep its early exits cheap: there is no cycle.
- **The hooks stay cheap until they know the payload is theirs.** `capture.py` exits on a bad event name or a path not ending `.jsonl` before importing `analyze` (`capture.py:197-200`); `health.py` imports only `home` and the stdlib, and quotes its `mode=ro` URI by hand to avoid `urllib.request`'s import cost (`health.py:26`).
- **`analyze.py` is the god module.** 66 functions, 2,199 lines: the sweep, the derivers' driver, the drift guard and cross-check, the model call, the narrative, the backstop, compaction and two subcommands. Serve and how both reach into it for day bucketing and paths, The schema has been split out (`schema.py`, #114). The day helpers remain the obvious seam if a further split is ever wanted.
- **Prompts and the bundle are data.** `cli/prompts/*.txt` and the committed bundle `cli/app/` are read at run time; no module owns them beyond the path constant. The bundle is rebuilt from `ui/` with Node at development time only; serving it needs none (ADR-0044 §2–3).
- **The error line is a view concern.** `serve.error_line` (`serve.py:539-552`) derives the grouping key from stored `error_text` at render; the browser (`ui/src/lib/where.ts`) only groups and renders. Tuning the rules never costs a rescan (ADR-0027 §3).
- **Project names come from the transcript directory.** `project_name` strips the dash-encoded form of the workspace folder (`DEFAULT_PROJECTS_DIR`, default `~/Documents/Claude`) from the directory name; a directory outside it keeps its full encoded name (`analyze.py:716-719`). `sync_sessions` calls it without `--projects-dir` (`analyze.py:809`), so that flag does not move the prefix.

## Stack

| Layer | Choice | Where |
| --- | --- | --- |
| Language | Python 3 stdlib only — no pip dependencies (ADR-0003) | `cli/*.py`, `eval/*.py` |
| Store | SQLite, one file `hindsight.db` in Hindsight home (`~/.hindsight/` or `$HINDSIGHT_HOME`, `cli/home.py`), WAL, incremental auto-vacuum; schema and migrations owned by `schema.py`, gated by `PRAGMA user_version` (currently 12) | `cli/schema.py` |
| HTTP | `http.server.ThreadingHTTPServer`, twice: ingest `:4318` and serve `:8321`, both bound to `127.0.0.1` | `cli/listener.py:241`, `cli/serve.py:886` |
| Model | `claude -p --model claude-haiku-4-5-20251001 --tools "" --strict-mcp-config` with hooks disabled, as a subprocess from an empty cwd, prompt on stdin, 300 s timeout | `cli/analyze.py:205,225,1625-1656` |
| Hooks | `capture.py` async on SessionStart / Stop / SubagentStop; `health.py` sync on SessionStart, 5 s timeout | `hooks/hooks.json` |
| Scheduling | launchd user agents `com.hindsight.ingest` (KeepAlive), `com.hindsight.nightly` (03:00) and `com.hindsight.views` (at login), all run through `<home>/current`; the nightly bakes in PATH and, when set, `HINDSIGHT_HOME` / `HINDSIGHT_TZ` / `HINDSIGHT_RAW_DAYS` / `CLAUDE_PLUGIN_DATA`; written by `/hindsight:ops install` | `cli/hindsight.py:51-75` |
| Packaging | The repo root is a Claude Code plugin: `.claude-plugin/plugin.json` + `marketplace.json`, `skills/ops` (user-invoked only), `hooks/hooks.json` (ADR-0036) | `.claude-plugin/`, `skills/`, `hooks/` |
| UI | React + Tailwind + shadcn/ui single-page app, built by Vite from `ui/` and committed to `cli/app/`; fetches only its own `/api/*` JSON, no external URLs; Node is a build-time tool only (ADR-0044, ADR-0047) | `ui/`, `cli/app/`, `design/tokens.css` |

## Auth, identity and sessions

There are none, by design. Hindsight is a single-operator tool that runs as the operator's own
macOS user: the only principal is the Unix user, the only credential is filesystem ownership of
Hindsight home and the analysis work dir, and the only network exposure is loopback. Neither
server checks a token, cookie or origin; both refuse a `Host` that does not name loopback
(`home.loopback_host`). The store is owner-only whatever the umask: `home.private` sets the DB and
its sidecars `0600` and Hindsight home `0700` on every `init_db`, logs are created `0600`
(`home.log_to`), and install closes home too. "Sessions" in this codebase mean Claude Code sessions
(transcripts), not login sessions. See [permissions.md](permissions.md).

## Trust boundaries

| Boundary | Crossing | What is trusted on the far side |
| --- | --- | --- |
| Claude Code → listener | OTLP/HTTP JSON POST on loopback | Anything that can reach `127.0.0.1:4318` — every local process. Content type must be `application/json` (`415` otherwise, which keeps a cross-origin page out: no OPTIONS handler) and the body is capped at 8 MiB declared, chunked or inflated (#34); `Host` must name loopback (`403` otherwise); no auth; unknown POST paths answered `200`. |
| Claude Code → capture hook | JSON on stdin, one process per SessionStart / Stop / SubagentStop | Reads `hook_event_name`, `transcript_path`, `agent_transcript_path` and, at SessionStart, `cwd` (`stat`ed for its inode). The paths are trusted as given: each must end `.jsonl`, then the file is read and its lines stored verbatim (`capture.py:41-42,91-126,192-199`). Session and agent ids come from the path, not the payload. Stdin read bounded at 0.5 s; every exception becomes a health row, never an error in the session. |
| Claude Code → health check | JSON on stdin, SessionStart | Only `session_id` is read (`health.py:125-133`). Output is one `systemMessage` line for the operator; plain stdout would reach the model, so it never prints anything else. |
| Transcripts → raw store | Verbatim line bytes | **Everything** a transcript holds — prompts, tool inputs, tool results, pasted text — is stored, zlib-compressed, never parsed at capture (`capture.py:108-121`). Kept until compaction: `HINDSIGHT_RAW_DAYS` past the session's newest record (default 90, `0` never), unless the session is still pending/partial/failed, due for a deriver or has an open rewrite breakage (`analyze.py:1902-1985`). Derived `tool_events.error_text` keeps a failed call's result indefinitely (ADR-0027). |
| Analysis run → `claude -p` | Prompt on stdin, markdown/JSON on stdout | Outbound to the model provider: user and assistant text (≤1,500 chars a piece) and Edit/Write target paths (`extract.py`). Model output is **untrusted**: gated by `valid_entry` (what-pass, `analyze.py:1476-1482`) and `score.contract_v2` (narrative, `analyze.py:1608-1613`) before any write. Raw output is cached on disk only. |
| Analysis run → project git repos | `git -C <repo> log/diff-tree/show -- .claude` | Full historical contents of every `.claude/*` file are copied into `blobs`, redacted (`redact.py`) on the way in. |
| Serve → browser | GET on loopback, read-only DB (`mode=ro`) | Page data comes from the DB: model prose *and* raw error text, served as JSON from `/api/*`; the HTML page carries none of it. React renders every DB string as text, never as HTML; What turns `**b**`/`` `code` `` into elements by splitting the text (`ui/src/views/What.tsx`); error text renders as text in a `<pre>` (`ui/src/views/Where.tsx`). `Host` must name loopback (`403` otherwise); no CSP header. |
| Operator → `/hindsight:ops` | Skill runs `cli/hindsight.py` with the given arguments | User-invoked only (`disable-model-invocation`), so the model never starts or stops jobs. Writes the two plists under `~/Library/LaunchAgents/`, `<home>/current` and `<home>/logs`, and moves a v1 DB on `install --from`; reads `~/.claude/settings.json` to list v1 hook entries, never edits it; never deletes the database (ADR-0036). |
| Browser → anywhere | — | Nothing off the page's own origin. It fetches only `/api/*` from the same loopback server; no external assets (faces are bundled), one `localStorage` key (`theme`) and one per-tab `sessionStorage` key (`filter`). |

## Known risks and assumptions

Each entry is a fact about the code as written, not a checklist item. Ordered by what crossing it exposes.

1. **Secrets can land in the DB through the raw store.** The backstop's config snapshots — `~/.claude/{CLAUDE.md, settings.json, settings.local.json, keybindings.json, mcp.json}`, `installed_plugins.json` and every committed `.claude/*` file — are redacted before storage (`store_blob` → `redact.py`): secret-named JSON keys, `headers` values, values after a secret-named flag, and known key shapes become `<redacted>`. v13 redacted the blobs stored before that and `VACUUM`ed the leftovers out of the file. Redaction is pattern-based, so a secret under an innocent name and in no known shape still lands, and a key rotation raises no change event. The raw store holds every transcript line verbatim for the raw limit, so a key pasted into a prompt or echoed by a tool is there, unredacted. The DB is never served raw, but a copy of `hindsight.db` is a copy of all of it. See [variables.md](variables.md).
2. **Owner-only covers Hindsight home, not everything Hindsight writes.** The DB and its sidecars are `0600` and Hindsight home `0700`, set on every `init_db` whatever the umask (`home.private`). The analysis work dir is `0700` too, closed at each extract (risk 11). Two places still follow the umask: a `--db` outside Hindsight home keeps its directory's mode (the DB file itself is still `0600`), and the launchd plists, which hold paths and settings but no transcript text. Backups of Hindsight home are transcript backups.
3. **The raw limit reaches the nightly only through the plist.** `HINDSIGHT_RAW_DAYS` is read by `raw_days()` (`analyze.py:1902-1915`) and baked into the nightly plist at install when set (`hindsight.py:56-59`); launchd does not inherit the shell. Change it in the shell without re-running `/hindsight:ops install`, or keep a plist written before the raw limit was baked, and the nightly compacts at the plist's value (90 if absent) — a manual run's limit is undone by the next nightly. A bad value stops compaction and errors the run rather than deleting. Compaction itself is irreversible: raw records go, audit and derived rows survive as `compacted`.
4. **Error text is transcript content, stored uncapped and rendered.** `tool_events.error_text` holds a failed call's result verbatim — file paths, command lines, whatever the tool echoed — with no length cap (`substrate.py:266-289`), outlives compaction, and the where view renders the full text under each grouped error line. Screenshots of an opened league row need a per-image check for home paths — the pre-commit denylist cannot read a PNG.
5. **Both servers trust any local process.** Any local process can POST arbitrary JSON to `:4318`; forged rows feed the where view, the OTel cross-check (condition-4 breakage, `analyze.py:1287-1331`) and the health check's "capture behind OTel" line (`health.py:82-107`). Web pages are kept out: the `application/json` gate stops a cross-origin page, and both servers refuse (`403`) a `Host` that does not name loopback, which stops a DNS-rebinding page (`home.loopback_host`, tested). A store error (locked, disk full) rolls the batch back and answers `503` with `Retry-After`, which the OTel exporter retries; a malformed body is still `200` with `partialSuccess`, since a resend cannot fix it.
6. **Capture depends on the hook firing and the file surviving.** A missed Stop is caught by the next run's sweep (`analyze.py:759-782`), but only while the transcript exists; a transcript pruned or rewritten before capture is lost or frozen at its last verified line (condition-6 breakage, `capture.py:101-107,129-135`). The health check flags capture lagging OTel by more than 120 s, which needs OTel configured.
7. **Reader and writers share one DB file — WAL, 30 s reader timeout.** A nightly write does not 500 a page. Writers still serialise: `capture_backstop` runs every repo's git subprocesses inside one implicit write transaction (`analyze.py:1748-1779`), and a write held longer than the listener's 5 s `busy_timeout` (`listener.BUSY_TIMEOUT_MS`) gets the ingest batch a `503`, and the exporter resends it after `Retry-After`; its own retry budget is the limit. The capture hook waits up to 30 s (`BEGIN IMMEDIATE` through `init_db`'s connection), detached, so a session never waits on it. See [cron.md](cron.md).
8. **Model prose is rendered as restricted markdown.** `ui/src/views/What.tsx` splits the text on `**x**` and `` `x` `` and renders each piece as a React text node inside `<b>`/`<code>`, so no tag in the data survives; the surface is the regex, not the data. Session UUIDs go into `data-id` attributes through React's attribute escaping and are read back from `location.hash` through `CSS.escape`.
9. **Transcript text can steer the model's wording.** The extract is bracketed as data (ADR-0016) and the child runs with no tools, no MCP and hooks disabled (`analyze.py:1628`; the flags are trusted, not verified here), but what-pass output is gated only by a leading `SKIP` or `###`. `eval/run.py` calls `claude -p` without those flags, over committed fixtures — developer-only.
10. **Project names from the DB build filesystem paths.** `how.py:458-462` and `serve.py:573` join `sessions.project` (and every former name) onto the workspace dir without sanitising, then read `local-process.md`, `docs/adr/*.md` and run `git log` there. Names come from transcript directory names (`sync_sessions`, `analyze.py:785-813`); a traversal would need a directory named with `../`, which Claude Code's encoding (every non-alphanumeric to `-`) does not produce.
11. **Extracts and raw model output live on disk in plain text** under the analysis work dir (`$CLAUDE_PLUGIN_DATA/analysis`, or `local-data/analysis/` for a working-copy run) — user and assistant message text at 1,500 chars per piece — plus `<home>/logs/analyze.log` echoing the first 80 chars of any rejected model output (`analyze.py:1497-1499`). Outside git; not encrypted; the work dir is owner-only (`0700`, set by `extract_session` whatever the umask), so the exposure is backups and anything running as the operator.
12. **`eval/` failing breaks production.** A broken or missing `eval/score.py` fails the import of `analyze.py`, so the analysis run, serve and how all stop. They fail loudly. Capture no longer goes down with them: it opens the store through `schema.py`, which never imports `eval/`, and a test runs capture with the gate's import blocked (#114). The analysis run's sweep catches up on whatever capture stored.
13. **The launchd jobs pin an absolute Python path, the `<home>/current` path and the installing shell's `PATH`** (`hindsight.py:51-75`). The health check re-points `current` to whatever `CLAUDE_PLUGIN_ROOT` the starting session names and kickstarts the listener (`health.py:60-72, 121`), so a plugin update takes effect at the next SessionStart — and a session run from a dev checkout swaps the code launchd runs. Upgrade Homebrew Python, or install from a shell whose `PATH` lacks `claude`, and the agents fail into their log files. The health check's budget is about 100 ms by design, but it can spend up to two 1 s `launchctl` calls under a 5 s hook timeout (`health.py:39-43,112`).
14. **No rate or cost ceiling on the model loop beyond serial execution.** A run processes every selectable session one call at a time until `LimitExhausted` (`analyze.py:2064-2080`); the only cap is the CLI's own limit, detected by `LIMIT_RE` on either stream of a non-zero exit. The phrases come from the CLI's strings, not from a live stop, so a future CLI that rewords its limit line turns a pause into a night of failed sessions until `LIMIT_RE` is updated. Retries are bounded (ADR-0048, #116): three failed runs in a row under one prompt version park a session `failed`, so a reworded limit line left for three nights parks every session it touched until the next prompt bump. Per-run spend is still uncapped, which matters only on an API key.
15. **Jobs fail open, by decision.** Each job is wrapped so a failure rolls back, prints one line and lets the next job run (`analyze.py:2019-2025`; #77: never trade mechanical fact for a nicety). The failure is recorded in the `analysis` health row and surfaced by the next SessionStart's health check, not by a stopped run. The drift guard cannot see a CLI that drops the `version` key itself (ADR-0020).

## Related documents

- [flows.md](flows.md) — the runtime paths (capture, ingest, analysis run, serve, health check) with their trust crossings and side effects.
- [permissions.md](permissions.md) — the single-principal model and the resource × operation matrix.
- [variables.md](variables.md) — configuration, paths and the secret surface.
- [cron.md](cron.md) — the three launchd agents, the plugin hooks, and what makes a re-run safe.
- [automation.md](automation.md) — the two model passes: tool surface, gates, and app-owned side effects.
- [adr/](adr/) — decisions 0001 → 0041; 0021–0025 record a view that was dropped (0026).
- [diagrams/](diagrams/) — Archify specs and SVG exports: the L2 container view (here) and one session's data flow ([flows.md](flows.md)).
- [agents/](agents/) — for the next coding agent: [domain.md](agents/domain.md), [issue-tracker.md](agents/issue-tracker.md), [triage-labels.md](agents/triage-labels.md).
- No transactional email — no `emails.md`. No public or indexable routes (loopback only) — no `seo.md`. `tests.md` is not yet derived (`/derive-tests`).
- Vocabulary: [CONTEXT.md](../CONTEXT.md).
