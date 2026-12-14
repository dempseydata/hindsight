# Round 2 brief: Survey map at product-grade richness (ticket 128)

Round 1 picked the **Survey map** direction (see `assigned.html`, `assigned-what.html`, `assigned-how.html` in this folder — read all three first). The operator's verdict: right world, far too tame. Round 2 redraws it at the finish level of the best dashboards in the category, in two layouts. The content rules of `brief.md` (same folder; read it) still bind: same elements, same order, same synthetic data, same honesty rules, one flagged exception per view, and the density floor. What changes is the finish and the shell.

## What "rich" means here (patterns to rebuild, never copy)

The operator showed screens from a commercial dashboard kit. Its values, assets and copy are off limits; these patterns are not:

1. **Layered shell.** Surfaces at three levels: a tinted ground (a soft vertical gradient of the paper tone, not flat), floating panels with large radii (20–28px) and a gentle two-layer shadow, and nested inner wells (a slightly darker inset surface inside a panel, radius ~14px) for tables and charts. Panels float with ~12–16px gaps; the page reads as objects on a desk, not boxes on a page.
2. **Typographic range.** One display numeral per view, large and light (~88–112px, weight 300, tight tracking), carrying that view's key figure. A big page title (~40–44px, weight 400–500). Everything else small and precise: tracked uppercase mono labels (10–11px, 0.12em), 13–14px UI text, tabular mono figures.
3. **The chart tells the story.** The flagged exception is annotated ON the chart: a marker at the onset with a callout pill ("12-03 · errors 2.4× prior"), plus a "now" / latest-day marker. Below or beside it, one insight line in a callout strip stating the exception in a sentence. Read-only: no action buttons, at most a "show" link that filters.
4. **State as texture and glyph.** Survey hatching does the work: pre-capture days, pending sessions, nothing-observed stages, superseded items use diagonal hatch fills. Status pills carry a glyph + word (● problem, ○ ok, ◐ pending, ▢ scheduled). One vivid signal accent, used only for "needs you" (the backlog / the flag) — pick a hue that belongs to the survey palette (e.g. a hi-vis survey yellow-lime or the magenta), not a generic neon.
5. **Craft details.** Keyboard-hint chips (⌘K for the project switcher, ⏎, Esc), per-row run strips (tiny 30-day bar strips) in tables, segmented controls for the window preset (one pill track, the active segment raised white), a theme control as a segmented pill, counts in quiet mono beside labels.

The survey world supplies: palette (paper ground, OS magenta, water blue, contour brown, buff), hatching for every "not observed / not yet / no longer" state, the grid behind charts with grid-reference axis labels, legend-key styling. Not a map costume: no map borders, no compass, no paper texture.

## Type

Use Google Fonts in the sketch (the build will bundle the files locally, OFL only): **Schibsted Grotesk** (400/500/600, UI and the display numeral) and **JetBrains Mono** (400/500, figures, labels, codes). One `<link>` tag; nothing else fetched.

## The two layouts (organisation differs; world identical)

- **Layout A — dual rail** (files `r2a.html` WHERE, `r2a-what.html`, `r2a-how.html`). Left: a narrow dark ink icon rail (~64px, rounded column floating on the ground) with view icons (what/where/how) and the theme control at the bottom; then a light navigation panel (~240px, floating, radius 24) holding brand "hindsight", the three views as nav items with their key counts, the project filters as a list (checkbox-style, "⌘K" search field at top), and the window preset. Content panels to the right. This costs width: check every floor figure.
- **Layout B — top bar** (files `r2b.html`, `r2b-what.html`, `r2b-how.html`). A floating top bar (radius 20, inset 12px from the edges) carrying brand, the view tabs as a segmented control, the window preset segmented control, ⌘K project switcher, theme pill. Full-width content panels below. Project chips sit in a slim filter strip inside the first panel's header.

Every element of `brief.md` appears exactly once, wherever the layout puts it (moving the chips, window preset, notes into the shell is fine; adding new data is not). Notes and honesty lines may shrink to a quieter style but must stay visible.

## Floor (measure in a real render at 1440 × 900, not by arithmetic alone)

- WHERE: Tokens-per-day chart and all 8 stat figures (each with its trend spark) visible; the consumer league panel's top edge ≤ 869px. Tip: the eight stat figures may live as a key-figures column beside the chart (display numeral for one headline, the others as a compact list with sparks), which frees height.
- WHAT: ≥ 3 ledger rows above 900px; first row top ≤ 697px.
- HOW: Status panel top ≤ 314px.

## Output

Self-contained HTML, inline CSS, no JavaScript, 1440 × 900 (`html,body{width:1440px;height:900px;overflow:hidden;margin:0}`), up to ~350 lines each. Light theme; top comment lists the dark-theme counterparts per role. Render each file and look at it (`"<impeccable-skill>/scripts/impeccable" shot <file> --out <scratch dir>`), fix what you see, and measure the floor figures from the render (Playwright `getBoundingClientRect` or equivalent). Read `<impeccable-skill>/reference/craft-floor.md` first.
