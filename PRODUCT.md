# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One user: the operator, a solo builder running a skill-heavy Claude Code setup across several projects. They open the views on demand at a 1440 × 900 desktop, in either theme, to look something up, not to monitor. Use is light: 55 view requests over four days in early December 2026, then none for a week. The public repo's README screenshots are a by-product, not an audience the look serves.

## Product Purpose

Hindsight is local observability over Claude Code history. Each view answers one question: **What** (what did I do, session by session), **Where** (where did my tokens go, and through which tooling) and **How** (how did I get here in a project, and where am I deviating from the declared process). Everything else in a view is summary and trend. Success means the view's question reads at the fold, and any flagged exception is obvious without hunting for it.

## Positioning

It is built from transcripts and telemetry already on the machine, with no account and no upload. It is honest about what it does not know: unknown is never shown as zero, a coverage gap is shown as a gap, and a pruned transcript is counted as *text not captured*. It sets the operator's declared process beside the trail of what actually happened.

## Operating Context

Opened through `/hindsight:ops open` or a browser bookmark at `127.0.0.1:8321`. The server starts at login. The views are read alongside Claude Code sessions and the project's own record (tickets, ADRs). Refresh is a browser reload.

## Capabilities and Constraints

- Read-only, bound to localhost, with a stdlib Python server. The UI is React, Tailwind and shadcn/ui, built on the development side and committed as a bundle (ADR-0044). Nothing is fetched at runtime.
- `design/tokens.css` is the only styling contract. No colour or spacing value is hard-coded in a component.
- Ticket 126 freezes content and meaning: every shipped element, the order of Where's panels, the spark system (gaps are never drawn as zero), the 5-call league floor, shaded coverage gaps, the amber/caution form rule and the stage-hue rules (marks only, assigned by name, then position: Review gold, Release amber, the blue ramp for the rest; ADR-0046 §5).
- A density floor is measured at 1440 × 900, at rest, in both themes and under reduced motion (ADR-0047 §1, §7, §10). Each view gates on being no worse than its old view's baseline on the synthetic fixture store (`harness/baselines/floor.json`): What's first ledger row, at least 2 ledger rows above the fold, and page height; Where's consumer league top (not its first card) and page height; How's Status top. ADR-0029's hand-measured figures are reported beside the gate, not gating.
- Motion ends on the exact stored value, does nothing under reduced motion, and never animates a gap through zero.
- Deliberate deviation: under `prefers-reduced-motion` nothing animates, with no alternative motion, for data honesty — a figure that moves is not yet true (ADR-0046 §7; also in the critique ignore file).
- Action is the exception. The triggers are an analysis backlog, a tool erroring more than before, a large token swing, a latency shift and a repeated process deviation. Baseline flags for these are not built yet, so the look must leave room for a flagged row.

## Brand Commitments

The direction is the category standard in Slate / cobalt with orange alerts (ADR-0046): cobalt marks interaction and current state only, caution is orange, problem is crimson. The old look ("The Indigo Deck", ADR-0007) is superseded. The rule that the ok pole is never green and red pairs with blue is open to change, as long as status colours pass colour-vision checks.

## Evidence on Hand

Real data stays in the local store and never enters the repo. Prototypes and screenshots use synthetic data with realistic shapes: consumer names, token counts in the millions, p50/p95 latencies in milliseconds, sessions per day across several projects.

## Product Principles

- Unknown is never zero.
- Density serves look-up. A restyle that costs rows above the fold has failed.
- Every element carries meaning. Decoration that displaces data is out.
- Exceptions are flagged, not hunted for.

## Accessibility & Inclusion

Both themes, with a three-state theme pin. Status is never carried by hue alone and must pass colour-vision checks. Under reduced motion the final state renders at once.
