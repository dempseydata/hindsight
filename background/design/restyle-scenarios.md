# Test scenarios: restyle the dashboard to the chosen direction

**Source:** spec [#165](https://github.com/dempseydata/hindsight/issues/165), its 53 user stories and its Testing Decisions. Map #118, *To build*, first line.
**Total scenarios:** 53, one of them (R10) a deliberate placeholder for work this spec does not build.
**Coverage:** happy paths, edge cases, errors and security (S10, S11, S13, S17). Performance is not covered (see Coverage notes).

## How each scenario is checked

Every scenario has one of four check tags, following the house process (Plan → Spec scenarios).

| Tag | What runs the check |
|---|---|
| **code** | The stdlib unit tests, through a real server (seam 1). |
| **UI test** | The Playwright floor harness or a Playwright test against the served routes (seam 2). This is the repeatable gate. |
| **screen** | An agent walks the scenario with the `playwright` MCP and screenshots. This is acceptance evidence for a human reviewer, not a gate. |
| **review** | A person reads a diff or a record. |

## Common setup

The scenarios share these conditions unless they say otherwise:
- **Viewport:** 1440 × 900.
- **Browser state:** a fresh browser context for every measurement, because filter state carries across views.
- **Themes:** both, wherever the scenario says "both themes".
- **Reduced motion:** the run repeats with it emulated, wherever the scenario says so.
- **Data:** the synthetic fixture store under Test data, never real session data. This repo is public, so screenshots come from it alone.

The **slice** column says which of the planned slices each scenario belongs to:

| Slice | Covers |
|---|---|
| 1 | Shell, tokens and harness |
| 2 | What |
| 3 | Where |
| 4 | How |
| 5 | Retirement |

---

## Slice 1: foundation, tokens, shell and harness

### S1. The harness reproduces today's floor figures (run first)
**Tests:** Testing Decisions, seam 2 (harness calibration); story 50 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the old views are serving. The fixture store is loaded. No bundle route has switched.

| Step | Action | Expected result |
|---|---|---|
| 1 | Run the harness on `/what` in the light theme. | It reports the first ledger row's top, the number of rows above the fold and the page height. |
| 2 | Compare the What figures with ADR-0029: first row 697px, 3 rows, height 4468px. | Each figure matches to within 1px, and the row count matches exactly. |
| 3 | Repeat on `/where` (league top 869px, height 6354px) and `/how` (Status 314px). | The figures match. |
| 4 | Repeat steps 1–3 in the dark theme. | The figures match, because a theme changes values and never layout. |

**If a figure does not match:** record the difference on the spec. The operator decides which figure gates before any view slice starts.
**Postconditions:** the harness is calibrated, and the gate figures are confirmed.

### S2. The shell renders at `/app/` in both themes
**Tests:** stories 1–7 and 11 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the bundle is built and committed. The server has started on the fixture store.

| Step | Action | Expected result |
|---|---|---|
| 1 | Open `/app/` in the light theme. | The top bar shows the brand, the view tabs, the window preset with `clear`, the ⌘K finder and the theme pin. |
| 2 | Check the page header. | The filter strip holds the project chips, and the synced-through line is shown. |
| 3 | Switch to the dark theme. | The same elements are present in the same positions. Only the colour values change. |
| 4 | Check the browser console. | There are no errors. |

### S3. Slice 1 switches no route
**Tests:** Implementation Decisions, cut-over · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | GET `/what`, `/where` and `/how?p=<fixture project>`. | Each returns the old server-assembled HTML, as before. |
| 2 | GET `/`. | It redirects to `/what`. |

### S4. The shell's JSON carries the chips, hidden projects, the synced-through line and the breakage banner
**Tests:** stories 6–7 · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | GET the shell's JSON on the fixture store. | It holds the chips in token order, the hidden projects, the tail count, the synced-through date, the range, the session count and the breakage banner's tier and text. |
| 2 | Compare it with the old HTML's values for the same store. | Every value matches. |

### S5. Edge case: the store has never synced
**Tests:** story 7 · **Check:** code · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | GET the shell's JSON on an empty store. | The synced-through field reads as never and not as a date. The chips are empty, and the request does not fail. |
| 2 | Open `/app/` on that store. | The shell renders and says "never". There is no console error. |

### S6. Hidden projects are marked and revealed
**Tests:** story 6 (ADR-0009) · **Check:** code (data) and screen (render) · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Load a store where one chip's workspace folder is gone. | The JSON lists that project as hidden. |
| 2 | Open `/app/`. | The chip is marked hidden, and a reveal toggle shows the hidden count. |
| 3 | Load a store with no hidden projects. | No reveal toggle is rendered. |

### S7. The theme pin keeps three states across a reload
**Tests:** story 5 (ADR-0017) · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Set the pin to dark, then reload. | The page reloads in the dark theme. |
| 2 | Set the pin to light, then reload. | The page reloads in the light theme. |
| 3 | Set the pin to auto, then emulate a dark colour scheme and reload. | The page follows the system and shows the dark theme. |

### S8. The ⌘K project finder
**Tests:** story 4 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Press ⌘K. | The finder opens with focus in its input. |
| 2 | Type part of a fixture project's name and press Enter. | That project's chip becomes active, and the finder closes. |
| 3 | Reopen the finder and type a string that matches no project. | It shows an empty state, and the filter does not change. |
| 4 | Press Esc. | The finder closes, and focus returns to where it was. |

### S9. The window preset and `clear`
**Tests:** story 3 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Choose 7, then 90, then all. | The selected segment shows as the current state, in the accent. |
| 2 | Click `clear`. | The day selection empties, exactly as it does in the old views. |

### S10. No request leaves loopback
**Tests:** story 10 (ADR-0044 §4) · **Check:** UI test · **Priority:** Critical · **Security**

| Step | Action | Expected result |
|---|---|---|
| 1 | Record every network request while `/app/` loads and settles, in both themes. | Every request goes to the loopback origin. |
| 2 | Check the font requests. | Schibsted Grotesk and JetBrains Mono load from the bundle. No webfont service is contacted. |

### S11. A rebound Host header is refused on the new routes
**Tests:** Implementation Decisions, views server · **Check:** code · **Priority:** Critical · **Security**

| Step | Action | Expected result |
|---|---|---|
| 1 | GET `/app/`, a bundle asset and each JSON endpoint with `Host: evil.example`. | Each returns 403 and serves no body. |
| 2 | Repeat with a loopback Host header. | Each returns 200. |

### S12. Error: an unknown path or asset
**Tests:** Implementation Decisions, views server · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | GET `/nope`, `/app/missing.js` and `/app/../serve.py`. | Each returns 404. Path traversal serves nothing outside the bundle. |

### S13. The connection stays read-only, and every request is logged
**Tests:** Implementation Decisions, views server · **Check:** code · **Priority:** High · **Security**

| Step | Action | Expected result |
|---|---|---|
| 1 | Call each JSON endpoint while another process holds a write. | Each responds without waiting on the write and without writing anything. |
| 2 | Check `serve.log`. | Each request left exactly one request line. |

### S14. The token contract passes AA and is complete
**Tests:** story 19; Implementation Decisions, token contract · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Parse the new `tokens.css` and compute every `-text` weight on its surfaces and every fill/on pair, in both themes. | Every text pair is at least 4.5:1. Stage hues on `panel` are at least 3:1. |
| 2 | Check the stage group. | Ramp 1–5, `stage-review`, `stage-release` and `stage-off` are present in both themes, and so is `problem-tint`. |
| 3 | Check the file's header. | The floor-rules header is present and matches ADR-0046 §9g. |

### S15. Edge case: a token edit that breaks contrast fails the test
**Tests:** story 45 · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | In a scratch copy, set `ink3` in the light theme to a value below 4.5:1 on `panel`, then run the contract test. | The test fails and names the pair and the theme. |

### S16. No component hard-codes a colour, spacing or radius value
**Tests:** story 45 (ADR-0044 §5) · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Scan the bundle's component source for hex, `rgb()`, `hsl()` and arbitrary Tailwind values such as `[12px]` or `[#…]`. | Nothing is found outside `tokens.css`. |

### S17. Dependencies are pinned, and licences are on the allowlist
**Tests:** stories 46–49 · **Check:** review · **Priority:** High · **Security**

| Step | Action | Expected result |
|---|---|---|
| 1 | Read `package.json`. | Every version is exact, with no `^` or `~`. The lockfile is committed. |
| 2 | Read the diff of the third-party licence file. | Every package is MIT, ISC, BSD-2/3 or Apache-2.0, and any Apache `NOTICE` text is carried. |
| 3 | Read the root `LICENSE`. | Each copied-in shadcn source has an entry under the Third-party heading. |
| 4 | Run `security-preflight` before the push. | It reports no findings on the dependency tree. |

---

## Slice 2: What

### W1. `/what` serves the bundle, and its JSON matches `what_data`
**Tests:** story 51 · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | GET What's JSON on the fixture store. | Its order and shape match the assertions that used to run on the HTML: the ledger order, a session filed under each active day, the subagent counts and the token source labels. |
| 2 | GET `/what`. | It serves the bundle, not server-assembled HTML. |
| 3 | List every What assertion that was removed from the HTML tests. | Each has a JSON equivalent or a harness check. |

### W2. What meets the density floor at rest
**Tests:** story 24 (ADR-0046 §8) · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Measure `/what` in a fresh context in the light theme. | At least 3 ledger rows sit above the fold, the first at 697px or less. The page height is 4468px or less. |
| 2 | Repeat in the dark theme. | The same holds. |
| 3 | Repeat with reduced motion on. | The same holds. |

**If it fails:** tighten the heatmap panel before trimming anything else.

### W3. Every shipped element is present, in the shipped order
**Tests:** stories 20–23 · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Open `/what`. | It shows, in this order: the display numeral holding the view's key figure; the heatmap with a now marker on today; the ledger with its record badges as neutral chips and its status badges as role-on-tint carrying their word. |
| 2 | Compare it against a screenshot of the old What taken on the same store. | No element of the old view is missing. |

### W4. Hatching marks not-observed states only
**Tests:** stories 18 and 22 · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | On a store with pre-capture days, open What. | The pre-capture days are hatched. |
| 2 | Find a pending session. | It is hatched. |
| 3 | Find an observed day with zero tokens. | It is not hatched. It reads as zero. |

### W5. The analysis backlog takes the flagged-exception form
**Tests:** stories 25–26 · **Check:** code (figures) and screen (form) · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Load a store with a non-zero analysis backlog. | The JSON exposes the backlog's figures. |
| 2 | Open What. | The backlog shows the caution border and the caution badge with its word, the insight strip and the onset marker. |
| 3 | Compare every number in the strip with the JSON. | Each matches a computed value. No figure is written in. |

### W6. Edge case: with no backlog, there is no exception form
**Tests:** story 25 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Load a store where every session has been analysed. | No caution border, badge, insight strip or onset marker is rendered, and no space is reserved for them. |

### W7. Caution never appears as a bare swatch
**Tests:** story 13 (§9c) · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Find every caution-coloured element on What. | Each is text, a dashed border, or a badge carrying its word. None is a colour block on its own. |

### W8. Filter state survives the old and new views during the cut-over
**Tests:** story 8 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | In one context, open the old `/where`. Set a chip, the 28-day window, two selected days and hide-cache-reads. | The state is applied. |
| 2 | Navigate to the restyled `/what`. | The same chip, window, days and toggle are active before first paint. |
| 3 | Change the chip, then navigate back to the old `/where`. | The changed chip is active there. |

### W9. Edge case: a hidden project's chip restores only with the reveal state
**Tests:** story 6 (ADR-0009) · **Check:** UI test · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Reveal hidden projects and activate a hidden chip, then reload. | The chip stays active, and the reveal stays on. |
| 2 | Turn the reveal off, then reload. | The hidden chip is not active. |

### W10. Only the header visual animates, within 400 ms
**Tests:** story 42 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | With motion on, load `/what` and collect `getAnimations()` during the load. | Every animation belongs to the header visual. |
| 2 | Time those animations. | Each finishes within 400 ms. |
| 3 | Check the header visual once settled. | It ends on the stored values. |

### W11. Under reduced motion, nothing animates
**Tests:** story 44 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Emulate reduced motion and load `/what`. | `getAnimations()` is empty once the page has loaded. |
| 2 | Take a screenshot straight after load and another a second later. | The two match pixel for pixel. |

### W12. Deltas keep today's values after the `priorWin()` port
**Tests:** story 34; Implementation Decisions, the prior window · **Check:** UI test · **Priority:** Critical
**Preconditions:** delta values captured from the old What, on the same store, before the cut-over.

| Step | Action | Expected result |
|---|---|---|
| 1 | For each of the windows 7, 14, 28 and 90, read the restyled What's deltas. | Each equals the captured value. |
| 2 | Choose a day-set selection. | The prior-window behaviour matches the old view's, including where there is no prior window. |

### W13. Day selection in the header visual
**Tests:** story 16 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Click a day. | The view filters to it, and the day shows the accent tint and the accent rule. |
| 2 | Click two more days, shift-click a range, and click a selected day again. | Days are added, a range is added, and the day clicked again is removed, as before. |
| 3 | Choose a preset. | The selection empties. |
| 4 | Move through the columns with the keyboard. | Each column can be reached and selected. |

### W14. Edge case: a gap is never drawn as zero
**Tests:** story 43 · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | On a store with a day that has no data inside coverage, open What with motion on. | The day renders as a gap, not a zero bar. The reveal does not tween it through zero. |

---

## Slice 3: Where

### R1. `/where` serves the bundle, and its JSON matches `where_data`
**Tests:** story 51 · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | GET Where's JSON on the fixture store. | The shape, errors, reliability groups, transcript-token labels and undercount match the assertions that used to run on the HTML. |
| 2 | GET `/where`. | It serves the bundle. |
| 3 | List every Where assertion that was removed from the HTML tests. | Each has a JSON equivalent or a harness check. |

### R2. Where meets the density floor at rest
**Tests:** story 35 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Measure `/where` in a fresh context in both themes, and again with reduced motion on. | The consumer league's top is at 869px or less. The page height is 6354px or less. |

### R3. The panel order
**Tests:** story 27 (§9b) · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the order of the panels in the document. | Stat cards → consumer league → models and latency → MCP servers → CLI tools → sunk-cost ledger → hook activity. |

### R4. The key-figures column and the display numeral
**Tests:** story 28 · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Open Where. | The key-figures column holds the eight stat figures, each with its trend spark. The display numeral holds the view's key figure. |

### R5. The spark system
**Tests:** stories 29–31 (§9a) · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Compare the sparks' axes. | They share one 30-calendar-day axis, and each spark has its own peak. |
| 2 | Find a missing day. | It is a gap, not zero. |
| 3 | Look under each calls spark. | An errors spark sits directly beneath it, in the problem role. |
| 4 | Find a bar spark whose consumer has a pre-coverage region. | That region is hatched. |
| 5 | Select non-adjacent days. | Each trend spark breaks into one segment per run of adjacent days. A lone day is drawn as a dot. |
| 6 | Read the three analysis cards for a day whose sessions are all pending. | That day is a gap. Elsewhere, zero is drawn as zero. |

### R6. The `048` judgements carry over
**Tests:** story 32 · **Check:** code (floor) and screen (gaps) · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Load a store with a consumer that has 4 calls and one with 5. | The league lists the consumer with 5 calls and omits the one with 4, as today. |
| 2 | Find a coverage gap in the chart. | The gap is marked. |
| 3 | Check that the help popovers are open by default. | Coverage gaps stay visible. |
| 4 | Check that the scope statements are shown. | They stay visible. |

### R7. Delta colours
**Tests:** story 33 (ADR-0046 §5) · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Use a window where tokens and errors rose. | Those two deltas are `problem`. |
| 2 | Use a window where they fell. | Those deltas are `ink2`. |
| 3 | Read every other card's delta. | It is `ink2`, with an arrow only. |
| 4 | Look for caution on any delta. | None appears. |

### R8. Deltas keep today's values after the `priorWin()` port
**Tests:** story 34 · **Check:** UI test · **Priority:** Critical
**Preconditions:** delta values captured from the old Where.

| Step | Action | Expected result |
|---|---|---|
| 1 | Run as W12, on Where's eight cards. | Every delta equals its captured value. |

### R9. Edge case: league category chips
**Tests:** stories 23 and 27 (carried behaviour) · **Check:** code · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the category chips' defaults in the JSON. | They are deliberate, as asserted today. |
| 2 | Check how they render. | Each chip is a neutral record chip. |

### R10. Unbuilt: the caution form fits on a Where row
**Tests:** Implementation Decisions (ADR-0045 §3, §5) · **Check:** — · **Priority:** Low

Nothing is checked in this spec. The bottleneck-flag build (input #153) owns the check: a flagged row with "was N" adds no height at rest. This entry exists so that its coverage is not assumed here.

---

## Slice 4: How

### H1. `/how` serves the bundle, and its JSON carries How's inputs
**Tests:** stories 36 and 51 · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | GET How's JSON with `p=<fixture project>`. | It holds the status narrative, the runs, the sessions and the aside. |
| 2 | Compare the JSON with the old HTML assertions. | It covers the three current-state groups, the valid-but-stale narrative and the former name on the page body. |
| 3 | GET `/how`. | It serves the bundle. |

### H2. Error: an unknown project, an invalid narrative, or a project that declares no process
**Tests:** story 36 · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Request `p=<no such project>`. | The JSON reads as unknown. The page says so, and the request does not fail. |
| 2 | Use a project whose narrative is invalid. | It reads as invalid, as today. |
| 3 | Use a project with no runs. | Status is dashed and quiet, as today. |

### H3. How meets the density floor at rest
**Tests:** story 41 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Measure `/how?p=<fixture project>` in a fresh context in both themes, and again with reduced motion on. | Status is at 314px or less. |

### H4. The stage-hue rule
**Tests:** stories 37–38 (ADR-0046 §5) · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Use the house process's seven stages. | Ideate, Plan, Design and Build take ramp 1–4. Review takes `stage-review`, Release takes `stage-release` and Learn takes ramp 5. |
| 2 | Use a local process with neither Review nor Release. | Its stages take ramp 1–5 in declared order. |
| 3 | Use seven stages, none named Review or Release. | Stages 6 and 7 take ramp 1 and ramp 2: the ramp cycles. |
| 4 | Name a stage "REVIEW". | It takes `stage-review`. |
| 5 | Name a stage "review". | It takes `stage-review`. |
| 6 | Name a stage "Code review". | It takes a ramp step: only the whole name matches. |
| 7 | Add an off-script or unbucketed mark. | It takes `stage-off`. |

### H5. Stage hues are marks only
**Tests:** story 39 (§9d) · **Check:** screen · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Find every element coloured with a stage hue. | Each is a rule or a dot. None is text, chart data or a status. |
| 2 | Find Release's amber. | It appears as a mark beside its word, never as a caution signal. |

### H6. Hatching on How
**Tests:** story 40 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Use a project with a declared stage that has nothing observed, and a superseded item. | Both are hatched. Observed stages are not. |

### H7. The How link and `?p=`
**Tests:** story 9 (§9e) · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | On the restyled What, activate a chip and read the How link. | Its href is relative and carries the chip as `?p=`. |
| 2 | Open `/how?p=<another project>`, then navigate to What. | That project is now the active chip. |

---

## Slice 5: retire the old views and derive `DESIGN.md`

### X1. The floor holds across all three views
**Tests:** stories 24, 35 and 41 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Run the harness on all three routes, in both themes and with reduced motion. | Every figure from W2, R2 and H3 holds, and the checks from W11 hold on each view. |

### X2. Nothing of the old UI remains
**Tests:** story 52 · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Search the tree for `cli/assets` and the HTML assembly helpers. | Nothing is found. |
| 2 | GET `/app/`. | It is either gone (404) or an alias, as the routes decided. Neither breaks a view. |

### X3. The server stays stdlib, and the plugin runs without Node
**Tests:** story 47 (ADR-0044 §2–3) · **Check:** code · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | List the server's imports. | Only standard-library modules. |
| 2 | Serve all three views from a clean checkout with no `node_modules`. | The committed bundle serves every view. |
| 3 | Run `cd cli && python3 -m unittest` and `claude plugin validate`. | Both pass. |

### X4. The record describes what shipped
**Tests:** story 53 · **Check:** review · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the root `DESIGN.md` and its sidecar. | They were re-derived from the built UI by `/impeccable document`. |
| 2 | Read the "Served UI" section of `CONTEXT.md`. | It defines display numeral, key-figures column, now marker, hatching, insight strip and inset well. |
| 3 | After PR #149 merges, read `PRODUCT.md` and the critique ignore file. | Each carries the reduced-motion deviation, as one line and one entry. |

### X5. The Impeccable gate runs over the whole bundle
**Tests:** Implementation Decisions, the toolchain chain · **Check:** review · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Run `/impeccable critique`, `polish` and `audit`. | Every finding that lands under the floor rules is fixed or recorded as a deliberate ignore. Afterwards, X1 still passes. |

---

## Coverage matrix

| Requirement (spec story or decision) | Happy path | Edge cases | Error handling | Notes |
|---|---|---|---|---|
| Shell controls (1–7) | S2, S7, S9 | S5, S6, S8 | S12 | ⌘K is walked by screen, not gated. |
| Filter state across views (8, 9) | W8, H7 | W9 | — | This is the cut-over risk, so W8 is Critical. |
| No request outside loopback (10) | S10 | — | S11 | |
| Palette and roles (11–16) | S2, W3 | W7, R7, H5 | — | |
| Type (17) | S10 | — | — | Fonts load locally. The faces are checked by screen in W3. |
| Hatching (18, 22, 40) | W4, H6 | W4 step 3, R5 step 6 | — | Zero must never be hatched. |
| AA contrast (19) | S14 | S15 | — | |
| What's elements (20–23) | W1, W3 | — | — | |
| What's floor (24) | W2, X1 | — | — | Calibrated by S1. |
| Flagged-exception form (25–26) | W5 | W6 | — | Figures are computed by construction and asserted in code. |
| Where's order and figures (27–28) | R3, R4 | R9 | — | |
| Spark system (29–32) | R5, R6 | R5 steps 2, 5 and 6 | — | |
| Delta colours and values (33–34) | R7, W12, R8 | W12 step 2 | — | `priorWin()` is ported unchanged, so parity with the old views is the test. |
| Where's floor (35) | R2, X1 | — | — | |
| How's content (36) | H1 | — | H2 | |
| Stage hues (37–39) | H4 | H4 steps 3–6 | — | |
| How's floor (41) | H3, X1 | — | — | |
| Motion (42–44) | W10 | W14 | — | W11 is the reduced-motion gate. |
| Contract, pins and licences (45–49) | S14, S16, S17 | S15 | — | The licence check is by review (ADR-0044 §11). |
| Floor harness (50) | S1 | — | — | S1 gates every view slice. |
| JSON tests (51) | W1, R1, H1, S4 | — | S12, H2 | Each slice lists the removed HTML assertions. |
| Retirement and record (52–53) | X2, X3, X4, X5 | — | — | X4 step 3 waits on PR #149. |
| Server behaviour (loopback, read-only, log, 404) | S3, S13 | — | S11, S12 | Security. |
| Caution form on Where rows | — | — | — | R10: the bottleneck-flag build owns it. |

### Coverage notes
- **Performance is not covered.** The app is local and single-user, and ADR-0044 says load time on loopback does not matter. The one timing gate is the 400 ms header reveal (W10).
- **Cross-browser and device coverage is not covered.** The floor is defined at one viewport in one engine. The harness uses Playwright's Chromium, and nothing promises other browsers.
- **The screen-tagged scenarios are acceptance evidence, not gates.** They vary from run to run. The gates are the UI-test and code scenarios.

## Test data requirements

A synthetic fixture store, built by the test helpers and never drawn from real sessions. It must hold:
- **Synced days:** at least 120, so that the 90-day window has a full prior window. A run of pre-capture days comes first.
- **Gaps:**
  - one day inside coverage with no data, for W14;
  - one observed day with zero tokens, for W4.
- **Sessions:**
  - pending sessions, and a non-empty analysis backlog, for W5;
  - a second store with no backlog, for W6.
- **Projects:**
  - enough to pass the chip thresholds, plus a tail;
  - one project whose workspace folder is gone, for S6;
  - one worktree session.
- **Token history:** a token-source change inside the range, as in the existing token-source tests.
- **Consumers:** one at 4 calls and one at 5, for R6. Errors on at least two consumers. MCP connection events, including `failed`. Latency samples. Hook activity. Sunk-cost entries in more than one category.
- **Process declarations:**
  - the house process's seven stages;
  - a local process with neither Review nor Release;
  - a process with at least seven other stages;
  - stages named "REVIEW", "review" and "Code review";
  - off-script and unbucketed runs;
  - a stage with nothing observed;
  - a superseded item;
  - a valid but stale narrative, an invalid narrative, and a project with no runs.
- **An empty store,** for S5.
- **Captured baselines from the old views,** taken before each view's cut-over:
  - delta values for W12 and R8;
  - reference screenshots for W3.

The fixture store's builder belongs in the existing test helpers, so that seam 1 and the harness read the same data.
