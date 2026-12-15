// Where's data and its rules, ported from the old Where view unchanged in
// behaviour (ticket #171): the stat cards' prior window (ADR-0030 §8), the
// league's all-time 5-call floor and dual lens (#48), the error groups
// (ADR-0027), the reliability and hook panels. /api/where is where_data.
import { DATA, S, addDays, delta, fmt, inProj, inWin, priorWin, selDays } from "./filter.ts"

type T4 = [number, number, number, number]
export type Tool = { d: string | null; p: string; ty: string; c: string; n: number; e: number; nu: number; durs: number[]; mt?: string }
export type Err = { d: string | null; p: string; ty: string; c: string; sid: string; mt?: string; l?: string; t?: string }
export type WhereData = {
  tools: Tool[]
  lens: { ty: string; c: string; d: string; p: string; t: T4 }[]
  sess: { p: string; d: string | null; t: T4; na?: number }[]
  subd: { d: string; p: string; t: T4 }[]
  cs: { ty: string; c: string; s: number[] }[]
  models: { d: string; p: string; m: string; n: number; t: T4 }[]
  lat: { d: string; p: string | null; m: string; durs: number[] }[]
  hooks: { d: string | null; ev: string; n: number; durs: number[] }[]   // (day, event) groups (#176)
  retries: { d: string; p: string | null; sid: string; m: string; ex: boolean; ms: number | null }[]
  conn: { d: string; p: string | null; sid: string; srv: string; st: string; ms: number | null }[]
  errs: Err[]
  sunk: { p: string | null; cat: string; pl: string | null; name: string; tok: number }[]
  med: Record<string, { med: number; n: number }>
  cov: { usage_sessions: number; src: Record<string, number>; sessions: number; span: [string | null, string | null]
    src_span: Record<string, [string | null, string | null]>; otel: string; hook: string | null; excluded: number }
  cats: { t: string; on: boolean }[]
}
export let WHERE: WhereData

export const fmtMs = (v: number) => v >= 60000 ? (v / 60000).toFixed(1) + "min"
  : v >= 1000 ? (v / 1000).toFixed(1) + "s" : Math.round(v) + "ms"
export const pct = (durs: number[], q: number) => durs.length ? durs[Math.ceil(durs.length * q / 100) - 1] : null
export const val4 = (t: number[]) => t[0] + t[1] + t[2] + (S.hideCR ? 0 : t[3])
// undated rows can't be windowed — project filter only, never dropped
export const keep = (r: { d: string | null; p: string | null }) => r.d ? (inWin(r.d) && inProj(r.p!)) : inProj(r.p!)
const merged = (durs: number[][]) => durs.flat().sort((a, b) => a - b)
type Acc = { n: number; e: number; nu: number; durs: number[][]; perDay: Record<string, number>; errDay: Record<string, number> }
const acc = (): Acc => ({ n: 0, e: 0, nu: 0, durs: [], perDay: {}, errDay: {} })
// per-day calls (and errors) shared by league, mcp and cli
const bump = (o: Acc, r: Tool) => {
  o.n += r.n; o.e += r.e; o.nu += r.nu; o.durs.push(r.durs)
  if (!r.d) return
  o.perDay[r.d] = (o.perDay[r.d] || 0) + r.n
  if (r.e) o.errDay[r.d] = (o.errDay[r.d] || 0) + r.e
}
const lat = (o: Acc) => { const d = merged(o.durs); return { p50: pct(d, 50), p95: pct(d, 95), max: d.at(-1) ?? null } }

// ---------- bottleneck flags (ADR-0045, ADR-0050) ----------
// The thresholds, ADR-0045 §3's, in this one place. Judged on raw values;
// not tuned at build (§8).
export const ERR_RATIO = 2, ERR_STEP = 3, ERR_CALLS = 20
export const LAT_SLOW = 1.5, LAT_FAST = 0.67, LAT_SAMPLES = 30
export const FAIL_RATIO = 2, FAIL_STEP = 3
export const TOK_CHANGE = 0.5

