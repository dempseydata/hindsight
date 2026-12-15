// UI tests for the restyled Where at /where (ticket #171; scenarios R1–R9),
// driving the bundle on the fixture stores. They carry the assertions the
// old Where's HTML tests made (test_serve.py before #171), as the page shows them.
//
//   npm run ui-test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readFileSync, writeFileSync } from "node:fs";
import { serveFixture } from "./floor.mjs";
import { DAY_SET, FILTERS, readDeltas } from "./deltas.mjs";

const baseline = JSON.parse(readFileSync(new URL("baselines/deltas.json", import.meta.url)));
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);

let browser, full, flags, where, shell;
before(async () => {
  [browser, full, flags] = await Promise.all([chromium.launch(), serveFixture("full"), serveFixture("flags")]);
  [where, shell] = await Promise.all(["where", "shell"].map(async a => (await fetch(`${full.url}/api/${a}`)).json()));
});
after(async () => { await browser?.close(); full?.stop(); flags?.stop(); });

async function open(url, { theme = "light", reduce = true, filter, init, route } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme,
    reducedMotion: reduce ? "reduce" : "no-preference" });
  if (filter) await ctx.addInitScript(f => sessionStorage.setItem("filter", JSON.stringify(f)), filter);
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  if (route) await route(page);
  const errors = [], requests = [];
  page.on("console", m => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", e => errors.push(String(e)));
  page.on("request", r => requests.push(r.url()));
  if (url) { await page.goto(url); await page.locator("[data-panel=league]").waitFor(); }
  return { ctx, page, errors, requests };
}
const panel = (page, id) => page.locator(`[data-panel="${id}"]`);
const role = (page, r) => page.evaluate(r => {   // a token role's computed colour
  const i = document.createElement("i"); i.style.color = `var(--${r})`; document.body.append(i);
  const c = getComputedStyle(i).color; i.remove(); return c;
}, r);
const stored = page => page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")));

test("R3: the panels in ADR-0046 §9b's order, reliability where it shipped, no error, nothing off loopback", async () => {
  const { ctx, page, errors, requests } = await open(`${full.url}/where`);
  const ids = await page.locator("main [data-panel]").evaluateAll(els => els.map(e => e.dataset.panel));
  assert.deepEqual(ids, ["header", "league", "models", "mcp", "cli", "sunk", "reliability", "hooks"]);
  const titles = await page.locator("main [data-panel] h2").allTextContents();
  assert.deepEqual(titles, ["Tokens per day", "Consumer league", "Models", "MCP servers", "CLI tools",
    "Session-start sunk cost", "Reliability", "Hook activity"]);
  // the key figures sit in the header panel, ahead of the league
  assert.equal(await panel(page, "header").locator("[data-stat]").count(), 8);
  assert.deepEqual(errors, []);
  assert.deepEqual(requests.filter(u => !LOOPBACK.has(new URL(u).hostname)), []);
  await ctx.close();
});

test("R4: the key-figures column holds the eight stat figures with their trend sparks, beside the display numeral", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const figs = panel(page, "header").getByRole("group", { name: "key figures" }).locator("[data-stat]");
  assert.deepEqual(await figs.evaluateAll(els => els.map(e => e.dataset.stat)),
    ["input", "output", "cache create", "cache read", "sessions", "tool calls", "errors", "subagents"]);
  for (const f of await figs.all()) assert.equal(await f.locator('[data-slot="chart"] .recharts-surface').count(), 1);
  // the old cards' dim lines (#36, #13)
  assert.match(await page.locator('[data-stat="errors"]').textContent(), /\+\d+ unknown/);
  assert.match(await page.locator('[data-stat="subagents"]').textContent(), /\d+% of tokens/);
  const numeral = page.locator("#numeral [data-numeral]");
  assert.equal(await numeral.count(), 1);
  const sum = shell.days.filter(r => r.d >= "2026-08-18").reduce((a, r) => a + r.t[0] + r.t[1] + r.t[2] + r.t[3], 0);
  assert.equal(await numeral.locator("b").textContent(), `${(sum / 1e6).toFixed(1)}M`);   // every token in the default 14 days
  assert.ok((await numeral.boundingBox()).x < (await page.locator("#chart").boundingBox()).x);
  await ctx.close();
});

test("R8: deltas equal the old Where's on the same store, for 7, 14, 28, 90 and a day set", async () => {
  for (const [key, filter] of Object.entries(FILTERS)) {
    const { ctx, page } = await open(`${full.url}/where`, { filter });
    assert.deepEqual(await readDeltas(page), baseline.where[key], key);
    await ctx.close();
  }
});

test("R7: a rise on the token and error cards is problem; every other delta ink2; caution on none", async () => {
  const { ctx, page } = await open(`${full.url}/where`, { filter: FILTERS["14"] });
  const [problem, ink2, caution] = await Promise.all(["problem", "ink2", "caution"].map(r => role(page, r)));
  const colour = label => page.locator(`[data-stat="${label}"] [data-delta]`).evaluate(el => getComputedStyle(el).color);
  assert.equal(await colour("output"), problem);          // +20%, a token card
  assert.equal(await colour("cache create"), problem);    // +2%
  assert.equal(await colour("input"), ink2);              // -11%: a fall is ink2
  assert.equal(await colour("cache read"), ink2);         // 0%
  for (const l of ["sessions", "tool calls", "subagents"]) assert.equal(await colour(l), ink2, l);   // rises, not cost cards
  await ctx.close();
  // errors rose against a 28-day window? no: down 78%, so ink2; the rise case is a token card's
  const d28 = await open(`${full.url}/where`, { filter: FILTERS["28"] });
  assert.equal(await d28.page.locator('[data-stat="errors"] [data-delta]').evaluate(el => getComputedStyle(el).color), ink2);
  const all = await d28.page.locator("[data-delta]").evaluateAll(els => els.map(e => getComputedStyle(e).color));
  assert.ok(!all.includes(caution));
  await d28.ctx.close();
});

