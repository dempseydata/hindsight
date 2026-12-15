import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react"
import { ArrowDown, ArrowUp, CalendarDays, CircleHelp } from "lucide-react"
import { Badge } from "@/components/Badge"
import { Flagged, OnsetMarker } from "@/components/Flagged"
import { DATA, addDays, fmt, inWin, toggleDay, type delta } from "@/lib/filter"
import { FIRST, backlog, dayCounts, dayValue, entry, figures, inView, type Key, type Row } from "@/lib/what"
import { cn } from "@/lib/utils"
import { ChartContainer, type ChartConfig } from "@/components/ui/chart"
import { Area, AreaChart, YAxis } from "recharts"

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`

// What (ticket #45, restyled in #170): the display numeral, the session
// heatmap with its key figures, then the ledger. The analysis backlog takes
// the flagged-exception form on the header visual's panel.
export function What() {
  const [heatKey, setHeatKey] = useState<Key>("sessions")
  const vis = inView(inWin)
  const figs = figures(vis)
  const b = backlog()
  const flag = b && {
    word: "pending",
    strip: `${plural(b.n, "session")} awaiting analysis${b.onset ? ` since ${b.onset}, ${plural(b.days!, "day")} to the last sync` : ""} — run an analysis`,
  }
  const figure = (f: (typeof figs)[number], big = false) => (
    <Figure key={f.k} f={f} big={big} pressed={f.k === heatKey} press={() => setHeatKey(f.k)} />
  )
  return (
    <>
      <Flagged flag={flag} label="Sessions per day">
        <div className="flex items-start gap-3 px-4 pt-3 pb-2">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <CalendarDays className="size-4 text-ink2" aria-hidden />Sessions per day
            </h2>
            <p className="text-xs text-ink2">click a day to filter to it, more days to add them, shift-click for a range,
              a selected day again to remove it — a preset or clear empties the selection</p>
          </div>
          <button type="button" popoverTarget="whelp" aria-label="help" className="ml-auto rounded-md text-ink2 hover:text-ink">
            <CircleHelp className="size-4" aria-hidden />
          </button>
          {/* ADR-0028 §3's counting rule, verbatim (ADR-0030 §5) */}
          <div id="whelp" popover="auto" className="m-auto max-w-md rounded-lg border border-line bg-panel p-4 text-sm text-ink shadow-lg">
            <b>The heatmap follows the ledger rule.</b> A session counts on every local day it had usage
            (#9's rule); actions, decisions and ADRs count on the session's first day, where the entry
            lives. The heatmap and the ledger agree on which days are empty, under any project filter —
            the same invariant <code className="font-mono">what_data</code> already states for the chart.
          </div>
        </div>
        <div className="flex items-stretch gap-3 px-4 pb-3">
          <div id="numeral" className="flex w-56 shrink-0">{figure(figs[0], true)}</div>
          <Heat heatKey={heatKey} onset={b?.onset ?? null} />
          <div className="flex w-64 shrink-0 flex-col gap-1.5">{figs.slice(1).map(f => figure(f))}</div>
        </div>
      </Flagged>
      <Ledger vis={vis} />
    </>
  )
}

type Fig = ReturnType<typeof figures>[number]
function Figure({ f, big, pressed, press }: { f: Fig; big: boolean; pressed: boolean; press: () => void }) {
  const head = <span className="flex items-center justify-between gap-2 font-mono text-xs uppercase text-ink2">
    <span>{f.label}</span><Delta d={f.delta} /></span>
  return (
    <button type="button" aria-pressed={pressed} data-stat={f.label} onClick={press}
      className={cn("flex w-full rounded-md border border-line bg-well px-3 text-left hover:bg-muted aria-pressed:border-accent",
        big ? "flex-col py-2" : "flex-1 items-center gap-3 py-1")}>
      {big ? <>
        {head}
        <b className="mt-1 font-mono text-5xl font-semibold leading-none text-ink tabular-nums">{fmt(f.value)}</b>
        <small className="mt-1 text-xs text-ink2">{f.dim || " "}</small>
        <Spark days={f.days} vals={f.vals} className="mt-auto h-8" />
      </> : <>
        <span className="flex w-28 shrink-0 flex-col">
          {head}
          <b className="font-mono text-lg font-semibold leading-tight text-ink tabular-nums">{fmt(f.value)}</b>
        </span>
        <Spark days={f.days} vals={f.vals} className="h-6" />
      </>}
    </button>
  )
}

// a rounded percent against the prior window, arrow only, in ink2: What has
// no cost figure, so no delta takes a hue (ADR-0046 §5)
function Delta({ d }: { d: ReturnType<typeof delta> }) {
  const sign = d === "—" ? "" : d.direction === "up" ? "+" : d.direction === "down" ? "-" : ""
  const Arrow = d !== "—" && d.direction !== "flat" ? (d.direction === "up" ? ArrowUp : ArrowDown) : null
  return (
    <span data-delta className="inline-flex items-center gap-0.5 normal-case">
      {d === "—" ? "—" : `${sign}${d.pct}%`}{Arrow && <Arrow className="size-3" aria-hidden />}
    </span>
  )
}

// The trend spark (ADR-0046 §9a): one value per selected day, null a gap
// (ADR-0030 §7), its own peak. A null slot also breaks the line between
// non-adjacent selected days, so nothing is drawn across an unselected day
// or a gap; a lone day is a dot. Drawn at its value from the first frame:
// only the header visual animates (ADR-0046 §7).
const SPARK = { v: { label: "value", color: "var(--s1)" } } satisfies ChartConfig
function Spark({ days, vals, className }: { days: string[]; vals: (number | null)[]; className?: string }) {
  const data: { v: number | null }[] = []
  days.forEach((d, i) => {
    if (i && addDays(days[i - 1], 1) !== d) data.push({ v: null })
    data.push({ v: vals[i] })
  })
  return (
    <ChartContainer config={SPARK} aria-hidden className={cn("block aspect-auto w-full min-w-0", className)}>
      <AreaChart data={data} margin={{ top: 2, right: 2, bottom: 0, left: 2 }}>
        <YAxis hide domain={[0, (max: number) => Math.max(1, max)]} />
        <Area dataKey="v" type="linear" connectNulls={false} isAnimationActive={false}
          stroke="var(--color-v)" strokeWidth={1.5} fill="var(--color-v)" fillOpacity={0.15}
          dot={({ index, cx, cy, points }) => {
            const v = (i: number) => points[i]?.payload.v
            return v(index) != null && v(index - 1) == null && v(index + 1) == null   // a lone day
              ? <circle key={index} cx={cx} cy={cy} r={2} fill="var(--color-v)" />
              : <g key={index} />
          }}
          activeDot={false} />
      </AreaChart>
    </ChartContainer>
  )
}

// The header visual (ADR-0028): one cell per local day from the first synced
// day, Monday at top, a column per week, newest at right, with the now
// marker after the last day. Heat follows the pressed key figure; a day not
// observed under it, and the days before capture began, are hatched, never
// drawn as zero (ADR-0046 §3). Only this visual reveals on load (§7).
const LEVEL = ["fill-line", "fill-s1/25", "fill-s1/50", "fill-s1/75", "fill-s1"]
const dow = (d: string) => (new Date(d + "T00:00:00Z").getUTCDay() + 6) % 7   // Monday 0
const month = (d: string) => new Date(d + "T00:00:00Z").toLocaleString("en", { month: "short", timeZone: "UTC" })

function Heat({ heatKey, onset }: { heatKey: Key; onset: string | null }) {
  const well = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => { if (well.current) well.current.scrollLeft = well.current.scrollWidth }, [])
  const [from, to] = [FIRST, DATA.range[1]]
  const box = "min-w-0 flex-1 overflow-x-auto rounded-md bg-well p-2"
  if (!DATA.range[0] || !from || !to)
    return <div id="heat" className={box}><p className="text-sm text-ink2">no usage yet — run an analysis first</p></div>
  const by = dayCounts()
  const cs = 12, pitch = 14, top = 14, left = 28, bottom = top + 7 * pitch
  const cells = []
  let peak = 1
  for (let d = from; d <= to; d = addDays(d, 1)) peak = Math.max(peak, dayValue(by[d], heatKey) ?? 0)
  const pos = (i: number) => [left + Math.floor(i / 7) * pitch, top + (i % 7) * pitch]
  // the days of the first week before capture began: not observed
  for (let i = 0; i < dow(from); i++) {
    const [x, y] = pos(i)
    cells.push(<rect key={`pre${i}`} x={x} y={y} width={cs} height={cs} fill="url(#hatch)" aria-hidden><title>before the first synced day</title></rect>)
  }
  const labels = []
  let i = dow(from), onsetX = null, lastX = left
  for (let d = from; d <= to; d = addDays(d, 1), i++) {
    const [x, y] = pos(i), c = by[d], v = dayValue(c, heatKey), sel = inWin(d)
    lastX = x
    if (d === onset) onsetX = x - 1
    if (d.endsWith("-01")) labels.push(<text key={d} x={x} y={10} className="fill-ink3 font-mono text-xs">{month(d)}</text>)
    const tip = `sessions ${c ? c.ids.size : 0} · actions ${c?.actions ?? 0} · decisions ${c?.decisions ?? 0} · ADRs ${c?.adrs ?? 0}${v == null ? " · awaiting analysis" : ""}`
    const act = (e: MouseEvent | KeyboardEvent) => toggleDay(d, e.shiftKey)
    cells.push(
      <rect key={d} data-date={d} tabIndex={0} role="button" aria-pressed={sel} aria-current={d === to ? "date" : undefined}
        aria-label={`${d}, ${tip}`} x={x} y={y} width={cs} height={cs} rx={2}
        fill={v == null ? "url(#hatch)" : undefined} strokeWidth={sel ? 1.5 : 0}
        className={cn("cursor-pointer outline-none focus-visible:stroke-ink focus-visible:stroke-2",
          v != null && (sel && !v ? "fill-accent-tint" : LEVEL[v ? Math.ceil(v / peak * 4) : 0]), sel && "stroke-accent")}
        onClick={act} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(e) } }}>
        <title>{`${d} · ${tip}`}</title>
      </rect>)
  }
  const nowX = lastX + cs + 3
  return (
    <div id="heat" ref={well} className={box}>
      <svg width={nowX + 32} height={bottom + (onsetX == null ? 0 : 12)}
        className="motion-safe:animate-in motion-safe:fade-in motion-safe:duration-300">
        <defs>
          <pattern id="hatch" width={4} height={4} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1={0} y1={0} x2={0} y2={4} strokeWidth={1.5} className="stroke-hatch" />
          </pattern>
        </defs>
        {[[0, "Mon"], [4, "Fri"]].map(([r, l]) =>
          <text key={l} x={0} y={top + +r * pitch + 10} className="fill-ink3 font-mono text-xs">{l}</text>)}
        {labels}
        {cells}
        {onsetX != null && <OnsetMarker x={onsetX} y0={top - 2} y1={bottom} />}
        <g aria-hidden>
          <line x1={nowX} x2={nowX} y1={top - 2} y2={bottom} strokeWidth={1.5} className="stroke-accent" />
          <rect x={nowX + 3} y={top - 2} width={28} height={16} rx={3} className="fill-accent-tint" />
          <text x={nowX + 17} y={top + 10} textAnchor="middle" className="fill-accent font-mono text-xs">now</text>
        </g>
      </svg>
    </div>
  )
}

// The ledger (ADR-0030 §10): project · session · entry, grouped by day,
// each analysed session a <details> row that expands to its entry. A status
// is a badge on its tint carrying its word; a record a neutral chip. The
// session anchor /what#<sid> (ADR-0023) opens and scrolls to the first row
// carrying the id, once, and never touches the filter.
const SECTION_LABEL: Record<string, string> = { Did: "Actions", Decided: "Decisions" }

function Inline({ s }: { s: string }) {
  return <>{s.split(/(\*\*.+?\*\*|`[^`]+`)/g).map((t, i) =>
    /^\*\*.+\*\*$/.test(t) ? <b key={i}>{t.slice(2, -2)}</b>
      : /^`.+`$/.test(t) ? <code key={i} className="font-mono text-xs text-accent">{t.slice(1, -1)}</code> : t)}</>
}

