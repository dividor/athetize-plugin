import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

$$q=\frac{x}{y},\qquad r=f(a,b), s=r$$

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
      gap: context ? "This is an opinion that code cannot confirm." : "Nothing supplied shows how the value was calculated.",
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

async function checkEquationLines(container, count) {
  const lines = await container.locator('math[display="block"] mtr').evaluateAll(rows =>
    rows.map(row => {
      const { top, bottom } = row.getBoundingClientRect();
      return { top, bottom, text: row.textContent };
    }));
  assert.equal(lines.length, count);
  for (const [i, line] of lines.entries()) {
    assert.ok(line.top < line.bottom);
    if (i) assert.ok(line.top >= lines[i - 1].bottom);
    assert.doesNotMatch(line.text, /,$/);
  }
}

async function positions(page) {
  return page.locator("#layers input").evaluateAll(controls =>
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
    assert.equal(before.length, 1);
    assert.equal(await page.locator("#filter, #nextFinding").count(),0);
    assert.equal(await page.locator("#openResults").innerText(),"Text");
    assert.equal(await page.locator("#changes, #citations, #math").count(), 0);
    assert.ok(before.every(([, x, , w]) => w > 0 && x + w <= width));
    assert.equal(await page.locator(".marker").count(), 3);
    assert.ok(await page.getByRole("checkbox",{name:"Code Check"}).isChecked());
    const key = await page.locator("#legend").boundingBox();
    const count = await page.locator("#count").boundingBox();
    assert.ok(count.x >= key.x + key.width && count.y < key.y + key.height);
    assert.equal(await page.locator("#count").innerText(), "3 markers");
    assert.deepEqual(await positions(page), before);
    assert.equal(await page.locator('.marker[data-tone="unverified"]').count(), 2);
    assert.equal(await page.locator('.marker[data-tone="context"]').count(), 1);
    assert.equal(await page.locator('.marker[data-tone="ok"], .marker[data-tone="bad"]').count(), 0);
    await checkEquationLines(page.locator("#reviewText"), 3);
    const dialog = page.locator("dialog");
    await page.locator(".marker").first().click();
    assert.equal(await dialog.locator(".statement math mfrac").count(), 1);
    await checkEquationLines(dialog.locator(".statement"), 3);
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
    await page.locator("#next").click();
    assert.equal(await dialog.locator(".statement math mfrac").count(), 1);
    assert.equal(await page.locator("#navLabel").innerText(),"1 of 2 to review");
    await page.keyboard.press("Escape");
    await page.locator("#prev").click();
    assert.equal(await dialog.locator("tr math").count(), 1);
    await page.keyboard.press("Escape");
    // The arrows scroll to a finding. Compare both toggle states at the same scroll position.
    await page.evaluate(() => window.scrollTo({top: 0, behavior: "instant"}));
    assert.deepEqual(await positions(page), before);
    await page.locator("#code").click();
    assert.equal(await page.locator(".marker").count(), 0);
    assert.ok(await page.locator("#count").isHidden());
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
  writeFileSync(paper, "## Study\n\n"+claim+"\n\n$$N=\\int n\\,dr + \\frac12,\\qquad E=2N$$\n\n## References\n\nLee (2025). Gas measurements.");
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
  writeFileSync(join(dir,"manifest.json"), JSON.stringify({ refs: { "1": {status:"missing"} } }));
  const built = run("build", "--work", dir);
  assert.equal(built.status, 0, built.stderr);
  await page.goto(pathToFileURL(output).href);
  assert.equal(await page.locator("#changes,#code").count(), 0);
  assert.ok(await page.locator("#citations").isChecked());
  assert.ok(await page.locator("#openCode").isHidden());
  assert.ok(await page.locator("#needBand").isVisible());
  assert.equal(await page.locator("article math mfrac").count(), 1);
  await checkEquationLines(page.locator("article"), 2);
  assert.doesNotMatch(await page.locator("article").innerText(), /\\frac/);
  const highlight = page.locator("#paper .claim");
  assert.ok(await page.getByRole("checkbox",{name:"Citation Check"}).isChecked());
  assert.equal(await highlight.count(), 1);
  assert.equal(await highlight.evaluate(el => getComputedStyle(el).borderBottomStyle), "dotted");
  const staysClosed = await highlight.evaluate(async node=>{
    node.click();
    document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}));
    await new Promise(requestAnimationFrame);
    return !document.querySelector("#card.open");
  });
  assert.ok(staysClosed);
  await highlight.click();
  await page.waitForSelector("#card.open");
  assert.match(await page.locator("#card").innerText(), /Can't verify/);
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
    gap:"Without that routine, the oxygen value cannot be traced.",
    conditions:"Only a paper was provided.",limitations:"No measurement was provided.",
  }];
  writeFileSync(map,JSON.stringify(data));
  const review = () => run("review",paper,"--review",map,"--citations",dir,
    "--report",join(dir,"audit.json"),"--html",output);
  const result=review();
  assert.equal(result.status,1);
  assert.match(result.stderr,/Incomplete review/);
  const coverage=JSON.parse(result.stdout).coverage;
  assert.equal(coverage.code.missing,1);
  assert.equal(coverage.citations.missing,1);
  await page.reload();
  assert.match(await page.locator("#coverage").innerText(),/Code review incomplete.*Citation review incomplete/);
  assert.deepEqual(await page.locator(".ptab").allTextContents(), ["Text","Sources 1","Code"]);
  const before=await positions(page);
  assert.ok(await page.locator("#citations").isChecked());
  assert.ok(await page.locator("#code").isChecked());
  assert.equal(await page.locator(".marker").count(),1);
  await page.locator("#code").uncheck();
  assert.equal(await page.locator(".marker").count(),0);
  assert.deepEqual(await positions(page),before);
  await page.locator("#code").check();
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
  await page.locator("#next").click();
  assert.match(await page.locator("dialog").innerText(), /oxygen routine is missing/);
  await page.keyboard.press("Escape");
  await page.locator("#citations").click();
  assert.deepEqual(await positions(page),before);
  assert.ok(await page.locator("#needBand").isHidden());
  assert.equal(await highlight.evaluate(el=>getComputedStyle(el).pointerEvents),"none");
  assert.equal(await page.locator(".marker").count(),1);
  await page.locator(".marker").click();
  assert.match(await page.locator("dialog").innerText(), /oxygen routine is missing/);
  await page.keyboard.press("Escape");
  await page.locator("#citations").click();
  const banner = await page.locator("#needBand").boundingBox();
  const layers = await page.locator("#layers").boundingBox();
  assert.ok(banner.y >= layers.y + layers.height);
  assert.deepEqual(await positions(page),before);
  await page.locator("#needSrc button").click();
  await page.waitForSelector("#sourcesView:visible");
  await page.locator("#openCode").click();
  await page.locator("#codeTree summary").click();
  await page.locator(".codeFinding").click();
  assert.match(await page.locator("dialog").innerText(), /oxygen routine is missing/);
  await page.keyboard.press("Escape");
  await page.locator("#openResults").click();
  assert.ok(await page.locator("#needBand").isVisible());
  assert.ok(await page.locator("#code").isChecked());
  data.claims[1].code_exclusion="A reported peak needs measurements.";
  data.claims[1].needs_results=true;
  writeFileSync(map,JSON.stringify(data));
  const scoped=JSON.parse(review().stdout).coverage;
  assert.equal(scoped.code.missing,0);
  assert.equal(scoped.needs_results,1);
  await page.reload();
  await page.locator("#code").check();
  assert.match(await page.locator("#coverage").innerText(),/1 passage.*underlying data/);
  assert.equal(await page.locator(".marker").count(),1);
  assert.equal(await highlight.count(),1);
  await page.locator("#code").uncheck();
  assert.doesNotMatch(await page.locator("#coverage").innerText(),/underlying data/);
  data.references_hash="changed";
  writeFileSync(map,JSON.stringify(data));
  assert.match(review().stderr,/Incomplete review/);
  await page.reload();
  assert.ok(await page.locator("#code").isChecked());
  assert.ok(!await page.locator("#changes").isChecked());
  await page.getByRole("checkbox",{name:"Compare versions"}).check();
  assert.match(await page.locator("article").innerText(),/bibliography changed/);
  assert.deepEqual(errors,[]);
});

