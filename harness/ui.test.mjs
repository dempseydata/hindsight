// UI tests for the bundle's shell at /app/ (ticket #169; scenarios S2, S5–S10
// and the filter-state carry), driving the page on the fixture store.
//
//   npm run ui-test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { serveFixture } from "./floor.mjs";

const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);
let browser, full, empty, shell;
before(async () => {
  [browser, full, empty] = await Promise.all([chromium.launch(), serveFixture("full-breakage"), serveFixture("empty")]);
  shell = await (await fetch(`${full.url}/api/shell`)).json();
});
after(async () => { await browser?.close(); full?.stop(); empty?.stop(); });

// a fresh context; console errors, page errors and off-loopback requests recorded
async function open(url, { theme = "light", init } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme });
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  const errors = [], requests = [];
  page.on("console", m => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", e => errors.push(String(e)));
  page.on("request", r => requests.push(r.url()));
  if (url) await page.goto(url);
  return { ctx, page, errors, requests };
}
const filter = page => page.evaluate(() => JSON.parse(sessionStorage.getItem("filter")));
const preset = page => page.getByRole("group", { name: "window" });
const chip = (page, name) => page.getByRole("group", { name: "projects" }).getByRole("button", { name, exact: true });

test("S2, S10: the shell renders in both themes, alike, with no error and nothing off loopback", async () => {
  const boxes = {};
  for (const theme of ["light", "dark"]) {
    const { ctx, page, errors, requests } = await open(`${full.url}/app/`, { theme });
    const bar = page.getByRole("banner");
    const els = {
      brand: bar.getByText("hindsight", { exact: true }),
      ...Object.fromEntries(["What", "Where", "How"].map(v =>
        [v, bar.getByRole("navigation", { name: "views" }).getByRole("link", { name: v })])),
      ...Object.fromEntries(["7", "14", "28", "90", "all", "clear"].map(w =>
        [w, preset(page).getByRole("button", { name: w, exact: true })])),
      finder: bar.getByRole("button", { name: /find a project/ }),
      theme: bar.getByRole("button", { name: /^theme/ }),
      synced: page.getByText(`synced through ${shell.synced} · ${shell.sessions} sessions`),
      banner: page.getByText(shell.breakage[0].text),
      ...Object.fromEntries(shell.chips.filter(p => !shell.hidden.includes(p)).map(p => [p, chip(page, p)])),
    };
    await page.evaluate(() => document.fonts.ready);   // measure after the webfonts swap in
    boxes[theme] = {};
    for (const [k, el] of Object.entries(els)) boxes[theme][k] = await el.boundingBox();
    assert.ok(Object.values(boxes[theme]).every(Boolean), JSON.stringify(boxes[theme]));
    for (const [v, href] of [["What", "/what"], ["Where", "/where"]])
      assert.equal(await els[v].getAttribute("href"), href);
    assert.deepEqual(errors, []);
    assert.deepEqual(requests.filter(u => !LOOPBACK.has(new URL(u).hostname)), []);
    const fonts = requests.filter(u => u.endsWith(".woff2"));
    assert.ok(fonts.some(u => u.includes("schibsted")) && fonts.some(u => u.includes("jetbrains")), fonts.join());
    assert.ok(fonts.every(u => u.startsWith(`${full.url}/app/assets/`)));
    await ctx.close();
  }
  assert.deepEqual(boxes.dark, boxes.light);
});

test("S5, S6: an empty store reads never, with no reveal toggle and no error", async () => {
  const { ctx, page, errors } = await open(`${empty.url}/app/`);
  await page.getByText("synced through never").waitFor();
  assert.equal(await page.getByRole("button", { name: /show hidden/ }).count(), 0);
  assert.deepEqual(errors, []);
  await ctx.close();
});

