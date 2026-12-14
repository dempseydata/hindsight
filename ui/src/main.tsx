import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@fontsource-variable/schibsted-grotesk"
import "@fontsource-variable/jetbrains-mono"
import "./index.css"
import { App } from "./App"
import { init, type Shell } from "./lib/filter"

// The filter state is restored from the shell's JSON before the first render.
const root = createRoot(document.getElementById("root")!)
fetch("/api/shell").then(r => {
  if (!r.ok) throw new Error(`/api/shell: ${r.status}`)
  return r.json()
}).then((data: Shell) => {
  init(data)
  root.render(
    <StrictMode>
      <App />
    </StrictMode>
  )
}).catch(e => {
  console.error(e)
  root.render(<p className="p-4 font-mono text-sm text-ink2">could not load the shell; is the server running?</p>)
})