// a flag: its word, the current figure and the prior one, ready to render
export type Flag = { word: string; now: string; was: string }
// one decimal, a trailing .0 dropped (ADR-0049 §5)
const dec1 = (v: number) => String(Math.round(v * 10) / 10)
type Calls = { n: number; e: number }
const rate = (o: Calls) => dec1(o.e / o.n * 100) + "%"

// errors: rate ≥ 2× prior and ≥ 3 more errors, ≥ 20 calls in each window;
// from zero, "new errors", never a ratio
export function errorFlag(cur: Calls, prior: Calls) {
  if (cur.n < ERR_CALLS || prior.n < ERR_CALLS || cur.e < prior.e + ERR_STEP) return null
  if (cur.e * prior.n < ERR_RATIO * prior.e * cur.n) return null   // cross-multiplied: no float edge
  const word = prior.e ? `${dec1(cur.e * prior.n / (prior.e * cur.n))}× errors` : "new errors"
  return { word, now: rate(cur), was: rate(prior) } satisfies Flag
}

// latency: p50 ≥ 1.5× prior "slower", ≤ 0.67× "faster", ≥ 30 duration
// samples in each window; p95 never drives it. Sorted durations: unpaired
// calls carry none, so they are not samples
export function latencyFlag(cur: number[], prior: number[]) {
  if (cur.length < LAT_SAMPLES || prior.length < LAT_SAMPLES) return null
  const now = pct(cur, 50)!, was = pct(prior, 50)!, r = now / was
  if (!was) return null   // a zero prior has no ratio, as tokens from zero
  const word = r >= LAT_SLOW ? "slower" : r <= LAT_FAST ? "faster" : null
  return word ? { word, now: fmtMs(now), was: fmtMs(was) } satisfies Flag : null
}
// MCP failures: `failed` ≥ 2× prior and ≥ 3 more, no floor; from zero,
// "new failures", never a ratio
export function failureFlag(cur: number, prior: number) {
  if (cur < prior + FAIL_STEP || cur < FAIL_RATIO * prior) return null
  return { word: prior ? `${dec1(cur / prior)}× failures` : "new failures", now: String(cur), was: String(prior) } satisfies Flag
}
// tokens: |change| ≥ 50% on a card's own figure, judged raw; the badge reads
// delta()'s percent as the card shows it. A zero prior is no coverage: no flag
export function tokenFlag(cur: number, prior: number) {
  const d = delta(cur, prior)
  if (d === "—" || Math.abs(cur - prior) < TOK_CHANGE * prior) return null
  return { word: `${d.direction === "up" ? "+" : "-"}${d.pct}%`, now: fmt(cur), was: fmt(prior) } satisfies Flag
}
// the prior window's durations per key, filtered by project as the panel is
type Durs = { d: string | null; p: string | null; durs: number[] }
function priorDurs<R extends Durs>(rows: R[], pw: ((d: string) => boolean) | null, key: (r: R) => string | null) {
  const o: Record<string, number[][]> = Object.create(null)
  if (pw) for (const r of rows) {
    const k = key(r)
    if (k != null && r.d && pw(r.d) && inProj(r.p!)) (o[k] ??= []).push(r.durs)
  }
  return (k: string, cur: number[]) => pw ? latencyFlag(cur, merged(o[k] || [])) : null
}

// Which signals have no baseline under the current selection, and why: one
// entry per reason. Empty means every signal was compared (ADR-0045 §4).
// No synced day (an empty store): nothing to compare, nothing to say.
const SIGNALS = ["errors", "latency", "tokens", "MCP failures"]
export function noBaseline() {
  const first = DATA.range[0]
  if (!first) return []
  const reason = S.days.size ? "day set selected" : !S.tFrom ? "all selected"
    : !priorWin(first) ? "prior window starts before the first synced day" : null
  if (reason) return [{ reason, signals: SIGNALS }]
  // model latency and MCP failures are OTEL-fed; tool latency and errors come from transcripts
  return [...otelPrior() ? [] : [{ reason: "prior window starts before OTEL coverage", signals: ["model latency", "MCP failures"] }],
    ...sourceChange() ? [{ reason: "prior window crosses a token-source change", signals: ["tokens"] }] : []]
}
// the prior window for an OTEL-fed signal: none if it starts before OTEL capture
const otelPrior = () => priorWin(DATA.range[0]) && priorWin(WHERE.cov.otel)
// a token-source boundary in the prior or current window (ADR-0049 §1): a
// source's first day after the token rows' first, or its last before their last
function sourceChange() {
  const [first, last] = WHERE.cov.span, pw = priorWin(DATA.range[0])
  return !!pw && Object.values(WHERE.cov.src_span).some(([a, b]) =>
    [a && first && a > first ? a : null, b && last && b < last ? b : null].some(d => d && (pw(d) || inWin(d))))
}

