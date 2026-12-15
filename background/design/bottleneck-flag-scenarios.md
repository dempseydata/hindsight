# Test scenarios: flag bottleneck changes against the prior window on Where

**Source:** spec [#177](https://github.com/dempseydata/hindsight/issues/177), its 41 user stories and its Testing Decisions. Map #118, *To build*. Rules from ADR-0045 §3–5, with §7 amended by #177 (flags computed in the bundle).
**Total scenarios:** 32.
**Coverage:** happy paths, threshold edges, the no-baseline states, density, cost and the record. Security adds nothing new here (see Coverage notes).

## How each scenario is checked

| Tag | What runs the check |
|---|---|
| **unit** | `node:test` over the bundle's Where lib, imported directly, with Node stripping the types (seam 1; prior art: the filter-helper tests). |
| **code** | The stdlib unit tests in `cli/` (seam 2; prior art: the `where_data` shape tests). |
| **UI test** | A Playwright test against the served bundle on a fixture store (seam 3; prior art: the restyled Where's UI tests and the floor harness). This is the repeatable gate. |
| **screen** | An agent walks the scenario with the `playwright` MCP and screenshots. This is acceptance evidence for a human reviewer, not a gate (ADR-0047 §10). |
| **review** | A person reads a diff or a record. |

## Common setup

- **Viewport:** 1440 × 900, a fresh browser context per measurement.
- **Data:** the synthetic fixture stores under Test data, never real session data. This repo is public, so screenshots come from them alone.
- **Windows on the fixture store** (last synced day 2026-08-31, first 2026-03-01, OTEL and the token-source change both from 2026-04-01):

  | Preset | Current window | Prior window | Baseline? |
  |---|---|---|---|
  | 7 | 08-25 – 08-31 | 08-18 – 08-24 | yes |
  | 14 (default) | 08-18 – 08-31 | 08-04 – 08-17 | yes |
  | 28 | 08-04 – 08-31 | 07-07 – 08-03 | yes |
  | 90 | 06-03 – 08-31 | 03-05 – 06-02 | none for model latency and MCP failures (pre-OTEL); none for tokens (crosses the source change); yes for tool errors and tool latency |
  | all | everything | — | none |

- **Unit scenarios** run the rule functions on literal figures, and the panel functions on a small hand-made Where blob. They never start a browser.

---

## Rules (unit)

### B1. Errors: the rate and step thresholds at their edges
**Tests:** stories 1, 2, 4 · **Check:** unit · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Prior 3 errors / 30 calls, current 6 / 30. | Flag: rate 2×, +3. Word *2× errors*, current 20%, prior 10%. |
| 2 | Prior 3 / 30, current 5 / 25 (rate 2×, only +2). | No flag. |
| 3 | Prior 4 / 40, current 7 / 40 (+3, rate 1.75×). | No flag. |
| 4 | As step 1, but 19 calls in the prior window. | No flag. |
| 5 | As step 1, but 19 calls in the current window. | No flag. |
| 6 | Prior 1 / 30, current 2 / 30. | No flag (a ratio alone never flags). |

### B2. Errors: from zero reads *new errors*
**Tests:** story 3 · **Check:** unit · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Prior 0 / 25, current 3 / 25. | Flag, word *new errors*, prior 0%. No ratio anywhere in the value. |
| 2 | Prior 0 / 25, current 2 / 25. | No flag. |
| 3 | Prior 0 / 19, current 5 / 25. | No flag: the floor holds for the zero case too. |

### B3. Latency: slower and faster at their edges
**Tests:** stories 8–11 · **Check:** unit · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | p50 100 ms → 150 ms, 30 samples each. | Flag *slower*, was 100 ms. |
| 2 | 100 → 149 ms. | No flag. |
| 3 | 100 → 67 ms. | Flag *faster*. |
| 4 | 100 → 68 ms. | No flag. |
| 5 | Step 1 with 29 samples in either window. | No flag. |
| 6 | p50 unchanged, p95 tripled. | No flag. |

### B4. Latency: unpaired calls are not samples
**Tests:** story 12 · **Check:** unit · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | A tool with 40 calls in each window, of which 15 in the prior have no duration. | Prior has 25 samples, so no flag, however far p50 moved. |
| 2 | The same tool's p50 shown on its row. | Unchanged from today: unpaired calls neither count nor move it. |

### B5. Tokens: ±50% on the card's own figure
**Tests:** stories 13, 14, 17 · **Check:** unit · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | A token card: prior 1.0M, current 1.5M. | Flag *+50%*, was 1.0M. |
| 2 | Prior 1.0M, current 1.49M. | No flag. |
| 3 | Prior 1.0M, current 0.5M. | Flag *−50%*. |
| 4 | Prior 0, current 1.0M. | No flag; the delta reads "—" as today. |
| 5 | The cache-read card swings +80% while the numeral, with the cache-read toggle on, moves +20%. | The cache-read card flags; the numeral does not. |
| 6 | Any card under steps 1–4. | Its `delta()` value equals today's for the same figures. |

### B6. MCP failures: rate and step, no floor, `disconnected` ignored
**Tests:** stories 18–20 · **Check:** unit · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Server: prior 2 `failed`, current 5. | Flag (2.5×, +3). |
| 2 | Prior 2, current 4. | No flag (+2). |
| 3 | Prior 0, current 3. | Flag *new failures*. |
| 4 | Prior 0, current 2. | No flag. |
| 5 | Step 3 plus 40 `disconnected` events in the current window only. | Same result as step 3: `disconnected` never counts. |

### B7. Every no-baseline reason, and which signals it silences
**Tests:** stories 22–27 · **Check:** unit · **Priority:** Critical

| Step | Selection | Expected result |
|---|---|---|
| 1 | A day set. | All four signals: *day set selected*. No flag from any rule. |
| 2 | *all*. | All four: *all selected*. |
| 3 | A range whose prior starts before the first synced day. | All four: *prior window starts before the first synced day*. |
| 4 | A range whose prior starts before OTEL coverage, after the first synced day. | Model latency and MCP failures only: *before OTEL coverage*. Tool errors and MCP/CLI tool latency still evaluated. |
| 5 | A range whose prior or current window holds a token-source boundary (not the store's first day). | Tokens only: *crosses a token-source change*. |
| 6 | A range with a full prior window and no boundary. | No reason at all, so an empty strip means compared and unchanged. |

### B8. One prior window for cards and flags
**Tests:** story 34 · **Check:** unit · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | For presets 7, 14, 28 and 90, read the prior window the cards use and the one each flag used. | The same days, from the one prior-window function. |
| 2 | Look for a second prior-window computation in the lib. | There is none. |

### B9. Flags follow the selection
**Tests:** stories 7, 14, 33 · **Check:** unit · **Priority:** High
**Preconditions:** a hand-made blob in which consumer A's error rise is all in project *atlas*.

| Step | Action | Expected result |
|---|---|---|
| 1 | No project chip. | A is flagged. |
| 2 | Chip *ember* only. | A is not flagged (and not on the strip). |
| 3 | A's category switched off. | A is neither in the league nor flagged nor on the strip. |
| 4 | Toggle cache-read. | Token flags are re-judged on the toggled figures (B5 step 5). |

---

## Server (code)

### B10. `/api/where` carries each token source's span
**Tests:** stories 16, 37; Implementation Decisions (Server) · **Check:** code · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the coverage block of `where_data` on the full fixture store. | Each token source with its first and last day: one source ending 2026-03-31, one starting 2026-04-01. |
| 2 | On a store with a single source. | One entry, no boundary inside the range. |
| 3 | On the empty store. | No sources, no error. |
| 4 | `/api/where` is still `where_data` as JSON. | The existing equality test passes. |

### B11. The payload and time cost
**Tests:** stories 36, 37 · **Check:** code + review · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Compare `/api/where`'s size on the full fixture store before and after. | It grows by no more than a few hundred bytes, all in the coverage block. |
| 2 | Time the new query on the author's store, warm (local only; only the figure is posted to the ticket). | Under 0.1 s added. |
| 3 | Read the diff. | No flag logic and no new endpoint on the server. |

---

## Where, on the flags fixture store (UI test unless marked)

### B12. Each flag renders on its row, in the caution form
**Tests:** stories 5, 8, 9, 18, 21, 28, 29 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the *flags* store, default 14-day window.

| Step | Action | Expected result |
|---|---|---|
| 1 | Find consumer A's league row. | A caution badge reading its error word, and *was N%* beside the current rate. |
| 2 | Find consumer B's league row. | Badge *new errors*, *was 0%*. |
| 3 | Find the slowed MCP tool under its server, the faster CLI tool, and the slowed model. | Badges *slower*, *faster*, *slower*, each with *was N ms*. |
| 4 | Find the output-token card. | Caution form with *+N%* and *was N*. |
| 5 | Find the two flagged servers in the connections panel. | *new failures* on one, *2.5× failures* on the other, each with *was N*. |
| 6 | Read every badge's computed colour and text. | Caution role on its tint, always with a word; no bare swatch. |

### B13. Near-misses render exactly as unflagged rows
**Tests:** stories 2, 4, 10, 30 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the *flags* store, 14 days.

| Step | Action | Expected result |
|---|---|---|
| 1 | Find the planted near-miss rows: 1→2 errors, 0→2 errors, 19-call prior, 29-sample slow tool, +40% input tokens, 1→2 failures. | None has a badge or a *was* figure. |
| 2 | Compare each near-miss row's markup and box with the same row on the plain fixture store. | Same structure and height. |

### B14. The insight strip summarises the flags in panel order
**Tests:** stories 31, 32 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the strip on the *flags* store, 14 days. | One entry per flagged row: stat cards, then league, models and latency, MCP, CLI, connections. |
| 2 | Check each figure in the strip. | Each appears on the page, on that row. |
| 3 | Count the entries. | Equal to the number of flagged rows from B12. |

### B15. No flags, no strip, no space
**Tests:** stories 27, 30, 35 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the plain *full* store, 14 days (no planted change).

| Step | Action | Expected result |
|---|---|---|
| 1 | Load Where. | No badge, no *was*, no strip, no *no baseline* line. |
| 2 | Run the floor harness. | The consumer league's top and the page height match Where's committed baseline, in both themes and under reduced motion. |

### B16. A day set: no baseline
**Tests:** story 22 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | On the *flags* store, select two non-adjacent days in the header visual. | Every flag disappears. |
| 2 | Read the strip. | One line: *no baseline* — day set selected, naming all four signals. |

### B17. *all*: no baseline
**Tests:** story 23 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Choose *all*. | No flag; the strip says *no baseline* — all selected. |

### B18. A prior window before the first synced day
**Tests:** story 24 · **Check:** UI test · **Priority:** High
**Preconditions:** a saved filter with no preset and the range 2026-03-05 – 2026-03-20 (prior from 2026-02-18).

| Step | Action | Expected result |
|---|---|---|
| 1 | Load Where with that filter restored. | No flag; the strip says *no baseline* — prior window starts before the first synced day. |
| 2 | Read the stat cards. | Deltas read "—", as today. |

### B19. The 90-day window: OTEL and token source silence only their signals
**Tests:** stories 16, 25, 26 · **Check:** UI test · **Priority:** Critical
**Preconditions:** the *flags* store also carries a tool-error rise between 03-05 – 06-02 and 06-03 – 08-31.

| Step | Action | Expected result |
|---|---|---|
| 1 | Choose 90. | Two *no baseline* lines: model latency and MCP failures (before OTEL coverage); tokens (crosses a token-source change). |
| 2 | Look at the league. | The tool-error flag still shows: transcript-fed signals keep their baseline. |
| 3 | Look at the model rows, connections panel and token cards. | No flags. |

### B20. Changing the selection re-judges every flag
**Tests:** stories 33, 36 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | From 14, switch to 7, then back to 14. | Flags match each window's planted changes; returning to 14 restores B12 exactly. |
| 2 | Toggle project chip *ember*. | Consumer A's flag goes (its rise is in *atlas*), and so does its strip entry. |
| 3 | Switch A's category chip off. | A leaves the league and the strip. |
| 4 | Watch the network during steps 1–3. | No request is made. |

### B21. Cache-read toggle re-judges token flags
**Tests:** story 14 · **Check:** UI test · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Toggle hide-cache-reads on the *flags* store. | The numeral's flag follows its toggled figure; the four token cards are unchanged. |

### B22. A flagged consumer's error list is one click away
**Tests:** story 5 · **Check:** UI test · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Open consumer A's error list from its flagged row. | The ADR-0027 list opens as before, grouped by error line. |

### B23. Display floors unchanged
**Tests:** story 6 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | On the *flags* store, compare the set of league rows and tail rows with the same selection before the build. | Identical: the 5-call display floor is untouched. |

### B24. Delta parity
**Tests:** stories 17, 34 · **Check:** UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | Run the delta-parity test against the committed baselines for 7, 14, 28, 90 and a day set. | Passes unchanged. |

### B25. Density with flags on
**Tests:** stories 29, 30, 35 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Measure each flagged row's height against the same row unflagged. | No taller (the *was* figure fits in the row). |
| 2 | Measure the consumer league's top on the *flags* store. | Higher by no more than the insight strip's own height, which is the only added element above it. |

### B26. Both themes and reduced motion
**Tests:** story 28 · **Check:** UI test · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Repeat B12 steps 1 and 6 in the dark theme. | Same badges, caution role, AA contrast. |
| 2 | Repeat under reduced motion. | No animation on any flag or the strip. |

### B27. No console error and no off-loopback request
**Tests:** story 36 · **Check:** UI test · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Load Where on the *flags*, *full* and *empty* stores. | No console error; no request leaves loopback. |
| 2 | On the empty store. | No flag, no *no baseline* line, no error (there is no window to compare). |

### B28. Walkthrough evidence
**Tests:** stories 28–32 · **Check:** screen · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Walk B12, B14, B16 and B19 with the `playwright` MCP on the *flags* store, both themes. | Screenshots attached to the ticket comment. Synthetic data only. |

---

## Record and maintenance (review / unit)

### B29. Thresholds live in one place and match ADR-0045
**Tests:** stories 39, 38 · **Check:** review + unit · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the lib's threshold constants. | 2×, +3, 20 calls; 1.5× / 0.67×, 30 samples; ±50%; 2×, +3, no floor. One definition each. |
| 2 | The B1–B6 edge tests reference those constants' values literally, not the constants. | A changed constant fails a test. |

### B30. The amending ADR lands first
**Tests:** stories 40, 41; Further Notes (Order) · **Check:** review · **Priority:** High

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the new ADR. | It amends ADR-0045 §7 and its `priorWin()` consequence, says what changed (#169's lib seam; the browser-side filter model), and leaves §1–6 and §8 untouched. |
| 2 | Read ADR-0045. | It carries a one-line pointer to the amendment. |
| 3 | Check merge order. | The ADR merges before any flag-building change. |

### B31. No figure tuned at build
**Tests:** ADR-0045 §8 · **Check:** review · **Priority:** Medium

| Step | Action | Expected result |
|---|---|---|
| 1 | Read the diff and its history. | No threshold differs from ADR-0045 §3 at any commit. |

### B32. The suites and plugin validation pass
**Tests:** Testing Decisions · **Check:** code + UI test · **Priority:** Critical

| Step | Action | Expected result |
|---|---|---|
| 1 | `cd cli && python3 -m unittest`. | Passes. |
| 2 | The harness's `ui-test`. | Passes, including the new unit tests. |
| 3 | `claude plugin validate`. | Passes (the root `CLAUDE.md` warning is expected). |

---

## Coverage matrix

| Requirement (spec story or decision) | Happy path | Edge cases | Error / no-baseline | Notes |
|---|---|---|---|---|
| Errors (1–7) | B1, B2, B12 | B1 steps 2–6, B2 steps 2–3, B13 | — | Zero-prior is the common case (ADR-0045). |
| Latency (8–12) | B3, B12 | B3 steps 2, 4–6, B4, B13 | — | |
| Tokens (13–17) | B5, B12 | B5 steps 2, 4–6, B21 | B19 | |
| MCP failures (18–21) | B6, B12 | B6 steps 2, 4–5, B13 | B19 | |
| No baseline (22–27) | B7 step 6, B15 | B19 | B7, B16, B17, B18, B27 | Per-signal reasons are the subtle case. |
| Form and density (28–35) | B12, B14 | B13, B25, B26 | B15 | B15 is the density gate. |
| Selection (33, 34) | B9, B20 | B21 | — | |
| Cost (36, 37) | B11 | B20 step 4 | — | |
| Maintenance and record (38–41) | B29, B30 | — | — | |
| Server field | B10 | B10 steps 2–3 | B10 step 3 | |
| Suites | B32 | — | — | |

### Coverage notes
- **Security adds nothing.** The flags compute in the browser from data `/api/where` already serves; no endpoint, input or write is added. The existing loopback, rebound-Host and read-only tests stand. B27 repeats the loopback check.
- **Performance is covered only as cost.** B11 caps the server's added time and payload; B20 step 4 checks that a filter change makes no request. Browser compute time is not gated: the rules run over the rows the panels already aggregate.
- **Cross-browser is not covered,** as for the restyle: one viewport, Playwright's Chromium.
- **Screen scenarios are evidence, not gates** (ADR-0047 §10).

## Test data requirements

All synthetic, built by the existing test helpers so seams 2 and 3 read the same data.

- **The existing stores** — *full*, *no-backlog*, *empty* — unchanged. *full* must flag nothing at 14 days (B15). If its periodic data already trips a rule, that is a finding to record before the build, not a threshold to move.
- **A new *flags* store variant** of the full store, with planted changes between 08-04 – 08-17 (prior) and 08-18 – 08-31 (current):
  - **Errors:** consumer A doubles its errors with +3 or more and ≥20 calls in each window, all in project *atlas*; consumer B goes 0 → 3 with ≥20 calls; near-misses at 1 → 2, 0 → 2, and a doubling with 19 prior calls.
  - **Latency:** one MCP tool and one model at ≥1.5× p50, one CLI tool at ≤0.67×, all with ≥30 samples; a near-miss at 1.5× with 29 samples; one tool whose prior has enough calls but too few paired durations (B4).
  - **Tokens:** output tokens +60%; input +40%; cache reads +80% while the four-part total stays under +50% with the toggle on (B21).
  - **MCP connections:** one server 0 → 3 `failed`, one 2 → 5, a near-miss 1 → 2, and many `disconnected` events in the current window only.
  - **A 90-day contrast:** a tool-error rise between 03-05 – 06-02 and 06-03 – 08-31 that meets the error rule (B19).
  - Planted rows must not move any other panel's figure across a 7-day boundary in a way that makes B20's expectations ambiguous; the builder's docstring lists each planted row and the window it fires in.
- **A hand-made Where blob** for the unit scenarios (B7–B9), small enough to read in the test, with two projects and two categories.
- **A saved filter** with no preset and the range 2026-03-05 – 2026-03-20 (B18).
- **The committed delta-parity baselines**, unchanged (B24).
