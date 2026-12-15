# Build ledger: #177 flag bottleneck changes against the prior window on Where — branch night-shift/bottleneck-flags

Authority: push + tracker yes · End state: branch only · Baseline: 410 tests, 51 s; ui-test 67, 21 s

Order: #179 → #180 → #181 → #182 → #183 (#181–#183 serial: same lib, view and fixture builder).
Human-verified: #180–#183 (B28 screen walk in text, PNGs in local-data, per ADR-0049 §8). #183 B11 timed on the real store, figure only.
Contracts: ADR-0049. #179's ADR takes number 0050.

| Ticket | Status | Commit | Rounds | Suite | Notes |
| --- | --- | --- | --- | --- | --- |

## Owed
- #180–#183: the prescan's approximation found *full* at 28 days has model p50 about 1.9× its prior, so *slower* may show there. Not a gate (B15 is 14 days); expect it in B20 walks.

## Decisions

## Blocked

## Nits
