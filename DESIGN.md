---
name: Hindsight
description: Local observability over Claude Code history, served as a dense tool dashboard in slate and cobalt.
colors:
  bg: "#0d1118"
  bg2: "#090c11"
  panel: "#131923"
  well: "#0f141c"
  line: "#252e3a"
  ink: "#e8edf3"
  ink2: "#aab4c2"
  ink3: "#8d98a8"
  bar: "#253244"
  bar-ink: "#eef2f7"
  bar-ink2: "#b3bfcf"
  seg: "#1a2433"
  s1: "#6286bb"
  s2: "#3f5b86"
  s3: "#9fb7d8"
  s4: "#c8d3e2"
  accent: "#5f8dff"
  accent-tint: "#1c2a4c"
  on-accent: "#07112b"
  caution: "#ff8a4c"
  caution-tint: "#33190c"
  problem: "#f0628f"
  problem-tint: "#3a1221"
  hatch: "#6b7a8f"
  stage-1: "#bcd4f1"
  stage-2: "#9abfea"
  stage-3: "#78aae2"
  stage-4: "#5795db"
  stage-5: "#3982d5"
  stage-review: "#d9bd4a"
  stage-release: "#e8a04c"
  stage-off: "#8d98a8"
typography:
  display:
    fontFamily: "JetBrains Mono Variable, ui-monospace, monospace"
    fontSize: "3rem"
    fontWeight: 600
    lineHeight: 1
    fontFeature: "tnum"
  figure:
    fontFamily: "JetBrains Mono Variable, ui-monospace, monospace"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.25
    fontFeature: "tnum"
  title:
    fontFamily: "Schibsted Grotesk Variable, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.43
  body:
    fontFamily: "Schibsted Grotesk Variable, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.43
  caption:
    fontFamily: "Schibsted Grotesk Variable, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.33
  label:
    fontFamily: "JetBrains Mono Variable, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.33
rounded:
  sm: "4.8px"
  md: "6.4px"
  lg: "8px"
spacing:
  xs: "2px"
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
components:
  top-bar:
    backgroundColor: "{colors.bar}"
    textColor: "{colors.bar-ink}"
    rounded: "{rounded.lg}"
    padding: "8px 16px"
  segment:
    backgroundColor: "{colors.seg}"
    textColor: "{colors.bar-ink2}"
    rounded: "{rounded.md}"
    padding: "4px 10px"
  segment-current:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.md}"
  card:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "12px 16px"
  inset-well:
    backgroundColor: "{colors.well}"
    rounded: "{rounded.md}"
    padding: "8px"
  stat-figure:
    backgroundColor: "{colors.well}"
    textColor: "{colors.ink}"
    typography: "{typography.figure}"
    rounded: "{rounded.md}"
    padding: "4px 12px"
  display-numeral:
    backgroundColor: "{colors.well}"
    textColor: "{colors.ink}"
    typography: "{typography.display}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
  chip:
    backgroundColor: "{colors.well}"
    textColor: "{colors.ink2}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "2px 8px"
  chip-pressed:
    backgroundColor: "{colors.accent-tint}"
    textColor: "{colors.accent}"
  badge-chip:
    backgroundColor: "{colors.well}"
    textColor: "{colors.ink2}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  badge-caution:
    backgroundColor: "{colors.caution-tint}"
    textColor: "{colors.caution}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  badge-problem:
    backgroundColor: "{colors.problem-tint}"
    textColor: "{colors.problem}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  badge-now:
    backgroundColor: "{colors.accent-tint}"
    textColor: "{colors.accent}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  finder:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    width: "28rem"
---

# Design System: Hindsight

## Overview

**Creative North Star: "The Category Standard"**

Hindsight looks like a polished product dashboard in the shadcn/ui idiom, built at product grade and then held to a tool's density (ADR-0046 §1). The bar is the category, not a novel world: a floating slate top bar, full-width cards beneath it, inset wells for every chart and table, at most one display numeral per view (none on How), and a key-figures column beside the header visual. The look carries no metaphor of its own, so the data's honesty rules can carry the identity: gaps stay gaps, hatching means not observed, and the one alert colour always says its word.