test("an equation shows the lines that calculate it, each with its own link", async t => {
  const dir = mkdtempSync(join(tmpdir(), "equation-code-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const git = (...args) => {
    const result = spawnSync("git", ["-C",dir,...args], {encoding:"utf8"});
    assert.equal(result.status, 0, result.stderr);
    return result.stdout.trim();
  };
  git("init","-q","-b","model");
  const paper = join(dir,"study.md"), map = join(dir,"review.json"), output = join(dir,"report.html");
  writeFileSync(paper, String.raw`$$z=\ln(p_0/p)$$`);
  writeFileSync(join(dir,"cons.F"), "p0 = 5.0e-4\nexpz = exp(-z)\n");
  writeFileSync(join(dir,"rho.F"), "rho = p0*expz*mbar/\n  (gask*tn)\n");
  git("add","cons.F","rho.F");
  git("config","user.name","Reviewer");
  git("config","user.email","reviewer@example.org");
  git("commit","-qm","test: record pressure");
  const commit = git("rev-parse","HEAD");
  const run = (action,...args) => spawnSync("python3",[
    "athetize/scripts/pl.py",action,paper,"--review",map,...args
  ],{encoding:"utf8"});
  const inventory = run("inventory");
  assert.equal(inventory.status,0,inventory.stderr);
  const data = JSON.parse(readFileSync(map));
  const source = {repo:"model",commit,role:"implementation",github:"example/model",start:1,end:2};
  data.sources = {
    cons:{...source,path:"cons.F",title:"Constants"},
    rho:{...source,path:"rho.F",title:"Density"},
  };
  data.claims[0].reviews = [{type:"code",scope:"static",verdict:"supported",
    sources:["cons","rho"],reason:"Pressure is p0 times exp(-z).",
    symbols:{z:"`z` <levels>",p0:"`p0`",p:"`p0*expz`"},
    calculation:[{source:"cons",code:"expz = exp(-z)"},
      {source:"rho",code:"rho = p0*expz*mbar/ (gask*tn)"}],
    conditions:"Read only.",limitations:"Not run.",reviewer:"Example",date:"2026-12-26"}];
  writeFileSync(map,JSON.stringify(data));
  const record = run("record","--repo","model="+dir);
  assert.equal(record.status,0,record.stderr);
  const result = run("review","--repo","model="+dir,"--report",join(dir,"audit.json"),"--html",output);
  assert.equal(result.status,0,result.stderr);
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:375,height:780}});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror",error=>errors.push(error.message));
  await page.goto(pathToFileURL(output).href);
  await page.locator(".marker").click();
  const steps = page.locator("dialog .calculation");
  const base = "https://github.com/example/model/blob/"+commit;
  assert.deepEqual(await steps.locator(".range").evaluateAll(links=>links.map(a=>a.href)),
    [base+"/cons.F#L2",base+"/rho.F#L1-L2"]);
  assert.deepEqual(await steps.locator("pre span").allTextContents(),
    ["expz = exp(-z)","rho = p0*expz*mbar/","  (gask*tn)"]);
  assert.ok(await steps.first().locator("pre").isVisible());
  assert.deepEqual(await page.locator("dialog .symbol").allTextContents(),
    ["z → z <levels>","p0 → p0","p → p0*expz"]);
  assert.deepEqual(await page.locator("dialog .symbol code").allTextContents(),["z","p0","p0*expz"]);
  for (const width of [375,1100]) {
    await page.setViewportSize({width,height:780});
    assert.ok(await page.locator("dialog").evaluate(el=>el.scrollWidth<=el.clientWidth));
  }
  const heads = page.locator("dialog .whyhead");
  assert.deepEqual(await heads.allTextContents(),["Why supported"]);
  const gap = "The passage also gives a unit, and no line sets one.";
  for (const [verdict,title] of [["partially_supported","Why only partly supported"],
    ["unsupported","Why not supported"]]) {
    const saved = JSON.parse(readFileSync(map,"utf8"));
    Object.assign(saved.claims[0].reviews[0],{verdict,gap});
    writeFileSync(map,JSON.stringify(saved));
    const next = run("review","--repo","model="+dir,"--report",join(dir,"audit.json"),"--html",output);
    assert.match(next.stderr,/unresolved/);
    await page.reload();
    await page.locator(".marker").click();
    assert.deepEqual(await heads.allTextContents(),[title,"What the code shows"]);
    assert.deepEqual(await page.locator("dialog .reason").allTextContents(),
      [gap,"Pressure is p0 times exp(-z)."]);
    assert.ok(await page.locator("dialog .reason").first().isVisible());
  }
  assert.deepEqual(errors,[]);
});

