# ADR-0050: Bottleneck flags are computed in the bundle, beside the one prior window

**Date:** 2026-12-15 · **Status:** accepted · **Decides:** spec [#177](https://github.com/dempseydata/hindsight/issues/177), ticket #179 · **Amends:** ADR-0045 §7 and its consequence that `priorWin()` is retired · **Builds on:** ADR-0045, ADR-0047, ADR-0049

## Context

ADR-0045 §7 put the prior window and every bottleneck flag in `where_data` on the server, and retired the browser's `priorWin()`. It gave two reasons. The browser had no test seam, so a flag computed there could not be tested. And two prior-window definitions, one on the server and one in the browser, could disagree, so the stat cards and the flags would mean different things by "prior".

Both reasons have lapsed since ADR-0045 was written, because the restyle (spec #165) rebuilt the dashboard as a bundle.

1. **The browser now has a test seam.** #169 ported the filter helpers into the bundle's lib (`ui/src/lib/filter.ts`) and unit-tests them directly under `node:test`. `priorWin()` lives there now, tested, and a flag rule written beside it can be tested the same way.
2. **Every Where panel is now shaped in the browser.** Each panel is filtered by window, day set, project chips and the cache-read toggle, none of which `where_data` sees. A flag computed on the server would judge rows the page does not render. To match them, the bundle would have to send the selection back on every filter change, and the server would have to aggregate figures the page already holds a second time. That is a second definition of the panels, which is the disagreement §7 set out to prevent, moved to a new place.

## Decision

1. **The flags are computed in the bundle.** The operator decided this at spec #177 on 15 Dec 2026. The four flag rules run in the bundle's Where lib, after the same filtering that shapes each panel, so a flag judges exactly the rows the page renders.
2. **The filter lib's prior-window function stays the single definition of "before".** `priorWin()` in `ui/src/lib/filter.ts` is shared by the stat cards and every flag. It is not retired, and no second prior window is built on the server.
3. **`where_data` does not grow the prior window or flag fields.** The only server addition for the flags is the token-source span ADR-0049 §2 fixes.
4. **The rest of ADR-0045 stands.** §1–6 and §8, including §3's thresholds, are unchanged. ADR-0045 carries a pointer to this record, and its consequence that `priorWin()` is retired is marked superseded.

## Consequences

- The flag rules are pure functions in the bundle's Where lib, tested under `node:test` like the filter helpers. The server suite tests only the new coverage field.
- The stat cards and the flags read one prior window, so they cannot disagree about "prior", which was §7's aim.
- `delta()`'s arithmetic is unchanged, so the delta-parity baselines (ADR-0047 §8) keep passing.
- ADR-0045's rejected alternative "flags computed in the browser" is reversed by this record, for the reasons above.
- A filter change recomputes the flags in the browser and makes no request.
- The MCP server's tools (ADR-0043) still gain no flags, and now could not reuse them from the query layer. That question stays open on the map, as ADR-0045 left it.
