// UI tests for the restyled What at /what (ticket #170; scenarios W3–W13),
// driving the bundle on the fixture stores.
//
//   npm run ui-test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readFileSync, readdirSync } from "node:fs";
import { serveFixture } from "./floor.mjs";
import { FILTERS, readDeltas } from "./deltas.mjs";

const baseline = JSON.parse(readFileSync(new URL("baselines/deltas.json", import.meta.url)));
const days = (a, b) => (Date.parse(b) - Date.parse(a)) / 864e5 + 1;

let browser, full, quiet, what, shell;
before(async () => {
  [browser, full, quiet] = await Promise.all([chromium.launch(), serveFixture("full"), serveFixture("no-backlog")]);
  [what, shell] = await Promise.all(["what", "shell"].map(async a => (await fetch(`${full.url}/api/${a}`)).json()));
});
after(async () => { await browser?.close(); full?.stop(); quiet?.stop(); });

async function open(url, { theme = "light", reduce = true, filter, init } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme,
    reducedMotion: reduce ? "reduce" : "no-preference" });
  if (filter) await ctx.addInitScript(f => sessionStorage.setItem("filter", JSON.stringify(f)), filter);
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("console", m => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", e => errors.push(String(e)));
  if (url) { await page.goto(url); if (new URL(url).pathname === "/what") await page.locator("#ledger").waitFor(); }
  return { ctx, page, errors };
}
const top = (page, sel) => page.locator(sel).first().evaluate(el => el.getBoundingClientRect().top);

