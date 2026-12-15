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

const ms = (n, v) => Array(n).fill(v);   // n samples of v ms

test("B3: latency flags slower at exactly 1.5× the prior p50, faster at 0.67×, with 30 samples in each window", () => {
  assert.deepEqual(w.latencyFlag(ms(30, 150), ms(30, 100)), { word: "slower", now: "150ms", was: "100ms" });
  assert.equal(w.latencyFlag(ms(30, 149), ms(30, 100)), null);
  assert.deepEqual(w.latencyFlag(ms(30, 67), ms(30, 100)), { word: "faster", now: "67ms", was: "100ms" });
  assert.equal(w.latencyFlag(ms(30, 68), ms(30, 100)), null);
  assert.equal(w.latencyFlag(ms(29, 150), ms(30, 100)), null);   // 29 current samples
  assert.equal(w.latencyFlag(ms(30, 150), ms(29, 100)), null);   // 29 prior samples
});

test("B3: a zero prior p50 gives no flag, never an infinite ratio", () => {
  assert.equal(w.latencyFlag(ms(30, 150), ms(30, 0)), null);
});

test("B3: p95 never drives a flag", () => {
  // p50 100 ms in both; p95 200 → 600 ms
  assert.equal(w.latencyFlag([...ms(20, 100), ...ms(10, 600)], [...ms(20, 100), ...ms(10, 200)]), null);
});

// A hand-made blob: consumer A's error rise is all in atlas; B is steady in
// ember. At 7 days the prior window is 08-18 – 08-24, so the 08-17 row sits
// outside it, and the cards' prior is the same. Latency at 7 days: model
// opus-5 and MCP tool srv/q 100 → 200 ms, CLI fast 300 → 100 ms, CLI
// unpaired 40 calls each window, only 25 paired in the prior and 30 in the
// current (p50 300 ms; 100 ms if its 10 unpaired calls counted as zeros).
const tool = (d, p, ty, c, n, e, durs = [], extra = {}) => ({ d, p, ty, c, n, e, nu: n - durs.length, durs, ...extra });
const blob = {
  tools: [tool("2026-08-17", "atlas", "cli", "a", 30, 30), tool("2026-08-20", "atlas", "cli", "a", 30, 3),
    tool("2026-08-28", "atlas", "cli", "a", 30, 6),
    tool("2026-08-20", "ember", "skill", "b", 30, 1), tool("2026-08-28", "ember", "skill", "b", 30, 1),
    tool("2026-08-20", "atlas", "mcp", "srv", 30, 0, ms(30, 100), { mt: "q" }),
    tool("2026-08-28", "atlas", "mcp", "srv", 30, 0, ms(30, 200), { mt: "q" }),
    tool("2026-08-20", "atlas", "cli", "fast", 30, 0, ms(30, 300)), tool("2026-08-28", "atlas", "cli", "fast", 30, 0, ms(30, 100)),
    tool("2026-08-20", "atlas", "cli", "unpaired", 40, 0, ms(25, 100)),
    tool("2026-08-28", "atlas", "cli", "unpaired", 40, 0, [...ms(14, 100), ...ms(16, 300)])],
  models: [{ d: "2026-08-28", p: "atlas", m: "opus-5", n: 30, t: [1, 1, 1, 1] }],
  lat: [{ d: "2026-08-20", p: "atlas", m: "opus-5", durs: ms(30, 100) }, { d: "2026-08-28", p: "atlas", m: "opus-5", durs: ms(30, 200) }],
  lens: [], sess: [], subd: [], cs: [], hooks: [], retries: [], conn: [], errs: [], sunk: [], med: {},
  cov: { usage_sessions: 0, src: {}, sessions: 0, span: ["2026-03-01", "2026-08-31"], src_span: { v1: ["2026-03-01", "2026-03-31"], otel: ["2026-04-01", "2026-08-31"] },
    otel: "2026-04-01", hook: null, excluded: 0 },
  cats: [{ t: "cli", on: true }, { t: "skill", on: true }, { t: "mcp", on: true }],
};
const shell = { days: [], range: ["2026-03-01", "2026-08-31"], chips: ["atlas", "ember"],
  hidden: [], tail: 0, sessions: 0, synced: "2026-08-31", breakage: [] };
const SIGNALS = ["errors", "latency", "tokens", "MCP failures"];
f.init(shell);
w.initWhere(blob);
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

const league = (on = ["cli", "skill"]) =>
  Object.fromEntries(w.league(new Set(on)).rows.filter(o => ["a", "b"].includes(o.c)).map(o => [o.c, o.flag]));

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

const latFlags = () => ({
  models: Object.fromEntries(w.models().map(o => [o.m, o.flag])),
  mcp: Object.fromEntries(w.mcp().flatMap(s => s.tools.map(t => [`${s.name}/${t.tool}`, t.flag]))),
  cli: Object.fromEntries(w.cli().main.map(o => [o.c, o.flag])),
});

