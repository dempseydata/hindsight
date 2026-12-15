# Build ledger: #165 restyle the dashboard — branch night-shift/restyle-dashboard

Authority: push + tracker yes · End state: branch only · Baseline: 375 tests, 39 s

Order: #167 → #168 → #169 → #170 → #171 → #172 → #173. Human (skipped at the shift): #174 (waited on PR #149); worked after the operator merged #149, on night-shift/restyle-record.
Human-verified (built, left open if unmet): #167 (S1 calibration against ADR-0029 on the real store, operator judges any miss).
Contracts: ADR-0047.

| Ticket | Status | Commit | Rounds | Suite | Notes |
| --- | --- | --- | --- | --- | --- |
| #167 | closed (operator accepted the S1 miss) | 3f5302e | 2 | 391 tests, 67 s | S1 calibration on the real store missed ADR-0029 (What 754/4753 vs 697/4468; Where 897/7787 vs 869/6354; How 303 vs 314); gates are fixture baselines per ADR-0047 §1 |
| #168 | closed | bf7e830 | 1 | 409 tests, 64 s | security-preflight Part 1 clean (npm audit 0); licence step adds CSS-only packages |
| #169 | closed | 3f61ddf | 1 (nits) | 416 tests, 56 s; ui-test 16 | review clean; nit round fixed the blank page when /api/shell fails and the finder's scroll |
| #170 | closed | 778cab7 | 2 | 414 tests, 51 s; ui-test 33 | floor 527 / 7 rows / 1787 (baseline 754 / 2 / 2395); deltas equal; round 1 put the sparks on Recharts (#132), restored the blob-escape test and the page description; round 2 added chart.tsx to LICENSE |
| #171 | closed | d1a7c37 | 1 | 404 tests, 47–52 s; ui-test 53 | floor league 512 / page 2214 (gate 897 / 3223); deltas equal; 91-element inventory complete; fix round added the tail-note test, fixed S2's font race and the inherited-key blank page. One unittest run in 12 errored, during the fixer's concurrent harness run, and did not recur; cause unconfirmed |
| #172 | closed | 5bb4b14 | 0 | 401 tests, 50 s; ui-test 61 | floor Status 184, page 5039 (gate 280; same card as HEAD's selector); review clean; all of cli/assets/ and the old HTML assembly removed, since nothing else referenced them |
| #173 | closed | 91307a6 | 1 (one line, orchestrator) | 400 tests, 53 s; ui-test 61 | --o-* gone; /app/<view> aliases retired; tabler licence removed; living docs describe the bundle; X3 proved in a clean copy with no node_modules; fix: permissions.md still cited what.js |
| #174 | closed | (this commit) | 2 | 401 tests, 51 s; ui-test 63 | Impeccable critique/polish/audit ran degraded (one context, no separate reviewers); 8 fixes, 12 recorded ignores; shadow colour tokenised; floor unchanged |

## Owed
- #169: S4 compares the breakage banner: build the store with `build_fixture_store(..., breakage=True)`; the measured `full` store has none, by design.
- #170: W2 asks for at least 3 ledger rows above the fold, but the old What shows 2 on the fixture store, so the relative gate is ≥ 2 (operator accepted ≥ 2 on 14 Dec 2026, ADR-0047 §10). W3 reference screenshots of the old What must be taken before the cut-over; never commit them.
- #170: the S16 named-colour check misses capitalised names and JSX attributes (`fill="red"`), which Recharts invites; tighten it when charts land. The licence test will reject victory-vendor's compound licence once Recharts ships: judge it against the allowlist, and stop if it falls outside.
- #171: the old page header's hide-cache-reads control (it affects Where only) is not in the new shell; the stored `hideCR` key survives write-back. Put the control on Where.
- #172: `/app/how` returns 404 until #172 routes it, so the shell's How mode (ADR-0047 §6) is untested; cover it. The finder on How navigates to `?p=`.
- #170, #171: UI tests live in harness/ (`npm run ui-test`, node --test with Playwright on serve_fixture.py); add each view's tests there.
- #173: retire /app/what (and the other /app/<view> previews), or keep them as aliases; update docs/architecture.md, flows.md and permissions.md, which still cite what.js.
- #171, #172: fill the shell's per-view description slot with the old Where and How descriptions.
- #173: cli/assets/ and the HTML assembly are already gone (#172), so what remains is the --o-* contract, the /app/<view> alias decision, X1–X3, and docs (architecture, flows, permissions, DESIGN.md) that still name cli/assets, what.js, where.js and chrome.js.
- #174: DESIGN.md still names the old assets (about 70 lines, incl. a dead link to LICENSES/tabler-icons.txt); X2 covers it literally, and #174 re-derives it. CONTEXT.md already defines the six "Served UI" terms, so #174 only verifies them.

