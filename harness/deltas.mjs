// Delta parity capture (ADR-0047 §8; W12, R8): the old What's and Where's
// stat-card deltas on the fixture store, for windows 7, 14, 28 and 90 and a
// day-set selection, each as {direction, pct} or "—", never rendered text.
//
//   node deltas.mjs > baselines/deltas.json
//
// Frozen since What and Where cut over (#170, #171): `readDeltas` also reads
// the bundle's cards, for the W12 and R8 parity tests (what.test.mjs, where.test.mjs).
import { chromium } from "playwright";
import { openPage, serveFixture } from "./floor.mjs";

export const DAY_SET = ["2026-08-24", "2026-08-25", "2026-08-28"];
export const FILTERS = {
  ...Object.fromEntries(["7", "14", "28", "90"].map(w => [w, { preset: w, active: [], days: [] }])),
  days: { preset: null, tFrom: null, tTo: null, active: [], days: DAY_SET },
};

// "+12%", "-3%", "0%" or "—" as the old chrome.js delta() renders it
export function parseDelta(text) {
  const m = text.match(/([+-]?\d+)%/);
  if (!m) return "—";
  const pct = Math.abs(+m[1]);
  return { direction: +m[1] > 0 ? "up" : +m[1] < 0 ? "down" : "flat", pct };
}

// each card's label and delta: the old .o-stat-card, or the bundle's [data-stat]
export const readDeltas = page => page.$$eval(".o-stat-card, [data-stat]", cs => cs.map(c => [
  c.dataset.stat ?? c.querySelector(".o-stat-head > span").textContent,
  c.querySelector(".o-delta, [data-delta]").textContent]))
    .then(cards => Object.fromEntries(cards.map(([label, d]) => [label, parseDelta(d)])));

async function main() {
const server = await serveFixture();
let browser;
try {
  browser = await chromium.launch();
  const out = { daySet: DAY_SET };
  for (const view of ["what", "where"]) {
    out[view] = {};
    for (const [key, filter] of Object.entries(FILTERS)) {
      const { ctx, page } = await openPage(browser, `${server.url}/${view}`,
        { theme: "light", reduce: true, filter, ready: ".o-stat-card, [data-stat]" });
      out[view][key] = await readDeltas(page);
      await ctx.close();
    }
  }
  console.log(JSON.stringify(out, null, 1));
} finally {
  await browser?.close();
  server.stop();
}
}

if (import.meta.url === `file://${process.argv[1]}`) await main();