test("browse reviewed files, filter findings and open matching source lines", async t => {
  const dir = mkdtempSync(join(tmpdir(), "code-tree-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const git = (...args) => {
    const result = spawnSync("git", ["-C",dir,...args], {encoding:"utf8"});
    assert.equal(result.status, 0, result.stderr);
    return result.stdout.trim();
  };
  git("init","-q","-b","experiment");
  const paper = join(dir,"study.md"), map = join(dir,"review.json"), output = join(dir,"report.html");
  const appendix = Array.from({length:20},(_,i)=>"Observation "+(i+1)+".").join("\n\n");
  writeFileSync(paper, "The gain is doubled.\n\nThe signal is filtered.\n\n"+appendix);
  const comment = "# <input> " + "long_name".repeat(16);
  writeFileSync(join(dir,"gain.py"), "def gain(x):\n    return 2 * x\n\n"+comment+"\n");
  mkdirSync(join(dir,"inputs"));
  writeFileSync(join(dir,"inputs/settings.txt"), "gain=2");
  git("add","gain.py","inputs/settings.txt");
  git("config","user.name","Reviewer");
  git("config","user.email","reviewer@example.org");
  git("commit","-qm","test: record gain");
  const commit = git("rev-parse","HEAD");
  const run = (action,...args) => spawnSync("python3",[
    "athetize/scripts/pl.py",action,paper,"--review",map,...args
  ],{encoding:"utf8"});
  const inventory = run("inventory");
  assert.equal(inventory.status,0,inventory.stderr);
  const data = JSON.parse(readFileSync(map));
  const source = {repo:"lab",commit,role:"implementation",github:"example/lab"};
  data.sources = {
    head:{...source,path:"gain.py",start:1,end:1,title:"Function signature"},
    gain:{...source,path:"gain.py",start:2,end:4,title:"Apply gain"},
    config:{...source,path:"inputs/settings.txt",start:1,end:1,title:"Settings",role:"configuration"},
  };
  const review = {type:"code",scope:"static",reviewer:"Example",date:"2026-12-19",
    conditions:"This comparison checks the source.",limitations:"No run log was provided."};
  data.claims[0].reviews = [{...review,sources:["head","gain","config"],verdict:"supported",
    reason:"The input is multiplied by two."}];
  data.claims[1].reviews = [{...review,sources:["config"],verdict:"requires_runtime",
    reason:"The filter depends on the run.",
    gap:"The settings file does not say whether the filter was on."}];
  writeFileSync(map,JSON.stringify(data));
  const record = run("record","--repo","lab="+dir);
  assert.equal(record.status,0,record.stderr);
  const result = run("review","--repo","lab="+dir,"--report",join(dir,"audit.json"),"--html",output);
  assert.equal(result.status,1);
  assert.match(result.stderr,/Incomplete review/);
  assert.equal(JSON.parse(result.stdout).coverage.code.missing,20);
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:375,height:780}});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror",error=>errors.push(error.message));
  const get = selector => page.locator(selector);
  await page.goto(pathToFileURL(output).href);
  assert.match(await get("#coverage").innerText(),/20 passages still need a code check/);
  assert.ok(await get("#openSources").isHidden());
  await get("#openCode").click();
  assert.equal(await get("#treeCount").innerText(),"2 files · 2 findings");
  await get(".folder > summary").click();
  const link = get(".folder .fileLink");
  assert.equal(await link.getAttribute("href"),"https://github.com/example/lab/blob/"+commit+"/inputs/settings.txt");
  assert.equal(await link.getAttribute("target"),"_blank");
  await page.context().route("https://github.com/**", route=>route.fulfill({body:"Fixture"}));
  const popup = page.waitForEvent("popup");
  await link.click();
  const file = await popup;
  assert.equal(file.url(),await link.getAttribute("href"));
  await file.close();
  assert.equal(await get(".folder .file[open]").count(),0);
  assert.ok(await get("#codeTree details").evaluateAll(nodes=>nodes.every(el=>
    getComputedStyle(el).borderTopWidth==="0px" && getComputedStyle(el).borderLeftWidth==="0px")));
  await get(".folder .file .pathName").click();
  await get("#codeFilter").selectOption("open");
  assert.equal(await get("#treeCount").innerText(),"1 file · 1 finding");
  await get(".codeFinding").click();
  assert.match(await get("dialog").innerText(),/filter depends on the run/);
  await page.keyboard.press("Escape");
  await get("#codeFilter").selectOption("supported");
  await get("#codeSearch").fill("2 * x");
  await get(".file .pathName").click();
  await get(".codeFinding").click();
  assert.match(await get("dialog .statement").innerText(), /gain is doubled/);
  assert.match(await get("dialog .source details[open]").innerText(), /return 2 \* x/);
  const panel = get("dialog .source").first();
  const base = "https://github.com/example/lab/blob/"+commit+"/gain.py";
  assert.equal(await panel.locator(".range").getAttribute("href"),base+"#L2-L4");
  const numbers = panel.locator("pre a");
  assert.deepEqual(await numbers.allTextContents(), ["2","3","4"]);
  assert.deepEqual(await numbers.evaluateAll(links=>links.map(a=>a.href)),
    [base+"#L2",base+"#L3",base+"#L4"]);
  assert.equal(await panel.locator("pre span").last().textContent(),comment);
  for (const width of [375,1100]) {
    await page.setViewportSize({width,height:780});
    const [available,visible,content] = await panel.evaluate(el=>{
      const code = el.querySelector("pre");
      return [el.clientWidth,code.clientWidth,code.scrollWidth];
    });
    assert.ok(available>0);
    assert.equal(visible,available);
    assert.equal(content,visible);
  }
  const linePopup = page.waitForEvent("popup");
  await numbers.last().click();
  const line = await linePopup;
  assert.equal(line.url(),base+"#L4");
  await line.close();
  assert.ok(await panel.locator("pre").isVisible());
  await page.setViewportSize({width:375,height:780});
  await page.mouse.click(2,2);
  assert.ok(await get("dialog").isHidden());
  await get("#codeSearch").fill("gain is doubled");
  assert.equal(await get("#treeCount").innerText(),"2 files · 1 finding");
  await get("#collapseCode").click();
  assert.equal(await get("#codeTree details[open]").count(),0);
  await get("#codeSearch").fill("no matching path");
  assert.match(await get("#treeCount").innerText(),/No findings match/);
  await get("#codeSearch").fill("settings.txt");
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),375);
  await page.reload();
  assert.ok(await get("#codeView").isVisible());
  await get("#openResults").click();
  assert.ok(await get("#docView").isVisible());
  const top = page.getByRole("button",{name:"Back to top"});
  assert.ok(await top.isHidden());
  assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight > window.innerHeight + 500));
  await page.evaluate(()=>window.scrollTo({top:500,behavior:"instant"}));
  await top.waitFor({state:"visible"});
  assert.equal(await top.innerText(),"Back to top");
  await top.click();
  assert.equal(await page.evaluate(()=>window.scrollY),0);
  assert.ok(await top.isHidden());
  const local = JSON.parse(readFileSync(map));
  for(const entry of Object.values(local.sources))delete entry.github;
  writeFileSync(map,JSON.stringify(local));
  const offline = run("review","--repo","lab="+dir,"--report",join(dir,"audit.json"),"--html",output);
  assert.match(offline.stderr,/Incomplete review/);
  assert.deepEqual(JSON.parse(offline.stdout).coverage,JSON.parse(result.stdout).coverage);
  await page.reload();
  await get("#code").check();
  await get(".marker").first().click();
  await panel.locator("summary").click();
  assert.equal(await panel.locator("pre .lineNumber").innerText(),"1");
  assert.equal(await panel.locator("a").count(),0);
  assert.deepEqual(errors,[]);
});

