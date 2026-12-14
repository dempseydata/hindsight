# Build ledger: #165 restyle the dashboard — branch night-shift/restyle-dashboard

Authority: push + tracker yes · End state: branch only · Baseline: 375 tests, 39 s

Order: #167 → #168 → #169 → #170 → #171 → #172 → #173. Human (skipped): #174 (waits on PR #149).
Human-verified (built, left open if unmet): #167 (S1 calibration against ADR-0029 on the real store, operator judges any miss).
Contracts: ADR-0047.

| Ticket | Status | Commit | Rounds | Suite | Notes |
| --- | --- | --- | --- | --- | --- |
| #167 | built, open for human check | (this commit) | 2 | 391 tests, 67 s | S1 calibration on the real store missed ADR-0029 (What 754/4753 vs 697/4468; Where 897/7787 vs 869/6354; How 303 vs 314); gates are fixture baselines per ADR-0047 §1 |

## Owed
- #169: S4 compares the breakage banner: build the store with `build_fixture_store(..., breakage=True)`; the measured `full` store has none, by design.
- #170: W2 asks for at least 3 ledger rows above the fold, but the old What shows 2 on the fixture store, so the relative gate is ≥ 2 (operator asked on #165). W3 reference screenshots of the old What must be taken before the cut-over; never commit them.

## Decisions
- #167: fixture store spans 184 days (90-day window plus its prior window) — ADR? no
- #167: pre-capture = March has transcript tokens only, OTel from 1 April — ADR? no
- #167: "first row" is the first ledger row, not the day heading; Where's figure is the league card's top — ADR? no
- #167: breakage row is opt-in on the builder (`breakage=False`), so the floor is never measured under a banner; launcher modes full, full-breakage, no-backlog, empty — ADR? no
- #167: Playwright pinned 1.64.1 (Chromium 1248) — ADR? no

## Blocked

## Nits
- #167: a SIGKILLed node leaves serve_fixture.py running (floor.mjs:22-29); exit on stdin EOF would fix it.
- #167: README regenerates baselines with `> baselines/*.json`, so a failed run truncates a frozen file; write to a temp file and rename.
- #167: floor.mjs:27 never kills the Python process if its first line is not a URL.