The palette is a 60/30/10 split. Slate grounds and cards take the 60, the slate bar and its segmented controls the 30, and cobalt the 10, spent only on interaction and the current state. Orange is the single alert colour; crimson is the problem role, moved off red so it reads apart from the orange. There is no green and no ok role. Type is a two-face system: Schibsted Grotesk for interface prose, JetBrains Mono for every figure and label. Motion is a single opacity reveal on the header visual; every other chart is drawn at its value from the first frame. ADR-0007's look was superseded by ADR-0046.

**Key Characteristics:**
- Floating top bar (brand, view tabs, window preset, ⌘K finder, theme pin) over flat full-width cards.
- At most one display numeral per view (none on How); a key-figures column of stat figures, each with its trend spark.
- Inset wells hold every chart and table; cards are flat with a 1px line border.
- Cobalt for interaction and current state only; orange caution always carries its word; crimson problem; no green.
- Diagonal hatching for every not-observed state, never for zero.
- Two themes, one contract: `design/tokens.css` is the only place a value lives.

## Colors

A cool slate field with a single cobalt voice and one orange alarm; two themes share every role, and only values change between them (dark is the `:root` base, light arrives by system preference or the `data-theme` pin).

### Primary
- **Cobalt** (`accent` #5f8dff dark / #2450d4 light): the current view tab, the pressed window preset, a pressed chip's text and rule, the selected heatmap day's stroke, the now marker, links and inline code in a ledger title. Never body text, never a large surface, never a record.
- **Cobalt Tint** (`accent-tint` #1c2a4c / #e7edfc): the fill behind a pressed chip, a selected day, the finder's highlighted option and the `now` badge.
- **On Cobalt** (`on-accent` #07112b / #ffffff): text on a filled cobalt segment.

### Secondary
- **Slate Bar** (`bar` #253244 / #1d2634): the top bar, in both themes a dark band. `bar-ink` (#eef2f7 / #f1f4f8) for the brand and hovered controls, `bar-ink2` (#b3bfcf / #a9b4c4) for resting controls.
- **Segment** (`seg` #1a2433 / #2b3546): the recessed track of the view tabs, the window preset, the finder trigger and the theme pin.

### Tertiary
- **Alert Orange** (`caution` #ff8a4c / #c2410c, on `caution-tint` #33190c / #fff1e8): the flagged-exception form (dashed border, insight strip badge), the onset marker, the `pending` badge, a stale narrative and an invalid declaration. Always with its word.
- **Crimson** (`problem` #f0628f / #a3123f, on `problem-tint` #3a1221 / #fbe9ef): errors in tables and the errors spark, a rising cost delta, the `lost` and `refused` badges, the problem breakage tier.

### Neutral
- **Ground** (`bg` #0d1118 / #f4f6f9) and **Deep Ground** (`bg2` #090c11 / #e8ecf1): the page; `bg` at 60% also dims the page behind the finder.
- **Card** (`panel` #131923 / #ffffff): every card, popover and the finder.
- **Inset Well** (`well` #0f141c / #f3f5f8): chart and table wells, stat figures, table heads, ledger day rows, chips.
- **Rule** (`line` #252e3a / #e0e5ec): every 1px border and row divider; the empty heatmap level.
- **Ink ramp** (`ink` #e8edf3 / #131a26, `ink2` #aab4c2 / #4a5566, `ink3` #8d98a8 / #5c6878): primary text, secondary text and labels, tertiary column heads and axis text. All three clear 4.5:1 on `panel` and `well` in both themes.
- **Series** (`s1`–`s4`, dark #6286bb #3f5b86 #9fb7d8 #c8d3e2 / light #34527d #6f8fbd #a9bedb #c6cfdb): chart data ink only. `s1` draws every spark and the heatmap's four levels (at 25/50/75/100%); `s1`–`s4` stack the token chart's input, output, cache-create and cache-read.
- **Hatch** (`hatch` #6b7a8f / #8592a6): the ink of `--hatch-fill`, a 135° repeating stripe (1.5px line in a 4px period).
- **Stage hues** (`stage-1`–`stage-5` a blue ramp, `stage-review` gold #d9bd4a / #8a6d00, `stage-release` amber #e8a04c / #b45309, `stage-off` = `ink3`): How's stage identity marks. Review and Release match the whole stage name, ignoring case; other declared stages take ramp steps in declared order, cycling past five.

### Named Rules
**The Cobalt Means Now Rule.** The accent marks interaction and the current state only: current tab, pressed control, selected day, now marker, focus ring. It never marks a record, never carries body text, never fills a large surface.

**The Caution Says Its Word Rule.** Caution appears only as text, as a dashed border, or as a filled badge carrying its word, never as a bare swatch. The rule covers `stage-release` too, which sits within 1.06:1 of caution.

**The No Good News Rule.** Problem never pairs with green, and there is no ok role. A record badge is the neutral chip; a delta that is not a rising cost is `ink2`, arrow only; caution never appears on a delta.

**The Series Ink Rule.** Chart data ink comes from `s1`–`s4` and, for errors, `problem`. Status and stage roles never draw data.

**The Stage Mark Rule.** Stage hues carry identity only, as marks (a 3px left rule on a stage panel or run card), never as text, chart data or a status; ink and status roles never key a stage.

**The Hatching Rule.** Hatching means not observed (pre-capture days, pending sessions, a stage with nothing observed, a superseded item), never zero and never low.

## Typography

**Display / Body Font:** Schibsted Grotesk Variable (fallback `system-ui, sans-serif`), a compact grotesk with enough character to keep dense prose readable at 12–14px.
**Label / Mono Font:** JetBrains Mono Variable (fallback `ui-monospace, monospace`), for every figure, label, badge, chip, date and code token. Both faces are OFL and bundled through Fontsource; nothing is fetched at runtime.

There is no sans display size: the largest type on any view is a mono figure. Tabular numerals on every stat figure and numeric table column.

### Hierarchy
- **Display** (JetBrains Mono 600, 3rem, line-height 1, tabular): the display numeral, one per view, inside the key-figures block.
- **Figure** (JetBrains Mono 600, 1.125rem on What, 1rem on Where's eight-figure grid, tabular): stat figures in the key-figures column; Where's measured medians at 0.875rem.
- **Title** (Schibsted 600, 0.875rem, with a 16px Lucide icon in `ink2`): card headings and the brand.
- **Body** (Schibsted 400, 0.875rem): ledger titles, insight strip, How narrative, breakage banner.
- **Caption** (Schibsted 400, 0.75rem, `ink2`): sub-lines under titles, the filter-strip note, the page description.
- **Label** (JetBrains Mono 400, 0.75rem, uppercase for stat heads and table/ledger column heads; lowercase for badges, chips, dates and the synced line): `ink2` on stat heads, `ink3` on table heads.

## Layout

A single centred column capped at 80rem (1280px) with 16px side padding; the top bar shares the cap and floats 8px from the viewport top (sticky). Cards stack full-width with a 12px gap. Inside a card, the head is 16px horizontal and 10–12px vertical; bodies are inset wells with 8px padding or edge-to-edge tables with 12px cell padding (6px vertical).

The header visual is a row: the display numeral (14rem on What, 13rem on Where), the inset well holding the heatmap or token chart (flexible, scrolls horizontally, scrolled to the newest day), and the key-figures column (16rem of three stacked figures on What; a 32rem 2×4 grid of eight on Where). How lays out a 16rem aside of stage panels beside the runs column from the `md` breakpoint (768px) and stacks below it.

Rhythm is Tailwind's 4px step, used at 2, 6, 8, 12 and 16px; 6px is the gap between chips and between key figures. The density floor (ADR-0046 §8; PRODUCT.md) is measured at 1440 × 900, at rest, in both themes, and no change may lose to it.

## Elevation & Depth

Flat by default, lifted only where something floats. Cards and wells carry no shadow: depth inside the page is tonal (`bg` → `panel` → `well`) plus a 1px `line` border.

**Shadow Vocabulary** (Tailwind's offsets, drawn in the `shadow` role, `#0000001a` in both themes):
- **Top bar** (`shadow-md`: `0 4px 6px -1px var(--shadow), 0 2px 4px -2px var(--shadow)`): the sticky floating bar.
- **Popovers and finder** (`shadow-lg`: `0 10px 15px -3px var(--shadow), 0 4px 6px -4px var(--shadow)`): the help popovers and the ⌘K dialog, whose backdrop dims the page with `bg` at 60%.

**The Floating Few Rule.** Only the top bar, popovers and the finder cast shadows; a card never does, and a card's state is shown by its border, never by lift.

## Shapes

One radius, `--radius` 8px, with shadcn's derived scale: `lg` 8px on cards, the top bar, the finder and popovers; `md` 6.4px on wells, stat figures, chips, segmented tracks and their segments, and How's stage panels; `sm` 4.8px on badges and the breakage tier tag. Heatmap cells are 12px squares at a 2px corner on a 14px pitch.

Borders are 1px `line` everywhere. State changes the border's colour or dash, never its weight: `accent` when pressed, `ink3` on hover, dashed `caution` for a flagged exception, dashed `line` for a stage with nothing observed or a gone project's chip. The one heavier rule is the 3px stage-hue left rule on How.

## Components

### Top Bar
*The floating command strip.* `bar` ground, `rounded-lg`, 8px × 16px padding, `shadow-md`, sticky 8px from the top, 14px text in `bar-ink`. Left to right: the brand (title weight), the view tabs, the window preset (What and Where only), then at the right the ⌘K finder trigger and the theme pin. How shows only the brand, tabs, finder and theme pin.

### Segmented Controls (view tabs, window preset)
A `seg` track with 2px inset padding, `rounded-md`. Segments rest in `bar-ink2`, hover to `bar-ink`, and the current or pressed segment fills `accent` with `on-accent` text (`aria-current="page"` for tabs, `aria-pressed` for presets). Tabs carry a 16px Lucide icon and are links, since reload is the refresh. Preset labels are mono 12px (`7 14 28 90 all`) with a trailing unpressed `clear`.

### Theme Pin and Finder Trigger
`seg`-filled buttons in the bar, `bar-ink2` resting, `bar-ink` on hover. The pin cycles system → light → dark with a Monitor, Sun or Moon icon and the label `theme: <state>`; the finder trigger shows a search icon and a `⌘K` key cap.

### Finder (⌘K)
A native modal `<dialog>`: `panel`, 1px `line`, `rounded-lg`, `shadow-lg`, 28rem wide, 6rem from the top, backdrop `bg` at 60%. A borderless mono combobox over a listbox of mono options; the highlighted option takes `accent-tint` with `accent` text. Esc, focus trap and focus return come from the platform.

### Filter Strip
A card holding the project chips and a caption line. **Chips** are mono 12px, `well` with a 1px `line` border, `rounded-md`, 2px × 8px; hover lifts the border to `ink3`; pressed takes `accent-tint` fill, `accent` border and text. A hidden project's chip is dashed with an eye-off icon. "show hidden" is an `accent` text button underlined on hover.

### Cards (floating panels)
*The chassis that holds data.* `panel`, 1px `line`, `rounded-lg`, flat. Head: title with icon, an `ink2` caption sub-line, actions and a help button (`ink2`, hover `ink`) opening a `shadow-lg` popover at the right. Body: an inset well or an edge-to-edge table.

### Inset Well
The recessed `well` surface (`rounded-md`, 8px padding) inside a card that holds the heatmap, the token chart or a table head. Part of the card, not a chassis.

### Display Numeral and Key Figures
The display numeral is a `well` block with a 1px `line` border: an uppercase mono label row with its delta at the right, the 3rem figure, an `ink2` caption, then a 32px trend spark at the foot. Key figures repeat it compactly (label, figure, optional dimension) with a 24px trend spark to the right. On What the four are buttons forming the radio group that keys the heatmap: hover `ink3` border, pressed `accent` border. On Where they are static.

### Badge
Mono 12px, line-height 20px, `rounded-sm`, 0 × 6px, never wrapping. Exactly four kinds: **chip** (record: `ink2` on `well`, 1px `line`), **caution** (`pending`, the flag word), **problem** (`lost`, `refused`, the problem breakage tier), **now** (`accent` on `accent-tint`). Each status badge carries its word.

### Sparks and Delta
The **trend spark** is an `s1` line (1.5px) over a 15% `s1` fill, its own peak, gaps fed as null so the line breaks; a lone day is a 2px dot. The **bar spark** is per-day `s1` bars on the shared 30-day axis, 120px × 14px, with a 6px `problem` errors spark beneath when there are errors, a 1px minimum bar for any non-zero day, and the pre-coverage region overlaid with `--hatch-fill` at 60%. The **delta** is a rounded percent with an up or down arrow (none at 0%) in `ink2`; only a rising cost (Where's token and error figures) turns `problem`.

### Heatmap (What header visual)
Week columns, Monday at top, newest at right. Cells fill `line` at zero and `s1` at 25/50/75/100% of the window's own peak; days not yet observed and the days before capture are hatched. A selected day takes a 1.5px `accent` stroke (an empty selected day fills `accent-tint`); focus shows a 2px `ink` stroke. The **now marker** is a 1.5px `accent` rule after the last column with a mono `now` tag on `accent-tint`.

### Token Chart (Where header visual)
Stacked daily bars in `s1`–`s4`, drawn without animation inside a horizontally scrolling well; a selected day takes an `accent-tint` column with a 2px `accent` underline. The now marker is a 2px `accent` left rule with the same `now` tag.

### Flagged-Exception Form and Insight Strip
A flagged card swaps its 1px `line` border for a dashed `caution` border and gains, at its foot, an **insight strip**: a dashed `caution` top rule, a caution badge with the word, and a computed body sentence in `ink`. The **onset marker** is a dashed (2 2) `caution` rule on the header visual with a mono `onset` label. With no flag there is no form and no space held.

### Ledger (What)
A card with a `well` column head (mono uppercase `ink3`), day rows as `well` mono `ink2` bands with a `line` top rule, and session rows divided by `line`. The project sits in a record badge; pending entries show a hatched bar rather than an empty count; a refused session expands to its raw text in mono.

### Tables and League (Where)
12px text, `well` head row in mono uppercase `ink3`, `line` row dividers, numeric columns right-aligned in tabular mono, a missing value an em dash, errors in `problem` and a zero error in `ink3`. League rows are disclosure rows that hover to `well` and open to a `well` detail block.

### Stage Panels and Runs (How)
*The chassis that marks stage identity.* Stage panels are `panel` blocks, 1px `line`, `rounded-md`, with a 3px stage-hue left rule; a stage with nothing observed goes dashed and shows a hatched swatch with "nothing observed". The Status panel takes the current run's hue (dashed `stage-off` with none). Run cards are `rounded-lg` cards with the same left rule, a 13rem identity column and a body; the newest run wears the `now` badge. The off-script card keeps its list closed; each item is a native disclosure row in mono `ink2` that opens to its sessions: day, title as an `accent` link, steps joined by arrows.

### Breakage Banner
A card-styled line under the synced line: a mono tier tag (`problem` on `problem-tint`, or the neutral chip for informational), the bold heading, the text and the acknowledge command in mono.

## Do's and Don'ts

### Do:
- **Do** take every colour, radius and spacing value from `design/tokens.css` through its Tailwind names; change a value there, never in a view.
- **Do** keep at most one display numeral per view, none on How (JetBrains Mono 600, 3rem) and put every other figure in the key-figures column.
- **Do** put charts and tables in an inset well (`well`, 6.4px radius) inside a flat card (`panel`, 1px `line`, 8px radius).
- **Do** feed gaps as null so a spark breaks rather than dropping to zero, and hatch with `--hatch-fill` for anything not observed.
- **Do** give every status badge its word: `pending` in caution, `lost`/`refused` in problem, `now` in accent; records take the neutral chip.
- **Do** limit motion to the header visual's opacity fade (300ms, `motion-safe`), with every other chart drawn at its value from the first frame; under `prefers-reduced-motion` nothing animates, by the one global rule (a deliberate deviation recorded in PRODUCT.md and the critique ignore file).

### Don't:
- **Don't** use cobalt to mark a record, carry body text or fill a large surface.
- **Don't** show caution or `stage-release` as a bare swatch, and never put caution on a delta.
- **Don't** introduce a green or an ok role, or pair problem with good-news colour.
- **Don't** draw chart data with status or stage tokens; data ink is `s1`–`s4`, errors `problem`.
- **Don't** use a stage hue as text, chart data or a status; it is a 3px rule or dot on How only.
- **Don't** use hatching to mean zero or low.
- **Don't** put a shadow on a card; only the top bar (`shadow-md`), popovers and the finder (`shadow-lg`) float.
- **Don't** write a hex, pixel spacing or radius literal into a component.