test("abstract and missing sources get distinct highlights, cards and filters", async t => {
  const dir = mkdtempSync(join(tmpdir(), "citation-status-"));
  t.after(() => rmSync(dir, { recursive: true }));
  const paper = join(dir, "claims.md");
  const file = name => join(dir, name);
  const study = "Lee (2020) studied waves.";
  const other = "Ray (2021) measured waves.";
  writeFileSync(paper, "## Waves\n\n" + study + "\n\n" + other);
  const run = (...args) => {
    const result = spawnSync("python3", ["athetize/scripts/pl.py", ...args, "--work", dir], {encoding:"utf8"});
    assert.equal(result.status, 0, result.stderr);
  };
  run("ingest", paper);
  writeFileSync(file("refs.json"), JSON.stringify([{id:"1",raw:"Lee"}, {id:"2",raw:"Ray"}]));
  writeFileSync(file("claims.json"), JSON.stringify([
    {id:"c1",para:"p2",text:study,cites:["1"]}, {id:"c2",para:"p3",text:other,cites:["2"]},
  ]));
  writeFileSync(file("abstract.txt"), "We studied waves.");
  writeFileSync(file("manifest.json"), JSON.stringify({refs:{
    "1":{status:"abstract_only", evidence_level:"abstract",evidence_file:"abstract.txt"},
    "2":{status:"missing",evidence_level:"none"},
  }}));
  writeFileSync(file("verdicts.json"), JSON.stringify({items:["1","2"].map(id=>({
    claim_id:"c"+id,ref_id:id,verdict:"partially_supported",confidence:0.8,
    evidence_level:id==="1"?"abstract":"full_text",analysis:"The summary describes waves.",
  }))}));
  run("build");
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: {width: 390, height: 844} });
  page.setDefaultTimeout(4000);
  await page.goto(pathToFileURL(file("report.html")).href);
  const abstract = page.locator(".claim.v-abstract_only");
  const missing = page.locator(".claim.v-unverifiable");
  assert.equal(await page.locator(".chip.g-part b").innerText(), "0");
  assert.equal(await page.locator(".chip.g-prov b").innerText(), "1");
  assert.equal(await page.locator(".chip.g-unv b").innerText(), "1");
  assert.match(await abstract.evaluate(e=>getComputedStyle(e).backgroundImage), /repeating-linear-gradient/);
  assert.equal(await missing.evaluate(e=>getComputedStyle(e).borderBottomStyle), "dotted");
  for(const [marker,label] of [[abstract,"Abstract only"],[missing,"Can't verify"]]){
    await marker.click();
    assert.equal(await page.locator("#card.open .badge").innerText(),label);
    assert.match(await page.locator("#card .whyhead").first().innerText(),/^Why /);
    assert.doesNotMatch(await page.locator("#card").innerText(), /Partly supported|confidence/);
    await page.keyboard.press("Escape");
  }
  await page.locator(".chip.g-prov").click();
  assert.equal(await page.locator(".claim.dim").innerText(),other);
});

