import { useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react"
import { Activity, ChartColumn, CircleHelp, Cpu, Hourglass, Plug, Terminal, Trophy, Zap } from "lucide-react"
import { Bar, BarChart, XAxis, YAxis } from "recharts"
import { Badge } from "@/components/Badge"
import { BarSpark, Delta, Spark } from "@/components/Spark"
import { ChartContainer, type ChartConfig } from "@/components/ui/chart"
import { DATA, S, fmt, inWin, setHideCR, toggleDay, winEnd } from "@/lib/filter"
import {
  AXIS, WHERE, cards, chartDays, cli, connections, errorGroups, fmtMs, hooks, league, mcp, models, retries,
  noBaseline, sunk, type Flag, type LeagueRow,
} from "@/lib/where"
import { cn } from "@/lib/utils"

const dash = <span className="text-ink3">—</span>
const ms = (v: number | null | undefined) => v == null ? dash : fmtMs(v)
const tcount = (k: string) => WHERE.cov.src[k] || 0

// Where (ticket #48, restyled in #171): the display numeral, the token chart
// and the key-figures column, then the panels in ADR-0046 §9b's order. Rows
// and cards are plain blocks, so a later flag can take the caution form
// (ADR-0045 §3, §5) without a density change.
export function Where() {
  const cov = WHERE.cov
  // the category chips scope the league, so the strip reads the same rows
  const [on, setOn] = useState(() => new Set(WHERE.cats.filter(c => c.on).map(c => c.t)))
  const l = league(on), m = models(), x = mcp(), c = cli(), cs = connections(), tc = cards()
  // the flagged rows in panel order, as the strip names them, each with its row's own key
  const flagged: Flagged[] = [
    ...[tc.numeral, ...tc.cards].map(o => ["Tokens per day", o.label, o.flag, o.label] as const),
    ...l.rows.map(o => ["Consumer league", o.c, o.flag, o.k] as const),
    ...m.map(o => ["Models", o.m, o.flag, o.m] as const),
    ...x.flatMap(s => s.tools.map(t => ["MCP servers", `${s.name}/${t.tool}`, t.flag, `${s.name}/${t.tool}`] as const)),
    ...c.main.map(o => ["CLI tools", o.c, o.flag, o.c] as const),
    ...cs.map(o => ["Reliability", o.s, o.flag, o.s] as const),
  ]
  return (
    <>
      {/* coverage honesty: one global line, visible (ADR-0030 §4) */}
      <p id="wcov" className="text-xs text-ink2">
        {`tokens for ${cov.usage_sessions} of ${cov.sessions} synced sessions — ${tcount("otel")} from OTEL api_request, ${tcount("raw") + tcount("compacted") + tcount("v1")} from transcript usage (${["raw", "compacted", "v1"].filter(tcount).map(k => `${k} ${tcount(k)}`).join(", ") || "none"}; output tokens undercounted, ADR-0033; ${cov.span[0] || "—"} → ${cov.span[1] || "—"}; pruned transcripts read unknown, never zero) · OTEL capture from ${cov.otel || "—"} · hooks from ${cov.hook || "—"} · ${cov.excluded} of hindsight's own analysis sessions excluded from everything here`}
      </p>
      <Header t={tc} />
      <Insight flagged={flagged} />
      <League l={l} on={on} setOn={setOn} />
      <Panel id="models" icon={Cpu} title="Models"
        sub={`api latency from OTEL api_request — capture began ${cov.otel || "—"}, so models unused since then read —.`}
        help="token counts per session come from OTEL api_request where OTEL saw the session, else from transcript usage (see the coverage line). No pricing columns, ever (ADR-0003).">
        <Models rows={m} />
      </Panel>
      <Panel id="mcp" icon={Plug} title="MCP servers" sub="unpaired calls count but carry no duration and read unknown (+n?), not ok."
        help="server → tool split; errors/day in red beneath the calls spark; latency from tool_use→tool_result pairing.">
        <Mcp servers={x} />
      </Panel>
      <Panel id="cli" icon={Terminal} title="CLI tools"
        help="programs parsed from Bash commands and found outside OS-shipped paths (OS-shipped binaries and shell builtins are classed shell — league rows behind its shell chip); no subcommand grain exists in the parse.">
        <Cli rows={c} />
      </Panel>
      <Panel id="sunk" icon={Hourglass} title="Session-start sunk cost" sub="Reads today's filesystem, all-time — the window doesn't apply, project chips do."
        help={`what a session pays before the first prompt — ${cov.excluded} of hindsight's own analysis sessions self-excluded. size/4 estimates; the measured median (first main-loop API request per session, from OTEL api_request where OTEL saw it, else transcript usage) carries authority — the gap between itemized eager cost and the median is system-prompt/built-in overhead, invisible to the file scan.`}>
        <Sunk />
      </Panel>
      <Panel id="reliability" icon={Activity} title="Reliability"
        sub={`OTEL-fed — capture began ${cov.otel || "—"}, the shaded spark region predates it. A session OTEL saw but sync never did counts with its project unknown, so a project chip hides it.`}
        help="retries and wall time lost, never spend — api_error carries no token counts. Retries are api_error events; exhausted is api_retries_exhausted, whose total_retry_duration_ms is the wall lost. MCP attempts are connected + failed per server (disconnected is a clean close, not an attempt); connect p50 over successful connections carrying a duration. Hover a sessions count for the ids. Hindsight's own analysis sessions are excluded.">
        <Reliability cs={cs} />
      </Panel>
      <Panel id="hooks" icon={Zap} title="Hook activity"
        sub={`Capture began ${cov.hook || "—"} — the shaded spark region predates it. Hooks are user-scope: project chips don't apply.`}
        help="wall time per firing from OTEL hook_execution_complete: total_duration_ms, the wall clock of every hook matching the event, spawn to exit (ADR-0033 §7).">
        <Hooks />
      </Panel>
    </>
  )
}

// A floating panel: a titled head with its visible coverage or scope line,
// the long note behind a help popover, then an inset body.
function Panel({ id, icon: Icon, title, sub, help, actions, children }: {
  id: string; icon: typeof Cpu; title: string; sub?: ReactNode; help?: string; actions?: ReactNode; children: ReactNode
}) {
  return (
    <section aria-label={title} data-panel={id} className="overflow-hidden rounded-lg border border-line bg-panel">
      <div className="flex items-start gap-3 px-4 pt-2.5 pb-2">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink"><Icon className="size-4 text-ink2" aria-hidden />{title}</h2>
          {sub && <p data-sub className="text-xs text-ink2">{sub}</p>}
        </div>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {actions}
          {help && <>
            <button type="button" popoverTarget={`${id}-help`} aria-label={`help: ${title}`} className="rounded-md text-ink2 hover:text-ink">
              <CircleHelp className="size-4" aria-hidden />
            </button>
            <div id={`${id}-help`} popover="auto" className="m-auto max-w-md rounded-lg border border-line bg-panel p-4 text-sm text-ink shadow-lg">{help}</div>
          </>}
        </div>
      </div>
      <div id={id}>{children}</div>
    </section>
  )
}

// ---------- the header: numeral, token chart, key figures ----------

function Header({ t: { numeral, cards: figs } }: { t: ReturnType<typeof cards> }) {
  return (
    // isolate: the chart's scroller stays one stacking context, so the panels
    // below keep their raster when the page is measured at rest (R2)
    <section aria-label="Tokens per day" data-panel="header" className="isolate rounded-lg border border-line bg-panel">
      <div className="flex items-start gap-3 px-4 pt-3 pb-2">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink"><ChartColumn className="size-4 text-ink2" aria-hidden />Tokens per day</h2>
          <p className="text-xs text-ink2">click a day to filter to it, more days to add them, shift-click for a range,
            a selected day again to remove it — a preset or clear empties the selection</p>
        </div>
        <label className="ml-auto flex shrink-0 items-center gap-1.5 font-mono text-xs text-ink2">
          <input type="checkbox" checked={S.hideCR} onChange={e => setHideCR(e.target.checked)} className="accent-accent" />hide cache reads
        </label>
      </div>
      <div className="flex items-stretch gap-3 px-4 pb-3">
        <div id="numeral" className="flex w-52 shrink-0"><Figure f={numeral} big /></div>
        <TokenChart />
        <div role="group" aria-label="key figures" className="grid w-lg shrink-0 grid-flow-col grid-cols-2 grid-rows-4 gap-1.5">
          {figs.map(f => <Figure key={f.label} f={f} />)}
        </div>
      </div>
    </section>
  )
}

type Fig = ReturnType<typeof cards>["numeral"]
function Figure({ f, big = false }: { f: Fig; big?: boolean }) {
  // a flag: its word in a caution badge beside the delta, the prior figure beside the current one;
  // unflagged, the markup is as before flags (no wrapper, attribute or reserved space)
  const delta = <Delta d={f.delta} cost={f.cost} />
  const head = <span className="flex items-center justify-between gap-2 font-mono text-xs uppercase text-ink2">
    <span>{f.label}</span>{f.flag ? <span className="flex items-center gap-1.5"><FlagMark f={f.flag} />{delta}</span> : delta}</span>
  const was = f.flag && <span data-was className="whitespace-nowrap font-mono text-xs text-ink2">was {f.flag.was}</span>
  const num = "font-mono text-5xl font-semibold leading-none text-ink tabular-nums"
  return big ? (
    <div data-numeral data-flag={f.flag?.word} className="flex w-full flex-col rounded-md border border-line bg-well px-3 py-2">
      {head}
      {was ? <span className="mt-1 flex items-baseline gap-1.5"><b className={num}>{fmt(f.value)}</b>{was}</span>
        : <b className={`mt-1 ${num}`}>{fmt(f.value)}</b>}
      <small className="mt-1 text-xs text-ink2">{S.hideCR ? "input + output + cache create" : "input + output + cache"}</small>
      <Spark days={f.days} vals={f.vals} className="mt-auto h-8" />
    </div>
  ) : (
    <div data-stat={f.label} data-flag={f.flag?.word} className="flex items-center gap-2 rounded-md border border-line bg-well px-2.5 py-1">
      <span className={`flex ${f.flag ? "min-w-40" : "w-40"} shrink-0 flex-col`}>
        {head}
        <span className="flex items-baseline gap-1.5">
          <b className="font-mono text-base font-semibold leading-tight text-ink tabular-nums">{fmt(f.value)}</b>
          {f.dim && <small className="truncate text-xs text-ink2">{f.dim}</small>}{was}
        </span>
      </span>
      <Spark days={f.days} vals={f.vals} className="h-6" />
    </div>
  )
}

// The header visual (ADR-0028): the stacked per-day token chart,
// calendar-continuous, scrollable, newest at right, a missing day a gap
// (null), the now marker after the last day. Each day is a column button:
// a click or Enter toggles it in the day set, shift adds a range. Selection
// is an accent tint with an accent rule (ADR-0046 §5). Only this visual
// reveals on load, by opacity (§7).
const SEGS = { s0: { label: "in", color: "var(--s1)" }, s1: { label: "out", color: "var(--s2)" },
  s2: { label: "cache-create", color: "var(--s3)" }, s3: { label: "cache-read", color: "var(--s4)" } } satisfies ChartConfig
const PITCH = 17, CHART_H = 176   // h-44: drawn at its size from the first frame

function TokenChart() {
  const well = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => { if (well.current) well.current.scrollLeft = well.current.scrollWidth }, [])
  const box = "min-w-0 flex-1 overflow-x-auto rounded-md bg-well p-2"
  const rows = chartDays()
  if (!rows.length) return <div id="chart" className={box}><p className="text-sm text-ink2">no usage yet — run an analysis first</p></div>
  const data = rows.map(({ d, t }) => ({
    d, s0: t?.[0] || null, s1: t?.[1] || null, s2: t?.[2] || null, s3: S.hideCR ? null : t?.[3] || null, col: 0,
    tip: t ? `in ${fmt(t[0])} · out ${fmt(t[1])} · cache-create ${fmt(t[2])} · cache-read ${fmt(t[3])}` : "no data",
  }))
  // a label every seventh day and on the last, none crowding the last
  const last = rows.length - 1
  const width = rows.length * PITCH + PITCH
  const ticks = rows.filter((_, i) => i === last || (i % 7 === 0 && last - i >= 4)).map(r => r.d)
  const column = ({ x, y, width, height, index }: { x: number; y: number; width: number; height: number; index: number }) => {
    const { d, tip } = data[index], sel = inWin(d)
    const act = (e: MouseEvent | KeyboardEvent) => toggleDay(d, e.shiftKey)
    return (
      <g key={d}>
        <rect data-date={d} tabIndex={0} role="button" aria-pressed={sel} aria-label={`${d}, ${tip}`}
          x={x - 1.5} y={y} width={width + 3} height={height}
          className={cn("cursor-pointer outline-none focus-visible:stroke-ink", sel ? "fill-accent-tint" : "fill-transparent")}
          onClick={act} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(e) } }}>
          <title>{`${d} · ${tip}`}</title>
        </rect>
        {sel && <rect x={x - 1.5} y={y + height + 1} width={width + 3} height={2} className="pointer-events-none fill-accent" />}
      </g>)
  }
  return (
    <div id="chart" ref={well} className={box}>
      <div className="flex items-stretch motion-safe:animate-in motion-safe:fade-in motion-safe:duration-300">
        <ChartContainer config={SEGS} className="aspect-auto h-44 shrink-0 [&_.recharts-bar-rectangle]:pointer-events-none"
          style={{ width }} initialDimension={{ width, height: CHART_H }}>
          <BarChart data={data} margin={{ top: 4, right: PITCH, bottom: 0, left: 0 }} barSize={PITCH - 3}>
            <XAxis dataKey="d" ticks={ticks} tickFormatter={(d: string) => d.slice(5)} tickLine={false} axisLine={false}
              interval={0} height={16} className="font-mono" />
            <YAxis hide domain={[0, (max: number) => Math.max(1, max)]} />
            {/* a zero bar, kept by its empty shape, carries every day's column, a gap day's too */}
            <Bar dataKey="col" stackId="t" isAnimationActive={false} background={column} shape={() => <g />} />
            {(["s0", "s1", "s2", "s3"] as const).map(k => (
              <Bar key={k} dataKey={k} stackId="t" fill={`var(--color-${k})`} isAnimationActive={false} />
            ))}
          </BarChart>
        </ChartContainer>
        {/* the now marker, after the last day */}
        <div aria-hidden className="flex shrink-0 items-start gap-1 border-l-2 border-accent pl-1">
          <span className="rounded-sm bg-accent-tint px-1 font-mono text-xs text-accent">now</span>
        </div>
      </div>
    </div>
  )
}

