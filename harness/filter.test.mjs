// The ported filter helpers (ticket #169), through their public functions,
// against worked examples from the old filter's rules. Node strips the types.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import * as f from "../ui/src/lib/filter.ts";

const shell = { days: [], range: ["2026-03-01", "2026-08-31"], chips: ["atlas", "ember"],
  hidden: ["ember"], tail: 0, sessions: 0, synced: "2026-08-31", breakage: [] };
beforeEach(() => { f.S.active.clear(); f.S.reveal = false; f.init(shell); });

test("the default window is the last 14 synced days", () => {
  assert.equal(f.S.preset, "14");
  assert.deepEqual([f.S.tFrom, f.S.tTo], ["2026-08-18", "2026-08-31"]);
  assert.equal(f.selDays("2026-03-01").length, 14);
});

test("the prior window is the equal span just before, or none", () => {
  f.applyPreset("7");
  const prior = f.priorWin("2026-03-01");
  assert.deepEqual(["2026-08-17", "2026-08-18", "2026-08-24", "2026-08-25"].map(prior),
    [false, true, true, false]);
  assert.equal(f.priorWin("2026-08-20"), null);   // not wholly inside the synced range
  f.applyPreset("all");
  assert.equal(f.priorWin("2026-03-01"), null);
});

test("a day set replaces the preset and has no prior window", () => {
  f.toggleDay("2026-08-28", false);
  f.toggleDay("2026-08-24", true);   // shift-click: the range back to the last-clicked day
  assert.equal(f.S.preset, null);
  assert.deepEqual(f.selDays("2026-03-01"), ["2026-08-24", "2026-08-25", "2026-08-26", "2026-08-27", "2026-08-28"]);
  assert.equal(f.priorWin("2026-03-01"), null);
  assert.equal(f.inWin("2026-08-29"), false);
  f.applyPreset("14");   // a preset empties the set
  assert.equal(f.S.days.size, 0);
});

test("the delta is a rounded percent, flat at 0, and none without a prior", () => {
  assert.deepEqual(f.delta(150, 100), { direction: "up", pct: 50 });
  assert.deepEqual(f.delta(1, 3), { direction: "down", pct: 67 });
  assert.deepEqual(f.delta(100, 100), { direction: "flat", pct: 0 });
  assert.equal(f.delta(5, 0), "—");
});

test("un-revealing drops a hidden project from the active chips", () => {
  f.toggleReveal();
  f.toggleChip("ember");
  f.toggleChip("atlas");
  f.toggleReveal();
  assert.deepEqual([...f.S.active], ["atlas"]);
});

test("an empty store degrades every preset to all", () => {
  f.init({ ...shell, range: [null, null], synced: null, chips: [], hidden: [] });
  f.applyPreset("7");
  assert.deepEqual([f.S.tFrom, f.S.tTo], [null, null]);
});