test("R7: an errors rise is problem", async () => {
  // the fixture's errors never rise against a whole prior window, so serve one that does
  const route = page => page.route("**/api/where", async r => {
    const w = structuredClone(where);
    w.tools.push({ d: shell.range[1], p: "atlas", ty: "cli", c: "git", n: 50, e: 40, nu: 0, durs: [] });
    w.tools.push({ d: "2026-08-10", p: "atlas", ty: "cli", c: "git", n: 5, e: 1, nu: 0, durs: [] });
    await r.fulfill({ json: w });
  });
  const { ctx, page } = await open(`${full.url}/where`, { filter: FILTERS["14"], route });
  assert.equal(await page.locator('[data-stat="errors"] [data-delta]').evaluate(el => getComputedStyle(el).color), await role(page, "problem"));
  assert.match(await page.locator('[data-stat="errors"] [data-delta]').textContent(), /^\+/);
  await ctx.close();
});

test("R5: bar sparks share one 30-day axis, a missing day a gap; errors in problem directly beneath calls", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const sparks = page.locator('[data-spark="bar"]');
  assert.ok(await sparks.count() > 15);
  const widths = new Set(await sparks.evaluateAll(els => els.map(e => Math.round(e.getBoundingClientRect().width))));
  assert.equal(widths.size, 1);
  // one hover line per day on the shared axis, the newest the last synced day
  const play = panel(page, "league").locator("details[data-k='mcp|playwright'] summary [data-spark=bar]");
  const tips = (await play.locator("title").allTextContents()).filter(Boolean);
  assert.equal(tips.length, 30);   // every day, a gap day too
  assert.ok(tips[29].startsWith(`${shell.range[1]} ·`));
  // a day with no calls draws no bar (null, never a zero-height mark)
  const bars = await play.locator("> [data-slot=chart] path.recharts-rectangle").count();
  assert.equal(bars, tips.filter(t => !t.includes(" · 0 calls")).length);
  // the errors spark: under the calls spark, in the problem role
  const errs = play.locator('[data-spark="errors"]');
  assert.equal(await errs.count(), 1);
  const [calls, under] = await Promise.all([play.locator("[data-slot=chart]").first().boundingBox(), errs.boundingBox()]);
  assert.ok(under.y >= calls.y + calls.height - 1 && Math.abs(under.x - calls.x) < 1);
  assert.equal(await errs.locator("path.recharts-rectangle").first()
    .evaluate(el => getComputedStyle(el).fill), await role(page, "problem"));
  // no errors, no errors spark
  assert.equal(await panel(page, "league").locator("details[data-k='cli|git'] [data-spark=errors]").count(), 0);
  await ctx.close();
});

test("R5, R6: a pre-coverage region is hatched, as not observed", async () => {
  // the fixture's capture began months before the axis: move it inside to see the mark
  const axisDay = n => new Date(Date.parse(shell.range[1]) - (29 - n) * 864e5).toISOString().slice(0, 10);
  const route = page => page.route("**/api/where", r => r.fulfill({ json: { ...where, cov: { ...where.cov, hook: axisDay(10) } } }));
  const { ctx, page } = await open(`${full.url}/where`, { route });
  const hooks = panel(page, "hooks");
  const pre = hooks.locator("[data-precov]");
  assert.equal(await pre.count(), await hooks.locator("tbody tr").count());
  const [mark, spark] = await Promise.all([pre.first().boundingBox(), hooks.locator("[data-spark=bar]").first().boundingBox()]);
  assert.ok(Math.abs(mark.width - spark.width / 3) < 1, `${mark.width} of ${spark.width}`);
  assert.match(await pre.first().evaluate(el => getComputedStyle(el).backgroundImage), /repeating-linear-gradient/);
  // only where coverage starts later: the league is transcript-fed, no mark
  assert.equal(await panel(page, "league").locator("[data-precov]").count(), 0);
  assert.equal(await panel(page, "reliability").locator("[data-precov]").count(), 0);   // OTEL from April
  await ctx.close();
});

test("R5: under a day set each trend spark breaks between non-adjacent days, a lone day a dot", async () => {
  const { ctx, page } = await open(`${full.url}/where`, { filter: FILTERS.days });
  assert.deepEqual(DAY_SET, ["2026-08-24", "2026-08-25", "2026-08-28"]);
  for (const f of await page.locator("[data-stat]").all()) {
    assert.equal(await f.locator(".recharts-area-dots circle").count(), 1, await f.getAttribute("data-stat"));
    assert.equal(await f.locator(".recharts-area-curve").count(), 1);
  }
  await ctx.close();
});

test("R6: the league keeps the all-time 5-call floor; the tail rides collapsed below", async () => {
  const { ctx, page } = await open(`${full.url}/where`, { filter: FILTERS["90"] });
  const league = panel(page, "league");
  assert.equal(await league.locator("details[data-k='cli|five-calls']").count(), 1);
  assert.equal(await league.locator("details[data-k='cli|four-calls']").count(), 0);
  const tail = league.locator("details[data-k='_tail']");
  assert.match(await tail.locator("summary").textContent(), /^\d+ visible-category consumers under 5 all-time calls · \d+ calls in window$/);
  assert.match(await tail.textContent(), /four-calls/);
  // CLI keeps its lump row the same way
  assert.match(await panel(page, "cli").locator("details[data-k='_lump'] summary").textContent(),
    /programs under 5 all-time calls .* \(one-offs and Bash-parse leakage — known scan ceiling\)/);
  await ctx.close();
});

