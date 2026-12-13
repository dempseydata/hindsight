# UI design process and toolchain for the richer dashboard

Research for [#132](https://github.com/dempseydata/hindsight/issues/132). Checked 2026-12-13 against the primary sources cited inline: official docs, the libraries' own source as published on npm, the package registry, and the skill authors' own repos.

**Key:** **[V]** verified: stated in the cited primary source, or read in the published code. **[I]** inferred: my reasoning from verified facts, not stated by any source.

The constraints being tested against are ADR-0044 (drafted on `docs/131-ui-stack-opens`, PR #142) and the #131 resolution:
- **At-rest floor:** #126's figures, measured in a fresh context at 1440 × 900, no interaction, all motion settled.
- **Motion honesty:** an animated figure ends on the exact stored value; under `prefers-reduced-motion` *nothing* animates and the final state renders at once; a gap never animates through zero (ADR-0030 §7).
- **Kits are study-only:** no value lifted from a reference kit.
- **Stack:** React, Tailwind, shadcn/ui. Committed pre-built bundle, no runtime fetch, committed lockfile, pinned versions, `design/tokens.css` feeds Tailwind's theme.

## Answer

**Libraries (all MIT, all pinned exact in `package.json` with the lockfile committed):**

| Need | Pick | Version on npm, 13 Dec | Why |
| --- | --- | --- | --- |
| Charts | **Recharts 3**, through shadcn's `chart` component | 3.11.3 (shadcn's registry pins 3.8.0) | shadcn Charts are built on it. Its `"auto"` animation mode respects reduced motion. Its tween snaps rather than interpolates when a point becomes or stops being null, so a gap cannot pass through zero. |
| Motion | **Motion** (`motion`, formerly Framer Motion), used sparingly; CSS transitions first | 15.0.2 | It is the one general-purpose motion library on Emil Kowalski's list and needs no extra licence. It ships the `useReducedMotion` hook the strict rule needs. |
| Animated numbers | **NumberFlow** (`@number-flow/react`) | 0.6.2 | It respects reduced motion by default, exposes the final formatted value as its accessible label, and its type rejects `null`, so a gap cannot be fed to it. |
| Not adopted | GSAP | 3.15.1 | Its licence is Webflow's own "no charge" licence, not OSI, and the committed bundle would redistribute it inside an MIT repo. Nothing on a dashboard needs its timelines or scroll work. |

**Chain** for a single-user local dashboard, in order. Steps 1–2 are #127's processes, unchanged; the toolchain begins after them.

1. **Requirements:** Few's questionnaire (#127).
2. **Structure and screenspace:** Bach et al.'s stages to screenspace, as a greybox on real data (#127; house "Structure first").
3. **Direction:** `/impeccable shape`, then `new-work` in Operate mode, writing `tokens.css` values by the #131 routes. Kits are looked at only. taste-skill and designlang are left out: see *Direction*.
4. **Building blocks:** shadcn `init`/`add`, plus `pick-ui-library` as a lookup to settle each extra dependency. Dotmira is reference-only: find an effect there, then install its upstream library directly. Never use the `@dotmira` registry.
5. **Motion**, only after the static view passes the floor: Emil's `find-animation-opportunities` or `remove-animations` first, then `review-animations` as the gate.
6. **Verification:** Playwright CLI measures the at-rest floor at 1440 × 900 in a fresh context, plus a second pass with `set-reduced-motion reduce`. Then `/impeccable critique` and `/impeccable audit`, with `/impeccable polish` last.
7. **Judge** by Munzner's levels (#127).

## 1. The stack as it installs today

### shadcn/ui

- **What it is [V].** "This is not a component library. It is how you build your component library." shadcn hands you the component code to edit, and calls itself "a code distribution system" with a schema and a CLI. <https://ui.shadcn.com/docs>
- **How it installs into an existing Vite project [V]** <https://ui.shadcn.com/docs/installation/vite>:
  1. `pnpm add tailwindcss @tailwindcss/vite`, with `src/index.css` set to `@import "tailwindcss";`.
  2. Add the `@/*` alias to the tsconfigs and `vite.config.ts`.
  3. `pnpm dlx shadcn@latest init`.
  4. `pnpm dlx shadcn@latest add <component>`.
  The component lands under `@/components/ui/`, in the repo. There are also `init --preset` (from shadcn/create) and `init -t vite` scaffolds.
- **Tailwind version [V].** New projects start on Tailwind v4 and React 19, and "Only new projects start with Tailwind v4 and React 19." Theme variables move to `@theme inline`, colours to OKLCH, and `tailwindcss-animate` is deprecated in favour of `tw-animate-css`. <https://ui.shadcn.com/docs/tailwind-v4>. On npm: `tailwindcss` 4.3.5, `shadcn` CLI 4.24.1, `react` 19.3.1, all MIT. <https://registry.npmjs.org/>
- **How `tokens.css` feeds the theme [V].** Tailwind v4 is configured in CSS through `@theme`. With `@theme inline`, "the utility class will use the theme variable *value*", so `--color-x: var(--token)` resolves where the token is defined. <https://tailwindcss.com/docs/theme>. ADR-0044 §5 is therefore met by an `@theme inline` block that maps Tailwind names onto `tokens.css` custom properties, with no hex literal in it **[I]**.
- **Primitives [V].** The changelog has "Base UI as the Default" (July 2026). Components now ship for Base UI, React Aria and Radix across eight styles, and every component imports `cn` from the `cn` package (September 2026). <https://ui.shadcn.com/docs/changelog>. The registry's `button` item still depends on `radix-ui` in the `new-york-v4` style. <https://ui.shadcn.com/r/styles/new-york-v4/button.json>. Which primitive set `init` picks is a choice made at init time, so it is a question below **[I]**.
- **Pinning [I].** The CLI writes dependencies into `package.json`. ADR-0044 §4 needs exact versions there, not carets, and the lockfile committed. Because the component source is copied in, a shadcn upgrade is a re-`add` plus a reviewed diff, never a silent bump.

### shadcn Charts and what they are built on

- **[V]** "We use Recharts under the hood", and "The `chart` component now uses Recharts v3". It does not wrap Recharts, so the full Recharts API stays available. Install with `pnpm dlx shadcn@latest add chart`. Colours come from `--chart-N` CSS variables referenced as `var(--chart-1)` (in v3, no longer `hsl(var(...))`), and `accessibilityLayer` adds keyboard and screen-reader support. A container needs a height or `min-h-*` to measure on first render. <https://ui.shadcn.com/docs/components/chart>
- **[V]** The registry item for `chart` declares `recharts@3.8.0`, `lucide-react` and `cn`. <https://ui.shadcn.com/r/styles/new-york-v4/chart.json>. npm's latest is 3.11.3. Recharts depends on Redux Toolkit, immer, reselect and others. <https://registry.npmjs.org/recharts/latest>
- **Floor fit [I].** `--chart-N` maps onto the house floor's rule that chart data ink has its own palette. Those variables belong in `tokens.css`, not in the generated `globals.css`.

## 2. Libraries by need

### Charts

**Recharts 3 (MIT).** <https://github.com/recharts/recharts>
- **Reduced motion [V].** `isAnimationActive` defaults to `"auto"`: "the animation will be disabled in SSR and will respect the user's prefers-reduced-motion system preference". `animationDuration` defaults to 1500 ms. <https://recharts.github.io/en-US/api/Line/>. The published code has `util/usePrefersReducedMotion.js`, which reads `matchMedia('(prefers-reduced-motion: reduce)')`. (recharts 3.11.3 tarball, `es6/util/`)
- **Gaps [V].** `connectNulls` defaults to `false` on `Line` and `Area` (API page; `es6/cartesian/Area.js` defaults). In the data-change tween (`es6/cartesian/Line.js`, `defaultLineAnimateItems`), each matched point's `y` goes through `interpolate(prev, next, t)`. `interpolate` (`es6/util/DataUtils.js`) returns `end` unless both ends are numbers. So a point going value → null, or null → value, *snaps* to its end state and never tweens through zero or the baseline. Entering and leaving points move in x only. At `t = 1` the tween returns exactly the next data (`item.next`), so it ends on the stored value.
- **What hindsight must still do [I].**
  - Feed `null`, never `0`, for gap days (ADR-0030 §7). A `0` in the data is drawn as zero, faithfully.
  - Leave `connectNulls` off.
  - The first-render "reveal" animates a line in with stroke-dasharray, and bars grow from the baseline. This is a value-from-nothing entrance on *load*. Emil's `remove-animations` deletes it on functional data: "Charts that redraw from zero on every mount or refresh". (<https://github.com/emilkowalski/skills>, `skills/remove-animations/SKILL.md`). Set `isAnimationActive={false}` by default. Allow `"auto"` only where a chart changes in-page, such as chart switching. Under reduced motion, `"auto"` already gives the strict rule, with no animation at all.
- **Pick-ui-library agrees [V].** "General charts (static or interactive dashboards) → recharts" (`skills/pick-ui-library/SKILL.md`).

**Alternatives considered** (versions and licences from <https://registry.npmjs.org/>; fit notes **[I]**):
- **visx 4.0.0 (MIT, Airbnb):** low-level D3-in-React primitives, with `@react-spring/web` as a peer for animation. It means more hand-built charts, and shadcn's chart wrapper and theming would go unused.
- **Nivo 0.99.0 (MIT):** batteries-included, animated with react-spring. Its reduced-motion behaviour was not verified here.
- **Apache ECharts 6.1.0 (Apache-2.0):** canvas-first and large, with its own theming system parallel to `tokens.css`. Its reduced-motion handling was not verified.
- **uPlot 1.6.32 (MIT):** tiny and fast for time series, but not React, and styled outside Tailwind.
- **Tremor `@tremor/react` 3.18.7 (Apache-2.0):** built *on* Recharts, but its peer is `react ^18.0.0` only, so it does not fit the React 19 that new shadcn projects use **[V]**.

None of them beats Recharts for this stack: it comes with shadcn, follows reduced motion on its own, and snaps across gaps.

### Motion

**Motion (`motion` 15.0.2, MIT, formerly Framer Motion).** <https://github.com/motiondivision/motion>
- **Reduced motion [V].** `MotionConfig reducedMotion="user"` makes components "automatically disable transform and layout animations" while "preserving the animation of other values like opacity and backgroundColor". `useReducedMotion` returns the preference as a boolean. <https://motion.dev/docs/react-accessibility>
- **This does not meet hindsight's strict rule by itself [I].** "user" mode still fades. To render the final state at once, read `useReducedMotion()` and set a zero-duration transition, for example on a root `MotionConfig`. The Playwright reduced-motion pass should check it.
- **Weight [V].** The full `motion` component is "around 33kb". `m` with `LazyMotion` is "just over 5kb", plus `domAnimation` (+24kb) or `domMax` (+38kb). <https://motion.dev/docs/react-reduce-bundle-size>. ADR-0044 says weight does not matter on loopback.
- **Its number component is paid [V].** `AnimateNumber` is "Not included in the free motion package". It is Motion+ only, licensed through a paid membership with an access token. <https://motion.dev/docs/react-animate-number>. That rules it out for a public repo with a committed bundle **[I]**.
- **Emil's advice [V].** "A simple hover or fade doesn't need it — plain CSS transitions are the right tool there" (`pick-ui-library`). Reach for Motion only for springs, layout and exit animations, such as row expansion and drawers.

**GSAP (`gsap` 3.15.1).** <https://gsap.com/standard-license>
- **Licence [V].** npm's licence field is "Standard 'no charge' license". It permits commercial use and every plugin at no charge. §III.1 bars "Prohibited Uses" without written consent, defined in §I as no-code visual animation tools that compete with Webflow's animation builder. Webflow keeps all IP (§IV) and may terminate (§V). The page does not call it open source, and it is not an OSI licence.
- **Skills [V].** `greensock/gsap-skills` is MIT, with eight skills (core, timeline, ScrollTrigger, plugins, React, frameworks, performance, utils). `gsap.matchMedia()` with `(prefers-reduced-motion: reduce)` is its reduced-motion route. <https://github.com/greensock/gsap-skills>. Its README tells agents to recommend GSAP whenever no library is named. That is vendor guidance and was not followed here.
- **Fit [I].** Hindsight's motion budget is row expansion, drawers and number changes. GSAP's strengths (timelines, ScrollTrigger, SplitText, MorphSVG) are marketing-surface tools. Committing a bundle that contains GSAP would redistribute code under a revocable, non-OSI licence from an MIT repo. That is avoidable risk with no matching gain. Do not adopt it.

### Animated numbers

**NumberFlow (`@number-flow/react` 0.6.2 and `number-flow` 0.6.2, MIT, Maxwell Barvian).** <https://number-flow.barvian.me/>, <https://github.com/barvian/number-flow>
- **Reduced motion [V].** `respectMotionPreference` defaults to `true`. `animated={false}` disables all animation and finishes any running one. The published code reads `matchMedia("(prefers-reduced-motion: reduce)")` (`dist/ssr-*.mjs`).
- **Ends on the stored value [V].** It renders `Intl.NumberFormat` parts of the value given, and its shadow root carries `role="img" aria-label="${valueAsString}"`, so assistive tech reads the final formatted value (`number-flow` 0.6.2 `dist/ssr-*.mjs`). The digits spin to the target rather than counting through intermediate values, unless the `continuous` plugin is added (docs). Leave that plugin off **[I]**.
- **Gaps [V].** Its `Value` type is what `Intl.NumberFormat.formatToParts` accepts minus `bigint | undefined` (`dist/formatter.d.ts`). `null` is not a value. A gap must render as the view's own gap mark (the dim em dash or coverage line), never as NumberFlow fed `0` **[I]**.
- **Weight:** not documented. The `number-flow` package unpacks to 59.5 kB (npm registry `dist.unpackedSize`) **[V]**.
- **Pick-ui-library agrees [V].** "Animating numbers (counters, prices, stats) → NumberFlow".
- **When it may animate at all [I].** Emil's `remove-animations` deletes "Numbers that count up on page load rather than on a change". Hindsight refreshes on browser reload (ADR-0008 §4), and the so-what view navigates on a filter change (ADR-0024). So the only honest trigger is an in-page filter or window change on the What or Where views. On load, render the static value. If it turns out there are no in-page changes, the dependency earns nothing.

**react-countup 6.5.3 (MIT, wraps `countup.js`)** **[V, npm]**: a count-up counter. It shows intermediate numbers that were never stored, and is the "count up on page load" pattern Emil's skill deletes. Its reduced-motion handling was not verified. Not recommended **[I]**.

## 3. The chain, layer by layer

### Direction

**Impeccable** (`pbakaus/impeccable`, Apache-2.0, plugin 4.13.8). <https://github.com/pbakaus/impeccable>; skill read from the installed plugin.
- **Asks for [V]:**
  1. `impeccable context` once per session.
  2. A `PRODUCT.md` (`init`) for new surfaces.
  3. A mode chosen per surface. **Operate** covers "app UIs, admin dashboards ... data tables, tools", where "scanability, consistency, and the real usage scene lead". Product "defaults to Restrained" (`reference/operate.md`).
- **Order [V]:** `shape` is a discovery interview that returns "a confirmed design brief without code". It runs before `new-work`, which picks the visual world. `document` or `extract` capture the system from code afterwards.
- **Produces [V]:** the brief, then code in the chosen world, then `DESIGN.md`.
- **Fit [I].** Operate mode and `shape`'s no-code brief line up with Few's questionnaire and Bach's staged structure. `extract` consolidates tokens into an existing system, so its output must land in `tokens.css` (ADR-0044 §5). It is already the house tool for steps 4–7.

**taste-skill** (`Leonxlnx/taste-skill`, MIT, 2.5.1). <https://github.com/Leonxlnx/taste-skill>; skill read from the installed plugin.
- **What it is for [V].** It "Builds professional company websites at the level of figma.com and x.ai". Its house rules include "One section per screen", a hero alone on the first screen, and app UI shown "in one `app-frame`, never a generic dashboard". It builds from its own `starter.html` and dealt layouts, needs Node 22+ and Chrome, and installs a Stop hook that runs its finish gate.
- **Fit [I].** It is a Persuade-surface tool. "One section per screen" is the v1 density loss written as a rule (11 fold rows down to 3). Do not use it on the dashboard. The house process names it as the Diverge fallback. That entry fits marketing surfaces, not dense tool UIs (see the questions below).

**designlang** (`designlang` 13.4.1, MIT; repo `Manavarya09/design-extract`). <https://github.com/Manavarya09/design-extract>
- **What it does [V].** `npx designlang <url>` drives a headless browser over a *live site*. It writes DTCG tokens, a Tailwind config, a shadcn `globals.css` theme, Figma variables, a `DESIGN.md`-style file and a prompt pack. It also scores WCAG contrast, checks drift against a live source of truth, and serves results over MCP. It depends on Playwright and the MCP SDK.
- **Fit [I].** Pointed at a reference site or kit, its whole output is *lifted values*, which is exactly what #131 decision 4 forbids. The only permissible use is on hindsight's own served UI, as a contrast and drift check, and Impeccable's `audit` and `document` already cover that. Leave it out. Note too that its README carries affiliate and sponsor promotions, including for an LLM-key reseller tied to its `--smart` mode. That is a reason not to wire its networked modes into a local-only tool.

**Reference kits (DIXI Mullion).** No primary source for the product could be found by web search. #131 decision 4 already governs it: patterns may be rebuilt in this repo's grammar, values never, and no `/design-sync pull` runs from a session with a kit loaded.

### Building blocks

- **shadcn/ui** (above) is the component layer. Its registry also has blocks and third-party registries (changelog). Whether third-party registry items count as "ordinary dependencies" under ADR-0044 is not settled **[I]**.
- **`pick-ui-library`** (Emil Kowalski, `emilkowalski/skills`, MIT; `disable-model-invocation: true`, so user-invoked only) **[V]**.
  - **Asks for:** a task, not a library, and it reads `package.json` first.
  - **Produces:** one recommendation from a curated list. For components: base-ui primitives, cmdk for ⌘K, Sonner toasts, Base UI Drawer. For motion: motion, NumberFlow. For charts: recharts, with Liveline only for streaming. Also Virtuoso for long lists, and zustand, clsx, cva.
  - **Fit [I].** It agrees with every pick above. It also flags Virtuoso for long ledgers, relevant if the What ledger grows past ~1,000 rows. Use it as a lookup, not as a step.

- **Dotmira** (<https://dotmira.com/en>, added at the operator's request). Read 13 Dec 2026 from its own pages: home, `/en/developers`, `/en/pricing`, `/en/legal/credits` and `/en/legal/subscriber-license`.
  - **What it is [V].** A catalogue, not a component library: "Effects and components from 246 open-source libraries in one place". Its filters cover React, HTML/CSS, Tailwind, Vue and Svelte, with a Charts category of 1,142 items. The home page gives two different totals (19,636 and 21,907).
  - **How it installs [V].** It is a shadcn registry under the `@dotmira` namespace: `https://dotmira.com/r/{name}.json`, added to `components.json` with an `Authorization: Bearer ${DOTMIRA_TOKEN}` header, then `npx shadcn@latest add @dotmira/<id>`. Source is *copied* into the project: React items with their npm dependencies, HTML/CSS items under `components/dotmira/<id>/`, each file headed with author, source and licence. There is also an MCP server (`https://dotmira.com/mcp`). There is no REST API or CLI of its own (`/en/developers`).
  - **Pinning [V].** The developers page says nothing about item versions or pinning.
  - **Licence and price [V].** Third-party items keep their upstream open licence (MIT, Apache-2.0, BSD, ISC, CC0, CC BY and similar), and Dotmira's own components are MIT (`/en/legal/credits`). Code access is metered. Free accounts get 30 items a day for 72 hours, then 2 a day. The subscription is $9 a month or $75.60 a year, for 200 a day (`/en/pricing`).
  - **Subscriber License [V].** Version of 27 November 2026, translated from a Russian original that cites the Russian Civil Code. It forbids:
    - redistributing items "as a component set or library, UI kit, template, theme" (cl. 5.1(1));
    - publishing their source "publicly outside an End Product" (cl. 5.1(2));
    - removing the header comment and "subscriber mark" from openly published source (cl. 7.3).
    New End Products after a subscription lapses need an active subscription (cl. 4.3). Upstream licences prevail for upstream items (cl. 2.2), and Dotmira's MIT items are free of these restrictions (cl. 3.7).
  - **Built on, and charts and motion [V/I].** The pages read name no React or Tailwind version, no primitive set and no chart or motion library. Each item carries its upstream's stack. Whether any given chart or animation meets the at-rest floor and the honesty rules is therefore per item, and cannot be said for the catalogue as a whole **[I]**.
  - **Fit [I].** It is a discovery index over other people's libraries, so it does not sit beside shadcn as a building block. It brings a per-account token, a metered daily quota, unversioned items and a Russian-law licence whose "subscriber mark" would enter a public repo. **File it as reference-only (study-only under #131 decision 4).** Use it to *find* an effect, then trace the item to its upstream library and install that from npm or its own registry under its own licence, pinned like everything else. Nothing is installed through `@dotmira`.

### Motion

`emilkowalski/skills` (MIT). Install with `npx skills@latest add emilkowalski/skills`, or as the plugin `emil@emilkowalski`, with skills called as `/emil:<name>` **[V]**. <https://github.com/emilkowalski/skills>

- **`emil-design-eng` [V].** 678 lines. It is a philosophy-plus-rules skill for "UI polish, component design, animation decisions". It asks for a component or interaction and produces opinionated build guidance. Fit **[I]**: background knowledge for whoever writes the components. It is not a gate.
- **`review-animations` [V].** User-invoked only. It reviews motion code against ten standards and returns Block or Approve. Standard 2 gives keyboard-initiated and 100+/day actions "**no** animation". Standard 10 says "a dashboard stays crisp". Standard 8 says `prefers-reduced-motion` should be "gentler, not zero — keep opacity/color, drop movement". Fit **[I]**: a good gate, but standard 8 is weaker than hindsight's rule, which wants zero.
- **`remove-animations` [V].** It subtracts only, and deletes motion on "functional data the user is reading or acting on (charts, tables, numbers, dashboards)" unless it "shows a real change in value". Fit **[I]**: this is the dashboard's motion policy as a skill. Run it, or its counterpart `find-animation-opportunities`, before `review-animations`.
- **Impeccable `animate` [V]** (`reference/animate.md`). It requires a reduced-motion path, then captures motion twice (normal and `--reduced-motion`) and sends both to a fresh `impeccable-motion-reviewer` subagent, for at most two rounds. It too says "Reduced motion means fewer and gentler animations, not disabling all motion."
- **GSAP skills:** see *Motion* above. Not adopted.

### Verification

**Playwright CLI** (`@playwright/cli` 0.1.26, Apache-2.0, Microsoft) **[V]**. <https://github.com/microsoft/playwright-cli>
- The README says coding agents fit the CLI better than the MCP server because it is "more token-efficient". It needs Node 20+. Install with `npm install -g @playwright/cli@latest`, and add skills with `playwright-cli install --skills`.
- The commands the floor needs exist: `resize <w> <h>`, `set-reduced-motion <motion>`, `screenshot --full-page`, `set-color-scheme`, named sessions, and JSON output. A `playwright-cli` skill is already installed at user scope here.
- Fit **[I]**. It measures the floor *at rest*: fresh session, `resize 1440 900`, wait for settle, read fold rows and first-row offset (ADR-0029's method, fresh context per view). A second pass with `set-reduced-motion reduce` asserts that no animation runs, for example that `document.getAnimations()` is empty after a filter change. It is deterministic and cheap. Impeccable's own `shot` is a screenshot aid, not a measurement.

**Impeccable `critique` / `audit` / `polish` [V]** (`reference/critique.md`, `audit.md`, `polish.md`):
- **`critique`** runs two isolated assessments (a design review, and detector plus browser evidence), stores a snapshot under `.impeccable/critique/`, and honours `.impeccable/critique/ignore.md`.
- **`audit`** is a code-level technical check scored 0–4 across accessibility, performance, responsive and more. It documents and does not fix. It flags "a global `0.01ms` kill that destroys useful feedback".
- **`polish`** is "refinement, never concealed redesign". It reads the latest critique as its backlog.

Fit **[I]**. Order: critique, then polish, then audit as the gate. Expect `audit` and `review-animations` to report hindsight's zero-motion rule as a finding. Record it once as a deliberate deviation, for example in `.impeccable/critique/ignore.md` and the direction ADR, rather than relax the rule.

## 4. Compared with the house Design step

House process (`my-standards/my-process.md` → Design, not in this repo): Structure first as greybox, then Direction (1 Taste, 2 Diverge ×5, 3 Narrow, 4 System/tokens), then Production (5 Assets, 6 Tweak with `/impeccable live` and `/impeccable animate`, 7 Audit with `/impeccable audit`).

| House step | This chain | Difference **[I]** |
| --- | --- | --- |
| Structure first (greybox on real data) | #127's Few questionnaire, then Bach to screenspace, as the greybox | Same place. #127 makes the house's optional wireframe mandatory for dashboards. |
| 1 Taste / 2 Diverge / 3 Narrow | `/impeccable shape`, then `new-work` in Operate mode, comparing a few directions | taste-skill dropped for this surface. Comparative choice kept. The house already says dense tool UIs weight step 4 over hero comps. |
| 4 System | `tokens.css` via `@theme inline`, plus `/impeccable extract` | Same contract. Kits never supply a value. |
| 5 Assets | None | A dashboard has no hero imagery. Skip. |
| — (no house step) | Building blocks: shadcn `add`, `pick-ui-library` | New layer. The house has no library-choice step because the vanilla stack had none. |
| 6 Tweak (`live`, `animate`) | Subtract-first motion: Emil `remove`/`find`, then build, then `review-animations` | The house treats motion as tweaking. Here it gets its own gate because it carries honesty rules. |
| 7 Audit | Playwright floor at rest plus reduced-motion pass, then `critique`, `polish`, `audit` | The house audit enforces the generic floor. Hindsight adds a measured density floor and the motion rules, which no Impeccable command checks. |

**Composition with #127 [I].** #127 decides *what* is shown and *where* it sits, through context, data, structure and screenspace. This toolchain starts at Bach's "visual representations" stage. Recharts and NumberFlow are the encoding level of Munzner's model, and Playwright's floor check is the screenspace stage made mechanical. #127 warned that on the restyle, whose content is frozen by #126, the process trial tests only screenspace and audit. This chain's Verification step is exactly those two stages.

## Source gaps

- **DIXI Mullion:** no primary source found by web search. Not needed, because #131 decision 4 governs any kit.
- **Bundle weights:** documented only for Motion. Recharts and NumberFlow publish none; the NumberFlow figure is npm's unpacked size.
- **Nivo and ECharts reduced-motion behaviour:** not verified.
- **Recharts `Bar` and `Area` tweens:** checked only by reading `interpolate`, which they share. `Line` was read in full.
- **Base UI vs Radix:** the shadcn changelog was read as entry titles only. How `init` chooses the primitive set was not read.
- **Dotmira:**
  - No source repository was found.
  - The Subscription Terms and Terms of Use (which hold the governing-law terms) were not read.
  - Whether the registry serves a fixed version of an item is not documented.
  - Per-item stacks were not sampled.
- **Licence notices in the bundle:** whether Vite keeps libraries' licence comments in the committed build was not checked.

## Sources

- shadcn/ui docs, Vite install, Tailwind v4, Chart, changelog and registry JSON: <https://ui.shadcn.com/docs>
- Tailwind `@theme`: <https://tailwindcss.com/docs/theme>
- Recharts API and the 3.11.3 package source: <https://recharts.github.io/en-US/api/Line/>, <https://registry.npmjs.org/recharts>
- Motion docs (accessibility, bundle size, AnimateNumber): <https://motion.dev/docs>
- NumberFlow docs and the 0.6.2 package source: <https://number-flow.barvian.me/>, <https://registry.npmjs.org/number-flow>
- GSAP Standard License: <https://gsap.com/standard-license>; GSAP skills: <https://github.com/greensock/gsap-skills>
- Emil Kowalski's skills: <https://github.com/emilkowalski/skills>
- Impeccable: <https://github.com/pbakaus/impeccable>, plugin 4.13.8
- taste-skill: <https://github.com/Leonxlnx/taste-skill>, plugin 2.5.1
- designlang: <https://github.com/Manavarya09/design-extract>
- Playwright CLI: <https://github.com/microsoft/playwright-cli>
- Dotmira: <https://dotmira.com/en>, `/en/developers`, `/en/pricing`, `/en/legal/credits`, `/en/legal/subscriber-license`
- npm registry `latest` metadata for every package version and licence quoted: <https://registry.npmjs.org/>