test("B3, B4: models, MCP tools and CLI tools carry their latency flag; unpaired calls are not samples", () => {
  f.applyPreset("7");
  const slower = { word: "slower", now: "200ms", was: "100ms" };
  assert.deepEqual(latFlags(), { models: { "opus-5": slower }, mcp: { "srv/q": slower },
    cli: { a: null, fast: { word: "faster", now: "100ms", was: "300ms" }, unpaired: null } });
  // B4: unpaired calls neither count as samples nor move the row's p50
  assert.equal(w.cli().main.find(o => o.c === "unpaired").p50, 300);
});

test("model names toString, constructor and __proto__ are rows like any other", () => {
  const names = ["toString", "constructor", "__proto__"];
  w.initWhere({ ...blob, models: names.map(m => ({ d: "2026-08-28", p: "atlas", m, n: 1, t: [0, 0, 0, 0] })),
    lat: names.map(m => ({ d: "2026-08-28", p: "atlas", m, durs: [100] })) });
  try {
    f.applyPreset("7");
    assert.deepEqual(w.models().map(o => [o.m, o.n, o.p50]).sort(),
      [["__proto__", 1, 100], ["constructor", 1, 100], ["toString", 1, 100]]);
    assert.equal({}.n, undefined);   // nothing leaked onto the prototype
  } finally { w.initWhere(blob); }
});

test("B7: a prior window before OTEL coverage silences model latency and MCP failures; tool latency still flags", () => {
  f.applyPreset("7");
  const otel = blob.cov.otel;
  blob.cov.otel = "2026-08-20";   // OTEL began inside the prior window 08-18 – 08-24
  try {
    assert.deepEqual(w.noBaseline(), [{ reason: "prior window starts before OTEL coverage", signals: ["model latency", "MCP failures"] }]);
    const l = latFlags();
    assert.deepEqual(l.models, { "opus-5": null });
    assert.equal(l.mcp["srv/q"].word, "slower");
    assert.equal(l.cli.fast.word, "faster");
    assert.equal(league().a.word, "2× errors");   // errors come from transcripts too
  } finally { blob.cov.otel = otel; }
});

test("B7: under a general reason no latency flag either", () => {
  f.applyPreset("all");
  const l = latFlags();
  assert.deepEqual([...Object.values(l.models), ...Object.values(l.mcp), ...Object.values(l.cli)].filter(Boolean), []);
});

test("B6: MCP failures flag at 2× the prior and +3, with no floor; from zero, new failures at 3", () => {
  assert.deepEqual(w.failureFlag(5, 2), { word: "2.5× failures", now: "5", was: "2" });
  assert.equal(w.failureFlag(4, 2), null);                         // 2×, only +2
  assert.equal(w.failureFlag(9, 5), null);                         // +4, 1.8×
  assert.deepEqual(w.failureFlag(6, 3), { word: "2× failures", now: "6", was: "3" });
  assert.deepEqual(w.failureFlag(3, 0), { word: "new failures", now: "3", was: "0" });
  assert.equal(w.failureFlag(2, 0), null);
  assert.equal(w.failureFlag(2, 1), null);                         // 1→2 never flags
});

// connection events at 7 days: prior 08-18 – 08-24, current 08-25 – 08-31
const conn = (d, srv, st, n = 1, p = "atlas") => Array.from({ length: n }, (_, i) => ({ d, p, sid: `${srv}-${d}-${i}`, srv, st, ms: 10 }));
const connBlob = { ...blob, conn: [
  ...conn("2026-08-28", "fresh", "failed", 3), ...conn("2026-08-28", "fresh", "disconnected", 40),
  ...conn("2026-08-20", "rise", "failed", 2), ...conn("2026-08-28", "rise", "failed", 5),
  ...conn("2026-08-20", "near", "failed", 1), ...conn("2026-08-28", "near", "failed", 2),
  ...conn("2026-08-28", "closes", "connected", 1), ...conn("2026-08-28", "closes", "disconnected", 40),
  ...conn("2026-08-28", "__proto__", "failed", 3),
  ...conn("2026-08-20", "elsewhere", "failed", 1, "ember"), ...conn("2026-08-28", "elsewhere", "failed", 3),
] };
const connFlags = () => Object.fromEntries(w.connections().map(o => [o.s, o.flag]));

test("B6: connection rows carry their failure flag; disconnected never counts; the prior follows the project chips", () => {
  w.initWhere(connBlob);
  try {
    f.applyPreset("7");
    assert.deepEqual(connFlags(), {
      fresh: { word: "new failures", now: "3", was: "0" },
      rise: { word: "2.5× failures", now: "5", was: "2" },
      near: null, closes: null, ["__proto__"]: { word: "new failures", now: "3", was: "0" },
      elsewhere: null,   // 1→3: +2
    });
    f.toggleChip("atlas");   // atlas only: the prior's one failure was in ember
    assert.deepEqual(connFlags().elsewhere, { word: "new failures", now: "3", was: "0" });
  } finally { w.initWhere(blob); }
});

