# ADR-0045: Bottleneck flags compare a row with its prior window, under fixed floors set before the data was read

**Date:** 2026-12-14 · **Status:** accepted; §7 and its `priorWin()` consequence amended by ADR-0050 (2026-12-15: flags computed in the bundle) · **Decides:** issue #147 (map #118, dashboards v2) · **Touches:** ADR-0015, ADR-0026, ADR-0027, ADR-0029 §8

## Context

The requirements sheets (issue #146, `background/design/requirements-sheets.md`) found that the operator acts on the Where view only for bottlenecks: a tool erroring more than before, a large token swing, a latency shift either way. In the blind rating, 6 of 19 cards would have been *act* with a baseline, and none of them was *act* as rendered. Each states a level, but the trigger is a change against before. Only the stat cards compare with a prior window, and only as window totals. ADR-0026's one *act* row was an error share, and its action was the error list ADR-0027 then built in the league row.

The prior window is computed in the browser today (`priorWin()`, `cli/assets/chrome.js`), which has no test seam.

The store was measured for this ticket on 2026-12-13 (a throwaway script; only these figures are recorded):

- At the default 14-day window, 20 of 50 consumer rows above the 5-call floor had no errors in the prior window. A rate ratio is infinite for every one of them that errors now.
- MCP tool p50 latency reached 50× its prior value on rows just above the 5-call floor. Model p50 was stable (0.46–1.28× at 7 days).
- The 30-day token total read +300% against a prior window that crosses a change of token source and holds 12 days with no tokens.
- MCP `disconnected` events are routine, about as frequent as `connected`. `failed` is the signal.

ADR-0026 rejected setting floors after seeing the result. The thresholds below were set first; the measurements were used only as a check that they neither flag everything nor can never fire. At the default window, the error and latency rules flag one or two rows.

## Decision

1. **Four signals.** Per-consumer tool errors, latency, tokens and MCP connection failures. The awaiting-analysis backlog is a level trigger, not a change, and gets no flag.
2. **The baseline is the prior window**, the definition the stat cards already use: the equal-length run of days ending where the selection starts. No longer history.
3. **The rules.**

   | Signal | Grain | Flags when | Sample floor (each window) |
   |---|---|---|---|
   | Errors | error rate per league consumer | rate ≥ 2× prior **and** ≥ 3 more errors than prior | ≥ 20 calls |
   | Latency | p50 per model, MCP tool and CLI tool | ≥ 1.5× or ≤ 0.67× prior, worded *slower* / *faster* | ≥ 30 samples |
   | Tokens | stat-card totals only | change ≥ ±50% | the card's own |
   | MCP failures | `failed` connections per server | ≥ 2× prior **and** ≥ 3 more than prior | none |

   A change from zero to at least the absolute step reads **new errors** / **new failures**, never a ratio. p95 drives no flag: it is too jumpy on small samples. No per-consumer token flag: once a card is flagged, the day chart and the league answer "which day, which consumer". The floors are for flagging only; the league's 5-call display floor is unchanged.
4. **No prior window, no flag, said aloud.** For a day-set selection, *all*, a prior window before the first synced day, or before OTEL coverage for an OTEL-fed signal, nothing is flagged and the insight strip reads *no baseline* with the reason. A token flag is also withheld when the prior window crosses a token-source change. An empty strip therefore always means *compared, nothing changed* (ADR-0015's unknown-never-zero rule, applied to flags).
5. **On the row, plus the insight strip.** A flag sits on its row or card in the caution form (ADR-0029 §8, carried into the direction ADR): text weight, a dashed border, or a badge carrying its word, never a bare swatch. A flagged row shows its prior figure (*12% · was 3%*); unflagged rows are unchanged, so density is unchanged. The strip summarises the flagged rows using only figures the page now shows. No new panel, and no error trend panel (ADR-0027 consequences).
6. **The errors-by-consumer view is the league row's error list** (ADR-0027). The error flag marks that row. Nothing new is built for it.
7. **One prior-window definition, on the server.** `where_data` computes the prior window and every flag at a tested seam (ADR-0027 §4). The stat cards read the prior window from it, and `priorWin()` in the browser is retired, so cards and flags cannot disagree about what "prior" means.
8. **Thresholds are not tuned at build.** After a month of use, the record says whether any flag fired and whether the operator acted on it. That is the evidence for changing a number.

## Alternatives rejected

- **A longer history as baseline.** Steadier, but a second comparison idea on one page. OTEL signals do not reach back far enough, and the dropped so-what view's two-baseline design (preceding plus history) is not revived for a flag.
- **A ratio alone.** It is infinite on the common zero-prior row, and it flags a 1→2 error change.
- **A "what changed" panel.** A new surface, and the error trend panel ADR-0027 ruled out by another name.
- **Statistical thresholds (z-scores, control limits).** Too few windows per row to estimate a spread, and a figure the operator cannot check by eye.
- **Flags computed in the browser.** No test seam. It also leaves two definitions of the prior window.

## Consequences

- One build ticket, blocked by the restyle build, so the flags are styled once in the new caution form.
- ~~`where_data` grows the prior window and the flag fields. `chrome.js` loses `priorWin()` and `delta()`'s own arithmetic.~~ Superseded by ADR-0050: the flags are computed in the bundle, and `priorWin()` stays as the one prior-window definition.
- The insight strip from the direction ADR gains its first content and its *no baseline* state.
- The MCP server's tools (ADR-0043, issue #125) do not gain flags. Whether they share the query layer stays open on the map.
