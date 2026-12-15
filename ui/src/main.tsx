import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@fontsource-variable/schibsted-grotesk"
import "@fontsource-variable/jetbrains-mono"
import "./index.css"
import { App, VIEW } from "./App"
import { initWhat, type Row } from "./lib/what"
import { initWhere, type WhereData } from "./lib/where"
import { initHow, writeBack, type HowData } from "./lib/how"
import { init, type Shell } from "./lib/filter"

// The filter state is restored from the shell's JSON before the first
// render, and a view's own JSON is in hand by then too.
const root = createRoot(document.getElementById("root")!)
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
Promise.all([load("/api/shell", "the shell"), own]).then(([data, rows]: [Shell, Row[] | WhereData | HowData | null]) => {
  init(data)
  if (VIEW === "what") initWhat(rows as Row[])
  if (VIEW === "where") initWhere(rows as WhereData)
  if (VIEW === "how") initHow(rows as HowData)
  root.render(
    <StrictMode>
      <App />
    </StrictMode>
  )
}).catch(e => {
  console.error(e)
  root.render(<p className="p-4 font-mono text-sm text-ink2">{`could not load ${e.what ?? "the shell"}; is the server running?`}</p>)
})
