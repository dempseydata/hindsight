import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@fontsource-variable/schibsted-grotesk"
import "@fontsource-variable/jetbrains-mono"
import "./index.css"
import { App, VIEW, type Stage } from "./App"
import { initWhat, type Row } from "./lib/what"
import { initWhere, type WhereData } from "./lib/where"
import { initHow, writeBack, type HowData } from "./lib/how"
import { init, type Shell } from "./lib/filter"

// The header renders at once (#175); the shell's JSON then brings the
// filters, and the view's own JSON the view. The filter state is restored
// from the shell's JSON before either renders.
const root = createRoot(document.getElementById("root")!)
let stage: Stage = 0
let error: string | undefined   // once set, later stages keep showing it
const show = () => root.render(
  <StrictMode>
    <App stage={stage} error={error} />
  </StrictMode>
)
show()
const get = (url: string) => fetch(url).then(r => {
  if (!r.ok) throw new Error(`${url}: ${r.status}`)
  return r.json()
})
// a failure names what failed: the shell, or the view's own JSON
const load = (url: string, what: string) => get(url).catch(e => { throw Object.assign(e, { what }) })
const own = VIEW === "what" ? load("/api/what", "What's sessions")
  : VIEW === "where" ? load("/api/where", "Where's data")
  // How's ?p= is written back as the active chip before the filter restores
  : VIEW === "how" ? load(`/api/how?p=${encodeURIComponent(writeBack())}`, "How's data") : null
const shell = load("/api/shell", "the shell").then((data: Shell) => {
  init(data)
  stage = 1
  show()
})
Promise.all([shell, own]).then(([, rows]: [void, Row[] | WhereData | HowData | null]) => {
  if (VIEW === "what") initWhat(rows as Row[])
  if (VIEW === "where") initWhere(rows as WhereData)
  if (VIEW === "how") initHow(rows as HowData)
  stage = 2
  show()
}).catch(e => {
  console.error(e)
  error = `could not load ${e.what ?? "the shell"}; is the server running?`
  show()
})
