# Sketch brief: hindsight dashboard, direction round (ticket 128)

Throwaway first-viewport sketches. One self-contained HTML file per view, 1440 × 900 fixed (`html,body{width:1440px;height:900px;overflow:hidden;margin:0}`), inline CSS, NO JavaScript, nothing fetched (no Google Fonts either: system stacks only, `ui-monospace`/`SF Mono` for figures), under 200 lines each. Light theme only for the sketch, but the palette must have an obvious dark counterpart (note it in a one-line HTML comment at the top). Synthetic data only: use the content below verbatim, invent nothing beyond plausible filler of the same shape.

Read `<impeccable-skill>/reference/craft-floor.md` and `<impeccable-skill>/reference/mode-operate.md` before writing. Operate mode: the world lends only type, palette, density and ONE signature move. Navigation, controls, tables and charts stay standard web components. No costume (no fake map borders, no newspaper mastheads, no paper textures).

## Fixed rules (do not break)

- Every element listed per view appears, in the order listed. Nothing added.
- Density floor at 1440 × 900: What shows ≥ 3 ledger rows above 900px, the first row's top ≤ 697px. Where: the Tokens-per-day chart card and all 8 stat cards visible, and the consumer league card's top edge ≤ 869px. How: the Status card's top ≤ 314px. Beat these where you can.
- Sparks: bar spark on table rows, trend spark (small area line) on stat cards. A day with no data is a GAP in the line (break the path), never a drop to zero. Pre-coverage days in the token chart are shaded as "no capture", not drawn as zero bars.
- Caution form rule: caution appears only as text in its text weight, a dashed border, or a filled badge carrying its word. Never an unlabelled swatch. Selection amber/highlight never carries text.
- Stage hues (How): marks only (a rule or edge), assigned by stage position, never text colour, never data.
- Status never by hue alone: always a word or glyph too.
- The accent colour marks interaction and current state only.

## Shared shell (all three views)

Brand "hindsight". Nav: what · where · how (current one marked). Theme pin control at right: "theme: auto" (three states auto/dark/light).
Page header: kicker "SYNCED THROUGH 2026-12-12 · 701 SESSIONS"; view title; one honesty line: "token usage per session from OTel, else the transcript's — days without data render as gaps; pruned transcripts read unknown, never zero". Right side: window preset buttons 7 · 14 · 28 (on) · 90 · all · clear; on Where also a checkbox "hide cache reads".
Project chips (filters, toggle buttons): atlas, hindsight (on), field-notes (on), kiln, orchard (on), lantern, quarry, tidewater. Note line under chips: "28 projects have no chip (scratch dirs, probes, low volume) — their data is still counted; chips filter, never switch. · 5 hidden — workspace folder gone (ADR-0009): show hidden (5)".

## WHERE (the decision-page card)

1. Second note line: "tokens for 513 of 701 synced sessions — 444 from OTel, 69 from transcript usage · OTel capture from 2026-11-14 · 2538 of hindsight's own analysis sessions excluded".
2. Card "Tokens per day" with help line "click a day to filter to it, shift-click for a range". Stacked bars per day for 30 days 11-13 → 12-12, four series input / output / cache create / cache read (cache read dominant). Day 11-13 is pre-coverage: show it as a shaded "no capture before 2026-11-14" band, not a bar. Three empty days (11-23, 11-30, 12-06) are gaps. One selected day (12-03) carries the selection highlight.
3. Eight stat cards in two rows of four: INPUT 3.1M (+12% vs prior 28d) · OUTPUT 5.3M (−4%) · CACHE CREATE 29.8M (+8%) · CACHE READ 1.1B (+3%) · SESSIONS 59 (+6%) · TOOL CALLS 6.7k (+9%) · ERRORS 143 (+46%) · SUBAGENTS 198 ("30% of tokens", +11%). Each has a trend spark with one gap. ERRORS is the FLAGGED EXCEPTION: show how a baseline flag reads, in the caution form (dashed border or filled "UP 46% ON PRIOR 28 DAYS" badge carrying its word). Exactly one flag on the page.
4. Start of card "Consumer league": category chips "mcp · 25 err", "cli · 46 err", "skill · 2 err", "shell · 63 err", "builtin · 7 err", and the column header row: CONSUMER · CALLS (30d spark, errors spark beneath) · CALLS · ERRORS · SESSIONS. If room, first rows: `mcp playwright · browser_click` 412 calls, 19 err; `cli gh` 380, 4; `skill mattpocock-skills:grilling` 96, 0.

