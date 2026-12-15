import { ArrowDown, ArrowUp } from "lucide-react"
import { Area, AreaChart, Bar, BarChart, YAxis } from "recharts"
import { ChartContainer, type ChartConfig } from "@/components/ui/chart"
import { addDays, type delta } from "@/lib/filter"
import { cn } from "@/lib/utils"

// A rounded percent against the prior window, arrow only (none at 0%), in
// ink2. Only a cost figure (Where's token and error cards) takes a hue: a
// rise is problem. Caution never appears on a delta (ADR-0046 §5).
export function Delta({ d, cost }: { d: ReturnType<typeof delta>; cost?: boolean }) {
  const sign = d === "—" ? "" : d.direction === "up" ? "+" : d.direction === "down" ? "-" : ""
  const Arrow = d !== "—" && d.direction !== "flat" ? (d.direction === "up" ? ArrowUp : ArrowDown) : null
  return (
    <span data-delta className={cn("inline-flex items-center gap-0.5 normal-case", cost && d !== "—" && d.direction === "up" && "text-problem")}>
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
export function Spark({ days, vals, className }: { days: string[]; vals: (number | null)[]; className?: string }) {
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

// The bar spark (ADR-0046 §9a, the 048 judgements): per-day bars on the
// shared 30-calendar-day axis, its own peak, a missing day a gap (null, never
// zero). The errors spark sits directly beneath, in the problem role, with
// its own peak. Days before `covFrom` (capture did not exist yet) are hatched
// as not observed. Each day keeps its hover line. A day with a count gets
// at least a 1px bar; a gap gets none.
const BARS = { n: { label: "calls", color: "var(--s1)" }, e: { label: "errors", color: "var(--problem)" } } satisfies ChartConfig
type Per = Record<string, number>
export function BarSpark({ axis, perDay, err, covFrom, lab = ["calls", "err"] }:
  { axis: string[]; perDay: Per; err?: Per | null; covFrom?: string | null; lab?: [string, string] }) {
  const hasErr = !!err && axis.some(d => err[d])
  const data = axis.map(d => ({ d, n: perDay[d] || null, e: err?.[d] || null, day: 0 }))
  const pre = covFrom && axis.length && covFrom > axis[0] ? axis.filter(d => d < covFrom).length : 0
  const tip = (i: number) => `${axis[i]} · ${perDay[axis[i]] || 0} ${lab[0]}${err ? ` · ${err[axis[i]] || 0} ${lab[1]}` : ""}`
  // drawn at its size from the first frame (w-30 by h-3.5 or h-1.5), so a
  // later measure changes nothing on a page at rest
  const chart = (key: "n" | "e", h: string, height: number) => (
    <ChartContainer config={BARS} className={cn("block aspect-auto w-full", h)} initialDimension={{ width: 120, height }}>
      <BarChart data={data} margin={{ top: 0, right: 0, bottom: 0, left: 0 }} barCategoryGap={1}>
        <YAxis hide domain={[0, (max: number) => Math.max(1, max)]} />
        {/* a zero bar, kept by its empty shape, carries every day's hover line, a gap day's too */}
        {key === "n" && <Bar dataKey="day" stackId="s" isAnimationActive={false} shape={() => <g />}
          background={({ x, y, width, height, index }: { x: number; y: number; width: number; height: number; index: number }) =>
            <rect key={index} x={x} y={y} width={width} height={height} fill="transparent"><title>{tip(index)}</title></rect>} />}
        <Bar dataKey={key} stackId="s" fill={`var(--color-${key})`} minPointSize={(_: unknown, i: number) => data[i][key] ? 1 : 0} isAnimationActive={false} />
      </BarChart>
    </ChartContainer>)
  return (
    <div data-spark="bar" className="relative flex w-30 shrink-0 flex-col gap-0.5">
      {pre > 0 && <span data-precov title="before capture began: not observed" className="pointer-events-none absolute inset-y-0 left-0 bg-(image:--hatch-fill) opacity-60"
        style={{ width: `${pre / axis.length * 100}%` }} />}
      {chart("n", "h-3.5", 14)}
      {hasErr && <div data-spark="errors">{chart("e", "h-1.5", 6)}</div>}
    </div>
  )
}
