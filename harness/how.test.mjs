// UI tests for the restyled How at /how (ticket #172; scenarios H1, H2, H5–H7
// and the shell's How mode, ADR-0047 §6), driving the bundle on the fixture
// stores. They carry the assertions the old How's HTML tests made
// (test_serve.py and test_fixture_store.py before #172), as the page shows them.
//
//   npm run ui-test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { serveFixture } from "./floor.mjs";

const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);
let browser, full, empty, atlas;
before(async () => {
  [browser, full, empty] = await Promise.all([chromium.launch(), serveFixture("full"), serveFixture("empty")]);
  atlas = await (await fetch(`${full.url}/api/how?p=atlas`)).json();
});
after(async () => { await browser?.close(); full?.stop(); empty?.stop(); });

async function open(url, { theme = "light", init, route } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme, reducedMotion: "reduce" });
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  if (route) await route(page);
  const errors = [], requests = [];
  page.on("console", m => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", e => errors.push(String(e)));
  page.on("request", r => requests.push(r.url()));
  if (url) { await page.goto(url); await page.locator('main[data-load="2"], main[data-load="error"]').waitFor(); }
  return { ctx, page, errors, requests };
}
const stored = page => page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")));
const status = page => page.locator("[data-panel=status]");

test("H1, ADR-0047 §6: How in the bundle under the How shell: brand, tabs and theme pin, no preset, no numeral", async () => {
  for (const theme of ["light", "dark"]) {
    const { ctx, page, errors, requests } = await open(`${full.url}/how?p=atlas`, { theme });
    const bar = page.getByRole("banner");
    await bar.getByText("hindsight", { exact: true }).waitFor();
    assert.equal(await bar.getByRole("link", { name: "How" }).getAttribute("aria-current"), "page");
    assert.equal(await bar.getByRole("button", { name: /^theme/ }).count(), 1);
    assert.equal(await page.getByRole("group", { name: "window" }).count(), 0);     // no window preset
    assert.equal(await page.getByRole("group", { name: "projects" }).count(), 0);   // no filter strip
    assert.equal(await page.locator("[data-numeral]").count(), 0);                  // no display numeral
    await page.getByText("synced through 2026-08-31", { exact: true }).waitFor();   // no session count on How
    await page.getByText("the process actually followed, per project: a status over phase runs beside the stated process — no order rules, no verdicts (ADR-0010)").waitFor();
    // the selector: declaring projects, the current one marked, each a link that switches
    const sel = page.getByRole("navigation", { name: "projects" }).getByRole("link");
    assert.deepEqual(await sel.allTextContents(), atlas.projects);
    assert.equal(await sel.filter({ hasText: "atlas" }).getAttribute("aria-current"), "page");
    assert.equal(await sel.filter({ hasText: "beacon" }).getAttribute("href"), "/how?p=beacon");
    await page.getByText("the choice switches the view — workspace folders that declare a process").waitFor();
    // Status: the three current-state groups in order, the superseded line, stale, the mechanical line
    assert.deepEqual(await status(page).locator("[data-group]").evaluateAll(els => els.map(e => e.dataset.group)),
      ["Standing", "Superseded", "Now"]);
    await status(page).getByText("Batch export (Jun 1) → streamed export (Jul 2)").waitFor();
    await status(page).getByText(/^stale — the ledger or the ADRs have moved since/).waitFor();
    const runs = atlas.runs, now = runs.at(-1);
    assert.match(await status(page).textContent(),
      new RegExp(`${now.stage} since ${now.start} · ${runs.length} runs · ${atlas.tally.sessions} sessions`));
    // the runs, newest first, the current one badged
    const cards = page.locator("[data-run]");
    assert.equal(await cards.count(), runs.length);
    assert.match(await cards.first().textContent(), new RegExp(`^${now.stage}now`));
    assert.equal(await page.getByText("now", { exact: true }).count(), 1);
    // the aside: source line, the seven stages, off-script collapsed with its exclusion note
    await page.getByText(/^process: house master /).waitFor();
    assert.equal(await page.locator("[data-stage]").count(), 7);
    const off = page.getByRole("region", { name: "Off-script" });
    await off.getByText(/session-boundary events excluded: \/clear ×\d+/).waitFor();
    assert.equal(await off.locator("details[open]").count(), 0);   // the list and every row (#194)
    await page.getByText(`${atlas.tally.sessions} sessions · ${atlas.tally.trail} trail events · ${atlas.tally.days} active days`).first().waitFor();
    assert.deepEqual(errors, []);
    assert.deepEqual(requests.filter(u => !LOOPBACK.has(new URL(u).hostname)), []);
    await ctx.close();
  }
});

