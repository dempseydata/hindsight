import { useEffect, useRef, useState } from "react"
import { Search } from "lucide-react"

// The ⌘K project finder (ADR-0046 §2): a native modal dialog, so Esc,
// the focus trap and focus return need no script. Enter or a click picks.
export function Finder({ projects, pick }: { projects: string[]; pick: (p: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [q, setQ] = useState("")
  const [at, setAt] = useState(0)
  const matches = projects.filter(p => p.toLowerCase().includes(q.trim().toLowerCase()))
  const open = () => { setQ(""); setAt(0); dialog.current?.showModal() }
  const choose = (p: string | undefined) => { if (p) { dialog.current?.close(); pick(p) } }

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); open() }
    }
    document.addEventListener("keydown", key)
    return () => document.removeEventListener("keydown", key)
  }, [])
  useEffect(() => { document.getElementById(`finder-${at}`)?.scrollIntoView({ block: "nearest" }) }, [at])

  return (
    <>
      <button type="button" onClick={open} aria-label="find a project (⌘K)"
        className="inline-flex items-center gap-2 rounded-md bg-seg px-2 py-1 text-bar-ink2 hover:text-bar-ink">
        <Search className="size-4" aria-hidden />
        <kbd className="font-mono text-xs">⌘K</kbd>
      </button>
      <dialog ref={dialog} aria-label="find a project"
        onClick={e => e.target === dialog.current && dialog.current.close()}
        className="m-auto mt-24 w-full max-w-md rounded-lg border border-line bg-panel p-0 text-ink shadow-lg backdrop:bg-bg/60">
        <div className="flex items-center gap-2 border-b border-line px-3">
          <Search className="size-4 text-ink3" aria-hidden />
          <input role="combobox" aria-label="project" aria-expanded aria-controls="finder-list" aria-autocomplete="list"
            aria-activedescendant={matches[at] ? `finder-${at}` : undefined}
            value={q} placeholder="project"
            onChange={e => { setQ(e.target.value); setAt(0) }}
            onKeyDown={e => {
              if (e.key === "Enter") { e.preventDefault(); choose(matches[at]) }
              else if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.max(0, Math.min(at + 1, matches.length - 1))) }
              else if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)) }
            }}
            className="w-full bg-transparent py-2 font-mono text-sm outline-none placeholder:text-ink3" />
        </div>
        <ul id="finder-list" role="listbox" className="max-h-72 overflow-auto p-1">
          {matches.map((p, i) => (
            <li key={p} id={`finder-${i}`} role="option" aria-selected={i === at}
              onClick={() => choose(p)} onMouseMove={() => setAt(i)}
              className="cursor-pointer rounded-md px-2 py-1 font-mono text-sm aria-selected:bg-accent-tint aria-selected:text-accent">
              {p}
            </li>
          ))}
          {!matches.length && <li className="px-2 py-1 text-sm text-ink3">no project matches</li>}
        </ul>
      </dialog>
    </>
  )
}