## Decisions
- #167: fixture store spans 184 days (90-day window plus its prior window) — ADR? no
- #167: pre-capture = March has transcript tokens only, OTel from 1 April — ADR? no
- #167: "first row" is the first ledger row, not the day heading; Where's figure is the league card's top — ADR? no
- #167: breakage row is opt-in on the builder (`breakage=False`), so the floor is never measured under a banner; launcher modes full, full-breakage, no-backlog, empty — ADR? no
- #167: Playwright pinned 1.64.1 (Chromium 1248) — ADR? no
- #168: `--accent` is cobalt; shadcn hover surfaces use `muted` — ADR? no
- #168: `--radius` 8px; faces `--font`/`--mono`; series `--s1`–`--s4`; Tailwind default palette reset — ADR? no
- #168: `/app` without a slash 404s; bundle files are found by walking cli/app/ (symlinks and traversal match nothing) — ADR? no
- #168: CSS-only shipped packages get their licences from a Vite closeBundle step reading index.css's @imports — ADR? no
- #169: /api/shell fields: days, range, chips, hidden, tail, sessions, synced (null on an empty store, shown as "never"), breakage [{id, tier, condition, heading, text}] — ADR? no, contract recorded here
- #169: ported delta() returns {direction, pct} or "—" (same arithmetic, verified over 1,800 inputs); views render it — ADR? no
- #169: finder lists shown chips only and makes the pick the sole active chip, as How's ?p= does; native <dialog>, no shadcn component — ADR? no
- #169: the licence file drops Base UI, because nothing from it ships — ADR? no
- #170: a conjunctive licence whose every part is on the allowlist is allowed (victory-vendor `MIT AND ISC AND BSD-3-Clause`); licence_allowed() enforces it — ADR? yes (reads S17's allowlist)
- #170: sparks use shadcn chart over Recharts with isAnimationActive false; the heatmap stays SVG (#132 silent on heatmaps) and its load reveal is a CSS motion-safe fade, the equivalent of ADR-0046 §7's `"auto"` — ADR? no
- #170: backlog counts pending sessions under the project filter, not the window (ADR-0045 §1); flagged form sits on the header panel; display numeral is the sessions figure — ADR? no
- #170: onset is a dashed rule; the now marker is an accent rule plus badge; heat ramp is --s1 at four opacities; new `--hatch-fill` derived from --hatch — ADR? no
- #170: shell takes a per-view page description beside the synced line; /app/what kept until #173 — ADR? no
- #171: display numeral is total tokens (honours hide-cache-reads), with the token-card delta rule; ADR-0046 §3 names no figure — ADR? no
- #171: the reliability panel stays between sunk cost and hooks, where it shipped; §9b omits it, and #126 keeps it — ADR? yes (amends §9b's list)
- #171: category-chip defaults move into where_data as `cats`; key figures are a 2×4 grid; hide-cache-reads sits in Where's header panel — ADR? no
- #171: chrome.js removed with Where (old How never loaded it); blob-escape coverage moved to /how — ADR? no
- #172: stage hues assigned server-side by `stage_hues` per ADR-0046 §5; /api/how field names are the implementer's — ADR? no
- #172: hatching is a small swatch beside the text; group headings use the mono label style; /app/how kept as an alias — ADR? no
- #172: cli/assets/ and the server-side HTML assembly retired here rather than in #173, because they had no remaining consumer — ADR? no
- #173: X2's "the tree" read as code plus living docs; history (docs/adr, background/, ledgers, .scratch/night-shift) and the derived DESIGN.md exempt — ADR? no
- #173: /app/<view> aliases retired (ADR-0047 §3 calls them previews until cut-over); /app/ stays as the asset path — ADR? no
- #173: the token contract's blocks-agree check now covers every role across all four theme blocks — ADR? no
- #174: `.impeccable/critique/` and `.impeccable/design.json` tracked (gitignore `.impeccable/*` with exceptions); other .impeccable files stay ignored — ADR? no
- #174: shadow colour tokenised as `--shadow`, offsets `--lift-*`, in all four theme blocks — ADR? no (extends ADR-0046's roles)
- #174: brand is the page h1; empty tables say "none in filter", Hooks before capture says it is a gap — ADR? no

## Blocked

## Nits
- #167: a SIGKILLed node leaves serve_fixture.py running (floor.mjs:22-29); exit on stdin EOF would fix it.
- #167: README regenerates baselines with `> baselines/*.json`, so a failed run truncates a frozen file; write to a temp file and rename.
- #167: floor.mjs:27 never kills the Python process if its first line is not a URL.
- #168: the licence-step @import regex (ui/vite.config.ts:20, cli/test_ui.py:107) misses single quotes, url() and indented imports, and reads commented-out imports.
- #168: app_file walks cli/app/ on every request; fine at this size.
- #169: button.tsx is unused; ui/ has no type-check step (TypeScript not installed); harness/README.md doesn't list the two newest UI tests.
- #170: --hatch-fill is untested by the contract test, and there are two hatch implementations; a selected non-zero day gets the accent rule but no tint (W13); the Where-anchor UI test has a weak branch.
- #171: pre-coverage bar hatching is checked only on mocked JSON, because the fixture's capture starts before the 30-day axis; the store is frozen under the baselines, so it was left as is.
- #171: the league row's `o.mcp` map is still a plain object, so an MCP tool named `__proto__` loses its count there (no blank page).
- #171: no React error boundary; a render throw leaves a blank page.
- #171: one unexplained unittest error in 12 runs (ResourceWarning: unclosed file printed alongside); watch for recurrence.
- #172: How.tsx's hatch tooltip says "not observed" on superseded items too; the escape test now only checks that no page is built on the server (the UI test is the real check); former name checked on mocked data only (no renamed project in the store).
- #173: docs/flows.md:80 and docs/architecture.md:202 cite serve.py line numbers past the file's end (other doc line refs are stale too); `(?!o-)` in test_tokens' `_blocks` is dead; the stdlib-import test misses imports inside functions.
- #174: .impeccable/design.json's component snippets still hold a literal `rgb(0 0 0 / .1)`; Hooks' "in window" line also shows when a project filter empties the table; the Impeccable run was degraded (no separate reviewers, no critique snapshot).