// the spark system: one shared 30-calendar-day axis, own peak per spark
// (empty db: no anchor day, no axis)
export let AXIS: string[] = []
// membership is all-time >=5 calls (stable across window changes); first and
// last used are all-time facts, not window-scoped
const allCalls: Record<string, number> = {}, allSpan: Record<string, [string, string]> = {}

export function initWhere(w: WhereData) {
  WHERE = w
  AXIS = DATA.range[1] ? Array.from({ length: 30 }, (_, i) => addDays(DATA.range[1]!, i - 29)) : []
  for (const r of w.tools) {
    if (!r.ty) continue
    const k = r.ty + "|" + r.c
    allCalls[k] = (allCalls[k] || 0) + r.n
    if (r.d) {
      const s = allSpan[k] ??= [r.d, r.d]
      if (r.d < s[0]) s[0] = r.d
      if (r.d > s[1]) s[1] = r.d
    }
  }
}

// the header chart: per-day token rows under the project filter, every
// calendar day from the first synced one, a missing day null (a gap)
export function chartDays() {
  const by: Record<string, number[]> = {}
  for (const r of DATA.days) {
    if (!inProj(r.p)) continue
    const t = by[r.d] ??= [0, 0, 0, 0]
    r.t.forEach((n, k) => t[k] += n)
  }
  const rows: { d: string; t: number[] | undefined }[] = []
  if (DATA.range[0]) for (let d = DATA.range[0]; d <= DATA.range[1]!; d = addDays(d, 1)) rows.push({ d, t: by[d] })
  return rows
}

// the stat cards' per-day sums under the project filter, undated under "":
// input, output, cache create, cache read, sessions, tool calls, errors,
// subagents — then unpaired calls (#36) and subagent tokens (#13)
function cardDays() {
  const by: Record<string, number[]> = {}, at = (d: string | null) => by[d || ""] ??= Array(10).fill(0)
  for (const r of DATA.days) if (inProj(r.p)) r.t.forEach((n, k) => at(r.d)[k] += n)
  // #13: subagents spawned by sessions, first-day attributed like the sessions card
  for (const s of WHERE.sess) if (inProj(s.p)) { const o = at(s.d); o[4]++; o[7] += s.na || 0 }
  for (const r of WHERE.tools) if (inProj(r.p)) { const o = at(r.d); o[5] += r.n; o[6] += r.e; o[8] += r.nu }
  for (const r of WHERE.subd) if (inProj(r.p)) at(r.d)[9] += val4(r.t)
  return by
}
// [label, index, cost]: a cost card hues a rise (ADR-0046 §5)
const CARDS: [string, number, boolean][] = [["input", 0, true], ["output", 1, true], ["cache create", 2, true],
  ["cache read", 3, true], ["sessions", 4, false], ["tool calls", 5, false], ["errors", 6, true], ["subagents", 7, false]]