test("H2: an unknown project, an invalid declaration, an invalid narrative and no runs read as before", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=nope`);
  await page.getByText("nope declares no process — showing the busiest declaring project").waitFor();
  assert.equal(await page.getByRole("navigation", { name: "projects" }).getByRole("link", { name: "atlas" }).getAttribute("aria-current"), "page");
  await page.goto(`${full.url}/how?p=fjord`);
  const warn = page.locator("[data-warn]");
  await warn.getByText("Declaration invalid — ignored whole.").waitFor();
  await warn.getByText("line 4: unknown key `tools` (allowed: commands, skills, paths)").waitFor();
  assert.equal(await warn.evaluate(el => getComputedStyle(el).borderStyle), "dashed");
  assert.equal(await status(page).count(), 0);
  await page.getByText("Trail by session · newest first · unbucketed").waitFor();
  await page.goto(`${full.url}/how?p=beacon`);
  assert.equal(await status(page).locator('[data-group="Now"]').textContent(), "Nownothing");   // invalid narrative
  await page.goto(`${full.url}/how?p=gamma`);
  await status(page).getByText("No status narrative yet — it is written by the analysis run once this project has phase runs.").waitFor();
  assert.equal(await status(page).evaluate(el => getComputedStyle(el).borderTopStyle), "dashed");
  assert.equal(await page.locator("[data-run]").count(), 0);
  await ctx.close();
  const e = await open(`${empty.url}/how`);
  await e.page.getByText(/^No project declares a process/).waitFor();
  assert.deepEqual(e.errors, []);
  await e.ctx.close();
});

test("H1: the former name in the page body; model text renders as text", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=atlas`, { route: p => p.route("**/api/how?*", async r => {
    const j = await (await r.fetch()).json();
    j.former = ["old-atlas"];
    j.narrative.groups[2][1] = ["oops <!--<script>"];
    await r.fulfill({ json: j });
  }) });
  await page.getByText("formerly old-atlas", { exact: true }).waitFor();
  await status(page).getByText("oops <!--<script>", { exact: true }).waitFor();
  await ctx.close();
});

// every computed colour on the page that equals a stage hue, by property
const stageUses = page => page.evaluate(() => {
  const probe = r => { const i = document.createElement("i"); i.style.color = `var(--${r})`; document.body.append(i);
    const c = getComputedStyle(i).color; i.remove(); return c; };
  // stage-off is ink3's value (ADR-0046 §5), so its text uses are ink3's: left out
  const hues = Object.fromEntries(["stage-1", "stage-2", "stage-3", "stage-4", "stage-5", "stage-review", "stage-release"]
    .map(r => [probe(r), r]));
  const out = [];
  for (const el of document.querySelectorAll("body *")) {
    const cs = getComputedStyle(el);
    for (const prop of ["color", "background-color", "fill", "stroke", "border-top-color", "border-right-color",
      "border-bottom-color", "border-left-color", "outline-color"]) {
      const hue = hues[cs.getPropertyValue(prop)];
      if (hue && !(prop.startsWith("border") && cs.getPropertyValue(prop.replace("color", "width")) === "0px"))
        out.push({ hue, prop, mark: el.dataset.run !== undefined ? "run" : el.dataset.stage ? "stage" : el.dataset.panel ?? el.tagName,
          text: el.textContent.slice(0, 20) });
    }
  }
  return out;
});