function Ledger({ vis }: { vis: Row[] }) {
  const want = decodeURIComponent(location.hash.slice(1))
  const anchored = useRef(false)
  const found = !!want && vis.some(r => r.id === want && !r.lost && !r.empty && !r.pend)
  useEffect(() => {
    if (!found || anchored.current) return
    const el = document.querySelector<HTMLDetailsElement>(`#ledger details[data-id="${CSS.escape(want)}"]`)
    if (el) { el.open = true; el.scrollIntoView(); anchored.current = true }
  })
  const out = []
  let day: string | null | undefined
  for (const v of vis) {
    if (v.d !== day) { day = v.d; out.push(<h3 key={`d${day}`} className="border-t border-line bg-well px-4 py-1 font-mono text-xs text-ink2">{day ?? "undated"}</h3>) }
    out.push(<LedgerRow key={`${v.id}@${v.d}`} r={entry(v)} />)
  }
  return (
    <section aria-label="ledger" className="overflow-hidden rounded-lg border border-line bg-panel">
      <div className="flex gap-4 bg-well px-4 py-1.5 font-mono text-xs uppercase text-ink3">
        <span className="w-44 shrink-0">project</span><span className="flex-1">session</span><span>entry</span>
      </div>
      <div id="ledger">
        {out.length ? out : <p className="px-4 py-3 text-sm text-ink2">no sessions in this window</p>}
        {want && !found && <p className="px-4 py-3 text-sm text-ink2">{`session ${want} is outside the current filter — widen the window or project chips`}</p>}
      </div>
    </section>
  )
}