export function cards() {
  const by = cardDays(), first = DATA.range[0], pw = priorWin(first), days = selDays(first)
  // a window's sums; undated rows can't be windowed — always in view,
  // never in the prior window (ADR-0030 §8)
  const sum = (win: (d: string) => boolean, undated: boolean) => Object.entries(by).reduce((a, [d, v]) =>
    (d ? win(d) : undated) ? a.map((x, k) => x + v[k]) : a, Array(10).fill(0) as number[])
  const t = sum(inWin, true), prev = pw && sum(pw, false), judged = !sourceChange()
  // #36: unpaired calls are unknown, not ok — named, never added to errors;
  // #13: the share of the view's tokens subagents spent
  const all = val4(t)
  const dim: Record<number, string> = { 6: t[8] ? `+${t[8]} unknown` : "", 7: `${all ? Math.round(t[9] / all * 100) : 0}% of tokens` }
  // a token card (the numeral, k 0–3) judges its own figure (ADR-0045 §3)
  const card = (label: string, f: (v: number[]) => number, cost: boolean, k = -1, tok = k < 4) => ({
    label, value: f(t), delta: delta(f(t), prev ? f(prev) : null), cost, dim: dim[k] ?? "",
    days, vals: days.map(d => first && d < first ? null : by[d] ? f(by[d]) : 0),
    flag: tok && prev && judged ? tokenFlag(f(t), f(prev)) : null,
  })
  // the display numeral: every token the window spent, under the cache-read toggle
  return { numeral: card("tokens", val4, true), cards: CARDS.map(([label, k, cost]) => card(label, v => v[k], cost, k)) }
}

export type LeagueRow = Acc & { k: string; ty: string; c: string; days: Set<string>; proj: Record<string, number>
  mcp: Record<string, number>; msg?: number; sess?: number; span: [string, string]; lat: ReturnType<typeof lat>; errs: Err[]
  flag: Flag | null }
// the league over the switched-on categories; a type without a chip fails
// open, so a future category renders until it has a chip, never vanishes
export function league(on: Set<string>) {
  const known = new Set(WHERE.cats.map(c => c.t))
  const g: Record<string, LeagueRow> = {}, catErr: Record<string, number> = {}, errs: Record<string, Err[]> = {}
  let unclassified = 0, hidden = 0, hiddenErr = 0
  // the prior window's calls and errors per consumer, filtered as the panel is
  const pw = priorWin(DATA.range[0]), prior: Record<string, Calls> = {}
  for (const r of WHERE.errs) if (r.ty && keep(r)) (errs[r.ty + "|" + r.c] ??= []).push(r)
  for (const r of WHERE.tools) {
    if (!r.ty) { if (keep(r)) unclassified += r.n; continue }
    if (keep(r)) catErr[r.ty] = (catErr[r.ty] || 0) + r.e
    if (known.has(r.ty) && !on.has(r.ty)) {
      if (keep(r)) { hidden += r.n; hiddenErr += r.e }
      continue
    }
    const k = r.ty + "|" + r.c
    if (pw && r.d && pw(r.d) && inProj(r.p)) { const q = prior[k] ??= { n: 0, e: 0 }; q.n += r.n; q.e += r.e }
    if (!keep(r)) continue
    const o = g[k] ??= { ...acc(), k, ty: r.ty, c: r.c, days: new Set(), proj: {}, mcp: {},
      span: allSpan[k] ?? ["—", "—"], lat: { p50: null, p95: null, max: null }, errs: errs[k] ?? [], flag: null }
    bump(o, r)
    if (r.d) o.days.add(r.d)
    o.proj[r.p] = (o.proj[r.p] || 0) + r.n
    if (r.mt) o.mcp[r.mt] = (o.mcp[r.mt] || 0) + r.n
  }
  for (const r of WHERE.lens) {
    const o = g[r.ty + "|" + r.c]
    if (o && keep(r)) o.msg = (o.msg || 0) + val4(r.t)
  }
  const sessTok = WHERE.sess.map(s => keep(s) ? val4(s.t) : 0)
  for (const r of WHERE.cs) {
    const o = g[r.ty + "|" + r.c]
    if (o) o.sess = r.s.reduce((a, i) => a + sessTok[i], 0)
  }
  for (const o of Object.values(g)) {
    o.lat = lat(o)
    if (pw) o.flag = errorFlag(o, prior[o.k] ?? { n: 0, e: 0 })
  }
  const rows = Object.values(g).filter(o => allCalls[o.k] >= 5)
    .sort((a, b) => (b.msg || 0) - (a.msg || 0) || b.n - a.n)
  const tail = Object.values(g).filter(o => allCalls[o.k] < 5).sort((a, b) => b.n - a.n)
  return { rows, tail, catErr, hidden, hiddenErr, unclassified }
}

