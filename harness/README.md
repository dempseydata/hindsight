# Floor harness

Development-side Playwright check for the dashboard views (ADR-0047 §1–2, §8–9; spec #165, seam 2). It is not part of the plugin and stays outside `python3 -m unittest`.

## Run it

```
cd harness && npm ci && npm run floor -- /what
```

Give any routes after `--`. Without `--url`, the harness serves the synthetic fixture store (`cli/test_helpers.py`) through `serve_fixture.py`. With `--url http://127.0.0.1:PORT`, it measures a server that is already running, such as `python3 cli/serve.py --port PORT` over a real store. Never commit what a real-store run prints.

Each route is measured four times: light and dark, each with motion on and with reduced motion emulated. Every measurement uses a fresh browser context at 1440 × 900, with no interaction, after fonts load and finite animations finish. The output is JSON on stdout:

| Field | Meaning |
|---|---|
| `firstRowTop`, `rowsAboveFold` | What: the first ledger row's top, and the rows wholly above 900px |
| `top` | Where: the consumer league card's top. How: the Status panel's top |
| `pageHeight` | the document's scroll height |
| `offLoopback` | every request to a host other than loopback; empty is the pass |
| `animations`, `stable` | reduced motion only: `getAnimations()` count, and whether two screenshots a second apart match (compared in memory, never written) |

The bundle renders after its JSON arrives, so each measurement first waits for the view's first `FLOOR` selector. The figures come from the selectors in `FLOOR` in `floor.mjs`, keyed by the route's last path segment, so `/how?p=x` reads as `how`. A restyled view keeps those selectors or adds its own there.

`python3 harness/serve_fixture.py [full|full-breakage|flags|no-backlog|empty]` serves one of the stores on its own and prints its URL, for walking a scenario by hand. `full` has no open breakage, so the floor is measured without a transient banner; `full-breakage` is the same store with one open breakage, for walking the banner (S4). `flags` is the same store with the bottleneck-flag plants (`FLAG_PLANTS` in `cli/test_helpers.py`); `full` is unchanged by them.

## UI tests

```
cd harness && npm ci && npm run ui-test
```

Node's own test runner (`node --test`), so no test framework is added. `filter.test.mjs` checks the filter helpers ported into the bundle (`ui/src/lib/filter.ts`) against worked examples; Node strips their types. `flags.test.mjs` checks the bottleneck-flag rules, the no-baseline reasons and the league's flags in the bundle's Where lib (`ui/src/lib/where.ts`) on literal figures and a hand-made blob (spec #177, seam 1). `ui.test.mjs` drives the bundle's shell at `/app/` on the fixture stores (`full-breakage` and `empty`, each served by `serve_fixture.py`): S2, S5–S10 and the filter state carried between views, How's `?p=` included. Rebuild the bundle first (`cd ui && npm run build`); the tests read the committed `cli/app/`. They stay outside `python3 -m unittest`.

`what.test.mjs` drives the restyled What at `/what` (ticket #170) on the `full`, `no-backlog` and `empty` stores: W1's harness checks, W3–W13 and the session anchor. W12 compares its deltas with `baselines/deltas.json`, read through `deltas.mjs`'s `readDeltas`, which reads the old cards and the bundle's alike.

`where.test.mjs` drives the restyled Where at `/where` (ticket #171) on the `full` and `empty` stores: R2–R9, the header chart's day selection, hide cache reads, and the assertions the old Where's HTML tests made. R8 compares its deltas with the same baseline. Its bottleneck-flag tests (B12–B23) also serve the `flags` store.

`how.test.mjs` drives the restyled How at `/how` (ticket #172) on the `full` and `empty` stores: H1, H2, H5–H7, the shell's How mode (ADR-0047 §6), the finder's `?p=` and the off-script drill (#194), carrying the assertions the old How's HTML tests made.

## Baselines

Captured once from the old views on the fixture store, before any view cuts over. Treat them as frozen (ADR-0047, Consequences).

- `baselines/floor.json`: `npm run -s floor -- /what /where /how > baselines/floor.json`. A view ticket's floor gate is new ≤ old on the same store.
- `baselines/deltas.json`: `npm run -s deltas > baselines/deltas.json`. The stat-card deltas of the old What and Where for windows 7, 14, 28 and 90 and for the day set in `daySet`, each `{direction, pct}` or `"—"` (W12, R8).

Playwright is pinned exactly to 1.64.1, the release whose Chromium (build 1248) is cached, so no browser is downloaded.