test("R6, R1: coverage gaps and scope stay visible; the long notes sit behind each panel's help", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const wcov = await page.locator("#wcov").textContent();
  for (const s of ["from transcript usage", "output tokens undercounted", "OTEL capture from 2026-04-01", "hooks from 2026-04-15",
    "pruned transcripts read unknown, never zero", "of hindsight's own analysis sessions excluded"]) assert.ok(wcov.includes(s), s);
  assert.ok(await page.locator("#wcov").isVisible());
  const sub = id => panel(page, id).locator("[data-sub]");
  const visible = {
    league: "Session lens covers sessions with known usage only",
    models: "capture began 2026-04-01",
    mcp: "unpaired calls count but carry no duration",
    sunk: "Reads today's filesystem, all-time — the window doesn't apply, project chips do.",
    reliability: "the shaded spark region predates it. A session OTEL saw but sync never did counts with its project unknown",
    hooks: "Capture began 2026-04-15 — the shaded spark region predates it. Hooks are user-scope: project chips don't apply.",
  };
  for (const [id, s] of Object.entries(visible)) {
    assert.ok(await sub(id).isVisible(), id);
    assert.ok((await sub(id).textContent()).includes(s), id);
  }
  const help = id => page.locator(`#${id}-help`);
  for (const id of ["league", "models", "mcp", "cli", "sunk", "reliability", "hooks"]) {
    assert.equal(await help(id).isVisible(), false, id);   // closed by default
    for (const gap of ["apture began", "predates it", "user-scope", "all-time —"])
      assert.ok(!(await help(id).textContent()).includes(gap), `${id}: ${gap}`);
  }
  assert.ok((await help("hooks").textContent()).includes("hook_execution_complete"));
  assert.ok((await help("models").textContent()).includes("from OTEL api_request where OTEL saw the session, else from transcript usage"));
  assert.ok(!(await help("sunk").textContent()).includes("first usage row"));
  await panel(page, "hooks").getByRole("button", { name: "help" }).click();
  assert.ok(await help("hooks").isVisible());
  await ctx.close();
});

test("R9: the category chips keep their defaults and scope the league alone; consumer types are record chips", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const chips = panel(page, "league").getByRole("group", { name: "categories" });
  const pressed = () => chips.getByRole("button").evaluateAll(bs => bs.map(b => [b.dataset.t, b.getAttribute("aria-pressed")]));
  assert.deepEqual(await pressed(), [["mcp", "true"], ["cli", "true"], ["skill", "true"], ["shell", "false"], ["builtin", "false"]]);
  assert.match(await chips.getByRole("button", { name: /^mcp/ }).textContent(), /mcp · \d+ err/);   // in-window errors on the chip
  const off = panel(page, "league").getByText(/calls · \d+ errors in window sit in switched-off categories/);
  await off.waitFor();
  const stats = await page.locator("[data-stat]").allTextContents();
  const before = await off.textContent();
  await chips.getByRole("button", { name: "shell" }).click();
  assert.equal(await chips.getByRole("button", { name: "shell" }).getAttribute("aria-pressed"), "true");
  assert.notEqual(await off.textContent(), before);
  await chips.getByRole("button", { name: "builtin" }).click();
  assert.equal(await off.count(), 0);
  assert.deepEqual(await page.locator("[data-stat]").allTextContents(), stats);   // the cards never see the chips
  // a record chip: ink2 on well (ADR-0046 §5)
  const badge = panel(page, "league").locator("summary span", { hasText: /^mcp$/ }).first();
  const wellBg = await page.evaluate(() => { const i = document.createElement("i"); i.style.background = "var(--well)";
    document.body.append(i); const c = getComputedStyle(i).backgroundColor; i.remove(); return c; });
  assert.deepEqual(await badge.evaluate(el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).color]),
    [wellBg, await role(page, "ink2")]);
  await ctx.close();
});

test("the league row expands to its detail, error groups linking each session to /what#<sid>", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const row = panel(page, "league").locator("details[data-k='mcp|playwright']");
  await row.locator("> summary").click();
  const detail = await row.textContent();
  assert.match(detail, /\d+ active days in window · first used \d{4}-\d\d-\d\d · last used \d{4}-\d\d-\d\d \(all time\)/);
  assert.match(detail, /latency p50 .* · p95 .* · max .* · errors \d+/);
  assert.match(detail, /tools: .*×\d+/);
  assert.match(detail, /projects: .*×\d+/);
  const group = row.locator("details").first();
  assert.match(await group.locator("summary").textContent(), /^\d+ × Timeout 5000ms exceeded waiting for element$/);
  const sid = where.errs.find(e => e.c === "playwright" && e.d >= "2026-08-18").sid;   // in the default 14 days
  assert.equal(await group.locator(`a[href="/what#${sid}"]`).first().getAttribute("href"), `/what#${sid}`);
  await ctx.close();
});