test("S6: a hidden project is marked, behind a reveal toggle with its count", async () => {
  const { ctx, page } = await open(`${full.url}/app/`);
  const reveal = page.getByRole("button", { name: "show hidden (1)" });
  assert.equal(await reveal.getAttribute("aria-pressed"), "false");
  assert.equal(await chip(page, "ember").count(), 0);
  // ADR-0009: the tail note keeps saying the chipless projects still count
  await page.getByText(`${shell.tail} projects have no chip (scratch dirs, probes, low volume) — their data is still counted`).waitFor();
  await reveal.click();
  assert.equal(await reveal.getAttribute("aria-pressed"), "true");
  assert.equal(await page.getByRole("group", { name: "projects" })
    .getByRole("button", { name: "ember, hidden" }).count(), 1);
  await ctx.close();
});

test("S7: the theme pin keeps its three states across a reload", async () => {
  const { ctx, page } = await open(`${full.url}/app/`);
  const pin = page.getByRole("button", { name: /^theme/ });
  const bg = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  assert.equal(await pin.textContent(), "theme: system");
  await pin.click();   // system → light → dark, as the old toggle cycles
  await pin.click();
  await page.reload();
  assert.equal(await pin.textContent(), "theme: dark");
  const dark = await bg();
  await pin.click();
  await page.reload();
  assert.equal(await pin.textContent(), "theme: system");
  const light = await bg();
  assert.notEqual(light, dark);
  await pin.click();
  await page.reload();
  assert.equal(await pin.textContent(), "theme: light");
  assert.equal(await bg(), light);
  await pin.click();
  await pin.click();   // back to system, then follow a dark system preference
  await page.emulateMedia({ colorScheme: "dark" });
  await page.reload();
  assert.equal(await pin.textContent(), "theme: system");
  assert.equal(await bg(), dark);
  await ctx.close();
});

test("S9: the window preset and clear store what the old view stored", async () => {
  // the old views' values for each control, anchored to the last synced day
  // (captured from the old Where before it cut over, #171)
  const last = shell.range[1], back = n => new Date(Date.parse(last) - n * 864e5).toISOString().slice(0, 10);
  const want = {
    "7": { preset: "7", tFrom: back(6), tTo: last }, "90": { preset: "90", tFrom: back(89), tTo: last },
    all: { preset: "all", tFrom: null, tTo: null }, clear: { preset: "all", tFrom: null, tTo: null },
  };
  const app = await open(`${full.url}/app/`);
  for (const w of ["7", "90", "all", "clear"]) {
    await preset(app.page).getByRole("button", { name: w, exact: true }).click();
    assert.deepEqual(await filter(app.page), { active: [], days: [], hideCR: false, reveal: false, ...want[w] }, w);
    if (w !== "clear")
      assert.equal(await preset(app.page).getByRole("button", { name: w, exact: true }).getAttribute("aria-pressed"), "true");
  }
  await app.ctx.close();
});

test("filter state set in an old view is active in the shell at its first render", async () => {
  const first = () => {   // the chips' pressed state the moment they first appear
    new MutationObserver((_, obs) => {
      const g = document.querySelector('[aria-label="projects"]');
      if (!g) return;
      window.__first = { chips: [...g.querySelectorAll("button[aria-pressed=true]")].map(b => b.textContent),
        preset: document.querySelector('[aria-label="window"] [aria-pressed=true]')?.textContent };
      obs.disconnect();
    }).observe(document, { childList: true, subtree: true });
  };
  // How writes its ?p= as the active chip and keeps the rest (the old How did the same)
  const { ctx, page } = await open(undefined, { init: first });
  await page.goto(`${full.url}/app/`);
  await preset(page).getByRole("button", { name: "28", exact: true }).click();
  await page.goto(`${full.url}/how?p=atlas`);
  await page.goto(`${full.url}/app/`);
  await page.waitForFunction(() => window.__first);
  assert.deepEqual(await page.evaluate(() => window.__first), { chips: ["atlas"], preset: "28" });
  await ctx.close();
});