test("W3: the display numeral, the heatmap with its now marker, then the ledger, in order", async () => {
  const { ctx, page, errors } = await open(`${full.url}/what`);
  const numeral = page.locator("#numeral"), heat = page.locator("#heat"), ledger = page.locator("#ledger");
  assert.equal(await numeral.getByRole("button").first().locator("b").textContent(), "26");   // sessions in the default 14 days
  assert.equal(await heat.locator("svg rect[data-date]").count(), 184);
  assert.equal(await heat.getByText("now", { exact: true }).count(), 1);
  assert.equal(await heat.locator(`rect[data-date="${shell.range[1]}"]`).getAttribute("aria-current"), "date");
  assert.ok(await top(page, "#numeral") <= await top(page, "#heat"));
  assert.ok(await top(page, "#heat") < await top(page, "#ledger"));
  assert.ok(await ledger.locator(".row").count() > 20);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("W5: the backlog takes the flagged-exception form, every strip figure computed from the JSON", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  const pend = what.filter(r => r.pend);
  const n = new Set(pend.map(r => r.id)).size, onset = pend.map(r => r.d).sort()[0];
  assert.equal(n, 7);   // the fixture's backlog (test_fixture_store)
  const strip = page.getByRole("note", { name: "insight" });
  assert.equal(await strip.textContent(),
    `pending${n} sessions awaiting analysis since ${onset}, ${days(onset, shell.range[1])} days to the last sync — run an analysis`);
  const panel = page.getByRole("region", { name: "Sessions per day" });
  assert.equal(await panel.evaluate(el => getComputedStyle(el).borderTopStyle), "dashed");
  assert.equal(await page.locator("#heat [data-onset]").count(), 1);
  const onsetCell = await page.locator(`#heat rect[data-date="${onset}"]`).boundingBox();
  const rule = await page.locator("#heat [data-onset] line").boundingBox();
  assert.ok(Math.abs(rule.x - onsetCell.x) <= 2, JSON.stringify([rule, onsetCell]));
  await ctx.close();
});

test("W6: with no backlog there is no form and no space held for one", async () => {
  const { ctx, page } = await open(`${quiet.url}/what`);
  assert.equal(await page.getByRole("note", { name: "insight" }).count(), 0);
  assert.equal(await page.locator("#heat [data-onset]").count(), 0);
  assert.equal(await page.getByText("pending", { exact: true }).count(), 0);
  const panel = page.getByRole("region", { name: "Sessions per day" });
  assert.equal(await panel.evaluate(el => getComputedStyle(el).borderTopStyle), "solid");
  assert.equal(await page.locator("#heat svg").getAttribute("height"), "112");   // seven rows and the month line, no onset line
  await ctx.close();
});

test("W7: caution is only text, a dashed border or a badge carrying its word, in both themes", async () => {
  for (const theme of ["light", "dark"]) {
    const { ctx, page } = await open(`${full.url}/what`, { theme, filter: { preset: "all", active: [], days: [] } });
    const bad = await page.evaluate(() => {
      const probe = document.createElement("i");
      probe.style.color = "var(--caution)";
      document.body.append(probe);
      const caution = getComputedStyle(probe).color;
      probe.remove();
      const out = [], seen = [];
      for (const el of document.querySelectorAll("body *")) {
        const cs = getComputedStyle(el), own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        const id = el.tagName + "." + (el.getAttribute("class") ?? "").slice(0, 60);
        if (cs.backgroundColor === caution) out.push(["swatch", id]);
        for (const side of ["Top", "Right", "Bottom", "Left"])
          if (cs[`border${side}Color`] === caution && parseFloat(cs[`border${side}Width`]) > 0 && cs[`border${side}Style`] !== "dashed")
            out.push(["solid border", id]);
        if (el instanceof SVGElement) {
          if (cs.fill === caution && el.tagName !== "text") out.push(["svg fill", id]);
          if (cs.stroke === caution && cs.strokeDasharray === "none") out.push(["svg solid stroke", id]);
          if (cs.fill === caution || cs.stroke === caution) seen.push(id);
        } else if (cs.color === caution && own) seen.push(id);
        else if (cs.color === caution && !own && el.textContent.trim() === "" && !el.closest("svg")) out.push(["empty caution text", id]);
      }
      return { out, seen: seen.length };
    });
    assert.deepEqual(bad.out, [], theme);
    assert.ok(bad.seen > 0, "some caution was found to check");
    await ctx.close();
  }
});

test("W12: deltas equal the old What's on the same store, for 7, 14, 28, 90 and a day set", async () => {
  for (const [key, filter] of Object.entries(FILTERS)) {
    const { ctx, page } = await open(`${full.url}/what`, { filter });
    assert.deepEqual(await readDeltas(page), baseline.what[key], key);
    await ctx.close();
  }
});

test("W13: day selection by click, more clicks, shift-click, a second click, a preset and the keyboard", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  const cell = d => page.locator(`#heat rect[data-date="${d}"]`);
  const sel = async () => (await page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")))).days.sort();
  const groups = () => page.locator("#ledger h3").allTextContents();
  await cell("2026-08-20").click();
  assert.deepEqual(await sel(), ["2026-08-20"]);
  assert.deepEqual(await groups(), ["2026-08-20"]);
  assert.equal(await cell("2026-08-20").getAttribute("aria-pressed"), "true");
  assert.equal(await cell("2026-08-20").evaluate(el => getComputedStyle(el).stroke),
    await page.evaluate(() => { const i = document.createElement("i"); i.style.color = "var(--accent)"; document.body.append(i); return getComputedStyle(i).color; }));
  assert.equal(await cell("2026-08-21").getAttribute("aria-pressed"), "false");
  await cell("2026-08-10").click();
  await cell("2026-08-12").click();
  await cell("2026-08-15").click({ modifiers: ["Shift"] });
  assert.deepEqual(await sel(), ["2026-08-10", "2026-08-12", "2026-08-13", "2026-08-14", "2026-08-15", "2026-08-20"]);
  await cell("2026-08-13").click();
  assert.deepEqual(await sel(), ["2026-08-10", "2026-08-12", "2026-08-14", "2026-08-15", "2026-08-20"]);
  await page.getByRole("group", { name: "window" }).getByRole("button", { name: "7", exact: true }).click();
  assert.deepEqual(await sel(), []);
  await cell("2026-08-01").focus();
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.date), "2026-08-02");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Enter");
  assert.deepEqual(await sel(), ["2026-08-02", "2026-08-03"]);
  assert.equal(await page.evaluate(() => document.activeElement.dataset.date), "2026-08-03");
  await page.keyboard.press(" ");
  assert.deepEqual(await sel(), ["2026-08-02"]);
  await ctx.close();
});