test("the header chart: day columns are buttons; click, shift-click, Enter and a preset drive the day set", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const col = d => page.locator(`#chart rect[data-date="${d}"]`);
  const sel = async () => (await stored(page)).days.sort();
  assert.equal(await page.locator("#chart rect[data-date]").count(), 184);   // every calendar day, gaps included
  assert.equal(await col("2026-07-15").getAttribute("aria-label"), "2026-07-15, no data");   // the gap day
  assert.equal(await page.locator("#chart").getByText("now", { exact: true }).count(), 1);
  await col("2026-08-20").click();
  assert.deepEqual(await sel(), ["2026-08-20"]);
  assert.equal(await col("2026-08-20").getAttribute("aria-pressed"), "true");
  assert.equal(await col("2026-08-20").evaluate(el => getComputedStyle(el).fill), await role(page, "accent-tint"));
  await col("2026-08-22").click({ modifiers: ["Shift"] });
  assert.deepEqual(await sel(), ["2026-08-20", "2026-08-21", "2026-08-22"]);
  await col("2026-08-21").click();
  assert.deepEqual(await sel(), ["2026-08-20", "2026-08-22"]);
  await col("2026-08-25").focus();
  await page.keyboard.press("Enter");
  assert.deepEqual(await sel(), ["2026-08-20", "2026-08-22", "2026-08-25"]);
  await page.getByRole("group", { name: "window" }).getByRole("button", { name: "7", exact: true }).click();
  assert.deepEqual(await sel(), []);
  assert.equal(await col("2026-08-31").getAttribute("aria-pressed"), "true");
  assert.equal(await col("2026-08-24").getAttribute("aria-pressed"), "false");
  await ctx.close();
});

test("hide cache reads: on Where, reshapes the numeral and league tokens, kept with the filter", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const box = page.getByRole("checkbox", { name: "hide cache reads" });
  const numeral = () => page.locator("#numeral b").textContent();
  const msg = () => panel(page, "league").locator("details[data-k='cli|git'] summary > span").last().textContent();
  const [n0, m0] = [await numeral(), await msg()];
  await box.check();
  assert.equal((await stored(page)).hideCR, true);
  assert.notEqual(await numeral(), n0);
  assert.notEqual(await msg(), m0);
  await page.reload();
  await page.locator("[data-panel=league]").waitFor();
  assert.equal(await box.isChecked(), true);
  await box.uncheck();
  assert.equal(await numeral(), n0);
  await ctx.close();
});

test("the MCP top server and the user-scope sunk row open by default; reliability's two groups in order", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  const opened = await panel(page, "mcp").locator("details[open]").evaluateAll(ds => ds.map(d => d.dataset.k));
  assert.equal(opened.length, 1);
  assert.equal(await panel(page, "sunk").locator("details[data-k='_user']").getAttribute("open"), "");
  assert.match(await panel(page, "sunk").textContent(), /measured median \(\d+ sessions\)/);
  assert.deepEqual(await panel(page, "reliability").locator("h3").allTextContents(), ["API retries", "MCP connection health"]);
  assert.equal(await panel(page, "reliability").locator("table").count(), 2);
  assert.ok(await panel(page, "reliability").getByText("7%").first().isVisible());
  await ctx.close();
});

test("Where's page description sits beside the synced line, as the old page said it", async () => {
  const { ctx, page } = await open(`${full.url}/where`);
  await page.getByText("token usage per session from OTel, else the transcript's — days without data render as gaps;"
    + " pruned transcripts read unknown, never zero", { exact: true }).waitFor();
  assert.equal(await page.getByRole("link", { name: "Where" }).getAttribute("aria-current"), "page");
  await ctx.close();
});