## WHAT

1. Card "Sessions per day": a GitHub-style heatmap (weeks × weekdays, Jul → Dec, ~24 weeks), in-window weeks (last 4) highlighted with the selection highlight, others in the neutral ink ramp. Help line "click a day to filter to it".
2. Four stat cards: SESSIONS 56 (+6%, sub-line "5 awaiting analysis") · ACTIONS 227 (+5%) · DECISIONS 141 (+4%) · ADRS 10 (+2) — each with trend spark. The "5 awaiting analysis" backlog is the act-item: give it the caution form (it is the one flag on this page).
3. Ledger table, header PROJECT · SESSION · ENTRY, grouped by local day newest first:
   - day "2026-12-12": [orchard] badge `pending` + badge `started 2026-12-11 · day 2` + badge `9 subagents` — "synced, not yet analyzed — run an analysis"
   - day "2026-12-11": [orchard] `pending` `9 subagents` — "synced, not yet analyzed — run an analysis"; [field-notes] `started 2026-11-29 · day 13` "Refactored process into discovery-evolution split with triage; created public diagram" — right: "5 actions · 4 decisions"
   - day "2026-12-10": [hindsight] `ADR` "Recorded the requirements sheets for the three dashboard views" — "3 actions · 2 decisions"; [kiln] "Fixed the export button's focus ring" — "1 action"; [atlas] `SKIP` "trivial: one-line question" (dim).
   Pending badges use the caution form with their word.

## HOW

Layout: a narrow left column (Stated process, then Off-script) beside a wide right column (Status card, then Phase runs).
1. Project switcher chips: hindsight (on), atlas, field-notes, kiln, orchard, lantern. Note "the choice switches the view — workspace folders that declare a process".
2. Left: "STATED PROCESS" — "process: house master". Stage panels in order, each with a stage-hue edge: Ideate (1 event · 2026-11-13), Plan (149 events · 2026-09-08 → 2026-11-24), Design (5 events), Build (148 events), Review (71 events), Release (nothing observed, dashed), Learn (nothing observed, dashed). Each shows "commands: …" in small mono (e.g. Plan: wayfinder, grilling, domain-modeling, research, prototype).
3. Right: "STATUS" card, three columns STANDING / SUPERSEDED / NOW:
   - Standing: "One ingest-only listener via plugin capture on Stop (ADR-0001, ADR-0033, Nov 16)"; "Raw records keyed by position, compacted per session (ADR-0031, ADR-0034, Nov 15)"; "UI opens to React, Tailwind and shadcn/ui (ADR-0044, Dec 13)".
   - Superseded: "Hook self-instrumentation (Aug 29) → capture runs on Stop (Nov 15)" — struck/cancelled styling, kept in place; "The so-what view (ADR-0021–0025) → dropped after the dry run (ADR-0026)".
   - Now: "Design, since Dec 13: choosing the dashboard's styling direction".
   Footer mono line: "narrative written 2026-12-12 by claude-haiku" and "Plan since 2026-11-24 · 17 runs · 94 sessions · Ideate ×0 · Plan ×5 · Design ×1 · Build ×6 · Review ×3 · Release ×0 · Learn ×0 · off-script ×3".
4. "PHASE RUNS · NEWEST FIRST": first run "Design [now] 2026-12-13 · 2 sessions · 9 events" bullets "Recorded requirements sheets for the three views", "Opened the UI stack to React (ADR-0044)"; used: mattpocock-skills:wayfinder, impeccable. Then "Plan 2026-11-24 · 5 sessions · 22 events" … (cut by the fold).
   The flagged exception here: off-script recurring — on the Status footer or the run, a caution-form badge "off-script ×3 in last 5 runs — repeats".
