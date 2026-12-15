# ADR-0049: Bottleneck flags — build contracts fixed before the unattended build

**Date:** 2026-12-15 · **Status:** accepted · **Decides:** the decision sitting before the night-shift build of [#177](https://github.com/dempseydata/hindsight/issues/177) (tickets #179–#183) · **Amends:** spec #177's token-source rule · **Builds on:** ADR-0045, ADR-0046, ADR-0047

## Context

Spec #177 and its scenarios (`background/design/bottleneck-flag-scenarios.md`, B1–B32) slice the bottleneck flags into five tickets. A prescan found one defect in the spec and several contracts that later tickets consume but no source fixes: the token-source rule, as written, counts the live source's last day as a boundary, and that day is always the store's last day, so tokens would read *no baseline* in every window. The operator settled each one before the build, so no implementer invents one alone.

## Decision

1. **Token-source change.** A boundary is a token source's first day after the store's first day, or a source's last day before the store's last day. Tokens read *no baseline* when such a boundary falls inside the prior or current window. This replaces the spec's "any boundary other than the store's first day".
2. **The payload field.** `/api/where`'s coverage block gains `cov.src_span: {<source>: [first_day, last_day]}`, beside the existing `cov.span`. `cov.src` is unchanged. Nothing else is added (ADR-0047 §3).
3. **The insight strip is view-level.** One strip sits between Where's header and the consumer league, built from `Badge` with What's `role="note"` and `aria-label="insight"`. `Flagged` is left unchanged. A panel holding a flagged row gets no dashed border; the row carries the badge.
4. **Test hooks.** A flagged row or card carries `data-flag="<word>"`, its prior figure carries `data-was`, and the strip is found by `aria-label="insight"`. Unflagged rows carry neither attribute.
5. **Wording.** A ratio reads to one decimal with a trailing `.0` dropped (*2× errors*, *2.5× failures*). A non-zero MCP failure flag reads *N× failures*. Thresholds are judged on raw values; a token flag's displayed percent is `delta()`'s, as the card shows it.
6. **Empty store.** With no synced day there is nothing to compare: no strip and no *no baseline* line (B27).
7. **Cache-read toggle.** The flags store's cache-read plant lifts the display numeral past +50% with cache reads shown, and leaves it under +50% with them hidden (B5, B21).
8. **Screen evidence.** A ticket's closing comment describes the screen walk in text. PNGs taken from the fixture store stay in the ignored `local-data/`; the operator attaches them if wanted. B28 does not hold a ticket open.
9. **Real-store timing (B11).** The shift times `where_data` read-only on the operator's `local-data` store and posts only the seconds and byte growth.

The shift's conduct was also settled at the sitting:
- The *flags* store is selected as `full-breakage` is: an argument to `harness/serve_fixture.py` and an option on `build_fixture_store`. The *full* store stays byte-identical, since ADR-0047 freezes its baselines.
- If *full* at 14 days trips a rule (B15), the finding is recorded and the ticket is blocked; neither the thresholds nor *full* move.
- The shift pushes its branch and writes to the tracker. It leaves the work on `night-shift/bottleneck-flags`, unmerged. #179's amending ADR lands first on the branch, by commit order.

## Consequences

- `cov.src_span` is a public JSON contract once pushed; renaming it later touches the server, the bundle and the server suite.
- `data-flag` and `data-was` are the UI tests' contract for every signal; a later signal reuses them.
- A token source that interleaves (a stray session of an old source after a new one starts) extends that source's last day and can silence tokens across more windows than the switch itself. Accepted; the month-of-use review (ADR-0045 §8) can revisit it.
