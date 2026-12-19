import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

function render(dir) {
  const paper = join(dir, "article.md");
  const map = join(dir, "review.json");
  const page = join(dir, "article.html");
  writeFileSync(paper, String.raw`## A section with a long name for narrow screens

$$q=\frac{x}{y}$$

The ratio may explain the trend.

| Quantity | Value |
|---|---|
| Ratio | $x/y$ |
`);
  const run = (cmd, ...extra) => spawnSync("python3", [
    "athetize/scripts/pl.py", cmd, paper, "--review", map, ...extra,
  ], { encoding: "utf8" });
  const inventory = run("inventory");
  assert.equal(inventory.status, 0, inventory.stderr);
  const data = JSON.parse(readFileSync(map, "utf8"));
  assert.deepEqual(data.claims.map(c => c.kind), ["equation", "sentence", "row"]);
  for (const claim of data.claims) {
    const context = claim.kind === "sentence";
    claim.reviews = [{
      type: "code", scope: "static", sources: [], reviewer: "Example", date: "2026-12-19",
      verdict: context ? "interpretation" : "unverifiable",
      reason: context ? "The author proposes a possible cause." : "The calculation is missing.",
      conditions: "Only the paper was supplied.", limitations: "No observations were supplied.",
    }];
  }
  writeFileSync(map, JSON.stringify(data));
  const result = run("review", "--report", join(dir, "audit.json"), "--html", page);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Review unresolved items/);
  assert.equal(JSON.parse(result.stdout).unresolved, 2);
  return pathToFileURL(page).href;
}

async function positions(page) {
  return page.locator("header button, header select").evaluateAll(controls =>
    controls.map(control => {
      const { x, y, width } = control.getBoundingClientRect();
      return [control.id, x, y, width];
    }));
}

for (const width of [375, 1100]) {
  test(`offline evidence reader at ${width}px`, async t => {
    const dir = mkdtempSync(join(tmpdir(), "reader-"));
    t.after(() => rmSync(dir, { recursive: true }));
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const page = await browser.newPage({ viewport: { width, height: 740 } });
    page.setDefaultTimeout(4000);
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route(/^https?:/, route => {
      errors.push(route.request().url());
      return route.abort();
    });
    await page.goto(render(dir));
    assert.equal(await page.locator(".brand").innerText(), "Athetize Fact Checker");
    assert.equal(await page.locator(".brand svg path").count(), 3);
    const color = await page.locator(".brand").evaluate(el => getComputedStyle(el).color);
    assert.equal(color, "rgb(74, 116, 144)");
    const before = await positions(page);
    assert.equal(before.length, 4);
    assert.ok(before.every(([, x, , w]) => w > 0 && x + w <= width));
    assert.equal(await page.locator(".marker").count(), 0);
    await page.locator("#code").click();
    await page.locator("#changes").click();
    assert.deepEqual(await positions(page), before);
    assert.equal(await page.locator('.marker[data-tone="unverified"]').count(), 2);
    assert.equal(await page.locator('.marker[data-tone="context"]').count(), 1);
    assert.equal(await page.locator('.marker[data-tone="ok"], .marker[data-tone="bad"]').count(), 0);
    const dialog = page.locator("dialog");
    await page.locator(".marker").first().click();
    assert.equal(await dialog.locator(".statement math mfrac").count(), 1);
    assert.doesNotMatch(await dialog.innerText(), /\\frac/);
    assert.match(await dialog.innerText(), /Unverified.*The calculation is missing/s);
    await dialog.locator("h4").click();
    assert.ok(await dialog.isVisible());
    await page.mouse.click(3, 3);
    assert.ok(!(await dialog.isVisible()));
    await page.locator(".marker").nth(1).click();
    assert.match(await dialog.innerText(), /Context only.*The author proposes/s);
    await page.keyboard.press("Escape");
    assert.ok(!(await dialog.isVisible()));
    await page.locator(".marker").last().click();
    assert.equal(await dialog.locator("tr math").count(), 1);
    assert.equal(await dialog.locator(".marker").count(), 0);
    await dialog.locator("button").click();
    await page.locator("#filter").selectOption("open");
    assert.equal(await page.locator(".marker").count(), 2);
    await page.locator("#code").click();
    assert.ok(await page.locator("#next").isDisabled());
    assert.deepEqual(await positions(page), before);
    assert.deepEqual(errors, []);
  });
}
