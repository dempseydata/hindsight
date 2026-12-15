// The bottleneck flags in the bundle's Where lib (spec #177, seam 1): the
// rules at their threshold edges, the no-baseline reasons, and the league's
// flags on a small hand-made Where blob. Node strips the types. Expected
// values are ADR-0045 §3's figures written literally, never the constants.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import * as f from "../ui/src/lib/filter.ts";
import * as w from "../ui/src/lib/where.ts";

const calls = (n, e) => ({ n, e });

test("B1: errors flag at exactly 2× the prior rate and +3, with 20 calls in each window", () => {
  assert.deepEqual(w.errorFlag(calls(30, 6), calls(30, 3)), { word: "2× errors", now: "20%", was: "10%" });
  assert.equal(w.errorFlag(calls(25, 5), calls(30, 3)), null);   // rate 2×, only +2
  assert.equal(w.errorFlag(calls(40, 7), calls(40, 4)), null);   // +3, rate 1.75×
  assert.equal(w.errorFlag(calls(30, 6), calls(19, 3)), null);   // 19 prior calls
  assert.equal(w.errorFlag(calls(19, 6), calls(30, 3)), null);   // 19 current calls
  assert.ok(w.errorFlag(calls(20, 6), calls(20, 3)));             // 20 in each: flags
  assert.equal(w.errorFlag(calls(30, 2), calls(30, 1)), null);   // 1→2: a ratio alone never flags
});

test("B1: a ratio reads to one decimal, a trailing .0 dropped", () => {
  assert.equal(w.errorFlag(calls(40, 10), calls(40, 4)).word, "2.5× errors");
  assert.deepEqual(w.errorFlag(calls(40, 7), calls(80, 3)), { word: "4.7× errors", now: "17.5%", was: "3.8%" });
});

test("B2: from zero reads new errors, never a ratio; the floor holds for it too", () => {
  assert.deepEqual(w.errorFlag(calls(25, 3), calls(25, 0)), { word: "new errors", now: "12%", was: "0%" });
  assert.equal(w.errorFlag(calls(25, 2), calls(25, 0)), null);
  assert.equal(w.errorFlag(calls(25, 5), calls(19, 0)), null);
});

const shell = { days: [], range: ["2026-03-01", "2026-08-31"], chips: ["atlas", "ember"],
  hidden: [], tail: 0, sessions: 0, synced: "2026-08-31", breakage: [] };
const SIGNALS = ["errors", "latency", "tokens", "MCP failures"];
beforeEach(() => { f.S.active.clear(); f.init(shell); });

test("B7: the three general reasons each silence every signal; a full prior window gives none", () => {
  assert.deepEqual(w.noBaseline(), []);   // 14 days: compared
  f.toggleDay("2026-08-24", false);
  f.toggleDay("2026-08-28", false);
  assert.deepEqual(w.noBaseline(), [{ reason: "day set selected", signals: SIGNALS }]);
  f.applyPreset("all");
  assert.deepEqual(w.noBaseline(), [{ reason: "all selected", signals: SIGNALS }]);
  f.S.preset = null; f.S.tFrom = "2026-03-05"; f.S.tTo = "2026-03-20"; f.changed();   // a saved range (B18)
  assert.deepEqual(w.noBaseline(), [{ reason: "prior window starts before the first synced day", signals: SIGNALS }]);
});

test("B27: an empty store has nothing to compare, so no reason either", () => {
  f.init({ ...shell, range: [null, null], synced: null, chips: [] });
  assert.deepEqual(w.noBaseline(), []);
});

// A hand-made blob: consumer A's error rise is all in atlas; B is steady in
// ember. At 7 days the prior window is 08-18 – 08-24, so the 08-17 row sits
// outside it, and the cards' prior is the same.
const tool = (d, p, ty, c, n, e) => ({ d, p, ty, c, n, e, nu: 0, durs: [] });
const blob = {
  tools: [tool("2026-08-17", "atlas", "cli", "a", 30, 30), tool("2026-08-20", "atlas", "cli", "a", 30, 3),
    tool("2026-08-28", "atlas", "cli", "a", 30, 6),
    tool("2026-08-20", "ember", "skill", "b", 30, 1), tool("2026-08-28", "ember", "skill", "b", 30, 1)],
  lens: [], sess: [], subd: [], cs: [], models: [], lat: [], hooks: [], retries: [], conn: [], errs: [], sunk: [], med: {},
  cov: { usage_sessions: 0, src: {}, sessions: 0, span: ["2026-03-01", "2026-08-31"], otel: "2026-04-01", hook: null, excluded: 0 },
  cats: [{ t: "cli", on: true }, { t: "skill", on: true }],
};
let inited = false;
const league = (on = ["cli", "skill"]) => {
  if (!inited) { w.initWhere(blob); inited = true; }
  return Object.fromEntries(w.league(new Set(on)).rows.map(o => [o.c, o.flag]));
};

test("B8: cards and flags read the one prior window", () => {
  f.applyPreset("7");
  assert.deepEqual(league(), { a: { word: "2× errors", now: "20%", was: "10%" }, b: null });
  // the errors card's prior counts the same days: 3 + 1 before, 6 + 1 now
  assert.deepEqual(w.cards().cards.find(c => c.label === "errors").delta, { direction: "up", pct: 75 });
});

test("B9: a flag follows the project and category chips", () => {
  f.applyPreset("7");
  f.toggleChip("ember");
  assert.deepEqual(league(), { b: null });              // A's rise is in atlas
  f.toggleChip("ember");
  assert.deepEqual(league(["skill"]), { b: null });     // A's category switched off
});

test("B7: under a reason no league row is flagged", () => {
  f.applyPreset("all");
  assert.deepEqual(league(), { a: null, b: null });
  f.toggleDay("2026-08-20", false);
  f.toggleDay("2026-08-28", false);
  assert.deepEqual(league(), { a: null, b: null });
});
