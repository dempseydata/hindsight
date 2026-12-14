# Which primitives under shadcn: Base UI or Radix?

Research for issue #145. Checked 2026-12-13 against shadcn-ui/ui `main` (commit `c666d3cf93`),
mui/base-ui, radix-ui/primitives, pacocoursey/cmdk, and npm registry metadata. Every claim is
marked **[V]** verified from the cited source or **[I]** inferred.

Stack is settled by ADR-0044 (React, Tailwind v4, shadcn/ui, committed bundle, nothing fetched at
runtime, exact pins, committed lockfile). Only the primitive set is in question.

## Recommendation

**Base UI** (`npx shadcn init`, i.e. `-b base`, the default). The two are level on licence,
accessibility and component coverage for these views, and neither handles reduced motion for us.
Base UI wins on pinning: one package (`@base-ui/react`) with a short transitive tree, against
Radix's meta-package of roughly 40 exact-pinned `@radix-ui/*` packages. It is also where shadcn
now points new work. The cost is that `cmdk` (the ⌘K command palette) still drags a few Radix
packages in, so "Radix-free" is not achievable while we use shadcn's Command. That is a
dependency-count note, not a reason to pick Radix, because the Radix base drags `@base-ui/react` in
for Combobox in exactly the same way.

## The claims in the issue

| Claim | Status | Source |
|---|---|---|
| Base UI is shadcn's default since July 2026 | **[V]** Changelog entry dated 2026-07-02: "New projects now use Base UI by default. Radix is still fully supported." `init` resolves `options.base` to `"base"` when unset, and `--defaults` uses `--preset=base-nova`. | `apps/v4/content/docs/changelog/2026-07-base-ui-default.mdx`; `packages/shadcn/src/commands/init.ts` |
| Radix opt-in is one flag | **[V]** `npx shadcn init -b radix`; the changelog warns non-interactive scripts expecting Radix to add the flag. | same changelog |
| `new-york-v4` is on Radix | **[V]** `apps/v4/registry/new-york-v4/ui/tabs.tsx` imports `Tabs` from `radix-ui`. **But** `new-york-v4` is now listed in `_legacy-styles.ts`; current init writes base-scoped styles (`base-nova`, `radix-nova`, and the Vega/Nova/Maia/... families) from `apps/v4/registry/bases/{base,radix}`. So "new-york-v4 is Radix" is true and largely irrelevant to a fresh `init`. | `apps/v4/registry/_legacy-styles.ts`, `apps/v4/registry/bases.ts` |
| Radix is not deprecated | **[V]** "Radix is not being deprecated... every update and new component will ship for both libraries (unless a component only exists in Base UI)." | same changelog |
| A third base exists | **[V]** React Aria became a first-class base on 2026-07-17 (`--base aria`). Out of scope for #145. | `changelog/2026-07-react-aria.mdx` |

## Licence

| | Licence | Source |
|---|---|---|
| Base UI (`@base-ui/react` 1.9.0) | **[V]** MIT, copyright Material-UI SAS | npm `latest` metadata; `mui/base-ui` LICENSE |
| Radix (`radix-ui` 1.8.4) | **[V]** MIT, copyright WorkOS | npm `latest` metadata; `radix-ui/primitives` LICENSE |
| Shared: `cmdk` 1.1.1, `recharts` 3.11.3, `tw-animate-css` 1.4.0, `shadcn` CLI 4.24.1 | **[V]** all MIT | npm `latest` metadata |

No difference.

## Pinning

**Base UI.** **[V]** One package, `@base-ui/react` (shadcn's `bases.ts` lists it as the base's
only dependency). Its own dependencies: `@base-ui/utils` (exact `0.5.0`), `@floating-ui/react-dom`,
`@floating-ui/utils`, `@babel/runtime`, `use-sync-external-store` (caret ranges). Components import
by subpath (`@base-ui/react/tabs`, `/toggle-group`, `/collapsible`, `/tooltip`, `/popover`,
`/checkbox`). Stable since 1.0.0 (2025-12-11), roughly monthly minors since (1.6.0 2026-06-18 to
1.9.0 2026-10-09). Note the package was renamed from `@base-ui-components/react`, which stopped at
`1.0.0-rc.0`; do not install the old name. Sources: npm registry for both names;
`apps/v4/registry/bases/base/ui/*.tsx`.

**Radix.** **[V]** shadcn's Radix base depends on the `radix-ui` meta-package (`bases.ts`), which
itself depends on about 40 `@radix-ui/react-*` packages, each pinned **exact** (e.g.
`@radix-ui/react-tabs` `1.2.4`, `@radix-ui/react-slot` `1.5.3`). One version to pin at the top, but
a much larger lockfile surface. `radix-ui` is still actively published (release candidates on
2026-12-10 to 2026-12-13). Source: npm registry.

**Does shadcn pin exact? No, for either base.** **[V]** The CLI installs with a bare
`npm install --no-audit --no-fund -- <pkg>` (no `--save-exact`), so npm writes its default caret
range. Registry items carry no version except where they choose to: the Chart item in both bases
asks for `recharts@3.8.0` explicitly. Source: `packages/registry/src/updaters/update-dependencies.ts`;
`apps/v4/registry/bases/{base,radix}/ui/_registry.ts`.
**[I]** To meet ADR-0044, set `save-exact=true` in the project `.npmrc` before running `init`/`add`,
or rewrite the ranges to exact afterwards; the committed lockfile does the rest. Same work for
either base.

## Accessibility