// ---------- the insight strip (ADR-0045 §5, ADR-0049 §3) ----------

// The view's flagged rows in panel order, each with the figures its row
// shows, then one line per no-baseline reason. Neither: no strip, no space.
type Flagged = readonly [panel: string, row: string, flag: Flag | null, key: string]
function Insight({ flagged }: { flagged: Flagged[] }) {
  const flags = flagged.filter(f => f[2]), none = noBaseline()
  if (!flags.length && !none.length) return null
  return (
    <div role="note" aria-label="insight"
      className={cn("rounded-lg border bg-panel px-4 py-1.5 text-sm text-ink", flags.length ? "border-dashed border-caution" : "border-line")}>
      {flags.map(([panel, row, f, k]) => <p key={panel + "|" + k} className="flex items-center gap-2">
        <Badge role="caution">{f!.word}</Badge><span>{`${panel} · ${row} · ${f!.now} · was ${f!.was}`}</span></p>)}
      {none.map(n => <p key={n.reason} className="flex items-center gap-2">
        <Badge>no baseline</Badge><span>{`${n.signals.join(", ")} — ${n.reason}`}</span></p>)}
    </div>
  )
}

// ---------- the consumer league ----------

const th = "px-3 py-1.5 text-left font-mono text-xs font-normal uppercase text-ink3"
const td = "border-t border-line px-3 py-1.5 align-middle"
const num = "text-right font-mono tabular-nums whitespace-nowrap"
// no rows: the same empty note as the league and MCP panels, not a bare header,
// unless the caller says what an empty table means (null: nothing to say)
function Table({ head, children, empty = <p className="px-4 py-2 text-xs text-ink2">none in filter</p> }: {
  head: [string, boolean?][]; children: ReactNode[]; empty?: ReactNode
}) {
  if (!children.length) return empty
  return (
    <table className="w-full border-collapse text-xs text-ink">
      <thead className="bg-well"><tr>{head.map(([h, n]) => <th key={h} className={cn(th, n && "text-right")}>{h}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  )
}
const Num = ({ v }: { v: number | null | undefined }) => <td className={cn(td, num)}>{v == null ? dash : fmt(v)}</td>
// errors in the problem role; unpaired calls are unknown, not ok (#36)
function ErrCount({ e, nu }: { e: number; nu?: number }) {
  return <>{e ? <span className="text-problem">{e}</span> : <span className="text-ink3">0</span>}
    {nu ? <span className="text-ink3" title="unpaired calls — unknown, not ok"> +{nu}?</span> : null}</>
}

// the league's columns: consumer, spark, calls, err, session lens, message lens
const LEAGUE_GRID = "flex items-center gap-x-4 px-4 [&>*:first-child]:min-w-0 [&>*:first-child]:flex-1 [&>*:nth-child(n+3)]:w-20 [&>*:nth-child(n+3)]:shrink-0"
function League({ l, on, setOn }: { l: ReturnType<typeof league>; on: Set<string>; setOn: (f: (s: Set<string>) => Set<string>) => void }) {
  const flip = (t: string) => setOn(s => { const n = new Set(s); n.has(t) ? n.delete(t) : n.add(t); return n })
  const chips = (
    <div role="group" aria-label="categories" className="flex flex-wrap gap-1">
      {WHERE.cats.map(({ t }) => (
        <button key={t} type="button" aria-pressed={on.has(t)} onClick={() => flip(t)} data-t={t}
          className="rounded-md border border-line bg-well px-1.5 font-mono text-xs leading-5 text-ink2 hover:border-ink3 aria-pressed:border-accent aria-pressed:bg-accent-tint aria-pressed:text-accent">
          {t}{l.catErr[t] ? <span className="text-problem">{` · ${l.catErr[t]} err`}</span> : null}
        </button>
      ))}
    </div>)
  return (
    <Panel id="league" icon={Trophy} title="Consumer league" actions={chips}
      sub="Session lens covers sessions with known usage only, and sessions attribute to their first day — a short window can zero session-lens counts for consumers used late in a session."
      help="who tool calls are charged to — session lens hands a consumer every session it appeared in, message lens only the API responses that invoked it; agreement across lenses is the signal. Token columns honour the hide-cache-reads toggle. Rows need 5 all-time calls; the tail of the visible categories rides collapsed below. Category chips scope this league only — shell and builtin (ubiquitous, unprunable) start off so the deliberate adds read first; switched-off calls stay counted in the stat cards and are tallied beneath the league, never lost. The 5-call floor stays all-time.">
      {l.rows.length || l.tail.length ? <>
        <div className={cn(LEAGUE_GRID, "bg-well py-1.5 font-mono text-xs whitespace-nowrap uppercase text-ink3")}>
          <span>consumer</span><span>calls/day · errors below</span><span className="text-right">calls</span>
          <span className="text-right">err</span>
          <span className="text-right" title="every session the consumer appeared in">sess-lens</span>
          <span className="text-right" title="only the API responses that invoked it">msg-lens</span>
        </div>
        {l.rows.map(o => <LeagueRowView key={o.k} o={o} />)}
        {l.tail.length > 0 && (
          <details data-k="_tail" className="border-t border-line text-xs">
            <summary className="cursor-pointer px-4 py-1.5 text-ink2">{`${l.tail.length} visible-category consumers under 5 all-time calls · ${l.tail.reduce((a, o) => a + o.n, 0)} calls in window`}</summary>
            <p className="px-4 pb-2 text-ink2">{l.tail.map((o, i) => <span key={o.k}>{i ? " · " : ""}{o.c} <Badge>{o.ty}</Badge> ×{o.n}</span>)}</p>
          </details>)}
      </> : <p className="px-4 py-2 text-xs text-ink2">none in filter</p>}
      {l.hidden > 0 && <p className="border-t border-line px-4 py-1.5 text-xs text-ink2">
        {`${fmt(l.hidden)} calls · ${fmt(l.hiddenErr)} errors in window sit in switched-off categories — the chips above re-add them; always counted in the stat cards.`}</p>}
      {l.unclassified > 0 && <p className="border-t border-line px-4 py-1.5 text-xs text-ink2">
        {`${fmt(l.unclassified)} calls in window carry no consumer grain (transcripts pruned before the substrate scan) — unknown, not zero; counted in the stat cards, absent from this league and its chips.`}</p>}
    </Panel>
  )
}

function LeagueRowView({ o }: { o: LeagueRow }) {
  const projs = Object.entries(o.proj).sort((a, b) => b[1] - a[1])
  const tools = Object.entries(o.mcp).sort((a, b) => b[1] - a[1])
  const { groups, uncaptured } = errorGroups(o.errs)
  return (
    <details data-k={o.k} data-flag={o.flag?.word} className="group border-t border-line text-xs">
      <summary className={cn(LEAGUE_GRID, "cursor-pointer list-none py-1.5 hover:bg-muted group-open:bg-well")}>
        <span className="flex min-w-0 items-center gap-1.5"><Badge>{o.ty}</Badge><span className="truncate text-ink">{o.c}</span>
          {o.flag && <><Badge role="caution">{o.flag.word}</Badge>
            <span className="shrink-0 whitespace-nowrap font-mono text-ink2">{o.flag.now} · <span data-was>was {o.flag.was}</span></span></>}</span>
        <BarSpark axis={AXIS} perDay={o.perDay} err={o.e ? o.errDay : null} />
        <span className={num}>{fmt(o.n)}</span>
        <span className={num}><ErrCount e={o.e} nu={o.nu} /></span>
        <span className={num}>{o.sess ? fmt(o.sess) : dash}</span>
        <span className={num}>{o.msg ? fmt(o.msg) : dash}</span>
      </summary>
      <div className="bg-well px-4 pb-2 pl-10 text-ink2">
        <p><b className="font-semibold text-ink">{o.days.size}</b>{` active days in window · first used ${o.span[0]} · last used ${o.span[1]} (all time)`}</p>
        <p>latency p50 {ms(o.lat.p50)} · p95 {ms(o.lat.p95)} · max {ms(o.lat.max)} · errors <b className="font-semibold text-ink">{o.e}</b>
          {o.nu ? ` (+${o.nu} unpaired — unknown, not ok)` : ""}</p>
        {groups.map(([line, rs]) => (
          <details key={line} data-k={`${o.k}|${line}`} className="my-0.5 ml-2">
            <summary className="cursor-pointer font-mono text-ink"><span className="font-semibold text-problem">{rs.length} ×</span> {line || <span className="text-ink3">(no message)</span>}</summary>
            {rs.map((r, i) => (
              <div key={i} className="my-1 ml-4 font-mono">
                <a href={`/what#${encodeURIComponent(r.sid)}`} className="text-accent hover:underline">{r.sid}</a>{` · ${r.d || "undated"}`}
                <pre className="mt-0.5 whitespace-pre-wrap break-words font-mono">{r.t}</pre>
              </div>))}
          </details>))}
        {uncaptured > 0 && <p>{`${uncaptured} errors, text not captured (transcript pruned before capture)`}</p>}
        {tools.length > 0 && <p>tools: {tools.map(([t, n]) => `${t} ×${n}`).join(" · ")}</p>}
        <p>projects: {projs.slice(0, 6).map(([p, n]) => `${p} ×${n}`).join(" · ")}{projs.length > 6 ? ` · +${projs.length - 6} more` : ""}</p>
      </div>
    </details>
  )
}

// ---------- models, MCP, CLI ----------

// a flag: its word beside the row's name, its prior figure (Was) beside the current one
const FlagMark = ({ f }: { f: Flag }) => <>{" "}<Badge role="caution" className="leading-4">{f.word}</Badge></>
// a flag's prior figure, beside the current one in its cell
const Was = ({ f }: { f: Flag | null }) => f && <>{" "}<span data-was className="whitespace-nowrap font-mono text-ink2">was {f.was}</span></>
const P50 = ({ v, f }: { v: number | null; f: Flag | null }) => <td className={cn(td, num)}>{ms(v)}<Was f={f} /></td>

function Models({ rows }: { rows: ReturnType<typeof models> }) {
  return (
    <Table head={[["model"], ["msgs/day"], ["msgs", true], ["in", true], ["out", true], ["cache cr", true], ["cache rd", true], ["api p50", true], ["api p95", true]]}>
      {rows.map(o => (
        <tr key={o.m} data-flag={o.flag?.word}>
          <td className={td}>{o.m}{o.flag && <FlagMark f={o.flag} />}</td><td className={td}><BarSpark axis={AXIS} perDay={o.perDay} lab={["msgs", "err"]} /></td>
          <Num v={o.n} />{o.t.map((v, k) => <Num key={k} v={v} />)}
          <P50 v={o.p50} f={o.flag} /><td className={cn(td, num)}>{ms(o.p95)}</td>
        </tr>))}
    </Table>
  )
}

function Mcp({ servers }: { servers: ReturnType<typeof mcp> }) {
  if (!servers.length) return <p className="px-4 py-2 text-xs text-ink2">none in filter</p>
  return <>{servers.map((s, i) => (
    <details key={s.name} data-k={s.name} open={i === 0 || undefined} className="border-t border-line text-xs first:border-t-0">
      <summary className="cursor-pointer px-4 py-1.5 text-ink2">
        <b className="font-semibold text-ink">{s.name}</b>{` · ${fmt(s.n)} calls`}{s.e ? <> · <span className="text-problem">{s.e} errors</span></> : null}
      </summary>
      <Table head={[["tool"], ["calls/day"], ["calls", true], ["err", true], ["p50", true], ["p95", true]]}>
        {s.tools.map(t => (
          <tr key={t.tool} data-flag={t.flag?.word}>
            <td className={td}>{t.tool}{t.flag && <FlagMark f={t.flag} />}</td>
            <td className={td}><BarSpark axis={AXIS} perDay={t.perDay} err={t.e ? t.errDay : null} /></td>
            <Num v={t.n} /><td className={cn(td, num)}><ErrCount e={t.e} nu={t.nu} /></td>
            <P50 v={t.p50} f={t.flag} /><td className={cn(td, num)}>{ms(t.p95)}</td>
          </tr>))}
      </Table>
    </details>))}</>
}

function Cli({ rows: { main, lump } }: { rows: ReturnType<typeof cli> }) {
  return <>
    <Table head={[["program"], ["calls/day"], ["calls", true], ["err", true], ["p50", true], ["p95", true], ["projects", true]]}
      empty={lump.length ? null : undefined}>
      {main.map(o => (
        <tr key={o.c} data-flag={o.flag?.word}>
          <td className={td}>{o.c}{o.flag && <FlagMark f={o.flag} />}</td>
          <td className={td}><BarSpark axis={AXIS} perDay={o.perDay} err={o.e ? o.errDay : null} /></td>
          <Num v={o.n} /><td className={cn(td, num)}><ErrCount e={o.e} nu={o.nu} /></td>
          <P50 v={o.p50} f={o.flag} /><td className={cn(td, num)}>{ms(o.p95)}</td>
          <td className={cn(td, num, "text-ink3")} title={[...o.proj].join(", ")}>{o.proj.size}</td>
        </tr>))}
    </Table>
    {lump.length > 0 && (
      <details data-k="_lump" className="border-t border-line text-xs">
        <summary className="cursor-pointer px-4 py-1.5 text-ink2">
          {`${lump.length} programs under 5 all-time calls · ${lump.reduce((a, o) => a + o.n, 0)} calls in window `}
          <span className="text-ink3">(one-offs and Bash-parse leakage — known scan ceiling)</span>
        </summary>
        <p className="px-4 pb-2 text-ink2">{lump.map(o => `${o.c} ×${o.n}`).join(" · ")}</p>
      </details>)}
  </>
}

// ---------- sunk cost ----------

function Sunk() {
  return <div className="px-4 py-2 text-xs text-ink2">{sunk().map(s => (
    <details key={s.p || "_user"} data-k={s.p || "_user"} open={s.p === "" || undefined} className="py-0.5">
      <summary className="cursor-pointer">
        <b className="font-semibold text-ink">{s.p === "" ? "(user scope — paid by every session)" : s.p}</b>
        {` · CLAUDE.md ${fmt(s.cmTok)} · ${s.skills} skills · ${s.cmds} commands · mcp ${fmt(s.mcpTok)}`}
        {s.med && <> · <b data-median className="font-mono text-sm font-semibold text-ink">{fmt(s.med.med)}</b>{` measured median (${s.med.n} sessions)`}</>}
      </summary>
      {s.claudeMd.map(r => <div key={r.name} className="ml-5">{`${r.name} · ${fmt(r.tok)} tok`}</div>)}
      {s.plugins.map(g => (
        <details key={g.pl} className="ml-5">
          <summary className="cursor-pointer"><b className="font-semibold text-ink">{g.pl}</b>
            {` · ${g.list.length} entries · eager stub ~${fmt(25 * g.list.length)} tok · catalog ${fmt(g.cat)} tok`}</summary>
          <div className="ml-5">
            {g.list.slice(0, 15).map(r => <div key={r.cat + r.name}>{r.name} <Badge>{r.cat}</Badge> {fmt(r.tok)} tok</div>)}
            {g.list.length > 15 && <div>{`… ${g.list.length - 15} more`}</div>}
          </div>
        </details>))}
    </details>))}</div>
}

// ---------- reliability, hooks ----------

// the coverage-window rule for an empty table: a window before capture is a
// stated gap, never a zero
function NoRows({ what, src = "OTEL", from = WHERE.cov.otel }: { what: string; src?: string; from?: string | null }) {
  const end = winEnd()
  return <p className="px-4 py-2 text-xs text-ink2">{`no ${what} in window · ${src} capture from ${from || "—"}${from && end && end < from ? " — this window predates it: a gap, not a zero" : ""}`}</p>
}
const Sessions = ({ ids }: { ids: Set<string> }) => <td className={cn(td, num, "text-ink3")} title={[...ids].join(", ")}>{ids.size}</td>
const group = "border-t border-line bg-well px-4 py-1 font-mono text-xs uppercase text-ink2"

function Reliability({ cs }: { cs: ReturnType<typeof connections> }) {
  const rs = retries()
  return <>
    <h3 className={group}>API retries</h3>
    {rs.length ? (
      <Table head={[["model"], ["retries/day · exhausted below"], ["retries", true], ["exhausted", true], ["wall lost", true], ["sessions", true]]}>
        {rs.map(o => (
          <tr key={o.m}>
            <td className={td}>{o.m}</td>
            <td className={td}><BarSpark axis={AXIS} perDay={o.perDay} err={o.ex ? o.exDay : null} covFrom={WHERE.cov.otel} lab={["retries", "exhausted"]} /></td>
            <Num v={o.n} /><td className={cn(td, num)}><ErrCount e={o.ex} /></td>
            <td className={cn(td, num)}>{o.ex ? fmtMs(o.ms) : dash}</td><Sessions ids={o.sids} />
          </tr>))}
      </Table>) : <NoRows what="retries" />}
    <h3 className={group}>MCP connection health</h3>
    {cs.length ? (
      <Table head={[["server"], ["attempts/day · failures below"], ["attempts", true], ["failed", true], ["share", true], ["connect p50", true], ["failed in", true]]}>
        {cs.map(o => (
          <tr key={o.s} data-flag={o.flag?.word}>
            <td className={td}>{o.s}{o.flag && <FlagMark f={o.flag} />}</td>
            <td className={td}><BarSpark axis={AXIS} perDay={o.perDay} err={o.f ? o.errDay : null} covFrom={WHERE.cov.otel} lab={["attempts", "failed"]} /></td>
            <Num v={o.n} /><td className={cn(td, num)}><ErrCount e={o.f} /><Was f={o.flag} /></td>
            <td className={cn(td, num)}>{o.f ? <span className="text-problem">{Math.round(o.f / o.n * 100)}%</span> : <span className="text-ink3">0%</span>}</td>
            <td className={cn(td, num)}>{ms(o.p50)}</td><Sessions ids={o.sids} />
          </tr>))}
      </Table>) : <NoRows what="MCP connections" />}
  </>
}

function Hooks() {
  return (
    <Table head={[["hook event"], ["firings/day"], ["firings", true], ["wall p50", true], ["wall p95", true]]}
      empty={<NoRows what="hook firings" src="hook" from={WHERE.cov.hook} />}>
      {hooks().map(o => (
        <tr key={o.ev}>
          <td className={td}>{o.ev}</td>
          <td className={td}><BarSpark axis={AXIS} perDay={o.perDay} covFrom={WHERE.cov.hook} lab={["firings", "err"]} /></td>
          <Num v={o.n} /><td className={cn(td, num)}>{ms(o.p50)}</td><td className={cn(td, num)}>{ms(o.p95)}</td>
        </tr>))}
    </Table>
  )
}
