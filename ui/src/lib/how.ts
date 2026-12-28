// How's data (ticket #172): /api/how?p= is serve.how_json, one declaring
// project at a time. Stage hues arrive named by the server (ADR-0046 §5);
// the page only maps a hue token to its mark.
export type Run = {
  stage: string; hue: string; start: string; end: string; titles: string[]
  sessions: number; events: number; names: string[]; minor: Record<string, number>
}
export type HowData = {
  projects: string[]; project: string | null; unknown: string | null
  former?: string[]
  declaration?: { state: "valid" | "invalid"; error: string | null; source: string }
  narrative?: { groups: [string, string[]][]; written: string; model: string; stale: boolean } | null
  runs?: Run[]
  trail_sessions?: { day: string; events: number; title: string | null; names: string[]; hue: string }[]
  stages?: { name: string; hue: string; count: number; first: string | null; last: string | null
    markers: Record<string, string[]> }[]
  off_script?: { kind: string; name: string; count: number
    sessions: { id: string; day: string | null; title: string | null; steps: string[] }[] }[]
  boundaries?: Record<string, number>
  tally?: { sessions: number; trail: number; days: number; span: [string, string] | null }
}
export let HOW: HowData
export function initHow(d: HowData) { HOW = d }

// The chosen project becomes the filter's active chip (issue #10), as the old
// How wrote it: ?p= replaces the stored chips, so the view a user goes back
// to shows the project just looked at. Only an explicit ?p= writes.
export function writeBack() {
  const p = new URLSearchParams(location.search).get("p")
  if (p) try {
    sessionStorage.setItem("filter", JSON.stringify(
      { preset: "14", ...JSON.parse(sessionStorage.getItem("filter")!), active: [p] }))
  } catch { /* private mode etc. */ }
  return p ?? ""
}