test("W8: filter state carries from Where to What before first paint, and back", async () => {
  // the old Where cut over in #171: the carry is now Where's bundle to What's
  const first = () => new MutationObserver((_, obs) => {
    const heat = document.querySelector("#heat svg");
    if (!heat || location.pathname !== "/what") return;
    window.__first = { chips: [...document.querySelectorAll('[aria-label="projects"] [aria-pressed=true]')].map(b => b.textContent),
      days: [...heat.querySelectorAll("rect[aria-pressed=true]")].map(r => r.dataset.date) };
    obs.disconnect();
  }).observe(document, { childList: true, subtree: true });
  const { ctx, page } = await open(`${full.url}/where`, { init: first });
  const chips = page.getByRole("group", { name: "projects" });
  await chips.getByRole("button", { name: "atlas", exact: true }).click();
  await page.getByRole("group", { name: "window" }).getByRole("button", { name: "28", exact: true }).click();
  await page.locator('#chart rect[data-date="2026-08-20"]').click();
  await page.locator('#chart rect[data-date="2026-08-22"]').click();
  await page.getByRole("checkbox", { name: "hide cache reads" }).check();
  await page.goto(`${full.url}/what`);
  await page.waitForFunction(() => window.__first);
  assert.deepEqual(await page.evaluate(() => window.__first), { chips: ["atlas"], days: ["2026-08-20", "2026-08-22"] });
  const f = await page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")));
  assert.equal(f.hideCR, true);
  await chips.getByRole("button", { name: "atlas", exact: true }).click();
  await chips.getByRole("button", { name: "beacon", exact: true }).click();
  await page.goto(`${full.url}/where`);
  assert.equal(await chips.getByRole("button", { name: "beacon", exact: true }).getAttribute("aria-pressed"), "true");
  assert.equal(await chips.getByRole("button", { name: "atlas", exact: true }).getAttribute("aria-pressed"), "false");
  assert.equal(await page.getByRole("checkbox", { name: "hide cache reads" }).isChecked(), true);
  assert.equal(await page.locator('#chart rect[data-date="2026-08-22"]').getAttribute("aria-pressed"), "true");
  await ctx.close();
});

test("W9: a hidden project's chip comes back active only with the reveal state", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  const ember = () => page.getByRole("group", { name: "projects" }).getByRole("button", { name: "ember, hidden" });
  await page.getByRole("button", { name: "show hidden (1)" }).click();
  await ember().click();
  await page.reload();
  await page.locator("#ledger").waitFor();
  assert.equal(await ember().getAttribute("aria-pressed"), "true");
  assert.equal(await page.getByRole("button", { name: "show hidden (1)" }).getAttribute("aria-pressed"), "true");
  assert.ok((await page.locator("#ledger .row").allTextContents()).every(t => t.startsWith("ember")));
  await page.getByRole("button", { name: "show hidden (1)" }).click();
  await page.reload();
  await page.locator("#ledger").waitFor();
  assert.equal(await ember().count(), 0);
  assert.deepEqual((await page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")))).active, []);
  await ctx.close();
});

test("W10, W14: with motion on, only the header visual animates, within 400 ms, by opacity alone", async () => {
  const watch = () => {
    window.__anims = [];
    const seen = new Set(), t0 = performance.now();
    const tick = () => {
      for (const a of document.getAnimations()) if (!seen.has(a)) {
        seen.add(a);
        const el = a.effect.target;
        window.__anims.push({ inHeat: !!el.closest?.("#heat"), end: a.effect.getComputedTiming().endTime,
          props: [...new Set(a.effect.getKeyframes().flatMap(k => Object.keys(k)))]
            .filter(k => !["offset", "easing", "composite", "computedOffset"].includes(k)) });
      }
      if (performance.now() - t0 < 2000) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  const { ctx, page } = await open(`${full.url}/what`, { reduce: false, init: watch });
  await page.waitForTimeout(2100);
  const anims = await page.evaluate(() => window.__anims);
  assert.ok(anims.length > 0, "the header visual reveals");
  for (const a of anims) {
    assert.ok(a.inHeat, JSON.stringify(a));
    assert.ok(a.end <= 400, JSON.stringify(a));
    // no value tweens: a gap or a zero is drawn at its stored value from the first frame (W14)
    assert.ok(a.props.every(p => ["opacity", "translate", "scale", "rotate", "transform", "filter"].includes(p)), JSON.stringify(a));
  }
  assert.equal(await page.evaluate(() => document.getAnimations().filter(a => a.playState === "running").length), 0);
  await ctx.close();
});

test("W11: under reduced motion nothing animates, and two screenshots a second apart match", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  const a = await page.screenshot({ fullPage: true });
  await page.waitForTimeout(1000);
  assert.ok(a.equals(await page.screenshot({ fullPage: true })));
  await ctx.close();
});

test("W4: hatching on pre-capture days and not-observed days only, never on an observed zero", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  const hatched = sel => page.locator(sel).evaluateAll(els => els.filter(e => e.getAttribute("fill") === "url(#hatch)").length);
  assert.equal(await hatched("#heat rect:not([data-date])"), 6);   // 2026-03-01 is a Sunday: six days before it
  assert.equal(await hatched("#heat rect[data-date]"), 0);         // on the sessions key every day is observed
  assert.equal(await page.locator('#heat rect[data-date="2026-07-15"]').getAttribute("fill"), null);   // a day with no sessions reads empty
  await page.locator('[data-stat="actions"]').click();
  const pendDays = [...new Set(what.filter(r => r.pend).map(r => r.d))];
  const live = new Set(what.filter(r => !r.pend && r.d).map(r => r.d));
  const allPending = pendDays.filter(d => !live.has(d)).sort();
  assert.ok(allPending.length > 0);
  for (const d of allPending)
    assert.equal(await page.locator(`#heat rect[data-date="${d}"]`).getAttribute("fill"), "url(#hatch)", d);
  assert.equal(await page.locator('#heat rect[data-date="2026-07-20"]').getAttribute("fill"), null);   // the zero-token day is observed
  const pendingRows = page.locator("#ledger .row", { hasText: "pending" });
  assert.equal(await pendingRows.count(), 7);
  for (const row of await pendingRows.all())
    assert.match(await row.locator("[title='not yet analyzed']").evaluate(el => getComputedStyle(el).backgroundImage), /repeating-linear-gradient/);
  assert.equal(await page.locator("#ledger .row:not(:has-text('pending')) [title='not yet analyzed']").count(), 0);
  await ctx.close();
});

test("the session anchor /what#<sid> opens its row in view, and says when it is outside the filter", async () => {
  const s = what.find(r => r.title && r.d === "2026-08-21");
  const { ctx, page } = await open(`${full.url}/what#${s.id}`);
  const row = page.locator(`#ledger details[data-id="${s.id}"]`);
  await page.waitForFunction(id => document.querySelector(`#ledger details[data-id="${id}"]`)?.open, s.id);
  assert.ok(await row.evaluate(el => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; }));
  const old = what.find(r => r.title && r.d < "2026-04-01");
  await page.goto(`${full.url}/what#${old.id}`);
  await page.reload();
  await page.getByText(`session ${old.id} is outside the current filter — widen the window or project chips`).waitFor();
  await ctx.close();
  // Where's error lines link here
  const where = await open(`${full.url}/where`);
  const href = await where.page.locator('a[href^="/what#"]').first().getAttribute("href", { timeout: 5000 });
  await where.page.goto(`${full.url}${href}`);
  const id = decodeURIComponent(href.split("#")[1]);
  const hit = what.find(r => r.id === id);
  if (hit && hit.title && hit.d >= "2026-08-18") assert.ok(await where.page.locator(`#ledger details[data-id="${id}"][open]`).count());
  else if (["skip", "empty", "lost", "pend", "fail"].some(k => hit?.[k])) await where.page.getByText(`session ${id} has no entry to open: `).waitFor();
  else await where.page.getByText(`session ${id} is outside the current filter`).waitFor();
  await where.ctx.close();
});