test("filter state set in the shell is active in another view, and How carries the chip", async () => {
  const { ctx, page } = await open(`${full.url}/app/`);
  await chip(page, "beacon").click();
  await preset(page).getByRole("button", { name: "7", exact: true }).click();
  assert.equal(await page.getByRole("link", { name: "How" }).getAttribute("href"), "/how?p=beacon");
  await page.goto(`${full.url}/where`);
  assert.equal(await chip(page, "beacon").getAttribute("aria-pressed"), "true");
  assert.equal(await preset(page).getByRole("button", { name: "7", exact: true }).getAttribute("aria-pressed"), "true");
  await ctx.close();
});

test("S8: the ⌘K finder selects a project, shows an empty state, and closes on Esc", async () => {
  const { ctx, page } = await open(`${full.url}/app/`);
  await page.getByRole("button", { name: "14", exact: true }).focus();
  await page.keyboard.press("Meta+k");
  const dialog = page.getByRole("dialog", { name: "find a project" });
  const input = dialog.getByRole("combobox");
  assert.ok(await input.evaluate(el => el === document.activeElement));
  await input.fill("bea");
  await input.press("Enter");
  assert.equal(await dialog.isVisible(), false);
  assert.deepEqual((await filter(page)).active, ["beacon"]);
  await page.keyboard.press("Control+k");
  await input.fill("zzz");
  await dialog.getByText("no project matches").waitFor();
  await input.press("Enter");
  assert.deepEqual((await filter(page)).active, ["beacon"]);
  await input.press("Escape");
  assert.equal(await dialog.isVisible(), false);
  assert.equal(await page.evaluate(() => document.activeElement.textContent), "14");
  await ctx.close();
});

test("a failed /api/shell shows an error in place of a blank page", async () => {
  const { ctx, page } = await open();
  await page.route("**/api/shell", r => r.fulfill({ status: 500 }));
  await page.goto(`${full.url}/app/`);
  await page.getByText("could not load the shell").waitFor();
  await ctx.close();
});

test("#175: while a view's data loads, the header and filters show with a loading line", async () => {
  const { ctx, page } = await open();
  let release;
  const held = new Promise(r => { release = r; });
  await page.route("**/api/where", async r => { await held; await r.continue(); });
  await page.goto(`${full.url}/where`);
  const bar = page.getByRole("banner");
  await bar.getByRole("link", { name: "Where" }).waitFor();
  await preset(page).waitFor();                                   // the shell's JSON is in
  await page.getByRole("group", { name: "projects" }).waitFor();
  await page.getByRole("status").getByText("loading where's data…").waitFor();
  assert.equal(await page.locator("main").getAttribute("data-load"), "1");
  assert.equal(await page.locator("#chart").count(), 0);         // no view yet
  release();
  await page.locator('main[data-load="2"]').waitFor();
  assert.equal(await page.getByRole("status").count(), 0);
  await ctx.close();
});

test("#175: a failed view load keeps the header and says what failed", async () => {
  const { ctx, page } = await open();
  await page.route("**/api/where", r => r.fulfill({ status: 500 }));
  await page.goto(`${full.url}/where`);
  await page.getByRole("alert").getByText("could not load Where's data").waitFor();
  await page.getByRole("banner").getByRole("link", { name: "Where" }).waitFor();
  assert.equal(await page.getByRole("status").count(), 0);
  await ctx.close();
});

test("S8: arrowing through many projects keeps the selected one in view", async () => {
  const { ctx, page } = await open();
  await page.route("**/api/shell", r => r.fulfill({
    json: { ...shell, chips: Array.from({ length: 40 }, (_, i) => `p${i}`), hidden: [] } }));
  await page.goto(`${full.url}/app/`);
  await page.getByRole("button", { name: /find a project/ }).click();
  const input = page.getByRole("dialog", { name: "find a project" }).getByRole("combobox");
  for (let i = 0; i < 31; i++) await input.press("ArrowDown");
  const sel = page.getByRole("option", { selected: true });
  assert.equal(await sel.textContent(), "p31");
  assert.ok(await sel.evaluate(el => {
    const a = el.getBoundingClientRect(), b = el.parentElement.getBoundingClientRect();
    return a.top >= b.top && a.bottom <= b.bottom;
  }));
  await ctx.close();
});
