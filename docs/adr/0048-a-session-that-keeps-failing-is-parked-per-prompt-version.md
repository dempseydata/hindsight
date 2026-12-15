# ADR-0048: A session that keeps failing is parked per prompt version

**Date:** 2026-12-15 · **Status:** accepted · **Decides:** issue #116 · **Touches:** ADR-0003, ADR-0015, ADR-0016, ADR-0034

## Context

The nightly runs the what-pass over every selectable session, one `claude -p` call at a time, until the CLI reports a usage stop. ADR-0003 made the subscription's own limit the cap. Nothing bounded how often one session is retried. A part whose call fails every time (a rejected output, an empty reply, an extract that will not build) stayed `partial` and was paid for again every night (risk 14 in `docs/architecture.md`).

Issue #116 offered three options: document the API-key exposure (1), cap calls per run (2), or bound the retries of a part that keeps failing and mark it `lost` (3). Option 3 was chosen. Calls per run only matter on an API key, while repeated retries cost something on a subscription too.

The author's `analyze.log` was read before building (2026-12-15). 33 sessions had a part rejected three or more times, and up to eight. All 33 are now `done` under `what-v3`: the prompt change in ADR-0016 recovered them. A permanent `lost` after N failures would have written off those 33 sessions, about 5% of the store, just before the fix that rescued them.

## Decision

1. **Three failed runs in a row park a session.** A failed run is a gate rejection, an empty or failed call, or `ExtractionFailed`: the three places that used to mark a session `partial`. The count is kept per session (`sessions.fails`), together with the prompt version it was counted under (`sessions.fail_version`). The third failed run under the same `PROMPT_VERSION` sets status `failed`; the first two leave it `partial`, as before. `MAX_FAILS = 3`, a constant and not a setting.
2. **A limit pause never counts.** `LimitExhausted` leaves the count untouched (ADR-0003 stands: the limit is a designed pause, not a failure). A successful audit resets the count to 0.
3. **Parking is per prompt version.** At the start of the what-pass, every `failed` session whose `fail_version` is not the current `PROMPT_VERSION` goes back to `partial` for a fresh three tries. A transcript that grows does the same, through the existing invalidation (`invalidate_grown`).
4. **`failed` is a status of its own, not `lost`.** `lost` means nothing is left to read (ADR-0015). A `failed` session still has its records, and its calls fail. It is not selectable, and compaction holds it like `pending` and `partial` (ADR-0034), so the retry under a new prompt still has its records.
5. **The What view names it.** `/api/what` carries `fail: 1` for a parked session with no entry. The ledger shows a `failed` badge in the problem role, with "analysis failed 3 runs running — retried when the prompt changes or the session grows". The sessions card counts it as *analysis failed*, apart from *awaiting analysis*.

## Alternatives rejected

- **Option 3 as written: terminal `lost`.** It would have lost the 33 sessions above for good. It would also make `lost` mean two things the view cannot tell apart.
- **Park until a manual reset.** Simpler, but a prompt fix would need a hand step to take effect, and the fix is the usual way out (ADR-0016).
- **Option 2: a per-run call cap.** It guards metered API spend, which this operator does not have. A cap also stops healthy sessions behind failing ones. If API-key use ever matters, it can be added on top of this.
- **An environment variable for N.** Nothing here varies by machine. A constant keeps `docs/variables.md` unchanged.

## Consequences

- The wasted calls on a session that keeps failing are bounded at three per prompt version, plus three more each time its transcript grows.
- `ExtractionFailed` is counted under the prompt version too, although the extractor does not depend on it. An extractor fix therefore retries a parked session only on the next prompt bump or growth. This is accepted: extract failures are rare, and a grown transcript clears it.
- The schema gains two `sessions` columns, added idempotently ahead of the version gate. `user_version` stays at 13.
- The What view's contract gains the `fail` key (ADR-0047 §3), and the bundle is rebuilt with it.
