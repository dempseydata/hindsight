# Build ledger: #177 flag bottleneck changes against the prior window on Where — branch night-shift/bottleneck-flags

Authority: push + tracker yes · End state: branch only · Baseline: 410 tests, 51 s; ui-test 67, 21 s

Order: #179 → #180 → #181 → #182 → #183 (#181–#183 serial: same lib, view and fixture builder).
Human-verified: #180–#183 (B28 screen walk in text, PNGs in local-data, per ADR-0049 §8). #183 B11 timed on the real store, figure only.
Contracts: ADR-0049. #179's ADR takes number 0050.

| Ticket | Status | Commit | Rounds | Suite | Notes |
| --- | --- | --- | --- | --- | --- |
| #179 | closed | (this commit) | 0 (one nit, orchestrator) | 410 tests, 48 s; ui-test 67 | ADR-0050 amends ADR-0045 §7; ADR-0045 pointer in its Status field; priorWin() consequence struck and marked superseded; nit: ADR-0050 names the reversed "computed in the browser" alternative |

## Owed
- #180–#183: the prescan's approximation found *full* at 28 days has model p50 about 1.9× its prior, so *slower* may show there. Not a gate (B15 is 14 days); expect it in B20 walks.

## Decisions
- #179: ADR-0045's pointer to ADR-0050 sits in its Status field, as ADR-0003 and ADR-0040 carry theirs — ADR? no
- #179: ADR-0045's "Alternatives rejected" left untouched (ticket forbids other edits); ADR-0050 names the reversal instead — ADR? no

## Blocked

## Nits
- #179: CONTEXT.md's "Prior window" entry cites only ADR-0045; still true, not updated.
