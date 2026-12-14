# ADR-0046: The dashboard direction is the category standard, in slate and cobalt with orange alerts

**Date:** 2026-12-14 · **Status:** accepted · **Decides:** issue #150, recording issue #128 (map #118, dashboards v2) · **Supersedes:** ADR-0007; ADR-0029 §1–2, §4–5 and §7, and its amendment on badges and header type · **Amends:** ADR-0017 (values only), ADR-0030 §9 · **Builds on:** ADR-0044

## Context

Map #118 redrew the dashboard as a full restyle. Issue #126 fixed what the new look must keep: the look may change, density and meaning may not. It asked for a new direction ADR that supersedes ADR-0007 and the look clauses of ADR-0029, and restates every carried rule, so that none lives only in a superseded record. ADR-0044 opened the UI to React, Tailwind and shadcn/ui and left the direction to issue #128.

Issue #128 chose the direction over three rounds with the operator, on 13 Dec 2026. Round 1 set the category standard (a polished shadcn/ui product dashboard) against Impeccable's assigned direction and a markets-pages direction, and the category standard won. Round 2 found round 1 tame. The operator showed a commercial dashboard kit as the bar, and a top-bar layout beat a dual rail. Round 3 compared five 60/30/10 palettes in both themes, and Slate / cobalt with orange alerts won. Every finalist met the density floor in a real render. The sketches and the palette generator are on the throwaway branch `prototype/128-direction` (`round2/r2b*`, `round3/p5-*`, `round3/gen_palettes.py`). They are reference, not code.

The palette left five gaps against what ADR-0029 had assigned: stage hues, record badges, the selection colour, badge fills and stat-card delta colours. They were settled with the operator on 14 Dec 2026, from rendered swatches, in the issue #150 session.

Munzner's nested model, applied in #128, puts every change here at the encoding layer. The win is a look and should be read as one.

## Decision