test("exporting Word adds a working download to the combined report", async t => {
  const dir = mkdtempSync(join(tmpdir(), "word-download-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const paper = join(dir, "Study #1.docx");
  const output = join(dir, "report.html");
  const map = join(dir, "review.json");
  writeFileSync(paper, readFileSync("examples/bananas/banana_sample.docx"));
  const run = (...args) => spawnSync("python3", ["athetize/scripts/pl.py", ...args], {encoding:"utf8"});
  const ingest = run("ingest", paper, "--work", dir);
  assert.equal(ingest.status, 0, ingest.stderr);
  const claim = "Bananas are a staple food and a major traded fruit.";
  writeFileSync(join(dir, "refs.json"), "[]");
  writeFileSync(join(dir, "claims.json"), JSON.stringify([{
    id:"c1", para:"p5", text:claim, type:"empirical", cites:[],
  }]));
  writeFileSync(join(dir, "suggestions.json"), JSON.stringify([{
    id:"s1", para:"p5", claim_id:"c1", kind:"rewrite", refs:[], original:claim,
    suggested:"Bananas are a staple food.", rationale:"Qualify the trade claim.",
  }]));
  const inventory = run("inventory", paper, "--review", map);
  assert.equal(inventory.status, 0, inventory.stderr);
  const data = JSON.parse(readFileSync(map));
  data.claims.find(c => c.text === claim).reviews = [{
    type:"code", scope:"static", sources:[], reviewer:"Example", date:"2026-12-19",
    verdict:"unverifiable", reason:"The calculation is missing.",
    gap:"Nothing supplied shows how the value was calculated.",
    conditions:"Only the paper was supplied.", limitations:"No observations were supplied.",
  }];
  writeFileSync(map, JSON.stringify(data));
  const result = run("review", paper, "--review", map, "--citations", dir,
    "--report", join(dir, "audit.json"), "--html", output);
  assert.match(result.stderr, /Incomplete review/);
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const exported = run("export-docx", "--work", dir, "--checks", "both");
  assert.equal(exported.status, 0, exported.stderr);
  rmSync(join(dir, "Study #1_athetize_suggestions.docx"));
  await page.goto(pathToFileURL(output).href);
  const link = page.getByRole("link", {name:"Download Word"});
  async function download(name, edits, code){
    const [file] = await Promise.all([page.waitForEvent("download"), link.click()]);
    assert.equal(file.suggestedFilename(), "Study #1-"+name+".docx");
    const status = await page.locator("#wordStatus").innerText();
    const cites = name.includes("citations");
    const count = Number(edits) + Number(code) + Number(cites);
    assert.ok(status.includes(count+" new comment"));
    assert.ok(status.includes(Number(edits)+" suggested edit"));
    assert.equal(status.includes("open Comments"), count > 0);
    const inspect = spawnSync("python3", ["-c", `
import sys, zipfile, json
from defusedxml import ElementTree as ET
with zipfile.ZipFile(sys.argv[1]) as z:
    assert z.testzip() is None
    body = ET.fromstring(z.read("word/document.xml"))
    notes = ET.fromstring(z.read("word/comments.xml"))
    text = "".join(notes.itertext())
    assert len(notes) == len(body.findall(".//{*}commentReference"))
    if not body.findall(".//{*}del"): assert "Bananas are a staple food and a major traded fruit." in "".join(
        el.text or "" for el in body.iter() if el.tag.endswith(("}delText","}t")))
    print(json.dumps(["Qualify the trade claim." in text, "Code Check" in text,
                      bool(body.findall(".//{*}del")), "Citation Check" in text, len(notes)]))
`, await file.path()], {encoding:"utf8"});
    assert.equal(inspect.status, 0, inspect.stderr);
    assert.deepEqual(JSON.parse(inspect.stdout), [edits,code,edits,cites,count]);
  }
  for (const width of [375, 1100]) {
    await page.setViewportSize({width, height:740});
    const box = await link.boundingBox();
    const check = await page.locator("#citations").boundingBox();
    assert.ok(box && box.x >= 0 && box.x + box.width <= width);
    assert.ok(Math.abs(box.y+box.height/2-check.y-check.height/2)<1);
    assert.ok(await page.locator("#citations").isChecked());
    assert.ok(await page.locator("#code").isChecked());
    await download("citations-and-code",true,true);
    await page.locator("#code").uncheck();
    await download("citations",true,false);
    await page.locator("#code").check();
    await page.locator("#citations").uncheck();
    for (const tab of ["#openCode", "#openSources", "#openResults"]) {
      await page.locator(tab).click();
      assert.ok(await link.isVisible());
    }
    await download("code",false,true);
    await page.locator("#code").uncheck();
    assert.equal(await link.getAttribute("aria-disabled"),"true");
    await page.reload();
  }
  await page.locator("#code").uncheck();
  await page.locator("article .claim").first().click();
  await page.getByRole("button",{name:"Included in Word export"}).click();
  await page.keyboard.press("Escape");
  await download("citations",false,false);
});

for (const layer of ["citations", "code"]) {
  test(`a PDF report with ${layer} downloads as Word with its pictures`, async t => {
    const dir = mkdtempSync(join(tmpdir(), "pdf-word-"));
    t.after(() => rmSync(dir, { recursive: true, force: true }));
    const paper = join(dir, "pumps.pdf"), output = join(dir, "report.html");
    const python = (...args) => spawnSync("python3", args, {encoding:"utf8"});
    const run = (...args) => python("athetize/scripts/pl.py", ...args);
    const made = python("-c", `
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "athetize/scripts")
from pathlib import Path
from test_pdf_word import write_pdf
write_pdf(Path(sys.argv[1]))
`, paper);
    assert.equal(made.status, 0, made.stderr);
    const ingest = run("ingest", paper, "--work", dir);
    assert.equal(ingest.status, 0, ingest.stderr);
    writeFileSync(join(dir, "refs.json"), "[]");
    writeFileSync(join(dir, "claims.json"), "[]");
    if (layer === "citations") {
      const built = run("build", "--work", dir);
      assert.equal(built.status, 0, built.stderr);
    } else {
      const map = join(dir, "review.json");
      assert.equal(run("inventory", paper, "--review", map).status, 0);
      const built = run("review", paper, "--review", map, "--citations", dir,
        "--report", join(dir, "audit.json"), "--html", output);
      assert.match(built.stderr, /unresolved/);
    }
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    await page.goto(pathToFileURL(output).href);
    const [file] = await Promise.all([
      page.waitForEvent("download"), page.getByRole("link", {name:"Download Word"}).click(),
    ]);
    const inspect = python("-c", `
import sys, zipfile
from pathlib import Path
with zipfile.ZipFile(sys.argv[1]) as made, zipfile.ZipFile(sys.argv[2]) as saved:
    assert made.testzip() is None
    pictures = [n for n in saved.namelist() if n.startswith("word/media/")]
    assert pictures and all(made.read(n) == saved.read(n) for n in pictures)
    assert set(saved.namelist()) <= set(made.namelist())
`, await file.path(), join(dir, "manuscript_from_pdf.docx"));
    assert.equal(inspect.status, 0, inspect.stderr);
  });
}