test("#194: an anchor to a session with no entry says why, in or out of the filter", async () => {
  const pick = k => what.find(r => r[k] && !r.cont);
  const cases = [["skip", "trivial, so nothing was written"], ["empty", "empty, nothing to analyze"],
    ["lost", "transcript pruned before analysis"], ["pend", "not yet analyzed"], ["fail", "analysis failed 3 runs running"]];
  const parked = what.find(r => r.title && r.d === "2026-08-21");   // the store has no failed session: this one becomes it
  for (const [k, why] of cases) {
    const id = k === "fail" ? parked.id : pick(k).id;
    const { ctx, page } = await open(undefined);
    if (k === "fail") await page.route("**/api/what", async r => {
      const rows = await (await r.fetch()).json();
      await r.fulfill({ json: rows.map(x => x.id === id ? { id, p: x.p, d: x.d, fail: 1 } : x) });
    });
    await page.goto(`${full.url}/what#${id}`);
    await page.getByText(`session ${id} has no entry to open: ${why}`, { exact: true }).waitFor();
    assert.equal(await page.getByText("outside the current filter").count(), 0, k);
    await ctx.close();
  }
});

test("W1: the ledger's statuses, records, vocabulary, trivial note and help say what the old page said", async () => {
  const { ctx, page, errors } = await open(`${full.url}/what`, { filter: { preset: "all", active: [], days: [] } });
  const tint = async (word, role) => {
    const b = page.locator("#ledger span:not(:has(*))", { hasText: new RegExp(`^${word}$`) }).first();
    const [bg, color] = await b.evaluate(el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).color]);
    const want = await page.evaluate(r => {
      const i = document.createElement("i"); i.style.cssText = `color: var(--${r}); background: var(--${r === "ink2" ? "well" : r + "-tint"})`;
      document.body.append(i); const cs = getComputedStyle(i); return [cs.backgroundColor, cs.color];
    }, role);
    assert.deepEqual([bg, color], want, word);
  };
  await tint("pending", "caution");
  await tint("lost", "problem");
  await tint("refused", "problem");
  await tint("empty", "ink2");
  await tint("atlas", "ink2");
  await tint("1 subagent", "ink2");
  await tint("1 ADR", "ink2");
  assert.ok(await page.getByText("transcript pruned before analysis — unrecoverable").count());
  const cont = what.find(r => r.cont);
  if (cont) assert.ok(await page.locator("#ledger").getByText(cont.cont).count());
  // the stored Did / Decided render as Actions / Decisions
  const row = page.locator("#ledger details").filter({ hasText: "1 decision" }).first();
  await row.locator("summary").click();
  assert.deepEqual(await row.locator("h4").allTextContents(), ["Actions", "Decisions"]);
  // trivial (SKIP) sessions are left out and counted in the chip note
  const trivialIds = new Set(what.filter(r => r.skip).map(r => r.id));
  assert.equal(await page.locator("#ledger [data-id]").evaluateAll((els, ids) => els.filter(e => ids.includes(e.dataset.id)).length, [...trivialIds]), 0);
  await page.getByText(`${trivialIds.size} trivial sessions excluded`).waitFor();
  // the help carries ADR-0028 §3's counting rule verbatim
  await page.getByRole("button", { name: "help" }).click();
  const adr = readFileSync(new URL(`../docs/adr/${readdirSync(new URL("../docs/adr/", import.meta.url)).find(f => f.startsWith("0028-"))}`, import.meta.url), "utf8");
  const rule = adr.split("\n").find(l => l.startsWith("3. ")).slice(3).replace(/\*\*|`/g, "");
  assert.equal((await page.locator("#whelp").textContent()).replace(/\s+/g, " ").trim(), rule);
  assert.ok(await page.locator("#whelp").isVisible());
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("the empty store renders What with its empty states and no error", async () => {
  const empty = await serveFixture("empty");
  try {
    const { ctx, page, errors } = await open(`${empty.url}/what`);
    await page.getByText("no usage yet — run an analysis first").waitFor();
    await page.getByText("no sessions in this window").waitFor();
    assert.equal(await page.getByRole("note", { name: "insight" }).count(), 0);
    assert.deepEqual(errors, []);
    await ctx.close();
  } finally { empty.stop(); }
});

test("What's page description sits beside the synced line, as the old page said it", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  await page.getByText("token usage per session from OTel, else the transcript's — days without data render as gaps;"
    + " pruned transcripts read unknown, never zero", { exact: true }).waitFor();
  await ctx.close();
});

test("the four trend sparks are shadcn charts over Recharts, drawn without animation", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  const stats = page.locator("[data-stat]");
  assert.equal(await stats.count(), 4);
  for (const s of await stats.all()) assert.equal(await s.locator('[data-slot="chart"] .recharts-surface').count(), 1);
  await ctx.close();
});

test("a failed /api/what names what failed", async () => {
  const { ctx, page } = await open();
  await page.route("**/api/what", r => r.fulfill({ status: 500 }));
  await page.goto(`${full.url}/what`);
  await page.getByText("could not load What's sessions").waitFor();
  await ctx.close();
});

test("#116: a parked session reads failed, in the problem role, and counts under sessions", async () => {
  const { ctx, page } = await open();
  let id;
  await page.route("**/api/what", async r => {
    const rows = await (await r.fetch()).json();
    id = rows.find(x => x.pend && !x.cont).id;
    for (const x of rows) if (x.id === id) { delete x.pend; x.fail = 1; }
    await r.fulfill({ json: rows });
  });
  await page.goto(`${full.url}/what`);
  await page.getByText("analysis failed 3 runs running — retried when the prompt changes or the session grows").first().waitFor();
  const b = page.locator("#ledger span:not(:has(*))", { hasText: /^failed$/ }).first();
  const want = await page.evaluate(() => {
    const i = document.createElement("i"); i.style.color = "var(--problem)"; document.body.append(i); return getComputedStyle(i).color;
  });
  assert.equal(await b.evaluate(el => getComputedStyle(el).color), want);
  assert.ok(id);
  await ctx.close();
});