1. **Direction: the category standard, at product grade.** It is a polished product dashboard in the shadcn/ui idiom. The commercial kit the operator showed is named as inspiration only. No value, asset or screenshot comes from it (issue #131, decision 4; ADR-0044, Consequences).

2. **Shell.** A floating top bar carries:
   - the brand;
   - the view tabs, as a segmented control;
   - the window preset, as a segmented control with `clear`;
   - a ⌘K project finder;
   - the theme pin (auto / dark / light; ADR-0017's three states).

   Full-width floating panels sit below it, with nested inset wells for charts and tables. The project chips sit in the page header's filter strip. The How link's href stays relative (rule 9d).

3. **Richness.**
   - **One display numeral per view**, holding that view's key figure.
   - **A key-figures column** beside the header visual. On Where it holds the eight stat figures, each with its trend spark.
   - **A "now" marker** on each header visual.
   - **Diagonal hatching for every not-observed state:** pre-capture days, pending sessions, stages with nothing observed and superseded items. Hatching means "not observed", never "zero" and never "low".
   - **An insight strip** for the view's flagged exception. It may use only figures the page already shows, and every figure in it is computed from the data the view holds, never written in.

4. **Palette: Slate / cobalt, 60/30/10, in both themes.** These are the role values of `p5` in `gen_palettes.py`.

   | Role | Light | Dark |
   |---|---|---|
   | **60** `bg` / `bg2` | `#f4f6f9` / `#e8ecf1` | `#0d1118` / `#090c11` |
   | `panel` / `well` / `line` | `#ffffff` / `#f3f5f8` / `#e0e5ec` | `#131923` / `#0f141c` / `#252e3a` |
   | **Text** `ink` / `ink2` / `ink3` | `#131a26` / `#4a5566` / `#5c6878` | `#e8edf3` / `#aab4c2` / `#8d98a8` |
   | **30** `bar` / `bar-ink` / `bar-ink2` | `#1d2634` / `#f1f4f8` / `#a9b4c4` | `#253244` / `#eef2f7` / `#b3bfcf` |
   | `seg` | `#2b3546` | `#1a2433` |
   | series `s1`–`s4` | `#34527d` `#6f8fbd` `#a9bedb` `#c6cfdb` | `#6286bb` `#3f5b86` `#9fb7d8` `#c8d3e2` |
   | **10** `accent` / `accent-tint` / `on-accent` | `#2450d4` / `#e7edfc` / `#ffffff` | `#5f8dff` / `#1c2a4c` / `#07112b` |
   | `caution` / `caution-tint` | `#c2410c` / `#fff1e8` | `#ff8a4c` / `#33190c` |
   | `problem` / `problem-tint` | `#a3123f` / `#fbe9ef` | `#f0628f` / `#3a1221` |
   | `hatch` | `#8592a6` | `#6b7a8f` |

   - **Cobalt `accent` is for interaction and the current state only.** It never marks a record.
   - **`caution` is orange and is the alert colour.**
   - **`problem` is crimson**, moved from red so that it reads apart from the orange.
   - **`problem-tint` is the one value not in `p5`.** It was added here for the problem badge's fill.

5. **The gaps, settled.**
   - **Badges.** Each status badge is the role's colour on its tint, carrying its word:
     - `pending` uses `caution` on `caution-tint`;
     - `lost`, `refused` and the breakage tier use `problem` on `problem-tint`;
     - `now` uses `accent` on `accent-tint`.

     Record badges take a neutral chip: `ink2` text on `well`, with a `line` border. These are the project, continuation, subagent, ADR-count, `empty` and `trivial` badges, and Where's consumer type and sunk-cost category. The `informational` breakage badge takes the neutral chip too (amends ADR-0030 §9: there is no ok role, so the problem badge does not pair with blue). The cost ADR-0029's badge amendment accepted, record badges as accent surfaces, is withdrawn.
   - **Selection** is current state, so it takes the accent: an `accent-tint` fill with an `accent` rule, in the header visual only. ADR-0029 §8's selection amber is gone, and so is its touching rule.
   - **Stat-card deltas.** On the token and error cards a rise is `problem` and a fall is `ink2`. Every other delta is `ink2`, arrow only. There is no ok role and no good-news colour. Change worth acting on is the bottleneck flag's job (ADR-0045). `caution` never appears on a delta.
   - **Stage hues, by stage name.**
     - A declared stage named **Review** takes gold.
     - A declared stage named **Release** takes amber.
     - The match is the whole stage name, ignoring case.
     - Every other declared stage takes the blue ramp's steps 1–5 in declared order, skipping the two named stages and cycling past five.
     - Off-script and unbucketed marks take `stage-off`.

     | Stage hue | Light | Dark |
     |---|---|---|
     | ramp 1–5 | `#1c3b5f` `#244c7b` `#2c5d96` `#346fb2` `#4180c8` | `#bcd4f1` `#9abfea` `#78aae2` `#5795db` `#3982d5` |
     | Review (gold) | `#8a6d00` | `#d9bd4a` |
     | Release (amber) | `#b45309` | `#e8a04c` |
     | `stage-off` | `#5c6878` (`ink3`) | `#8d98a8` (`ink3`) |

     In the house process this reads: Ideate, Plan, Design and Build as ramp steps 1–4, Review gold, Release amber, and Learn as ramp step 5.

6. **Type.**
   - **Schibsted Grotesk** is used for UI and display text.
   - **JetBrains Mono** is used for figures and labels.

   Both are OFL. The font files are bundled with the build, with their licences, and nothing is fetched at runtime (ADR-0044, decision 4).

7. **Motion** (issues #131 and #144; ADR-0044, decision 7).
   - An animation ends on the exact stored value.
   - A gap never animates through zero. Gaps are fed as `null`.
   - **Under `prefers-reduced-motion`, nothing animates.** One global CSS rule handles it, plus `useReducedMotion` and Recharts' `"auto"`. The reason is data honesty: a figure that moves is a figure not yet true. The operator does not run reduced motion, so this costs them nothing and is kept for the rule's sake.
   - **The header reveal.** With motion on, only the header visual animates on load, in 400 ms or less, with `isAnimationActive="auto"`. Every other chart uses `false`. This amends #132's load-reveal point.

8. **Density floor, measured at rest** (issue #126; ADR-0044, decision 6). Measure at 1440 × 900 in a fresh browser context, with no interaction and all motion settled, in both themes:
   - What shows at least 3 ledger rows above the fold, the first at 697px or higher up the page;
   - Where's first card starts at 869px or higher;
   - How's Status sits at 314px or higher;
   - page heights are no greater than What 4468px and Where 6354px.

   The look may beat these figures and may not lose to them. What's first row reached about 696px in the sketch, so it is the figure to watch.

9. **Carried rules, restated.** These hold under the new look.

   a. **The spark system.**
      - All sparks share one 30-calendar-day axis, and each spark has its own peak.
      - A missing day is a gap, never zero.
      - An errors spark sits directly under each calls spark.
      - There are two sparks:
        - The **bar spark**, on table rows: per-day bars on the shared axis, with the pre-coverage region marked as not observed (hatching, under rule 3).
        - The **trend spark**, on stat cards: a line over the selected days in date order. Under a day-set selection it breaks between days that are not adjacent: one segment per run of adjacent days, a lone day drawn as a dot.
      - ADR-0030 §7 governs a trend spark's gaps:
        - days before the first synced day are a gap on every stat card;
        - on the three analysis cards, so is a day whose sessions are all pending;
        - elsewhere zero is zero.

   b. **Where's panel order, the honesty rules and the `048` judgements.** The panel order is: stat cards → consumer league → models and latency → MCP servers → CLI tools → sunk-cost ledger → hook activity. The honesty rules bind every panel. The `048` judgements carry: coverage gaps marked in the chart, the 5-call league floor, and the errors spark in the problem role. Their source is `background/tickets/048-where-view-the-styled-panel-dashboard.md` and its resolution.

   c. **The caution form rule.** Caution appears only as text, as a dashed border, or as a filled badge carrying its word. It never appears as a bare swatch. The rule now also covers the Release amber, which is close to caution in hue and luminance (contrast 1.03 light, 1.06 dark). A stage hue is a mark and never carries a status. Caution always carries its word.

   d. **Stage hues are marks only.** They appear as rules and dots, never as text, chart data or a status, and ink and status roles never key a stage.
      - **Assignment is by name and position (decision 5).** This replaces ADR-0007's assignment by position alone, so that Review and Release read the same in every project that declares them.
      - **Stage marks may share the blue family of the series and the accent.** They appear only on How, as non-text marks, and How draws no chart. A chart that ever shares a surface with stage marks must hold the two apart. This amends the old floor rule that data ink and identity hues never share a family.

   e. **The relative How-link href.** Whatever finds the How link must not depend on an absolute URL (ADR-0029, Consequences; `syncCtl()`'s heir in the bundle).

   f. **The density floor** (decision 8). A trim that beats it counts in the new look's favour, and no trim may lose to it.

   g. **The floor rules in `design/tokens.css`'s header** carry, with the changes above:
      - every colour renders through a token;
      - status text uses its role weight, and badge text uses its pair;
      - problem never pairs with a good-news green;
      - accent never carries body text or a large surface;
      - chart data ink uses the series tokens only;
      - stage hues carry identity only, as marks.

10. **`design/tokens.css` stays the only contract** (ADR-0044, decision 5). It is rewritten in place by the build, keeps its floor-rules header and feeds Tailwind's theme. This ADR does not change it. The root `DESIGN.md` stays derived from the built UI (ADR-0007 addendum, kept by #126).

## Contrast

| Pair | Need | Light | Dark |
|---|---|---|---|
| `ink` / `panel` | 4.5 | 17.45 | 14.98 |
| `ink2` / `panel` | 4.5 | 7.55 | 8.41 |
| `ink3` / `panel` | 4.5 | 5.67 | 6.04 |
| `ink3` / `well` | 4.5 | 5.19 | 6.32 |
| `bar-ink` / `bar` | 4.5 | 13.80 | 11.54 |
| `bar-ink2` / `bar` | 4.5 | 7.26 | 6.96 |
| `bar-ink2` / `seg` | 4.5 | 5.89 | 8.38 |
| `accent` / `panel` | 3 | 6.62 | 5.66 |
| `on-accent` / `accent` | 4.5 | 6.62 | 6.00 |
| `caution` / `panel` | 4.5 | 5.18 | 7.55 |
| `caution` / `caution-tint` | 4.5 | 4.69 | 7.00 |
| `problem` / `panel` | 4.5 | 7.73 | 5.75 |
| `problem` / `problem-tint` | 4.5 | 6.63 | 5.32 |
| `accent` / `accent-tint` (`now`) | 4.5 | 5.65 | 4.54 |
| `ink2` / `well` (record chip) | 4.5 | 6.91 | 8.81 |
| stage hues / `panel` (marks) | 3 | 4.08–11.41 | 4.47–11.61 |

The rows down to `problem` / `panel` are `gen_palettes.py --check` for `p5`, which reports no failures. The rest were computed the same way for the values added in decision 5. The stage-hue bar is 3:1, the non-text minimum. ADR-0007's 6.5:1 was a choice made for the old hues, not a requirement. The light ramp's lightest step, 4.08, would not meet it.

## Alternatives rejected

- **Impeccable's assigned direction (a survey-map world), and a markets-pages direction** lost to the category standard in round 1.
- **A dual-rail layout** lost to the top bar in round 2.
- **Four other palettes** lost to `p5` in round 3, as the operator's comparative judgement:
  - Slate / cobalt with an amber caution and a red problem (`p1`, which `p5` reworks);
  - Stone / petrol;
  - Graphite / violet;
  - Paper / navy with vermilion.
- **Stage hues: the sketches' seven unrelated hues** (two close to the status colours); **a retuned set of distinct hues**; **a violet ramp**, which the operator rejected because blue is the dashboard's main colour; and **Release in the caution orange**, which would put the alert colour on a stage that alerts nothing.
- **Assigning stage hues by position alone.** Gold and amber would then land on whatever stages sit fifth and sixth in a local process, so they would not mean Review and Release.
- **An ok role kept for record badges and good-news deltas.** `p5` has none. Adding one would bring a green that problem must never pair with, or would spend the accent on records.

## Consequences

- **ADR-0007 is superseded whole.** ADR-0029 is superseded in §1–2, §4–5 and §7, and in its amendment on record badges, hover lift and header type. Its §3 (How takes part of the grammar), §6 (two sparks, restated in 9a) and §8's caution half (restated in 9c) stand.
- **ADR-0017's mechanics stand:** the derived second set, the three-state toggle and one contract file. Its values are replaced by this ADR's table.
- **The build, issue #151, rewrites `design/tokens.css` from decisions 4 and 5.** The stage group grows from five tokens to a five-step ramp plus Review, Release and `stage-off`. `serve.py`'s positional `% 5` assignment becomes the name-then-position rule.
- **How's stage names now carry meaning for two names.** A local process that names a stage "Review" gets the gold whatever it means by it. That is accepted.
- **Vocabulary for the new elements is added to `CONTEXT.md`** under "Served UI": display numeral, key-figures column, now marker, hatching, insight strip and inset well. "Floating panel" is the card's new look, not a new term. "Card" stays.
- **Recorded elsewhere.** The reduced-motion deviation (decision 7) is also to be recorded in `PRODUCT.md` (on PR #149) and in the critique ignore file. Neither is in this change.