test("H5: stage hues are marks only, rules on stage panels and run cards; Release's amber never reads as caution", async () => {
  for (const theme of ["light", "dark"]) {
    for (const p of ["atlas", "delta", "cobalt"]) {
      const { ctx, page } = await open(`${full.url}/how?p=${p}`, { theme });
      const uses = await stageUses(page);
      assert.ok(uses.length, p);
      assert.deepEqual(uses.filter(u => u.prop !== "border-left-color" || !["run", "stage", "status"].includes(u.mark)), [], `${p} ${theme}`);
      await ctx.close();
    }
  }
  const { ctx, page } = await open(`${full.url}/how?p=atlas`);
  const release = page.locator('[data-stage="Release"]');
  const cs = await release.evaluate(el => { const s = getComputedStyle(el); return [s.borderLeftStyle, s.borderLeftWidth, s.borderTopColor]; });
  assert.deepEqual(cs.slice(0, 2), ["solid", "3px"]);
  assert.match(await release.textContent(), /^Release/);   // the mark sits beside its word
  // no caution form on it: no caution badge, no dashed border, no caution text
  assert.equal(await release.locator(".text-caution, .bg-caution-tint, .border-dashed").count(), 0);
  // the hue the server named: Review gold, Release amber, by name
  const want = { Review: "stage-review", Release: "stage-release", Learn: "stage-5" };
  for (const [name, hue] of Object.entries(want))
    assert.equal(atlas.stages.find(s => s.name === name).hue, hue);
  await ctx.close();
});

test("H6: hatching marks the stage with nothing observed and the superseded item, nothing else", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=delta`);
  const hatched = page.locator("[data-hatch]");
  assert.equal(await hatched.count(), 1);
  assert.equal(await page.locator('[data-stage="Code review"] [data-hatch]').count(), 1);
  assert.equal(await hatched.evaluate(el => getComputedStyle(el).backgroundImage.startsWith("repeating-linear-gradient")), true);
  await page.goto(`${full.url}/how?p=atlas`);
  await status(page).waitFor();
  assert.equal(await page.locator("[data-hatch]").count(), 1);   // every stage observed; one superseded item
  assert.equal(await status(page).locator('[data-group="Superseded"] li [data-hatch]').count(), 1);
  assert.equal(await status(page).locator('[data-group="Standing"] [data-hatch]').count(), 0);
  await ctx.close();
});

test("H7: the How link is relative and carries the chip; ?p= writes the active chip back", async () => {
  const { ctx, page } = await open(`${full.url}/what`);
  await page.getByRole("group", { name: "projects" }).getByRole("button", { name: "cobalt", exact: true }).click();
  assert.equal(await page.getByRole("banner").getByRole("link", { name: "How" }).getAttribute("href"), "/how?p=cobalt");
  await page.getByRole("banner").getByRole("link", { name: "How" }).click();
  await status(page).waitFor();
  assert.equal(await page.getByRole("navigation", { name: "projects" }).getByRole("link", { name: "cobalt" }).getAttribute("aria-current"), "page");
  await page.goto(`${full.url}/how?p=delta`);
  await status(page).waitFor();
  assert.deepEqual((await stored(page)).active, ["delta"]);
  await page.goto(`${full.url}/what`);
  const chip = page.getByRole("group", { name: "projects" }).getByRole("button", { name: "delta", exact: true });
  assert.equal(await chip.getAttribute("aria-pressed"), "true");
  await ctx.close();
});

// #194: each off-script row opens to the sessions the item appeared in
const offRow = (page, text) => page.getByRole("region", { name: "Off-script" })
  .locator("li > details").filter({ has: page.locator("summary", { hasText: text }) });
const showList = page => page.getByRole("region", { name: "Off-script" }).getByText("show list", { exact: true }).click();
const sessionsOf = row => row.locator("[data-session]").evaluateAll(els => els.map(e => [...e.children].map(c => c.textContent)));

test("#194: an off-script row opens by mouse and keyboard to its sessions, newest first, with no request", async () => {
  for (const theme of ["light", "dark"]) {
    const { ctx, page, errors, requests } = await open(`${full.url}/how?p=atlas`, { theme });
    await showList(page);
    const rows = page.getByRole("region", { name: "Off-script" }).locator("li > details");
    assert.deepEqual(await rows.locator("summary").allTextContents(),   // a closed row reads as before
      atlas.off_script.map(o => `${o.kind} ${o.name} ×${o.count}`));
    assert.equal(await rows.locator("[data-session]:visible").count(), 0);
    const before = requests.length;
    const tidy = offRow(page, "/tidy"), notes = offRow(page, "notes/scratch.md");
    await tidy.locator("summary").click();
    await notes.locator("summary").focus();
    await page.keyboard.press("Enter");
    assert.equal(await rows.locator("[data-session]:visible").count(), 10);   // both stay open: 9 and 1
    assert.deepEqual((await sessionsOf(tidy)).slice(0, 3), [
      ["2026-06-30", "Fixture work item 243 on atlas", "tidy"],
      ["2026-06-19", "untitled", "tidy → tdd"],
      ["2026-06-19", "Fixture work item 222 on atlas", "tidy → grilling"]]);
    assert.equal(await tidy.getByRole("link", { name: "untitled" }).getAttribute("href"), "/what#fx0221");
    assert.deepEqual(await sessionsOf(notes),
      [["2026-08-19", "Fixture work item 341 on atlas", "no skills or commands"]]);
    await page.keyboard.press("Enter");
    assert.equal(await notes.getAttribute("open"), null);
    await tidy.locator("summary").click();
    assert.equal(await tidy.getAttribute("open"), null);
    assert.equal(requests.length, before);
    assert.deepEqual(errors, []);
    await ctx.close();
  }
});

test("#194: a session's title opens its What entry and leaves the filter alone", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=atlas`);
  const filter = await stored(page);
  await showList(page);
  const row = offRow(page, "notes/scratch.md");
  await row.locator("summary").click();
  await row.getByRole("link", { name: "Fixture work item 341 on atlas" }).click();
  await page.waitForURL(/\/what#fx0341$/);
  await page.locator('#ledger details[data-id="fx0341"][open]').first().waitFor();
  assert.deepEqual(await stored(page), filter);
  await ctx.close();
});

