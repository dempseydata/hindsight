import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

// Badges (ADR-0046 §5): a status is its role's colour on its tint, carrying
// its word; a record is a neutral chip. There is no other kind.
const ROLE = {
  chip: "border border-line bg-well text-ink2",
  caution: "bg-caution-tint text-caution",
  problem: "bg-problem-tint text-problem",
  now: "bg-accent-tint text-accent",
}
export function Badge({ role = "chip", title, className, children }:
  { role?: keyof typeof ROLE; title?: string; className?: string; children: ReactNode }) {
  return (
    <span title={title} className={cn("inline-block rounded-sm px-1.5 font-mono text-xs leading-5 whitespace-nowrap", ROLE[role], className)}>
      {children}
    </span>
  )
}
