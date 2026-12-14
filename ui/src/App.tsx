import { Button } from "@/components/ui/button"

// An empty shell proving the stack (ticket #168); the top-bar shell is #169.
export function App() {
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-4 p-6">
      <section className="flex flex-col gap-3 rounded-xl border border-line bg-panel p-6">
        <h1 className="text-2xl font-semibold text-ink">hindsight</h1>
        <p className="font-mono text-sm text-ink2">the restyled dashboard lands here, one view at a time</p>
        <Button className="self-start" nativeButton={false} render={<a href="/what" />}>
          open What
        </Button>
      </section>
    </main>
  )
}
