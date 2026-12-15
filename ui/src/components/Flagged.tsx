import type { ReactNode } from "react"
import { Badge } from "@/components/Badge"
import { cn } from "@/lib/utils"

// The flagged-exception form (ADR-0046 §3, §9c; ADR-0045 §3): a panel whose
// exception is flagged takes a dashed caution border, a caution badge
// carrying its word, and an insight strip whose figures are computed by the
// caller from the view's data, never written in. OnsetMarker marks where the
// exception began on the header visual. With no flag there is no form and
// no space held for one. Caution is never a bare swatch.
export type Flag = { word: string; strip: ReactNode }

export function Flagged({ flag, label, className, children }:
  { flag: Flag | null; label: string; className?: string; children: ReactNode }) {
  return (
    <section aria-label={label}
      className={cn("rounded-lg border bg-panel", flag ? "border-dashed border-caution" : "border-line", className)}>
      {children}
      {flag && (
        <p role="note" aria-label="insight" className="flex items-center gap-2 border-t border-dashed border-caution px-4 py-1.5 text-sm text-ink">
          <Badge role="caution">{flag.word}</Badge>
          <span>{flag.strip}</span>
        </p>
      )}
    </section>
  )
}

// a dashed caution rule at the onset's left edge, its word under the grid:
// an SVG fragment for the header visual, spanning y0 to y1 at x
export function OnsetMarker({ x, y0, y1 }: { x: number; y0: number; y1: number }) {
  return (
    <g data-onset>
      <line x1={x} x2={x} y1={y0} y2={y1} strokeDasharray="2 2" className="stroke-caution" />
      <text x={x} y={y1 + 11} textAnchor="end" className="fill-caution font-mono text-xs">onset</text>
    </g>
  )
}