test("R2: with motion on, only the header visual animates, by opacity; reduced motion stills it", async () => {
  const watch = () => {
    window.__anims = [];
    const seen = new Set(), t0 = performance.now();
    const tick = () => {
      for (const a of document.getAnimations()) if (!seen.has(a)) {
        seen.add(a);
        window.__anims.push({ inChart: !!a.effect.target.closest?.("#chart"), end: a.effect.getComputedTiming().endTime,
          props: [...new Set(a.effect.getKeyframes().flatMap(k => Object.keys(k)))]
            .filter(k => !["offset", "easing", "composite", "computedOffset"].includes(k)) });
      }
      if (performance.now() - t0 < 2000) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  const { ctx, page } = await open(`${full.url}/where`, { reduce: false, init: watch });
  await page.waitForTimeout(2100);
  const anims = await page.evaluate(() => window.__anims);
  assert.ok(anims.length > 0);
  for (const a of anims) {
    assert.ok(a.inChart && a.end <= 400, JSON.stringify(a));
    assert.ok(a.props.every(p => ["opacity", "translate", "scale", "rotate", "transform", "filter"].includes(p)), JSON.stringify(a));
  }
  await ctx.close();
  const still = await open(`${full.url}/where`);
  assert.equal(await still.page.evaluate(() => document.getAnimations().length), 0);
  await still.ctx.close();
});

test("the empty store renders Where with its empty states and no error", async () => {
  const empty = await serveFixture("empty");
  try {
    const { ctx, page, errors } = await open(`${empty.url}/where`);
    await page.getByText("no usage yet — run an analysis first").waitFor();
    assert.ok(await panel(page, "league").getByText("none in filter").isVisible());
    assert.equal(await page.getByRole("note", { name: "insight" }).count(), 0);   // B27: nothing to compare
    assert.deepEqual(errors, []);
    await ctx.close();
  } finally { empty.stop(); }
});

test("a failed /api/where names what failed", async () => {
  const { ctx, page } = await open(undefined, { route: page => page.route("**/api/where", r => r.fulfill({ status: 500 })) });
  await page.goto(`${full.url}/where`);
  await page.getByText("could not load Where's data").waitFor();
  await ctx.close();
});

test("a CLI program or MCP name shadowing an Object.prototype key renders as text", async () => {
  const route = page => page.route("**/api/where", r => {
    const w = structuredClone(where), d = shell.range[1];
    w.tools.push({ d, p: "atlas", ty: "cli", c: "constructor", n: 6, e: 0, nu: 0, durs: [] },
      { d, p: "atlas", ty: "cli", c: "toString", n: 1, e: 0, nu: 0, durs: [] },
      { d, p: "atlas", ty: "mcp", c: "__proto__", mt: "__proto__", n: 6, e: 0, nu: 0, durs: [] });
    return r.fulfill({ json: w });
  });
  const { ctx, page, errors } = await open(`${full.url}/where`, { route });
  assert.equal(await panel(page, "cli").getByRole("cell", { name: "constructor", exact: true }).count(), 1);
  assert.match(await panel(page, "cli").locator("[data-k=_lump]").textContent(), /toString ×1/);
  const srv = panel(page, "mcp").locator("details[data-k=__proto__]");
  assert.match(await srv.locator("summary").textContent(), /^__proto__ · 6 calls/);
  assert.equal(await srv.getByRole("cell", { name: "__proto__", exact: true, includeHidden: true }).count(), 1);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("an empty CLI table under a non-empty lump shows no 'none in filter' line above it", async () => {
  // every program under the 5-call threshold: the table is empty, the lump is not
  const route = page => page.route("**/api/where", r => {
    const w = structuredClone(where);
    w.tools = w.tools.filter(t => t.ty !== "cli");
    w.tools.push({ d: shell.range[1], p: "atlas", ty: "cli", c: "jq", n: 2, e: 0, nu: 0, durs: [] });
    return r.fulfill({ json: w });
  });
  const { ctx, page } = await open(`${full.url}/where`, { route });
  const cli = panel(page, "cli");
  assert.match(await cli.locator("[data-k=_lump] summary").textContent(), /^1 programs under 5 all-time calls · 2 calls in window/);
  assert.equal(await cli.getByText("none in filter").count(), 0);
  await ctx.close();
});

test("a hooks window before hook capture is a stated gap, not 'none in filter'", async () => {
  const route = page => page.route("**/api/where", r => r.fulfill({ json: { ...where, hooks: [], cov: { ...where.cov, hook: "2099-01-01" } } }));
  const { ctx, page } = await open(`${full.url}/where`, { route });
  const text = await panel(page, "hooks").locator("#hooks").textContent();
  assert.doesNotMatch(text, /none in filter/);
  assert.match(text, /hook capture from 2099-01-01 — this window predates it: a gap, not a zero/);
  await ctx.close();
});

// #176: the hook panel reads the same whatever grain /api/where ships hooks
// at. Pinned on the fixture store: every row's cells and every spark day's
// count, across windows. A missing baseline is written once, then compared.
test("#176: the hook panel's counts, sparks and percentiles are pinned", async () => {
  const file = new URL("baselines/hooks.json", import.meta.url);
  const seen = {};
  for (const [k, filter] of Object.entries(FILTERS)) {
    const { ctx, page } = await open(`${full.url}/where`, { filter });
    seen[k] = await panel(page, "hooks").locator("tbody tr").evaluateAll(trs => trs.map(tr => ({
      cells: [...tr.querySelectorAll("td")].filter(td => !td.querySelector("[data-spark]")).map(td => td.textContent.trim()),
      days: [...tr.querySelectorAll("title")].map(t => t.textContent) })));
    await ctx.close();
  }
  assert.ok(seen["90"].length, "the fixture has hook rows");
  let pinned;
  try { pinned = JSON.parse(readFileSync(file)); }
  catch { writeFileSync(file, JSON.stringify(seen, null, 1) + "\n"); assert.fail("baseline written; rerun"); }
  assert.deepEqual(seen, pinned);
});

// ---------- bottleneck flags, errors (ticket #180; bottleneck-flag-scenarios.md) ----------
// The flags store's plants (cli/test_helpers.py, FLAG_PLANTS) at 14 days:
// deploy-check 3/30 → 6/30, release-notes 0/25 → 3/25; the near-misses never.
const PLANTS = ["deploy-check", "release-notes", "nm-ratio", "nm-zero", "nm-floor", "nightly-sync"];
// and its latency plants (LATENCY_PLANTS) at 14 days: opus-5's api p50 doubled,
// docs/lookup 1.2 → 2.4 s, make 3.0 → 1.2 s; nm-samples has 29 prior samples,
// nm-unpaired 40 prior calls but 25 paired; bench and docs/search change at 90 days only
const LAT_PLANTS = ["mcp|docs", "cli|make", "cli|nm-samples", "cli|nm-unpaired", "cli|bench"];
const LATENCY_14 = ["slowerModels · opus-5 · 9.6s · was 3.8s", "slowerMCP servers · docs/lookup · 2.4s · was 1.2s",
  "fasterCLI tools · make · 1.2s · was 3.0s"];
// and its connection plants (CONN_PLANTS) at 14 days: vault 2 → 5 failed,
// ledger 0 → 3; nm-flaky 1 → 2 and nm-closes' 40 disconnects never
const CONN_14 = ["2.5× failuresReliability · vault · 5 · was 2", "new failuresReliability · ledger · 3 · was 0"];
// and its token plants (TOKEN_PLANTS) at 14 days: output 236.0k → 377.7k, cache
// read 18.0M → 32.4M, the numeral 19.7M → 34.4M; input +40% never
const TOKENS_14 = ["+74%Tokens per day · tokens · 34.4M · was 19.7M", "+60%Tokens per day · output · 377.7k · was 236.0k",
  "+80%Tokens per day · cache read · 32.4M · was 18.0M"];
// the connection-health table's rows: [server, its flag word or null]
const connFlags = page => panel(page, "reliability").locator("table").nth(1).locator("tbody tr")
  .evaluateAll(trs => trs.map(tr => [tr.cells[0].firstChild.textContent, tr.dataset.flag ?? null]));
// every table row of a panel: [name (server/tool under MCP), its flag word or null]
const tableFlags = (page, id) => panel(page, id).locator("tbody tr").evaluateAll(trs => trs.map(tr => {
  const srv = tr.closest("details")?.dataset.k;
  return [(srv ? srv + "/" : "") + tr.cells[0].firstChild.textContent, tr.dataset.flag ?? null];
}));
const row = (page, c) => panel(page, "league").locator(`details[data-k='skill|${c}']`);
const strip = page => page.getByRole("note", { name: "insight" });
const flagged = page => panel(page, "league").locator("details[data-flag]").evaluateAll(ds => ds.map(d => [d.dataset.k, d.dataset.flag]));

test("B12, B13, B14: error flags on their league rows in the caution form; near-misses plain; the strip in panel order", async () => {
  const { ctx, page, errors, requests } = await open(`${flags.url}/where`);
  assert.deepEqual(await flagged(page), [["skill|deploy-check", "2× errors"], ["skill|release-notes", "new errors"]]);
  const [caution, tint] = await Promise.all([role(page, "caution"), page.evaluate(() => {
    const i = document.createElement("i"); i.style.background = "var(--caution-tint)"; document.body.append(i);
    const c = getComputedStyle(i).backgroundColor; i.remove(); return c; })]);
  for (const [c, word, now, was] of [["deploy-check", "2× errors", "20%", "was 10%"], ["release-notes", "new errors", "12%", "was 0%"]]) {
    const summary = row(page, c).locator("> summary");
    const badge = summary.getByText(word, { exact: true });
    assert.deepEqual(await badge.evaluate(el => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]), [caution, tint]);
    assert.equal(await summary.locator("[data-was]").textContent(), was);
    assert.ok((await summary.textContent()).includes(now), c);
  }
  // near-misses: no flag, no prior figure, and every row one height, flagged or not (B25)
  for (const c of ["nm-ratio", "nm-zero", "nm-floor"]) {
    assert.equal(await row(page, c).getAttribute("data-flag"), null, c);
    assert.equal(await row(page, c).locator("[data-was]").count(), 0, c);
  }
  const heights = new Set(await panel(page, "league").locator("#league > details[data-k]:not([data-k=_tail]) > summary")
    .evaluateAll(ss => ss.map(s => s.getBoundingClientRect().height)));
  assert.equal(heights.size, 1, [...heights].join());
  // the strip: between the header and the league, one entry per flag in panel order, its figures the row's
  const order = await page.locator("main > *").evaluateAll(els => els.map(e => e.dataset.panel ?? e.getAttribute("aria-label")));
  assert.deepEqual(order.filter(x => ["header", "insight", "league"].includes(x)), ["header", "insight", "league"]);
  const entries = await strip(page).locator("> *").allTextContents();
  assert.deepEqual(entries, [...TOKENS_14, "2× errorsConsumer league · deploy-check · 20% · was 10%",
    "new errorsConsumer league · release-notes · 12% · was 0%", ...LATENCY_14, ...CONN_14]);
  assert.deepEqual(errors, []);
  assert.deepEqual(requests.filter(u => !LOOPBACK.has(new URL(u).hostname)), []);
  await ctx.close();
});

test("B12, B13, B25: latency flags on model, MCP tool and CLI rows in the caution form; near-misses plain; rows no taller", async () => {
  const { ctx, page } = await open(`${flags.url}/where`);
  const [caution, tint] = await Promise.all([role(page, "caution"), page.evaluate(() => {
    const i = document.createElement("i"); i.style.background = "var(--caution-tint)"; document.body.append(i);
    const c = getComputedStyle(i).backgroundColor; i.remove(); return c; })]);
  const on = id => tableFlags(page, id).then(rs => rs.filter(r => r[1]));
  assert.deepEqual(await on("models"), [["opus-5", "slower"]]);
  assert.deepEqual(await on("mcp"), [["docs/lookup", "slower"]]);
  assert.deepEqual(await on("cli"), [["make", "faster"]]);
  // the near-misses: 29 samples at 1.5×, and 40 prior calls with 25 paired at 2×
  const cli = Object.fromEntries(await tableFlags(page, "cli"));
  assert.equal(cli["nm-samples"], null);
  assert.equal(cli["nm-unpaired"], null);
  assert.equal(await panel(page, "cli").locator("[data-was]").count(), 1);
  for (const [id, word, now, was] of [["models", "slower", "9.6s", "was 3.8s"], ["mcp", "slower", "2.4s", "was 1.2s"],
    ["cli", "faster", "1.2s", "was 3.0s"]]) {
    const tr = panel(page, id).locator("tr[data-flag]");
    const badge = tr.getByText(word, { exact: true });
    assert.deepEqual(await badge.evaluate(el => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]), [caution, tint], id);
    assert.equal(await tr.locator("[data-was]").textContent(), was, id);
    // story 29: the prior p50 sits beside the current one, in its cell; the badge by the name
    assert.deepEqual(await tr.evaluate(t => {
      const w = t.querySelector("[data-was]"), cell = w.closest("td");
      return [t.cells[0].contains(w), cell.textContent.replace(w.textContent, "").trim()];
    }), [false, now], id);
    // B25: no taller than the same row unflagged (its badge and prior figure taken out)
    const [h, bare] = await tr.evaluate(t => {
      const h = t.getBoundingClientRect().height;
      t.cells[0].firstElementChild.remove(); t.querySelector("[data-was]").remove();
      return [h, t.getBoundingClientRect().height];
    });
    assert.equal(h, bare, id);
  }
  await ctx.close();
});

test("B12, B13, B25: MCP failure flags on their server rows in the caution form, was N beside the failed count; near-misses plain", async () => {
  const { ctx, page } = await open(`${flags.url}/where`);
  const [caution, tint] = await Promise.all([role(page, "caution"), page.evaluate(() => {
    const i = document.createElement("i"); i.style.background = "var(--caution-tint)"; document.body.append(i);
    const c = getComputedStyle(i).backgroundColor; i.remove(); return c; })]);
  const rows = Object.fromEntries(await connFlags(page));
  assert.deepEqual(Object.entries(rows).filter(r => r[1]), [["vault", "2.5× failures"], ["ledger", "new failures"]]);
  assert.equal(rows["nm-flaky"], null);
  assert.equal(rows["nm-closes"], null);   // 40 disconnects are not failures
  const table = panel(page, "reliability").locator("table").nth(1);
  assert.equal(await table.locator("[data-was]").count(), 2);
  for (const [srv, word, now, was] of [["vault", "2.5× failures", "5", "was 2"], ["ledger", "new failures", "3", "was 0"]]) {
    const tr = table.locator(`tr[data-flag="${word}"]`);
    assert.equal(await tr.locator("td").first().evaluate(td => td.firstChild.textContent), srv);
    const badge = tr.getByText(word, { exact: true });
    assert.deepEqual(await badge.evaluate(el => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]), [caution, tint], srv);
    assert.equal(await tr.locator("[data-was]").textContent(), was, srv);
    // story 29: the prior count sits beside the current failed count, in its cell; the badge by the name
    assert.deepEqual(await tr.evaluate(t => {
      const w = t.querySelector("[data-was]"), cell = w.closest("td");
      return [t.cells[0].contains(w), cell.textContent.replace(w.textContent, "").trim()];
    }), [false, now], srv);
    // B25: no taller than the same row unflagged
    const [h, bare] = await tr.evaluate(t => {
      const h = t.getBoundingClientRect().height;
      t.cells[0].firstElementChild.remove(); t.querySelector("[data-was]").remove();
      return [h, t.getBoundingClientRect().height];
    });
    assert.equal(h, bare, srv);
  }
  await ctx.close();
});

const tokenCards = page => page.locator("[data-numeral], [data-stat]").evaluateAll(cs => cs.map(c =>
  [c.dataset.stat ?? "tokens", c.dataset.flag ?? null, c.querySelector("[data-was]")?.textContent ?? null]));

test("B12, B13, B21, B25: token flags on the numeral and cards in the caution form; input plain; the toggle re-judges the numeral", async () => {
  const { ctx, page } = await open(`${flags.url}/where`);
  const caution = await role(page, "caution");
  const heights = p => p.locator("[data-numeral], [data-stat]").evaluateAll(cs => cs.map(c => c.getBoundingClientRect().height));
  const plain = await open(`${full.url}/where`), before = await heights(plain.page);   // nothing flags on the full store
  await plain.ctx.close();
  assert.deepEqual(await tokenCards(page), [["tokens", "+74%", "was 19.7M"], ["input", null, null], ["output", "+60%", "was 236.0k"],
    ["cache create", null, null], ["cache read", "+80%", "was 18.0M"], ["sessions", null, null], ["tool calls", null, null],
    ["errors", null, null], ["subagents", null, null]]);
  // the badge carries the card's own delta, in caution; the prior sits beside the current figure
  const out = page.locator("[data-stat=output]");
  assert.equal(await out.locator("[data-delta]").textContent(), "+60%");
  assert.equal(await out.getByText("+60%", { exact: true }).and(page.locator(":not([data-delta])")).evaluate(el => getComputedStyle(el).color), caution);
  assert.equal(await out.locator("[data-was]").evaluate(w => w.parentElement.textContent.replace(w.textContent, "").trim()), "377.7k");
  // B21: hiding cache reads re-judges the numeral (+14%); the four token cards stand
  await page.getByLabel("hide cache reads").check();
  assert.deepEqual((await tokenCards(page)).filter(c => c[1]).map(c => c[0]), ["output", "cache read"]);
  assert.deepEqual(await strip(page).locator("> *").allTextContents(), [...TOKENS_14.slice(1),
    "2× errorsConsumer league · deploy-check · 20% · was 10%", "new errorsConsumer league · release-notes · 12% · was 0%",
    ...LATENCY_14, ...CONN_14]);
  await page.getByLabel("hide cache reads").uncheck();
  // B25: flagged cards no taller than the full store's unflagged ones
  assert.deepEqual(await heights(page), before);
  await ctx.close();
});

test("B25: unflagged cards keep master's layout: a fixed 160 px figure column, no flag attribute or wrapper", async () => {
  // nothing flags on the full store; a long dim line (unpaired calls) must clip, not widen the column
  const route = page => page.route("**/api/where", async r => {
    const w = structuredClone(where);
    w.tools.push({ d: shell.range[1], p: "atlas", ty: "cli", c: "git", n: 1, e: 0, nu: 1e15, durs: [] });
    await r.fulfill({ json: w });
  });
  const { ctx, page } = await open(`${full.url}/where`, { route });
  assert.deepEqual(new Set(await page.locator("[data-stat] > :first-child").evaluateAll(cs => cs.map(c => c.getBoundingClientRect().width))), new Set([160]));
  assert.equal(await page.locator("[data-flag], [data-was]").count(), 0);
  // the delta sits in the head row beside its label, the numeral's figure directly in its card
  assert.deepEqual(new Set(await page.locator("[data-numeral] [data-delta], [data-stat] [data-delta]").evaluateAll(ds => ds.map(d => d.parentElement.childElementCount))), new Set([2]));
  assert.equal(await page.locator("[data-numeral] > b").count(), 1);
  await ctx.close();
});

test("B19: at 90 days model latency reads no baseline (before OTEL coverage) while tool latency is still judged", async () => {
  const { ctx, page } = await open(`${flags.url}/where`, { filter: FILTERS["90"] });
  assert.deepEqual((await tableFlags(page, "models")).filter(r => r[1]), []);
  assert.deepEqual((await tableFlags(page, "mcp")).filter(r => r[1]), [["docs/search", "slower"]]);
  assert.deepEqual((await tableFlags(page, "cli")).filter(r => r[1]), [["bench", "slower"]]);
  assert.deepEqual(await strip(page).locator("> *").allTextContents(), ["4× errorsConsumer league · nightly-sync · 20% · was 5%",
    "slowerMCP servers · docs/search · 2.4s · was 1.2s", "slowerCLI tools · bench · 2.4s · was 1.2s",
    "no baselinemodel latency, MCP failures — prior window starts before OTEL coverage",
    "no baselinetokens — prior window crosses a token-source change"]);
  assert.equal(await page.locator("[data-numeral][data-flag], [data-stat][data-flag]").count(), 0);
  assert.deepEqual((await connFlags(page)).filter(r => r[1]), []);
  await ctx.close();
});

test("B26: in the dark theme the flagged badge keeps the caution tokens' colours", async () => {
  const { ctx, page } = await open(`${flags.url}/where`, { theme: "dark" });
  const tint = await page.evaluate(() => {
    const i = document.createElement("i"); i.style.background = "var(--caution-tint)"; document.body.append(i);
    const c = getComputedStyle(i).backgroundColor; i.remove(); return c; });
  const badge = row(page, "deploy-check").locator("> summary").getByText("2× errors", { exact: true });
  assert.deepEqual(await badge.evaluate(el => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]),
    [await role(page, "caution"), tint]);
  await ctx.close();
});