| | Base UI | Radix |
|---|---|---|
| Keyboard | **[V]** Follows WAI-ARIA Authoring Practices; arrow keys, Home/End, Enter, Esc where relevant. | **[V]** Follows WAI-ARIA Authoring Practices; "basic keyboard support". |
| Focus | **[V]** Manages focus after interactions; `initialFocus`/`finalFocus` props on popups. Visible focus styling is ours. | **[V]** Moves focus per interaction pattern (e.g. AlertDialog focuses Cancel). |
| ARIA | **[V]** Sets roles and ARIA attributes; we supply accessible names. | **[V]** Same; "it's up to you to provide those labels". |
| Tabs activation | **[V]** `activateOnFocus` defaults to `false` (arrowing moves focus; Enter/Space selects). | **[V]** `activationMode` defaults to `automatic` (arrowing selects). |
| Reduced motion | **[V]** Not addressed by the library docs. Exit animation detection uses `element.getAnimations()`; with no running animation it unmounts at once. | **[V]** Not addressed by the library docs. `Presence` unmounts immediately when the computed `animationName` is `none`. |

Sources: base-ui.com `/react/overview/accessibility`, `/react/handbook/animation`;
`mui/base-ui` `packages/react/src/internals/useAnimationsFinished.ts`,
`packages/react/src/tabs/list/TabsList.tsx`; radix-ui.com `/primitives/docs/overview/accessibility`,
`/primitives/docs/guides/animation`; `radix-ui/primitives` `packages/react/presence/src/presence.tsx`,
`packages/react/tabs/src/tabs.tsx`.

**Reduced motion is ours in either case.** **[V]** shadcn's style CSS animates popovers and
tooltips with `tw-animate-css` classes (`data-open:animate-in ... zoom-in-95 slide-in-from-*`, see
`apps/v4/registry/styles/style-vega.css`); `tw-animate-css` 1.4.0 contains no `prefers-reduced-motion`
rule, and shadcn's own `tailwind.css` honours reduced motion only for its `shimmer` utility.
**[I]** A single global `@media (prefers-reduced-motion: reduce)` rule setting animations and
transitions to none is safe with both libraries, since both unmount immediately when no animation
runs (above). Recharts animates by default too (its `isAnimationActive`), which needs the same
treatment in JS; that is base-independent.

## Component fit

shadcn ships every needed component for both bases: **[V]** the file lists of
`apps/v4/registry/bases/base/ui/` and `.../radix/ui/` are identical for these items.

| View need | shadcn component | Base UI base | Radix base |
|---|---|---|---|
| View tabs | Tabs | `@base-ui/react/tabs` | `radix-ui` Tabs |
| Window preset, theme pin (auto/dark/light) as segmented control | ToggleGroup (single) or Tabs | `@base-ui/react/toggle-group` | `radix-ui` ToggleGroup |
| Filter toggles / chips | Toggle, ToggleGroup (multiple) | yes | yes |
| ⌘K project finder | Command (+ Dialog) | `cmdk` (pulls Radix, below) | `cmdk` |
| Help popovers, chart hover detail | Popover, Tooltip (HoverCard also shipped) | yes | yes |
| Expanding ledger/league rows, "show list" | Collapsible (Accordion also shipped) | yes | yes |
| Checkbox | Checkbox | yes | yes |
| Table, sortable headers | Table | plain styled HTML, no primitive; sorting is ours | same |
| Charts | Chart (Recharts) | `recharts@3.8.0`, no primitive | same |

Sources: `apps/v4/registry/bases/{base,radix}/ui/_registry.ts` and the component files.

Gaps and cross-dependencies:

- **cmdk pulls Radix into a Base UI project.** **[V]** `cmdk` 1.1.1 depends on
  `@radix-ui/react-dialog`, `react-id`, `react-primitive`, `react-compose-refs` (caret ranges).
  shadcn's Base UI `command.tsx` imports `cmdk` directly. **[V]** cmdk's last release is v1.1.1
  (2025-03-14), last push 2025-10-29, not archived: maintained lightly. **[I]** Alternative if the
  Radix transitive packages matter: build the finder on shadcn's Combobox, which in the Base UI base
  sits on Base UI's own Combobox with no cmdk. Not required.
- **The Radix base pulls Base UI in for Combobox.** **[V]** `bases/radix/ui/combobox.tsx` imports
  `@base-ui/react` and its registry entry lists `@base-ui/react` as a dependency. So neither base is
  pure if Combobox is ever added.
- **Sortable table and chart are base-independent.** **[V]** Neither uses a primitive; the choice
  makes no difference.
- **Behaviour difference to note in the design:** **[V]** Tabs activation defaults differ (manual in
  Base UI, automatic in Radix). For view tabs, either is acceptable to WAI-ARIA; pick explicitly.
- **Migration API difference:** **[V]** Composition uses `render` in Base UI where Radix uses
  `asChild` (changelog). Only relevant when copying Radix-era examples.

## Source gaps

- Neither Base UI nor Radix documents reduced-motion behaviour; the "unmounts at once when
  animation is none" conclusion comes from reading source, not a documented contract.
- Exact installed transitive tree (and lockfile size) per base was not measured by running `init`;
  counts come from npm metadata only.
- The changelog's adoption figures ("6M+ weekly downloads", "2 to 1" picks on shadcn/create) are
  shadcn's own claims, not independently checked.
- Which style family (`nova`, `vega`, ...) `init` picks interactively was not traced beyond the
  `--defaults` preset (`base-nova`).
- cmdk's maintenance outlook is inferred from release and push dates only.
