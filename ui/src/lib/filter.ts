// Filter state shared by every view (ADR-0028; CONTEXT.md, Filter state),
// ported from the old views' filter script unchanged in behaviour (ticket #169): the
// same sessionStorage key and shape, so a selection carries between an old
// view and the bundle during the cut-over. The selection is a set of days; a
// preset range applies only while the set is empty. Only the DOM syncing is
// gone: the shell re-renders on subscribe() instead.
export type Breakage = { id: number; tier: string; condition: number; heading: string; text: string }
export type Shell = {
  days: { d: string; p: string; t: number[] }[]
  range: [string | null, string | null]
  chips: string[]
  hidden: string[]
  tail: number
  sessions: number
  synced: string | null
  breakage: Breakage[]
}

export const S = {
  active: new Set<string>(), days: new Set<string>(), tFrom: null as string | null,
  tTo: null as string | null, hideCR: false, preset: "14" as string | null, reveal: false,
}
export let DATA: Shell
const subs: (() => void)[] = []
let version = 0

export const fmt = (n: number | null | undefined) => n == null ? "—" : n >= 1e9 ? (n / 1e9).toFixed(1) + "B"
  : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : "" + n
export const inWin = (d: string) => S.days.size ? S.days.has(d)
  : !S.tFrom || (d >= S.tFrom && d <= (S.tTo || S.tFrom))
export const inProj = (p: string) => S.active.size === 0 || S.active.has(p)
// the last day of the window, for coverage notes; null when it is "all"
export const winEnd = () => S.days.size ? [...S.days].sort().at(-1) : S.tTo || S.tFrom

export function addDays(d: string, n: number) {
  const t = new Date(d + "T00:00:00Z")
  t.setUTCDate(t.getUTCDate() + n)
  return t.toISOString().slice(0, 10)
}
// `first` is the view's first synced day. The selected days, in date
// order: the set, else the preset range, else every synced day.
export function selDays(first: string | null) {
  if (S.days.size) return [...S.days].sort()
  const out: string[] = []
  for (let d = S.tFrom || first; d && d <= (S.tTo || DATA.range[1]!); d = addDays(d, 1)) out.push(d)
  return out
}
// the equal-length prior window as a day test, or null: none under a day set
// or all, and none unless it lies wholly inside the synced range
export function priorWin(first: string | null) {
  if (S.days.size || !S.tFrom || !first) return null
  const n = (Date.parse(S.tTo!) - Date.parse(S.tFrom)) / 864e5 + 1
  const from = addDays(S.tFrom, -n), to = addDays(S.tFrom, -1)
  if (from < first) return null
  return (d: string) => d >= from && d <= to
}
// a rounded percent against the prior window; `—` with none or nothing in it.
// The arithmetic of the old views' delta(), as data in harness/baselines/deltas.json's form
export function delta(cur: number, prev: number | null | undefined) {
  if (!prev) return "—" as const
  const p = Math.round((cur - prev) / prev * 100)
  return { direction: p > 0 ? "up" : p < 0 ? "down" : "flat", pct: Math.abs(p) }
}

export function applyPreset(w: string) {
  S.preset = w
  S.days.clear()
  // empty db: no last day to anchor to — presets degrade to "all" (ticket #50)
  if (w === "all" || !DATA.range[1]) S.tFrom = S.tTo = null
  else { S.tTo = DATA.range[1]; S.tFrom = addDays(S.tTo, 1 - +w) }
  changed()
}
let lastClicked: string | null = null   // the anchor of a shift-click range; a gesture, not filter state
export function toggleDay(d: string, range: boolean) {
  S.preset = S.tFrom = S.tTo = null   // a day click overrides the preset; an emptied set reads all
  if (range && lastClicked) {
    const [a, b] = [lastClicked, d].sort()
    for (let x = a; x <= b; x = addDays(x, 1)) S.days.add(x)
  } else S.days.has(d) ? S.days.delete(d) : S.days.add(d)
  lastClicked = d
  changed()
}
export function toggleChip(p: string) {
  S.active.has(p) ? S.active.delete(p) : S.active.add(p)
  changed()
}
// the ⌘K finder chooses one project, as How's ?p= does
export function choose(p: string) {
  S.active = new Set([p])
  changed()
}
// hide cache reads (Where only): reshapes the token chart, the numeral and
// the league's token columns; kept with the filter as before
export function setHideCR(v: boolean) {
  S.hideCR = v
  changed()
}
export function toggleReveal() {
  S.reveal = !S.reveal
  // un-revealing must never leave an invisible active filter (ADR-0009)
  if (!S.reveal) DATA.hidden.forEach(p => S.active.delete(p))
  changed()
}

export function changed() { version++; subs.forEach(f => f()); save() }
export const subscribe = (f: () => void) => { subs.push(f); return () => { subs.splice(subs.indexOf(f), 1) } }
export const snapshot = () => version

// Saved per tab in sessionStorage on every change, restored ahead of the
// first render. Gone when the tab closes; a reload keeps the filter.
function save() {
  try { sessionStorage.setItem("filter", JSON.stringify({ ...S, active: [...S.active], days: [...S.days] })) }
  catch { /* private mode etc. — the filter just won't survive the tab */ }
}
function restore() {
  try {
    const f = JSON.parse(sessionStorage.getItem("filter")!)
    if (!f) return false
    S.reveal = !!f.reveal
    // only a chip on show may come back active (ADR-0009): a hidden project's
    // chip is dropped unless the reveal state that showed it is restored too
    const shown = new Set(S.reveal ? DATA.chips : DATA.chips.filter(p => !DATA.hidden.includes(p)))
    S.active = new Set((f.active as string[]).filter(p => shown.has(p)))
    S.hideCR = !!f.hideCR
    if (f.preset) applyPreset(f.preset)   // re-anchor to today's last day
    else { S.preset = null; S.tFrom = f.tFrom; S.tTo = f.tTo; S.days = new Set(f.days || []); changed() }
    return true
  } catch { return false }
}
// Called once with the shell's JSON, before the first render.
export function init(data: Shell) {
  DATA = data
  restore() || applyPreset("14")
}