test("B15: with nothing flagged, the full store at 14 days shows no flag, no prior figure and no strip", async () => {
  for (const theme of ["light", "dark"]) {
    const { ctx, page } = await open(`${full.url}/where`, { theme });
    assert.equal(await page.locator("[data-flag], [data-was]").count(), 0);
    assert.equal(await strip(page).count(), 0);
    await ctx.close();
  }
});

test("B16, B17, B18: a day set, all, and a prior before the first synced day each say no baseline and flag nothing", async () => {
  const signals = "errors, latency, tokens, MCP failures";
  const cases = [[FILTERS.days, "day set selected"], [{ preset: "all", active: [], days: [] }, "all selected"],
    [{ preset: null, tFrom: "2026-03-05", tTo: "2026-03-20", active: [], days: [] }, "prior window starts before the first synced day"]];
  for (const [filter, reason] of cases) {
    const { ctx, page } = await open(`${flags.url}/where`, { filter });
    assert.equal(await page.locator("[data-flag], [data-was]").count(), 0, reason);
    assert.deepEqual(await strip(page).locator("> *").allTextContents(), [`no baseline${signals} — ${reason}`]);
    if (!filter.preset && filter.tFrom) for (const d of Object.values(await readDeltas(page))) assert.equal(d, "—");
    await ctx.close();
  }
});

