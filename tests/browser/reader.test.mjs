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
  data.claims[0].reviews.push({
    ...data.claims[0].reviews[0], type: "math", symbols: { x: "numerator" },
  });
  data.claims[2].reviews[0].type = "math";
  writeFileSync(map, JSON.stringify(data));
  const result = run("review", "--report", join(dir, "audit.json"), "--html", page);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Review unresolved items/);
  assert.equal(JSON.parse(result.stdout).unresolved, 2);
  return pathToFileURL(page).href;
}

async function positions(page) {
  return page.locator("#evidence button, #evidence select").evaluateAll(controls =>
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
    assert.equal(before.length, 3);
    assert.equal(await page.locator("#changes, #citations, #math").count(), 0);
    assert.ok(before.every(([, x, , w]) => w > 0 && x + w <= width));
    assert.equal(await page.locator(".marker").count(), 0);
    await page.locator("#code").click();
    assert.equal(await page.locator("#code").getAttribute("aria-pressed"), "true");
    assert.deepEqual(await positions(page), before);
    assert.equal(await page.locator('.marker[data-tone="unverified"]').count(), 2);
    assert.equal(await page.locator('.marker[data-tone="context"]').count(), 1);
    assert.equal(await page.locator('.marker[data-tone="ok"], .marker[data-tone="bad"]').count(), 0);
    const dialog = page.locator("dialog");
    await page.locator(".marker").first().click();
    assert.equal(await dialog.locator(".statement math mfrac").count(), 1);
    assert.doesNotMatch(await dialog.innerText(), /\\frac/);
    assert.match(await dialog.innerText(), /Unverified.*The calculation is missing/s);
    assert.match(await dialog.innerText(), /article.md:3/);
    assert.match(await dialog.innerText(), /x → numerator/);
    assert.equal(await dialog.locator("h4").count(), 1);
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
    assert.match(await dialog.innerText(), /Equation · Unverified/);
    assert.equal(await dialog.locator(".marker").count(), 0);
    await dialog.locator("button").click();
    await page.locator("#filter").selectOption("open");
    assert.equal(await page.locator(".marker").count(), 2);
    await page.locator("#code").click();
    assert.ok(await page.locator("#nextFinding").isDisabled());
    assert.deepEqual(await positions(page), before);
    assert.deepEqual(errors, []);
  });
}

test("the same reader shows citations alone or alongside code", async t => {
  const dir = mkdtempSync(join(tmpdir(), "layers-"));
  t.after(() => rmSync(dir, { recursive: true }));
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 375, height: 740 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(5000);
  const paper = join(dir, "study.md");
  const map = join(dir, "map.json");
  const output = join(dir, "report.html");
  const claim = "O₂ was measured by Lee (2025).";
  writeFileSync(paper, "## Study\n\n"+claim+"\n\n$$N=\\int n\\,dr + \\frac12$$\n\n## References\n\nLee (2025). Gas measurements.");
  const run = (...args) => spawnSync("python3", ["athetize/scripts/pl.py", ...args], {encoding:"utf8"});
  const ingest = run("ingest", paper, "--work", dir);
  assert.equal(ingest.status, 0, ingest.stderr);
  writeFileSync(join(dir,"refs.json"), JSON.stringify([{
    id:"1", raw:"Lee (2025). Gas measurements.", authors:["Lee"], year:2025, title:"Gas measurements",
    doi:"10.1234/sample",
  }]));
  writeFileSync(join(dir,"claims.json"), JSON.stringify([{
    id:"c1", para:"p2", text:claim.replace("₂","2"), type:"empirical", cites:["1"],
  }]));
  writeFileSync(join(dir,"suggestions.json"), JSON.stringify([{
    id:"s1", kind:"rewrite", claim_id:"c1", para:"p2", refs:["1"],
    original:claim.replace("₂","2"), suggested:"Lee (2025) measured oxygen.", rationale:"Use active voice.",
  }]));
  const built = run("build", "--work", dir);
  assert.equal(built.status, 0, built.stderr);
  await page.goto(pathToFileURL(output).href);
  assert.equal(await page.locator("#changes,#code").count(), 0);
  assert.equal(await page.locator("article math mfrac").count(), 1);
  assert.doesNotMatch(await page.locator("article").innerText(), /\\frac/);
  const highlight = page.locator("#paper .claim");
  assert.equal(await page.locator("#citations").getAttribute("aria-pressed"), "true");
  assert.equal(await highlight.count(), 1);
  assert.equal(await highlight.evaluate(el => getComputedStyle(el).borderBottomStyle), "dotted");
  await highlight.click();
  await page.waitForSelector("#card.open");
  assert.match(await page.locator("#card").innerText(), /Not checked yet/);
  await page.keyboard.press("Escape");
  await page.locator("#openSources").click();
  await page.waitForSelector("#sourcesView:visible");
  await page.locator("#openResults").click();
  await page.waitForSelector("#docView:visible");
  assert.equal(await highlight.count(), 1);
  const inventory = run("inventory",paper,"--review",map);
  assert.equal(inventory.status,0, inventory.stderr);
  const data = JSON.parse(readFileSync(map));
  data.claims[0].reviews = [{
    type:"code",scope:"static",sources:[],reviewer:"Example",date:"2026-12-19",
    verdict:"unverifiable",reason:"The oxygen routine is missing.",
    conditions:"Only a paper was provided.",limitations:"No measurement was provided.",
  }];
  writeFileSync(map,JSON.stringify(data));
  const review = () => run("review",paper,"--review",map,"--citations",dir,
    "--report",join(dir,"audit.json"),"--html",output);
  const result=review();
  assert.match(result.stderr,/unresolved items/);
  await page.reload();
  const before=await positions(page);
  await page.locator("#code").click();
  assert.deepEqual(await positions(page),before);
  assert.equal(await page.locator("article math mfrac").count(),1);
  assert.equal(await page.locator(".marker").count(),1);
  assert.equal(await highlight.count(),1);
  await highlight.click();
  await page.waitForSelector("#card.open");
  assert.match(await page.locator("#card").innerText(), /study.md:3/);
  assert.match(await page.locator("#card").innerText(), /Copy new text/);
  assert.doesNotMatch(await page.locator("#card").innerText(), /Word export/);
  assert.equal(await page.locator("#sugSum").textContent(), "1 suggested edit.");
  await page.keyboard.press("Escape");
  await page.locator("#citations").click();
  assert.equal(await highlight.evaluate(el=>getComputedStyle(el).pointerEvents),"none");
  assert.equal(await page.locator(".marker").count(),1);
  await page.locator(".marker").click();
  assert.match(await page.locator("dialog").innerText(), /oxygen routine is missing/);
  await page.keyboard.press("Escape");
  data.references_hash="changed";
  writeFileSync(map,JSON.stringify(data));
  assert.match(review().stderr,/unresolved items/);
  await page.reload();
  await page.getByRole("button",{name:"Compare versions"}).click();
  assert.match(await page.locator("article").innerText(),/bibliography changed/);
  assert.deepEqual(errors,[]);
});