// #33: the errors behind a consumer's count — grouped by exact error line
// (the server derived it), count-first; a NULL text counted, never dropped
export function errorGroups(rows: Err[]) {
  const by: Record<string, Err[]> = {}
  let uncaptured = 0
  for (const r of rows) {
    if (r.t == null) { uncaptured++; continue }
    (by[r.l!] ??= []).push(r)
  }
  return { groups: Object.entries(by).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])), uncaptured }
}

export function models() {
  const g: Record<string, { n: number; t: number[] }> = Object.create(null)
  const perDay: Record<string, Record<string, number>> = Object.create(null)
  for (const r of WHERE.models) {
    if (!keep(r)) continue
    const o = g[r.m] ??= { n: 0, t: [0, 0, 0, 0] }
    o.n += r.n; r.t.forEach((n, k) => o.t[k] += n)
    const pd = perDay[r.m] ??= Object.create(null)
    pd[r.d] = (pd[r.d] || 0) + r.n
  }
  const l: Record<string, number[][]> = Object.create(null)
  for (const r of WHERE.lat) if (keep(r)) (l[r.m] ??= []).push(r.durs)
  const flag = priorDurs(WHERE.lat, otelPrior(), r => r.m)
  return Object.entries(g).sort((a, b) => b[1].t[1] - a[1].t[1]).map(([m, o]) => {
    const durs = merged(l[m] || [])
    return { m, ...o, perDay: perDay[m] || {}, p50: pct(durs, 50), p95: pct(durs, 95), flag: flag(m, durs) }
  })
}

export function mcp() {
  // null-prototype maps: a server, tool or program named __proto__ or constructor is data
  const srv: Record<string, { n: number; e: number; tools: Record<string, Acc> }> = Object.create(null)
  for (const r of WHERE.tools) {
    if (r.ty !== "mcp" || !keep(r)) continue
    const s = srv[r.c] ??= { n: 0, e: 0, tools: Object.create(null) }
    s.n += r.n; s.e += r.e
    bump(s.tools[r.mt || "?"] ??= acc(), r)
  }
  const flag = priorDurs(WHERE.tools, priorWin(DATA.range[0]), r => r.ty === "mcp" ? r.c + "|" + (r.mt || "?") : null)
  return Object.entries(srv).sort((a, b) => b[1].n - a[1].n).map(([name, s]) => ({
    name, n: s.n, e: s.e,
    tools: Object.entries(s.tools).sort((a, b) => b[1].n - a[1].n)
      .map(([tool, t]) => ({ tool, ...t, ...lat(t), flag: flag(name + "|" + tool, merged(t.durs)) })),
  }))
}

export function cli() {
  const g: Record<string, Acc & { proj: Set<string> }> = Object.create(null)
  for (const r of WHERE.tools) {
    if (r.ty !== "cli" || !keep(r)) continue
    const o = g[r.c] ??= { ...acc(), proj: new Set() }
    o.proj.add(r.p)
    bump(o, r)
  }
  const flag = priorDurs(WHERE.tools, priorWin(DATA.range[0]), r => r.ty === "cli" ? r.c : null)
  const all = Object.entries(g).sort((a, b) => b[1].n - a[1].n).map(([c, o]) => ({ c, ...o, ...lat(o), flag: flag(c, merged(o.durs)) }))
  return { main: all.filter(o => allCalls["cli|" + o.c] >= 5), lump: all.filter(o => allCalls["cli|" + o.c] < 5) }
}