test("#194: markup in a title is text, and long steps wrap without a sideways scroll", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=atlas`, { route: p => p.route("**/api/how?*", async r => {
    const j = await (await r.fetch()).json();
    const s = j.off_script.find(o => o.name === "/tidy").sessions[0];
    s.title = "<img src=x onerror=alert(1)> & <b>bold</b>";
    s.steps = Array.from({ length: 46 }, (_, i) => `some-plugin:quite-a-long-skill-name-${i}`).concat("x".repeat(200));
    await r.fulfill({ json: j });
  }) });
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 });
    if (width === 1440) { await showList(page); await offRow(page, "/tidy").locator("summary").click(); }
    const row = offRow(page, "/tidy");
    await row.getByRole("link", { name: "<img src=x onerror=alert(1)> & <b>bold</b>", exact: true }).waitFor();
    assert.equal(await row.locator("img, b").count(), 0);
    const sess = row.locator("[data-session]").first();
    assert.ok(await sess.evaluate(el => el.scrollWidth <= el.clientWidth), `the steps overflow at ${width}`);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `the page scrolls sideways at ${width}`);
  }
  await ctx.close();
});

test("ADR-0047 §6: the finder on How lists the declaring projects and navigates to ?p=", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=atlas`);
  await page.keyboard.press("Meta+k");
  const dialog = page.getByRole("dialog", { name: "find a project" });
  assert.deepEqual(await dialog.getByRole("option").allTextContents(), atlas.projects);   // gamma too: it declares
  await dialog.getByRole("combobox").fill("gam");
  await dialog.getByRole("combobox").press("Enter");
  await page.waitForURL(/\/how\?p=gamma$/);
  await status(page).waitFor();
  assert.equal(await page.getByRole("navigation", { name: "projects" }).getByRole("link", { name: "gamma" }).getAttribute("aria-current"), "page");
  await ctx.close();
});

test("/how?p= opens How, and a failed /api/how says so", async () => {
  const { ctx, page } = await open(`${full.url}/how?p=beacon`);
  await status(page).waitFor();
  await ctx.close();
  const f = await open(undefined, { route: p => p.route("**/api/how?*", r => r.fulfill({ status: 500 })) });
  await f.page.goto(`${full.url}/how`);
  await f.page.getByText("could not load How's data").waitFor();
  await f.ctx.close();
});
