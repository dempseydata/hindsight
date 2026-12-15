# ADR-0047: Restyle — build contracts fixed before the unattended build

**Date:** 2026-12-14 · **Status:** accepted · **Decides:** the decision sitting before the night-shift build of [#165](https://github.com/dempseydata/hindsight/issues/165) (tickets #167–#173) · **Amends:** ADR-0046 §8 (Where's floor target), ADR-0030 §1–3 (lapsed for the bundle) · **Builds on:** ADR-0044, ADR-0046

## Context

ADR-0044 and ADR-0046 fix the stack and the direction, and spec #165 slices the restyle into eight tickets. They leave open contracts that several tickets share: where the Node project, the harness and the committed bundle live; the URLs the bundle and its JSON answer on; the names of the new token roles; and which figures gate the density floor. A prescan also found that ADR-0029's hand-measured figures were taken on the operator's real store, which a synthetic fixture store cannot reproduce, and two places where standing ADRs disagree with the tickets. The operator settled each one before the build, so no implementer invents one alone.

## Decision

1. **Floor gates are old-view baselines.** #167 calibrates the harness once against ADR-0029's figures on the operator's real `local-data/hindsight.db`. That run is local; only its numbers are posted to #165, and nothing derived from it is committed. #167 then measures each old view on the synthetic fixture store and commits the figures as baselines. Each view ticket's floor gate is that the new view is no worse than its old view on the same store, at rest, in both themes and under reduced motion. ADR-0029's absolute figures are reported beside the gate, but they do not gate.
2. **Layout.** The Vite project lives in `ui/`. The floor harness is its own Node package in `harness/`, with its own exact pins and lockfile, and its Playwright is pinned to the version matching the cached Chromium. The built bundle is committed to `cli/app/`, beside `serve.py`. `node_modules/` is never tracked, and the built bundle always is.
3. **URLs.** One single-page app. Vite's `base` is `/app/` for good, as the asset path. `/app/`, `/what`, `/where` and `/how` each serve the one `index.html`, and the view is picked from the pathname. Until a view cuts over, its new form previews at `/app/<view>`. JSON is served at `/api/shell`, `/api/what`, `/api/where` and `/api/how?p=`. #173 keeps `/app/` as the asset path.
4. **Tokens.** The new roles take ADR-0046's names with no prefix (`--panel`, `--ink2`, `--stage-1` to `--stage-5`, `--stage-review` and so on). shadcn's semantic variables are aliased to them. `serve.py` inlines the live `design/tokens.css` at render time, as it does today. Tailwind's `@theme inline` needs only the names at build time. The contract test takes its fill/on pairs from ADR-0046's contrast table, as an explicit list.
5. **ADR-0030 §1–3 lapse for the bundle.** These are the exact nav markup, the `data-icon` placeholders and the `o-` class names. §4–8 and §10 carry, and so does the `/what#<sid>` session anchor (ADR-0023). Icons come from lucide (ISC, shadcn's default), and #173 retires `LICENSES/tabler-icons.txt`.
6. **The shell on How** shows the brand, the view tabs and the theme pin only. It has no window preset. The ⌘K finder navigates to `?p=<project>`, and How has no display numeral. ADR-0029 §3 stands.
7. **Where's floor target is the consumer league's top**, as ADR-0029 measured it and as #171 and R2 state. ADR-0046 §8's "first card" is amended to "consumer league".
8. **Delta parity.** #167 captures the old What's and old Where's deltas on the fixture store, for windows 7, 14, 28 and 90 and for a day-set selection. They are committed as JSON in the form `{direction, rounded %}` or `"—"`, never as rendered text, which the restyle changes.
9. **Harness server.** The harness serves the fixture store through a dev-only Python launcher. The launcher imports `test_helpers`, pins the time zone, isolates the house master, and calls `make_server`. `serve.py` gains no flags.

10. **S1 miss accepted; What's row gate is ≥ 2** (settled mid-shift, 14 Dec 2026). The real-store calibration did not reproduce ADR-0029's figures: What 754 / 4753 against 697 / 4468, Where 897 / 7787 against 869 / 6354, How 303 against 314. The operator accepted the miss and closed #167. On the fixture store the old What shows 2 ledger rows above the fold, so W2's "at least 3" becomes "at least 2", the old view's baseline, with no change to the fixture data.

The shift's conduct was also settled at the sitting:
- Scenarios tagged *screen* are walked with the Playwright MCP on the fixture store. They are evidence attached to the ticket comment, not gates.
- Impeccable `shape` is skipped per view, because ADR-0046 fixes the direction. The subtract-first motion review stays in the reviewer's brief.
- #174 is human, because it waits on PR #149.
- S17's licence review accepts MIT, ISC, BSD-2/3 and Apache-2.0. Any other licence stops the ticket.
- The shift pushes its branch and writes to the tracker. It leaves the work on `night-shift/restyle-dashboard`, unmerged, for the operator to see before it lands.

## Consequences

- The floor gate is reproducible and committable, but it is relative. A view that was already over ADR-0029's budget on the fixture store passes as long as it gets no worse. The absolute figures stay visible in the harness report for the operator to judge.
- Old-view baselines and delta values can only be captured while the old views exist. Once a view cuts over, they cannot be recaptured, so treat the files from #167 as frozen.
- `/app/` is permanent as the asset prefix, so #173's choice is settled as "alias".
- Token names are fixed once #173 removes `--o-*`. A rename after that touches every component.
