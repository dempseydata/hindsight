// The floor harness (ADR-0047 §1, §9; spec #165 seam 2): measures any route,
// at 1440×900, at rest, in a fresh browser context per measurement, in both
// themes, each with motion on and with reduced motion emulated. Prints JSON.
//
//   node floor.mjs [--url http://127.0.0.1:PORT] <route>...
//
// Without --url it serves the synthetic fixture store through serve_fixture.py.
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { chromium } from "playwright";

// Floor figures per view, keyed by the route's last path segment, so
// /app/what reads as what. A restyled view keeps these selectors or adds its own.
export const FLOOR = {
  what: { row: "#ledger .row" },
  where: { top: "[data-panel=league]" },   // the consumer league panel (ADR-0047 §7)
  how: { top: "[data-panel=status]" },   // the Status panel (ADR-0029 §3)
};
const FOLD = 900;
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);

export async function serveFixture(store = "full") {
  const py = spawn("python3", [new URL("serve_fixture.py", import.meta.url).pathname, store],
    { stdio: ["ignore", "pipe", "inherit"] });
  const [line] = await createInterface({ input: py.stdout })[Symbol.asyncIterator]().next()
    .then(r => [r.value]);
  if (!line?.startsWith("http")) throw new Error(`fixture server did not start: ${line}`);
  return { url: line.trim(), stop: () => py.kill() };
}

// a fresh context per call: filter state rides sessionStorage across views (ADR-0029)
// `ready`: a selector to wait for first, as the bundle renders after its JSON arrives
export async function openPage(browser, url, { theme, reduce, filter, ready }) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: FOLD },
    colorScheme: theme, reducedMotion: reduce ? "reduce" : "no-preference" });
  await ctx.addInitScript(([t, f]) => {
    localStorage.setItem("theme", t);   // the theme pin (ADR-0017)
    if (f) sessionStorage.setItem("filter", JSON.stringify(f));
  }, [theme, filter]);
  const page = await ctx.newPage();
  const offLoopback = [];
  page.on("request", r => {
    const u = new URL(r.url());
    if (/^(https?|wss?):$/.test(u.protocol) && !LOOPBACK.has(u.hostname)) offLoopback.push(r.url());
  });
  const response = await page.goto(url, { waitUntil: "load" });
  if (!response.ok()) throw new Error(`${url} answered ${response.status()}`);
  if (ready) await page.locator(ready).first().waitFor();
  // at rest: fonts in, every running finite animation settled (a cancel
  // rejects, a pause never settles: hence allSettled and the 10s cap)
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.race([new Promise(r => setTimeout(r, 10000)), Promise.allSettled(document.getAnimations()
      .filter(a => a.playState === "running" && a.effect?.getComputedTiming().endTime !== Infinity)
      .map(a => a.finished))]);
  });
  return { ctx, page, offLoopback };
}

function figures(page, view) {
  return page.evaluate(([sel, fold]) => {
    const top = el => el && Math.round(el.getBoundingClientRect().top + scrollY);
    const out = { pageHeight: document.documentElement.scrollHeight };
    if (sel?.row) {
      const rows = [...document.querySelectorAll(sel.row)];
      out.firstRowTop = top(rows[0]) ?? null;
      out.rowsAboveFold = rows.filter(r => r.getBoundingClientRect().bottom + scrollY <= fold).length;
    }
    if (sel?.top) out.top = top(document.querySelector(sel.top)) ?? null;
    return out;
  }, [FLOOR[view], FOLD]);
}

async function measure(browser, base, route, theme, reduce) {
  const view = new URL(route, base).pathname.split("/").filter(Boolean).at(-1);
  const ready = Object.values(FLOOR[view] ?? {})[0];
  const { ctx, page, offLoopback } = await openPage(browser, base + route, { theme, reduce, ready });
  const out = { route, theme, reducedMotion: reduce, ...(await figures(page, view)) };
  if (reduce) {
    out.animations = await page.evaluate(() => document.getAnimations().length);
    // compared in memory: a screenshot never touches the disk
    const a = await page.screenshot({ fullPage: true });
    await page.waitForTimeout(1000);
    out.stable = a.equals(await page.screenshot({ fullPage: true }));
  }
  out.offLoopback = offLoopback;
  await ctx.close();
  return out;
}

async function main(argv) {
  const i = argv.indexOf("--url");
  const routes = argv.filter((a, j) => j !== i && j !== i + 1 || i < 0);
  if (!routes.length) throw new Error("usage: node floor.mjs [--url BASE] <route>...");
  const server = i < 0 ? await serveFixture() : null;
  const base = server?.url ?? argv[i + 1];
  let browser;
  try {
    browser = await chromium.launch();
    const results = [];
    for (const route of routes)
      for (const theme of ["light", "dark"])
        for (const reduce of [false, true]) results.push(await measure(browser, base, route, theme, reduce));
    console.log(JSON.stringify(results, null, 1));
  } finally {
    await browser?.close();
    server?.stop();
  }
}

if (import.meta.url === `file://${process.argv[1]}`) await main(process.argv.slice(2));