const line = "flex items-baseline gap-4 px-4 py-1.5 text-sm"
function LedgerRow({ r }: { r: Row }) {
  const proj = <span className="w-44 min-w-0 shrink-0"><Badge title={r.p} className="max-w-full truncate align-middle">{r.p}</Badge></span>
  const sess = (mark: ReactNode, text: ReactNode) => (
    <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-1.5">
      {mark}
      {r.cont && <Badge>{r.cont}</Badge>}
      {r.sub && <Badge title="subagent transcripts filed under this session — their tokens count here">{plural(r.sub, "subagent")}</Badge>}
      {text}
    </span>)
  const dim = (t: string) => <span className="text-ink2">{t}</span>
  const srow = (mark: ReactNode, text: string, end: ReactNode = null) =>
    <div className={cn("row border-t border-line", line)}>{proj}{sess(mark, dim(text))}{end}</div>
  if (r.lost) return srow(<Badge role="problem">lost</Badge>, "transcript pruned before analysis — unrecoverable")
  if (r.empty) return srow(<Badge>empty</Badge>, "empty session — nothing to analyze")
  if (r.pend) return srow(<Badge role="caution">pending</Badge>, "synced, not yet analyzed — run an analysis",
    // its entry is not observed yet: hatched, never an empty count
    <span title="not yet analyzed" className="h-3 w-24 shrink-0 self-center rounded-sm bg-(image:--hatch-fill)" />)
  const summary = (body: ReactNode) => (
    <details className="row group border-t border-line" data-id={r.id} data-day={r.d ?? ""}>
      {body}
    </details>)
  const sum = cn("cursor-pointer list-none hover:bg-muted", line)
  if (r.title == null)
    return summary(<>
      <summary className={sum}>{proj}{sess(<Badge role="problem">refused</Badge>, dim("no entry — the model refused this session (defect #38)"))}</summary>
      <pre className="whitespace-pre-wrap px-4 pb-3 pl-10 font-mono text-xs text-ink2">{r.raw}</pre>
    </>)
  const n = (name: string) => r.sections?.find(s => s.name === name)?.n ?? 0
  return summary(<>
    <summary className={sum}>
      {proj}{sess(null, <span className="min-w-0 text-ink"><Inline s={r.title} /></span>)}
      <span className="shrink-0 font-mono text-xs text-ink2">
        {`${plural(n("Did"), "action")} · ${plural(n("Decided"), "decision")}`}
        {(r.adr ?? 0) >= 1 && <Badge className="ml-2">{`${r.adr} ADR`}</Badge>}
      </span>
    </summary>
    <div className="px-4 pb-3 pl-10 text-sm text-ink">
      {(r.sections ?? []).map(s => (
        <div key={s.name}>
          <h4 className="mt-2 font-mono text-xs font-semibold uppercase text-ink2">{SECTION_LABEL[s.name] ?? s.name}</h4>
          {s.para ? <p><Inline s={s.items[0]} /></p>
            : <ul className="list-disc pl-5">{s.items.map((it, i) => <li key={i}><Inline s={it} /></li>)}</ul>}
        </div>))}
    </div>
  </>)
}
