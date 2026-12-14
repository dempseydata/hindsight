# ADR-0044: The dashboard UI opens to React, Tailwind and shadcn/ui

**Date:** 2026-12-13 · **Status:** accepted · **Supersedes:** ADR-0008 §2 (zero-dep vanilla UI) · **Amends:** ADR-0008 (Consequences) · **Decides:** issues #131 and #143 (map #118, dashboards v2)

## Context

ADR-0008 §2 made the UI zero-dependency vanilla: Python-assembled HTML, one inline stylesheet, vanilla JS, no npm, no build step and no CDN, with any exception needing an ADR. It gave two reasons. Two read-only views of filter-and-expand sat below the size where a framework pays, and Claude Design emits HTML/CSS, so a framework would mean translating its output.

Map #118 redrew the dashboard as a full restyle, and the aim then moved to a much richer, interactive dashboard. Issue #126 had kept ADR-0008 untouched. Issue #131 reopened it on the stack only. The libraries the operator pointed at (shadcn/ui, Sonner, Vaul, cmdk) are React components, and shadcn needs a Tailwind build, so "vendored files only" could not hold them.

Three facts changed the balance ADR-0008 struck:
- **The operator does not write or maintain the UI code; the agent does.** Most of the toolchain's cost falls on the agent, and generated code is more reliable in this stack than in bespoke vanilla.
- **The goal is richness:** command palette, drawers, expansion, animated numbers, chart switching. The React ecosystem has these built and accessible. In vanilla each one is hand-rolled.
- **The app is local.** Bundle size and load time on loopback do not matter.

Lesson 11 (`background/ideation/v2-framing.md`) still applies. Chrome cost v1 its density, from 11 above-the-fold ledger rows to 3. A rich toolset makes that easier to repeat. The density floor from #126 is what contains it, and this ADR does not move it.

## Decision

1. **The UI is React, Tailwind and shadcn/ui.** Chart, motion and number libraries come in as ordinary dependencies, with no exception ADR for each. Which ones is issue #132's question.
2. **The server stays stdlib Python** (ADR-0003, ADR-0008 §1). It serves JSON and a pre-built static bundle. It no longer assembles view HTML.
3. **The built bundle is committed.** The repo root is the plugin root (ADR-0036), so an installed plugin runs with no Node. The build step exists only on the development side.
4. **Nothing is fetched at runtime:** no CDN, no webfont service. The lockfile is committed and versions are pinned. `security-preflight` covers the dependency tree before a push that changes it.
5. **`design/tokens.css` stays the only contract.** It feeds Tailwind's theme as CSS custom properties. No colour, spacing or radius value is hard-coded in a component.
6. **The density floor is measured at rest:** a fresh context at 1440 × 900, no interaction, all motion settled (#126's figures, ADR-0029's method). Interaction may add anything that costs no rows at rest.
7. **Motion keeps the honesty rules.** An animated figure ends on the exact stored value. Under `prefers-reduced-motion` the final state renders at once. A gap never animates through zero (ADR-0030 §7). These rules are restated in the direction ADR (issue #128).
8. **ADR-0008's other clauses stand:** on-demand foreground, read-only, browser reload as refresh, no run button.
9. **Only the official shadcn registry installs into the repo** (issue #143). A registry item is copied source, not a dependency, and this repo is public, so installing one publishes it. Anything from another registry enters as a pinned npm package from its upstream. Token-gated registries such as Dotmira's are out: their licence limits publishing item source, and their items carry no versions to pin.
10. **The bundle ships its licence notices** (issue #143). Vite's `build.license` emits a third-party licence file beside the committed bundle, under a visible name, rebuilt and committed with every bundle change. Source copied in rather than installed (shadcn/ui components) carries its notice in the root `LICENSE` under a Third-party heading, one entry per source.
11. **Allowed licences are MIT, ISC, BSD-2/3 and Apache-2.0**, with any Apache `NOTICE` text carried over (issue #143). Anything else needs a decided ticket before it lands. The check is review of the licence file's diff, which `security-preflight` sees before a push that changes dependencies.

## Alternatives rejected

- **Keep vanilla (ADR-0008 as written).** It costs least to maintain. But the cost it avoided was mostly the operator's, and here it falls on the agent, while every rich component would be hand-rolled and less tested.
- **Vendored single files by per-library exception.** This allows GSAP or NumberFlow's framework-free builds but none of the React component set the richness depends on. It would mean one ADR per library to get a partial toolkit.
- **Tailwind alone, through its standalone CLI.** It brings a build step and the utility-class workflow but no components. It adds the toolchain cost without the payoff.

## Consequences

- ADR-0008's consequence that "any UI dependency, build step, or CDN fetch requires a new ADR" now holds only for CDN fetches. Dependencies and a development build step are allowed by this ADR.
- `cli/assets/` and the view HTML assembly in `cli/serve.py` are replaced by a committed bundle and JSON endpoints. `test_serve.py` moves from asserting HTML to asserting JSON.
- Claude Design's HTML/CSS output is now reference to be rebuilt in components, not markup to adopt (ADR-0008 §3 already treated comps as reference).
- Licence comments may be stripped by minification; decision 10 does not depend on them.
- Reference kits are study-only. Nothing verbatim enters the repo, and no `tokens.css` value is lifted from one (issue #131, decision 4).
- Whether the JSON endpoints share their queries with the MCP server's tools (ADR-0043, issue #125) is left open on the map.
