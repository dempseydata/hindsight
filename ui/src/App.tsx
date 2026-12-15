import { useState, useSyncExternalStore } from "react"
import { ChartPie, EyeOff, List, Monitor, Moon, Route, Sun } from "lucide-react"
import { Finder } from "@/components/Finder"
import { cn } from "@/lib/utils"
import { DATA, S, applyPreset, choose, snapshot, subscribe, toggleChip, toggleReveal } from "@/lib/filter"
import { trivialCount } from "@/lib/what"
import { HOW } from "@/lib/how"
import { How } from "@/views/How"
import { What } from "@/views/What"
import { Where } from "@/views/Where"

const VIEWS = [["what", List], ["where", ChartPie], ["how", Route]] as const
// the view, picked from the pathname (ADR-0047 §3); "app" is the bare shell
export const VIEW = location.pathname.split("/").filter(Boolean).at(-1) ?? "app"
// each view's page description, beside the synced line, as the old page
// header carried it
const OLD_DESC = "token usage per session from OTel, else the transcript's — days without data render as gaps;"
  + " pruned transcripts read unknown, never zero"
const DESC: Partial<Record<string, string>> = { what: OLD_DESC, where: OLD_DESC,
  how: "the process actually followed, per project: a status over phase runs beside the stated process — no order rules, no verdicts (ADR-0010)" }
const seg = "rounded-md px-2 py-1 hover:text-bar-ink aria-pressed:bg-accent aria-pressed:text-on-accent"

// How far the page has loaded (#175): 0 nothing yet, 1 the shell's JSON,
// 2 the view's own JSON too. The header shows from 0.
export type Stage = 0 | 1 | 2

// The top-bar shell (ADR-0046 §2). How shows only the brand, the view tabs
// and the theme pin, and its finder switches the project (ADR-0047 §6).
export function App({ stage, error }: { stage: Stage, error?: string }) {
  useSyncExternalStore(subscribe, snapshot)
  const filters = VIEW !== "how"
  const shown = stage ? DATA.chips.filter(p => S.reveal || !DATA.hidden.includes(p)) : []
  // How's finder lists How's projects, which come with its own JSON
  const finder = filters ? stage >= 1 : stage === 2
  return (
    <>
      <header className="sticky top-2 z-10 mx-auto mt-2 flex max-w-7xl flex-wrap items-center gap-4 rounded-lg bg-bar px-4 py-2 text-sm text-bar-ink shadow-md">
        <h1 className="font-semibold">hindsight</h1>
        <Tabs />
        {filters && stage >= 1 && <Preset />}
        <div className="ml-auto flex items-center gap-2">
          {finder && <Finder projects={filters ? shown : HOW.projects}
            pick={p => filters ? choose(p) : location.assign(`?p=${encodeURIComponent(p)}`)} />}
          <ThemePin />
        </div>
      </header>
      <main data-load={error ? "error" : stage} className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-4">
        <div className="flex flex-wrap items-baseline gap-x-3 text-xs text-ink2">
          {stage >= 1 && <p className="font-mono">
            {`synced through ${DATA.synced ?? "never"}${filters ? ` · ${DATA.sessions} sessions` : ""}`}
          </p>}
          {DESC[VIEW] && <p>{DESC[VIEW]}</p>}
        </div>
        {stage >= 1 && DATA.breakage.map(b => (
          <div key={b.id} className="rounded-lg border border-line bg-panel px-3 py-2 text-sm text-ink">
            <span className={cn("mr-2 rounded-sm px-1.5 py-0.5 font-mono text-xs",
              b.tier === "problem" ? "bg-problem-tint text-problem" : "border border-line bg-well text-ink2")}>
              {b.tier}
            </span>
            <b>{b.heading}</b> <span>{b.text}</span>{" "}
            <code className="font-mono text-xs">analyze.py acknowledge-breakage {b.id}</code> to close
          </div>
        ))}
        {filters && stage >= 1 && <FilterStrip shown={shown} ready={stage === 2} />}
        {error ? <p role="alert" className="font-mono text-sm text-ink2">{error}</p>
          : stage < 2 ? <Loading />
          : <>
            {VIEW === "what" && <What />}
            {VIEW === "where" && <Where />}
            {VIEW === "how" && <How />}
          </>}
      </main>
    </>
  )
}

