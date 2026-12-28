import type { ReactNode } from "react"
import { Clock, ListChecks, RouteOff, TriangleAlert } from "lucide-react"
import { Badge } from "@/components/Badge"
import { HOW, type Run } from "@/lib/how"
import { cn } from "@/lib/utils"

// How (ticket #65, restyled in #172; ADR-0029 §3 stands): the selector is a
// page-body chip row whose choice switches the project, never filters; Status
// and the stated-process aside are stage panels, runs are headerless cards,
// off-script is a card with its list collapsed, each item opening to its
// sessions (#194), the invalid-declaration warning a dashed box. Stage hues are marks only, the left rule of a panel
// or card, never text, chart data or a status (ADR-0046 §9d); hatching marks
// a stage with nothing observed and a superseded item (§3).
const RULE: Record<string, string> = {
  "stage-1": "border-l-stage-1", "stage-2": "border-l-stage-2", "stage-3": "border-l-stage-3",
  "stage-4": "border-l-stage-4", "stage-5": "border-l-stage-5", "stage-review": "border-l-stage-review",
  "stage-release": "border-l-stage-release", "stage-off": "border-l-stage-off",
}
const mark = (hue: string) => cn("border-l-3", RULE[hue] ?? RULE["stage-off"])
const label = "font-mono text-xs uppercase text-ink2"
const mono = "font-mono text-xs text-ink2"
const hatch = <span data-hatch title="not observed" className="h-3 w-6 shrink-0 self-center rounded-sm bg-(image:--hatch-fill)" />
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`
const span = (a: string | null, b: string | null) => (a ?? "?") === (b ?? "?") ? a ?? "?" : `${a ?? "?"} → ${b ?? "?"}`

export function How() {
  const j = HOW
  if (!j.project)
    return <p className="text-sm text-ink2">No project declares a process — every project's root <code className="font-mono text-xs">local-process.md</code> reads <code className="font-mono text-xs">none</code> (ADR-0032).</p>
  const valid = j.declaration!.state === "valid"
  return (
    <>
      <section aria-label="project" className="flex flex-col gap-2 rounded-lg border border-line bg-panel px-4 py-3">
        <nav aria-label="projects" className="flex flex-wrap gap-1.5">
          {j.projects.map(p => (
            <a key={p} href={`/how?p=${encodeURIComponent(p)}`} aria-current={p === j.project ? "page" : undefined}
              className="rounded-md border border-line bg-well px-2 py-0.5 font-mono text-xs text-ink2 hover:border-ink3 aria-[current=page]:border-accent aria-[current=page]:bg-accent-tint aria-[current=page]:text-accent">
              {p}
            </a>))}
        </nav>
        <div className="text-xs text-ink2">
          {j.unknown && <p>{`${j.unknown} declares no process — showing the busiest declaring project`}</p>}
          {/* the one place a former name is rendered (ADR-0018) */}
          {!!j.former?.length && <p>{`formerly ${j.former.join(", ")}`}</p>}
          <p>the choice switches the view — workspace folders that declare a process; worktree sessions count toward their project</p>
        </div>
      </section>
      <section id="how" className="flex flex-col items-start gap-3 md:flex-row">
        <aside className="flex w-full flex-col gap-2 md:w-64 md:shrink-0"><Aside /></aside>
        <div className="flex w-full min-w-0 flex-col gap-2 md:flex-1">
          {!j.tally!.trail ? <p className="text-sm text-ink2">No trail events for this project.</p>
            : valid ? <><Status /><Runs /></> : <Lane />}
        </div>
      </section>
    </>
  )
}

function Head({ icon: Icon, children }: { icon: typeof Clock; children: ReactNode }) {
  return <h2 className={cn("flex items-center gap-1.5", label)}><Icon className="size-4" aria-hidden />{children}</h2>
}

// The status card (ADR-0035): the narrative's groups, else the mechanical
// line; its rule is the current run's stage, dashed when there are no runs.
function Status() {
  const { narrative: nar, runs = [], stages = [], tally } = HOW
  const now = runs.at(-1)
  const count = (s: string) => runs.filter(r => r.stage === s).length
  const off = count("off-script")
  return (
    <section aria-label="Status" data-panel="status"
      className={cn("rounded-md border border-line bg-panel px-4 py-3", now ? mark(now.hue) : "border-dashed border-l-3 border-l-stage-off")}>
      <Head icon={Clock}>Status</Head>
      {nar ? <>
        <div className="mt-2 grid grid-cols-1 gap-4 text-sm text-ink md:grid-cols-4">
          {nar.groups.map(([g, items], i) => (
            <div key={g} data-group={g} className={cn(i === 0 && "md:col-span-2")}>
              <h3 className={label}>{g}</h3>
              <ul className="mt-1 flex flex-col gap-0.5">
                {items.length ? items.map((x, i) => (
                  <li key={i} className="flex gap-2">{g === "Superseded" ? hatch : <span aria-hidden className="text-ink3">•</span>}<span>{x}</span></li>))
                  : <li className="text-ink2">nothing</li>}
              </ul>
            </div>))}
        </div>
        <p className={cn("mt-2 text-pretty", mono)}>
          {`narrative written ${nar.written} by ${nar.model}`}
          {nar.stale && <> · <span className="text-caution">stale — the ledger or the ADRs have moved since; the next analysis run regenerates it</span></>}
        </p>
      </> : <p className="mt-2 text-sm text-ink2">No status narrative yet — it is written by the analysis run once this project has phase runs.</p>}
      {now && <p className={cn("mt-2", mono)}>
        <b className="text-ink">{now.stage}</b>
        {` since ${now.start} · ${runs.length} runs · ${tally!.sessions} sessions · ${span(...tally!.span!)} · `}
        {stages.map(s => `${s.name} ×${count(s.name)}`).join(" · ")}
        {off ? ` · off-script ×${off}` : ""}
      </p>}
    </section>
  )
}

function Card({ hue, who, children }: { hue: string; who: ReactNode; children: ReactNode }) {
  return (
    <div data-run className={cn("flex gap-4 rounded-lg border border-line bg-panel px-4 py-2.5 text-sm", mark(hue))}>
      <div className="flex w-52 shrink-0 flex-col">{who}</div>
      <div className="min-w-0 text-ink">{children}</div>
    </div>
  )
}
const Titles = ({ titles, none }: { titles: string[]; none: string }) => titles.length
  ? <ul className="list-disc pl-4">{titles.map((t, i) => <li key={i}>{t}</li>)}</ul>
  : <p className="text-ink2">{none}</p>

// Phase runs, newest first (#64); the current one wears the `now` badge (#71).
function Runs() {
  const runs = HOW.runs!
  return (
    <>
      <h2 className={cn("mt-1", label)}>Phase runs · newest first</h2>
      {[...runs].reverse().map((r: Run, i) => (
        <Card key={i} hue={r.hue} who={<>
          <b className="text-ink">{r.stage}{i === 0 && <Badge role="now" className="ml-1.5">now</Badge>}</b>
          <small className={mono}>{span(r.start, r.end)}</small>
          <small className={mono}>{`${plural(r.sessions, "session")} · ${r.events} events`}</small>
        </>}>
          <Titles titles={r.titles} none="no audit titles in this run" />
          {!!r.names.length && <p className={cn("mt-1 break-words", mono)}>{`used: ${r.names.join(", ")}`}</p>}
          {!!Object.keys(r.minor).length && <p className={cn("mt-1", mono)}>
            {`also: ${Object.entries(r.minor).map(([k, n]) => `${k} ${n}`).join(" · ")}`}</p>}
        </Card>))}
    </>
  )
}

// An invalid declaration: no stages, so no runs — the trail grouped by
// session, newest first, is the unbucketed lane (#64), in the off hue.
function Lane() {
  return (
    <>
      <h2 className={label}>Trail by session · newest first · unbucketed</h2>
      {HOW.trail_sessions!.map((t, i) => (
        <Card key={i} hue={t.hue} who={<><b className="text-ink">{t.day}</b><small className={mono}>{`${t.events} events`}</small></>}>
          <Titles titles={t.title ? [t.title] : []} none="no audit title" />
          {!!t.names.length && <p className={cn("mt-1 break-words", mono)}>{`used: ${t.names.join(", ")}`}</p>}
        </Card>))}
    </>
  )
}

// The stated-process panel (valid) or the invalidity box; the source line
// (ADR-0032) and the trail tally close both.
function Aside() {
  const { declaration: dec, stages = [], off_script: off = [], boundaries = {}, tally } = HOW
  const source = <p className={cn("break-words", mono)}>process: <code>{dec!.source}</code></p>
  const tallied = <p className={mono}>{`${tally!.sessions} sessions · ${tally!.trail} trail events · ${tally!.days} active days`}</p>
  if (dec!.state === "invalid")
    return <>
      <div data-warn className="rounded-lg border border-dashed border-caution px-3 py-2 text-sm">
        <b className="flex items-center gap-1.5 text-caution"><TriangleAlert className="size-4" aria-hidden />Declaration invalid — ignored whole.</b>
        <p className="mt-1 break-words font-mono text-xs text-ink">{dec!.error}</p>
      </div>
      {source}{tallied}
    </>
  const bounds = Object.entries(boundaries)
  return <>
    <Head icon={ListChecks}>Stated process</Head>
    {source}
    {stages.map(s => {
      const mk = Object.entries(s.markers).map(([k, v]) => `${k}: ${v.join(", ")}`).join(" · ")
      return (
        <div key={s.name} data-stage={s.name} className={cn("rounded-md border border-line bg-panel px-3 py-2", mark(s.hue), !s.count && "border-dashed")}>
          <b className={cn("block text-sm", s.count ? "text-ink" : "text-ink2")}>{s.name}</b>
          <small className={cn("flex gap-2", mono)}>
            {s.count ? <span>{`${s.count} events · `}<span className="whitespace-nowrap">{span(s.first, s.last)}</span></span> : <>{hatch}nothing observed</>}
          </small>
          <span className={cn("block break-words", mono)}>{mk}</span>
        </div>)
    })}
    {/* a card titled Off-script (#55, #44): note visible, list collapsed */}
    <section aria-label="Off-script" className="rounded-lg border border-line bg-panel px-3 py-2">
      <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink"><RouteOff className="size-4 text-ink2" aria-hidden />Off-script</h2>
      <p className={mono}>{`${off.reduce((a, o) => a + o.count, 0)} events · ${off.length} distinct`}</p>
      {/* the exclusion rides a note: a command name is an identifier, /model never /MODEL (#69) */}
      {!!bounds.length && <p className={cn("mt-1 break-words", mono)}>
        {`${bounds.reduce((a, [, c]) => a + c, 0)} session-boundary events excluded: ${bounds.map(([n, c]) => `${n} ×${c}`).join(", ")}`}</p>}
      <details className="mt-1">
        <summary className="cursor-pointer text-xs text-ink2">show list</summary>
        {/* each item opens to its sessions, newest first, unjudged (#194, ADR-0010) */}
        <ul className={cn("mt-1 wrap-anywhere", mono)}>
          {off.map((o, i) => (
            <li key={i}>
              <details>
                <summary className="cursor-pointer">{`${o.kind} ${o.name} ×${o.count}`}</summary>
                {o.sessions.map(s => (
                  <div key={s.id} data-session className="my-1 ml-4">
                    <div>{s.day ?? "undated"}</div>
                    <a href={`/what#${encodeURIComponent(s.id)}`} className="text-accent hover:underline">{s.title ?? "untitled"}</a>
                    <div>{s.steps.join(" → ") || "no skills or commands"}</div>
                  </div>))}
              </details>
            </li>))}
        </ul>
      </details>
    </section>
    {tallied}
  </>
}