test("B19, B22: at 90 days the error contrast flags; a flagged consumer's error list is one click away", async () => {
  const { ctx, page } = await open(`${flags.url}/where`, { filter: FILTERS["90"] });
  assert.deepEqual(await flagged(page), [["skill|nightly-sync", "4× errors"]]);
  await ctx.close();
  const d14 = await open(`${flags.url}/where`);
  await row(d14.page, "deploy-check").locator("> summary").click();
  assert.equal(await row(d14.page, "deploy-check").locator("details > summary").first().textContent(),
    "6 × error: deploy-check target unreachable");
  await d14.ctx.close();
});

test("B20: a change of window, project chip or category re-judges the flags, with no request", async () => {
  const { ctx, page, requests } = await open(`${flags.url}/where`);
  const n = requests.length;
  const win = w => page.getByRole("group", { name: "window" }).getByRole("button", { name: w, exact: true }).click();
  await win("7");
  assert.deepEqual(await flagged(page), []);
  assert.equal(await strip(page).count(), 0);
  await win("14");
  assert.deepEqual(await flagged(page), [["skill|deploy-check", "2× errors"], ["skill|release-notes", "new errors"]]);
  await page.getByRole("group", { name: "projects" }).getByRole("button", { name: "beacon" }).click();
  assert.deepEqual(await flagged(page), [["skill|release-notes", "new errors"]]);   // deploy-check's rise is in atlas
  assert.equal(await strip(page).locator("> *").count(), 1);
  await panel(page, "league").getByRole("group", { name: "categories" }).getByRole("button", { name: /^skill/ }).click();
  assert.equal(await row(page, "release-notes").count(), 0);
  assert.equal(await strip(page).count(), 0);
  assert.equal(requests.length, n);
  await ctx.close();
});

test("B23: the flags store's league is the full store's plus its plants: display floors unchanged", async () => {
  const keys = async url => {
    const { ctx, page } = await open(url, { filter: FILTERS["90"] });
    const ks = await panel(page, "league").locator("#league > details[data-k]").evaluateAll(ds => ds.map(d => d.dataset.k));
    await ctx.close();
    return ks;
  };
  const [a, b] = await Promise.all([keys(`${full.url}/where`), keys(`${flags.url}/where`)]);
  assert.deepEqual(new Set(b), new Set([...a, ...PLANTS.map(c => `skill|${c}`), ...LAT_PLANTS]));
});
