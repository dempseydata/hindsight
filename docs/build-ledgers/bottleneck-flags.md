# Build ledger: #177 flag bottleneck changes against the prior window on Where — branch night-shift/bottleneck-flags

Authority: push + tracker yes · End state: branch only · Baseline: 410 tests, 51 s; ui-test 67, 21 s

Order: #179 → #180 → #181 → #182 → #183 (#181–#183 serial: same lib, view and fixture builder).
Human-verified: #180–#183 (B28 screen walk in text, PNGs in local-data, per ADR-0049 §8). #183 B11 timed on the real store, figure only.
Contracts: ADR-0049. #179's ADR takes number 0050.

| Ticket | Status | Commit | Rounds | Suite | Notes |
| --- | --- | --- | --- | --- | --- |
| #183 | closed | (this commit) | 1 | 412 tests, 59 s; ui-test 100, 31 s | round 1: unflagged cards keep `w-40` and gain no wrapper (spec: unflagged rows gain nothing), *was N* beside the numeral, three nits; B11 on the real store (read-only): where_data 3.67 s → 3.71–3.77 s, new query 0.062–0.065 s warm, +115 bytes; *full* +81 bytes; finding: real store reads tokens *no baseline* at 7/14/28/90 days (raw source's last day 13 days before the store's last) |
| #182 | closed | (this commit) | 1 (nits) | 410 tests, 55 s; ui-test 95, 31 s | review clean; nit round: strip label "Reliability" (the panel title, as other entries use), test title, `modelPrior` → `otelPrior`; owed OTEL line now names model latency and MCP failures; floor 512 / 2214; *full* byte-identical |
| #181 | closed | (this commit) | 1 | 410 tests, 48 s; ui-test 91, 30 s | round 1: *was N* moved beside the current p50 (story 29); zero prior p50 gives no flag; models() null-prototype maps; five nits; floor 512 / 2214; *full* byte-identical; *full* at 28 days flags opus-5 1.91× and sonnet-5 1.88× slower (not a gate) |
| #180 | closed | (this commit) | 1 (nits) | 410 tests, 52 s; ui-test 82, 27 s | review clean; floor /where on *full* 512 / 2214 (gate 897 / 3223); *full* flags nothing at 7/14/28/90; nit round added the B26 dark-badge test and named the Calls type; screenshots in local-data/180-error-flags-{light,dark}.png |
| #179 | closed | (this commit) | 0 (one nit, orchestrator) | 410 tests, 48 s; ui-test 67 | ADR-0050 amends ADR-0045 §7; ADR-0045 pointer in its Status field; priorWin() consequence struck and marked superseded; nit: ADR-0050 names the reversed "computed in the browser" alternative |

## Owed
- #182: add "MCP failures" to the OTEL-coverage reason's line (it names only "model latency" after #181).
- #181, #182, #183: reuse #180's rule module in ui/src/lib/where.ts (constants beside the error ones), `noBaseline()`, the view-level `Insight` strip, `data-flag`/`data-was`, the *flags* store (`FLAG_PLANTS`, `flags=` on build_fixture_store, `flags` arg to serve_fixture.py) and harness/flags.test.mjs (lib) + harness/where.test.mjs (UI). Strip entries read `<Panel> · <row> · <now> · was <prior>`; no-baseline lines name all four signals.
- #180–#183: the prescan's approximation found *full* at 28 days has model p50 about 1.9× its prior, so *slower* may show there. Not a gate (B15 is 14 days); expect it in B20 walks.

## Decisions
- #179: ADR-0045's pointer to ADR-0050 sits in its Status field, as ADR-0003 and ADR-0040 carry theirs — ADR? no
- #179: ADR-0045's "Alternatives rejected" left untouched (ticket forbids other edits); ADR-0050 names the reversal instead — ADR? no
- #180: error rate is errors / calls, with unpaired calls counted in calls — ADR? no (easy to reverse; ADR-0045 §3 says only "error rate")
- #180: rates shown to one decimal, trailing .0 dropped (17.5%, 20%) — ADR? no
- #180: *no baseline* uses the neutral chip badge; the strip's border is dashed caution only when it holds a flag — ADR? no
- #180: category-chip state lifted into Where() so the strip sees the league's rows — ADR? no
- #180: planted consumers are new `skill` rows so no other panel moves — ADR? no
- #180: ui/src/lib/where.ts imports `./filter.ts`; ui/tsconfig.json gains allowImportingTsExtensions, for Node's type-stripping — ADR? no

- #181: a zero prior p50 gives no latency flag, matching the token rule's zero prior — ADR? no
- #181: the OTEL reason's line names only the signals it silences ("model latency"; #182 adds MCP failures) — ADR? no
- #181: MCP rows read `server/tool` in the strip; badge in the name cell, *was N* in the p50 cell — ADR? no
- #181: latency plants are new consumers in the flags store (`docs/lookup`, `make`, `nm-samples`, `nm-unpaired`, `bench`, 90-day `docs/search`); opus-5 api durations doubled from 08-18 in the flags store only — ADR? no

- #182: MCP failure plants on atlas sessions, current failures split across 08-20 and 08-27 so the 7-day view stays flat; at 28 days ledger, vault and nm-flaky read *new failures* on the flags store — ADR? no
- #182: strip entries use the Panel title ("Reliability" for connections), not the inner h3 — ADR? no

- #183: the store's first and last day for ADR-0049 §1 are `cov.span` (the token rows' own span), not the shell's range — ADR? no (follows ADR-0049's Context)
- #183: a source boundary on the prior window's first day counts as inside — ADR? no
- #183: the token badge shows delta()'s text ("-55%" with a hyphen) beside the delta; *was N* beside the numeral or card figure — ADR? no
- #183: token plants are uniform factors on api_request from 08-18 in the flags store; at 28 days cache read (+55%) and the numeral (+51%) also flag there (not a gate) — ADR? no
- #183: cli/test_substrate.py's where_data comparison drops `src_span` keys, which provenance changes; every other field still compared — ADR? no
- #183: the B11 timing used the live store (read-only, sqlite `mode=ro`), because local-data/ holds only old-schema backups that where_data can't read — ADR? no

## Blocked

## Nits
- #183: on the real store tokens read *no baseline* in every window until the stray raw-source day ages out (about 13 more days at 14-day windows); ADR-0049's Consequences accepted this case, and ADR-0045 §8's month-of-use review may revisit it.
- #182: `nm-closes` (the disconnect-only plant) also carries `connected` events; disconnects alone produce no row.
- #181: with no OTEL capture at all, the no-baseline line still reads "prior window starts before OTEL coverage".
- #181: a current p50 of 0 ms flags *faster*.
- #181: an MCP server or tool name containing `/` or `|` could share a key with another.
- #181: no automated test asserts the *full* store is byte-identical; reviewers checked it by hand.
- #180: B25 step 2 untested: on the flags store the league top moves +66 px for a 54 px strip (the extra 12 is `main`'s gap).
- #180: undated rows count in the current window only, so they can lift the current error rate; ADR-0030 §8 accepts the same for the cards.
- #180: the `Insight` strip copies `Flagged`'s border classes rather than sharing them.
- #180: `priorWin` throws if `tTo` is null (pre-existing, outside the diff).
- #179: CONTEXT.md's "Prior window" entry cites only ADR-0045; still true, not updated.
