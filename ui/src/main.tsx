import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@fontsource-variable/schibsted-grotesk"
import "@fontsource-variable/jetbrains-mono"
import "./index.css"
import { App, VIEW } from "./App"
import { initWhat, type Row } from "./lib/what"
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
Promise.all([load("/api/shell", "the shell"), VIEW === "what" ? load("/api/what", "What's sessions") : null]).then(([data, rows]: [Shell, Row[] | null]) => {
  init(data)
  if (rows) initWhat(rows)
  root.render(
    <StrictMode>
      <App />
    </StrictMode>
  )
}).catch(e => {
  console.error(e)
  root.render(<p className="p-4 font-mono text-sm text-ink2">{`could not load ${e.what ?? "the shell"}; is the server running?`}</p>)
})