// all-time, filesystem-of-today; project chips apply, the window doesn't
export function sunk() {
  const byProj: Record<string, WhereData["sunk"]> = {}
  for (const r of WHERE.sunk) {
    if (r.p && !inProj(r.p)) continue
    (byProj[r.p ?? ""] ??= []).push(r)
  }
  return Object.keys(byProj).sort((a, b) => a === "" ? -1 : b === "" ? 1
    : (WHERE.med[b]?.med || 0) - (WHERE.med[a]?.med || 0)).map(p => {
    const rows = byProj[p]
    const cats: Record<string, WhereData["sunk"]> = {}
    for (const r of rows) (cats[r.cat] ??= []).push(r)
    const skills = cats.skill || [], cmds = cats.command || []
    const tok = (rs: WhereData["sunk"] = []) => rs.reduce((a, r) => a + r.tok, 0)
    const byPlugin: Record<string, WhereData["sunk"]> = {}
    for (const r of [...skills, ...cmds]) (byPlugin[r.pl || "(standalone)"] ??= []).push(r)
    return { p, claudeMd: cats["claude-md"] || [], cmTok: tok(cats["claude-md"]), mcpTok: tok(cats.mcp), skills: skills.length,
      cmds: cmds.length, med: WHERE.med[p],
      plugins: Object.entries(byPlugin).sort((a, b) => b[1].length - a[1].length)
        .map(([pl, list]) => ({ pl, list: [...list].sort((a, b) => b.tok - a.tok), cat: tok(list) })) }
  })
}

export function hooks() {
  const g: Record<string, { n: number; dur: number[]; perDay: Record<string, number> }> = {}
  for (const h of WHERE.hooks) {
    if (h.d && !inWin(h.d)) continue     // user-scope: no project filter
    const o = g[h.ev] ??= { n: 0, dur: [], perDay: {} }
    o.n += h.n
    o.dur.push(...h.durs)
    if (h.d) o.perDay[h.d] = (o.perDay[h.d] || 0) + h.n
  }
  return Object.entries(g).sort((a, b) => b[1].n - a[1].n).map(([ev, o]) => {
    o.dur.sort((a, b) => a - b)
    return { ev, ...o, p50: pct(o.dur, 50), p95: pct(o.dur, 95) }
  })
}

// reliability (#14): retries and wall time lost, never spend; event grain,
// so the session ids ride along as the evidence
export function retries() {
  const g: Record<string, { n: number; ex: number; ms: number; perDay: Record<string, number>; exDay: Record<string, number>; sids: Set<string> }> = {}
  for (const r of WHERE.retries) {
    if (!keep(r)) continue
    const o = g[r.m] ??= { n: 0, ex: 0, ms: 0, perDay: {}, exDay: {}, sids: new Set() }
    if (r.ex) { o.ex++; o.ms += r.ms || 0; o.exDay[r.d] = (o.exDay[r.d] || 0) + 1 }
    else { o.n++; o.perDay[r.d] = (o.perDay[r.d] || 0) + 1 }
    o.sids.add(r.sid)
  }
  return Object.entries(g).sort((a, b) => b[1].ms - a[1].ms || b[1].n - a[1].n).map(([m, o]) => ({ m, ...o }))
}
export function connections() {
  const g: Record<string, { n: number; f: number; durs: number[]; perDay: Record<string, number>; errDay: Record<string, number>; sids: Set<string> }> = Object.create(null)
  // the prior window's failures per server, filtered by project as the panel is (OTEL-fed)
  const pw = otelPrior(), prior: Record<string, number> = Object.create(null)
  for (const r of WHERE.conn) {
    if (pw && r.st === "failed" && r.d && pw(r.d) && inProj(r.p!)) prior[r.srv] = (prior[r.srv] || 0) + 1
    if (!keep(r) || r.st === "disconnected") continue   // a clean close, not an attempt
    const o = g[r.srv] ??= { n: 0, f: 0, durs: [], perDay: {}, errDay: {}, sids: new Set() }
    o.n++
    o.perDay[r.d] = (o.perDay[r.d] || 0) + 1
    if (r.st === "failed") { o.f++; o.errDay[r.d] = (o.errDay[r.d] || 0) + 1; o.sids.add(r.sid) }
    else if (r.ms != null) o.durs.push(r.ms)   // time-to-fail is not connect time
  }
  return Object.entries(g).sort((a, b) => b[1].f / b[1].n - a[1].f / a[1].n || b[1].n - a[1].n).map(([s, o]) => {
    o.durs.sort((a, b) => a - b)
    return { s, ...o, p50: pct(o.durs, 50), flag: pw ? failureFlag(o.f, prior[s] || 0) : null }
  })
}