// Shown until the view's JSON arrives (#175). Static: only the header
// visual may animate (the motion rule the W10 and R2 tests hold).
function Loading() {
  return (
    <p role="status" className="py-6 font-mono text-sm text-ink2">
      loading {VIEW === "app" ? "the shell" : `${VIEW}'s data`}…
    </p>
  )
}

// The view tabs: links to separate routes, since reload is the refresh
// (ADR-0008). The How link stays relative and carries the active chip.
function Tabs() {
  const [p] = S.active
  return (
    <nav aria-label="views" className="inline-flex rounded-md bg-seg p-0.5 text-bar-ink2">
      {VIEWS.map(([v, Icon]) => (
        <a key={v} href={v === "how" && p ? `/how?p=${encodeURIComponent(p)}` : `/${v}`}
          aria-current={v === VIEW ? "page" : undefined}
          className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 capitalize hover:text-bar-ink aria-[current=page]:bg-accent aria-[current=page]:text-on-accent">
          <Icon className="size-4" aria-hidden />{v}
        </a>
      ))}
    </nav>
  )
}

function Preset() {
  return (
    <div role="group" aria-label="window" className="inline-flex items-center gap-0.5 rounded-md bg-seg p-0.5 font-mono text-xs text-bar-ink2">
      {["7", "14", "28", "90", "all"].map(w => (
        <button key={w} type="button" aria-pressed={S.preset === w} onClick={() => applyPreset(w)} className={seg}>{w}</button>
      ))}
      <button type="button" onClick={() => applyPreset("all")} className="rounded-md px-2 py-1 hover:text-bar-ink">clear</button>
    </div>
  )
}

// The three-state theme pin (ADR-0017): system → light → dark, kept in
// localStorage; index.html applies it before first paint.
function ThemePin() {
  const root = document.documentElement
  const [pin, setPin] = useState(root.dataset.theme ?? "system")
  const Icon = pin === "light" ? Sun : pin === "dark" ? Moon : Monitor
  const cycle = () => {
    const next = pin === "system" ? "light" : pin === "light" ? "dark" : "system"
    if (next === "system") delete root.dataset.theme
    else root.dataset.theme = next
    try {
      if (next === "system") localStorage.removeItem("theme")
      else localStorage.setItem("theme", next)
    } catch { /* pin just won't survive the tab */ }
    setPin(next)
  }
  return (
    <button type="button" onClick={cycle}
      className="inline-flex items-center gap-1.5 rounded-md bg-seg px-2 py-1 font-mono text-xs text-bar-ink2 hover:text-bar-ink">
      <Icon className="size-4" aria-hidden /><span>theme: {pin}</span>
    </button>
  )
}

// The page header's filter strip: chips filter, never switch (ADR-0009 for hidden).
function FilterStrip({ shown, ready }: { shown: string[], ready: boolean }) {
  const hidden = DATA.hidden.length
  const trivial = VIEW === "what" && ready ? trivialCount() : null
  return (
    <section className="flex flex-col gap-2 rounded-lg border border-line bg-panel px-4 py-3">
      <div role="group" aria-label="projects" className="flex flex-wrap gap-1.5">
        {shown.map(p => {
          const gone = DATA.hidden.includes(p)
          return (
            <button key={p} type="button" aria-pressed={S.active.has(p)} onClick={() => toggleChip(p)}
              aria-label={gone ? `${p}, hidden` : undefined} title={gone ? "workspace folder gone" : undefined}
              className={cn("inline-flex items-center gap-1 rounded-md border border-line bg-well px-2 py-0.5 font-mono text-xs text-ink2 hover:border-ink3 aria-pressed:border-accent aria-pressed:bg-accent-tint aria-pressed:text-accent",
                gone && "border-dashed")}>
              {gone && <EyeOff className="size-3" aria-hidden />}{p}
            </button>
          )
        })}
      </div>
      <p className="text-xs text-ink2">
        {`${DATA.tail} projects have no chip (scratch dirs, probes, low volume) — their data is still counted; chips filter, never switch.`}
        {hidden > 0 && <>
          {` · ${hidden} hidden — workspace folder gone at the last analysis run (ADR-0009): `}
          <button type="button" aria-pressed={S.reveal} onClick={toggleReveal}
            className="rounded-sm text-accent underline-offset-2 hover:underline">show hidden ({hidden})</button>
        </>}
        {trivial != null && ` · ${trivial} trivial session${trivial === 1 ? "" : "s"} excluded`}
      </p>
    </section>
  )
}
