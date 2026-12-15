# Critique ignore list

Deliberate ignores for the dashboard bundle (/what, /where, /how). Drop a finding
that matches an entry. Each entry names the source that makes it deliberate.

- **Reduced motion: nothing animates.** Under `prefers-reduced-motion` one global rule sets every animation and transition to zero, with no alternative motion. Deliberate, for data honesty: a figure that moves is a figure not yet true (ADR-0046 §7; PRODUCT.md, Capabilities and Constraints).
- **Side-tab / one-sided border on How's stage panels, run cards and Status.** The stage hue's left rule is the prescribed mark: stage hues appear only as rules and dots (ADR-0046 §9d).
- **Nested cards / inset wells** (Where's and What's numeral and key-figure cards inside the header panel). Full-width floating panels with nested inset wells are the direction (ADR-0046 §2, §3).
- **Flat type hierarchy** (h2 14px, h3/h4 12px, body 12–14px). Dense Operate UI under a density floor; weight and the mono label style separate roles. A larger scale costs rows above the fold (ADR-0046 §6, §8; ADR-0047 §1; #126).
- **Line length over 80ch** (Where's coverage line `#wcov`, page descriptions, panel subtitles). One visible global line by rule (ADR-0030 §4); wrapping to 75ch adds lines above the consumer league (ADR-0047 §7; #126).
- **Em-dash overuse.** The copy is factual, carried from the shipped views and their ADRs; meaning stays (#126), and factual copy is not rewritten without the operator.
- **Hero-metric pattern** (display numeral beside key figures). Prescribed: one display numeral per view and a key-figures column (ADR-0046 §3).
- **Sparklines.** They carry data on a shared 30-day axis, not decoration (ADR-0046 §9a; ticket 048).
- **Monospace for labels and figures.** Prescribed: JetBrains Mono for figures and labels (ADR-0046 §6).
- **Heatmap and token-chart days as individual tab stops.** The shipped interaction meets W13 step 4 as written: "Each column can be reached and selected" (background/design/restyle-scenarios.md); roving focus would be a new interaction, out of scope for the restyle (#165, Out of Scope).
- **Ledger and league rows with no disclosure chevron.** Shipped this way; hover and the pointer carry it. A chevron is added decoration and width in a dense row (#126; subtract first).
- **Desktop-only layout, fixed widths and sub-44px targets.** One user at a 1440 × 900 desktop with a mouse (PRODUCT.md, Users); larger targets cost density (#126).
- **Bundle over 500 kB.** Served from loopback to one user, never over a network; Recharts is the chosen chart library (#132, ADR-0044).
