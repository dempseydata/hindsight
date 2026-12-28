// What's data and counting rules, ported from the old What view unchanged in
// behaviour (ticket #170): the ledger rule (ADR-0028 §3), the trend-spark
// gaps (ADR-0030 §7) and the prior window (ADR-0030 §8). /api/what is
// what_data, newest day first.
import { DATA, delta, inProj, inWin, priorWin, selDays } from "./filter"

export type Section = { name: string; n: number; items: string[]; para: boolean }
export type Row = {
  id: string; p: string; d: string | null; skip?: number | null; adr?: number | null; sub?: number
  lost?: number; empty?: number; pend?: number; fail?: number; raw?: string; title?: string; sections?: Section[]; cont?: string
}
type Counts = { actions: number; decisions: number; adrs: number }
export type Key = "sessions" | keyof Counts
type Day = { ids: Set<string>; live: Set<string> } & Counts

export let WHAT: Row[] = []
let full: Record<string, Row> = {}
export let ROWS: Row[] = []
// the first synced day: a pruned session keeps its start day with no usage
// row, so the ledger can begin before the usage range does
export let FIRST: string | null = null

export function initWhat(rows: Row[]) {
  WHAT = rows
  // a continuation row (#9) is a thin pointer: the entry lives on the session's first row
  full = Object.fromEntries(rows.filter(r => !r.cont).map(r => [r.id, r]))
  // trivial (what-pass SKIP) sessions stay out of the ledger, heat and figures
  ROWS = rows.filter(r => !trivial(r))
  FIRST = rows.reduce((m, r) => r.d && m && r.d < m ? r.d : m, DATA.range[0])
}

const trivial = (r: Row) => !!(full[r.id] ?? r).skip
export const entry = (r: Row): Row => r.cont ? { ...full[r.id], d: r.d, cont: r.cont } : r
// why a session has no entry to open, whatever the filter; null when it has one or is unknown
export const noEntry = (id: string) => {
  const r = full[id]
  return !r ? null : r.skip ? "trivial, so nothing was written" : r.empty ? "empty, nothing to analyze"
    : r.lost ? "transcript pruned before analysis" : r.fail ? "analysis failed 3 runs running"
    : r.pend ? "not yet analyzed" : null
}
const secN = (r: Row, name: string) => r.sections?.find(s => s.name === name)?.n ?? 0
const counts = (r: Row): Counts => ({ actions: secN(r, "Did"), decisions: secN(r, "Decided"), adrs: r.adr || 0 })
const add = (to: Counts, r: Row) => {
  for (const [k, v] of Object.entries(counts(r)) as [keyof Counts, number][]) to[k] += v
}

// A session counts on every day it has a row; actions, decisions and ADRs
// on its first row alone, where the entry lives (ADR-0028 §3)
export function dayCounts() {
  const by: Record<string, Day> = {}
  for (const r of ROWS) {
    if (!r.d || !inProj(r.p)) continue
    const c = by[r.d] ??= { ids: new Set(), live: new Set(), actions: 0, decisions: 0, adrs: 0 }
    c.ids.add(r.id)
    if (!r.pend) c.live.add(r.id)   // analysed, or never will be: not awaiting analysis
    if (!r.cont) add(c, r)
  }
  return by
}
// a day's value under a key; null where it was not observed: on the analysis
// keys, a day whose sessions all await analysis (ADR-0030 §7)
export const dayValue = (c: Day | undefined, k: Key) =>
  k === "sessions" ? c?.ids.size ?? 0 : c && !c.live.size ? null : c?.[k] ?? 0

// the rows in view under a window test; undated rows can't be windowed —
// always shown, never silently dropped
export const inView = (win: (d: string) => boolean, rows = ROWS) =>
  rows.filter(r => inProj(r.p) && (!r.d || win(r.d)))
// a session in view on several days counts once, with its whole entry
function totals(rows: Row[]) {
  const sess = [...new Map(rows.map(r => [r.id, r])).values()]
  const tot = { sessions: sess.length, actions: 0, decisions: 0, adrs: 0 }
  for (const r of sess) add(tot, full[r.id])
  return [tot, sess] as const
}

export const KEYS: [Key, string][] = [["sessions", "sessions"], ["actions", "actions"],
  ["decisions", "decisions"], ["adrs", "ADRs"]]
// the four key figures over the window, each with its delta against the
// prior window and its trend spark over the selected days
export function figures(vis: Row[]) {
  const [tot, sess] = totals(vis), pw = priorWin(FIRST)
  // undated rows can't be windowed: in view always, in the prior window never (ADR-0030 §8)
  const prev = pw && totals(ROWS.filter(r => r.d && inProj(r.p) && pw(r.d)))[0]
  const n = (f: (r: Row) => unknown) => sess.filter(f).length
  const dim = ([["awaiting analysis", n(r => r.pend)], ["analysis failed", n(r => r.fail)], ["unrecoverable", n(r => r.lost)]] as const)
    .filter(([, v]) => v).map(([w, v]) => `${v} ${w}`).join(" · ")
  const by = dayCounts(), days = selDays(FIRST)
  return KEYS.map(([k, label]) => ({
    k, label, value: tot[k], delta: delta(tot[k], prev ? prev[k] : null), dim: k === "sessions" ? dim : "",
    days, vals: days.map(d => FIRST && d < FIRST ? null : dayValue(by[d], k)),
  }))
}

// trivial sessions the current filter leaves out, for the chip note
export const trivialCount = () => new Set(inView(inWin, WHAT.filter(trivial)).map(r => r.id)).size

// The analysis backlog (#170): sessions awaiting analysis under the project
// filter, on any day, since it is a level and not a windowed change
// (ADR-0045 §1). Its onset is the oldest such day; null with no backlog.
export function backlog() {
  const pend = ROWS.filter(r => r.pend && inProj(r.p))
  if (!pend.length) return null
  const dated = pend.flatMap(r => r.d ? [r.d] : []).sort()
  const onset = dated[0] ?? null, last = DATA.range[1]
  return {
    n: new Set(pend.map(r => r.id)).size, onset,
    days: onset && last ? (Date.parse(last) - Date.parse(onset)) / 864e5 + 1 : null,
  }
}