test("B7: a prior window before OTEL coverage silences model latency and MCP failures; under a general reason no failure flag", () => {
  w.initWhere(connBlob);
  const otel = blob.cov.otel;
  try {
    f.applyPreset("7");
    blob.cov.otel = "2026-08-20";
    assert.deepEqual(w.noBaseline(), [{ reason: "prior window starts before OTEL coverage", signals: ["model latency", "MCP failures"] }]);
    assert.deepEqual(Object.values(connFlags()).filter(Boolean), []);
    blob.cov.otel = otel;
    f.applyPreset("all");
    assert.deepEqual(Object.values(connFlags()).filter(Boolean), []);
  } finally { blob.cov.otel = otel; w.initWhere(blob); }
});

test("B5: tokens flag at ±50% on the card's own figure, the badge reading the card's delta; a zero prior never", () => {
  assert.deepEqual(w.tokenFlag(1_500_000, 1_000_000), { word: "+50%", now: "1.5M", was: "1.0M" });
  assert.equal(w.tokenFlag(1_490_000, 1_000_000), null);
  assert.deepEqual(w.tokenFlag(500_000, 1_000_000), { word: "-50%", now: "500.0k", was: "1.0M" });
  assert.equal(w.tokenFlag(510_000, 1_000_000), null);
  assert.equal(w.tokenFlag(1_000_000, 0), null);
  assert.equal(f.delta(1_000_000, 0), "—");   // and the delta stays "—" (B5 step 4)
  // thresholds on raw values: +49.6% shows as +50% on the card, yet does not flag
  assert.equal(w.tokenFlag(1_496_000, 1_000_000), null);
  assert.equal(w.tokenFlag(1_604_000, 1_000_000).word, "+60%");
});

// token day rows at 7 days: prior 08-20, current 08-28 — input +40%, output
// +60%, cache create flat, cache read +80%; the numeral +69% with cache
// reads shown (1300 → 2200), +33% with them hidden (300 → 400)
const tokShell = { ...shell, days: [{ d: "2026-08-20", p: "atlas", t: [100, 100, 100, 1000] },
  { d: "2026-08-28", p: "atlas", t: [140, 160, 100, 1800] }] };
const tokFlags = () => { const c = w.cards(); return Object.fromEntries([c.numeral, ...c.cards].map(o => [o.label, o.flag])); };

test("B5, B21: the token cards and the numeral carry their flag; the numeral's follows the cache-read toggle", () => {
  f.init(tokShell);
  f.applyPreset("7");
  assert.deepEqual(tokFlags(), { tokens: { word: "+69%", now: "2.2k", was: "1.3k" }, input: null,
    output: { word: "+60%", now: "160", was: "100" }, "cache create": null,
    "cache read": { word: "+80%", now: "1.8k", was: "1.0k" }, sessions: null, "tool calls": null, errors: null, subagents: null });
  f.setHideCR(true);
  try {
    const t = tokFlags();
    assert.equal(t.tokens, null);                     // 300 → 400: +33%
    assert.equal(t["cache read"].word, "+80%");        // the four token cards unchanged
    assert.equal(t.output.word, "+60%");
  } finally { f.setHideCR(false); }
  f.applyPreset("all");
  assert.deepEqual(Object.values(tokFlags()).filter(Boolean), []);
});

test("B7: a token-source boundary in the prior or current window silences tokens only", () => {
  const src = blob.cov.src_span;
  const tokens = [{ reason: "prior window crosses a token-source change", signals: ["tokens"] }];
  f.init(tokShell);
  f.applyPreset("7");
  try {
    blob.cov.src_span = { v1: ["2026-03-01", "2026-08-21"], otel: ["2026-08-22", "2026-08-31"] };   // in the prior
    assert.deepEqual(w.noBaseline(), tokens);
    assert.deepEqual(Object.values(tokFlags()).filter(Boolean), []);
    assert.equal(league().a.word, "2× errors");                       // errors still judged
    assert.equal(latFlags().models["opus-5"].word, "slower");          // latency too
    assert.deepEqual(w.cards().cards.find(c => c.label === "output").delta, { direction: "up", pct: 60 });   // the delta stands
    blob.cov.src_span = { v1: ["2026-03-01", "2026-08-29"], otel: ["2026-08-26", "2026-08-31"] };   // an interleave, in the current
    assert.deepEqual(w.noBaseline(), tokens);
    blob.cov.src_span = { otel: ["2026-03-01", "2026-08-31"] };      // one source: the store's own first and last day
    assert.deepEqual(w.noBaseline(), []);
    assert.equal(tokFlags().output.word, "+60%");
    blob.cov.src_span = { v1: ["2026-03-01", "2026-08-16"], otel: ["2026-08-17", "2026-08-31"] };   // both days before the prior
    assert.deepEqual(w.noBaseline(), []);
    blob.cov.otel = "2026-08-20";   // both reasons: OTEL's line first, then tokens'
    blob.cov.src_span = { v1: ["2026-03-01", "2026-08-21"], otel: ["2026-08-22", "2026-08-31"] };
    assert.deepEqual(w.noBaseline().map(n => n.signals), [["model latency", "MCP failures"], ["tokens"]]);
  } finally { blob.cov.src_span = src; blob.cov.otel = "2026-04-01"; }
});
